"""The principal node of a Hyphae Bus: the head of the chain, and its manager.

``hyphae-bus.md`` (MiCyte/Hardware) is the text, and this is its principal node as a
program: ``wire.Principal`` says what each unit is and whether it is believed, and
:class:`Node` adds what that class leaves to its caller, which is time, the store, fresh
values, and what to do with a unit once it is believed.

    a hello          the board is shown as waiting, for thirty seconds after its last
    a person's order the board is given its place (an assign), or its place is retired
    a join           a welcome, with an exchange secret made for it alone
    a confirm        the session begins
    a beat           a beat back, with the same counter
    a call           decided on the copy of the device's home, answered once, kept for
                     the instance until the instance has answered it (§11, §12)
    a fetch          a piece of a file the node was given for that device's home (§13)

Every ten seconds it signs a beat for the whole bus, with its count. A station that has
sent nothing sealed for thirty seconds holds no session. A unit that is not believed is
dropped and nothing is said (§7).

**One answer per call, and the same one again** (§10). For each station the node keeps
the last call it performed: its number, the SHA-256 of its frame, and the answer. A call
with that number and that digest is answered with that answer and not performed. The
memory is in the store, so it outlives a session and a power cut.

**What is kept for the instance.** A call that changed the home's copy is kept, in the
order it was taken, until the instance has answered it (``relay``). A read is answered
from the copy and not kept. A call the copy turned down changed nothing, here or there,
and is not kept. A call that names the node itself (a profile) is not a datum of the
document, so it cannot be decided here: it is kept, answered *later*, and answered with
the instance's own answer once that has come. When the store has no room a call is
answered *full* and nothing is performed.

**A home in fault.** When the instance has answered a kept call otherwise than its device
was answered, the copy here is not what the instance holds, and the node can no longer
decide a call as its instance would. Until a person has put the pair right, a call at
that home is answered *later* and nothing is performed: the device keeps what it would
have sent (§12). Putting it right is two orders: ``aside`` writes the calls kept for
that home to a file and takes them out of the queue, and ``home`` gives the node a new
copy. What the calls in the file are worth is that person's to judge; the standard does
not decide it (§19).

**No row is stamped.** A device has no clock and the standard leaves time undecided
(§19): the node writes what a call says and adds nothing of its own.

**A call down to a device** is the instance's, at the device's home. :meth:`Node.call`
sends one to the station whose home it is and :meth:`Node.answered` gives its answer; a
device that holds no session is not there to take it. No door leads to it yet: how the
instance is proved to its node is not written anywhere, and this module does not guess.

The node never passes a bus frame to its other link, or a frame from that link onto the
bus (§2): the relay sends a call of its own making, and nothing it receives is sent on.

**A step that cannot be finished.** One board's frame, a port that is down for a while or
a store that is busy must not end the bus for every other board, so :meth:`Node.run` does
not stop on one: what that step held is dropped, as a unit that is not believed is, and
the next step is taken. A device that was not answered sends its call again (§10). It is
never quiet about it: the count and the last reason are written where ``show`` prints
them, and each new reason goes to the node's own output. A port that is no longer there
is the one thing :meth:`Node.run` does stop on: only a new start can open it again.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import os
import secrets
import sys
import threading
import time
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from micyte.core.mpi import (
    DONE,
    FULL_OR_OCCUPIED,
    LATER,
    MALFORMED,
    REFUSED,
    STATUS_NAMES,
    Answer,
    MpiFormatError,
    call_to_json,
    decode_call,
    encode_answer,
    format_path,
    pack,
    parse_path,
    unpack,
)

from . import wire
from .home import Home, HomeError, loads, perform, perform_at_a_sandbox, with_changes
from .link import LinkGone
from .store import Order, Placed, Store, StoreError

#: The longest frame the node holds while its parts arrive, from each station: the most
#: the bus carries (§10). A firmware states a smaller one of its own (§16, rule 9).
FRAME_MOST = wire.PARTS_MAX * wire.SEALED_MAX

#: How often a person's orders are looked for, in seconds.
ORDERS_EVERY = 1.0

#: After a step that could not be finished: how long before the next, and how often at
#: most the count is written to the store, in seconds. A port that stays down fails every
#: step, and a store on a card is not written four times a second to say so.
AFTER_TROUBLE = 0.25
TROUBLE_SAID_EVERY = 10.0
#: How many different reasons go to the node's own output before it stops listing them.
REASONS_MOST = 32

IN_SESSION = "in session"
SILENT = "silent"


def packed(answer: Answer) -> bytes:
    return pack(encode_answer(answer))


@dataclasses.dataclass
class _Down:
    """A call made to a device and not yet answered."""

    units: list[wire.Unit]
    sent_at: float
    answer: bytes | None = None


class Node:
    """The principal node whose store is ``store``, speaking on ``link``.

    ``clock`` gives seconds that only go forward (the board keeps no clock through a
    power cut, and nothing here needs the time of day). ``fresh(n)`` gives ``n`` octets
    from a source that may be used for keys."""

    def __init__(self, store: Store, link: Any, *, clock: Callable[[], float] = time.monotonic,
                 fresh: Callable[[int], bytes] = secrets.token_bytes,
                 most_waiting: int = 32) -> None:
        if not wire.available():
            raise wire.LibraryMissing(
                'a bus needs the cryptography library: pip install "micyte[keys]"')
        self.store, self.link = store, link
        self._clock, self._fresh = clock, fresh
        # The start is counted and written before anything is sent (§12).
        self.principal = wire.Principal(store.node, store.seed, start=store.begin(),
                                        most_waiting=most_waiting)
        if getattr(link, "address", self.principal.address) != self.principal.address:
            raise ValueError(f"the link answers at {link.address}, and this node's place "
                             f"is {self.principal.address}")
        self._home_of: dict[tuple[int, ...], tuple[int, ...] | None] = {}
        for board in store.boards():
            self.principal.boards[board.serial] = wire.Board(board.serial, board.key, board.node)
            self._home_of[board.node] = board.home
        self._homes: dict[tuple[int, ...], Home] = {}
        self._heard: dict[tuple[bytes, bytes], float] = {}
        self._shown: frozenset[tuple[bytes, bytes]] = frozenset()
        self._taken: dict[tuple[int, ...], float] = {}
        self._state: dict[tuple[int, ...], int] = {}
        self._partial: dict[tuple[tuple[int, ...], int], list[wire.Unit]] = {}
        self._down: dict[tuple[tuple[int, ...], int], _Down] = {}
        self._number = int.from_bytes(fresh(2), "big")
        self._files: dict[bytes, tuple[tuple[int, ...], int, str]] = {}
        self._beats = 0
        self._troubles = 0
        self._trouble_said_at: float | None = None
        self._reasons: set[str] = set()
        store.say("bus", "")         # what the last start could not do was the last start's
        now = clock()
        self._beat_at = now          # the first beat says the node has started (again)
        self._orders_at = now

    # -- sending ------------------------------------------------------------------------
    def _send(self, frame: wire.Frame) -> None:
        destination, _source, octets = frame
        self.link.send(destination, octets)

    def _seal(self, node: tuple[int, ...], unit: wire.Unit) -> None:
        self._send(self.principal.send(node, unit))

    # -- one frame from the bus ---------------------------------------------------------
    def take(self, destination: str, source: str, octets: bytes) -> str | None:
        """Take one frame. Returns what it was, or ``None`` for one that was dropped."""
        try:
            what, said = self.principal.take((destination, source, octets))
        except MpiFormatError:
            return None
        now = self._clock()
        if what == "waiting":
            self._heard[said.serial, said.key] = now
            self._show_waiting()
        elif what == "join":
            node, asked = said
            self._send(self.principal.welcome(node, asked, secret=self._fresh(wire.KEY_OCTETS)))
        elif what == "confirmed":
            self._began(said, now)
        else:
            node, unit = said
            self._taken[node] = now
            try:
                self._sealed(what, node, unit)
            except MpiFormatError:
                return None
        return what

    def _began(self, node: tuple[int, ...], now: float) -> None:
        """A session begins. What was held of an earlier one is the earlier one's."""
        self._taken[node] = now
        self._state.pop(node, None)
        for key in [key for key in self._partial if key[0] == node]:
            del self._partial[key]
        for key, down in self._down.items():
            if key[0] == node and down.answer is None:
                down.answer = packed(Answer(LATER))
        self.store.show(node, IN_SESSION)
        self._show_waiting()

    def _sealed(self, what: str, node: tuple[int, ...], unit: wire.Unit) -> None:
        if what == "beat":
            beat = wire.unpack_beat(unit.payload)
            if self._state.get(node) != beat.state:
                self._state[node] = beat.state
                self.store.show(node, IN_SESSION if beat.state == wire.OK
                                else f"{IN_SESSION}, {wire.STATES[beat.state]}")
            held = sum(1 for (to, _n), down in self._down.items()
                       if to == node and down.answer is None)
            self._seal(node, wire.Unit(wire.BEAT, 0, 0, 1, wire.pack_beat(
                wire.Beat(beat.counter, wire.OK, min(held, 0xFFFF)))))
        elif what == "call":
            frame = self._whole(node, unit)
            if frame is not None:
                for part in wire.cut(wire.ANSWER, unit.call, self._called(node, unit.call, frame)):
                    self._seal(node, part)
        elif what == "answer":
            frame = self._whole(node, unit)
            down = self._down.get((node, unit.call))
            if frame is not None and down is not None and down.answer is None:
                down.answer = frame
        elif what == "fetch":
            piece = self._piece(node, wire.unpack_fetch(unit.payload))
            self._seal(node, wire.Unit(wire.PIECE, 0, 0, 1, wire.pack_piece(piece)))

    def _whole(self, node: tuple[int, ...], unit: wire.Unit) -> bytes | None:
        """The frame ``unit`` completes, or ``None`` while parts are still to come. A part
        out of order, or a part of another call before the last arrives, drops what is
        held of that frame (§10)."""
        key = (node, unit.kind)
        held = self._partial.pop(key, [])
        if unit.part == 0:
            held = [unit]
        elif held and (held[0].call, held[0].parts) == (unit.call, unit.parts) \
                and unit.part == len(held):
            held = [*held, unit]
        else:
            return None
        if len(held) < unit.parts:
            self._partial[key] = held
            return None
        return wire.join(held)

    # -- a device's call ----------------------------------------------------------------
    def _home(self, path: tuple[int, ...]) -> Home | None:
        if path not in self._homes:
            found = self.store.home(path)
            if found is None:
                return None
            self._homes[path] = found
        return self._homes[path]

    def _called(self, node: tuple[int, ...], number: int, frame: bytes) -> bytes:
        """The answer to a call from the station at ``node``, as its packed frame."""
        digest = hashlib.sha256(frame).digest()
        before = self.store.remembered(node)
        if before is not None and (before.number, before.digest) == (number, digest):
            return before.answer                # the same call: the same answer, not performed
        where = self._home_of.get(node)
        if where is None:
            # A device with no home makes no call (§11).
            return self._remember(node, number, digest, Answer(REFUSED))
        at_a_sandbox = len(where) == 3
        home = None if at_a_sandbox else self._home(where)
        if (home is None and not at_a_sandbox) or self.store.fault(where):
            # No copy of that home is here to decide it on, or the copy is known not to be
            # what the instance holds. Not now: nothing is performed or remembered, and
            # the same call is decided once a person has put that right.
            return packed(Answer(LATER))
        try:
            bits = unpack(frame)
        except MpiFormatError:
            return self._remember(node, number, digest, Answer(MALFORMED))
        done = perform_at_a_sandbox(bits) if home is None else perform(home, bits)
        if done is None:
            return self._kept_for_the_instance(node, where, number, digest, bits, frame)
        answer = packed(done.answer)
        if done.answer.status != DONE or done.call is None or done.call.verb == "read":
            return self._remember(node, number, digest, done.answer)
        if self.store.full(len(frame)):
            return packed(Answer(FULL_OR_OCCUPIED))     # nothing was performed (§12)
        self.store.accept(node, number, digest, answer, home=where, changed=done.changed,
                          call=json.dumps(call_to_json(done.call)), said=DONE)
        if done.changed:
            self._homes[where] = with_changes(home, done.changed)
        return answer

    def _kept_for_the_instance(self, node: tuple[int, ...], where: tuple[int, ...], number: int,
                               digest: bytes, bits: str, frame: bytes) -> bytes:
        """A call that names the node itself: the instance's to decide, when it can."""
        try:
            call = decode_call(bits)
        except MpiFormatError:
            return self._remember(node, number, digest, Answer(MALFORMED))
        if self.store.full(len(frame)):
            return packed(Answer(FULL_OR_OCCUPIED))
        answer = packed(Answer(LATER))
        self.store.accept(node, number, digest, answer, home=where,
                          call=json.dumps(call_to_json(call)), said=None)
        return answer

    def _remember(self, node: tuple[int, ...], number: int, digest: bytes,
                  answer: Answer) -> bytes:
        said = packed(answer)
        self.store.accept(node, number, digest, said)
        return said

    # -- a file in pieces ---------------------------------------------------------------
    def _piece(self, node: tuple[int, ...], fetch: wire.Fetch) -> wire.Piece:
        found = self._files.get(fetch.digest) or self.store.file(fetch.digest)
        if found is None:
            return wire.Piece(wire.UNKNOWN, fetch.offset, 0, b"")
        home, size, path = found
        if home != self._home_of.get(node):
            return wire.Piece(wire.NOT_YOURS, fetch.offset, 0, b"")
        if fetch.digest not in self._files:
            # Checked whole, once, before a single octet of it is given out.
            try:
                octets = Path(path).read_bytes()
            except OSError:
                return wire.Piece(wire.LATER, fetch.offset, 0, b"")
            if len(octets) != size or hashlib.sha256(octets).digest() != fetch.digest:
                return wire.Piece(wire.LATER, fetch.offset, 0, b"")
            self._files[fetch.digest] = found
        try:
            with open(path, "rb") as file:
                file.seek(fetch.offset)
                data = file.read(fetch.want) if fetch.offset < size else b""
        except OSError:
            return wire.Piece(wire.LATER, fetch.offset, 0, b"")
        return wire.Piece(wire.HERE, fetch.offset, size, data)

    # -- a call down to a device --------------------------------------------------------
    def call(self, home: Iterable[int], frame: bytes) -> int | None:
        """Send ``frame`` (a call's packed frame) to the device whose home is ``home``.
        Returns the call's number, or ``None`` when that device holds no session: the
        caller is answered *later*, and nothing is held for a device that is not there."""
        where = tuple(home)
        nodes = [node for node, at in self._home_of.items() if at == where]
        if len(nodes) != 1:
            raise MpiFormatError("a call at a home names one device, and "
                                 f"{len(nodes)} have that home")
        node = nodes[0]
        if node not in self._taken:
            return None
        self._number = (self._number + 1) & 0xFFFF
        while (node, self._number) in self._down:
            self._number = (self._number + 1) & 0xFFFF
        units = wire.cut(wire.CALL, self._number, frame)
        for unit in units:
            self._seal(node, unit)
        self._down[node, self._number] = _Down(units, self._clock())
        return self._number

    def answered(self, home: Iterable[int], number: int) -> bytes | None:
        """The answer to a call made with :meth:`call`, once: ``None`` until it has come.
        *Later* when the device went silent, or began a new session, before answering."""
        where = tuple(home)
        for (node, made), down in list(self._down.items()):
            if made == number and self._home_of.get(node) == where and down.answer is not None:
                del self._down[node, made]
                return down.answer
        return None

    # -- time ---------------------------------------------------------------------------
    def tick(self) -> None:
        """Whatever is due: the bus's beat, a station gone silent, a waiting board gone,
        a call to a device sent again, a person's orders."""
        now = self._clock()
        if now >= self._beat_at:
            beat = self.principal.to_group(wire.BEAT, 0, wire.pack_beat(
                wire.Beat(self._beats & 0xFFFFFFFF, wire.OK, 0)))
            # Counted before it is sent: a beat a port could not carry is a beat lost on
            # the wire, and the next is due in its own time, not at once and for ever.
            self._beats += 1
            self._beat_at = now + wire.BEAT_EVERY
            self._send(beat)
        for node, at in list(self._taken.items()):
            if now - at >= wire.SILENT_AFTER:
                self._silent(node)
        gone = [key for key, at in self._heard.items() if now - at >= wire.SILENT_AFTER]
        for serial, key in gone:
            del self._heard[serial, key]
            if (serial, key) in self.principal.waiting:
                self.principal.gone(serial, key)
        if gone:
            self._show_waiting()
        for (node, _number), down in self._down.items():
            if down.answer is None and now - down.sent_at >= wire.AGAIN_AFTER \
                    and node in self._taken:
                down.sent_at = now               # whether or not the port carries it
                try:
                    for unit in down.units:      # the same call and number, sealed anew
                        self._seal(node, unit)
                except MpiFormatError:           # no session to seal it in after all
                    down.answer = packed(Answer(LATER))
        if now >= self._orders_at:
            self._orders_at = now + ORDERS_EVERY
            self._orders()

    def _silent(self, node: tuple[int, ...]) -> None:
        self.principal.silent(node)
        self._taken.pop(node, None)
        self._state.pop(node, None)
        for key in [key for key in self._partial if key[0] == node]:
            del self._partial[key]
        for (to, _number), down in self._down.items():
            if to == node and down.answer is None:
                down.answer = packed(Answer(LATER))
        self.store.show(node, SILENT)

    def _show_waiting(self) -> None:
        """Write what is waiting, when that has changed. The principal's list is the
        truth: it is bounded, and a board that is placed or begins a session leaves it."""
        waiting = self.principal.waiting
        for key in [key for key in self._heard if key not in waiting]:
            del self._heard[key]
        if frozenset(waiting) != self._shown:
            self._shown = frozenset(waiting)
            self.store.show_waiting(waiting.values())

    # -- a person's orders --------------------------------------------------------------
    def _orders(self) -> None:
        for order in self.store.orders():
            try:
                said = self._perform(order)
            except (MpiFormatError, StoreError, HomeError, KeyError, TypeError, ValueError,
                    OSError) as exc:
                self.store.ordered(order, done=False, said=str(exc) or type(exc).__name__)
            else:
                self.store.ordered(order, done=True, said=said)

    def _perform(self, order: Order) -> str:
        body = order.body
        if order.what == "place":
            return self._place(bytes.fromhex(body["serial"]), bytes.fromhex(body["key"]),
                               parse_path(body["node"]),
                               parse_path(body["home"]) if body.get("home") else None)
        if order.what == "retire":
            serial = bytes.fromhex(body["serial"])
            board = self.principal.boards.get(serial)
            self.principal.retire(serial)
            self.store.retire(serial)
            if board is not None:
                self._home_of.pop(board.node, None)
                self._taken.pop(board.node, None)
            return "its place is retired"
        if order.what == "home":
            home = loads(body["copy"])
            self.store.keep_home(home)
            self._homes[home.path] = home
            return f"a copy of {len(home.rows)} rows is kept"
        if order.what == "aside":
            return self._aside(parse_path(body["home"]), Path(body["out"]))
        if order.what == "file":
            digest = bytes.fromhex(body["digest"])
            octets = Path(body["path"]).read_bytes()
            if hashlib.sha256(octets).digest() != digest:
                raise ValueError("the file is not the one its digest names")
            found = (parse_path(body["home"]), len(octets), str(body["path"]))
            self.store.keep_file(digest, *found)
            self._files[digest] = found
            return f"{len(octets)} octets are kept"
        raise ValueError(f"{order.what!r} is not an order a node performs")

    def _aside(self, home: tuple[int, ...], out: Path) -> str:
        """Write the calls kept for ``home`` to ``out`` and take them out of the queue.
        The file is written and closed before a call leaves the queue, for its owner
        alone, and never over a file that is there."""
        kept = self.store.kept_for(home)
        if not kept:
            raise StoreError("no call is kept for that home")
        lines = [json.dumps({
            "home": format_path(one.home), "station": format_path(one.station),
            "number": one.number, "call": json.loads(one.call),
            "answered": None if one.said is None else STATUS_NAMES[one.said],
        }, ensure_ascii=False) for one in kept]
        handle = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(handle, "w", encoding="utf-8") as file:
            file.write("\n".join(lines) + "\n")
            file.flush()
            os.fsync(file.fileno())
        self.store.set_aside(kept)
        return f"{len(kept)} call(s) set aside in {out}"

    def _place(self, serial: bytes, key: bytes, node: tuple[int, ...],
               home: tuple[int, ...] | None) -> str:
        if home is not None and len(home) != 3 and self._home(home) is None:
            raise HomeError("no copy of that home is kept here; give the node one first")
        hello = self.principal.waiting.get((serial, key))
        before = self.principal.boards.get(serial)
        frame = self.principal.assign(serial, key, node, home)
        try:
            # Kept before the board is told, so a board is never told a place the node
            # would not remember.
            self.store.place(Placed(serial, key, node, home, hello.station_kind, hello.firmware))
        except BaseException:
            if before is None:
                self.principal.boards.pop(serial, None)
            else:
                self.principal.boards[serial] = before
            raise
        if before is not None:
            self._home_of.pop(before.node, None)
            self._taken.pop(before.node, None)
        self._home_of[node] = home
        self._show_waiting()
        at = wire.hardware.station_address(node)
        try:
            self._send(frame)
        except OSError as exc:
            # Its place is kept and it was never told. It goes on saying hello, so it is
            # shown waiting again, and placing it again tells it.
            return (f"its place at {at} is kept, but the board was not told "
                    f"({exc.strerror or exc}). It will be shown waiting again: place it again")
        return f"placed at {at}"

    # -- running ------------------------------------------------------------------------
    def hear(self, timeout: float = 0.25) -> None:
        """Wait up to ``timeout`` seconds for one frame, and take it."""
        frame = self.link.receive(timeout)
        if frame is not None:
            self.take(*frame)

    def step(self, timeout: float = 0.25) -> None:
        """Wait up to ``timeout`` seconds for one frame, take it, and do what is due.
        Whatever goes wrong is raised: :meth:`run` is what goes on past it."""
        self.hear(timeout)
        self.tick()

    def run(self, stop: threading.Event) -> None:
        """Step until ``stop`` is set, going on past a step that could not be finished
        (the module's docstring says why, and how it is said). Hearing and what is due
        are tried each in its turn, so a frame that cannot be taken does not hold back a
        beat, and a port that cannot send does not hold back a frame."""
        while not stop.is_set():
            for part in (self.hear, self.tick):
                try:
                    part()
                except LinkGone:
                    raise
                except Exception as exc:
                    self._could_not(exc)
                    stop.wait(AFTER_TROUBLE)

    def _could_not(self, exc: Exception) -> None:
        """Count a step that could not be finished, and say it where a person will look."""
        self._troubles += 1
        reason = f"{type(exc).__name__}: {exc}"
        if reason not in self._reasons and len(self._reasons) < REASONS_MOST:
            self._reasons.add(reason)
            print(f"a step could not be finished: {reason}", file=sys.stderr, flush=True)
        now = self._clock()
        if self._trouble_said_at is not None and now - self._trouble_said_at < TROUBLE_SAID_EVERY:
            return
        self._trouble_said_at = now
        try:
            self.store.say("bus", f"{self._troubles} step(s) could not be finished since "
                                  f"the node started; the last: {reason}")
        except Exception as again:
            # The store is what could not be written. The reason above went to the
            # node's output, and so does this.
            print(f"and the store could not be told: {type(again).__name__}: {again}",
                  file=sys.stderr, flush=True)


__all__ = ["AFTER_TROUBLE", "FRAME_MOST", "IN_SESSION", "ORDERS_EVERY", "REASONS_MOST", "SILENT",
           "TROUBLE_SAID_EVERY", "Node", "packed"]
