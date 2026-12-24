"""The hardware tree: a device's id is its place, and a junction decides by comparing bits.

``docs/standards/mpi/hardware-tree.md`` is the specification, and it is a DRAFT. An
instance's own tree (``system-tree.md``) gains one branch, the root's fifth child, that
holds its hardware to any depth::

    1-5            the devices branch
    1-5-n          a network: one wired highway, and the manager that fronts it
    1-5-n-a        a device on that highway
    1-5-n-a-b      what is behind that device, and so on down

Rank is depth. A device answers to the node above it, and a network to the instance.

Two things follow from the way a path is already written in bits (``paths.encode_path``).
The gamma code is prefix-free, so a path's ordinals written one after another *with no
count* (its **route key**) begin with the route key of every node above it and with no
other node's. A junction that holds its own key therefore needs no table and reads no
field: it compares bits (:func:`decide`).

This module is pure, as the rest of the reference is. It reads and writes ids. It holds no
store, mints nothing and sends nothing.
"""

from __future__ import annotations

from collections.abc import Iterable

from .paths import ROOT, MpiFormatError, Reader, check_path, format_path, g, parse_path

#: The branch of a system tree that holds the instance's hardware: the root's fifth child.
DEVICES = 5

#: What a path beneath the devices branch names, read from its segment count.
KINDS = ("network", "device")

#: What a junction does with a frame, from its own key and the frame's (:func:`decide`).
MINE = "mine"
DOWN = "down"
PASS = "pass"

#: An Ethernet station address has six octets. The first says what the address is; the
#: route key is written in the five after it.
STATION_KEY_BITS = 40
#: ``02``: locally administered, one station. ``03``: locally administered, a group.
STATION_OCTET = 0x02
GROUP_OCTET = 0x03


def device(path: str | Iterable[int]) -> tuple[int, ...]:
    """A path beneath the devices branch, checked: a network (``1-5-n``) or a device at any
    depth beneath one.

    Three things are refused, each by name: a path that does not begin with ``1``, a path
    under another branch, and the branch by itself."""
    out = parse_path(path) if isinstance(path, str) else check_path(path)
    if not out or out[0] != ROOT[0]:
        raise MpiFormatError("a path of the system tree starts at its instance, which is 1")
    if len(out) < 2 or out[1] != DEVICES:
        raise MpiFormatError(
            f"a device is a node beneath the devices branch (1-{DEVICES}), not "
            f"{format_path(out)}")
    if len(out) == 2:
        raise MpiFormatError(f"1-{DEVICES} is the branch that holds the hardware, and names none")
    return out


def kind_of(path: str | Iterable[int]) -> str:
    """``network`` for ``1-5-n``, ``device`` for anything beneath one."""
    return KINDS[0] if len(device(path)) == 3 else KINDS[1]


def network_of(path: str | Iterable[int]) -> tuple[int, ...]:
    """The network a path is, or is beneath."""
    return device(path)[:3]


def rank(path: str | Iterable[int]) -> int:
    """How far beneath its network a node is: 0 for the network, 1 for a device on its
    highway, 2 for what is behind one."""
    return len(device(path)) - 3


def above(path: str | Iterable[int]) -> tuple[int, ...]:
    """The node a node answers to: the one above it, and for a network the instance."""
    out = device(path)
    return ROOT if len(out) == 3 else out[:-1]


# --------------------------------------------------------------------------- #
# The route key
# --------------------------------------------------------------------------- #
def route_key(path: str | Iterable[int]) -> str:
    """A node's route key: ``g(ordinal - 1)`` for each ordinal after the root, and no count.

    The instance's is the empty string. Any path of the system tree has one; a device's
    is what a junction compares."""
    out = parse_path(path) if isinstance(path, str) else check_path(path)
    if not out or out[0] != ROOT[0]:
        raise MpiFormatError("a path of the system tree starts at its instance, which is 1")
    return "".join(g(ordinal - 1) for ordinal in out[1:])


def path_of_key(key: str) -> tuple[int, ...]:
    """The path a route key spells. Refused when the bits are not whole ordinals."""
    reader = Reader(key)
    out = list(ROOT)
    while reader.left:
        out.append(reader.g("an ordinal of a route key") + 1)
    return tuple(out)


def decide(own: str, destination: str) -> str:
    """What a junction holding the route key ``own`` does with a frame for ``destination``.

    * the two are equal: the frame is :data:`MINE`;
    * ``own`` begins ``destination``: it is for a node beneath this one, and goes
      :data:`DOWN` its off-ramp;
    * anything else: it is somebody else's, and it :data:`PASS` es.

    Both are bit strings, and that is the point: the comparison is the whole of the
    decision. It is right because each is a run of whole gamma codes, and a gamma code is
    the start of no other."""
    for name, key in (("own", own), ("destination", destination)):
        if not isinstance(key, str) or key.strip("01"):
            raise MpiFormatError(f"the {name} route key is a string of bits")
    if destination == own:
        return MINE
    if destination.startswith(own):
        return DOWN
    return PASS


def decide_paths(own: str | Iterable[int], destination: str | Iterable[int]) -> str:
    """:func:`decide`, for two paths."""
    return decide(route_key(own), route_key(destination))


# --------------------------------------------------------------------------- #
# On Ethernet
# --------------------------------------------------------------------------- #
def fits_a_station(path: str | Iterable[int]) -> bool:
    """Whether a node's route key fits the five octets a station address has for it."""
    return len(route_key(path)) <= STATION_KEY_BITS


def _address(first: int, key: str) -> str:
    if len(key) > STATION_KEY_BITS:
        raise MpiFormatError(
            f"a route key of {len(key)} bits does not fit a station address "
            f"({STATION_KEY_BITS}); the node is reached through the nearest node above it "
            "whose key does")
    bits = f"{first:08b}" + key.ljust(STATION_KEY_BITS, "0")
    return ":".join(f"{int(bits[i:i + 8], 2):02x}" for i in range(0, 48, 8))


def station_address(path: str | Iterable[int]) -> str:
    """The Ethernet address of one device: ``02`` and its route key, left-aligned, the
    rest zeros."""
    return _address(STATION_OCTET, route_key(device(path)))


def group_address(path: str | Iterable[int]) -> str:
    """The Ethernet address of a node and everything beneath it: ``03`` and its route key."""
    return _address(GROUP_OCTET, route_key(device(path)))


def station_of(path: str | Iterable[int]) -> tuple[int, ...]:
    """The node whose station a frame for ``path`` is sent to: the node itself when its key
    fits an address, else the nearest node above it whose key does."""
    out = device(path)
    while len(out) > 3 and not fits_a_station(out):
        out = out[:-1]
    if not fits_a_station(out):
        raise MpiFormatError(f"no node at or above {format_path(device(path))} fits a station address")
    return out


def path_of_address(address: str) -> tuple[str, tuple[int, ...]]:
    """``("station" | "group", path)`` for an address this convention made.

    The key ends where only zeros are left: a gamma code holds a one, so zeros to the end
    spell no ordinal."""
    parts = address.split(":") if isinstance(address, str) else []
    if len(parts) != 6 or any(len(p) != 2 or p.strip("0123456789abcdef") for p in parts):
        raise MpiFormatError("a station address is six octets in lower-case hex, joined by ':'")
    first = int(parts[0], 16)
    if first not in (STATION_OCTET, GROUP_OCTET):
        raise MpiFormatError(f"an address of this convention begins 02 or 03, not {parts[0]}")
    bits = "".join(f"{int(p, 16):08b}" for p in parts[1:])
    key = bits.rstrip("0")
    # The last code of a key ends in a bit of its value, which may be a zero: give back the
    # zeros the strip took until the bits read as whole ordinals.
    for pad in range(len(bits) - len(key) + 1):
        try:
            path = path_of_key(key + "0" * pad)
        except MpiFormatError:
            continue
        return ("station" if first == STATION_OCTET else "group", device(path))
    raise MpiFormatError(f"{address} spells no route key")
