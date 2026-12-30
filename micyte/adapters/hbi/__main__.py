"""``python -m micyte.adapters.hbi``: a principal node, and what a person does at one.

    init     make a node's store: its place (1-5-n) and a new bus key
    address  the Ethernet address the node's bus port must answer at
    run      run the node on a bus port, and pass its kept calls to its instance
    waiting  the boards that have said hello and have no place
    place    give a waiting board its place, chosen by the fingerprint on the board
    retire   retire a board's place: the board was wiped, lost or handed on
    home     give the node a copy of a home, or write one from an instance's store
    aside    write the calls kept for a home to a file, and take them out of the queue
    file     give the node a file its devices may fetch
    show     what the node holds: boards, homes, what waits for the instance

``place``, ``retire``, ``home --copy``, ``aside`` and ``file`` leave an order in the
store, and the running node performs it: one process speaks on the bus. The command waits
a few seconds for the node's word and prints it. ``waiting`` and ``show`` read what the
node last wrote of itself.

The standard is ``hyphae-bus.md`` in the MiCyte/Hardware repository.
"""

from __future__ import annotations

import argparse
import hashlib
import secrets
import shutil
import sys
import threading
import time
from pathlib import Path

from micyte.core.mpi import MpiFormatError, format_path, parse_path

from . import wire
from .home import HomeError, dumps, loads, read_from_store
from .link import LinkError, LinkGone, PacketLink
from .node import Node
from .store import Store, StoreError

#: How long a command waits for the running node to perform its order, in seconds.
WAIT = 10.0


def _ordered(store: Store, what: str, body: dict, wait: float) -> int:
    order = store.order(what, body)
    until = time.monotonic() + wait
    while time.monotonic() < until:
        state, said = store.order_state(order)
        if state == "done":
            print(said)
            return 0
        if state == "refused":
            print(f"refused: {said}", file=sys.stderr)
            return 1
        time.sleep(0.2)
    print("the node has not answered; is it running? The order is kept and will be "
          "performed when it is.", file=sys.stderr)
    return 2


def _init(args: argparse.Namespace) -> int:
    node = parse_path(args.node)
    store = Store.make(args.store, node=node, seed=secrets.token_bytes(wire.KEY_OCTETS))
    try:
        print(f"a store for the principal node at {format_path(node)}: {store.path}")
        print(f"  its bus port answers at {wire.hardware.station_address(node)}")
        print(f"  its bus key's fingerprint is {wire.fingerprint(wire.public_key(store.seed))}")
        print("  the file holds that key: whoever holds the file can speak as this node")
    finally:
        store.close()
    return 0


def _address(args: argparse.Namespace) -> int:
    store = Store(args.store)
    try:
        print(wire.hardware.station_address(store.node))
    finally:
        store.close()
    return 0


def _run(args: argparse.Namespace) -> int:
    store = Store(args.store)
    link = None
    stop = threading.Event()
    passing = None
    try:
        link = PacketLink(args.interface, wire.hardware.station_address(store.node))
        node = Node(store, link)
        print(f"the principal node at {format_path(store.node)} is on {args.interface} "
              f"({link.address}), start {node.principal.start}", flush=True)
        if args.card:
            from micyte.adapters.mpi_http.card import read_card

            from .relay import Relay

            relay = Relay(store, read_card(args.card), args.to)
            passing = threading.Thread(target=relay.keep_passing, args=(stop,), daemon=True)
            passing.start()
            print(f"  its kept calls go to {args.to} as the seat "
                  f"{format_path(relay.card.node)}; {store.owed()} waiting", flush=True)
        else:
            print(f"  no card: its calls are kept and passed to nobody; {store.owed()} waiting",
                  flush=True)
        node.run(stop)
    except KeyboardInterrupt:
        pass
    except LinkGone as exc:
        # Only a new start can open the port again: stop, and let whatever keeps the
        # node running start it anew.
        print(f"stopped: {exc}", file=sys.stderr, flush=True)
        return 1
    finally:
        stop.set()
        if passing is not None:
            passing.join(timeout=5)
        if link is not None:
            link.close()
        store.close()
    return 0


def _waiting(args: argparse.Namespace) -> int:
    store = Store(args.store)
    try:
        rows = store.waiting()
    finally:
        store.close()
    if not rows:
        print("no board is waiting")
    for serial, key, kind, firmware, behind in rows:
        print(f"{serial.hex()}  {wire.STATION_KINDS.get(kind, 'other'):8}  firmware {firmware}  "
              f"behind {behind}  fingerprint {wire.fingerprint(key)}")
    return 0


def _place(args: argparse.Namespace) -> int:
    store = Store(args.store)
    try:
        serial = bytes.fromhex(args.serial)
        keys = [key for found, key, *_ in store.waiting()
                if found == serial and wire.fingerprint(key) == args.fingerprint]
        if len(keys) != 1:
            print("refused: no waiting board has that serial and that fingerprint. Read the "
                  "fingerprint on the board itself.", file=sys.stderr)
            return 1
        if args.copy:
            done = _ordered(store, "home", {"copy": dumps(loads(Path(args.copy).read_text(
                encoding="utf-8")))}, args.wait)
            if done:
                return done
        return _ordered(store, "place", {
            "serial": serial.hex(), "key": keys[0].hex(), "node": format_path(parse_path(args.node)),
            "home": format_path(parse_path(args.home)) if args.home else ""}, args.wait)
    finally:
        store.close()


def _retire(args: argparse.Namespace) -> int:
    store = Store(args.store)
    try:
        return _ordered(store, "retire", {"serial": bytes.fromhex(args.serial).hex()}, args.wait)
    finally:
        store.close()


def _home(args: argparse.Namespace) -> int:
    if args.instance:
        from micyte.engine import Engine

        home = read_from_store(Engine.open(args.instance).store, parse_path(args.node))
        handle = Path(args.out)
        with open(handle, "x", encoding="utf-8") as out:
            out.write(dumps(home) + "\n")
        print(f"a copy of {format_path(home.path)}: {len(home.rows)} rows, in {handle}")
        return 0
    store = Store(args.store)
    try:
        return _ordered(store, "home", {"copy": dumps(loads(Path(args.copy).read_text(
            encoding="utf-8")))}, args.wait)
    finally:
        store.close()


def _aside(args: argparse.Namespace) -> int:
    store = Store(args.store)
    try:
        return _ordered(store, "aside", {"home": format_path(parse_path(args.home)),
                                         "out": str(Path(args.out).resolve())}, args.wait)
    finally:
        store.close()


def _file(args: argparse.Namespace) -> int:
    store = Store(args.store)
    try:
        octets = Path(args.path).read_bytes()
        digest = hashlib.sha256(octets).digest()
        kept = store.path.with_name(store.path.name + ".files")
        kept.mkdir(mode=0o700, exist_ok=True)
        target = kept / digest.hex()
        if not target.exists():
            shutil.copyfile(args.path, target)
        print(f"sha-256 {digest.hex()}")
        return _ordered(store, "file", {"digest": digest.hex(), "path": str(target.resolve()),
                                        "home": format_path(parse_path(args.home))}, args.wait)
    finally:
        store.close()


def _show(args: argparse.Namespace) -> int:
    store = Store(args.store)
    try:
        print(f"the principal node at {format_path(store.node)}, "
              f"{wire.hardware.station_address(store.node)}; started {store.start} time(s)")
        boards = store.boards()
        print(f"{len(boards)} board(s) with a place")
        for board in boards:
            home = format_path(board.home) if board.home else "no home"
            print(f"  {format_path(board.node):12} {wire.hardware.station_address(board.node)}  "
                  f"{board.serial.hex()}  {wire.STATION_KINDS.get(board.kind, 'other'):8} "
                  f"{home:10} {board.shown or 'not heard from since the node started'}")
        for path, rows, fault in store.homes():
            kept = store.owed(path)
            print(f"  home {format_path(path)}: {rows} rows" + (f", {kept} call(s) kept" if kept else "")
                  + (f"; IN FAULT: {fault}" if fault else ""))
        print(f"{store.owed()} call(s) kept for the instance"
              + (f"; {store.said('instance')}" if store.said("instance") else ""))
        if store.said("bus"):
            print(f"the bus: {store.said('bus')}")
    finally:
        store.close()
    return 0


def parser() -> argparse.ArgumentParser:
    """The command line, whole: what each command is given."""
    parser = argparse.ArgumentParser(prog="python -m micyte.adapters.hbi",
                                     description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)

    def command(name: str, run, text: str) -> argparse.ArgumentParser:
        made = commands.add_parser(name, help=text)
        made.set_defaults(run=run)
        if name != "home":
            made.add_argument("--store", required=True, type=Path, help="the node's store")
        return made

    made = command("init", _init, "make a node's store")
    made.add_argument("--node", required=True, help="the node's place: 1-5-n")
    command("address", _address, "the address the bus port must answer at")
    made = command("run", _run, "run the node")
    made.add_argument("--interface", required=True, help="the bus port, e.g. eth0")
    made.add_argument("--card", type=Path, help="the node's seat card; without one nothing is passed on")
    made.add_argument("--to", default="http://127.0.0.1:6200", help="the instance's host")
    command("waiting", _waiting, "the boards with no place")
    made = command("place", _place, "give a waiting board its place")
    made.add_argument("--serial", required=True, help="the board's serial, sixteen hex digits")
    made.add_argument("--fingerprint", required=True, help="as read ON THE BOARD")
    made.add_argument("--node", required=True, help="its place, e.g. 1-5-1-1")
    made.add_argument("--home", default="", help="the source it writes to, e.g. 1-4-2-3")
    made.add_argument("--copy", help="a copy of that home, if the node holds none")
    made.add_argument("--wait", type=float, default=WAIT)
    made = command("retire", _retire, "retire a board's place")
    made.add_argument("--serial", required=True)
    made.add_argument("--wait", type=float, default=WAIT)
    made = command("home", _home, "give the node a home's copy, or write one")
    made.add_argument("--store", type=Path, help="the node's store, to give it --copy")
    made.add_argument("--copy", help="the copy to give the node")
    made.add_argument("--instance", type=Path, help="an instance's store, to write a copy from")
    made.add_argument("--node", help="with --instance: the home, e.g. 1-4-2-3")
    made.add_argument("--out", help="with --instance: the file to write (never over one)")
    made.add_argument("--wait", type=float, default=WAIT)
    made = command("aside", _aside, "set a home's kept calls aside in a file")
    made.add_argument("--home", required=True, help="the home, e.g. 1-4-2-3")
    made.add_argument("--out", required=True, help="the file to write (never over one)")
    made.add_argument("--wait", type=float, default=WAIT)
    made = command("file", _file, "give the node a file a device may fetch")
    made.add_argument("path", help="the file")
    made.add_argument("--home", required=True, help="the home whose device may fetch it")
    made.add_argument("--wait", type=float, default=WAIT)
    command("show", _show, "what the node holds")
    return parser


def main(argv: list[str] | None = None) -> int:
    asked = parser()
    args = asked.parse_args(argv)
    if args.command == "home":
        to_the_node = bool(args.store and args.copy) and not (args.instance or args.node or args.out)
        from_an_instance = bool(args.instance and args.node and args.out) \
            and not (args.store or args.copy)
        if to_the_node == from_an_instance:
            asked.error("home: give --store and --copy (a copy, to the node), or --instance, "
                        "--node and --out (a copy, from an instance's store)")
    try:
        return args.run(args)
    except (StoreError, HomeError, LinkError, MpiFormatError, wire.LibraryMissing,
            FileExistsError, FileNotFoundError, ValueError) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
