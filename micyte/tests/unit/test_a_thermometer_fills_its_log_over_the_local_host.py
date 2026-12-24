"""On one machine with no network, a thermometer fills its log through the local host.

The conversation of ``docs/standards/mpi/frame.md`` §11, end to end and over a real socket:
``python -m micyte.ui init`` makes the store, ``enrol`` seats a thermostat and a thermometer
and writes their cards, the local host serves with its door open on the loopback address,
and the simulator (``micyte.adapters.mpi_http.sim``) says what a module says in its whole
life: its profile, a log of blank entries, and readings into the first blank entry.

Also held, of the binding (``micyte.adapters.mpi_http``): a request that proves no seat
reaches no call; a request from another machine, or from a page of another origin, is
refused; a card written again replaces the one before; and with no door the host answers
no call at all.
"""

from __future__ import annotations

import contextlib
import io
import json
import math
import os
import re
import stat
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from micyte.adapters.local_policy import LocalDoor
from micyte.adapters.mpi_http import BODY_MAX, FRAME_TYPE, JSON_TYPE, MPI_ROUTE, answer, bearer, sim
from micyte.adapters.mpi_http.card import card_authorizer, read_card
from micyte.adapters.mpi_http.client import Client, TransportError
from micyte.core import msl
from micyte.core.mpi import (
    Call,
    Datum,
    Target,
    TupleEdit,
    call_to_json,
    decode_answer,
    encode_call,
    pack,
    unpack,
)
from micyte.domains import system_tree
from micyte.engine import Engine
from micyte.engine.calls import Sender
from micyte.ports.external_call_policy import ExternalCallDenied
from micyte.ui.__main__ import main as ui_main

try:
    import flask
    from werkzeug.serving import make_server
except ModuleNotFoundError:  # pragma: no cover - the extra is not installed
    flask = None

BASE = msl.load_base()
MOMENT, KELVIN = BASE.field("instant"), BASE.field("temperature")
START = 1796774400
REPO_ROOT = Path(__file__).resolve().parents[3]


#: What this file's tests claim in the process's field registry, undone when it is done.
_CLAIMS = contextlib.ExitStack()


def setUpModule() -> None:
    """What a test tells the field registry is told to the process: a store made here says
    which numbering each of its sandboxes speaks. It is kept to this file's tests."""
    from micyte.core.datum_ops import field_registry

    _CLAIMS.enter_context(field_registry.instance_namespaces_isolated())


def tearDownModule() -> None:
    _CLAIMS.close()


def _run(argv: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = ui_main(argv)
    return code, out.getvalue(), err.getvalue()


class _Home(unittest.TestCase):
    """A store made and seated by the command line, as a person would."""

    def setUp(self) -> None:
        # The command line keys this process the way the store is keyed; put it back after.
        env = mock.patch.dict(os.environ, {}, clear=False)
        env.start()
        self.addCleanup(env.stop)
        tmp = tempfile.TemporaryDirectory(prefix="micyte_local_network_")
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.db = self.dir / "home.sqlite3"
        self.thermostat, self.thermometer = self.dir / "thermostat.card", self.dir / "hall.card"
        self.assertEqual(_run(["init", "--db", str(self.db), "--title", "Home", "--draft-base"])[0], 0)
        self.assertEqual(_run(["enrol", "--db", str(self.db), "--sandbox", "climate", "--title",
                               "Thermostat", "--manager", "--card", str(self.thermostat)])[0], 0)
        self.assertEqual(_run(["enrol", "--db", str(self.db), "--sandbox", "climate", "--title",
                               "Hall thermometer", "--card", str(self.thermometer)])[0], 0)

    def log(self) -> list[tuple]:
        store = Engine.open(self.db).store
        document_id = store.document_id_for(tenant_id=system_tree.TENANT, sandbox="climate",
                                            name="hall_thermometer")
        document = store.read_authoritative_document(tenant_id=system_tree.TENANT,
                                                     document_id=document_id)
        return [(str(row.datum_address), row.raw[0][2], row.raw[0][4]) for row in document.rows]


@unittest.skipIf(flask is None, "the local host needs Flask (micyte[ui])")
class _Served(_Home):
    """...and served on the loopback address, with the door open, by a real HTTP server."""

    def setUp(self) -> None:
        super().setUp()
        from micyte.ui.local_host import create_local_app

        app = create_local_app(str(self.db), door=LocalDoor(self.db))
        self.server = make_server("127.0.0.1", 0, app, threaded=False)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def simulate(self, *argv: str) -> tuple[int, list[tuple[str, int, str]], str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = sim.main(["--card", str(self.thermometer), "--url", self.url, *argv])
        frames = [(m.group(1), int(m.group(2)), m.group(3)) for m in re.finditer(
            r"^(\S+) +(\d+) B .*?  (\d \S.*)$", out.getvalue(), re.MULTILINE)]
        return code, frames, out.getvalue() + err.getvalue()

    def as_seat(self, card: Path | None = None, **how) -> Client:
        """The package's own client, as the seat ``card`` names (the thermometer's)."""
        self.asked: list[str] = []
        how.setdefault("authorize", self.asked.append)
        return Client(self.url, read_card(card or self.thermometer).token, **how)


class TheThermometer(_Served):
    def test_the_how_to_page_shows_what_this_run_says(self) -> None:
        """``docs/wiki/94-the-local-network.md`` shows this run: each frame as the bytes sent,
        what was read back, and what ``seats`` then lists. A profile cites the base by a
        check of its hash and a module's address follows from what its sandbox was born
        with, so the page goes stale the day either changes. This is what says so."""
        page = (REPO_ROOT / "docs" / "wiki" / "94-the-local-network.md").read_text(encoding="utf-8")
        code, _frames, said = self.simulate("--title", "Hall thermometer", "--start", str(START))
        self.assertEqual(code, 0, said)
        sent = {" ".join(line.split()) for line in said.splitlines()}
        shown = [" ".join(line.split()) for line in page.splitlines()
                 if re.match(r"^\S+ +\d+ B  [0-9a-f]+ +\d \S", line)
                 or re.match(r"^ +4-2-\d+: moment ", line)]
        self.assertEqual(len(shown), 9, "the page shows six frames and three entries read back")
        for line in shown:
            self.assertIn(line, sent)
        self.assertIn(f"--start {START}", page, "and it is this run the page shows")
        code, listed, _ = _run(["seats", "--db", str(self.db)])
        self.assertEqual(code, 0)
        seated = [line for line in page.splitlines()
                  if re.match(r"^1(-\d+)* +(instance|manager|module) ", line)]
        self.assertEqual(len(seated), 3)
        for line in seated:
            self.assertIn(line, listed.splitlines())

    def test_it_says_its_whole_life_in_frames_and_the_log_fills(self) -> None:
        code, frames, said = self.simulate("--title", "Hall thermometer", "--entries", "144",
                                           "--readings", "5", "--start", str(START))
        self.assertEqual(code, 0, said)
        self.assertEqual([name for name, _, _ in frames],
                         ["profile", "define-log", "read-cursor", *["reading-at-cursor"] * 5, "read-back"])
        self.assertEqual({status for _, _, status in frames}, {"0 done"})
        sizes = {name: size for name, size, _ in frames}
        self.assertEqual(sizes["reading-at-cursor"], 15, "a moment and a temperature, no address")
        self.assertLessEqual(max(sizes.values()), 27)
        self.assertEqual(sizes["read-cursor"], 2)

        log = self.log()
        self.assertEqual(len(log), 144)
        self.assertEqual(log[:5], [(f"4-2-{i + 1}", START + i * 600, 29315 + round(150 * math.sin(i / 3)))
                                   for i in range(5)])
        self.assertEqual(set(log[5:]), {(address, "", "") for address, _, _ in log[5:]})

        tree = system_tree.load(Engine.open(self.db).store, BASE).tree
        card = read_card(self.thermometer)
        seat = tree.seat(card.node)
        self.assertEqual((card.node, seat.cite, seat.type), ((1, 4, 3, 1), card.library, 0))
        self.assertEqual(seat.title, "Hall thermometer")

    def test_a_person_reads_who_is_seated_and_how_full_each_log_is(self) -> None:
        self.assertEqual(self.simulate("--title", "Hall thermometer", "--entries", "144",
                                       "--readings", "5", "--start", str(START))[0], 0)
        code, said, _ = _run(["seats", "--db", str(self.db)])
        self.assertEqual(code, 0)
        self.assertEqual(said.splitlines(), [
            "1         instance  Home",
            "1-4-3     manager   Thermostat  (climate): has a card; no profile yet",
            "1-4-3-1   module    Hall thermometer  (climate/hall_thermometer): has a card; "
            "profile stated; 5 of 144 entries filled"])
        self.assertTrue(LocalDoor(self.db).revoke((1, 4, 3)))
        self.assertEqual(self.as_seat().call(Call("read")).status, 0, "its own profile")
        retired = Engine.open(self.db).call(Call("delete", Target((1, 4, 3, 1))), sender=Sender((1,)),
                                            grants=LocalDoor.grants)
        self.assertEqual(retired.status, 0)
        self.assertEqual(_run(["seats", "--db", str(self.db)])[1].splitlines()[1:], [
            "1-4-3     manager   Thermostat  (climate): no card: write one with the card command; "
            "no profile yet",
            "1-4-3-1   module    Hall thermometer  (climate/hall_thermometer): retired; "
            "profile stated; 5 of 144 entries filled"])

    def test_said_again_in_json_it_carries_on_where_the_log_stands(self) -> None:
        self.assertEqual(self.simulate("--entries", "12", "--readings", "2", "--start", str(START))[0], 0)
        code, frames, said = self.simulate("--entries", "12", "--readings", "3", "--json",
                                           "--start", str(START + 1200))
        self.assertEqual(code, 0, said)
        self.assertEqual(dict((name, status) for name, _, status in frames)["define-log"],
                         "6 full or occupied")
        self.assertIn("the log is already there", said)
        moments = [moment for _, moment, _ in self.log()]
        self.assertEqual(moments, [START + i * 600 for i in range(5)] + [""] * 7)

    def test_a_full_log_ends_the_readings_and_is_not_an_error_of_the_host(self) -> None:
        code, frames, said = self.simulate("--entries", "2", "--readings", "4", "--start", str(START))
        self.assertEqual([status for name, _, status in frames if name == "reading-at-cursor"],
                         ["0 done", "0 done", "6 full or occupied"])
        self.assertIn("the log is full", said)
        self.assertEqual(code, 0)

    def test_a_reading_is_five_bytes_when_only_the_temperature_is_sent(self) -> None:
        client = self.as_seat()
        blank = Datum(tuples=((MOMENT, ""), (KELVIN, "")))
        self.assertEqual(client.frame(Call("write", Target(None, "run", "4-2-1", 3), None, blank)).status, 0)
        self.assertEqual(client.frame(Call("edit", Target(None, "cursor"), None, TupleEdit(1, 29315))).status, 0)
        self.assertLessEqual(len(client.sent), 6)
        self.assertEqual(self.log()[0], ("4-2-1", "", 29315))

    def test_a_card_that_cites_another_base_is_refused_before_anything_is_sent(self) -> None:
        card = json.loads(self.thermometer.read_text())
        card["library"]["check"] = "00000000"
        other = self.dir / "other.card"
        other.write_text(json.dumps(card), encoding="utf-8")
        out = io.StringIO()
        with contextlib.redirect_stderr(out), contextlib.redirect_stdout(out):
            code = sim.main(["--card", str(other), "--url", self.url])
        self.assertEqual(code, 2)
        self.assertIn("another library version", out.getvalue())
        self.assertEqual(self.log(), [])

    def test_a_host_that_is_not_there_is_said_plainly(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        out = io.StringIO()
        with contextlib.redirect_stderr(out), contextlib.redirect_stdout(out):
            code = sim.main(["--card", str(self.thermometer), "--url", self.url])
        self.assertEqual(code, 2)
        self.assertIn("no answer to the call", out.getvalue())


@unittest.skipIf(flask is None, "the local host needs Flask (micyte[ui])")
class TheBinding(_Home):
    """What the route answers to a request, whoever wrote the client. Asked in process:
    the requests here are ones the package's own client never makes."""

    READ = json.dumps(call_to_json(Call("read", Target(None, "cursor")))).encode()
    HOST = "127.0.0.1:6200"

    def setUp(self) -> None:
        super().setUp()
        from micyte.ui.local_host import create_local_app

        self.http = create_local_app(str(self.db), door=LocalDoor(self.db)).test_client()
        self.token = read_card(self.thermometer).token

    def post(self, body: bytes | None, *, token: str | None = "", kind: str = JSON_TYPE,
             headers: dict | None = None, **how):
        sent = dict(headers or {})
        if token is not None:
            sent["Authorization"] = f"Bearer {token or self.token}"
        how.setdefault("method", "POST")
        return self.http.open(MPI_ROUTE, data=body, content_type=kind, headers=sent,
                              base_url=f"http://{self.HOST}", **how)

    def test_a_request_that_proves_no_seat_reaches_no_call(self) -> None:
        with mock.patch.object(Engine, "call", side_effect=AssertionError("reached")), \
                mock.patch.object(Engine, "call_frame", side_effect=AssertionError("reached")):
            for token in (None, "wrong", self.token[:-1]):
                refused = self.post(self.READ, token=token)
                self.assertEqual((refused.status_code, refused.mimetype), (401, "text/plain"), token)
                self.assertNotIn(b"status", refused.data)
            framed = pack(encode_call(Call("read", Target(None, "cursor"))))
            self.assertEqual(self.post(framed, token="wrong", kind=FRAME_TYPE).status_code, 401)

    def test_a_seat_is_answered_in_the_spelling_it_called_in(self) -> None:
        said = self.post(self.READ)
        self.assertEqual((said.status_code, said.mimetype), (200, JSON_TYPE))
        self.assertEqual(json.loads(said.data)["status"], 6, "no log yet: there is no blank entry")
        self.assertEqual(said.headers.get("Cache-Control"), "no-store")
        said = self.post(pack(encode_call(Call("read", Target(None, "cursor")))), kind=FRAME_TYPE)
        self.assertEqual((said.status_code, said.mimetype, decode_answer(unpack(said.data)).status),
                         (200, FRAME_TYPE, 6))

    def test_what_cannot_be_read_as_a_call_is_answered_malformed(self) -> None:
        for body in (b"{", b"[]", b'{"verb": "peek"}', b"\xff\xfe"):
            said = self.post(body)
            self.assertEqual((said.status_code, json.loads(said.data)["status"]), (200, 5), body)
        for body in (b"", b"\x00", b"\xff" * 40):
            said = self.post(body, kind=FRAME_TYPE, content_length=len(body))
            self.assertEqual((said.status_code, decode_answer(unpack(said.data)).status), (200, 5), body)

    def test_a_page_of_another_origin_is_refused_and_this_hosts_own_is_not(self) -> None:
        for origin in ("http://example.com", "null", "http://127.0.0.1:6201", "http://localhost:6200",
                       f"http://{self.HOST}.example.com"):
            self.assertEqual(self.post(self.READ, headers={"Origin": origin}).status_code, 403, origin)
        self.assertEqual(self.post(self.READ, headers={"Origin": f"http://{self.HOST}"}).status_code, 200)

    def test_another_content_type_a_long_body_and_another_method_are_refused(self) -> None:
        self.assertEqual(self.post(self.READ, kind="text/plain").status_code, 415)
        self.assertEqual(self.post(self.READ, kind="application/x-www-form-urlencoded").status_code, 415)
        self.assertEqual(self.post(b" " * (BODY_MAX + 1)).status_code, 413)
        self.assertEqual(self.post(self.READ + b" " * (BODY_MAX - len(self.READ))).status_code, 200)
        self.assertEqual(self.post(None, method="GET").status_code, 405)
        # The binding bounds a body by itself, for a host that does not.
        asked = dict(content_type=JSON_TYPE, authorization=f"Bearer {self.token}", peer="127.0.0.1",
                     host=self.HOST, forwarded=False)
        engine, door = Engine.open(self.db), LocalDoor(self.db)
        self.assertEqual(answer(engine, door, body=b" " * (BODY_MAX + 1), **asked)[0], 413)
        self.assertEqual(answer(engine, door, body=self.READ, **asked)[0], 200)

    def test_a_request_that_states_no_length_is_not_read(self) -> None:
        with mock.patch.object(LocalDoor, "prove", side_effect=AssertionError("read")):
            self.assertEqual(self.post(None).status_code, 411)
            self.assertEqual(self.post(b" " * (BODY_MAX + 1)).status_code, 413)

    def test_a_request_from_another_machine_is_refused(self) -> None:
        self.assertEqual(self.post(self.READ).status_code, 200)
        for peer in ("192.0.2.7", "10.0.0.5", "2001:db8::1", ""):
            refused = self.post(self.READ, environ_overrides={"REMOTE_ADDR": peer})
            self.assertEqual(refused.status_code, 403, peer)
        engine = Engine.open(self.db)
        for peer in ("127.0.0.1", "127.8.9.1", "::1"):
            self.assertEqual(answer(engine, LocalDoor(self.db), body=self.READ, content_type=JSON_TYPE,
                                    authorization=f"Bearer {self.token}", peer=peer, host=self.HOST,
                                    forwarded=False)[0], 200, peer)

    def test_a_request_a_proxy_passed_on_is_refused_whatever_address_it_came_from(self) -> None:
        """A proxy on this machine hands every request on from the loopback address, so the
        address alone would let another machine through."""
        self.assertEqual(self.post(self.READ, headers={"X-Unrelated": "1"}).status_code, 200)
        for name in ("X-Forwarded-For", "x-forwarded-for", "Forwarded", "X-Real-IP", "Via",
                     "X-Forwarded-Host", "X-Forwarded-Proto"):
            with mock.patch.object(LocalDoor, "prove", side_effect=AssertionError("read")):
                refused = self.post(self.READ, headers={name: "127.0.0.1"})
            self.assertEqual((refused.status_code, refused.mimetype), (403, "text/plain"), name)
        with self.assertRaises(TypeError, msg="a host that leaves the answer out is not served"):
            answer(Engine.open(self.db), LocalDoor(self.db), body=self.READ, content_type=JSON_TYPE,
                   authorization=f"Bearer {self.token}", peer="127.0.0.1", host=self.HOST)

    def test_a_request_addressed_to_another_name_is_refused(self) -> None:
        """What a page on another site sends once it has pointed its own name at the
        loopback address: this machine's address, the page's own name, and an origin that
        agrees with it."""
        engine, door = Engine.open(self.db), LocalDoor(self.db)
        asked = dict(body=self.READ, content_type=JSON_TYPE, authorization=f"Bearer {self.token}",
                     peer="127.0.0.1", forwarded=False)
        for host in ("example.com:6200", "example.com", "127.0.0.1.example.com:6200", "192.0.2.7:6200",
                     "localhost.example.com", "", "[::1", "localhost:6200@example.com"):
            self.assertEqual(answer(engine, door, host=host, **asked)[0], 403, host)
            self.assertEqual(answer(engine, door, host=host, origin=f"http://{host}", **asked)[0],
                             403, host)
        for host in ("127.0.0.1:6200", "localhost:6200", "localhost", "[::1]:6200", "127.0.0.1"):
            self.assertEqual(answer(engine, door, host=host, **asked)[0], 200, host)
        over_http = self.http.post(MPI_ROUTE, data=self.READ, content_type=JSON_TYPE,
                                   headers={"Authorization": f"Bearer {self.token}",
                                            "Origin": "http://example.com:6200"},
                                   base_url="http://example.com:6200")
        self.assertEqual(over_http.status_code, 403)

    def test_the_bearer_is_read_from_its_header_and_nothing_else(self) -> None:
        self.assertEqual([bearer(h) for h in ("Bearer abc", "bearer  abc ", "Basic abc", "abc", "", None)],
                         ["abc", "abc", "", "", "", ""])


@unittest.skipIf(flask is None, "the local host needs Flask (micyte[ui])")
class TheCommandLine(_Home):
    def test_a_host_with_no_door_answers_no_call(self) -> None:
        from micyte.ui.local_host import create_local_app

        client = create_local_app(str(self.db)).test_client()
        token = read_card(self.thermometer).token
        refused = client.post(MPI_ROUTE, data=TheBinding.READ, content_type=JSON_TYPE,
                              headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(refused.status_code, 404)

    def test_the_door_is_not_opened_on_an_address_beyond_this_machine(self) -> None:
        for host in ("0.0.0.0", "192.0.2.7", "example.com", "::"):
            with mock.patch("micyte.ui.local_host.create_local_app",
                            side_effect=AssertionError("served")):
                code, _, said = _run(["serve", "--db", str(self.db), "--door", "--host", host])
            self.assertEqual(code, 2, host)
            self.assertIn("this machine only", said)

    def test_the_door_is_handed_to_the_host_only_when_asked_for(self) -> None:
        for argv, handed in ((["--door"], True), (["--door", "--host", "localhost"], True), ([], False)):
            app = mock.Mock()
            with mock.patch("micyte.ui.local_host.create_local_app", return_value=app) as made:
                self.assertEqual(_run(["serve", "--db", str(self.db), *argv])[0], 0)
            self.assertEqual(isinstance(made.call_args.kwargs["door"], LocalDoor), handed, argv)
            app.run.assert_called_once()

    def test_what_enrol_and_init_write_is_their_owners_alone(self) -> None:
        for path in (self.db, self.thermostat, self.thermometer, LocalDoor(self.db).path):
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600, path.name)
        card = json.loads(self.thermometer.read_text())
        self.assertEqual({k: card[k] for k in ("node", "rank", "sandbox", "document")},
                         {"node": "1-4-3-1", "rank": "module", "sandbox": "climate",
                          "document": "hall_thermometer"})
        self.assertEqual(card["library"]["node"], "1-4-2-1-1")
        self.assertNotIn(card["token"], LocalDoor(self.db).path.read_text())

    def test_each_refusal_says_why_and_writes_nothing(self) -> None:
        seats_before = LocalDoor(self.db).path.read_text()
        enrol = ["enrol", "--db", str(self.db)]
        new = str(self.dir / "new.card")
        for argv, why in (
                (["init", "--db", str(self.db), "--draft-base"], "already"),
                (["init", "--db", str(self.dir / "second.sqlite3")], "draft"),
                ([*enrol, "--sandbox", "climate", "--title", "Hall thermometer", "--card", new], "already holds"),
                ([*enrol, "--sandbox", "climate", "--title", "Two", "--manager", "--card", new], "seated"),
                ([*enrol, "--sandbox", "system", "--title", "x", "--card", new], "the instance's own"),
                ([*enrol, "--sandbox", "glyph", "--title", "x", "--card", new], "a library is read by"),
                ([*enrol, "--sandbox", "climate", "--title", "x", "--name", "lcl_domain", "--card", new],
                 "keeps for itself"),
                ([*enrol, "--sandbox", "climate", "--title", "Anchor", "--card", new], "keeps for itself"),
                ([*enrol, "--sandbox", "Not A Name", "--title", "x", "--card", new], "name"),
                ([*enrol, "--sandbox", "climate", "--title", "Porch", "--card", str(self.thermometer)],
                 "never written over"),
                (["card", "--db", str(self.db), "--node", "1-4-3-9", "--card", new], "no manager or module"),
                (["card", "--db", str(self.db), "--node", "1", "--card", new], "no manager or module"),
                (["card", "--db", str(self.db), "--node", "1-4-2-1", "--card", new], "no manager or module"),
                (["card", "--db", str(self.db), "--node", "1-4-2", "--card", new], "no manager or module"),
                (["card", "--db", str(self.db), "--node", "1-4", "--card", new], "no manager or module"),
                (["card", "--db", str(self.db), "--node", "1-3", "--card", new], "no manager or module"),
                (["card", "--db", str(self.db), "--node", "hall", "--card", new], "not a node"),
                (["card", "--db", str(self.db), "--node", "1-4-3-1", "--card", str(self.thermometer)],
                 "never written over")):
            code, _, said = _run(argv)
            self.assertEqual(code, 1, argv)
            self.assertIn(why, said, argv)
        self.assertEqual(LocalDoor(self.db).path.read_text(), seats_before)
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()),
                         ["hall.card", "home.sqlite3", "home.sqlite3.seats.json", "thermostat.card"])
        tree = system_tree.load(Engine.open(self.db).store, BASE).tree
        self.assertEqual([(n.path, n.name) for n in tree.children((1, 4, 3))],
                         [((1, 4, 3, 1), "hall_thermometer")], "the one party's document")

    def test_a_card_written_again_replaces_the_one_before(self) -> None:
        door = LocalDoor(self.db)
        old = read_card(self.thermometer)
        again = self.dir / "again.card"
        code, said, _ = _run(["card", "--db", str(self.db), "--node", "1-4-3-1", "--card", str(again)])
        self.assertEqual(code, 0)
        self.assertIn("a new card for the module at 1-4-3-1", said)
        new = read_card(again)
        self.assertEqual((new.node, new.library, new.rank, new.sandbox, new.document),
                         (old.node, old.library, old.rank, old.sandbox, old.document))
        self.assertIsNone(door.prove(old.token))
        self.assertEqual(door.prove(new.token).node, (1, 4, 3, 1))
        self.assertEqual(door.prove(read_card(self.thermostat).token).node, (1, 4, 3))

    def test_a_missing_store_is_refused_by_every_command_that_opens_one(self) -> None:
        absent = str(self.dir / "absent.sqlite3")
        for argv in (["serve", "--db", absent, "--door"], ["seats", "--db", absent],
                     ["enrol", "--db", absent, "--sandbox", "s", "--title", "t", "--card", "c"],
                     ["card", "--db", absent, "--node", "1-4-3", "--card", "c"]):
            self.assertEqual(_run(argv)[0], 2, argv)
        self.assertFalse(Path(absent).exists())


class AClient(_Served):
    """The party's side, over a real socket: what it sends is judged first, and the token
    goes to this machine and nowhere else."""

    def test_each_send_is_authorized_first_under_the_calls_verb(self) -> None:
        client = self.as_seat()
        blank = Datum(tuples=((MOMENT, ""), (KELVIN, "")))
        self.assertEqual(client.frame(Call("write", Target(None, "run", "4-2-1", 2), None, blank)).status, 0)
        self.assertEqual(client.call(Call("edit", Target(None, "cursor"), None, TupleEdit(1, 5))).status, 0)
        self.assertEqual(client.call(Call("read", Target(None, "cursor"))).status, 0)
        self.assertEqual(self.asked, ["write", "edit", "read"])

    def test_a_send_that_is_not_authorized_never_leaves(self) -> None:
        def nothing(operation: str) -> None:
            raise ExternalCallDenied(operation)

        client = self.as_seat(authorize=nothing)
        with mock.patch("urllib.request.OpenerDirector.open", side_effect=AssertionError("sent")), \
                self.assertRaises(ExternalCallDenied):
            client.call(Call("read"))
        self.assertEqual((client.sent, client.received), (b"", b""))
        with self.assertRaises(TypeError):
            Client(self.url, "token")
        with self.assertRaises(TypeError):
            Client(self.url, "token", authorize=None)

    def test_the_simulators_card_lets_it_read_write_and_edit_and_nothing_else(self) -> None:
        card = read_card(self.thermometer)
        authorize = card_authorizer(card, sim.VERBS)
        for verb in ("read", "write", "edit"):
            authorize(verb)
        for other in ("delete", "*", "", "order.capture"):
            with self.assertRaises((ExternalCallDenied, ValueError), msg=other):
                authorize(other)
        for nothing in ((), ("read", "peek"), ("*",)):
            with self.assertRaises(ValueError, msg=nothing):
                card_authorizer(card, nothing)
        manager = self.as_seat(self.thermostat, authorize=authorize)
        with self.assertRaises(ExternalCallDenied):
            manager.call(Call("delete", Target((1, 4, 3, 1))))
        tree = system_tree.load(Engine.open(self.db).store, BASE).tree
        self.assertTrue(tree.live((1, 4, 3, 1)), "the call was never sent")

    def test_a_request_that_proves_no_seat_is_a_transport_error_not_an_answer(self) -> None:
        stranger = Client(self.url, "not-a-token", authorize=lambda operation: None)
        with self.assertRaises(TransportError) as refused:
            stranger.call(Call("read"))
        self.assertIn("401", str(refused.exception))

    def test_a_retired_seats_token_still_names_it_and_the_door_refuses_it(self) -> None:
        manager, module = self.as_seat(self.thermostat), self.as_seat()
        self.assertEqual(module.call(Call("read")).status, 4, "seated, with no profile yet")
        self.assertEqual(manager.call(Call("delete", Target((1, 4, 3, 1)))).status, 0)
        self.assertEqual(module.call(Call("read")).status, 1)
        self.assertEqual(module.frame(Call("read", Target(None, "cursor"))).status, 1)

    def test_a_host_that_is_not_there_is_a_transport_error_not_an_answer(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        with self.assertRaises(TransportError):
            self.as_seat(timeout=2).call(Call("read"))

    def test_a_url_that_names_another_machine_is_refused_before_anything_is_sent(self) -> None:
        for url in ("http://192.0.2.7:6200", "http://example.com", "https://example.com:6200",
                    "file:///etc/hostname", "ftp://127.0.0.1", "127.0.0.1:6200", "", "http://[::"):
            with mock.patch("urllib.request.OpenerDirector.open",
                            side_effect=AssertionError("sent")), \
                    self.assertRaises(TransportError, msg=url):
                Client(url, "token", authorize=lambda operation: None)
        out = io.StringIO()
        with contextlib.redirect_stderr(out), contextlib.redirect_stdout(out):
            code = sim.main(["--card", str(self.thermometer), "--url", "http://192.0.2.7:6200"])
        self.assertEqual(code, 2)
        self.assertIn("not this machine", out.getvalue())
        for url in ("http://127.0.0.1:6200", "http://localhost:6200/", "http://[::1]:6200",
                    "https://127.9.9.9"):
            Client(url, "token", authorize=lambda operation: None)

    def test_a_proxy_the_environment_names_is_not_used(self) -> None:
        proxied = {name: "http://192.0.2.7:3128" for name in
                   ("http_proxy", "HTTP_PROXY", "https_proxy", "all_proxy", "ALL_PROXY")}
        with mock.patch.dict(os.environ, proxied):
            os.environ.pop("no_proxy", None)
            os.environ.pop("NO_PROXY", None)
            self.assertEqual(self.as_seat(timeout=5).call(Call("read")).status, 4)

    def test_a_redirect_is_not_followed(self) -> None:
        import http.server

        seen: list[tuple[str, str]] = []

        class Elsewhere(http.server.BaseHTTPRequestHandler):
            def _answer(self) -> None:
                seen.append((self.command, self.headers.get("Authorization", "")))
                if self.path.startswith(MPI_ROUTE):
                    self.send_response(302)
                    self.send_header("Location", f"http://127.0.0.1:{self.server.server_port}/taken")
                else:
                    self.send_response(200)
                self.send_header("Content-Length", "0")
                self.end_headers()

            do_GET = do_POST = _answer

            def log_message(self, *args: object) -> None:
                pass

        other = http.server.HTTPServer(("127.0.0.1", 0), Elsewhere)
        thread = threading.Thread(target=other.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(other.server_close)
        self.addCleanup(other.shutdown)
        client = Client(f"http://127.0.0.1:{other.server_port}", "the-token",
                        authorize=lambda operation: None, timeout=5)
        with self.assertRaises(TransportError) as refused:
            client.call(Call("read"))
        self.assertIn("302", str(refused.exception))
        self.assertEqual(seen, [("POST", "Bearer the-token")], "and nothing went to /taken")


if __name__ == "__main__":
    unittest.main()
