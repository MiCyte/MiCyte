"""A principal node runs on a wire: the commands a person types, as processes, on a port.

Every other test of ``micyte.adapters.hbi`` plays the node in memory. This one runs what
``docs/wiki/94a-a-principal-node-on-a-raspberry-pi.md`` tells a person to run, in that
order, and nothing stands in for any of it:

    the instance   ``python -m micyte.ui init``, ``enrol`` (the node's seat, a printer's
                   document), ``seats``, and ``serve --door``
    the node       ``python -m micyte.adapters.hbi init``, ``address``, ``home``, ``run``
                   with the node's card, ``waiting``, ``place``, ``show``
    the wire       two ports joined by a cable: the node's bus port, opened by ``run`` as
                   a packet socket of the bus's frame type, and a board's
    the board      ``micyte.adapters.hbi.sim``, on the other port, padding what it sends
                   to an Ethernet frame's least as a controller does

What it holds is what only a real process on a real port can show: the port is refused at
another address and set by the very commands the refusal prints; a frame of another type
never reaches the node; a port that goes down is said and comes back; a port that is
taken away stops the node; a node that is killed counts its start, is joined again, and
performs nothing twice; and a device's call reaches the instance's own door, signed by
the node's seat, and is kept while the instance is away.

**Where the wire is.** In a network namespace of this test's own (``unshare``), holding
two joined virtual ports and nothing else. No port of the machine is opened, changed or
seen. A machine that does not let its users make such a namespace, or has no ``ip``,
skips this file and says which.

No board exists. A simulated board proves nothing about a firmware, and a virtual cable
proves nothing about a Raspberry Pi's port.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import traceback
import unittest
from pathlib import Path

import micyte
from micyte.adapters.hbi import wire

REPO_ROOT = Path(__file__).resolve().parents[3]
PAGE = REPO_ROOT / "docs" / "wiki" / "94a-a-principal-node-on-a-raspberry-pi.md"

NODE_PORT, BOARD_PORT = "hb0", "hb1"
SERIAL = "0102030405060708"
ENTRIES = 8
#: An Ethernet frame's least payload. A controller pads a shorter one with zeros.
LEAST = 46


def shape(line: str) -> str:
    """A printed line with what differs from run to run taken out of it: a fingerprint,
    an Ethernet address, a serial, a number. Its words and its spacing stay."""
    line = re.sub(r"\b(?:[0-9a-f]{4}-){3}[0-9a-f]{4}\b", "<fingerprint>", line)
    line = re.sub(r"\b(?:[0-9a-f]{2}:){5}[0-9a-f]{2}\b", "<address>", line)
    line = re.sub(r"\b[0-9a-f]{16}\b", "<serial>", line)
    return re.sub(r"\d+", "<n>", line)


def sample_output(page: str) -> list[str]:
    """The lines of the page's fenced blocks that name no language: what it says a
    command prints. A block of commands says ``bash`` and a unit says ``ini``."""
    lines, inside_one = [], None
    for line in page.splitlines():
        if line.startswith("```"):
            inside_one = line[3:].strip() if inside_one is None else None
        elif inside_one == "" and line.strip():
            lines.append(line)
    return lines


def cannot_be_tried() -> str:
    """Why this machine cannot give the test a wire of its own, or ``""``."""
    if not sys.platform.startswith("linux"):
        return "a bus port is a Linux packet socket"
    for tool in ("unshare", "ip", "mount"):
        if shutil.which(tool) is None:
            return f"this machine has no {tool}"
    # Tried by doing it: some systems make the namespace and then allow nothing in it.
    tried = subprocess.run(
        ["unshare", "-Urnm", "sh", "-c",
         "mount -t sysfs sysfs /sys && ip link add hbp0 type veth peer name hbp1"],
        capture_output=True, text=True)
    if tried.returncode != 0:
        said = (tried.stderr.strip().splitlines() or [str(tried.returncode)])[-1]
        return f"this machine does not let its users make a private network of two ports ({said})"
    return ""


# --------------------------------------------------------------------------------------- #
# Inside the namespace
# --------------------------------------------------------------------------------------- #
class _Padded:
    """A port that pads what it sends to an Ethernet frame's least, as a controller does."""

    def __init__(self, port) -> None:
        self._port, self.address = port, port.address

    def send(self, destination: str, octets: bytes, source: str | None = None) -> None:
        self._port.send(destination, octets.ljust(LEAST, b"\0"), source=source)

    def receive(self, timeout: float = 0.0):
        return self._port.receive(timeout)


def _until(what, seconds: float = 15.0, every: float = 0.1):
    """``what()`` once it is true, or what it last gave when ``seconds`` have passed."""
    end = time.monotonic() + seconds
    while True:
        got = what()
        if got or time.monotonic() >= end:
            return got
        time.sleep(every)


def inside(tmp: Path) -> dict:
    """Run the page's steps in this (private) namespace. Returns what each one showed."""
    from micyte.adapters.hbi import PacketLink, SimBoard
    from micyte.adapters.local_policy import LocalDoor
    from micyte.core import msl
    from micyte.core.mpi import (
        Call,
        Datum,
        Target,
        TupleEdit,
        decode_answer,
        encode_call,
        format_path,
        pack,
        parse_path,
        unpack,
    )
    from micyte.engine import Engine
    from micyte.engine.calls import Sender

    seen: dict = {}
    running: list[subprocess.Popen] = []
    instance, store = tmp / "home.sqlite3", tmp / "node.sqlite3"
    base = msl.load_base()
    blank = Datum(tuples=((base.field("instant"), ""), (base.field("temperature"), "")))

    def sh(line: str) -> int:
        return subprocess.run(line.split(), capture_output=True, text=True).returncode

    def command(module: str, *argv: object) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, "-m", module, *map(str, argv)],
                              capture_output=True, text=True, cwd=tmp)

    def ui(*argv: object) -> subprocess.CompletedProcess:
        return command("micyte.ui", *argv)

    def hbi(*argv: object) -> subprocess.CompletedProcess:
        return command("micyte.adapters.hbi", *argv)

    def start(name: str, module: str, *argv: object) -> subprocess.Popen:
        out, err = open(tmp / f"{name}.out", "a"), open(tmp / f"{name}.err", "a")
        made = subprocess.Popen([sys.executable, "-m", module, *map(str, argv)],
                                stdout=out, stderr=err, cwd=tmp)
        running.append(made)
        return made

    def said(name: str, stream: str = "out") -> str:
        return (tmp / f"{name}.{stream}").read_text(encoding="utf-8")

    def show() -> str:
        return hbi("show", "--store", store).stdout

    def serve(port: int) -> subprocess.Popen:
        made = start("instance", "micyte.ui", "serve", "--db", instance, "--door",
                     "--port", port)

        def listening() -> bool:
            try:
                socket.create_connection(("127.0.0.1", port), timeout=0.5).close()
            except OSError:
                return False
            return True

        if not _until(listening, 30.0):
            raise AssertionError("the instance never listened: " + said("instance", "err")[-600:])
        return made

    def held(home: tuple[int, ...]) -> list:
        """The temperatures the instance holds, read as the home's own seat reads them."""
        engine = Engine.open(instance)
        answer = engine.call(Call("read", Target(home, "run", "4-2-1", ENTRIES)),
                             sender=Sender(home), grants=LocalDoor.grants)
        return [datum.tuples[1][1] for datum in answer.datums if datum.tuples[1][1] != ""]

    try:
        # -- the instance: a seat for the node, a home for the printer ---------------------
        made = [ui("init", "--db", instance, "--title", "Home", "--draft-base"),
                ui("enrol", "--db", instance, "--sandbox", "workshop", "--title", "Bus",
                   "--manager", "--signed", "--card", tmp / "bus.card"),
                ui("enrol", "--db", instance, "--sandbox", "workshop", "--title", "Ender 3",
                   "--card", tmp / "ender.card")]
        seen["the instance is made"] = [(one.returncode, one.stderr.strip()) for one in made]
        seats = ui("seats", "--db", instance).stdout
        seen["seats"] = seats
        # As a person reads them off: the manager's line is the node's seat, the module's
        # line is the printer's document, which is its home.
        listed = {words[1]: words[0] for words in map(str.split, seats.splitlines())
                  if len(words) > 1}
        seen["the node's seat"] = listed.get("manager", "")
        home = parse_path(listed["module"])
        seen["home"] = format_path(home)
        copied = hbi("home", "--instance", instance, "--node", format_path(home),
                     "--out", tmp / "ender.home.json")
        seen["a copy is written"] = (copied.returncode, copied.stdout.strip(), copied.stderr.strip())

        sh("ip link set dev lo up")
        with socket.socket() as free:
            free.bind(("127.0.0.1", 0))
            port = free.getsockname()[1]
        to = f"http://127.0.0.1:{port}"
        door = serve(port)

        # -- the node: a store, and the bus port ------------------------------------------
        seen["init"] = hbi("init", "--store", store, "--node", "1-5-1").stdout
        address = hbi("address", "--store", store).stdout.strip()
        seen["address"] = address
        seen["a wire"] = [sh("mount -t sysfs sysfs /sys"),
                          sh(f"ip link add {NODE_PORT} type veth peer name {BOARD_PORT}"),
                          sh(f"ip link set dev {NODE_PORT} up"), sh(f"ip link set dev {BOARD_PORT} up")]
        refused = hbi("run", "--store", store, "--interface", NODE_PORT)
        seen["at another address"] = (refused.returncode, refused.stderr.strip())
        lines = refused.stderr.split("Set it first: ", 1)[-1].strip().split("; ")
        seen["its own commands"] = [(line, sh(line)) for line in lines]
        nowhere = hbi("run", "--store", store, "--interface", "nope0")
        seen["a port that is not there"] = (nowhere.returncode, nowhere.stderr.strip())

        def run_the_node() -> subprocess.Popen:
            return start("node", "micyte.adapters.hbi", "run", "--store", store,
                         "--interface", NODE_PORT, "--card", tmp / "bus.card", "--to", to)

        node = run_the_node()
        seen["the node starts"] = _until(lambda: "start 1" in said("node") and said("node"))

        # -- a board: shown, placed, in session --------------------------------------------
        board = SimBoard(_Padded(PacketLink(BOARD_PORT, None)), bytes.fromhex(SERIAL))
        fingerprint = wire.fingerprint(board.station.key)

        def shown() -> str:
            board.hello()
            listed = hbi("waiting", "--store", store).stdout
            return listed if SERIAL in listed else ""

        seen["waiting"] = _until(shown, 15.0, 0.5)
        seen["the fingerprint on the board"] = fingerprint
        placed = hbi("place", "--store", store, "--serial", SERIAL, "--fingerprint", fingerprint,
                     "--node", "1-5-1-1-1", "--home", format_path(home),
                     "--copy", tmp / "ender.home.json")
        seen["place"] = (placed.returncode, placed.stdout.strip(), placed.stderr.strip())

        def session() -> list:
            heard = [board.hear(3.0)]
            board.join()
            heard.append(board.hear(3.0))
            board.confirm()
            heard.append([what for what, _ in board.hear(3.0)])
            return heard

        def placed_or_beat(heard: list) -> list:
            return [(what, list(told) if what == "placed" else None) for what, told in heard]

        first = session()
        seen["a session"] = [placed_or_beat(first[0]), [what for what, _ in first[1]], first[2]]

        def ask(frame: bytes, number: int | None = None) -> tuple[int, int | None]:
            sent = board.call(frame, number)
            end = time.monotonic() + 5.0
            while time.monotonic() < end:
                for what, unit in board.hear(0.5):
                    if what == "answer" and unit.call == sent:
                        return sent, decode_answer(unpack(unit.payload)).status
            return sent, None

        def reading(value: int) -> bytes:
            return pack(encode_call(Call("edit", Target(None, "cursor"), None, TupleEdit(1, value))))

        # -- a device's calls: answered on the bus, and passed to the instance ------------
        define = pack(encode_call(Call("write", Target(None, "run", "4-2-1", ENTRIES), None, blank)))
        seen["answered"] = [ask(define)[1], ask(reading(2931))[1]]
        seen["passed on"] = _until(lambda: "\n0 call(s) kept for the instance" in show() and show())
        seen["the instance holds"] = held(home)

        # -- the instance goes away, and comes back ----------------------------------------
        door.terminate()
        door.wait(timeout=20)
        seen["answered with no instance"] = ask(reading(2932))[1]
        seen["the queue waits"] = _until(
            lambda: "not reached" in show() and [line for line in show().splitlines()
                                                 if "kept for the instance" in line], 30.0)
        seen["show with the instance away"] = show()
        seen["the instance held meanwhile"] = held(home)
        door = serve(port)
        seen["passed on when it is back"] = _until(
            lambda: "\n0 call(s) kept for the instance" in show(), 90.0, 0.5)
        seen["the instance holds then"] = held(home)

        # -- frames that are nobody's -------------------------------------------------------
        def octets(text: str) -> bytes:
            return bytes.fromhex(text.replace(":", ""))

        other = socket.socket(socket.AF_PACKET, socket.SOCK_RAW)
        other.bind((BOARD_PORT, 0))
        stranger = octets("02:99:00:00:00:01")
        other.send(octets(address) + stranger + b"\x08\x00" + bytes(60))      # another type
        other.send(octets(address) + stranger + b"\x88\xb5" + b"\xff" * 60)   # the bus's, and noise
        other.send(octets(wire.BROADCAST) + octets("06:99:00:00:00:01") + b"\x88\xb5" + bytes(LEAST))
        other.close()
        board.hear(0.2)
        board.beat()
        seen["a beat after frames that are nobody's"] = [what for what, _ in board.hear(3.0)]
        seen["the node said nothing of them"] = "the bus:" not in show()
        seen["show"] = show()

        # -- the port goes down, and comes back -------------------------------------------
        sh(f"ip link set dev {NODE_PORT} down")
        seen["while the port is down"] = _until(
            lambda: [line for line in show().splitlines() if line.startswith("the bus:")], 15.0)
        seen["the node is still running"] = node.poll() is None
        sh(f"ip link set dev {NODE_PORT} up")
        time.sleep(0.5)
        board.hear(0.2)
        board.beat()
        seen["a beat when the port is back"] = [what for what, _ in board.hear(3.0)]

        # -- the node is killed, and started again ----------------------------------------
        last, status = ask(reading(2933))
        seen["a reading before the node is killed"] = status
        _until(lambda: "\n0 call(s) kept for the instance" in show(), 60.0, 0.5)
        node.send_signal(signal.SIGKILL)
        node.wait()
        node = run_the_node()
        seen["the node starts again"] = _until(lambda: "start 2" in said("node") and said("node"))
        told = board.hear(5.0)
        seen["the board is told"] = [(what, bool(said_[1])) for what, said_ in told if what == "beat"]
        again = session()
        seen["a session again"] = [[what for what, _ in again[1]], again[2]]
        seen["the same call again"] = ask(reading(2933), last)[1]
        _until(lambda: "\n0 call(s) kept for the instance" in show(), 60.0, 0.5)
        seen["performed once"] = held(home)

        # -- the port is taken away ---------------------------------------------------------
        sh(f"ip link del {NODE_PORT}")
        try:
            seen["the node stops"] = node.wait(timeout=20)
        except subprocess.TimeoutExpired:
            seen["the node stops"] = "it is still running"
        seen["and says why"] = said("node", "err").strip().splitlines()[-1:]
        seen["what the node wrote"] = said("node", "err")
    finally:
        for one in running:
            if one.poll() is None:
                one.kill()
                one.wait()
    return seen


# --------------------------------------------------------------------------------------- #
# Outside it
# --------------------------------------------------------------------------------------- #
@unittest.skipUnless(wire.available(), "a bus's keys need cryptography (micyte[keys])")
class OnAWire(unittest.TestCase):
    seen: dict = {}

    @classmethod
    def setUpClass(cls) -> None:
        why_not = cannot_be_tried()
        if why_not:
            raise unittest.SkipTest(why_not)
        tmp = tempfile.TemporaryDirectory(prefix="micyte_hbi_wire_")
        cls.addClassCleanup(tmp.cleanup)
        # The processes inside run in a directory of their own and must import the package
        # this test imported, however it came to be importable here. The caller's own path
        # stays whole and first: a suite that guards what its tests start does it there.
        package_home = str(Path(micyte.__file__).resolve().parents[1])
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONPATH=os.pathsep.join(
            entry for entry in (os.environ.get("PYTHONPATH", ""), package_home) if entry))
        ran = subprocess.run(["unshare", "-Urnm", sys.executable, str(Path(__file__).resolve()),
                              "--inside", tmp.name], capture_output=True, text=True, env=env,
                             timeout=420)
        report = [line for line in ran.stdout.splitlines() if line.startswith("REPORT ")]
        if ran.returncode != 0 or not report:
            raise AssertionError(f"the steps did not finish ({ran.returncode}):\n"
                                 f"{ran.stdout[-3000:]}\n{ran.stderr[-3000:]}")
        cls.seen = json.loads(report[-1][len("REPORT "):])

    def test_the_instance_is_made_by_its_own_commands(self) -> None:
        self.assertEqual(self.seen["the instance is made"], [[0, ""], [0, ""], [0, ""]])
        # The page gives these two addresses as its example, and every command after it
        # uses the second. A store that numbers them otherwise changes the page with this.
        self.assertEqual((self.seen["the node's seat"], self.seen["home"]), ("1-4-3", "1-4-3-1"))
        page = PAGE.read_text(encoding="utf-8")
        self.assertIn("`1-4-3` for the node's seat and `1-4-3-1`\nfor the printer's document", page)
        status, out, err = self.seen["a copy is written"]
        self.assertEqual((status, err), (0, ""))
        self.assertIn(f"a copy of {self.seen['home']}: 0 rows", out)

    def test_what_the_page_says_the_node_prints_is_what_it_printed(self) -> None:
        """Every line of the page's sample output has the shape of a line a command
        printed in this run: the same words and spacing, with other numbers in them."""
        samples = sample_output(PAGE.read_text(encoding="utf-8"))
        self.assertEqual(len(samples), 7, samples)
        printed = "\n".join([self.seen["waiting"], self.seen["show"],
                             self.seen["show with the instance away"],
                             *self.seen["while the port is down"]])
        shapes = {shape(line) for line in printed.splitlines()}
        for sample in samples:
            with self.subTest(sample):
                self.assertIn(shape(sample), shapes)

    def test_a_port_at_another_address_is_refused_and_set_by_what_the_refusal_prints(self) -> None:
        status, said = self.seen["at another address"]
        address = self.seen["address"]
        self.assertEqual(status, 1)
        self.assertEqual(address, "02:2c:00:00:00:00")
        self.assertIn(f"and this node's place is {address}. Set it first: ", said)
        self.assertEqual(self.seen["its own commands"], [
            [f"ip link set dev {NODE_PORT} down", 0],
            [f"ip link set dev {NODE_PORT} address {address}", 0],
            [f"ip link set dev {NODE_PORT} up", 0]])
        self.assertEqual(self.seen["a port that is not there"],
                         [1, "refused: nope0 is not a port of this machine"])
        self.assertIn(f"the principal node at 1-5-1 is on {NODE_PORT} ({address}), start 1",
                      self.seen["the node starts"])
        self.assertIn("its kept calls go to http://127.0.0.1:", self.seen["the node starts"])

    def test_a_board_is_shown_by_its_key_placed_and_holds_a_session(self) -> None:
        self.assertIn(f"{SERIAL}  fab-mod ", self.seen["waiting"])
        self.assertIn(f"fingerprint {self.seen['the fingerprint on the board']}", self.seen["waiting"])
        status, out, err = self.seen["place"]
        self.assertEqual((status, err), (0, ""))
        self.assertEqual(out.splitlines(), ["a copy of 0 rows is kept", "placed at 02:2f:00:00:00:00"])
        told, joined, began = self.seen["a session"]
        self.assertIn(["placed", [1, 5, 1, 1, 1]], told)
        self.assertEqual((joined, began), (["joined"], ["beat"]))

    def test_a_devices_calls_are_answered_and_reach_the_instance(self) -> None:
        self.assertEqual(self.seen["answered"], [0, 0])
        self.assertTrue(self.seen["passed on"], "the node never passed its calls on")
        self.assertEqual(self.seen["the instance holds"], [2931])

    def test_with_the_instance_away_the_device_is_answered_and_the_queue_waits(self) -> None:
        self.assertEqual(self.seen["answered with no instance"], 0)
        self.assertEqual(len(self.seen["the queue waits"] or []), 1, self.seen["the queue waits"])
        line = self.seen["the queue waits"][0]
        self.assertTrue(line.startswith("1 call(s) kept for the instance; not reached: "), line)
        self.assertEqual(self.seen["the instance held meanwhile"], [2931])
        self.assertTrue(self.seen["passed on when it is back"])
        self.assertEqual(self.seen["the instance holds then"], [2931, 2932])

    def test_frames_that_are_nobodys_never_reach_the_node_or_are_dropped(self) -> None:
        self.assertEqual(self.seen["a beat after frames that are nobody's"], ["beat"])
        self.assertTrue(self.seen["the node said nothing of them"], self.seen["show"])
        self.assertIn(f"  1-5-1-1-1    02:2f:00:00:00:00  {SERIAL}  fab-mod  ", self.seen["show"])
        self.assertIn(f"  home {self.seen['home']}: {ENTRIES} rows", self.seen["show"])

    def test_a_port_that_goes_down_is_said_and_comes_back(self) -> None:
        self.assertEqual(len(self.seen["while the port is down"] or []), 1)
        self.assertIn("step(s) could not be finished since the node started; the last: "
                      "OSError: [Errno 100] Network is down", self.seen["while the port is down"][0])
        self.assertTrue(self.seen["the node is still running"])
        self.assertEqual(self.seen["a beat when the port is back"], ["beat"])

    def test_a_node_that_is_killed_counts_its_start_and_performs_nothing_twice(self) -> None:
        self.assertEqual(self.seen["a reading before the node is killed"], 0)
        self.assertIn("start 2", self.seen["the node starts again"])
        self.assertIn(["beat", True], self.seen["the board is told"],
                      "the bus's beat says the node has started again")
        self.assertEqual(self.seen["a session again"], [["joined"], ["beat"]])
        self.assertEqual(self.seen["the same call again"], 0)
        self.assertEqual(self.seen["performed once"], [2931, 2932, 2933])

    def test_a_port_that_is_taken_away_stops_the_node(self) -> None:
        self.assertEqual(self.seen["the node stops"], 1, self.seen["what the node wrote"])
        self.assertEqual(self.seen["and says why"],
                         [f"stopped: {NODE_PORT} is no longer the port this node was started on"])


if __name__ == "__main__":
    if sys.argv[1:2] == ["--inside"]:
        try:
            print("REPORT " + json.dumps(inside(Path(sys.argv[2]))))
        except Exception:
            traceback.print_exc()
            sys.exit(1)
    else:
        unittest.main()
