"""A board, simulated: a principal node tried with no board on the wire.

``wire.Station`` is a board as the standard describes one: what it keeps and what it
does with a unit. :class:`SimBoard` gives it a port and the fresh values a real board
draws from its generator, so that a node's store, its orders and its answers can be tried
on a desk, and a test can play a board against a node. The port is one with no address
of its own (``link``): on a wire in memory, or on a real one.

It is not a firmware and proves nothing about one. A firmware is right when it gives the
answers in the hardware repository's vectors (``hyphae-bus.md`` §16).
"""

from __future__ import annotations

import secrets
from collections.abc import Callable
from typing import Any

from micyte.core.mpi import MpiFormatError

from . import wire
from .link import MemoryBus


class SimBoard:
    """A board with ``serial`` on ``port``: a :class:`~.link.MemoryBus` (it is given a
    port of it) or any port with no address of its own. ``seed`` is its key (made here
    when not given), ``fresh(n)`` its generator."""

    def __init__(self, port: Any, serial: bytes, *, kind: int = wire.FAB_MOD,
                 seed: bytes | None = None, firmware: tuple[int, int, int] = (1, 0, 0),
                 behind: str = wire.NOBODY,
                 fresh: Callable[[int], bytes] = secrets.token_bytes) -> None:
        self._fresh = fresh
        self.station = wire.Station(serial, seed or fresh(wire.KEY_OCTETS), kind, firmware,
                                    fresh=fresh(wire.FRESH_OCTETS), behind=behind)
        self.port = port.port() if isinstance(port, MemoryBus) else port
        self.number = int.from_bytes(fresh(2), "big")
        self.beats = 0
        self.dropped = 0

    def put(self, frame: wire.Frame) -> None:
        destination, source, octets = frame
        self.port.send(destination, octets, source=source)

    def hear(self, wait: float = 0.0) -> list[tuple[str, object]]:
        """Everything the wire has handed this board since it last listened, as the
        board takes it. What it refuses is dropped and counted. ``wait`` is how long
        to wait for the first frame, on a wire where one takes time to arrive."""
        heard = []
        while (frame := self.port.receive(0.0 if heard else wait)) is not None:
            try:
                heard.append(self.station.take(frame))
            except MpiFormatError:
                self.dropped += 1
        return heard

    def hello(self) -> None:
        self.put(self.station.hello())

    def join(self) -> None:
        self.put(self.station.join(fresh=self._fresh(wire.FRESH_OCTETS),
                                   secret=self._fresh(wire.KEY_OCTETS)))

    def confirm(self) -> None:
        """Say which welcome was taken, and seal the session's first beat after it."""
        self.put(self.station.confirm())
        self.beats = 0
        self.beat()

    def beat(self, state: int = wire.OK, held: int = 0) -> None:
        self.put(self.station.send(wire.Unit(
            wire.BEAT, 0, 0, 1, wire.pack_beat(wire.Beat(self.beats, state, held)))))
        self.beats += 1

    def call(self, frame: bytes, number: int | None = None) -> int:
        """Make a call (its packed frame). With ``number`` the same call is sent again."""
        if number is None:
            self.number = (self.number + 1) & 0xFFFF
            number = self.number
        for unit in wire.cut(wire.CALL, number, frame):
            self.put(self.station.send(unit))
        return number

    def answer(self, number: int, frame: bytes) -> None:
        for unit in wire.cut(wire.ANSWER, number, frame):
            self.put(self.station.send(unit))

    def fetch(self, digest: bytes, offset: int, want: int = wire.PIECE_DATA_MAX) -> None:
        self.put(self.station.send(wire.Unit(
            wire.FETCH, 0, 0, 1, wire.pack_fetch(wire.Fetch(digest, offset, want)))))


__all__ = ["SimBoard"]
