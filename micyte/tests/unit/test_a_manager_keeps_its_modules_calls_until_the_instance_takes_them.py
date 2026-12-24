"""A manager keeps its modules' calls until the instance takes them.

``micyte.adapters.manager``. The operator: "a mobile or web instance should rely on a
physical manager node that queues information or sends it automatically. This is also the
case for a local laptop instance."

A module signs its calls for the instance (``seat_proof``) and sends them to its manager.
The manager keeps them in order, forwards each exactly as signed, and answers the module
with the instance's answer, or with *later* while the instance is not there. The instance
checks every signature itself, so the manager is never trusted for who sent a call.
"""

from __future__ import annotations

import contextlib
import http.server
import json
import os
import stat
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from micyte.adapters import ed25519, mpi_http
from micyte.adapters.local_policy import LocalDoor
from micyte.adapters.manager import (
    ANSWERED,
    NOT_PROVED,
    WAITING,
    Manager,
    Queue,
)
from micyte.adapters.mpi_http.client import Client, TransportError
from micyte.core import msl
from micyte.core.crypto import signature
from micyte.core.datum_semantics.engine import IDENTITY_POLICY_TOKEN
from micyte.core.mpi import (
    DONE,
    LATER,
    Call,
    Datum,
    MpiFormatError,
    Target,
    TupleEdit,
    answer_from_json,
    call_to_json,
    seat_proof,
)
from micyte.engine import Engine, provision
from micyte.engine.calls import Sender

needs_the_curve = unittest.skipUnless(ed25519.available(),
                                      "a seat's key needs cryptography (micyte[keys])")
BASE = msl.load_base()
BLANK = Datum(tuples=((BASE.field("instant"), ""), (BASE.field("temperature"), "")))
ENTRIES = 16
JSON = "application/json"
_CLAIMS = contextlib.ExitStack()


def setUpModule() -> None:
    from micyte.core.datum_ops import field_registry

    _CLAIMS.enter_context(field_registry.instance_namespaces_isolated())


def tearDownModule() -> None:
    _CLAIMS.close()


def nobody(operation: str) -> None:
    """The egress question, answered yes: what a test's manager may forward is not what
    these tests are about (``WhatItSends`` is)."""


class TheQueue(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="micyte_manager_")
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.queue = Queue(self.dir / "q.sqlite3", most_calls=3, most_bytes=100)
        self.addCleanup(self.queue.close)

    def take(self, counter: int, seat=(1, 4, 3, 1), body: bytes = b"{}"):
        return self.queue.take(seat_proof.SignedBy(seat, 1, counter, bytes(64)),
                               content_type=JSON, body=body, authorization=f"x{counter}")

    def test_it_is_its_owners_alone_and_outlives_its_process(self) -> None:
        self.assertEqual(stat.S_IMODE(self.queue.path.stat().st_mode), 0o600)
        self.take(5)
        self.queue.close()
        again = Queue(self.queue.path)
        self.addCleanup(again.close)
        self.assertEqual((again.waiting(), again.first_waiting().counter), (1, 5))

    def test_a_call_is_kept_once_and_a_counter_must_rise(self) -> None:
        self.assertEqual(self.take(5)[0], "taken")
        self.assertEqual(self.take(5)[0], "again")
        for spent in (5, 4, 1):
            with self.subTest(n=spent):
                self.assertIn(self.take(spent)[0], ("again", "spent"))
        self.assertEqual(self.take(4)[0], "spent")
        self.assertEqual(self.take(1, seat=(1, 4, 3, 2))[0], "taken", "each seat counts its own")
        self.assertEqual(self.queue.waiting(), 2)

    def test_a_full_queue_keeps_nothing_more(self) -> None:
        for n in (1, 2, 3):
            self.take(n)
        self.assertEqual(self.take(4), ("full", None))
        self.assertEqual(self.take(5, seat=(1, 4, 3, 2), body=b"x" * 101), ("full", None))
        self.assertEqual(self.queue.waiting(), 3)
        self.assertEqual(self.take(4)[0], "full", "nothing was spent by a call not kept")

    def test_a_queue_is_bounded_in_bytes_too(self) -> None:
        roomy = Queue(self.dir / "roomy.sqlite3", most_calls=1000, most_bytes=100)
        self.addCleanup(roomy.close)
        signed = seat_proof.SignedBy((1, 4, 3, 1), 1, 1, bytes(64))
        self.assertEqual(roomy.take(signed, content_type=JSON, body=b"x" * 101,
                                    authorization="x"), ("full", None))
        self.assertEqual(roomy.take(signed, content_type=JSON, body=b"x" * 100,
                                    authorization="x")[0], "taken")

    def test_calls_wait_in_the_order_they_came(self) -> None:
        self.take(9, seat=(1, 4, 3, 2))
        self.take(3)
        first = self.queue.first_waiting()
        self.assertEqual((first.seat, first.counter, first.authorization),
                         ((1, 4, 3, 2), 9, "x9"))

    def test_a_queue_of_another_schema_is_refused(self) -> None:
        import sqlite3

        db = sqlite3.connect(self.queue.path)
        db.execute("UPDATE meta SET value = '99' WHERE key = 'schema'")
        db.commit()
        db.close()
        with self.assertRaises(ValueError):
            Queue(self.queue.path)


class _Home(unittest.TestCase):
    """An instance with a manager (the thermostat) and a module (the hall), whose key the
    instance admitted. The instance is reached in process, and can be made not there."""

    def setUp(self) -> None:
        env = mock.patch.dict(os.environ, {IDENTITY_POLICY_TOKEN: "mss_binary_v4"})
        env.start()
        self.addCleanup(env.stop)
        kept = signature._VERIFIER
        signature.install_verifier(ed25519.Ed25519Verifier())
        self.addCleanup(setattr, signature, "_VERIFIER", kept)
        tmp = tempfile.TemporaryDirectory(prefix="micyte_manager_")
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        db = self.dir / "home.sqlite3"
        provision.init_store(db, title="Home", draft_base=True, now=1000)
        self.engine = Engine.open(db)
        self.thermostat = tuple(provision.enrol(self.engine.store, sandbox="climate",
                                                title="Thermostat", manager=True).node)
        self.hall = tuple(provision.enrol(self.engine.store, sandbox="climate",
                                          title="Hall").node)
        self.door = LocalDoor(db)
        key = ed25519.SeatKey.make()
        admitted = self.door.admit(self.hall, key.public())
        self.signer = ed25519.SeatSigner(key, door=admitted.door, seat=self.hall,
                                         generation=admitted.generation)
        self.up = True
        self.answered = 0
        self.queue = Queue(self.dir / "thermostat.queue.sqlite3")
        self.addCleanup(self.queue.close)
        self.manager = Manager(self.thermostat, self.queue, "http://127.0.0.1:6200",
                               authorize=nobody, post=self.post)

    def post(self, url: str, content_type: str, body: bytes, authorization: str):
        if self.up is not True:
            if self.up == "busy":
                return 503, "text/plain", b"not now"
            raise TransportError(f"{url}: connection refused")
        self.answered += 1
        return mpi_http.answer(self.engine, self.door, body=body, content_type=content_type,
                               authorization=authorization, peer="127.0.0.1",
                               host="127.0.0.1:6200", forwarded=False)

    def send(self, call: Call, *, counter: int | None = None, signer=None):
        """What the module sends its manager, and the answer it is given."""
        body = json.dumps(call_to_json(call)).encode()
        said = (signer or self.signer).authorization(JSON, body, counter=counter)
        return self.manager.answer(body=body, content_type=JSON, authorization=said,
                                   peer="127.0.0.1", host="127.0.0.1:6300", forwarded=False)

    def status(self, response) -> int:
        self.assertEqual(response[0], 200, response[2])
        return answer_from_json(response[2].decode()).status

    def define_the_log(self, **kw):
        return self.send(Call("write", Target(None, "run", "4-2-1", ENTRIES), None, BLANK), **kw)

    def reading(self, value: int, **kw):
        return self.send(Call("edit", Target(None, "cursor"), None, TupleEdit(1, value)), **kw)

    def temperatures(self) -> list:
        read = Call("read", Target(self.hall, "run", "4-2-1", ENTRIES))
        datums = self.engine.call(read, sender=Sender(self.hall), grants=LocalDoor.grants).datums
        return [d.tuples[1][1] for d in datums if d.tuples[1][1] != ""]


@needs_the_curve
class WhileTheInstanceIsThere(_Home):
    def test_a_call_is_answered_by_the_instance_at_once(self) -> None:
        self.assertEqual(self.status(self.define_the_log()), DONE)
        self.assertEqual(self.status(self.reading(2931)), DONE)
        self.assertEqual(self.temperatures(), [2931])
        self.assertEqual(self.queue.waiting(), 0)

    def test_a_call_sent_again_is_given_the_same_answer_and_not_performed_twice(self) -> None:
        self.assertEqual(self.status(self.define_the_log()), DONE)
        first = self.reading(2931, counter=4 * 10**15)
        again = self.reading(2931, counter=4 * 10**15)
        self.assertEqual(again, first)
        self.assertEqual(self.temperatures(), [2931], "one entry, not two")
        self.assertEqual(self.answered, 2)


@needs_the_curve
class WhileTheInstanceIsNotThere(_Home):
    def test_the_module_is_answered_later_and_nothing_is_lost(self) -> None:
        self.up = False
        self.assertEqual(self.status(self.define_the_log()), LATER)
        for value in (2900, 2910, 2920):
            self.assertEqual(self.status(self.reading(value)), LATER)
        self.assertEqual(self.queue.waiting(), 4)
        self.assertEqual(self.temperatures(), [])
        self.up = True
        self.assertEqual(self.manager.forward(), 4)
        self.assertEqual(self.temperatures(), [2900, 2910, 2920], "in the order taken")
        self.assertEqual(self.queue.waiting(), 0)

    def test_a_manager_started_again_carries_on(self) -> None:
        self.up = False
        self.define_the_log()
        self.reading(2950)
        self.queue.close()
        queue = Queue(self.queue.path)
        self.addCleanup(queue.close)
        again = Manager(self.thermostat, queue, "http://127.0.0.1:6200", authorize=nobody,
                        post=self.post)
        self.up = True
        self.assertEqual(again.forward(), 2)
        self.assertEqual(self.temperatures(), [2950])

    def test_a_module_that_asks_again_learns_what_happened(self) -> None:
        self.up = False
        self.define_the_log(counter=10**12)
        asked = self.reading(2960, counter=10**12 + 1)
        self.assertEqual(self.status(asked), LATER)
        self.assertEqual(self.status(self.reading(2960, counter=10**12 + 1)), LATER,
                         "still not there: later again, and kept once")
        self.assertEqual(self.queue.waiting(), 2)
        self.up = True
        self.manager.forward()
        self.assertEqual(self.status(self.reading(2960, counter=10**12 + 1)), DONE)
        self.assertEqual(self.temperatures(), [2960])

    def test_forwarding_up_to_a_call_stops_after_it(self) -> None:
        self.up = False
        self.define_the_log()
        first = self.queue.first_waiting()
        self.reading(2930)
        self.up = True
        self.assertEqual(self.manager.forward(until=first.id), 1)
        self.assertEqual(self.queue.waiting(), 1)

    def test_an_instance_that_says_not_now_stops_the_queue_where_it_is(self) -> None:
        self.up = "busy"
        self.define_the_log()
        self.reading(2970)
        self.assertEqual(self.manager.forward(), 0)
        self.assertIn("503", self.manager.said)
        self.assertEqual(self.queue.waiting(), 2)
        self.up = True
        self.assertEqual(self.manager.forward(), 2)

    def test_nothing_behind_a_call_that_cannot_be_delivered_is_sent_before_it(self) -> None:
        self.up = False
        self.define_the_log()
        self.reading(2980)
        sent: list = []
        real = self.post

        def first_fails(url, kind, body, authorization):
            sent.append(body)
            if len(sent) == 1:
                raise TransportError("gone")
            return real(url, kind, body, authorization)

        self.manager._post = first_fails
        self.up = True
        self.assertEqual(self.manager.forward(), 0)
        self.assertEqual(len(sent), 1, "the second was not sent past the first")
        self.assertEqual(self.manager.forward(), 2)
        self.assertEqual(self.temperatures(), [2980])


@needs_the_curve
class WhoItCarries(_Home):
    def test_an_unsigned_call_is_not_taken(self) -> None:
        body = json.dumps(call_to_json(Call("read", Target(self.hall, "self")))).encode()
        for said in ("", "Bearer abc", "MPI-Seat seat=1-4-3-1"):
            with self.subTest(said=said):
                status = self.manager.answer(body=body, content_type=JSON, authorization=said,
                                             peer="127.0.0.1", host="127.0.0.1:6300",
                                             forwarded=False)[0]
                self.assertEqual(status, 401)
        self.assertEqual(self.queue.waiting(), 0)
        self.assertEqual(self.answered, 0, "nothing was sent to the instance")
        self.assertIsNone(self.queue.find(self.hall, 1))

    def test_a_seat_not_below_the_manager_is_not_carried(self) -> None:
        other = tuple(provision.enrol(self.engine.store, sandbox="garden", title="Bed").node)
        key = ed25519.SeatKey.make()
        admitted = self.door.admit(other, key.public())
        elsewhere = ed25519.SeatSigner(key, door=admitted.door, seat=other,
                                       generation=admitted.generation)
        response = self.send(Call("read", Target(other, "self")), signer=elsewhere)
        self.assertEqual(response[0], 401)
        self.assertIn(b"does not carry", response[2])
        manager_itself = ed25519.SeatSigner(key, door=admitted.door, seat=self.thermostat,
                                            generation=1)
        self.assertEqual(self.send(Call("read", Target(self.thermostat, "self")),
                                   signer=manager_itself)[0], 401, "not its own seat either")
        self.assertEqual(self.queue.waiting(), 0)

    def test_a_signature_the_instance_does_not_believe_is_settled_and_passed_back(self) -> None:
        forged = ed25519.SeatSigner(ed25519.SeatKey.make(), door=self.signer.door,
                                    seat=self.hall, generation=self.signer.generation)
        response = self.send(Call("read", Target(self.hall, "self")), signer=forged)
        self.assertEqual(response[0], 401, "the instance's own refusal")
        self.assertEqual(self.queue.waiting(), 0, "settled, so nothing behind it waits on it")
        self.assertEqual(self.status(self.define_the_log()), DONE)

    def test_a_counter_already_taken_is_refused(self) -> None:
        self.up = False
        self.reading(1, counter=500)
        response = self.reading(1, counter=499)
        self.assertEqual(response[0], 401)
        self.assertEqual(self.queue.waiting(), 1)

    def test_a_manager_sits_at_its_sandbox_and_forwards_on_this_machine(self) -> None:
        with self.assertRaises(MpiFormatError):
            Manager(self.hall, self.queue, "http://127.0.0.1:6200", authorize=nobody)
        with self.assertRaises(TransportError):
            Manager(self.thermostat, self.queue, "http://192.0.2.1:6200", authorize=nobody)
        with self.assertRaises(TypeError):
            Manager(self.thermostat, self.queue, "http://127.0.0.1:6200", authorize=None)

    def test_a_request_from_elsewhere_is_not_taken(self) -> None:
        body = b"{}"
        said = self.signer.authorization(JSON, body)
        for where in ({"peer": "192.0.2.7", "host": "127.0.0.1:6300", "forwarded": False},
                      {"peer": "127.0.0.1", "host": "127.0.0.1:6300", "forwarded": True},
                      {"peer": "127.0.0.1", "host": "example.com", "forwarded": False}):
            with self.subTest(where=where):
                self.assertEqual(self.manager.answer(body=body, content_type=JSON,
                                                     authorization=said, **where)[0], 403)
        self.assertEqual(self.queue.waiting(), 0)


@needs_the_curve
class WhatItSends(_Home):
    def test_each_call_is_asked_about_before_it_is_forwarded(self) -> None:
        asked: list = []

        def refuse(operation: str) -> None:
            asked.append(operation)
            raise PermissionError(operation)

        self.manager._authorize = refuse
        self.assertEqual(self.status(self.define_the_log()), LATER)
        self.assertEqual(asked, ["write"])
        self.assertEqual(self.answered, 0, "nothing reached the instance")
        self.assertEqual(self.queue.waiting(), 1, "and the call is still kept")

    def test_it_forwards_the_call_as_the_module_signed_it(self) -> None:
        seen: list = []
        real = self.post

        def watch(url, kind, body, authorization):
            seen.append((url, kind, body, authorization))
            return real(url, kind, body, authorization)

        self.manager._post = watch
        body = json.dumps(call_to_json(Call("read", Target(self.hall, "self")))).encode()
        said = self.signer.authorization(JSON, body)
        self.manager.answer(body=body, content_type=JSON, authorization=said, peer="127.0.0.1",
                            host="127.0.0.1:6300", forwarded=False)
        self.assertEqual(seen, [("http://127.0.0.1:6200/__instance/mpi", JSON, body, said)])


@needs_the_curve
class OverSockets(_Home):
    """A module, its manager and the instance, each on a socket of its own on this machine,
    with the package's own client: the module does not know it reached a manager."""

    def serve(self, answer) -> str:
        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self) -> None:  # the standard library's name
                length = int(self.headers.get("Content-Length") or 0)
                status, kind, out = answer(
                    body=self.rfile.read(length), content_type=self.headers.get("Content-Type", ""),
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

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return f"http://127.0.0.1:{server.server_address[1]}"

    def test_a_module_reaches_the_instance_through_its_manager(self) -> None:
        instance = self.serve(lambda **kw: mpi_http.answer(self.engine, self.door, **kw))
        manager = Manager(self.thermostat, self.queue, instance, authorize=nobody)
        at = self.serve(manager.answer)
        module = Client(at, self.signer, authorize=nobody)
        self.assertEqual(module.call(Call("write", Target(None, "run", "4-2-1", ENTRIES),
                                          None, BLANK)).status, DONE)
        for value in (2990, 2991):
            self.assertEqual(module.frame(Call("edit", Target(None, "cursor"), None,
                                               TupleEdit(1, value))).status, DONE)
        self.assertEqual(self.temperatures(), [2990, 2991])
        self.assertEqual(self.queue.waiting(), 0)

    def test_an_instance_not_there_is_tried_again_until_it_is(self) -> None:
        import socket

        spare = socket.socket()
        spare.bind(("127.0.0.1", 0))
        port = spare.getsockname()[1]
        spare.close()
        manager = Manager(self.thermostat, self.queue, f"http://127.0.0.1:{port}",
                          authorize=nobody, timeout=2)
        at = self.serve(manager.answer)
        module = Client(at, self.signer, authorize=nobody)
        self.assertEqual(module.call(Call("write", Target(None, "run", "4-2-1", ENTRIES),
                                          None, BLANK)).status, LATER)
        self.assertTrue(manager.said)
        self.assertEqual(self.queue.waiting(), 1)

    def test_the_manager_as_a_process_of_its_own(self) -> None:
        """``python -m micyte.adapters.manager`` with the card ``enrol --manager`` wrote: a
        module's calls go through it to the instance, and it stops when it is told to."""
        import re
        import signal
        import subprocess
        import sys

        from micyte.ui.__main__ import main as ui

        instance = self.serve(lambda **kw: mpi_http.answer(self.engine, self.door, **kw))
        card = self.dir / "thermostat.card"
        with contextlib.redirect_stdout(open(os.devnull, "w")):
            self.assertEqual(ui(["card", "--db", str(self.dir / "home.sqlite3"), "--node",
                                 "-".join(map(str, self.thermostat)), "--card", str(card)]), 0)
        process = subprocess.Popen(
            [sys.executable, "-B", "-m", "micyte.adapters.manager", "--card", str(card),
             "--to", instance, "--port", "0"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            cwd=Path(__file__).resolve().parents[3])
        self.addCleanup(process.wait, 10)
        self.addCleanup(process.send_signal, signal.SIGINT)
        first = process.stdout.readline()
        found = re.search(r"http://127\.0\.0\.1:(\d+)/", first)
        self.assertIsNotNone(found, first + process.stderr.read() if not first else first)
        module = Client(f"http://127.0.0.1:{found.group(1)}", self.signer, authorize=nobody)
        self.assertEqual(module.call(Call("write", Target(None, "run", "4-2-1", ENTRIES),
                                          None, BLANK)).status, DONE)
        self.assertEqual(module.call(Call("edit", Target(None, "cursor"), None,
                                          TupleEdit(1, 3001))).status, DONE)
        self.assertEqual(self.temperatures(), [3001])
        self.assertTrue((self.dir / "thermostat.card.queue.sqlite3").exists())

    def test_the_queue_settles_what_it_kept(self) -> None:
        self.up = False
        self.define_the_log()
        kept = self.queue.first_waiting()
        self.up = True
        self.manager.forward()
        settled = self.queue.find(kept.seat, kept.counter)
        self.assertEqual((settled.state, settled.body), (ANSWERED, b""), "the body is let go")
        self.assertNotIn(settled.state, (WAITING, NOT_PROVED))


if __name__ == "__main__":
    unittest.main()
