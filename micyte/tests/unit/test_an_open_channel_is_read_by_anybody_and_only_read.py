"""An open channel is read by anybody, and only read (``micyte.adapters.mpi_open``).

A sandbox that offers its apps to the public seats one party to stand for the public. The
open binding answers every request as that seat and believes nobody about who is calling.
What the seat may do is handed to the call door by the binding: read the files its sandbox
has offered. Everything else is refused: every other verb, every other document, every
node, every other sandbox. Retiring the seat closes the channel.
"""

from __future__ import annotations

import contextlib
import http.server
import json
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from micyte.adapters import mpi_open
from micyte.adapters.mpi_open.client import ANSWER_MAX, OpenClient, TransportError, reachable
from micyte.core.datum_ops import field_registry as fr
from micyte.core.datum_semantics.engine import IDENTITY_POLICY_TOKEN
from micyte.core.mpi import (
    DONE,
    MALFORMED,
    REFUSED,
    Answer,
    Call,
    Datum,
    MpiFormatError,
    Target,
    TupleEdit,
    answer_from_json,
    call_to_json,
    decode_answer,
    encode_answer,
    encode_call,
    files,
    node,
    pack,
    unpack,
)
from micyte.domains import system_tree
from micyte.domains.system_tree import seats
from micyte.engine import Engine, marketplace, provision
from micyte.engine.calls import Sender
from micyte.engine.local_domain import keeping
from micyte.tests.unit.test_a_kept_file_is_read_through_the_door import an_app
from micyte.tests.unit.test_an_instance_keeps_its_apps_on_a_shelf import another

MARKET = "market"
JSON, FRAME = mpi_open.JSON_TYPE, mpi_open.FRAME_TYPE
INSTANCE = Sender((1,))
_CLAIMS = contextlib.ExitStack()


def setUpModule() -> None:
    _CLAIMS.enter_context(fr.instance_namespaces_isolated())


def tearDownModule() -> None:
    _CLAIMS.close()


def by_default(held, who):
    return seats.default_grants(held.tree, who, msn_id=held.msn_id)


def posted(call: Call, kind: str) -> bytes:
    if kind == JSON:
        return json.dumps(call_to_json(call)).encode("utf-8")
    return pack(encode_call(call))


def said(response: tuple[int, str, bytes]) -> Answer:
    status, kind, body = response
    assert status == 200, response
    return answer_from_json(body.decode("utf-8")) if kind == JSON else decode_answer(unpack(body))


class _Channel(unittest.TestCase):
    """A giver made by ``init`` with an open channel: a sandbox, the public's seat in it,
    one app offered there, one on the shelf that was never offered, and an app offered in
    another sandbox. And a taker."""

    def setUp(self) -> None:
        env = mock.patch.dict(os.environ, {IDENTITY_POLICY_TOKEN: "mss_binary_v4"})
        env.start()
        self.addCleanup(env.stop)
        tmp = tempfile.TemporaryDirectory(prefix="micyte_open_channel_")
        self.addCleanup(tmp.cleanup)
        made = {name: provision.init_store(Path(tmp.name) / f"{name}.sqlite3",
                                           title=name.title(), draft_base=True, now=1000)
                for name in ("giver", "taker")}
        self.path = made["giver"].path
        self.msn = made["giver"].msn_id
        self.engine = Engine.open(self.path)
        self.store = self.engine.store
        self.taker = Engine.open(made["taker"].path).store
        self.seat = tuple(provision.enrol(self.store, sandbox=MARKET, title="Public",
                                          name=mpi_open.PUBLIC, now=1001).node)
        self.blob = an_app()
        board = marketplace.publish(self.store, sandbox_id=MARKET, title="Board",
                                    blob=self.blob, shelf=True, glyph="folder")
        self.offered = marketplace.offer(self.store, sandbox_id=MARKET, node=board["node"])
        self.assertTrue(self.offered.get("ok"), self.offered)
        self.at = node(self.offered["at"])
        self.unoffered = marketplace.publish(self.store, sandbox_id=MARKET, title="Ledger",
                                             blob=another("ledger"), shelf=True)
        home = marketplace.publish(self.store, sandbox_id="system", title="Almanac",
                                   blob=another("almanac"), shelf=True)
        self.elsewhere = node(marketplace.offer(self.store, sandbox_id="system",
                                                node=home["node"])["at"])

    def ask(self, verb: str = "read", at=None, select: str = "one", address: str = files.SIZE,
            count: int = 1, *, body=None, kind: str = JSON, seat=None) -> Answer:
        where = tuple(self.at if at is None else at)
        target = Target(where, "self") if select == "self" else Target(where, select, address,
                                                                      count)
        call = Call(verb, target, body=body)
        return said(mpi_open.answer(self.engine, seat=self.seat if seat is None else seat,
                                    body=posted(call, kind), content_type=kind))

    def as_instance(self, call: Call) -> Answer:
        return self.engine.call(call, sender=INSTANCE, grants=by_default)

    def tree(self):
        return system_tree.load(self.store, provision.msl.load_base()).tree

    def held(self) -> dict:
        out = {}
        for sandbox in ("system", MARKET):
            for each in self.store.read_documents_by_sandbox(
                    tenant_id=marketplace.TENANT, sandbox=sandbox, msn_id=self.msn):
                out[str(each.document_id)] = [row.raw for row in each.rows]
            out[sandbox] = self.store.artifacts_filed_in(
                tenant_id=marketplace.TENANT, msn_id=self.msn, sandbox=sandbox)
        return out

    def in_process(self, call: Call) -> Answer:
        return said(mpi_open.answer(self.engine, seat=self.seat, body=posted(call, FRAME),
                                    content_type=FRAME))


class TheCatalogue(_Channel):
    def test_it_lists_what_is_offered_with_what_a_taker_needs(self) -> None:
        before = self.held()
        listed = marketplace.catalogue(self.store, sandbox_id=MARKET)
        self.assertEqual(listed, {"ok": True, "apps": [
            {"app_id": "board", "title": "Board", "version": "1.0.0", "glyph": "folder",
             "at": self.offered["at"], "hash": self.offered["hash"]}]})
        self.assertEqual(self.held(), before, "listing writes nothing")

    def test_an_app_removed_or_withdrawn_is_not_listed(self) -> None:
        self.assertTrue(marketplace.remove(self.store, sandbox_id=MARKET,
                                           app_id="board").get("ok"))
        self.assertEqual(marketplace.catalogue(self.store, sandbox_id=MARKET)["apps"], [])
        slot = marketplace.uninitialised(self.store, sandbox_id=MARKET)["apps"][0]["slot"]
        marketplace.initialise(self.store, sandbox_id=MARKET, slot=slot)
        self.assertEqual(len(marketplace.catalogue(self.store, sandbox_id=MARKET)["apps"]), 1)
        self.assertEqual(self.as_instance(Call("delete", Target(self.at, "self"))).status, DONE)
        self.assertEqual(marketplace.catalogue(self.store, sandbox_id=MARKET)["apps"], [])

    def withdrawn(self, retired) -> None:
        """The door refuses whatever lies under a retired node, so the list and the grants
        say nothing is there: a list that named such an address would name a refusal."""
        self.assertEqual(self.as_instance(Call("delete", Target(retired, "self"))).status, DONE)
        held = system_tree.load(self.store, provision.msl.load_base())
        self.assertEqual(marketplace._offered(self.store, held, MARKET), [])
        self.assertEqual(marketplace.catalogue(self.store, sandbox_id=MARKET)["apps"], [])
        self.assertEqual(self.ask().status, REFUSED)

    def test_a_source_withdrawn_offers_nothing(self) -> None:
        self.withdrawn(self.at[:-1])

    def test_a_sandbox_withdrawn_offers_nothing(self) -> None:
        self.withdrawn(self.at[:3])

    def test_an_instance_that_keeps_no_tree_offers_nothing(self) -> None:
        with mock.patch.object(marketplace.system_tree, "load",
                               side_effect=system_tree.NoSystemTree("none")):
            out = marketplace.catalogue(self.store, sandbox_id=MARKET)
        self.assertIn("keeps no tree of its own", out.get("error", ""), out)


class ReadByAnybody(_Channel):
    def test_the_offered_file_is_read_in_either_spelling(self) -> None:
        for kind in (JSON, FRAME):
            with self.subTest(kind=kind):
                answer = self.ask(kind=kind)
                self.assertEqual(answer.status, DONE)
                self.assertEqual(files.size_of(answer.datums[0]), len(self.blob))
                piece = self.ask("read", self.at, "one", files.piece_address(1), kind=kind)
                self.assertEqual(files.octets_of(piece.datums[0]), self.blob[:1024])
        self.assertEqual(self.ask(at=self.at[:-1]).status, DONE, "by its source as well")

    def test_a_taker_takes_it_onto_its_own_shelf(self) -> None:
        (row,) = marketplace.catalogue(self.store, sandbox_id=MARKET)["apps"]
        out = marketplace.take(self.taker, read=self.in_process, at=node(row["at"]),
                               hash=row["hash"], sandbox_id="system", title=row["title"],
                               shelf=True, glyph=row["glyph"])
        self.assertTrue(out.get("ok"), out)
        (mine,) = marketplace.shelf(self.taker, sandbox_id="system")["apps"]
        self.assertEqual((mine["app_id"], mine["title"], mine["version"], mine["glyph"],
                          "sha256:" + mine["sha256"]),
                         ("board", "Board", "1.0.0", "folder", row["hash"]))
        self.assertEqual(marketplace.read(self.taker, sandbox_id="system",
                                          node=out["node"]).blob, self.blob)

    def test_reading_changes_nothing(self) -> None:
        before = self.held()
        self.ask()
        self.ask("read", self.at, "run", files.piece_address(1), 3, kind=FRAME)
        self.assertEqual(self.held(), before)


class OnlyRead(_Channel):
    def test_every_other_verb_is_refused_in_either_spelling(self) -> None:
        piece = Datum(tuples=(("4-1-1", 1), ("4-1-1", 1)))
        last = -(-len(self.blob) // 1024)
        calls = {
            "write": dict(address=files.piece_address(last + 1), body=piece),
            "edit": dict(address=files.piece_address(1), body=TupleEdit(0, 9)),
            "delete": dict(address=files.piece_address(last)),
        }
        before = self.held()
        for kind in (JSON, FRAME):
            for at in (self.at, self.at[:-1], self.seat):
                for verb, more in calls.items():
                    with self.subTest(kind=kind, at=at, verb=verb):
                        self.assertEqual(self.ask(verb, at, "one", kind=kind, **more).status,
                                         REFUSED)
        self.assertEqual(self.held(), before)

    def test_a_verb_that_is_not_read_never_reaches_the_door(self) -> None:
        door = type(self.engine)
        with mock.patch.object(door, "call", side_effect=AssertionError("asked")), \
                mock.patch.object(door, "call_frame", side_effect=AssertionError("asked")):
            for kind in (JSON, FRAME):
                self.assertEqual(self.ask("delete", self.at, "self", kind=kind).status, REFUSED)

    def test_a_read_of_more_than_one_run_never_reaches_the_door(self) -> None:
        self.assertEqual(mpi_open.RUN_MAX, marketplace.RUN)
        pieces = -(-len(self.blob) // 1024)
        self.assertGreater(pieces, 4)
        with mock.patch.object(mpi_open, "RUN_MAX", 3):
            for kind in (JSON, FRAME):
                with self.subTest(kind=kind):
                    within = self.ask("read", self.at, "run", files.piece_address(1), 3,
                                      kind=kind)
                    self.assertEqual((within.status, len(within.datums)), (DONE, 3))
                    door = type(self.engine)
                    with mock.patch.object(door, "call", side_effect=AssertionError("asked")), \
                            mock.patch.object(door, "call_frame",
                                              side_effect=AssertionError("asked")):
                        self.assertEqual(self.ask("read", self.at, "run",
                                                  files.piece_address(1), 4,
                                                  kind=kind).status, REFUSED)

    def test_a_call_made_as_somebody_else_is_refused(self) -> None:
        target = Target(self.at, "one", files.SIZE)
        manager = tuple(provision.enrol(self.store, sandbox="climate", title="Thermostat",
                                        manager=True, now=1002).node)
        with self.assertRaises(MpiFormatError):
            posted(Call("read", target, actor=(1,)), JSON)   # the instance is never relayed
        for actor in (self.at[:3], self.at[:-1], (1, 4, 1), manager):
            for kind in (JSON, FRAME):
                with self.subTest(actor=actor, kind=kind):
                    call = Call("read", target, actor=actor)
                    answer = said(mpi_open.answer(self.engine, seat=self.seat,
                                                  body=posted(call, kind), content_type=kind))
                    self.assertEqual(answer.status, REFUSED)

    def test_the_seat_is_not_retired_or_written_by_the_public(self) -> None:
        for at in (self.seat, self.at, self.at[:-1], self.at[:3]):
            self.assertEqual(self.ask("delete", at, "self").status, REFUSED)
        self.assertEqual(mpi_open.public_seat(self.engine, MARKET), self.seat)
        self.assertEqual(self.ask().status, DONE)


class OnlyWhatIsOffered(_Channel):
    def test_a_file_offered_in_another_sandbox_is_refused(self) -> None:
        self.assertEqual(self.as_instance(Call("read", Target(self.elsewhere, "one",
                                                              files.SIZE))).status, DONE)
        for at in (self.elsewhere, self.elsewhere[:-1]):
            self.assertEqual(self.ask(at=at).status, REFUSED)

    def test_a_document_of_the_sandbox_is_refused_though_a_version_of_it_is_fixed(self) -> None:
        keeping.commit(self.store, [keeping.Fixed(self.msn, MARKET, mpi_open.PUBLIC,
                                                  "sha256:" + "1" * 64)])
        own = self.seat
        version = next(each.path for each in self.tree().children(own))
        for at in (own, version):
            with self.subTest(at=at):
                self.assertEqual(self.ask(at=at, address="1-1-1").status, REFUSED)
        self.assertNotEqual(self.as_instance(Call("read", Target(own, "one", "1-1-1"))).status,
                            REFUSED, "the instance is answered there, so it is the gate that refuses")
        self.assertEqual(self.ask().status, DONE)

    def test_the_seats_own_default_grants_are_not_what_it_is_handed(self) -> None:
        mine = seats.default_grants(self.tree(), self.seat, msn_id=self.msn)
        self.assertTrue(mine, "by default a module may write its own document")
        (handed,) = marketplace.open_grants(
            self.store, system_tree.load(self.store, provision.msl.load_base()), self.seat)
        self.assertEqual((handed.actions, handed.sandbox_ids, handed.tool_ids,
                          handed.document_kinds),
                         (frozenset({"read"}), frozenset({MARKET}), frozenset({"mpi"}),
                          frozenset({seats.source_kind(self.at[:-1])})))

    def test_a_node_is_refused(self) -> None:
        for at in (self.seat, self.at[:3], (1,), self.at, self.at[:-1]):
            with self.subTest(at=at):
                self.assertEqual(self.ask("read", at, "self").status, REFUSED)

    def test_what_is_not_there_is_refused_and_not_told_apart(self) -> None:
        for at in ((*self.at[:-1], 9), (*self.at[:3], 9), (1, 4, 9)):
            with self.subTest(at=at):
                self.assertEqual(self.ask(at=at).status, REFUSED)

    def test_a_file_withdrawn_is_refused_and_the_file_is_still_kept(self) -> None:
        self.assertEqual(self.as_instance(Call("delete", Target(self.at, "self"))).status, DONE)
        for at in (self.at, self.at[:-1]):
            self.assertEqual(self.ask(at=at).status, REFUSED)
        held = system_tree.load(self.store, provision.msl.load_base())
        self.assertEqual(marketplace.open_grants(self.store, held, self.seat), ())
        self.assertEqual(len(self.store.artifacts_filed_in(
            tenant_id=marketplace.TENANT, msn_id=self.msn, sandbox=MARKET)), 2)

    def test_a_file_whose_bytes_are_not_the_version_fixed_is_not_offered(self) -> None:
        held = system_tree.load(self.store, provision.msl.load_base())
        real = self.store.artifacts_filed_in

        def other_bytes(**asked):
            return {slot: {**found, "version_hash": "sha256:" + "2" * 64}
                    for slot, found in real(**asked).items()}

        with mock.patch.object(self.store, "artifacts_filed_in", side_effect=other_bytes):
            self.assertEqual(marketplace.open_grants(self.store, held, self.seat), ())
        with mock.patch.object(self.store, "artifacts_filed_in",
                               side_effect=lambda **asked: {
                                   slot: {**found, "version_hash": ""}
                                   for slot, found in real(**asked).items()}):
            self.assertEqual(marketplace.open_grants(self.store, held, self.seat), ())


    def test_a_document_that_answers_to_a_files_name_is_not_offered_as_the_file(self) -> None:
        """The door reads a datum document of a name before it looks for a kept file."""
        held = system_tree.load(self.store, provision.msl.load_base())
        named = self.tree().node(self.at[:-1]).name
        real = self.store.document_id_for

        def also_a_document(**asked):
            return "a-document" if asked.get("name") == named else real(**asked)

        with mock.patch.object(self.store, "document_id_for", side_effect=also_a_document):
            self.assertEqual(marketplace.open_grants(self.store, held, self.seat), ())
            self.assertEqual(marketplace.catalogue(self.store, sandbox_id=MARKET)["apps"], [])
        self.assertTrue(marketplace.open_grants(self.store, held, self.seat))


class TheSeat(_Channel):
    def test_it_is_found_by_the_document_it_is_seated_at(self) -> None:
        self.assertEqual(mpi_open.public_seat(self.engine, MARKET), self.seat)
        self.assertIsNone(mpi_open.public_seat(self.engine, "system"))
        self.assertIsNone(mpi_open.public_seat(self.engine, "nowhere"))
        self.assertIsNone(mpi_open.public_seat(self.engine, MARKET, name="somebody"))
        self.assertIsNone(mpi_open.public_seat(self.engine, MARKET,
                                               name=self.tree().node(self.at[:-1]).name),
                          "a source nobody is seated at")
        with mock.patch.object(mpi_open.system_tree, "load",
                               side_effect=system_tree.NoSystemTree("none")):
            self.assertIsNone(mpi_open.public_seat(self.engine, MARKET))

    def test_retiring_it_closes_the_channel(self) -> None:
        self.assertEqual(self.ask().status, DONE)
        self.assertEqual(self.as_instance(Call("delete", Target(self.seat, "self"))).status, DONE)
        for kind in (JSON, FRAME):
            self.assertEqual(self.ask(kind=kind).status, REFUSED)
        self.assertIsNone(mpi_open.public_seat(self.engine, MARKET))
        held = system_tree.load(self.store, provision.msl.load_base())
        self.assertEqual(marketplace.open_grants(self.store, held, self.seat), ())

    def test_a_seat_in_a_sandbox_that_was_retired_is_not_the_publics(self) -> None:
        self.assertEqual(self.as_instance(Call("delete", Target(self.at[:3], "self"))).status,
                         DONE)
        self.assertIsNotNone(self.tree().seat(self.seat), "the seat is still a party")
        self.assertIsNone(mpi_open.public_seat(self.engine, MARKET))
        held = system_tree.load(self.store, provision.msl.load_base())
        self.assertEqual(marketplace.open_grants(self.store, held, self.seat), ())
        self.assertEqual(self.ask().status, REFUSED)

    def test_a_host_that_names_another_node_gives_the_public_no_more(self) -> None:
        """Whatever the host names, the door is handed the grants of an open seat: the
        instance's own node reads nothing here, and a manager reads what is offered."""
        manager = tuple(provision.enrol(self.store, sandbox="climate", title="Thermostat",
                                        manager=True, now=1002).node)
        for seat in ((1,), manager, self.at[:3], self.at[:-1], (1, 4, 9)):
            with self.subTest(seat=seat):
                self.assertEqual(self.ask(seat=seat).status, REFUSED)
                self.assertEqual(self.ask("read", self.elsewhere, seat=seat).status, REFUSED)
        held = system_tree.load(self.store, provision.msl.load_base())
        for nobody in ((1,), self.at[:-1], self.at[:3], self.at, (1, 4, 9)):
            with self.subTest(nobody=nobody):
                self.assertEqual(marketplace.open_grants(self.store, held, nobody), ())
        self.assertTrue(marketplace.open_grants(self.store, held, manager) == (),
                        "a manager seated in a sandbox that offers nothing is handed nothing")


class TheBinding(_Channel):
    def raw(self, body: bytes, kind: str) -> tuple[int, str, bytes]:
        return mpi_open.answer(self.engine, seat=self.seat, body=body, content_type=kind)

    def test_another_content_type_is_not_a_call(self) -> None:
        for kind in ("text/plain", "", "multipart/form-data"):
            self.assertEqual(self.raw(b"{}", kind)[0], 415)
        self.assertEqual(self.raw(posted(Call("read", Target(self.at, "one", files.SIZE)), JSON),
                                  "Application/JSON; charset=utf-8")[0], 200)

    def test_a_body_too_long_is_not_read(self) -> None:
        with mock.patch.object(type(self.engine), "call", side_effect=AssertionError("asked")):
            self.assertEqual(self.raw(b" " * (mpi_open.BODY_MAX + 1), JSON)[0], 413)

    def test_what_is_not_a_call_is_malformed(self) -> None:
        for body, kind in ((b"{not json", JSON), (b"\xff\xfe", JSON), (b"[]", JSON),
                           (b"", FRAME), (b"\x00", FRAME)):
            with self.subTest(body=body, kind=kind):
                self.assertEqual(said(self.raw(body, kind)).status, MALFORMED)

    def test_it_takes_no_grants_from_a_host(self) -> None:
        with self.assertRaises(TypeError):
            mpi_open.answer(self.engine, seat=self.seat, body=b"{}", content_type=JSON,
                            grants=by_default)
        with self.assertRaises(TypeError):
            mpi_open.answer(self.engine, body=b"{}", content_type=JSON)


class _Served(_Channel):
    """The giver's open binding behind a real socket on the loopback address."""

    def setUp(self) -> None:
        super().setUp()
        self.seen: list[dict] = []
        self.respond = None
        path, seat, seen, case = self.path, self.seat, self.seen, self

        class Open(http.server.BaseHTTPRequestHandler):
            engine = None

            def do_POST(self) -> None:
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                seen.append({"path": self.path, "body": body,
                             "headers": {k.lower(): v for k, v in self.headers.items()}})
                if case.respond is not None:
                    status, kind, out, extra = case.respond()
                else:
                    if Open.engine is None:
                        Open.engine = Engine.open(path)
                    status, kind, out = mpi_open.answer(
                        Open.engine, seat=seat, body=body,
                        content_type=self.headers.get("Content-Type", ""))
                    extra = {}
                self.send_response(status)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(out)))
                for name, value in extra.items():
                    self.send_header(name, value)
                self.end_headers()
                with contextlib.suppress(OSError):   # a client that stopped reading
                    self.wfile.write(out)

            def log_message(self, *args: object) -> None:
                pass

        server = http.server.HTTPServer(("127.0.0.1", 0), Open)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_port}/open/market"
        self.sent: list[str] = []
        self.client = OpenClient(self.url, authorize=self.sent.append, timeout=5)

    def take(self, **more) -> dict:
        return marketplace.take(self.taker, read=self.client.read, at=self.at,
                                hash=self.offered["hash"], sandbox_id="system", title="Board",
                                shelf=True, **more)


class OverASocket(_Served):
    def test_an_app_is_taken_from_a_host_that_was_told_nothing_of_the_taker(self) -> None:
        out = self.take()
        self.assertTrue(out.get("ok"), (out, self.client.said))
        self.assertEqual(marketplace.read(self.taker, sandbox_id="system",
                                          node=out["node"]).blob, self.blob)
        self.assertGreater(len(self.seen), 1)
        self.assertEqual(set(self.sent), {"read"})
        self.assertEqual(len(self.sent), len(self.seen), "each send was asked about first")
        for request in self.seen:
            self.assertEqual(request["path"], "/open/market")
            self.assertEqual(request["headers"]["content-type"], FRAME)
            for name in ("authorization", "cookie", "origin", "referer"):
                self.assertNotIn(name, request["headers"])

    def test_a_send_that_is_not_authorized_never_leaves(self) -> None:
        def no(operation: str) -> None:
            raise PermissionError(f"{operation} is not sent")

        client = OpenClient(self.url, authorize=no, timeout=5)
        with self.assertRaises(PermissionError):
            client.read(Call("read", Target(self.at, "one", files.SIZE)))
        self.assertEqual(self.seen, [])

    def test_a_redirect_is_not_followed(self) -> None:
        self.respond = lambda: (302, "text/plain", b"", {"Location": self.url + "/taken"})
        self.assertIsNone(self.client.read(Call("read", Target(self.at, "one", files.SIZE))))
        self.assertIn("302", self.client.said)
        self.assertEqual([request["path"] for request in self.seen], ["/open/market"])

    def test_an_answer_too_long_is_no_answer(self) -> None:
        client = OpenClient(self.url, authorize=self.sent.append, timeout=5, most=64)
        self.respond = lambda: (200, FRAME, pack(encode_answer(Answer(REFUSED))) + b"\0" * 64, {})
        self.assertIsNone(client.read(Call("read", Target(self.at, "one", files.SIZE))))
        self.assertIn("answered more than 64 bytes", client.said)
        self.assertEqual(client.received, b"")
        self.assertGreater(ANSWER_MAX, 1024 * 1024)

    def test_an_answer_too_long_is_not_read_to_its_end(self) -> None:
        import tracemalloc

        huge = b"\0" * (8 * 1024 * 1024)
        client = OpenClient(self.url, authorize=self.sent.append, timeout=5, most=1024)
        self.respond = lambda: (200, FRAME, huge, {})
        tracemalloc.start()
        try:
            self.assertIsNone(client.read(Call("read", Target(self.at, "one", files.SIZE))))
            _now, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        self.assertIn("answered more than 1024 bytes", client.said)
        self.assertLess(peak, 2 * 1024 * 1024, "the answer was read whole")

    def test_what_is_not_an_answer_is_no_answer(self) -> None:
        for body in (b"", b"<html>not here</html>", b"\xff" * 9):
            with self.subTest(body=body):
                self.respond = lambda body=body: (200, FRAME, body, {})
                self.assertIsNone(self.client.read(Call("read", Target(self.at, "one",
                                                                       files.SIZE))))
                self.assertTrue(self.client.said)

    def test_a_host_that_refuses_or_is_not_there_writes_nothing_on_the_taker(self) -> None:
        self.respond = lambda: (503, "text/plain", b"later", {})
        out = self.take()
        self.assertIn("was not answered", out.get("error", ""), out)
        self.assertIn("503", self.client.said)
        self.assertEqual(marketplace.shelf(self.taker, sandbox_id="system")["apps"], [])
        gone = OpenClient("http://127.0.0.1:9/open", authorize=self.sent.append, timeout=2)
        self.assertIsNone(gone.read(Call("read", Target(self.at, "one", files.SIZE))))
        self.assertTrue(gone.said)

    def test_a_good_answer_clears_what_was_said(self) -> None:
        self.respond = lambda: (503, "text/plain", b"later", {})
        self.client.read(Call("read", Target(self.at, "one", files.SIZE)))
        self.respond = None
        answer = self.client.read(Call("read", Target(self.at, "one", files.SIZE)))
        self.assertEqual((answer.status, self.client.said), (DONE, ""))
        self.assertEqual(self.client.call(Call("read", Target(self.at, "one",
                                                              files.SIZE))).status, DONE)
        with self.assertRaises(TransportError):
            self.respond = lambda: (503, "text/plain", b"later", {})
            self.client.frame(Call("read", Target(self.at, "one", files.SIZE)))


class WhereAClientSends(unittest.TestCase):
    def test_https_anywhere_and_http_only_on_this_machine(self) -> None:
        for url, sent in (("https://host.example/open", True),
                          ("http://127.0.0.1:6200/open", True),
                          ("http://localhost/open", True),
                          ("http://host.example/open", False),
                          ("http://10.0.0.7/open", False),
                          ("ftp://host.example/open", False),
                          ("https://somebody:word@host.example/open", False),
                          ("https:///open", False),
                          ("host.example/open", False),
                          ("", False)):
            with self.subTest(url=url):
                self.assertEqual(reachable(url), sent)
                if not sent:
                    with self.assertRaises(TransportError):
                        OpenClient(url, authorize=lambda operation: None)

    def test_it_is_built_with_the_egress_question(self) -> None:
        with self.assertRaises(TypeError):
            OpenClient("https://host.example/open", authorize=None)
        with self.assertRaises(TypeError):
            OpenClient("https://host.example/open")


if __name__ == "__main__":
    unittest.main()
