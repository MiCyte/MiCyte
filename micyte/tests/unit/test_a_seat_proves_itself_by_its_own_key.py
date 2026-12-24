"""A seat proves itself by its own key: it signs each call, the host checks the public half.

``docs/standards/mpi/frame.md`` §12; ``micyte.core.mpi.seat_proof`` (what is signed and how
it is carried), ``micyte.adapters.local_policy.LocalDoor`` (the host's check),
``micyte.adapters.ed25519`` (the curve). The method instances use with each other, with
the seat's node in place of an msn: the host checks a signature against the public half it
admitted and never against a key the call carries; a counter stands in for a clock; a call
signed for one door, one seat, one generation or one body is nothing anywhere else.

The tests that need the curve run where the cryptography library is installed
(``micyte[keys]``), as the local host's need Flask (``micyte[ui]``).
"""

from __future__ import annotations

import contextlib
import http.server
import json
import os
import stat
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from micyte.adapters import ed25519, mpi_http
from micyte.adapters.local_policy import SEATS_SCHEMA, LocalDoor, SeatFileError
from micyte.adapters.mpi_http import card as cards
from micyte.adapters.mpi_http.client import Client, TransportError
from micyte.core.crypto import signature
from micyte.core.crypto.signature import SignatureVerifierUnavailable
from micyte.core.datum_semantics.engine import IDENTITY_POLICY_TOKEN
from micyte.core.mpi import (
    Call,
    Cite,
    MpiFormatError,
    Target,
    answer_from_json,
    call_to_json,
    seat_proof,
)
from micyte.engine import Engine, provision
from micyte.engine.calls import Sender

CURVE = ed25519.available()
needs_the_curve = unittest.skipUnless(CURVE, "a seat's key needs cryptography (micyte[keys])")

DOOR = "d" * 22
HALL = (1, 4, 3, 1)
JSON = "application/json"
_CLAIMS = contextlib.ExitStack()


def setUpModule() -> None:
    from micyte.core.datum_ops import field_registry

    _CLAIMS.enter_context(field_registry.instance_namespaces_isolated())


def tearDownModule() -> None:
    _CLAIMS.close()


def said(**overrides) -> bytes:
    args = {"door": DOOR, "seat": HALL, "generation": 1, "counter": 7,
            "content_type": JSON, "body": b'{"verb": "read"}'}
    args.update(overrides)
    return seat_proof.message(**args)


class _Says:
    """A verifier that says what it was told to, and counts what it was asked."""

    suite = "test"

    def __init__(self, answer: bool) -> None:
        self.answer, self.asked = answer, 0

    def verify(self, *, public_key_pem: str, message: bytes, signature: bytes) -> bool:
        self.asked += 1
        return self.answer


@contextlib.contextmanager
def no_verifier():
    kept = signature._VERIFIER
    signature._VERIFIER = None
    try:
        yield
    finally:
        signature._VERIFIER = kept


@contextlib.contextmanager
def the_curve_installed():
    kept = signature._VERIFIER
    signature.install_verifier(ed25519.Ed25519Verifier())
    try:
        yield
    finally:
        signature._VERIFIER = kept


class TheMessage(unittest.TestCase):
    def test_it_names_the_door_the_seat_the_key_the_counter_and_the_call(self) -> None:
        lines = said(content_type="Application/JSON; charset=utf-8").decode().split("\n")
        self.assertEqual(lines[:6], [seat_proof.SCHEME, f"door:{DOOR}", "seat:1-4-3-1", "gen:1",
                                     "n:7", "type:application/json"])
        self.assertRegex(lines[6], r"^body:[0-9a-f]{64}$")

    def test_each_thing_it_names_changes_it(self) -> None:
        first = said()
        for changed in ({"door": "e" * 22}, {"seat": (1, 4, 3, 2)}, {"seat": (1, 4, 3)},
                        {"generation": 2}, {"counter": 8}, {"content_type": "application/octet-stream"},
                        {"body": b'{"verb": "reaD"}'}):
            with self.subTest(changed=changed):
                self.assertNotEqual(said(**changed), first)

    def test_what_it_refuses(self) -> None:
        for wrong in ({"seat": (1,)}, {"seat": (1, 4, 3, 1, 1)}, {"seat": (1, 3, 3)},
                      {"counter": 0}, {"counter": True}, {"counter": seat_proof.COUNTER_MAX + 1},
                      {"counter": 1.0}, {"generation": 0}, {"door": "short"},
                      {"door": "d" * 21 + "+"}, {"door": "d" * 65}, {"content_type": ""},
                      {"content_type": "a\nb"}, {"body": "text"}):
            with self.subTest(wrong=wrong), self.assertRaises(MpiFormatError):
                said(**wrong)


class TheHeader(unittest.TestCase):
    def signed(self, **overrides) -> seat_proof.SignedBy:
        args = {"seat": HALL, "generation": 2, "counter": 1765500000000001,
                "signature": bytes(range(64))}
        args.update(overrides)
        return seat_proof.SignedBy(**args)

    def test_it_carries_what_was_signed_and_reads_back(self) -> None:
        text = seat_proof.header(self.signed())
        self.assertTrue(text.startswith("MPI-Seat seat=1-4-3-1, gen=2, n=1765500000000001, sig="))
        self.assertEqual(seat_proof.parse(text), self.signed())
        self.assertEqual(seat_proof.parse(text.replace("MPI-Seat", "mpi-seat")), self.signed())

    def test_another_scheme_is_none_of_its_business(self) -> None:
        for other in ("", "Bearer abc", "Basic eDp5", "MPI-Seats seat=1-4-3-1", None):
            with self.subTest(other=other):
                self.assertIsNone(seat_proof.parse(other))

    def test_a_header_said_wrongly_is_refused(self) -> None:
        good = seat_proof.header(self.signed())
        sig = good.rsplit("sig=", 1)[1]
        for wrong in ("MPI-Seat seat=1-4-3-1, gen=2, n=5",
                      f"MPI-Seat seat=1-4-3-1, gen=2, n=5, n=6, sig={sig}",
                      f"MPI-Seat seat=1-4-3-1, gen=2, n=5, sig={sig}, who=me",
                      f"MPI-Seat seat=1-4-3-1, gen=2, n=0, sig={sig}",
                      f"MPI-Seat seat=1-4-3-1, gen=2, n=05, sig={sig}",
                      f"MPI-Seat seat=1-4-3-1, gen=-2, n=5, sig={sig}",
                      f"MPI-Seat seat=1, gen=2, n=5, sig={sig}",
                      f"MPI-Seat seat=1-4-3-1, gen=2, n=5, sig={sig[:-4]}",
                      f"MPI-Seat seat=1-4-3-1, gen=2, n=5, sig={sig}AAAA",
                      f"MPI-Seat seat=1-4-3-1, gen=2, n=5, sig={sig[:-1]}+",
                      f"MPI-Seat seat=1-4-3-1, gen=2, n=99999999999999999, sig={sig}"):
            with self.subTest(wrong=wrong), self.assertRaises(MpiFormatError):
                seat_proof.parse(wrong)

    def test_a_public_key_is_thirty_two_bytes(self) -> None:
        raw = bytes(range(32))
        self.assertEqual(seat_proof.public_key(seat_proof.public_text(raw)), raw)
        for wrong in (bytes(31), bytes(33)):
            with self.subTest(n=len(wrong)), self.assertRaises(MpiFormatError):
                seat_proof.public_text(wrong)
        self.assertIn("BEGIN PUBLIC KEY", seat_proof.pem(raw))


class _Door(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="micyte_seat_key_")
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.door = LocalDoor(self.dir / "home.sqlite3")

    def entry(self, where: str = "1-4-3-1") -> dict:
        return json.loads(self.door.path.read_text(encoding="utf-8"))["keys"][where]


class TheDoorsRules(_Door):
    """What the door keeps and refuses, with a verifier that says yes or no as it is told:
    the rules here are the door's, whatever curve checks the signature."""

    def setUp(self) -> None:
        super().setUp()
        self.admitted = self.door.admit(HALL, bytes(range(32)))
        self.yes = _Says(True)

    def header(self, *, n: int, gen: int | None = None, seat=HALL) -> str:
        return seat_proof.header(seat_proof.SignedBy(
            seat=seat, generation=gen or self.admitted.generation, counter=n,
            signature=bytes(64)))

    def prove(self, text: str, verifier=None, body: bytes = b"{}") -> Sender | None:
        return self.door.prove_signed(text, body=body, content_type=JSON,
                                      verifier=verifier or self.yes)

    def test_a_key_is_admitted_with_the_door_it_signs_for(self) -> None:
        self.assertEqual(self.admitted.generation, 1)
        self.assertEqual(self.admitted.door, self.door.door_id())
        held = json.loads(self.door.path.read_text(encoding="utf-8"))
        self.assertEqual(held["schema"], SEATS_SCHEMA)
        self.assertEqual(held["keys"], {"1-4-3-1": {
            "key": seat_proof.public_text(bytes(range(32))), "gen": 1, "n": 0}})
        self.assertEqual(stat.S_IMODE(self.door.path.stat().st_mode), 0o600)
        self.assertEqual(self.door.holders(), frozenset({"1-4-3-1"}))

    def test_a_counter_is_taken_once_and_must_rise(self) -> None:
        self.assertEqual(self.prove(self.header(n=10)), Sender(HALL))
        self.assertEqual(self.entry()["n"], 10, "recorded before the call is performed")
        for spent in (10, 9, 1):
            with self.subTest(n=spent):
                self.assertIsNone(self.prove(self.header(n=spent)))
        self.assertEqual(self.prove(self.header(n=11)), Sender(HALL))

    def test_a_signature_that_does_not_check_spends_nothing(self) -> None:
        self.assertIsNone(self.prove(self.header(n=500), verifier=_Says(False)))
        self.assertEqual(self.entry()["n"], 0)
        self.assertEqual(self.prove(self.header(n=20)), Sender(HALL))

    def test_another_generation_another_seat_or_no_key_proves_nothing(self) -> None:
        for text in (self.header(n=5, gen=2), self.header(n=5, seat=(1, 4, 3, 2)),
                     self.header(n=5, seat=(1, 4, 3))):
            with self.subTest(text=text):
                self.assertIsNone(self.prove(text))
        self.assertEqual(self.yes.asked, 0, "nothing was checked for a seat with no such key")

    def test_a_header_said_wrongly_or_another_scheme_proves_nothing(self) -> None:
        for text in ("", "Bearer x", "MPI-Seat seat=1-4-3-1", self.header(n=5) + ", x=1"):
            with self.subTest(text=text):
                self.assertIsNone(self.prove(text))

    def test_without_a_verifier_a_signed_call_is_not_believed(self) -> None:
        with no_verifier(), self.assertRaises(SignatureVerifierUnavailable):
            self.door.prove_signed(self.header(n=5), body=b"{}", content_type=JSON)
        self.assertEqual(self.entry()["n"], 0)

    def test_a_key_admitted_again_ends_the_one_before(self) -> None:
        self.assertEqual(self.prove(self.header(n=5)), Sender(HALL))
        again = self.door.admit(HALL, bytes(range(1, 33)))
        self.assertEqual((again.generation, again.door), (2, self.admitted.door))
        self.assertIsNone(self.prove(self.header(n=6, gen=1)))
        self.assertEqual(self.prove(self.header(n=1, gen=2)), Sender(HALL), "a new count")

    def test_a_generation_is_never_given_twice(self) -> None:
        captured = self.header(n=5)
        self.assertTrue(self.door.revoke(HALL))
        self.assertIsNone(self.prove(self.header(n=6)), "a revoked seat proves nothing")
        self.assertEqual(self.door.holders(), frozenset())
        self.assertEqual(self.door.admit(HALL, bytes(range(32))).generation, 2,
                         "the same key admitted again is a new generation")
        self.assertIsNone(self.prove(captured))

    def test_one_way_to_prove_a_seat_at_a_time(self) -> None:
        token = self.door.issue(HALL)
        self.assertIsNone(self.prove(self.header(n=5)), "a new token ends the key")
        self.assertEqual(self.door.prove(token), Sender(HALL))
        self.door.admit(HALL, bytes(range(32)))
        self.assertIsNone(self.door.prove(token), "a new key ends the token")

    def test_only_a_manager_or_a_module_is_admitted(self) -> None:
        for where in ((1,), (1, 4), (1, 4, 3, 1, 1), (1, 3, 3)):
            with self.subTest(where=where), self.assertRaises(MpiFormatError):
                self.door.admit(where, bytes(range(32)))
        for wrong in (bytes(31), bytes(33)):
            with self.subTest(n=len(wrong)), self.assertRaises(MpiFormatError):
                self.door.admit(HALL, wrong)


class TheSeatsFile(_Door):
    def test_a_file_an_earlier_host_wrote_is_read(self) -> None:
        import hashlib

        self.door.path.write_text(json.dumps({
            "schema": "micyte.local.seats.v1",
            "seats": {"1-4-3-1": hashlib.sha256(b"old").hexdigest()}}), encoding="utf-8")
        self.assertEqual(self.door.prove("old"), Sender(HALL))
        door = self.door.door_id()
        self.assertGreaterEqual(len(door), 16)
        self.assertEqual(self.door.door_id(), door, "minted once")
        self.assertEqual(self.door.prove("old"), Sender(HALL), "its tokens still prove")

    def test_a_key_this_host_did_not_write_is_refused(self) -> None:
        for keys in ({"1-4-3-1": "x"}, {"1-4-3-1": {"key": 1, "gen": 1, "n": 0}},
                     {"1-4-3-1": {"key": "x", "gen": True, "n": 0}},
                     {"1-4-3-1": {"key": "x", "gen": 1, "n": -1}}, []):
            with self.subTest(keys=keys):
                self.door.path.write_text(json.dumps({"schema": SEATS_SCHEMA, "door": DOOR,
                                                      "seats": {}, "keys": keys}),
                                          encoding="utf-8")
                with self.assertRaises(SeatFileError):
                    self.door.holders()

    def test_a_door_this_host_did_not_mint_is_refused(self) -> None:
        self.door.path.write_text(json.dumps({"schema": SEATS_SCHEMA, "door": "x y",
                                              "seats": {}, "keys": {}}), encoding="utf-8")
        with self.assertRaises(SeatFileError):
            self.door.door_id()


@needs_the_curve
class ARealKey(_Door):
    def setUp(self) -> None:
        super().setUp()
        self.key = ed25519.SeatKey.make()
        admitted = self.door.admit(HALL, self.key.public())
        self.signer = ed25519.SeatSigner(self.key, door=admitted.door, seat=HALL,
                                         generation=admitted.generation)
        self.verifier = ed25519.Ed25519Verifier()

    def prove(self, text: str, body: bytes = b"{}", kind: str = JSON) -> Sender | None:
        return self.door.prove_signed(text, body=body, content_type=kind, verifier=self.verifier)

    def test_a_call_it_signs_proves_the_seat(self) -> None:
        self.assertEqual(self.prove(self.signer.authorization(JSON, b"{}")), Sender(HALL))

    def test_the_host_keeps_the_public_half_and_never_the_seed(self) -> None:
        text = self.door.path.read_text(encoding="utf-8")
        self.assertNotIn(self.key.seed_text(), text)
        self.assertIn(self.key.public_text(), text)
        self.assertNotIn(self.key.seed_text(), repr(self.key))

    def test_the_signature_is_over_this_call_and_no_other(self) -> None:
        text = self.signer.authorization(JSON, b'{"a": 1}')
        self.assertIsNone(self.prove(text, body=b'{"a": 2}'))
        self.assertIsNone(self.prove(text, body=b'{"a": 1}', kind="application/octet-stream"))
        self.assertEqual(self.prove(text, body=b'{"a": 1}'), Sender(HALL))

    def test_a_call_signed_for_another_door_is_nothing_here(self) -> None:
        elsewhere = ed25519.SeatSigner(self.key, door="e" * 22, seat=HALL, generation=1)
        self.assertIsNone(self.prove(elsewhere.authorization(JSON, b"{}")))

    def test_another_seats_key_is_not_this_seats(self) -> None:
        other = ed25519.SeatKey.make()
        self.door.admit((1, 4, 3, 2), other.public())
        posing = ed25519.SeatSigner(other, door=self.door.door_id(), seat=HALL, generation=1)
        self.assertIsNone(self.prove(posing.authorization(JSON, b"{}")))

    def test_the_counter_rises_within_a_run_and_across_runs(self) -> None:
        first = [self.signer.next_counter() for _ in range(50)]
        self.assertEqual(first, sorted(set(first)))
        time.sleep(0.002)
        restarted = ed25519.SeatSigner(self.key, door=self.signer.door, seat=HALL,
                                       generation=self.signer.generation)
        self.assertGreater(restarted.next_counter(), first[-1],
                           "a signer made again keeps nothing and still counts above")

    def test_a_seed_written_out_is_the_same_key(self) -> None:
        again = ed25519.SeatKey.from_text(self.key.seed_text())
        self.assertEqual(again.public(), self.key.public())
        for wrong in ("", "AAAA", "not base64!"):
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                ed25519.SeatKey.from_text(wrong)

    def test_a_signature_that_is_wrong_is_false_and_not_an_error(self) -> None:
        pem = seat_proof.pem(self.key.public())
        good = self.key.sign(b"x")
        for message, sig, key in ((b"y", good, pem), (b"x", bytes(64), pem),
                                  (b"x", good[:-1], pem), (b"x", good, "not a key")):
            with self.subTest(message=message, key=key[:9]):
                self.assertFalse(self.verifier.verify(public_key_pem=key, message=message,
                                                      signature=sig))
        self.assertTrue(self.verifier.verify(public_key_pem=pem, message=b"x", signature=good))


class _Seated(unittest.TestCase):
    def setUp(self) -> None:
        env = mock.patch.dict(os.environ, {IDENTITY_POLICY_TOKEN: "mss_binary_v4"})
        env.start()
        self.addCleanup(env.stop)
        tmp = tempfile.TemporaryDirectory(prefix="micyte_seat_key_")
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.db = self.dir / "home.sqlite3"
        provision.init_store(self.db, title="Home", draft_base=True, now=1000)
        self.engine = Engine.open(self.db)
        provision.enrol(self.engine.store, sandbox="climate", title="Thermostat", manager=True)
        self.hall = tuple(provision.enrol(self.engine.store, sandbox="climate",
                                          title="Hall").node)
        self.door = LocalDoor(self.db)

    def post(self, authorization: str, body: bytes):
        return mpi_http.answer(self.engine, self.door, body=body, content_type=JSON,
                               authorization=authorization, peer="127.0.0.1",
                               host="127.0.0.1:6200", forwarded=False)

    def read_self(self) -> bytes:
        return json.dumps(call_to_json(Call("read", Target(self.hall, "self")))).encode()

    def as_the_seat(self) -> int:
        """What the seat is answered when it reads itself in process: what the binding
        must answer once the request has proved that seat (its profile is not stated yet,
        so no datum is there; a refusal would be 1)."""
        status = self.engine.call(Call("read", Target(self.hall, "self")),
                                  sender=Sender(self.hall), grants=LocalDoor.grants).status
        self.assertNotEqual(status, 1)
        return status


class TheBinding(_Seated):
    def test_a_signed_call_with_nothing_to_check_it_is_not_refused_as_wrong(self) -> None:
        self.door.admit(self.hall, bytes(range(32)))
        text = seat_proof.header(seat_proof.SignedBy(self.hall, 1, 5, bytes(64)))
        with no_verifier():
            status, _kind, said_back = self.post(text, self.read_self())
        self.assertEqual(status, 503)
        self.assertIn(b"cannot check", said_back)

    def test_a_header_that_names_the_scheme_wrongly_is_401(self) -> None:
        self.assertEqual(self.post("MPI-Seat seat=1-4-3-1", self.read_self())[0], 401)

    def test_a_door_that_knows_no_keys_proves_no_signed_call(self) -> None:
        class TokensOnly:
            grants = staticmethod(LocalDoor.grants)

            def prove(self, token):
                return Sender(self.hall) if token else None

        text = seat_proof.header(seat_proof.SignedBy((1, 4, 3, 1), 1, 5, bytes(64)))
        status = mpi_http.answer(self.engine, TokensOnly(), body=self.read_self(),
                                 content_type=JSON, authorization=text, peer="127.0.0.1",
                                 host="127.0.0.1:6200", forwarded=False)[0]
        self.assertEqual(status, 401)

    @needs_the_curve
    def test_a_signed_call_reaches_the_door_once(self) -> None:
        key = ed25519.SeatKey.make()
        admitted = self.door.admit(self.hall, key.public())
        signer = ed25519.SeatSigner(key, door=admitted.door, seat=self.hall,
                                    generation=admitted.generation)
        body = self.read_self()
        text = signer.authorization(JSON, body)
        with the_curve_installed():
            first = self.post(text, body)
            again = self.post(text, body)
        self.assertEqual(first[0], 200)
        self.assertEqual(answer_from_json(first[2].decode()).status, self.as_the_seat())
        self.assertEqual(again[0], 401, "the same call proves nothing a second time")


class _Served(_Seated):
    """The binding on a real socket on the loopback address, served by the standard
    library, as a host built on any framework serves it."""

    def setUp(self) -> None:
        super().setUp()
        engine, door = self.engine, self.door

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                length = int(self.headers.get("Content-Length") or 0)
                status, kind, out = mpi_http.answer(
                    engine, door, body=self.rfile.read(length),
                    content_type=self.headers.get("Content-Type", ""),
                    authorization=self.headers.get("Authorization", ""),
                    peer=self.client_address[0], host=self.headers.get("Host", ""),
                    forwarded=False)
                self.send_response(status)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(out)))
                self.end_headers()
                self.wfile.write(out)

            def log_message(self, *args) -> None:
                pass

        server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_address[1]}"
        installed = the_curve_installed()
        installed.__enter__()
        self.addCleanup(installed.__exit__, None, None, None)


@needs_the_curve
class OverASocket(_Served):
    def card(self, name: str = "hall.card.json", *, signed: bool = True) -> cards.SeatCard:
        from micyte.ui.__main__ import main

        argv = ["card", "--db", str(self.db), "--node", "-".join(map(str, self.hall)),
                "--card", str(self.dir / name)]
        with contextlib.redirect_stdout(open(os.devnull, "w")):
            self.assertEqual(main([*argv, "--signed"] if signed else argv), 0)
        return cards.read_card(self.dir / name)

    def test_a_signed_card_written_by_the_local_host_calls_as_its_seat(self) -> None:
        card = self.card()
        self.assertEqual((card.token, card.generation, card.door),
                         ("", 1, self.door.door_id()))
        text = (self.dir / "hall.card.json").read_text(encoding="utf-8")
        self.assertNotIn("token", json.loads(text))
        self.assertEqual(stat.S_IMODE((self.dir / "hall.card.json").stat().st_mode), 0o600)
        client = Client(self.url, cards.credential(card), authorize=lambda operation: None)
        for _ in range(3):
            self.assertEqual(client.call(Call("read", Target(self.hall, "self"))).status,
                             self.as_the_seat())
        self.assertTrue(client.sent)

    def test_a_card_written_again_ends_the_one_before(self) -> None:
        old = Client(self.url, cards.credential(self.card()), authorize=lambda operation: None)
        new = Client(self.url, cards.credential(self.card("again.card.json")),
                     authorize=lambda operation: None)
        self.assertEqual(new.call(Call("read", Target(self.hall, "self"))).status,
                         self.as_the_seat())
        with self.assertRaises(TransportError) as refused:
            old.call(Call("read", Target(self.hall, "self")))
        self.assertIn("401", str(refused.exception))

    def test_a_token_card_written_after_ends_the_key(self) -> None:
        keyed = Client(self.url, cards.credential(self.card()), authorize=lambda operation: None)
        tokened = Client(self.url, cards.credential(self.card("token.card.json", signed=False)),
                         authorize=lambda operation: None)
        self.assertEqual(tokened.call(Call("read", Target(self.hall, "self"))).status,
                         self.as_the_seat())
        with self.assertRaises(TransportError):
            keyed.call(Call("read", Target(self.hall, "self")))

    def test_a_send_that_is_not_authorized_is_never_signed(self) -> None:
        card = self.card()
        signed: list = []
        signer = cards.credential(card)
        real = signer.authorization
        signer.authorization = lambda *a, **k: signed.append(1) or real(*a, **k)

        def refuse(operation: str) -> None:
            raise PermissionError(operation)

        with self.assertRaises(PermissionError):
            Client(self.url, signer, authorize=refuse).call(Call("read", Target(self.hall, "self")))
        self.assertEqual(signed, [])


class TheCard(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="micyte_seat_key_")
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.cite = Cite((), (1, 4, 2, 1, 1), 7)

    def test_a_card_carries_a_token_or_a_key_one_of_the_two(self) -> None:
        for token, key in (("", ""), ("t", "k")):
            with self.subTest(token=token, key=key), self.assertRaises(cards.CardError):
                cards.write_card(self.dir / f"{token}{key}.json", cards.SeatCard(
                    node=HALL, token=token, key=key, door=DOOR, generation=1, library=self.cite))

    def test_a_card_that_is_not_whole_is_refused(self) -> None:
        base = {"schema": cards.CARD_SCHEMA, "node": "1-4-3-1",
                "library": {"node": "1-4-2-1-1", "check": "00000007"}}
        for extra in ({}, {"token": "t", "key": "k", "door": DOOR, "generation": 1},
                      {"key": "k"}, {"key": "k", "door": DOOR, "generation": 0},
                      {"key": "k", "door": DOOR, "generation": True}):
            with self.subTest(extra=extra):
                path = self.dir / "card.json"
                path.write_text(json.dumps({**base, **extra}), encoding="utf-8")
                with self.assertRaises(cards.CardError):
                    cards.read_card(path)

    def test_a_token_card_is_read_as_before(self) -> None:
        written = cards.write_card(self.dir / "t.json", cards.SeatCard(
            node=HALL, token="t" * 43, library=self.cite))
        read = cards.read_card(written)
        self.assertEqual((read.token, read.key, read.door, read.generation), ("t" * 43, "", "", 0))
        self.assertEqual(cards.credential(read), "t" * 43)


if __name__ == "__main__":
    unittest.main()
