"""A principal node is made, run and tended from the command line.

``python -m micyte.adapters.hbi`` and ``micyte.adapters.hbi.link``. A person makes the
node's store, reads the address its bus port must answer at, and from then on tends it
with commands that leave an order for the running node: one process speaks on the bus.

The node here runs on a wire in memory, so that every command is seen to do its work with
no port to open. The port itself is held to what can be seen without the right to open a
packet socket: it refuses a port at another address and says how to set it, and it never
changes one. ``test_a_principal_node_runs_on_a_wire`` opens a real one.
"""

from __future__ import annotations

import contextlib
import errno
import hashlib
import io
import json
import os
import stat
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from micyte.adapters.hbi import (
    LinkError,
    LinkGone,
    MemoryBus,
    Node,
    PacketLink,
    SimBoard,
    Store,
    wire,
)
from micyte.adapters.hbi import link as links
from micyte.adapters.hbi.__main__ import main
from micyte.adapters.hbi.home import Home, dumps, loads
from micyte.core import msl
from micyte.core.datum_semantics.engine import IDENTITY_POLICY_TOKEN
from micyte.core.mpi import DONE, Call, Datum, Target, decode_answer, encode_call, pack, unpack
from micyte.engine import Engine, provision

needs_the_library = unittest.skipUnless(
    wire.available(), "a bus's keys need cryptography (micyte[keys])")

BUS = (1, 5, 1)
PRINCIPAL = wire.hardware.station_address(BUS)
HOME = (1, 4, 2, 3)
ANCHOR = frozenset({(3, 1, 1), (3, 1, 2)})
BLANK = Datum(tuples=(("3-1-1", ""), ("3-1-2", "")))
_CLAIMS = contextlib.ExitStack()


def setUpModule() -> None:
    from micyte.core.datum_ops import field_registry

    _CLAIMS.enter_context(field_registry.instance_namespaces_isolated())


def tearDownModule() -> None:
    _CLAIMS.close()


def run(*argv: object) -> tuple[int, str, str]:
    """Run the command line. Returns its exit status, what it printed and what it said."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            status = main([str(arg) for arg in argv])
        except SystemExit as stop:
            status = int(stop.code or 0)
    return status, out.getvalue(), err.getvalue()


# Skipped here, once, for every class beneath: each makes a node, and a node needs the
# library. Said class by class, one class was missed, and where the package is installed
# with no extra its tests failed while the rest were skipped.
@needs_the_library
class _Desk(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="micyte_hbi_cli_")
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.path = self.dir / "node.sqlite3"


class AStoreIsMade(_Desk):
    def test_init_makes_it_for_its_owner_and_says_what_a_person_needs(self) -> None:
        status, out, err = run("init", "--store", self.path, "--node", "1-5-1")
        self.assertEqual((status, err), (0, ""))
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
        store = Store(self.path)
        self.addCleanup(store.close)
        self.assertEqual((store.node, store.start, len(store.seed)), (BUS, 0, 32))
        self.assertIn(PRINCIPAL, out)
        self.assertIn(wire.fingerprint(wire.public_key(store.seed)), out)
        self.assertNotIn(store.seed.hex(), out, "the key is never printed")
        self.assertIn("whoever holds the file can speak as this node", out)

    def test_two_stores_do_not_share_a_key(self) -> None:
        run("init", "--store", self.path, "--node", "1-5-1")
        run("init", "--store", self.dir / "other.sqlite3", "--node", "1-5-1")
        one, other = Store(self.path), Store(self.dir / "other.sqlite3")
        self.addCleanup(one.close)
        self.addCleanup(other.close)
        self.assertNotEqual(one.seed, other.seed)

    def test_it_is_never_made_over_a_file_or_for_a_node_that_is_no_bus(self) -> None:
        self.assertEqual(run("init", "--store", self.path, "--node", "1-5-1")[0], 0)
        kept = self.path.read_bytes()
        status, _out, err = run("init", "--store", self.path, "--node", "1-5-1")
        self.assertEqual(status, 1)
        self.assertIn("refused", err)
        self.assertEqual(self.path.read_bytes(), kept)
        for node in ("1-5-1-1", "1-4-2", "nowhere"):
            with self.subTest(node):
                where = self.dir / f"{node}.sqlite3"
                self.assertEqual(run("init", "--store", where, "--node", node)[0], 1)
                self.assertFalse(where.exists())

    def test_address_says_what_the_bus_port_must_answer_at(self) -> None:
        run("init", "--store", self.path, "--node", "1-5-1")
        self.assertEqual(run("address", "--store", self.path), (0, PRINCIPAL + "\n", ""))

    def test_a_command_on_a_store_that_is_not_there_is_refused(self) -> None:
        for command in (("address",), ("show",), ("waiting",), ("retire", "--serial", "00" * 8)):
            with self.subTest(command):
                status, _out, err = run(*command, "--store", self.dir / "none.sqlite3")
                self.assertEqual(status, 1)
                self.assertIn("refused", err)

    def test_an_order_waits_for_the_node_and_says_so(self) -> None:
        run("init", "--store", self.path, "--node", "1-5-1")
        status, out, err = run("retire", "--store", self.path, "--serial", "0102030405060708",
                               "--wait", "0.3")
        self.assertEqual((status, out), (2, ""))
        self.assertIn("is it running?", err)
        store = Store(self.path)
        self.addCleanup(store.close)
        self.assertEqual([(order.what, order.body) for order in store.orders()],
                         [("retire", {"serial": "0102030405060708"})], "and the order is kept")


class ACopyOfAHome(_Desk):
    def setUp(self) -> None:
        super().setUp()
        env = mock.patch.dict(os.environ, {IDENTITY_POLICY_TOKEN: "mss_binary_v4"})
        env.start()
        self.addCleanup(env.stop)
        self.db = self.dir / "instance.sqlite3"
        provision.init_store(self.db, title="Home", draft_base=True, now=1000)
        store = Engine.open(self.db).store
        provision.enrol(store, sandbox="workshop", title="Bus", manager=True)
        self.home = tuple(provision.enrol(store, sandbox="workshop", title="Ender").node)

    def test_it_is_written_from_an_instances_store_and_never_over_a_file(self) -> None:
        out = self.dir / "ender.home.json"
        where = "-".join(map(str, self.home))
        status, said, err = run("home", "--instance", self.db, "--node", where, "--out", out)
        self.assertEqual((status, err), (0, ""))
        self.assertIn(f"a copy of {where}: 0 rows", said)
        copy = loads(out.read_text(encoding="utf-8"))
        self.assertEqual(copy.path, self.home)
        self.assertTrue(copy.anchor)
        kept = out.read_bytes()
        self.assertEqual(run("home", "--instance", self.db, "--node", where, "--out", out)[0], 1)
        self.assertEqual(out.read_bytes(), kept)

    def test_a_node_that_is_no_source_has_no_copy(self) -> None:
        status, _said, err = run("home", "--instance", self.db, "--node", "1-4-9-9",
                                 "--out", self.dir / "none.json")
        self.assertEqual(status, 1)
        self.assertIn("refused", err)
        self.assertFalse((self.dir / "none.json").exists())

    def test_the_command_says_which_of_its_two_uses_is_meant(self) -> None:
        for argv in (("home",), ("home", "--instance", self.db),
                     ("home", "--store", self.path), ("home", "--copy", "x"),
                     ("home", "--instance", self.db, "--node", "1-4-2-1", "--out", "o",
                      "--store", self.path, "--copy", "x")):
            with self.subTest(argv):
                self.assertEqual(run(*argv)[0], 2)


class TheNodeIsTended(_Desk):
    """Every command that leaves an order, with a node running on a wire in memory."""

    def setUp(self) -> None:
        super().setUp()
        self.assertEqual(run("init", "--store", self.path, "--node", "1-5-1")[0], 0)
        self.store = Store(self.path)
        self.bus = MemoryBus()
        self.now = 1000.0
        self.node = Node(self.store, self.bus.port(PRINCIPAL), clock=lambda: self.now)
        self.stop = threading.Event()
        self.running = threading.Thread(target=self.keep_running, daemon=True)
        self.running.start()
        self.addCleanup(self.store.close)
        self.addCleanup(self.running.join, 5)
        self.addCleanup(self.stop.set)
        self.copy = self.dir / "home.json"
        self.copy.write_text(dumps(Home(HOME, {}, ANCHOR)), encoding="utf-8")

    def keep_running(self) -> None:
        while not self.stop.is_set():
            self.node.step(0.0)
            self.now += 0.1                      # the node's seconds, ten times as fast
            time.sleep(0.002)

    def settle(self) -> None:
        time.sleep(0.1)

    def waiting_board(self, serial: str = "0102030405060708") -> SimBoard:
        board = SimBoard(self.bus, bytes.fromhex(serial))
        board.hello()
        self.settle()
        return board

    def test_a_board_is_seen_placed_by_its_fingerprint_and_shown(self) -> None:
        board = self.waiting_board()
        status, out, _err = run("waiting", "--store", self.path)
        mark = wire.fingerprint(board.station.key)
        self.assertEqual(status, 0)
        self.assertIn("0102030405060708", out)
        self.assertIn(f"fingerprint {mark}", out)
        self.assertIn("fab-mod", out)

        status, _out, err = run("place", "--store", self.path, "--serial", "0102030405060708",
                                "--fingerprint", "0000-0000-0000-0000", "--node", "1-5-1-1-1")
        self.assertEqual(status, 1)
        self.assertIn("Read the fingerprint on the board itself", err)

        status, out, err = run("place", "--store", self.path, "--serial", "0102030405060708",
                               "--fingerprint", mark, "--node", "1-5-1-1-1",
                               "--home", "1-4-2-3", "--copy", self.copy)
        self.assertEqual((status, err), (0, ""), out)
        self.assertIn("a copy of 0 rows is kept", out)
        self.assertIn(f"placed at {wire.hardware.station_address((1, 5, 1, 1, 1))}", out)
        self.settle()
        self.assertIn(("placed", (1, 5, 1, 1, 1)), board.hear())

        board.join()
        self.settle()
        board.hear()
        board.confirm()
        self.settle()
        board.hear()
        number = board.call(pack(encode_call(
            Call("write", Target(None, "run", "4-2-1", 4), None, BLANK))))
        self.settle()
        (answer,) = [decode_answer(unpack(unit.payload)) for what, unit in board.hear()
                     if what == "answer" and unit.call == number]
        self.assertEqual(answer.status, DONE)

        status, out, _err = run("show", "--store", self.path)
        self.assertEqual(status, 0)
        self.assertIn("1 board(s) with a place", out)
        self.assertIn("1-5-1-1-1", out)
        self.assertIn("in session", out)
        self.assertIn("home 1-4-2-3: 4 rows, 1 call(s) kept", out)
        self.assertIn("1 call(s) kept for the instance", out)
        self.assertEqual(run("waiting", "--store", self.path)[1], "no board is waiting\n")

        aside = self.dir / "aside.jsonl"
        status, out, _err = run("aside", "--store", self.path, "--home", "1-4-2-3", "--out", aside)
        self.assertEqual(status, 0, out)
        self.assertEqual(json.loads(aside.read_text(encoding="utf-8"))["call"]["verb"], "write")

        status, out, _err = run("retire", "--store", self.path, "--serial", "0102030405060708")
        self.assertEqual((status, out), (0, "its place is retired\n"))
        self.assertIn("0 board(s) with a place", run("show", "--store", self.path)[1])

    def test_a_file_is_kept_beside_the_store_under_its_digest(self) -> None:
        self.assertEqual(run("home", "--store", self.path, "--copy", self.copy)[0], 0)
        job = self.dir / "job.gcode"
        job.write_bytes(b"G28\n" * 500)
        digest = hashlib.sha256(job.read_bytes()).hexdigest()
        status, out, err = run("file", job, "--store", self.path, "--home", "1-4-2-3")
        self.assertEqual((status, err), (0, ""))
        self.assertIn(f"sha-256 {digest}", out)
        self.assertIn("2000 octets are kept", out)
        kept = self.dir / "node.sqlite3.files" / digest
        self.assertEqual(kept.read_bytes(), job.read_bytes())
        self.assertEqual(stat.S_IMODE(kept.parent.stat().st_mode), 0o700)
        self.assertEqual(self.store.file(bytes.fromhex(digest)), (HOME, 2000, str(kept.resolve())))

    def test_what_the_node_refuses_is_said_and_the_command_fails(self) -> None:
        status, _out, err = run("retire", "--store", self.path, "--serial", "0102030405060708")
        self.assertEqual(status, 1)
        self.assertIn("refused: no board of that serial has a place here", err)
        status, _out, err = run("aside", "--store", self.path, "--home", "1-4-2-3",
                                "--out", self.dir / "none.jsonl")
        self.assertEqual(status, 1)
        self.assertIn("no call is kept for that home", err)
        self.copy.write_text("{}", encoding="utf-8")
        status, _out, err = run("home", "--store", self.path, "--copy", self.copy)
        self.assertEqual(status, 1)
        self.assertIn("not a home's copy", err)


class TheBusPort(unittest.TestCase):
    def test_a_frame_is_the_two_addresses_the_type_and_the_unit(self) -> None:
        unit = wire.pack_unit(wire.Unit(wire.BEAT, 0, 0, 1, bytes(7)))
        frame = links.frame_of("02:2f:00:00:00:00", PRINCIPAL, unit)
        self.assertEqual(frame[:14].hex(), "022f00000000" + PRINCIPAL.replace(":", "") + "88b5")
        self.assertEqual(links.read_frame(frame), ("02:2f:00:00:00:00", PRINCIPAL, unit))
        self.assertGreaterEqual(len(frame), 60, "padded to Ethernet's least frame")
        with self.assertRaises(LinkError):
            links.frame_of(PRINCIPAL, PRINCIPAL, bytes(1501))

    def test_a_frame_of_another_type_is_not_read(self) -> None:
        for kind in ("0800", "0806", "86dd", "88b6"):
            with self.subTest(kind):
                self.assertIsNone(links.read_frame(bytes(12) + bytes.fromhex(kind) + bytes(46)))
        self.assertIsNone(links.read_frame(bytes(13)))

    def test_a_port_at_another_address_is_refused_and_never_changed(self) -> None:
        with tempfile.TemporaryDirectory(prefix="micyte_hbi_net_") as tmp:
            port = Path(tmp) / "eth9"
            port.mkdir()
            (port / "address").write_text("dc:a6:32:01:02:03\n", encoding="ascii")
            with self.assertRaises(LinkError) as refused:
                PacketLink("eth9", PRINCIPAL, sys_net=tmp)
            said = str(refused.exception)
            self.assertIn("eth9 answers at dc:a6:32:01:02:03", said)
            self.assertIn(f"ip link set dev eth9 address {PRINCIPAL}", said)
            self.assertEqual((port / "address").read_text(encoding="ascii"), "dc:a6:32:01:02:03\n")
            with self.assertRaises(LinkError) as refused:
                PacketLink("eth7", PRINCIPAL, sys_net=tmp)
            self.assertIn("eth7 is not a port of this machine", str(refused.exception))

    @staticmethod
    def opened(address: str | None, *arriving: bytes) -> PacketLink:
        """A link as it is once its port is open, on a socket that hands up ``arriving``."""

        class Socket:
            def __init__(self) -> None:
                self.waiting = list(arriving)

            def settimeout(self, seconds: float) -> None:
                pass

            def recv(self, most: int) -> bytes:
                if not self.waiting:
                    raise TimeoutError
                return self.waiting.pop(0)

        link = PacketLink.__new__(PacketLink)
        link.interface, link.address, link._index, link._socket = "eth9", address, 7, Socket()
        return link

    def test_a_port_takes_what_is_sent_to_its_address_and_to_everyone(self) -> None:
        """A veth, a bridge and a controller with its filter off all hand up a frame for
        another station. The port's own address is what it takes by."""
        board = "06:aa:bb:cc:dd:ee"
        mine = links.frame_of(PRINCIPAL, board, b"one")
        everyones = links.frame_of(wire.BROADCAST, board, b"two")
        anothers = links.frame_of("02:2e:00:00:00:00", board, b"three")
        link = self.opened(PRINCIPAL, anothers, mine, everyones)
        self.assertEqual([link.receive(0), link.receive(0), link.receive(0), link.receive(0)],
                         [None, links.read_frame(mine), links.read_frame(everyones), None])
        unfiltered = self.opened(None, anothers, mine)
        self.assertEqual([unfiltered.receive(0), unfiltered.receive(0)],
                         [links.read_frame(anothers), links.read_frame(mine)])

    def test_a_port_that_is_gone_is_told_from_one_that_is_down(self) -> None:
        """Of a port taken away the system says what it says of a cable pulled: the
        network is down. So the link asks whether its port is still the one it opened."""
        link = self.opened(PRINCIPAL)
        down = OSError(errno.ENETDOWN, "Network is down")
        with mock.patch.object(links.socket, "if_nametoindex", return_value=7):
            self.assertIs(link._failed(down), down, "the port is there, and only down")
            self.assertIsInstance(link._failed(OSError(errno.ENODEV, "No such device")), LinkGone)
        with mock.patch.object(links.socket, "if_nametoindex", return_value=8):
            self.assertIsInstance(link._failed(down), LinkGone, "another port has its name now")
        with mock.patch.object(links.socket, "if_nametoindex",
                               side_effect=OSError(errno.ENODEV, "No such device")):
            gone = link._failed(down)
        self.assertIsInstance(gone, LinkGone)
        self.assertEqual(str(gone), "eth9 is no longer the port this node was started on")

    def test_a_port_in_memory_takes_what_is_sent_to_it_and_to_everyone(self) -> None:
        bus = MemoryBus()
        node, board, other = bus.port(PRINCIPAL), bus.port(), bus.port("02:2d:00:00:00:00")
        board.send(PRINCIPAL, b"one", source="06:aa:bb:cc:dd:ee")
        board.send(wire.BROADCAST, b"two", source="06:aa:bb:cc:dd:ee")
        node.send("06:aa:bb:cc:dd:ee", b"three")
        self.assertEqual([node.receive(), node.receive(), node.receive()],
                         [(PRINCIPAL, "06:aa:bb:cc:dd:ee", b"one"),
                          (wire.BROADCAST, "06:aa:bb:cc:dd:ee", b"two"), None])
        self.assertEqual([other.receive(), other.receive()],
                         [(wire.BROADCAST, "06:aa:bb:cc:dd:ee", b"two"), None])
        self.assertEqual(board.receive(), ("06:aa:bb:cc:dd:ee", PRINCIPAL, b"three"),
                         "a port with no address is handed every frame but its own")
        self.assertIsNone(board.receive())
        with self.assertRaises(LinkError):
            board.send(PRINCIPAL, b"whose?")
        with self.assertRaises(LinkError):
            node.send(PRINCIPAL, b"x", source="02:2d:00:00:00:00")


if __name__ == "__main__":
    unittest.main()
