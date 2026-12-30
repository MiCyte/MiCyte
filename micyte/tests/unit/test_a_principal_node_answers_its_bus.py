"""A principal node answers its bus: who is believed, what is answered, what is kept.

``micyte.adapters.hbi.node``, played against boards simulated in memory
(``micyte.adapters.hbi.sim``) on a wire in memory. ``hyphae-bus.md`` in MiCyte/Hardware
is the text, and the octets are held to its vectors elsewhere
(``test_the_bus_adapter_gives_the_hardware_vectors``). This is what the node adds to them:
time, its store, a person's orders, and what it does with a unit once it is believed.

A board is shown, placed, joins, calls and is answered. What must be refused is refused
and nothing is said: a unit sent twice, a unit from another station's address, a join
signed by another key. A call is performed once and answered the same way again, across a
new session and across a power cut. What changed a home is kept for the instance, in
order, and nothing else is. A step the running node cannot finish (a port that is down, a
frame it cannot take) is said and gone past, and a port that is gone stops it.

No board exists. Nothing here has run on one.
"""

from __future__ import annotations

import contextlib
import errno
import hashlib
import io
import json
import sqlite3
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from micyte.adapters.hbi import MemoryBus, Node, SimBoard, Store, StoreError, wire
from micyte.adapters.hbi import node as nodes
from micyte.adapters.hbi import store as stores
from micyte.adapters.hbi.home import Home, dumps
from micyte.adapters.hbi.link import LinkGone
from micyte.core.mpi import (
    DONE,
    FULL_OR_OCCUPIED,
    LATER,
    MALFORMED,
    NO_SUCH_DATUM,
    REFUSED,
    Call,
    Cite,
    Datum,
    MpiFormatError,
    Profile,
    Target,
    TupleEdit,
    decode_answer,
    encode_answer,
    encode_call,
    pack,
    unpack,
)
from micyte.core.mpi import Answer as MpiAnswer

needs_the_library = unittest.skipUnless(
    wire.available(), "a bus's keys need cryptography (micyte[keys])")

BUS = (1, 5, 1)
PRINCIPAL = wire.hardware.station_address(BUS)
GROUP = wire.hardware.group_address(BUS)
HOME = (1, 4, 2, 3)
ANCHOR = frozenset({(3, 1, 1), (3, 1, 2)})
BLANK = Datum(tuples=(("3-1-1", ""), ("3-1-2", "")))
ENTRIES = 8

DEFINE = pack(encode_call(Call("write", Target(None, "run", "4-2-1", ENTRIES), None, BLANK)))
READ_CURSOR = pack(encode_call(Call("read", Target(None, "cursor"))))
PROFILE_READ = pack(encode_call(Call("read")))


#: A datum whose frame takes three units to carry: a value is as long as its writer likes.
LONG = Datum(tuples=(("3-1-1", "v" * 3000), ("3-1-2", "")))

#: The longest integer Python writes in decimal unless its host says otherwise, in digits.
DIGITS = 4300


def an_integer_of(digits: int) -> bytes:
    """A write of an integer of that many digits, as its packed frame. Made with Python's
    bound lifted, since a writer that keeps the bound cannot say such a number at all."""
    kept = sys.get_int_max_str_digits()
    sys.set_int_max_str_digits(0)
    try:
        value = Datum(tuples=(("3-1-1", 10 ** (digits - 1)), ("3-1-2", "")))
        return pack(encode_call(Call("write", Target(None, "one", "4-2-1"), None, value)))
    finally:
        sys.set_int_max_str_digits(kept)


def reading(value: int) -> bytes:
    return pack(encode_call(Call("edit", Target(None, "cursor"), None, TupleEdit(1, value))))


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


class Counted:
    """Fresh values that are never the same twice, and the same from run to run."""

    def __init__(self, name: bytes) -> None:
        self._name, self._count = name, 0

    def __call__(self, octets: int) -> bytes:
        self._count += 1
        return hashlib.sha256(self._name + self._count.to_bytes(4, "big")).digest()[:octets]


class Rounds:
    """Stops a node's ``run`` after so many rounds, and waits for nothing: the stop a
    command sets, for a test that has no second thread to set it from."""

    def __init__(self, rounds: int) -> None:
        self.left, self.waited = rounds, 0

    def is_set(self) -> bool:
        self.left -= 1
        return self.left < 0

    def wait(self, seconds: float) -> None:
        self.waited += 1


# Skipped here, once, for every class beneath: each makes a node, and a node needs the
# library. Said class by class, one class was missed, and where the package is installed
# with no extra its tests failed while the rest were skipped.
@needs_the_library
class _Bus(unittest.TestCase):
    """A node on a wire in memory, with a store in a directory of the test's own."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="micyte_hbi_")
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.store = Store.make(self.dir / "node.sqlite3", node=BUS, seed=bytes(range(32)))
        self.addCleanup(lambda: self.store.close())
        self.bus, self.clock = MemoryBus(), Clock()
        self.node = self.start()

    def start(self) -> Node:
        """Start the node: the first time, or again after its power was cut."""
        for port in [port for port in self.bus.ports if port.address == PRINCIPAL]:
            port.close()
        self.node = Node(self.store, self.bus.port(PRINCIPAL), clock=self.clock,
                         fresh=Counted(b"node %d" % self.store.start), most_waiting=3)
        return self.node

    def power_cut(self) -> Node:
        self.store.close()
        self.store = Store(self.dir / "node.sqlite3")
        return self.start()

    def pump(self, times: int = 12) -> None:
        for _ in range(times):
            self.node.step(0.0)

    def later(self, seconds: float) -> None:
        self.clock.now += seconds
        self.pump()

    def board(self, serial: str, **kw) -> SimBoard:
        return SimBoard(self.bus, bytes.fromhex(serial), fresh=Counted(bytes.fromhex(serial)), **kw)

    def order(self, what: str, **body) -> tuple[str, str]:
        made = self.store.order(what, body)
        self.later(1.1)
        return self.store.order_state(made)

    def give_home(self, home: Home | None = None) -> None:
        self.assertEqual(self.order("home", copy=dumps(home or Home(HOME, {}, ANCHOR)))[0], "done")

    def place(self, board: SimBoard, node: str, home: str = "") -> tuple[str, str]:
        board.hello()
        self.pump()
        said = self.order("place", serial=board.station.serial.hex(), key=board.station.key.hex(),
                          node=node, home=home)
        board.hear()
        return said

    def session(self, board: SimBoard) -> None:
        board.join()
        self.pump()
        self.assertIn(("joined", None), board.hear())
        board.confirm()
        self.pump()
        self.assertEqual([what for what, _ in board.hear()], ["beat"])

    def fab_mod(self, serial: str = "0102030405060708", node: str = "1-5-1-1-1",
                home: str = "1-4-2-3") -> SimBoard:
        """A fab-mod with a place, a home the node holds a copy of, and a session."""
        if len(home.split("-")) == 4 and self.store.home(wire.hardware.parse_path(home)) is None:
            self.give_home(Home(wire.hardware.parse_path(home), {}, ANCHOR))
        board = self.board(serial)
        self.assertEqual(self.place(board, node, home)[0], "done")
        self.session(board)
        return board

    def ask(self, board: SimBoard, frame: bytes, number: int | None = None) -> list[MpiAnswer]:
        """Make a call and return every answer the board was given for it."""
        made = board.call(frame, number)
        self.pump()
        return [decode_answer(unpack(unit.payload)) for what, unit in board.hear()
                if what == "answer" and unit.call == made]

    def status(self, board: SimBoard, frame: bytes, number: int | None = None) -> int:
        answers = self.ask(board, frame, number)
        self.assertEqual(len(answers), 1, "a call is answered, with one answer")
        return answers[0].status

    def cursor(self, board: SimBoard) -> str:
        return self.ask(board, READ_CURSOR)[0].target.address

    def kept(self) -> list[tuple[str, object]]:
        """The calls kept for the instance, oldest first: each one's verb and status."""
        return [(json.loads(one.call)["verb"], one.said) for one in self.store.kept_for(HOME)]


class ItsStore(_Bus):
    def test_it_is_its_owners_alone_and_is_never_made_over_a_file(self) -> None:
        self.assertEqual(stat.S_IMODE(self.store.path.stat().st_mode), 0o600)
        with self.assertRaises(StoreError):
            Store.make(self.store.path, node=BUS, seed=bytes(32))
        with self.assertRaises(StoreError):
            Store(self.dir / "not-there.sqlite3")
        with self.assertRaises(StoreError):
            Store.make(self.dir / "other.sqlite3", node=(1, 5, 1, 1), seed=bytes(32))
        self.assertFalse((self.dir / "other.sqlite3").exists())

    def test_a_start_is_counted_and_written_before_anything_is_sent(self) -> None:
        self.assertEqual(self.store.start, 1, "counted when the node was made, before a tick")
        self.assertEqual(self.bus.carried, [])
        self.pump(1)
        (destination, source, octets), = self.bus.carried
        self.assertEqual((destination, source), (GROUP, PRINCIPAL))
        count, _beat = wire.unpack_group(wire.unpack_unit(octets).payload[:-wire.SIGNATURE_OCTETS])
        self.assertEqual(count, wire.group_count(1, 1))
        self.power_cut()
        self.assertEqual(self.store.start, 2)

    def test_the_bus_beat_goes_out_every_ten_seconds_and_a_restart_is_told(self) -> None:
        board = self.fab_mod(home="")
        board.hear()
        heard = []
        for _ in range(3):
            self.later(wire.BEAT_EVERY)
            board.beat()                  # a station in its session beats as often
            self.pump()
            heard += [said for what, said in board.hear() if what == "beat" and isinstance(said, tuple)]
        self.assertEqual(len(heard), 3)
        counters = [beat.counter for beat, _restarted in heard]
        self.assertEqual(counters, sorted(set(counters)), "each above the last")
        self.assertFalse(any(restarted for _beat, restarted in heard))
        self.power_cut()
        self.pump(1)
        (said,) = [said for what, said in board.hear() if what == "beat"]
        self.assertTrue(said[1], "a count from a later start tells a station to join again")
        self.assertEqual(said[0].counter, 0, "and the bus's beat counts from 0 again")

    def test_a_link_at_another_address_is_refused(self) -> None:
        with self.assertRaises(ValueError):
            Node(self.store, self.bus.port("02:2d:00:00:00:00"), clock=self.clock)


class ABoardIsPlaced(_Bus):
    def test_a_hello_is_shown_by_its_key_for_thirty_seconds(self) -> None:
        board = self.board("e66138a1b2c3d4e5", kind=wire.UNI_MOD)
        board.hello()
        self.pump()
        (serial, key, kind, firmware, behind), = self.store.waiting()
        self.assertEqual((serial.hex(), kind, firmware, behind),
                         ("e66138a1b2c3d4e5", wire.UNI_MOD, "1.0.0", wire.NOBODY))
        self.assertEqual(key, board.station.key)
        self.later(wire.SILENT_AFTER - 2)
        self.assertEqual(len(self.store.waiting()), 1)
        self.later(3)
        self.assertEqual(self.store.waiting(), [], "no hello for thirty seconds: shown no longer")

    def test_no_more_are_shown_than_the_node_chose(self) -> None:
        for serial in ("a1", "a2", "a3", "a4", "a5"):
            self.board(serial * 8).hello()
        self.pump()
        self.assertEqual([serial.hex()[:2] for serial, *_ in self.store.waiting()],
                         ["a3", "a4", "a5"], "the three heard from last")

    def test_a_person_places_it_and_the_board_takes_its_place(self) -> None:
        board = self.board("e66138a1b2c3d4e5", kind=wire.UNI_MOD)
        at = wire.hardware.station_address((1, 5, 1, 1))
        self.assertEqual(self.place(board, "1-5-1-1"), ("done", f"placed at {at}"))
        self.assertEqual((board.station.node, board.station.address), ((1, 5, 1, 1), at))
        self.assertEqual(board.station.principal_key, wire.public_key(bytes(range(32))))
        (placed,) = self.store.boards()
        self.assertEqual((placed.serial, placed.key, placed.node, placed.home, placed.kind),
                         (board.station.serial, board.station.key, (1, 5, 1, 1), None, wire.UNI_MOD))
        self.assertEqual(self.store.waiting(), [])

    def test_a_place_is_refused_and_said_why(self) -> None:
        board = self.board("e66138a1b2c3d4e5")
        board.hello()
        self.pump()
        serial, key = board.station.serial.hex(), board.station.key.hex()
        for why, body in {
            "another key": {"serial": serial, "key": "00" * 32, "node": "1-5-1-1"},
            "another bus": {"serial": serial, "key": key, "node": "1-5-2-1"},
            "the bus's own node": {"serial": serial, "key": key, "node": "1-5-1"},
            "a home the node holds no copy of": {"serial": serial, "key": key,
                                                 "node": "1-5-1-1", "home": "1-4-2-3"},
            "a home that is no home": {"serial": serial, "key": key,
                                       "node": "1-5-1-1", "home": "1-3-2"},
        }.items():
            with self.subTest(why):
                state, said = self.order("place", **body)
                self.assertEqual(state, "refused")
                self.assertTrue(said)
        self.assertEqual(self.store.boards(), [])
        self.assertEqual(board.hear(), [], "and the board was told nothing")
        self.assertIsNone(board.station.node)

    def test_another_board_is_not_placed_where_one_is(self) -> None:
        self.place(self.board("e66138a1b2c3d4e5"), "1-5-1-1")
        state, _said = self.place(self.board("0a0b0c0d0e0f1011"), "1-5-1-1")
        self.assertEqual(state, "refused")
        self.assertEqual([board.serial.hex() for board in self.store.boards()], ["e66138a1b2c3d4e5"])

    def test_a_retired_place_forgets_the_board(self) -> None:
        board = self.fab_mod(home="")
        self.assertEqual(self.order("retire", serial=board.station.serial.hex())[0], "done")
        self.assertEqual(self.store.boards(), [])
        board.beat()
        self.pump()
        self.assertEqual(board.hear(), [], "a station with no place here is answered nothing")
        self.assertEqual(self.order("retire", serial=board.station.serial.hex())[0], "refused")

    def test_an_order_nobody_knows_is_refused(self) -> None:
        self.assertEqual(self.order("reboot")[0], "refused")


class ASession(_Bus):
    def test_a_beat_is_answered_with_its_own_counter(self) -> None:
        board = self.fab_mod(home="")
        board.beat()
        board.beat(wire.FAULT)
        self.pump()
        beats = [wire.unpack_beat(unit.payload) for what, unit in board.hear()
                 if what == "beat" and isinstance(unit, wire.Unit)]
        self.assertEqual(beats, [wire.Beat(1, wire.OK, 0), wire.Beat(2, wire.OK, 0)])
        (placed,) = self.store.boards()
        self.assertEqual(placed.shown, "in session, fault", "what the board says of itself is shown")

    def test_a_unit_sent_twice_is_taken_once(self) -> None:
        board = self.fab_mod()
        frame = board.station.send(wire.Unit(wire.CALL, 7, 0, 1, DEFINE))
        board.put(frame)
        board.put(frame)
        self.pump()
        self.assertEqual(len([1 for what, _ in board.hear() if what == "answer"]), 1)
        self.assertEqual(self.store.owed(), 1)

    def test_a_unit_from_another_stations_address_is_dropped(self) -> None:
        board = self.fab_mod()
        other = self.fab_mod("1112131415161718", "1-5-1-1-2", "")
        destination, _source, octets = board.station.send(wire.Unit(wire.CALL, 7, 0, 1, DEFINE))
        board.put((destination, other.station.address, octets))
        self.pump()
        self.assertEqual((board.hear(), other.hear()), ([], []))
        self.assertEqual(self.store.owed(), 0)

    def test_a_join_signed_by_another_key_is_not_welcomed(self) -> None:
        board = self.fab_mod(home="")
        forger = SimBoard(self.bus, board.station.serial, fresh=Counted(b"forger"))
        forger.station.node = board.station.node          # it says it stands where the board does
        forger.join()
        self.pump()
        self.assertEqual((forger.hear(), forger.dropped), ([], 0), "nothing was said to it")
        board.beat()
        self.pump()
        self.assertEqual([what for what, _ in board.hear()], ["beat"], "and the session stands")

    def test_a_hello_from_a_board_that_holds_a_session_is_not_shown(self) -> None:
        board = self.fab_mod(home="")
        replayed = SimBoard(self.bus, board.station.serial, seed=board.station.seed,
                            fresh=Counted(b"again"))
        replayed.hello()
        self.pump()
        self.assertEqual(self.store.waiting(), [])

    def test_thirty_seconds_of_nothing_ends_it(self) -> None:
        board = self.fab_mod()
        self.later(wire.SILENT_AFTER + 1)
        (placed,) = self.store.boards()
        self.assertEqual(placed.shown, "silent")
        board.hear()
        board.call(DEFINE)
        self.pump()
        self.assertEqual([what for what, _ in board.hear() if what != "beat"], [],
                         "a station with no session is answered nothing")
        self.assertEqual(self.store.owed(), 0)
        self.session(board)
        self.assertEqual(self.store.boards()[0].shown, "in session")
        self.assertEqual(self.status(board, DEFINE), DONE)

    def test_no_session_is_kept_through_a_power_cut_and_every_place_is(self) -> None:
        board = self.fab_mod()
        self.power_cut()
        (placed,) = self.store.boards()
        self.assertEqual((placed.node, placed.home, placed.key, placed.shown),
                         ((1, 5, 1, 1, 1), HOME, board.station.key, ""))
        board.hear()
        board.call(DEFINE)
        self.pump()
        self.assertEqual([what for what, _ in board.hear() if what != "beat"], [])
        self.session(board)
        self.assertEqual(self.status(board, DEFINE), DONE)


class ACall(_Bus):
    def test_it_is_decided_on_the_copy_and_answered(self) -> None:
        board = self.fab_mod()
        self.assertEqual(self.status(board, DEFINE), DONE)
        self.assertEqual(self.cursor(board), "4-2-1")
        self.assertEqual(self.status(board, reading(2931)), DONE)
        self.assertEqual(self.cursor(board), "4-2-2")
        kept = self.store.home(HOME)
        self.assertEqual(len(kept.rows), ENTRIES)
        self.assertEqual(kept.read()[0][4, 2, 1].tuples, (("3-1-1", ""), ("3-1-2", 2931)))

    def test_the_same_call_is_answered_the_same_way_and_performed_once(self) -> None:
        board = self.fab_mod()
        self.status(board, DEFINE)
        number = board.call(reading(2931))
        self.pump()
        board.hear()
        for _again in range(3):
            self.assertEqual(self.status(board, reading(2931), number), DONE)
        self.assertEqual(self.cursor(board), "4-2-2", "one entry was filled, not four")
        self.assertEqual(self.kept(), [("write", DONE), ("edit", DONE)])

    def test_and_so_it_is_in_a_new_session_and_after_a_power_cut(self) -> None:
        board = self.fab_mod()
        self.status(board, DEFINE)
        number = board.call(reading(2931))
        self.pump()
        board.hear()
        self.session(board)
        self.assertEqual(self.status(board, reading(2931), number), DONE)
        self.power_cut()
        self.session(board)
        self.assertEqual(self.status(board, reading(2931), number), DONE)
        self.assertEqual(self.cursor(board), "4-2-2")
        self.assertEqual(len(self.kept()), 2)

    def test_the_same_number_with_another_frame_is_another_call(self) -> None:
        board = self.fab_mod()
        self.status(board, DEFINE)
        number = board.call(reading(2931))
        self.pump()
        board.hear()
        self.assertEqual(self.status(board, reading(2932), number), DONE)
        self.assertEqual(self.cursor(board), "4-2-3")

    def test_a_read_and_a_call_the_copy_turns_down_are_not_kept(self) -> None:
        board = self.fab_mod()
        self.assertEqual(self.status(board, reading(2931)), FULL_OR_OCCUPIED, "no entry is blank yet")
        self.assertEqual(self.status(board, DEFINE), DONE)
        self.assertEqual(self.status(board, pack(encode_call(
            Call("edit", Target(None, "one", "4-2-99"), None, TupleEdit(1, 7))))), NO_SUCH_DATUM)
        self.assertEqual(self.status(board, DEFINE), FULL_OR_OCCUPIED, "the entries are there")
        self.assertEqual(self.status(board, READ_CURSOR), DONE)
        self.assertEqual(self.kept(), [("write", DONE)])
        self.assertEqual(self.cursor(board), "4-2-1", "and nothing but the one write was performed")

    def test_what_is_kept_is_kept_in_the_order_it_was_taken(self) -> None:
        board = self.fab_mod()
        self.status(board, DEFINE)
        for value in (2931, 2932, 2933):
            self.status(board, reading(value))
        kept = self.store.kept_for(HOME)
        self.assertEqual([one.id for one in kept], sorted(one.id for one in kept))
        self.assertEqual([json.loads(one.call).get("body", {}).get("value") for one in kept],
                         [None, 2931, 2932, 2933])
        self.assertEqual({one.station for one in kept}, {(1, 5, 1, 1, 1)})

    def test_a_frame_that_names_an_actor_or_a_node_is_refused(self) -> None:
        board = self.fab_mod()
        self.status(board, DEFINE)
        for what, call in {
            "an actor": Call("edit", Target(None, "cursor"), (1, 4, 2, 4), TupleEdit(1, 1)),
            "a node": Call("edit", Target((1, 4, 2, 4), "cursor"), None, TupleEdit(1, 1)),
            "its own home, named": Call("edit", Target(HOME, "cursor"), None, TupleEdit(1, 1)),
        }.items():
            with self.subTest(what):
                self.assertEqual(self.status(board, pack(encode_call(call))), REFUSED)
        self.assertEqual(self.cursor(board), "4-2-1")
        self.assertEqual(len(self.kept()), 1)

    def test_a_device_with_no_home_makes_no_call(self) -> None:
        board = self.fab_mod(home="")
        self.assertEqual(self.status(board, DEFINE), REFUSED)
        self.assertEqual(self.store.owed(), 0)

    def test_a_frame_that_cannot_be_read_is_malformed(self) -> None:
        board = self.fab_mod()
        for what, frame in {"a version nobody reads": b"\x07\xff\xff", "cut short": DEFINE[:-3],
                            "octets left over": DEFINE + b"\xff\xff"}.items():
            with self.subTest(what):
                self.assertEqual(self.status(board, frame), MALFORMED)
        self.assertEqual(self.store.owed(), 0)

    def test_a_call_that_carries_no_frame_is_dropped(self) -> None:
        board = self.fab_mod()
        board.put(board.station.send(wire.Unit(wire.CALL, 3, 0, 1, b"")))
        self.pump()
        self.assertEqual(board.hear(), [])

    def test_a_call_on_the_node_itself_waits_for_the_instance(self) -> None:
        board = self.fab_mod()
        self.assertEqual(self.status(board, PROFILE_READ), LATER)
        self.assertEqual(self.kept(), [("read", None)], "kept, and decided by nobody yet")
        self.assertEqual(self.status(board, PROFILE_READ, board.number), LATER)
        self.assertEqual(len(self.kept()), 1, "sent again, it is not kept twice")

    def test_a_long_call_arrives_in_parts_and_so_does_its_answer(self) -> None:
        board = self.fab_mod()
        frame = pack(encode_call(Call("write", Target(None, "one", "4-2-1"), None, LONG)))
        self.assertEqual(len(wire.cut(wire.CALL, 1, frame)), 3)
        self.assertEqual(self.status(board, frame), DONE)
        board.call(pack(encode_call(Call("read", Target(None, "one", "4-2-1")))))
        self.pump()
        parts = [unit for what, unit in board.hear() if what == "answer"]
        self.assertEqual([(part.part, part.parts) for part in parts], [(0, 3), (1, 3), (2, 3)])
        answer = decode_answer(unpack(wire.join(parts)))
        self.assertEqual((answer.status, answer.datums), (DONE, (LONG,)))

    def test_a_part_out_of_order_drops_the_frame(self) -> None:
        board = self.fab_mod()
        units = wire.cut(wire.CALL, 9, pack(encode_call(
            Call("write", Target(None, "one", "4-2-1"), None, LONG))))
        for unit in (units[0], units[2], units[1]):
            board.put(board.station.send(unit))
        self.pump()
        self.assertEqual([what for what, _ in board.hear() if what == "answer"], [])
        self.assertEqual(self.store.owed(), 0)

    def test_a_call_its_store_would_not_hold_is_malformed_and_nothing_is_written(self) -> None:
        """The copy is judged by the function the instance's store judges with
        (``micyte.core.mss.invariants``), and a title holds 64 characters."""
        board = self.fab_mod()

        def titled(characters: int) -> bytes:
            return pack(encode_call(Call("write", Target(None, "one", "4-2-1"), None,
                                         Datum(tuples=BLANK.tuples, title="t" * characters))))

        self.assertEqual(self.status(board, titled(65)), MALFORMED)
        self.assertEqual((self.store.owed(), self.store.home(HOME).rows), (0, {}))
        self.assertEqual(self.status(board, titled(64)), DONE)
        self.assertEqual(len(self.kept()), 1)

    def test_an_integer_too_long_to_write_is_malformed_and_the_bus_goes_on(self) -> None:
        """A frame puts no bound on an integer, and Python writes one in decimal only up
        to a length its host sets. A longer one is no value a row holds: it is malformed
        where the call is read, on the copy as at the instance's door, and the node that
        took it is still there for the next call. The bound is the process's, so it is set
        here and not assumed."""
        kept = sys.get_int_max_str_digits()
        sys.set_int_max_str_digits(DIGITS)
        self.addCleanup(sys.set_int_max_str_digits, kept)
        board = self.fab_mod()
        self.assertEqual(self.status(board, an_integer_of(DIGITS + 1)), MALFORMED)
        self.assertEqual((self.store.owed(), self.store.home(HOME).rows), (0, {}))
        self.assertEqual(self.status(board, an_integer_of(DIGITS)), DONE,
                         "the longest one that is written is a value")
        self.assertEqual(len(self.kept()), 1)

    def test_a_store_that_has_lost_a_homes_copy_answers_later(self) -> None:
        """No order takes a copy away, so this is a store somebody has damaged. The node
        does not fall over, performs nothing, and decides the call once a copy is back."""
        board = self.fab_mod()
        damaged = sqlite3.connect(self.store.path)
        damaged.execute("DELETE FROM homes")
        damaged.commit()
        damaged.close()
        self.power_cut()
        self.session(board)
        self.assertEqual(self.status(board, DEFINE), LATER)
        self.assertIsNone(self.store.remembered((1, 5, 1, 1, 1)))
        self.give_home()
        self.assertEqual(self.status(board, DEFINE, board.number), DONE,
                         "the same call is decided once the copy is here")

    def test_a_store_with_no_room_answers_full_and_performs_nothing(self) -> None:
        board = self.fab_mod()
        self.status(board, DEFINE)
        with mock.patch.object(stores, "MOST_CALLS", 2):
            self.assertEqual(self.status(board, reading(2931)), DONE)
            self.assertEqual(self.status(board, reading(2932)), FULL_OR_OCCUPIED)
            self.assertEqual(self.cursor(board), "4-2-2", "the second reading was not written")
            self.assertEqual(len(self.kept()), 2)
            self.assertEqual(self.status(board, PROFILE_READ), FULL_OR_OCCUPIED)
        with mock.patch.object(stores, "MOST_OCTETS", 1):
            self.assertEqual(self.status(board, reading(2933)), FULL_OR_OCCUPIED)
        self.assertEqual(self.status(board, reading(2934), board.number), DONE,
                         "full is not remembered: the same call is performed when there is room")
        self.assertEqual(self.cursor(board), "4-2-3")

    def test_a_home_in_fault_is_answered_later_until_it_is_put_right(self) -> None:
        board = self.fab_mod()
        self.status(board, DEFINE)
        self.store.set_fault(HOME, "the instance answered refused")
        self.assertEqual(self.status(board, reading(2931)), LATER)
        self.assertEqual(self.status(board, READ_CURSOR), LATER)
        self.assertEqual(len(self.kept()), 1, "nothing was performed")
        # A new copy is not taken beside calls performed on the old one.
        state, said = self.order("home", copy=dumps(Home(HOME, {}, ANCHOR)))
        self.assertEqual(state, "refused")
        self.assertIn("1 call(s) are kept", said)
        out = self.dir / "aside.jsonl"
        self.assertEqual(self.order("aside", home="1-4-2-3", out=str(out)),
                         ("done", f"1 call(s) set aside in {out}"))
        self.assertEqual(stat.S_IMODE(out.stat().st_mode), 0o600)
        (line,) = out.read_text(encoding="utf-8").splitlines()
        aside = json.loads(line)
        self.assertEqual((aside["home"], aside["station"], aside["answered"], aside["call"]["verb"]),
                         ("1-4-2-3", "1-5-1-1-1", "done", "write"))
        self.assertEqual(self.order("aside", home="1-4-2-3", out=str(self.dir / "again.jsonl"))[0],
                         "refused", "nothing is kept for that home now")
        self.assertFalse((self.dir / "again.jsonl").exists())
        self.give_home()
        self.assertEqual(self.store.fault(HOME), "")
        self.assertEqual(self.status(board, DEFINE), DONE, "decided on the new copy")
        state, said = self.order("aside", home="1-4-2-3", out=str(out))
        self.assertEqual(state, "refused", "never over a file that is there")
        self.assertEqual(len(self.kept()), 1, "and the call stays kept")
        self.assertEqual(len(out.read_text(encoding="utf-8").splitlines()), 1)

    def test_a_home_that_is_a_sandbox_holds_no_datum(self) -> None:
        board = self.fab_mod(home="1-4-2")
        self.assertEqual(self.status(board, DEFINE), NO_SUCH_DATUM)
        self.assertEqual(self.status(board, READ_CURSOR), NO_SUCH_DATUM)
        self.assertEqual(self.status(board, PROFILE_READ), LATER)
        self.assertEqual([(json.loads(one.call)["verb"], one.said)
                          for one in self.store.kept_for((1, 4, 2))], [("read", None)])


    def test_at_a_sandbox_too_a_frame_that_names_an_actor_or_a_node_is_refused(self) -> None:
        """A call on the node itself is the one kind a sandbox home passes on, as the
        node's own seat. Named for another node it would be the node's seat acting
        there on a device's word."""
        board = self.fab_mod(home="1-4-2")
        for what, call in {
            "an actor": Call("read", Target(), (1, 4, 2, 4)),
            "a node": Call("read", Target((1, 4, 2, 4))),
            "a node, to write": Call("write", Target((1, 4, 2, 4)), None,
                                     Profile(Cite((), (1, 4, 2, 1, 1), 7), 0, "theirs")),
            "its own home, named": Call("read", Target((1, 4, 2))),
        }.items():
            with self.subTest(what):
                self.assertEqual(self.status(board, pack(encode_call(call))), REFUSED)
        self.assertEqual(self.store.owed(), 0, "none of them is kept for the instance")


class AStepThatCannotBeFinished(_Bus):
    """``Node.run`` is what the command runs. One step that fails must not end the bus
    for every other board, and must not be quiet either."""

    def run_for(self, rounds: int) -> tuple[Rounds, str]:
        """Run the node as its command does for that many rounds. Returns the stop it
        was given and what the node wrote to its own output."""
        stop, said = Rounds(rounds), io.StringIO()
        with contextlib.redirect_stderr(said):
            self.node.run(stop)
        return stop, said.getvalue()

    def down(self):
        """The node's port, unable to send: what a cable pulled from it does."""
        return mock.patch.object(self.node.link, "send",
                                 side_effect=OSError(errno.ENETDOWN, "Network is down"))

    def test_a_port_that_is_down_is_said_and_the_node_goes_on(self) -> None:
        board = self.fab_mod()
        self.assertEqual(self.status(board, DEFINE), DONE)
        self.clock.now += wire.BEAT_EVERY
        with self.down():
            stop, said = self.run_for(3)
        self.assertEqual(self.node._troubles, 1, "one beat was due, and one beat was lost")
        self.assertEqual(stop.waited, 1)
        self.assertEqual(said.count("a step could not be finished"), 1)
        self.assertIn("Network is down", said)
        self.assertEqual(self.store.said("bus"), "1 step(s) could not be finished since the "
                         "node started; the last: OSError: [Errno 100] Network is down")
        # The port is back. The node was never stopped, and the board's session is its own.
        board.hear()
        self.assertEqual(self.status(board, reading(2931)), DONE)
        self.clock.now += wire.BEAT_EVERY
        self.run_for(2)
        self.assertIn("beat", [what for what, _ in board.hear()])

    def test_a_frame_the_node_cannot_take_is_dropped_and_sent_again_is_answered(self) -> None:
        board = self.fab_mod()
        with mock.patch.object(self.node, "_called", side_effect=RuntimeError("a fault of ours")):
            made = board.call(DEFINE)
            _stop, said = self.run_for(3)
        self.assertEqual(board.hear(), [], "nothing is answered for it")
        self.assertIn("RuntimeError: a fault of ours", said)
        self.assertIn("RuntimeError: a fault of ours", self.store.said("bus"))
        self.assertEqual(self.store.owed(), 0)
        # The device sends it again, as it does any call that was not answered (§10).
        self.assertEqual(self.status(board, DEFINE, made), DONE)

    def test_a_frame_that_cannot_be_taken_does_not_hold_back_what_is_due(self) -> None:
        board = self.fab_mod()
        self.clock.now += wire.BEAT_EVERY
        with mock.patch.object(self.node, "hear", side_effect=RuntimeError("again")):
            self.run_for(1)
        self.assertIn("beat", [what for what, _ in board.hear()],
                      "the bus's beat went out in the round that could hear nothing")

    def test_a_call_down_that_a_dead_port_loses_is_sent_again_in_its_own_time(self) -> None:
        board = self.fab_mod()
        number = self.node.call(HOME, ACallDownToADevice.ORDER)
        board.hear()
        self.clock.now += wire.AGAIN_AFTER + 0.1
        with self.down():
            self.run_for(3)
        self.assertEqual(self.node._troubles, 1, "it was due once, and was lost once")
        # Two seconds on the port is back, and it goes out again under the same number.
        self.clock.now += wire.AGAIN_AFTER + 0.1
        self.run_for(1)
        (unit,) = [unit for what, unit in board.hear() if what == "call"]
        self.assertEqual((unit.call, unit.payload), (number, ACallDownToADevice.ORDER))

    def test_the_store_is_told_no_more_often_than_every_ten_seconds(self) -> None:
        self.fab_mod()
        with mock.patch.object(self.node, "hear", side_effect=RuntimeError("again")):
            _stop, said = self.run_for(5)
            self.assertEqual(self.node._troubles, 5)
            self.assertTrue(self.store.said("bus").startswith("1 step(s)"), self.store.said("bus"))
            self.assertEqual(said.count("a step could not be finished"), 1, "one line a reason")
            self.clock.now += nodes.TROUBLE_SAID_EVERY
            self.run_for(1)
        self.assertTrue(self.store.said("bus").startswith("6 step(s)"), self.store.said("bus"))

    def test_a_port_that_is_gone_stops_the_node(self) -> None:
        gone = LinkGone(errno.ENODEV, "eth0 is no longer a port of this machine")
        with mock.patch.object(self.node.link, "receive", side_effect=gone), \
                self.assertRaises(LinkGone):
            self.node.run(Rounds(3))
        self.assertEqual(self.node._troubles, 0)

    def test_a_new_start_says_nothing_of_the_last(self) -> None:
        with self.down():
            self.clock.now += wire.BEAT_EVERY
            self.run_for(1)
        self.assertTrue(self.store.said("bus"))
        self.power_cut()
        self.assertEqual(self.store.said("bus"), "")

    def test_a_board_placed_while_the_port_is_down_is_told_when_it_is_placed_again(self) -> None:
        board = self.board("0102030405060708")
        board.hello()
        self.pump()
        with self.down():
            state, said = self.order("place", serial=board.station.serial.hex(),
                                     key=board.station.key.hex(), node="1-5-1-1")
        at = wire.hardware.station_address((1, 5, 1, 1))
        self.assertEqual((state, said), ("done", (
            f"its place at {at} is kept, but the board was not told (Network is down). "
            "It will be shown waiting again: place it again")))
        self.assertEqual(board.hear(), [])
        self.assertEqual(self.store.waiting(), [], "its place is kept, so it waits no longer")
        # It goes on saying hello, is shown again, and is told when it is placed again.
        self.assertEqual(self.place(board, "1-5-1-1"), ("done", f"placed at {at}"))
        self.session(board)


class AFileInPieces(_Bus):
    def setUp(self) -> None:
        super().setUp()
        self.octets = bytes(range(256)) * 12                      # 3072 octets: three pieces
        self.digest = hashlib.sha256(self.octets).digest()
        self.file = self.dir / "job.gcode"
        self.file.write_bytes(self.octets)

    def fetch(self, board: SimBoard, digest: bytes, offset: int) -> wire.Piece:
        board.fetch(digest, offset)
        self.pump()
        (piece,) = [wire.unpack_piece(unit.payload) for what, unit in board.hear() if what == "piece"]
        return piece

    def keep(self, home: str = "1-4-2-3") -> tuple[str, str]:
        return self.order("file", digest=self.digest.hex(), path=str(self.file), home=home)

    def test_a_device_fetches_the_file_given_for_its_home(self) -> None:
        board = self.fab_mod()
        self.assertEqual(self.keep(), ("done", "3072 octets are kept"))
        got, offset = b"", 0
        while offset < len(self.octets):
            piece = self.fetch(board, self.digest, offset)
            self.assertEqual((piece.state, piece.offset, piece.total), (wire.HERE, offset, 3072))
            self.assertLessEqual(len(piece.data), wire.PIECE_DATA_MAX)
            got += piece.data
            offset += len(piece.data)
        self.assertEqual(got, self.octets)
        self.assertEqual(self.fetch(board, self.digest, 3072).data, b"", "past its end: no octets")

    def test_a_file_nobody_gave_is_unknown(self) -> None:
        board = self.fab_mod()
        self.assertEqual(self.fetch(board, bytes(32), 0).state, wire.UNKNOWN)

    def test_a_file_given_for_another_home_is_not_yours(self) -> None:
        board = self.fab_mod()
        self.give_home(Home((1, 4, 2, 4), {}, ANCHOR))
        self.keep("1-4-2-4")
        piece = self.fetch(board, self.digest, 0)
        self.assertEqual((piece.state, piece.data), (wire.NOT_YOURS, b""))

    def test_a_file_that_is_not_what_its_digest_names_is_never_given_out(self) -> None:
        board = self.fab_mod()
        self.keep()
        self.assertEqual(self.order("file", digest=bytes(32).hex(), path=str(self.file),
                                    home="1-4-2-3")[0], "refused")
        self.power_cut()                                       # nothing of it is in memory
        self.session(board)
        self.file.write_bytes(self.octets[:-1] + b"\x00")       # changed where it lies
        piece = self.fetch(board, self.digest, 0)
        self.assertEqual((piece.state, piece.data), (wire.LATER, b""))
        self.file.unlink()
        self.assertEqual(self.fetch(board, self.digest, 0).state, wire.LATER)


class ACallDownToADevice(_Bus):
    """The instance's call at a device's home, sent to the station whose home it is. No
    door leads here yet: this is the method a door will call."""

    ORDER = pack(encode_call(Call("read", Target(HOME, "one", "4-2-1"))))

    def test_it_reaches_the_device_and_its_answer_comes_back(self) -> None:
        board = self.fab_mod()
        number = self.node.call(HOME, self.ORDER)
        self.assertIsNotNone(number)
        (unit,) = [unit for what, unit in board.hear() if what == "call"]
        self.assertEqual((unit.call, unit.payload), (number, self.ORDER))
        self.assertIsNone(self.node.answered(HOME, number), "not answered yet")
        board.beat()
        self.pump()
        (beat,) = [wire.unpack_beat(unit.payload) for what, unit in board.hear() if what == "beat"]
        self.assertEqual((beat.counter, beat.held), (1, 1), "one call is held for this station")
        said = pack(encode_answer(MpiAnswer(DONE)))
        board.answer(number, said)
        self.pump()
        self.assertEqual(self.node.answered(HOME, number), said)
        self.assertIsNone(self.node.answered(HOME, number), "an answer is given once")

    def test_it_is_sent_again_after_two_seconds_with_the_same_number(self) -> None:
        board = self.fab_mod()
        number = self.node.call(HOME, self.ORDER)
        board.hear()
        self.later(wire.AGAIN_AFTER + 0.1)
        (unit,) = [unit for what, unit in board.hear() if what == "call"]
        self.assertEqual((unit.call, unit.payload), (number, self.ORDER))

    def test_a_device_that_holds_no_session_is_not_there_to_take_it(self) -> None:
        board = self.fab_mod()
        self.later(wire.SILENT_AFTER + 1)
        self.assertIsNone(self.node.call(HOME, self.ORDER))
        self.session(board)
        number = self.node.call(HOME, self.ORDER)
        self.later(wire.SILENT_AFTER + 1)
        self.assertEqual(decode_answer(unpack(self.node.answered(HOME, number))).status, LATER,
                         "it went silent before it answered")

    def test_a_home_two_devices_share_names_no_one_station(self) -> None:
        self.fab_mod()
        self.fab_mod("1112131415161718", "1-5-1-1-2")
        with self.assertRaises(MpiFormatError):
            self.node.call(HOME, self.ORDER)
        with self.assertRaises(MpiFormatError):
            self.node.call((1, 4, 2, 9), self.ORDER)


if __name__ == "__main__":
    unittest.main()
