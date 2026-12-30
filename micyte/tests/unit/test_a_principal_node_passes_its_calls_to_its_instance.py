"""A principal node passes the calls it keeps to its instance, as its own.

``micyte.adapters.hbi.relay`` and ``home``. The bus is a wire in memory with one fab-mod,
simulated. The instance is a real one: made as the package makes one, answering at the
package's own door over a socket of this machine. The node is seated in it as a manager
with a key of its own, and the fab-mod's home is a source beneath the node's sandbox.

The device is answered on the bus from the node's copy of its home, whether the instance
is there or not. What it changed is kept, and passed on in order as the node's own call,
naming the home as the actor. Then the instance's document and the node's copy are the
same rows, which is the whole claim: the node decides a call as its instance would.

When they are not the same (somebody wrote to the document behind the node's back), the
instance answers a kept call otherwise than its device was answered. The home is then
shown as faulted and its calls stop being passed on, while another home's go on.
"""

from __future__ import annotations

import contextlib
import hashlib
import http.server
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from micyte.adapters import ed25519, mpi_http
from micyte.adapters.hbi import MemoryBus, Node, Relay, SimBoard, Store, relay, wire
from micyte.adapters.hbi.home import Home, HomeError, dumps, loads, read_from_store
from micyte.adapters.local_policy import LocalDoor
from micyte.adapters.mpi_http.card import SeatCard
from micyte.adapters.mpi_http.client import TransportError
from micyte.core import msl
from micyte.core.crypto import signature
from micyte.core.datum_semantics.engine import IDENTITY_POLICY_TOKEN
from micyte.core.mpi import (
    DONE,
    FULL_OR_OCCUPIED,
    LATER,
    NO_SUCH_DATUM,
    REFUSED,
    Answer,
    Call,
    Cite,
    Datum,
    MpiFormatError,
    Target,
    TupleEdit,
    decode_answer,
    encode_call,
    format_path,
    pack,
    read_head,
    unpack,
)
from micyte.core.mpi.paths import check_of
from micyte.engine import Engine, provision
from micyte.engine.calls import Sender

needs_the_library = unittest.skipUnless(
    wire.available() and ed25519.available(), "a bus's keys need cryptography (micyte[keys])")

BASE = msl.load_base()
BLANK = Datum(tuples=((BASE.field("instant"), ""), (BASE.field("temperature"), "")))
ENTRIES = 16
BUS = (1, 5, 1)
PRINCIPAL = wire.hardware.station_address(BUS)
_CLAIMS = contextlib.ExitStack()


def setUpModule() -> None:
    from micyte.core.datum_ops import field_registry

    _CLAIMS.enter_context(field_registry.instance_namespaces_isolated())


def tearDownModule() -> None:
    _CLAIMS.close()


def define(entries: int = ENTRIES) -> Call:
    return Call("write", Target(None, "run", "4-2-1", entries), None, BLANK)


def reading(value: int) -> Call:
    return Call("edit", Target(None, "cursor"), None, TupleEdit(1, value))


class Counted:
    def __init__(self, name: bytes) -> None:
        self._name, self._count = name, 0

    def __call__(self, octets: int) -> bytes:
        self._count += 1
        return hashlib.sha256(self._name + self._count.to_bytes(4, "big")).digest()[:octets]


# Skipped here, once, for every class beneath: each makes a node, and a node needs the
# library. Said class by class, one class was missed, and where the package is installed
# with no extra its tests failed while the rest were skipped.
@needs_the_library
class _Workshop(unittest.TestCase):
    """An instance with a principal node seated in it and a printer's document beneath
    that seat; the node on a wire in memory; and the printer's fab-mod in its session."""

    def setUp(self) -> None:
        env = mock.patch.dict(os.environ, {IDENTITY_POLICY_TOKEN: "mss_binary_v4"})
        env.start()
        self.addCleanup(env.stop)
        kept = signature._VERIFIER
        signature.install_verifier(ed25519.Ed25519Verifier())
        self.addCleanup(setattr, signature, "_VERIFIER", kept)
        tmp = tempfile.TemporaryDirectory(prefix="micyte_hbi_relay_")
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

        # the instance, the node's seat in it, and a device's home beneath that seat
        db = self.dir / "instance.sqlite3"
        provision.init_store(db, title="Home", draft_base=True, now=1000)
        self.engine = Engine.open(db)
        self.seat = tuple(provision.enrol(self.engine.store, sandbox="workshop",
                                          title="Bus", manager=True).node)
        self.home = self.enrol("Ender")
        self.door = LocalDoor(db)
        self.card = self.card_for(ed25519.SeatKey.make())
        self.up = True
        self.at = self.serve()

        # the node, on its bus
        self.store = Store.make(self.dir / "node.sqlite3", node=BUS, seed=bytes(range(32)))
        self.addCleanup(lambda: self.store.close())
        self.bus, self.now = MemoryBus(), 1000.0
        self.node = Node(self.store, self.bus.port(PRINCIPAL), clock=lambda: self.now,
                         fresh=Counted(b"node"))
        self.relay = Relay(self.store, self.card, self.at)
        self.board = self.fab_mod("0102030405060708", "1-5-1-1-1", self.home)

    # -- the instance's side -----------------------------------------------------------
    def enrol(self, title: str) -> tuple[int, ...]:
        return tuple(provision.enrol(self.engine.store, sandbox="workshop", title=title).node)

    def card_for(self, key: ed25519.SeatKey, *, admit: bool = True) -> SeatCard:
        version, digest = provision.held_library(self.engine.store)
        admitted = self.door.admit(self.seat, key.public()) if admit else self.admitted
        self.admitted = admitted
        return SeatCard(node=self.seat, token="", key=key.seed_text(), door=admitted.door,
                        generation=admitted.generation,
                        library=Cite((), version, check_of(digest)))

    def serve(self) -> str:
        """The instance's door on a socket of this machine. While ``self.up`` is not
        true it answers 503, as a host that is starting does."""
        test = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self) -> None:  # the standard library's name
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length)
                if test.up is not True:
                    status, kind, out = 503, "text/plain", b"not now"
                else:
                    status, kind, out = mpi_http.answer(
                        test.engine, test.door, body=body,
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

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return f"http://127.0.0.1:{server.server_address[1]}"

    def temperatures(self, home: tuple[int, ...] | None = None) -> list:
        """What the instance holds, read as the home's own seat reads it."""
        where = home or self.home
        read = Call("read", Target(where, "run", "4-2-1", ENTRIES))
        answer = self.engine.call(read, sender=Sender(where), grants=LocalDoor.grants)
        return [d.tuples[1][1] for d in answer.datums if d.tuples[1][1] != ""]

    def the_two_copies(self, home: tuple[int, ...] | None = None) -> tuple[dict, dict]:
        where = home or self.home
        return (dict(read_from_store(self.engine.store, where).rows),
                dict(self.store.home(where).rows))

    # -- the bus's side ----------------------------------------------------------------
    def pump(self, times: int = 12) -> None:
        for _ in range(times):
            self.node.step(0.0)

    def order(self, what: str, **body) -> tuple[str, str]:
        made = self.store.order(what, body)
        self.now += 1.1
        self.pump()
        return self.store.order_state(made)

    def fab_mod(self, serial: str, node: str, home: tuple[int, ...]) -> SimBoard:
        # The copy of a home travels as a file: read from the instance, given to the node.
        copy = self.dir / f"{format_path(home)}.home.json"
        copy.write_text(dumps(read_from_store(self.engine.store, home)), encoding="utf-8")
        self.assertEqual(self.order("home", copy=copy.read_text(encoding="utf-8"))[0], "done")
        board = SimBoard(self.bus, bytes.fromhex(serial), fresh=Counted(bytes.fromhex(serial)))
        board.hello()
        self.pump()
        self.assertEqual(self.order("place", serial=serial, key=board.station.key.hex(),
                                    node=node, home=format_path(home))[0], "done")
        board.hear()
        board.join()
        self.pump()
        board.hear()
        board.confirm()
        self.pump()
        board.hear()
        return board

    def say(self, call: Call, board: SimBoard | None = None) -> Answer:
        """A device makes a call on the bus and is answered there."""
        board = board or self.board
        number = board.call(pack(encode_call(call)))
        self.pump()
        (answer,) = [decode_answer(unpack(unit.payload)) for what, unit in board.hear()
                     if what == "answer" and unit.call == number]
        return answer


class TheCopy(_Workshop):
    def test_a_homes_copy_is_read_from_the_instance_and_travels_as_text(self) -> None:
        self.say(define(4))
        self.relay.pass_on()
        copy = read_from_store(self.engine.store, self.home)
        self.assertEqual((copy.path, len(copy.rows)), (self.home, 4))
        self.assertTrue(copy.anchor, "where a reference may resolve travels with the rows")
        again = loads(dumps(copy))
        self.assertEqual((again.path, dict(again.rows), again.anchor),
                         (copy.path, dict(copy.rows), copy.anchor))

    def test_only_a_source_with_a_document_has_a_copy(self) -> None:
        for what, path in {"the node's own sandbox": self.seat, "no node at all": (1, 4, 99, 1),
                           "the instance": (1,)}.items():
            with self.subTest(what), self.assertRaises(HomeError):
                read_from_store(self.engine.store, path)
        for what, text in {"not JSON": "{", "another schema": '{"schema": "x"}',
                           "a sandbox": '{"schema": "micyte.hbi.home.v1", "home": "1-4-2", "rows": []}',
                           "an address twice": '{"schema": "micyte.hbi.home.v1", "home": "1-4-2-1", '
                                               '"rows": [["4-2-1", {}], ["4-2-1", {}]]}'}.items():
            with self.subTest(what), self.assertRaises(HomeError):
                loads(text)


class WhileTheInstanceIsThere(_Workshop):
    def test_what_a_device_wrote_reaches_the_instance_and_the_two_copies_are_the_same(self) -> None:
        self.assertEqual(self.say(define()).status, DONE)
        for value in (2931, 2932, 2933):
            self.assertEqual(self.say(reading(value)).status, DONE)
        self.assertEqual(self.temperatures(), [], "the instance has seen nothing yet")
        self.assertEqual(self.store.owed(), 4)
        self.assertEqual(self.relay.pass_on(), 4)
        self.assertEqual(self.temperatures(), [2931, 2932, 2933])
        self.assertEqual(self.store.owed(), 0)
        self.assertEqual(self.store.said("instance"), "")
        theirs, mine = self.the_two_copies()
        self.assertEqual(theirs, mine, "the node decided each call as its instance did")
        self.assertEqual(len(mine), ENTRIES)

    def test_every_kind_of_call_leaves_the_two_copies_the_same(self) -> None:
        calls = [
            define(),
            reading(2931),
            Call("edit", Target(None, "one", "4-2-9"), None, TupleEdit(1, 7)),
            Call("edit", Target(None, "one", "4-2-3"), None,
                 Datum(tuples=((BASE.field("instant"), 1_700_000_000), (BASE.field("temperature"), 2950)))),
            Call("delete", Target(None, "one", "4-2-16")),
            Call("delete", Target(None, "run", "4-2-14", 2)),
            Call("write", Target(None, "one", "4-2-14"), None, BLANK),
            reading(2932),
        ]
        said = [self.say(call).status for call in calls]
        kept = self.store.owed()
        self.assertEqual(self.relay.pass_on(), kept)
        self.assertEqual(self.store.fault(self.home), "", f"the node answered {said}")
        theirs, mine = self.the_two_copies()
        self.assertEqual(theirs, mine)
        self.assertGreaterEqual(said.count(DONE), 5, said)
        # The copy the node decides the NEXT call on is the one it holds in memory, with
        # what it read of its rows carried from call to call. Both are what was written.
        held = self.node._homes[self.home]
        self.assertEqual(dict(held.rows), mine)
        self.assertIsNotNone(held._datums, "nothing was carried over, so nothing was tested")
        self.assertEqual(held.read(), Home(held.path, dict(held.rows), held.anchor).read())

    def test_a_call_is_the_nodes_own_and_names_the_home_as_its_actor(self) -> None:
        self.say(define())
        self.relay.pass_on()
        head = read_head(unpack(self.relay.client.sent))
        self.assertEqual((head.verb, head.actor, head.target.node), ("write", self.home, None))
        # The device's own frame named nobody, and is not what was sent.
        self.assertNotEqual(self.relay.client.sent, pack(encode_call(define())))

    def test_a_call_the_copy_turned_down_never_reaches_the_instance(self) -> None:
        self.assertEqual(self.say(reading(2931)).status, FULL_OR_OCCUPIED)
        self.assertEqual(self.say(Call("edit", Target(None, "one", "4-2-9"), None,
                                       Datum(tuples=BLANK.tuples))).status, NO_SUCH_DATUM)
        self.assertEqual(self.store.owed(), 0)
        self.assertEqual(self.relay.pass_on(), 0)
        self.assertEqual(self.relay.client.sent, b"", "nothing was sent")

    def test_a_call_on_the_node_itself_is_answered_by_the_instance(self) -> None:
        number = self.board.call(pack(encode_call(Call("read"))))
        self.pump()
        (first,) = [decode_answer(unpack(unit.payload)) for what, unit in self.board.hear()
                    if what == "answer"]
        self.assertEqual(first.status, LATER)
        self.assertEqual(self.relay.pass_on(), 1)
        theirs = self.engine.call(Call("read"), sender=Sender(self.home), grants=LocalDoor.grants)
        self.board.call(pack(encode_call(Call("read"))), number)
        self.pump()
        (again,) = [decode_answer(unpack(unit.payload)) for what, unit in self.board.hear()
                    if what == "answer"]
        self.assertEqual(again.status, theirs.status, "the instance's own answer, the second time")
        self.assertNotEqual(again.status, LATER)

    def test_a_device_whose_home_is_the_nodes_own_sandbox_is_relayed_with_no_actor(self) -> None:
        """§11: such a call is the node's own. Its own seat named as the actor would be
        refused, since an actor is a party seated BELOW the sender."""
        serial = "2122232425262728"
        board = SimBoard(self.bus, bytes.fromhex(serial), fresh=Counted(bytes.fromhex(serial)))
        board.hello()
        self.pump()
        self.assertEqual(self.order("place", serial=serial, key=board.station.key.hex(),
                                    node="1-5-1-2", home=format_path(self.seat))[0], "done")
        for step in (board.join, board.confirm):
            board.hear()
            step()
            self.pump()
        board.hear()
        number = board.call(pack(encode_call(Call("read"))))
        self.pump()
        (first,) = [decode_answer(unpack(unit.payload)) for what, unit in board.hear()
                    if what == "answer"]
        self.assertEqual(first.status, LATER)
        actors = []
        frame = self.relay.client.frame

        def seen(call, **kw):
            actors.append(call.actor)
            return frame(call, **kw)

        with mock.patch.object(self.relay.client, "frame", seen):
            self.assertEqual(self.relay.pass_on(), 1)
        self.assertEqual(actors, [None])
        theirs = self.engine.call(Call("read"), sender=Sender(self.seat), grants=LocalDoor.grants)
        board.call(pack(encode_call(Call("read"))), number)
        self.pump()
        (again,) = [decode_answer(unpack(unit.payload)) for what, unit in board.hear()
                    if what == "answer"]
        self.assertEqual(again, theirs, "what the instance answers its own node")
        self.assertEqual(self.store.fault(self.seat), "")

    def test_two_homes_are_passed_on_in_the_order_their_calls_were_taken(self) -> None:
        other_home = self.enrol("Prusa")
        other = self.fab_mod("1112131415161718", "1-5-1-1-2", other_home)
        self.say(define(), self.board)
        self.say(define(), other)
        self.say(reading(1), self.board)
        self.say(reading(2), other)
        self.say(reading(3), self.board)
        sent = []
        frame = self.relay.client.frame

        def seen(call, **kw):
            sent.append((call.actor, call.verb))
            return frame(call, **kw)

        with mock.patch.object(self.relay.client, "frame", seen):
            self.assertEqual(self.relay.pass_on(), 5)
        self.assertEqual(sent, [(self.home, "write"), (other_home, "write"), (self.home, "edit"),
                                (other_home, "edit"), (self.home, "edit")])
        self.assertEqual((self.temperatures(), self.temperatures(other_home)), ([1, 3], [2]))


class WhileTheInstanceIsNotThere(_Workshop):
    def test_the_device_is_answered_all_the_same_and_the_queue_waits(self) -> None:
        self.up = False
        self.assertEqual(self.say(define()).status, DONE)
        self.assertEqual(self.say(reading(2931)).status, DONE)
        self.assertEqual(self.relay.pass_on(), 0)
        self.assertEqual(self.store.owed(), 2)
        self.assertIn("not reached", self.store.said("instance"))
        self.assertEqual(self.say(reading(2932)).status, DONE, "and it goes on being answered")
        self.up = True
        self.assertEqual(self.relay.pass_on(), 3)
        self.assertEqual(self.temperatures(), [2931, 2932])
        self.assertEqual(self.store.said("instance"), "")

    def test_nothing_is_lost_to_a_power_cut_between_the_two(self) -> None:
        self.up = False
        self.say(define())
        self.say(reading(2931))
        self.store.close()
        self.store = Store(self.dir / "node.sqlite3")
        self.up = True
        self.assertEqual(Relay(self.store, self.card, self.at).pass_on(), 2)
        self.assertEqual(self.temperatures(), [2931])

    def test_an_instance_that_says_later_is_asked_again(self) -> None:
        class Busy:
            asked = 0

            def frame(self, call):
                self.asked += 1
                return Answer(LATER)

        self.say(define())
        busy = Busy()
        self.assertEqual(Relay(self.store, self.card, self.at, client=busy).pass_on(), 0)
        self.assertEqual((busy.asked, self.store.owed()), (1, 1))
        self.assertEqual(self.store.fault(self.home), "", "later is not a refusal")
        self.assertEqual(self.relay.pass_on(), 1)

    def test_a_port_nobody_listens_on_is_not_reached(self) -> None:
        import socket

        spare = socket.socket()
        spare.bind(("127.0.0.1", 0))
        port = spare.getsockname()[1]
        spare.close()
        self.say(define())
        self.assertEqual(Relay(self.store, self.card, f"http://127.0.0.1:{port}").pass_on(), 0)
        self.assertEqual(self.store.owed(), 1)

    def test_an_instance_on_another_machine_is_not_called(self) -> None:
        with self.assertRaises(TransportError):
            Relay(self.store, self.card, "http://192.0.2.7:6200")

    def test_keep_passing_tries_until_it_is_there_and_stops_when_told(self) -> None:
        self.up = False
        self.say(define())
        stop = threading.Event()
        with mock.patch.object(relay, "WAITS", (0.05,)):
            passing = threading.Thread(target=self.relay.keep_passing, args=(stop,), daemon=True)
            passing.start()
            try:
                for _ in range(100):
                    if self.store.said("instance"):
                        break
                    stop.wait(0.02)
                self.assertIn("not reached", self.store.said("instance"))
                self.up = True
                for _ in range(200):
                    if not self.store.owed():
                        break
                    stop.wait(0.02)
                self.assertEqual(self.store.owed(), 0)
            finally:
                stop.set()
                passing.join(timeout=5)
        self.assertFalse(passing.is_alive())


class WhoTheNodeIs(_Workshop):
    def test_a_node_with_another_key_passes_nothing_on(self) -> None:
        self.say(define())
        stranger = self.card_for(ed25519.SeatKey.make(), admit=False)
        self.assertEqual(Relay(self.store, stranger, self.at).pass_on(), 0)
        self.assertEqual(self.store.owed(), 1)
        self.assertIn("not reached", self.store.said("instance"))
        self.assertEqual(self.temperatures(), [])

    def test_its_counter_never_goes_back_when_its_clock_does(self) -> None:
        self.say(define())
        self.assertEqual(self.relay.pass_on(), 1)
        self.say(reading(2931))
        # The board keeps no clock through a power cut: after one, the time is 1970.
        with mock.patch.object(relay.time, "time_ns", return_value=1_000_000):
            self.store.close()
            self.store = Store(self.dir / "node.sqlite3")
            self.assertEqual(Relay(self.store, self.card, self.at).pass_on(), 1)
        self.assertEqual(self.temperatures(), [2931])

    def test_a_principal_node_is_seated_at_a_sandbox(self) -> None:
        with self.assertRaises(MpiFormatError):
            Relay(self.store, SeatCard(node=self.home, token="t", library=self.card.library), self.at)


class TwoCopiesOutOfStep(_Workshop):
    def behind_the_nodes_back(self) -> None:
        """Somebody writes to the home's document at the instance itself."""
        done = self.engine.call(define(), sender=Sender(self.home), grants=LocalDoor.grants)
        self.assertEqual(done.status, DONE)

    def test_the_home_is_shown_as_faulted_and_its_calls_stop(self) -> None:
        self.behind_the_nodes_back()
        self.assertEqual(self.say(define()).status, DONE, "the node's copy held no entry")
        self.assertEqual(self.say(reading(2931)).status, DONE)
        self.assertEqual(self.relay.pass_on(), 0)
        self.assertEqual(self.store.fault(self.home),
                         "the instance answered full or occupied to a call its device was answered done")
        self.assertEqual(self.store.owed(self.home), 2, "it keeps what it has")
        self.assertEqual(self.temperatures(), [], "and the reading after it was not passed on")
        self.assertEqual(self.relay.pass_on(), 0, "nor is it tried again")
        self.assertEqual(self.say(reading(2932)).status, LATER,
                         "the device is told later until a person has put the pair right")

    def test_another_homes_calls_go_on(self) -> None:
        other_home = self.enrol("Prusa")
        other = self.fab_mod("1112131415161718", "1-5-1-1-2", other_home)
        self.behind_the_nodes_back()
        self.say(define(), self.board)
        self.say(define(), other)
        self.say(reading(7), other)
        self.assertEqual(self.relay.pass_on(), 2)
        self.assertTrue(self.store.fault(self.home))
        self.assertEqual(self.store.fault(other_home), "")
        self.assertEqual(self.temperatures(other_home), [7])

    def test_a_person_puts_the_pair_right(self) -> None:
        self.behind_the_nodes_back()
        self.say(define())
        self.say(reading(2931))
        self.relay.pass_on()
        out = self.dir / "aside.jsonl"
        self.assertEqual(self.order("aside", home=format_path(self.home), out=str(out))[0], "done")
        self.assertEqual(len(out.read_text(encoding="utf-8").splitlines()), 2)
        copy = dumps(read_from_store(self.engine.store, self.home))
        self.assertEqual(self.order("home", copy=copy)[0], "done")
        self.assertEqual(self.store.fault(self.home), "")
        self.assertEqual(self.say(reading(2940)).status, DONE)
        self.assertEqual(self.relay.pass_on(), 1)
        self.assertEqual(self.temperatures(), [2940])
        theirs, mine = self.the_two_copies()
        self.assertEqual(theirs, mine)

    def test_a_home_whose_seat_is_gone_is_refused_and_faulted(self) -> None:
        class Refusing:
            def frame(self, call):
                return Answer(REFUSED)

        self.say(define())
        self.assertEqual(Relay(self.store, self.card, self.at, client=Refusing()).pass_on(), 0)
        self.assertEqual(self.store.fault(self.home),
                         "the instance answered refused to a call its device was answered done")


if __name__ == "__main__":
    unittest.main()
