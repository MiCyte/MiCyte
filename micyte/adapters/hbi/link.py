"""The principal node's bus port: frames of type ``88b5``, and nothing else.

``hyphae-bus.md`` §3 and §17. A unit is the payload of one Ethernet II frame of type
``88b5``. The principal node's one wired port is the bus port: it carries no internet
protocol, it answers at the node's own ``02:`` address, and it takes what is sent to that
address and to everyone (a hello).

:class:`PacketLink` is that port on Linux: a packet socket bound to one interface and to
that one frame type, so no frame of another type is ever handed to the node and the node
can send no other. Such a socket is handed what arrives at the port and never what this
machine sends out of it (the system shows that only to a socket opened for every type), so
nothing here has to tell the two apart. It needs the right to open such a socket (``CAP_NET_RAW``) and nothing
more: it does not change the port. It **checks** that the port answers at the node's
address and refuses to open one that does not, saying the command that sets it, because a
node that renamed whatever port it was handed would one day rename the wrong one.

A port that is down for a while raises what the system says of it, and works again when
it is up. A port that has been taken away, or taken away and made again under the same
name, raises :class:`LinkGone`: the socket was bound to the port that was there, and
nothing will ever arrive on it.

:class:`MemoryBus` is a wire in memory, for a test and for trying a firmware's logic with
no board: every frame one port sends is handed to every other port, as a chain does.

Either kind of port may be opened with no address of its own. It is then handed every
frame of the bus's type and says whose frame it sends, which is what a board's controller
does with its filter off (§17): a board's address changes when it is placed, and a carried
board's frames leave from an address that is not its uni-mod's. That is the port a
simulated board uses (``sim``). The principal node's port always has its address.

A link hands up ``(destination, source, octets)``: the two addresses of a frame and its
payload, zeros and all. It reads neither. What a frame says, and whether it is believed,
is ``wire``'s to decide.
"""

from __future__ import annotations

import errno
import socket
from collections import deque
from pathlib import Path

from . import wire

#: An Ethernet II header: destination, source, type.
HEADER_OCTETS = 14
#: The most a frame of this bus is: the header and 1500 octets of payload.
FRAME_MOST = HEADER_OCTETS + 1500

Frame = tuple[str, str, bytes]


class LinkError(OSError):
    """The port cannot be opened as a bus port, and why."""


class LinkGone(LinkError):
    """The port this link was opened on is no longer there. Nothing sent or heard on the
    link will ever arrive, and only opening it anew can change that."""


#: What a packet socket says of an interface that is not there. It does not always say
#: it: the first thing heard after a port is taken away is that the network is down,
#: which is what a port that is coming back says too. So the port is looked for as well.
_GONE = (errno.ENODEV, errno.ENXIO)


def _octets(address: str) -> bytes:
    return bytes.fromhex(address.replace(":", ""))


def _text(octets: bytes) -> str:
    return ":".join(f"{octet:02x}" for octet in octets)


def _sent_from(own: str | None, source: str | None) -> str:
    """Whose frame a port sends: its own, or for a port with no address the one named."""
    if own is None:
        if source is None:
            raise LinkError("a port with no address of its own says whose frame it sends")
        return source
    if source is not None and source != own:
        raise LinkError("a port sends from its own address and no other")
    return own


def frame_of(destination: str, source: str, octets: bytes) -> bytes:
    """The Ethernet frame that carries ``octets`` (a unit, with its zeros)."""
    if len(octets) > FRAME_MOST - HEADER_OCTETS:
        raise LinkError("a unit is at most 1500 octets with its header")
    return _octets(destination) + _octets(source) + wire.ETHERTYPE.to_bytes(2, "big") + octets


def read_frame(frame: bytes) -> Frame | None:
    """``(destination, source, payload)`` of an Ethernet frame of this bus's type, or
    ``None`` for a frame of any other type, which a station drops (§3)."""
    if len(frame) < HEADER_OCTETS or int.from_bytes(frame[12:14], "big") != wire.ETHERTYPE:
        return None
    return _text(frame[:6]), _text(frame[6:12]), bytes(frame[HEADER_OCTETS:])


class PacketLink:
    """The bus port ``interface``, answering at ``address``. With ``address`` ``None`` it
    is a port with no address of its own (see the module's docstring)."""

    def __init__(self, interface: str, address: str | None, *,
                 sys_net: str = "/sys/class/net") -> None:
        if not hasattr(socket, "AF_PACKET"):
            raise LinkError("a bus port needs a packet socket, which this system does not offer")
        try:
            have = (Path(sys_net) / interface / "address").read_text(encoding="ascii").strip().lower()
        except OSError:
            raise LinkError(f"{interface} is not a port of this machine") from None
        if address is not None and have != address:
            raise LinkError(
                f"{interface} answers at {have}, and this node's place is {address}. "
                f"Set it first: ip link set dev {interface} down; "
                f"ip link set dev {interface} address {address}; ip link set dev {interface} up")
        self.interface, self.address = interface, address
        try:
            self._socket = socket.socket(socket.AF_PACKET, socket.SOCK_RAW,
                                         socket.htons(wire.ETHERTYPE))
            self._socket.bind((interface, wire.ETHERTYPE))
            self._index = socket.if_nametoindex(interface)
        except PermissionError:
            raise LinkError("opening a bus port needs CAP_NET_RAW (see the node's unit)") from None
        except OSError as exc:
            raise LinkError(f"{interface}: {exc.strerror or exc}") from None

    def _failed(self, exc: OSError) -> OSError:
        """What a send or a receive that failed is: the port gone for good, or ``exc``."""
        try:
            there = socket.if_nametoindex(self.interface) == self._index
        except OSError:
            there = False
        if exc.errno in _GONE or not there:
            return LinkGone(f"{self.interface} is no longer the port this node was started on")
        return exc

    def send(self, destination: str, octets: bytes, source: str | None = None) -> None:
        frame = frame_of(destination, _sent_from(self.address, source), octets)
        try:
            self._socket.send(frame)
        except OSError as exc:
            raise self._failed(exc) from None

    def receive(self, timeout: float = 0.25) -> Frame | None:
        """One frame sent to this port or to everyone (every frame of the bus's type, for
        a port with no address), or ``None`` when none came. A port that is down for a
        while raises what the system says of it; one that has been taken away raises
        :class:`LinkGone`."""
        self._socket.settimeout(max(float(timeout), 0.0))
        try:
            frame = self._socket.recv(FRAME_MOST + 4)
        except (TimeoutError, BlockingIOError):
            return None
        except OSError as exc:
            raise self._failed(exc) from None
        read = read_frame(frame)
        if read is None:
            return None
        if self.address is not None and read[0] not in (self.address, wire.BROADCAST):
            return None
        return read

    def close(self) -> None:
        self._socket.close()


class MemoryPort:
    """One port of a :class:`MemoryBus`. With an ``address`` it takes what a controller
    set to that address would: what is sent to it, and to everyone. Without one it is
    handed every frame, as a controller run with its filter off is (§17)."""

    def __init__(self, bus: MemoryBus, address: str | None) -> None:
        self._bus, self.address = bus, address
        self._waiting: deque[Frame] = deque()

    def send(self, destination: str, octets: bytes, source: str | None = None) -> None:
        self._bus.carry(self, (destination, _sent_from(self.address, source), bytes(octets)))

    def receive(self, timeout: float = 0.0) -> Frame | None:
        return self._waiting.popleft() if self._waiting else None

    def close(self) -> None:
        self._bus.ports.remove(self)


class MemoryBus:
    """A wire in memory. Frames arrive in the order they were sent, or not at all."""

    def __init__(self) -> None:
        self.ports: list[MemoryPort] = []
        self.carried: list[Frame] = []

    def port(self, address: str | None = None) -> MemoryPort:
        made = MemoryPort(self, address)
        self.ports.append(made)
        return made

    def carry(self, sender: MemoryPort | None, frame: Frame) -> None:
        """Hand ``frame`` to every port but its sender. ``sender`` is ``None`` for a
        frame somebody else put on the wire."""
        self.carried.append(frame)
        for port in self.ports:
            if port is sender:
                continue
            if port.address is None or frame[0] in (port.address, wire.BROADCAST):
                port._waiting.append(frame)


__all__ = ["FRAME_MOST", "HEADER_OCTETS", "Frame", "LinkError", "LinkGone", "MemoryBus",
           "MemoryPort", "PacketLink", "frame_of", "read_frame"]
