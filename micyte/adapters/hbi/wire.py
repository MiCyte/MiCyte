"""What crosses a Hyphae Bus, read and written: HBI version 1.

A Hyphae Bus is the wired chain an instance's devices sit on: a principal node at its head,
junctions (uni-mods) along it, and behind a junction a device that drives one machine (a
fab-mod). HBI is what the chain carries. The standard is a page of the MiCyte/Hardware
repository, ``hyphae-bus.md``. This module is that repository's reference,
``reference/hbi.py``, carried here so that the package and a board's firmware are held to
one text.

**Below its header this file is the reference's, line for line.** Nothing beneath the line
that begins the constants is edited here. A change is made in MiCyte/Hardware, where the
vectors are, and carried over. ``micyte/tests/unit/data/hbi/`` holds that repository's own
check and its vectors, and ``test_the_bus_adapter_gives_the_hardware_vectors`` runs the one
against this module with the other.

The header is the package's own. It finds the hardware tree where the package keeps it
(``micyte.core.mpi.hardware``: the same rules, held to the same vectors) and the four
constructions the bus names (Ed25519, X25519, ChaCha20-Poly1305, HKDF with SHA-256) in the
``cryptography`` library.

**An extra, not a dependency**, as a seat's key is (``micyte.adapters.ed25519``):
``pip install "micyte[keys]"``. Without the library this module still imports, and what in
it is octets and integers still works: a unit, a path, a hello read and written. What
signs, checks, exchanges or seals raises :class:`LibraryMissing`, and :func:`available`
says which it will be.

Everything here is bytes and integers. No socket is opened and nothing is random: a value
that must be fresh, or secret, is handed in by the caller, which is what lets the vectors
say every octet. ``Station`` and ``Principal`` are the two sides as the page describes
them, with nothing in them but what the page says each keeps.

THE KEYS IN THE VECTORS ARE PUBLISHED. They are for checking an implementation and must
never be put on a board.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable
from dataclasses import dataclass

from micyte.core.mpi import hardware
from micyte.core.mpi.paths import MpiFormatError


class LibraryMissing(RuntimeError):
    """The bus's keys need the ``cryptography`` library: ``pip install "micyte[keys]"``."""


try:
    from cryptography.exceptions import InvalidSignature, InvalidTag
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric.ed25519 import (
        Ed25519PrivateKey,
        Ed25519PublicKey,
    )
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
    from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
except ImportError:
    _LIBRARY = False

    class _Missing:
        """Stands where a construction of the library would be, and refuses to be used."""

        def __init__(self, what: str) -> None:
            self._what = what

        def _refuse(self, *args: object, **kwargs: object):
            raise LibraryMissing(
                f'{self._what} needs the cryptography library: pip install "micyte[keys]"')

        __call__ = _refuse

        def __getattr__(self, name: str):
            self._refuse()

    class InvalidSignature(Exception):  # type: ignore[no-redef]
        """Never raised here: the library that raises it is not installed."""

    class InvalidTag(Exception):  # type: ignore[no-redef]
        """Never raised here: the library that raises it is not installed."""

    Ed25519PrivateKey = Ed25519PublicKey = _Missing("a key that signs")  # type: ignore[assignment,misc]
    X25519PrivateKey = X25519PublicKey = _Missing("a session's exchange")  # type: ignore[assignment,misc]
    ChaCha20Poly1305 = _Missing("a sealed unit")  # type: ignore[assignment,misc]
    HKDF = hashes = _Missing("a session's keys")  # type: ignore[assignment,misc]
    Encoding = PublicFormat = _Missing("a key's public half")  # type: ignore[assignment,misc]
else:
    _LIBRARY = True


def available() -> bool:
    """Whether this process can sign, check, exchange and seal: the library is there."""
    return _LIBRARY


# -- constants on the wire: appended to, never renumbered -------------------------------

#: The Ethernet frame type of an HBI unit: IEEE 802's first local experimental type. It
#: marks a wire that is closed to equipment outside this convention (hyphae-bus.md §3).
ETHERTYPE = 0x88B5

VERSION = 1

CALL = 1      # a call, as its packed frame (leans-on.md §5)
ANSWER = 2    # the answer to the call of the same number
HELLO = 3     # a board with no place says it is here, and shows its key
ASSIGN = 4    # the principal node gives a board its place, its home and the principal's key
BEAT = 5      # a station, or the principal node, says it is still here
JOIN = 6      # a placed station asks for a session
WELCOME = 7   # the principal node makes it
FETCH = 8     # a station asks for a piece of a file by the file's digest
PIECE = 9     # the piece
CONFIRM = 10  # the station says which welcome it took, and the session begins
KINDS = {CALL: "call", ANSWER: "answer", HELLO: "hello", ASSIGN: "assign", BEAT: "beat",
         JOIN: "join", WELCOME: "welcome", FETCH: "fetch", PIECE: "piece", CONFIRM: "confirm"}

#: Signed whoever they are sent to: each is said before, or in order to make, a session.
ALWAYS_SIGNED = (HELLO, ASSIGN, JOIN, WELCOME, CONFIRM)
#: What each side sends. A unit of any other kind from that side is dropped.
FROM_A_STATION = (CALL, ANSWER, HELLO, BEAT, JOIN, FETCH, CONFIRM)
FROM_THE_PRINCIPAL = (CALL, ANSWER, ASSIGN, BEAT, WELCOME, PIECE)
#: The only kinds the principal node sends to a group. A group has no session, so they
#: are signed, and carry the principal's count.
TO_A_GROUP = (CALL, BEAT)
#: A frame may be longer than one unit. Nothing else is.
IN_PARTS = (CALL, ANSWER)

HEADER_OCTETS = 8
#: The most payload one unit carries: an Ethernet payload of 1500 less the header.
UNIT_PAYLOAD_MAX = 1500 - HEADER_OCTETS
#: The least an Ethernet payload may be. A shorter unit is followed by zeros.
ETHERNET_PAYLOAD_MIN = 46
PARTS_MAX = 255

KEY_OCTETS = 32        # an Ed25519 public key, and an X25519 one
SIGNATURE_OCTETS = 64
TAG_OCTETS = 16
COUNT_OCTETS = 8
FRESH_OCTETS = 8
DIGEST_OCTETS = 32

#: What a sealed unit has room for: its payload less the count in front and the tag behind.
SEALED_MAX = UNIT_PAYLOAD_MAX - COUNT_OCTETS - TAG_OCTETS
#: What a unit signed for a group has room for: less the count and the signature.
GROUP_MAX = UNIT_PAYLOAD_MAX - COUNT_OCTETS - SIGNATURE_OCTETS

#: What every signature of this convention begins with, so that a key used here signs
#: nothing that could be read as anything else.
LABEL = b"micyte.hbi.v1\x00"
SESSION_LABEL = b"micyte.hbi.v1 session\x00"

#: First octet of a station that has no place yet: assigned by its owner, for one
#: station, and never the ``02`` of a placed one.
UNPLACED_OCTET = 0x06
BROADCAST = "ff:ff:ff:ff:ff:ff"
NOBODY = "00:00:00:00:00:00"

SERIAL_OCTETS = 8

# what a station is, as it says in its hello
OTHER, UNI_MOD, FAB_MOD = 0, 1, 2
STATION_KINDS = {OTHER: "other", UNI_MOD: "uni-mod", FAB_MOD: "fab-mod"}

# what a station says of itself in a beat
OK, BUSY, FAULT = 0, 1, 2
STATES = {OK: "ok", BUSY: "busy", FAULT: "fault"}

# what a piece says of the file that was asked for
HERE, UNKNOWN, LATER, NOT_YOURS = 0, 1, 2, 3
PIECE_STATES = {HERE: "here", UNKNOWN: "unknown", LATER: "later", NOT_YOURS: "not yours"}
#: The most octets of a file one piece carries: a sealed unit less the piece's own fields.
PIECE_DATA_MAX = SEALED_MAX - 17

# the line to a carried board
LINE_VERSION = 1
LINE_UNIT, LINE_GREETING = 1, 2

# seconds: when a side speaks without being asked, and how long it waits
HELLO_EVERY = 5         # a board with no place says hello
BEAT_EVERY = 10         # a station in its session, and the principal node to its bus
AGAIN_AFTER = 2         # a call, a fetch or a confirm that was not answered is sent again
JOIN_AGAIN_AFTER = 5    # a join that was not welcomed is made again, new
SILENT_AFTER = 30       # nothing from the other side: a session is over, a waiting board is gone


def _octets(value: bytes, count: int, what: str) -> bytes:
    if not isinstance(value, (bytes, bytearray)) or len(value) != count:
        raise MpiFormatError(f"{what} is {count} octets")
    return bytes(value)


def _serial(serial: bytes) -> bytes:
    return _octets(serial, SERIAL_OCTETS, "a serial")


def _address_octets(address: str) -> bytes:
    parts = address.split(":") if isinstance(address, str) else []
    if len(parts) != 6 or any(len(p) != 2 or p.strip("0123456789abcdef") for p in parts):
        raise MpiFormatError("a station address is six octets in lower-case hex, joined by ':'")
    return bytes(int(p, 16) for p in parts)


def _address_text(octets: bytes) -> str:
    return ":".join(f"{o:02x}" for o in octets)


# -- the unit ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Unit:
    """One HBI unit: what one Ethernet frame of type ``ETHERTYPE`` carries.

    The same shape says a unit as it is MEANT (its payload is a frame, a beat, a piece)
    and as it is SENT (its payload is that, sealed or signed). ``seal`` and ``sign`` turn
    the first into the second, ``open_sealed`` and ``verify`` the second into the first.
    """

    kind: int
    call: int          # the caller's number for this call; its answer carries the same
    part: int          # which part of the frame this is, from 0
    parts: int         # how many parts the frame was cut into, 1 or more
    payload: bytes


def _header(kind: int, call: int, part: int, parts: int, length: int) -> bytes:
    if kind not in KINDS:
        raise MpiFormatError(f"{kind} is not a kind of unit")
    if not 0 <= call <= 0xFFFF:
        raise MpiFormatError("a call number is 0 to 65535")
    if not 1 <= parts <= PARTS_MAX:
        raise MpiFormatError(f"a frame is cut into 1 to {PARTS_MAX} parts")
    if not 0 <= part < parts:
        raise MpiFormatError("a part is numbered from 0 to one less than the count")
    if not 0 <= length <= UNIT_PAYLOAD_MAX:
        raise MpiFormatError(f"a unit carries at most {UNIT_PAYLOAD_MAX} octets")
    if kind not in IN_PARTS and parts != 1:
        raise MpiFormatError("only a call and an answer are cut into parts")
    return bytes([VERSION, kind]) + call.to_bytes(2, "big") + bytes([part, parts]) \
        + length.to_bytes(2, "big")


def pack_unit(unit: Unit, *, pad: bool = True) -> bytes:
    """The octets of a unit. On Ethernet it is padded with zeros to the least payload;
    on the line to a carried board (``pad=False``) it is not."""
    out = _header(unit.kind, unit.call, unit.part, unit.parts, len(unit.payload)) + unit.payload
    return out + bytes(max(0, ETHERNET_PAYLOAD_MIN - len(out))) if pad else out


def unpack_unit(octets: bytes) -> Unit:
    """Read a unit. Octets after its stated length are Ethernet's padding and are
    ignored only when every one of them is zero."""
    if len(octets) < HEADER_OCTETS:
        raise MpiFormatError("a unit is cut short")
    if octets[0] != VERSION:
        raise MpiFormatError(f"version {octets[0]} is not read here")
    kind, call = octets[1], int.from_bytes(octets[2:4], "big")
    part, parts = octets[4], octets[5]
    length = int.from_bytes(octets[6:8], "big")
    if kind not in KINDS:
        raise MpiFormatError(f"{kind} is not a kind of unit")
    if parts < 1 or part >= parts:
        raise MpiFormatError("a part is numbered from 0 to one less than the count")
    if length > UNIT_PAYLOAD_MAX or HEADER_OCTETS + length > len(octets):
        raise MpiFormatError("a unit is cut short")
    if any(octets[HEADER_OCTETS + length:]):
        raise MpiFormatError("octets after a unit's length are not zero")
    if kind not in IN_PARTS and parts != 1:
        raise MpiFormatError("only a call and an answer are cut into parts")
    return Unit(kind, call, part, parts, bytes(octets[HEADER_OCTETS:HEADER_OCTETS + length]))


def cut(kind: int, call: int, frame: bytes) -> list[Unit]:
    """A call or an answer as the units that carry it, in order, as they are meant. Each
    is then sealed, so a part is what a sealed unit has room for."""
    if kind not in IN_PARTS:
        raise MpiFormatError("only a call and an answer are cut into parts")
    if not frame:
        raise MpiFormatError("a call and an answer carry a frame")
    pieces = [frame[i:i + SEALED_MAX] for i in range(0, len(frame), SEALED_MAX)]
    if len(pieces) > PARTS_MAX:
        raise MpiFormatError(f"a frame longer than {PARTS_MAX} parts is not carried")
    return [Unit(kind, call, index, len(pieces), piece) for index, piece in enumerate(pieces)]


def join(units: Iterable[Unit]) -> bytes:
    """The frame a run of opened units carries. They are one frame's, whole and in order."""
    units = list(units)
    if not units:
        raise MpiFormatError("no unit")
    first = units[0]
    if first.kind not in IN_PARTS:
        raise MpiFormatError("only a call and an answer are cut into parts")
    if len(units) != first.parts:
        raise MpiFormatError("a part is missing")
    for index, unit in enumerate(units):
        if (unit.kind, unit.call, unit.parts) != (first.kind, first.call, first.parts):
            raise MpiFormatError("the parts are not one frame's")
        if unit.part != index:
            raise MpiFormatError("the parts are out of order")
        if index < len(units) - 1 and len(unit.payload) != SEALED_MAX:
            raise MpiFormatError("every part but the last is full")
    frame = b"".join(unit.payload for unit in units)
    if not frame:
        raise MpiFormatError("a call and an answer carry a frame")
    return frame


# -- a path as octets -------------------------------------------------------------------

def pack_path(path: str | Iterable[int]) -> bytes:
    """A path without its root, as the standard packs any run of bits: ``g(count)`` and
    ``g(ordinal - 1)`` for each, a ``1`` in front, read as a big-endian integer."""
    ordinals = hardware.parse_path(path) if isinstance(path, str) else hardware.check_path(path)
    rest = ordinals[1:]
    bits = hardware.g(len(rest)) + "".join(hardware.g(o - 1) for o in rest)
    whole = "1" + bits
    return int(whole, 2).to_bytes((len(whole) + 7) // 8, "big")


def unpack_path(octets: bytes) -> tuple[int, ...]:
    """The path a packed path spells, with its root. One spelling only: zeros in front
    are refused, because a length says how long the path is."""
    if not octets or octets[0] == 0:
        raise MpiFormatError("a packed path begins with its first octet")
    whole = bin(int.from_bytes(octets, "big"))[2:]
    reader = hardware.Reader(whole[1:])
    count = reader.g("a path's count")
    if count > reader.left:
        raise MpiFormatError("cut off in a path")
    rest = tuple(reader.g("an ordinal") + 1 for _ in range(count))
    if reader.left:
        raise MpiFormatError("bits are left over after a path")
    return hardware.check_path(hardware.ROOT + rest)


# -- keys -------------------------------------------------------------------------------
#
# A board and the principal node each hold one Ed25519 key. It signs; it never encrypts.
# What it signs always begins with ``LABEL`` and the two addresses of the Ethernet frame.

def public_key(seed: bytes) -> bytes:
    """The public half of the Ed25519 key whose 32-octet seed this is (RFC 8032 §5.1.5)."""
    private = Ed25519PrivateKey.from_private_bytes(_octets(seed, KEY_OCTETS, "a key's seed"))
    return private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)


def fingerprint(public: bytes) -> str:
    """A key as a person compares it: the first eight octets of its SHA-256, in four
    groups of four hex digits."""
    digest = hashlib.sha256(_octets(public, KEY_OCTETS, "a public key")).hexdigest()[:16]
    return "-".join(digest[i:i + 4] for i in range(0, 16, 4))


def signature(seed: bytes, message: bytes) -> bytes:
    """An Ed25519 signature: pure, no context, SHA-512 inside (RFC 8032 §5.1.6)."""
    return Ed25519PrivateKey.from_private_bytes(_octets(seed, KEY_OCTETS, "a key's seed")).sign(message)


def signed_by(public: bytes, message: bytes, said: bytes) -> bool:
    try:
        Ed25519PublicKey.from_public_bytes(_octets(public, KEY_OCTETS, "a public key")).verify(
            _octets(said, SIGNATURE_OCTETS, "a signature"), message)
    except (InvalidSignature, ValueError):
        return False
    return True


def exchange_public(secret: bytes) -> bytes:
    """The public half of an X25519 secret (RFC 7748 §6.1)."""
    private = X25519PrivateKey.from_private_bytes(_octets(secret, KEY_OCTETS, "an exchange secret"))
    return private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)


def exchange(secret: bytes, public: bytes) -> bytes:
    """What two sides share: X25519 of one's secret and the other's public half. An
    answer of all zeros is refused: it is what a point of small order gives, whoever
    holds the secret."""
    try:
        shared = X25519PrivateKey.from_private_bytes(
            _octets(secret, KEY_OCTETS, "an exchange secret")).exchange(
            X25519PublicKey.from_public_bytes(_octets(public, KEY_OCTETS, "an exchange key")))
    except ValueError:
        raise MpiFormatError("the two exchange keys share nothing") from None
    if not any(shared):
        raise MpiFormatError("the two exchange keys share nothing")
    return shared


def hkdf(salt: bytes, secret: bytes, info: bytes, length: int) -> bytes:
    """HKDF with SHA-256 (RFC 5869)."""
    return HKDF(algorithm=hashes.SHA256(), length=length, salt=salt, info=info).derive(secret)


def aead_seal(key: bytes, nonce: bytes, plain: bytes, said: bytes) -> bytes:
    """ChaCha20-Poly1305 (RFC 8439 §2.8): the ciphertext, then the 16-octet tag."""
    return ChaCha20Poly1305(_octets(key, KEY_OCTETS, "a session key")).encrypt(nonce, plain, said)


def aead_open(key: bytes, nonce: bytes, boxed: bytes, said: bytes) -> bytes | None:
    try:
        return ChaCha20Poly1305(_octets(key, KEY_OCTETS, "a session key")).decrypt(nonce, boxed, said)
    except InvalidTag:
        return None


# -- a unit signed ----------------------------------------------------------------------

def _said_of(destination: str, source: str, head: bytes) -> bytes:
    """What every proof on this wire covers besides the payload: who the frame is to,
    who it is from, and the unit's own header."""
    return _address_octets(destination) + _address_octets(source) + head


def sign(seed: bytes, destination: str, source: str, unit: Unit) -> Unit:
    """The unit as sent: its payload, then the sender's signature over the label, the two
    addresses, the header as sent and the payload."""
    if unit.parts != 1:
        raise MpiFormatError("a signed unit is one part")
    if len(unit.payload) > UNIT_PAYLOAD_MAX - SIGNATURE_OCTETS:
        raise MpiFormatError("a signed unit has no room for that")
    head = _header(unit.kind, unit.call, 0, 1, len(unit.payload) + SIGNATURE_OCTETS)
    said = signature(seed, LABEL + _said_of(destination, source, head) + unit.payload)
    return Unit(unit.kind, unit.call, 0, 1, unit.payload + said)


def verify(public: bytes, destination: str, source: str, sent: Unit) -> Unit:
    """The unit as meant, when ``public`` signed it as sent to and from these addresses."""
    if sent.parts != 1 or len(sent.payload) < SIGNATURE_OCTETS:
        raise MpiFormatError("a signed unit is one part and ends with a signature")
    body, said = sent.payload[:-SIGNATURE_OCTETS], sent.payload[-SIGNATURE_OCTETS:]
    head = _header(sent.kind, sent.call, 0, 1, len(sent.payload))
    if not signed_by(public, LABEL + _said_of(destination, source, head) + body, said):
        raise MpiFormatError("the signature is not that key's")
    return Unit(sent.kind, sent.call, 0, 1, body)


# -- a unit sealed ----------------------------------------------------------------------

def seal(key: bytes, count: int, destination: str, source: str, unit: Unit) -> Unit:
    """The unit as sent in a session: the sender's count, the payload sealed under the
    key of its direction, and the tag. The addresses and the header are covered and
    are not hidden."""
    if unit.kind in ALWAYS_SIGNED:
        raise MpiFormatError(f"a {KINDS.get(unit.kind, unit.kind)} is signed, not sealed")
    if not 0 <= count < 1 << 64:
        raise MpiFormatError("a count is 0 to 2^64 - 1")
    if len(unit.payload) > SEALED_MAX:
        raise MpiFormatError(f"a sealed unit carries at most {SEALED_MAX} octets")
    head = _header(unit.kind, unit.call, unit.part, unit.parts,
                   COUNT_OCTETS + len(unit.payload) + TAG_OCTETS)
    said = count.to_bytes(COUNT_OCTETS, "big")
    boxed = aead_seal(key, bytes(4) + said, unit.payload, _said_of(destination, source, head))
    return Unit(unit.kind, unit.call, unit.part, unit.parts, said + boxed)


def open_sealed(key: bytes, destination: str, source: str, sent: Unit, *,
                above: int = -1) -> tuple[Unit, int]:
    """The unit as meant and the count it came with. ``above`` is the highest count
    already taken in this session and direction: a count that is not above it is a unit
    seen before, or one older than a unit seen, and is refused before anything is opened."""
    if sent.kind in ALWAYS_SIGNED:
        raise MpiFormatError(f"a {KINDS.get(sent.kind, sent.kind)} is signed, not sealed")
    if len(sent.payload) < COUNT_OCTETS + TAG_OCTETS:
        raise MpiFormatError("a sealed unit is cut short")
    count = int.from_bytes(sent.payload[:COUNT_OCTETS], "big")
    if count <= above:
        raise MpiFormatError("a count that is not above the last one taken")
    head = _header(sent.kind, sent.call, sent.part, sent.parts, len(sent.payload))
    plain = aead_open(key, bytes(4) + sent.payload[:COUNT_OCTETS], sent.payload[COUNT_OCTETS:],
                      _said_of(destination, source, head))
    if plain is None:
        raise MpiFormatError("the unit does not open under that key")
    return Unit(sent.kind, sent.call, sent.part, sent.parts, plain), count


def form(kind: int, destination: str) -> str:
    """``"signed"`` or ``"sealed"``: how a unit of this kind is sent to that address."""
    if kind not in KINDS:
        raise MpiFormatError(f"{kind} is not a kind of unit")
    if kind in ALWAYS_SIGNED:
        return "signed"
    first = _address_octets(destination)[0]
    if first == hardware.GROUP_OCTET:
        if kind not in TO_A_GROUP:
            raise MpiFormatError("only a call and a beat are sent to a group")
        return "signed"
    if first != hardware.STATION_OCTET:
        raise MpiFormatError("a sealed unit is sent to one placed station")
    return "sealed"


def sends(who: str, kind: int) -> bool:
    """Whether ``who`` (``"station"`` or ``"principal"``) ever sends a unit of this kind.
    A unit of a kind its sender does not send is dropped, whatever key it opens under."""
    if kind not in KINDS:
        raise MpiFormatError(f"{kind} is not a kind of unit")
    if who not in ("station", "principal"):
        raise MpiFormatError("a sender is a station or the principal node")
    return kind in (FROM_A_STATION if who == "station" else FROM_THE_PRINCIPAL)


# -- the principal's count --------------------------------------------------------------

def group_count(boot: int, sent: int) -> int:
    """The count of a unit the principal node signs for a group: how many times the node
    has started, then how many such units it has sent since. It only ever goes up, and a
    start is one write to the node's store."""
    if not 1 <= boot <= 0xFFFFFFFF or not 0 <= sent <= 0xFFFFFFFF:
        raise MpiFormatError("a start and a count since it are each 32 bits, and a start is 1 or more")
    return (boot << 32) | sent


def pack_group(count: int, content: bytes) -> bytes:
    if not 0 <= count < 1 << 64:
        raise MpiFormatError("a count is 0 to 2^64 - 1")
    if len(content) > GROUP_MAX:
        raise MpiFormatError(f"a unit for a group carries at most {GROUP_MAX} octets")
    return count.to_bytes(COUNT_OCTETS, "big") + content


def unpack_group(body: bytes) -> tuple[int, bytes]:
    if len(body) < COUNT_OCTETS:
        raise MpiFormatError("a unit for a group begins with its count")
    return int.from_bytes(body[:COUNT_OCTETS], "big"), bytes(body[COUNT_OCTETS:])


# -- a station with no place ------------------------------------------------------------

def unplaced_address(serial: bytes) -> str:
    """The address a station uses until it is given its place: ``06`` and the first five
    octets of the SHA-256 of its serial. Made by rule, so the principal node can say
    which board a hello came from, and never the address of a placed station."""
    return _address_text(bytes([UNPLACED_OCTET]) + hashlib.sha256(_serial(serial)).digest()[:5])


# -- hello ------------------------------------------------------------------------------

@dataclass(frozen=True)
class Hello:
    serial: bytes                     # the board's own, 8 octets
    station_kind: int                 # OTHER, UNI_MOD or FAB_MOD
    firmware: tuple[int, int, int]
    behind: str                       # the station it is wired behind, or all zeros
    fresh: bytes                      # 8 octets the board chose when it started
    key: bytes                        # the board's public key, which signs this hello


def pack_hello(hello: Hello) -> bytes:
    if hello.station_kind not in STATION_KINDS:
        raise MpiFormatError(f"{hello.station_kind} is not a kind of station")
    if len(hello.firmware) != 3 or any(not 0 <= n <= 255 for n in hello.firmware):
        raise MpiFormatError("a firmware version is three numbers of 0 to 255")
    return _serial(hello.serial) + bytes([hello.station_kind, *hello.firmware]) \
        + _address_octets(hello.behind) + _octets(hello.fresh, FRESH_OCTETS, "a fresh value") \
        + _octets(hello.key, KEY_OCTETS, "a public key")


def unpack_hello(body: bytes) -> Hello:
    if len(body) != 58:
        raise MpiFormatError("a hello is 58 octets and its signature")
    kind = body[8]
    if kind not in STATION_KINDS:
        raise MpiFormatError(f"{kind} is not a kind of station")
    return Hello(body[:8], kind, (body[9], body[10], body[11]), _address_text(body[12:18]),
                 body[18:26], body[26:58])


# -- assign -----------------------------------------------------------------------------

@dataclass(frozen=True)
class Assign:
    serial: bytes                     # whose place this is
    fresh: bytes                      # the board's own fresh value, said back to it
    node: tuple[int, ...]             # the device node it is given
    home: tuple[int, ...] | None      # the node beneath 1-4 it writes to, or none
    key: bytes                        # the principal node's public key, which signs this


def _home(path: Iterable[int]) -> tuple[int, ...]:
    ordinals = hardware.check_path(path)
    if len(ordinals) not in (3, 4) or ordinals[1] != 4:
        raise MpiFormatError("a home is a sandbox (1-4-s) or a source of one (1-4-s-r)")
    return ordinals


def pack_assign(assign: Assign) -> bytes:
    node = hardware.device(assign.node)
    if hardware.kind_of(node) != "device":
        raise MpiFormatError("a station is given a device node, not the network's")
    if not hardware.fits_a_station(node):
        raise MpiFormatError("a place whose key does not fit a station address is not given")
    packed_node = pack_path(node)
    packed_home = pack_path(_home(assign.home)) if assign.home is not None else b""
    return _serial(assign.serial) + _octets(assign.fresh, FRESH_OCTETS, "a fresh value") \
        + bytes([len(packed_node)]) + packed_node + bytes([len(packed_home)]) + packed_home \
        + _octets(assign.key, KEY_OCTETS, "a public key")


def unpack_assign(body: bytes) -> Assign:
    if len(body) < SERIAL_OCTETS + FRESH_OCTETS + 2 + KEY_OCTETS:
        raise MpiFormatError("an assign is cut short")
    serial, fresh = body[:8], body[8:16]
    at = 16
    node_length = body[at]
    at += 1
    if node_length == 0 or at + node_length + 1 + KEY_OCTETS > len(body):
        raise MpiFormatError("an assign is cut short")
    node = hardware.device(unpack_path(body[at:at + node_length]))
    if hardware.kind_of(node) != "device" or not hardware.fits_a_station(node):
        raise MpiFormatError("a station is given a device node whose key fits an address")
    at += node_length
    home_length = body[at]
    at += 1
    if at + home_length + KEY_OCTETS != len(body):
        raise MpiFormatError("an assign is the wrong length")
    home = _home(unpack_path(body[at:at + home_length])) if home_length else None
    return Assign(serial, fresh, node, home, body[at + home_length:])


# -- beat -------------------------------------------------------------------------------

@dataclass(frozen=True)
class Beat:
    counter: int       # one more each beat; 0 when a session, or the principal node, starts
    state: int         # OK, BUSY or FAULT
    held: int          # calls the sender holds that have not been answered


def pack_beat(beat: Beat) -> bytes:
    if beat.state not in STATES:
        raise MpiFormatError(f"{beat.state} is not a state")
    if not 0 <= beat.counter <= 0xFFFFFFFF or not 0 <= beat.held <= 0xFFFF:
        raise MpiFormatError("a beat's counter or count is out of range")
    return beat.counter.to_bytes(4, "big") + bytes([beat.state]) + beat.held.to_bytes(2, "big")


def unpack_beat(payload: bytes) -> Beat:
    if len(payload) != 7:
        raise MpiFormatError("a beat is 7 octets")
    if payload[4] not in STATES:
        raise MpiFormatError(f"{payload[4]} is not a state")
    return Beat(int.from_bytes(payload[:4], "big"), payload[4],
                int.from_bytes(payload[5:7], "big"))


# -- join and welcome: a session --------------------------------------------------------

@dataclass(frozen=True)
class Join:
    fresh: bytes       # 8 octets the station chose for this join
    exchange: bytes    # the public half of an X25519 secret made for this join alone


@dataclass(frozen=True)
class Welcome:
    echo: bytes        # the join's fresh value, said back
    exchange: bytes    # the principal node's half, made for this welcome alone
    floor: int         # the principal's count as it stands: no group unit at or below it is taken


def pack_join(said: Join) -> bytes:
    return _octets(said.fresh, FRESH_OCTETS, "a fresh value") \
        + _octets(said.exchange, KEY_OCTETS, "an exchange key")


def unpack_join(body: bytes) -> Join:
    if len(body) != FRESH_OCTETS + KEY_OCTETS:
        raise MpiFormatError("a join is 40 octets and its signature")
    return Join(body[:8], body[8:])


def pack_welcome(said: Welcome) -> bytes:
    if not 0 <= said.floor < 1 << 64:
        raise MpiFormatError("a count is 0 to 2^64 - 1")
    return _octets(said.echo, FRESH_OCTETS, "a fresh value") \
        + _octets(said.exchange, KEY_OCTETS, "an exchange key") \
        + said.floor.to_bytes(COUNT_OCTETS, "big")


def unpack_welcome(body: bytes) -> Welcome:
    if len(body) != FRESH_OCTETS + KEY_OCTETS + COUNT_OCTETS:
        raise MpiFormatError("a welcome is 48 octets and its signature")
    return Welcome(body[:8], body[8:40], int.from_bytes(body[40:], "big"))


@dataclass(frozen=True)
class Confirm:
    """What a station signs once it has taken a welcome: the three values the session
    was made from. The join is signed before the principal node has said anything, so by
    itself it does not show that the station is there now. This does."""
    fresh: bytes                 # the join's fresh value
    station_exchange: bytes      # the station's half, as its join said it
    principal_exchange: bytes    # the principal node's half, as the welcome said it


def pack_confirm(said: Confirm) -> bytes:
    return _octets(said.fresh, FRESH_OCTETS, "a fresh value") \
        + _octets(said.station_exchange, KEY_OCTETS, "an exchange key") \
        + _octets(said.principal_exchange, KEY_OCTETS, "an exchange key")


def unpack_confirm(body: bytes) -> Confirm:
    if len(body) != FRESH_OCTETS + 2 * KEY_OCTETS:
        raise MpiFormatError("a confirm is 72 octets and its signature")
    return Confirm(body[:8], body[8:40], body[40:])


def session_keys(shared: bytes, *, fresh: bytes, station: str, principal: str,
                 station_key: bytes, principal_key: bytes, station_exchange: bytes,
                 principal_exchange: bytes) -> tuple[bytes, bytes]:
    """The two keys of a session, ``(up, down)``: what the station seals with, and what
    the principal node seals with. Everything the two sides said to make the session
    goes into them, so a session is the one both believe it is or it opens nothing."""
    info = SESSION_LABEL + _address_octets(station) + _address_octets(principal) \
        + _octets(station_key, KEY_OCTETS, "a public key") \
        + _octets(principal_key, KEY_OCTETS, "a public key") \
        + _octets(station_exchange, KEY_OCTETS, "an exchange key") \
        + _octets(principal_exchange, KEY_OCTETS, "an exchange key")
    both = hkdf(_octets(fresh, FRESH_OCTETS, "a fresh value"),
                _octets(shared, KEY_OCTETS, "what was shared"), info, 2 * KEY_OCTETS)
    return both[:KEY_OCTETS], both[KEY_OCTETS:]


# -- a file in pieces -------------------------------------------------------------------

@dataclass(frozen=True)
class Fetch:
    digest: bytes      # the SHA-256 of the whole file: the only name a file has here
    offset: int        # the first octet wanted
    want: int          # how many octets, 1 to PIECE_DATA_MAX


@dataclass(frozen=True)
class Piece:
    state: int         # HERE, UNKNOWN, LATER or NOT_YOURS
    offset: int        # the fetch's offset, said back
    total: int         # the file's length when it is here, else 0
    data: bytes        # the octets from ``offset``; none when it is not here, or at the end


def pack_fetch(said: Fetch) -> bytes:
    if not 0 <= said.offset < 1 << 64:
        raise MpiFormatError("an offset is 0 to 2^64 - 1")
    if not 1 <= said.want <= PIECE_DATA_MAX:
        raise MpiFormatError(f"a fetch asks for 1 to {PIECE_DATA_MAX} octets")
    return _octets(said.digest, DIGEST_OCTETS, "a digest") + said.offset.to_bytes(8, "big") \
        + said.want.to_bytes(2, "big")


def unpack_fetch(payload: bytes) -> Fetch:
    if len(payload) != DIGEST_OCTETS + 10:
        raise MpiFormatError("a fetch is 42 octets")
    want = int.from_bytes(payload[40:], "big")
    if not 1 <= want <= PIECE_DATA_MAX:
        raise MpiFormatError(f"a fetch asks for 1 to {PIECE_DATA_MAX} octets")
    return Fetch(payload[:32], int.from_bytes(payload[32:40], "big"), want)


def pack_piece(said: Piece) -> bytes:
    if said.state not in PIECE_STATES:
        raise MpiFormatError(f"{said.state} is not what a piece says")
    if not 0 <= said.offset < 1 << 64 or not 0 <= said.total < 1 << 64:
        raise MpiFormatError("an offset and a length are 0 to 2^64 - 1")
    if len(said.data) > PIECE_DATA_MAX:
        raise MpiFormatError(f"a piece carries at most {PIECE_DATA_MAX} octets")
    if said.state != HERE and (said.total or said.data):
        raise MpiFormatError("a piece of a file that is not here carries nothing")
    if said.state == HERE and len(said.data) > max(0, said.total - said.offset):
        raise MpiFormatError("a piece does not run past the end of its file")
    return bytes([said.state]) + said.offset.to_bytes(8, "big") + said.total.to_bytes(8, "big") \
        + bytes(said.data)


def unpack_piece(payload: bytes) -> Piece:
    if len(payload) < 17 or len(payload) > 17 + PIECE_DATA_MAX:
        raise MpiFormatError("a piece is 17 octets and its data")
    state = payload[0]
    if state not in PIECE_STATES:
        raise MpiFormatError(f"{state} is not what a piece says")
    said = Piece(state, int.from_bytes(payload[1:9], "big"), int.from_bytes(payload[9:17], "big"),
                 bytes(payload[17:]))
    if state != HERE and (said.total or said.data):
        raise MpiFormatError("a piece of a file that is not here carries nothing")
    if state == HERE and len(said.data) > max(0, said.total - said.offset):
        raise MpiFormatError("a piece does not run past the end of its file")
    return said


def piece_of(file: bytes, fetch: Fetch) -> Piece:
    """The piece that answers a fetch of a file that is here. Asking at or past the end
    is answered with no data and the file's length: that is how a reader learns it."""
    if hashlib.sha256(file).digest() != fetch.digest:
        raise MpiFormatError("that is not the file the fetch names")
    return Piece(HERE, fetch.offset, len(file), file[fetch.offset:fetch.offset + fetch.want])


# -- the line to a carried board --------------------------------------------------------
#
# A board with no Ethernet of its own holds its own key and seals its own units. The
# uni-mod it sits behind carries them, octet for octet, and cannot read them.

def crc16(octets: bytes) -> int:
    """CRC-16/CCITT-FALSE: polynomial 1021, begun at ffff, nothing reflected."""
    crc = 0xFFFF
    for octet in octets:
        crc ^= octet << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc


def cobs(octets: bytes) -> bytes:
    """Consistent overhead byte stuffing (Cheshire and Baker, 1999): the same octets
    with no zero among them. A run of 254 octets that ends the input is followed by
    nothing, which is the one spelling the usual encoders write."""
    out, block, full = bytearray(), bytearray(), False
    for octet in octets:
        full = False
        if octet:
            block.append(octet)
            if len(block) == 254:
                out += bytes([255]) + block
                block, full = bytearray(), True
        else:
            out += bytes([len(block) + 1]) + block
            block = bytearray()
    return bytes(out) if full else bytes(out + bytes([len(block) + 1]) + block)


def uncobs(octets: bytes) -> bytes:
    if not octets or 0 in octets:
        raise MpiFormatError("a line frame holds no zero and is not empty")
    out, at = bytearray(), 0
    while at < len(octets):
        code = octets[at]
        if at + code > len(octets):
            raise MpiFormatError("a line frame is cut short")
        out += octets[at + 1:at + code]
        at += code
        if code < 255 and at < len(octets):
            out.append(0)
    if cobs(bytes(out)) != bytes(octets):
        raise MpiFormatError("a line frame is spelled one way")
    return bytes(out)


def _line(what: int, body: bytes) -> bytes:
    inner = bytes([what]) + body
    return cobs(inner + crc16(inner).to_bytes(2, "big")) + b"\x00"


def line_unit(destination: str, source: str, unit: Unit) -> bytes:
    """A unit on the line, either way: the two addresses and the unit as sent, without
    Ethernet's padding, then a check and the zero that ends a line frame."""
    return _line(LINE_UNIT, _address_octets(destination) + _address_octets(source)
                 + pack_unit(unit, pad=False))


def line_greeting(station: str) -> bytes:
    """What each side of a line says when it starts, and again whenever its address
    changes: the line's version and the address it answers at (zeros for none)."""
    return _line(LINE_GREETING, bytes([LINE_VERSION]) + _address_octets(station))


def read_line(frame: bytes) -> tuple[str, object]:
    """``("unit", (destination, source, unit))`` or ``("greeting", station)`` for one
    line frame, its ending zero included."""
    if not frame or frame[-1] != 0:
        raise MpiFormatError("a line frame ends with a zero")
    inner = uncobs(frame[:-1])
    if len(inner) < 3 or crc16(inner[:-2]) != int.from_bytes(inner[-2:], "big"):
        raise MpiFormatError("a line frame's check does not agree")
    what, body = inner[0], inner[1:-2]
    if what == LINE_GREETING:
        if len(body) != 7 or body[0] != LINE_VERSION:
            raise MpiFormatError("a greeting is the line's version and one address")
        return "greeting", _address_text(body[1:])
    if what == LINE_UNIT:
        if len(body) < 12 + HEADER_OCTETS:
            raise MpiFormatError("a unit on the line is cut short")
        unit = unpack_unit(body[12:])
        if len(body) != 12 + HEADER_OCTETS + len(unit.payload):
            raise MpiFormatError("a unit on the line is not padded")
        return "unit", (_address_text(body[:6]), _address_text(body[6:12]), unit)
    raise MpiFormatError(f"{what} is not a kind of line frame")


# -- who a unit is from, and whether a station takes it ---------------------------------

def sender(source: str) -> tuple[str, tuple[int, ...] | None]:
    """``("placed", node)`` or ``("unplaced", None)`` for a source address. Any other
    address is not a station of this convention and its unit is dropped."""
    first = _address_octets(source)[0]
    if first == UNPLACED_OCTET:
        return "unplaced", None
    if first == hardware.STATION_OCTET:
        kind, node = hardware.path_of_address(source)
        if kind == "station":
            return "placed", node
    raise MpiFormatError(f"{source} is not a station of this convention")


def takes(own: str | Iterable[int] | None, destination: str, *, serial: bytes | None = None,
          carries: Iterable[str | Iterable[int]] = ()) -> bool:
    """Whether a station takes a unit sent to ``destination``.

    ``own`` is the station's node, or ``None`` while it has no place; an unplaced station
    passes its ``serial`` and takes only what is sent to its unplaced address.
    A placed station takes what is sent to its own station address, and to the group
    address of its own node or of any node above it. Nobody but the principal node takes
    a broadcast: the one unit sent that way is a hello, and it is the principal's.

    ``carries`` names the nodes the station stands on the bus for: boards beneath it that
    have no Ethernet of their own. It takes for each what that node would take. For a
    carried board with no place yet, ask again with ``own=None`` and that board's serial.
    """
    if own is None:
        return serial is not None and destination == unplaced_address(serial)
    node = hardware.check_path(hardware.parse_path(own) if isinstance(own, str) else own)
    for carried in carries:
        below = hardware.device(carried)
        if below[:len(node)] != node or len(below) == len(node):
            raise MpiFormatError("a station carries only nodes beneath its own")
        if takes(below, destination):
            return True
    if destination == BROADCAST:
        return hardware.kind_of(node) == "network"
    first = _address_octets(destination)[0]
    if first == hardware.STATION_OCTET:
        return destination == hardware.station_address(node)
    if first == hardware.GROUP_OCTET:
        _, group = hardware.path_of_address(destination)
        return node[:len(group)] == group
    return False


# -- the two sides ----------------------------------------------------------------------
#
# What each side keeps and what it does with a unit, as hyphae-bus.md §8, §9 and §12 say.
# A frame is ``(destination, source, octets)``: the two addresses of the Ethernet frame
# and its payload. A unit that is refused raises, and the caller drops it and says
# nothing on the wire: no answer tells a stranger why.

Frame = tuple[str, str, bytes]


@dataclass
class Session:
    up: bytes                  # the station seals with it
    down: bytes                # the principal node seals with it
    sent: int = 0              # the next count this side seals with
    taken: int = -1            # the highest count this side has taken


def _network_of(node: tuple[int, ...]) -> tuple[int, ...]:
    return tuple(node[:3])


class Station:
    """A board: a uni-mod or a fab-mod. It keeps its key, and once placed its node, its
    home and its principal node's key, across a power cut. It keeps no session across one."""

    def __init__(self, serial: bytes, seed: bytes, station_kind: int,
                 firmware: tuple[int, int, int], *, fresh: bytes, behind: str = NOBODY) -> None:
        self.serial, self.seed = _serial(serial), _octets(seed, KEY_OCTETS, "a key's seed")
        self.key = public_key(seed)
        self.station_kind, self.firmware, self.behind = station_kind, firmware, behind
        self.fresh: bytes | None = _octets(fresh, FRESH_OCTETS, "a fresh value")
        self.node: tuple[int, ...] | None = None
        self.home: tuple[int, ...] | None = None
        self.principal_key: bytes | None = None
        self.session: Session | None = None
        self.floor = 0                 # the highest count taken from the principal's group units
        self._started = 0              # which start of the principal node the session was made in
        self._asked: tuple[bytes, bytes] | None = None     # a join's fresh value and secret
        self._to_confirm: bytes | None = None              # what the welcome it took was made from

    @property
    def address(self) -> str:
        return unplaced_address(self.serial) if self.node is None \
            else hardware.station_address(self.node)

    @property
    def principal(self) -> str:
        if self.node is None:
            raise MpiFormatError("a board with no place has no principal node")
        return hardware.station_address(_network_of(self.node))

    def forget_place(self, *, fresh: bytes, behind: str | None = None) -> None:
        """What a person at the board does before it is wired somewhere else: the board
        forgets its place and its home, keeps both keys, and says hello again, from
        ``behind`` the station it is wired to now. Nothing on the wire does this."""
        self.node, self.home, self.session = None, None, None
        self._asked, self._to_confirm = None, None
        self.fresh = _octets(fresh, FRESH_OCTETS, "a fresh value")
        if behind is not None:
            self.behind = _address_text(_address_octets(behind))

    def reset(self, *, fresh: bytes, behind: str | None = None) -> None:
        """What a person at the board does before it is handed to another bus: it forgets
        its principal node's key as well, and will believe the next assign it is given."""
        self.forget_place(fresh=fresh, behind=behind)
        self.principal_key = None
        self.floor = 0                 # another principal node counts from where it likes

    def hello(self) -> Frame:
        if self.node is not None:
            raise MpiFormatError("a placed board says no hello")
        body = pack_hello(Hello(self.serial, self.station_kind, self.firmware, self.behind,
                                self.fresh, self.key))
        sent = sign(self.seed, BROADCAST, self.address, Unit(HELLO, 0, 0, 1, body))
        return BROADCAST, self.address, pack_unit(sent)

    def join(self, *, fresh: bytes, secret: bytes) -> Frame:
        """Ask for a session. ``fresh`` and ``secret`` are made for this join alone. The
        session in use, if there is one, stays in use until the welcome is taken."""
        asked = (_octets(fresh, FRESH_OCTETS, "a fresh value"),
                 _octets(secret, KEY_OCTETS, "an exchange secret"))
        body = pack_join(Join(fresh, exchange_public(secret)))
        sent = sign(self.seed, self.principal, self.address, Unit(JOIN, 0, 0, 1, body))
        self._asked = asked
        return self.principal, self.address, pack_unit(sent)

    def confirm(self) -> Frame:
        """Say which welcome was taken. Sent at once, and again every two seconds, with a
        beat after it, until the principal node has answered in the new session."""
        if self._to_confirm is None:
            raise MpiFormatError("no welcome is waiting to be confirmed")
        sent = sign(self.seed, self.principal, self.address,
                    Unit(CONFIRM, 0, 0, 1, self._to_confirm))
        return self.principal, self.address, pack_unit(sent)

    def send(self, unit: Unit) -> Frame:
        """One unit to the principal node, sealed in the session."""
        if self.session is None:
            raise MpiFormatError("a station with no session sends nothing but a join")
        if not sends("station", unit.kind):
            raise MpiFormatError(f"a {KINDS[unit.kind]} is not a station's to send")
        sent = seal(self.session.up, self.session.sent, self.principal, self.address, unit)
        self.session.sent += 1
        return self.principal, self.address, pack_unit(sent)

    def take(self, frame: Frame) -> tuple[str, object]:
        """What a frame handed to this board is: ``("placed", node)``,
        ``("joined", None)``, ``("beat", (Beat, restarted))``, ``("call", unit)`` and so
        on. ``restarted`` says the principal node has started again since the session
        was made, which is when a station joins again."""
        destination, source, octets = frame
        unit = unpack_unit(octets)
        if self.node is None:
            if destination != self.address or unit.kind != ASSIGN:
                raise MpiFormatError("a board with no place takes its own assign and nothing else")
            return self._placed_by(destination, source, unit)
        if source != self.principal:
            raise MpiFormatError("a station takes a unit from its principal node and no other")
        if not takes(self.node, destination):
            raise MpiFormatError("the unit is for another station")
        if unit.kind == ASSIGN:
            raise MpiFormatError("a placed board takes no assign")
        if not sends("principal", unit.kind):
            raise MpiFormatError(f"a {KINDS[unit.kind]} is not the principal node's to send")
        if unit.kind == WELCOME:
            return self._welcomed(destination, source, unit)
        if self.session is None:
            raise MpiFormatError("a station with no session takes a welcome and nothing else")
        if form(unit.kind, destination) == "signed":
            count, content = unpack_group(verify(self.principal_key, destination, source, unit).payload)
            if count <= self.floor:
                raise MpiFormatError("a count that is not above the last one taken")
            restarted = count >> 32 > self._started
            self.floor = count
            if unit.kind == BEAT:
                return "beat", (unpack_beat(content), restarted)
            return "call", (Unit(CALL, unit.call, 0, 1, content), restarted)
        meant, count = open_sealed(self.session.down, destination, source, unit,
                                   above=self.session.taken)
        self.session.taken = count
        self._to_confirm = None        # the principal node has answered in this session
        return KINDS[meant.kind], meant

    def _placed_by(self, destination: str, source: str, unit: Unit) -> tuple[str, object]:
        if len(unit.payload) < SIGNATURE_OCTETS:
            raise MpiFormatError("an assign ends with a signature")
        said = unpack_assign(unit.payload[:-SIGNATURE_OCTETS])
        # The first assign a board takes tells it whose it is. Every later one is
        # checked against that key, and one that carries another is refused.
        key = self.principal_key or said.key
        if said.key != key:
            raise MpiFormatError("the assign is another principal node's")
        verify(key, destination, source, unit)
        if said.serial != self.serial:
            raise MpiFormatError("the assign is for another board")
        if self.fresh is None or said.fresh != self.fresh:
            raise MpiFormatError("the assign does not say back this board's fresh value")
        who, principal = sender(source)
        if who != "placed" or hardware.kind_of(principal) != "network" \
                or _network_of(said.node) != principal:
            raise MpiFormatError("a principal node places a board beneath itself and nowhere else")
        self.node, self.home, self.principal_key = said.node, said.home, key
        self.fresh = None
        return "placed", said.node

    def _welcomed(self, destination: str, source: str, unit: Unit) -> tuple[str, object]:
        if self._asked is None:
            raise MpiFormatError("no join of this station is waiting for a welcome")
        if destination != self.address:
            raise MpiFormatError("a welcome is sent to one station")
        said = unpack_welcome(verify(self.principal_key, destination, source, unit).payload)
        fresh, secret = self._asked
        if said.echo != fresh:
            raise MpiFormatError("the welcome answers another join")
        up, down = session_keys(
            exchange(secret, said.exchange), fresh=fresh, station=self.address, principal=source,
            station_key=self.key, principal_key=self.principal_key,
            station_exchange=exchange_public(secret), principal_exchange=said.exchange)
        self.session = Session(up, down)
        # The floor only rises. A welcome that was held back on the way says a count the
        # station has already passed, and the units between the two are not taken twice.
        self.floor, self._started, self._asked = max(self.floor, said.floor), said.floor >> 32, None
        self._to_confirm = pack_confirm(Confirm(fresh, exchange_public(secret), said.exchange))
        return "joined", None


@dataclass
class Board:
    """What the principal node keeps of one board that has a place. The key is the one a
    person saw when they placed it."""
    serial: bytes
    key: bytes
    node: tuple[int, ...]
    current: Session | None = None
    pending: Session | None = None         # made by a welcome, and not yet confirmed
    pending_said: bytes | None = None      # the confirm that would make it the session


class Principal:
    """The principal node's side of its bus. It keeps its key, how many times it has
    started, and each board's key and place, across a power cut. A session is not kept."""

    def __init__(self, node: str | Iterable[int], seed: bytes, *, start: int,
                 most_waiting: int = 32) -> None:
        self.node = hardware.check_path(hardware.parse_path(node) if isinstance(node, str) else node)
        if hardware.kind_of(self.node) != "network":
            raise MpiFormatError("a principal node is a network's node, 1-5-n")
        if most_waiting < 1:
            raise MpiFormatError("a principal node shows at least one waiting board")
        self.most_waiting = most_waiting       # the boards it shows as waiting, at most
        self.seed, self.key = _octets(seed, KEY_OCTETS, "a key's seed"), public_key(seed)
        self.start, self.sent = start, 0
        self.address = hardware.station_address(self.node)
        self.group = hardware.group_address(self.node)
        self.boards: dict[bytes, Board] = {}                       # by serial: the placed
        self.waiting: dict[tuple[bytes, bytes], Hello] = {}        # by serial and key, the
        #                                                            one heard from last, last

    @property
    def count(self) -> int:
        return group_count(self.start, self.sent)

    def _at(self, node: tuple[int, ...]) -> Board:
        for board in self.boards.values():
            if board.node == node:
                return board
        raise MpiFormatError("no board is placed there")

    def take(self, frame: Frame) -> tuple[str, object]:
        """What a frame from the bus is: ``("waiting", Hello)``, ``("join", (node, Join))``
        to be answered with ``welcome``, ``("confirmed", node)`` when a session begins,
        or ``(kind, (node, unit))`` for a sealed unit."""
        destination, source, octets = frame
        unit = unpack_unit(octets)
        who, node = sender(source)
        if who == "unplaced":
            if unit.kind != HELLO or destination != BROADCAST:
                raise MpiFormatError("a board with no place says hello to everyone and nothing else")
            if len(unit.payload) < SIGNATURE_OCTETS:
                raise MpiFormatError("a hello ends with a signature")
            hello = unpack_hello(unit.payload[:-SIGNATURE_OCTETS])
            if source != unplaced_address(hello.serial):
                raise MpiFormatError("a hello comes from the address its serial makes")
            verify(hello.key, destination, source, unit)
            placed = self.boards.get(hello.serial)
            if placed is not None and placed.key != hello.key:
                # The key a person saw when they placed that serial is the one believed.
                raise MpiFormatError("that serial has a place here under another key")
            if placed is not None and placed.current is not None:
                # A hello can be recorded and sent again. A board that is plainly here,
                # at its place, is not made to look as if it were waiting by one.
                raise MpiFormatError("a board that holds a session here has a place")
            # Two keys for one serial that has no place are both shown. A person picks,
            # by the key, when they place one. The list is as long as the principal node
            # chose and no longer: when it is full, the board heard from longest ago goes.
            # Nothing on the wire makes the principal node keep more.
            self.waiting.pop((hello.serial, hello.key), None)
            self.waiting[hello.serial, hello.key] = hello
            while len(self.waiting) > self.most_waiting:
                del self.waiting[next(iter(self.waiting))]
            return "waiting", hello
        if destination != self.address:
            raise MpiFormatError("a station sends to its principal node and nowhere else")
        if _network_of(node) != self.node or len(node) == 3:
            raise MpiFormatError("the unit is not from a station of this bus")
        if not sends("station", unit.kind) or unit.kind == HELLO:
            raise MpiFormatError(f"a {KINDS[unit.kind]} is not a placed station's to send")
        board = self._at(node)
        if unit.kind == JOIN:
            return "join", (node, unpack_join(verify(board.key, destination, source, unit).payload))
        if unit.kind == CONFIRM:
            said = verify(board.key, destination, source, unit).payload
            unpack_confirm(said)
            if board.pending is None or said != board.pending_said:
                raise MpiFormatError("no welcome of that station is waiting for this confirm")
            # The station holds its key now, and took this welcome: this is the session.
            board.current, board.pending, board.pending_said = board.pending, None, None
            # It is plainly at its place. A hello that says its serial has none is an old
            # one, or somebody else's, and is shown no longer.
            for waiting in [w for w in self.waiting if w[0] == board.serial]:
                del self.waiting[waiting]
            return "confirmed", node
        if board.current is None:
            raise MpiFormatError("that station has no session")
        meant, count = open_sealed(board.current.up, destination, source, unit,
                                   above=board.current.taken)
        board.current.taken = count
        return KINDS[meant.kind], (node, meant)

    def started_again(self, start: int) -> None:
        """What a restart leaves: the key and every board's key and place, which are in
        the store. No session and no waiting hello is. ``start`` is one more than the
        last, written to the store before anything is sent."""
        if start <= self.start:
            raise MpiFormatError("a start is numbered above the last")
        self.start, self.sent = start, 0
        self.waiting.clear()
        for board in self.boards.values():
            board.current, board.pending, board.pending_said = None, None, None

    def retire(self, serial: bytes) -> None:
        """A person retires a board's place: the board was wiped, lost or handed on. Its
        key is forgotten with it, so a board of that serial is new here, whatever key it
        shows next. Nothing on the wire does this."""
        if self.boards.pop(_serial(serial), None) is None:
            raise MpiFormatError("no board of that serial has a place here")

    def gone(self, serial: bytes, key: bytes) -> None:
        """A waiting board has said no hello for thirty seconds: it is shown no longer.
        When it says hello again it waits again."""
        waiting = (_serial(serial), _octets(key, KEY_OCTETS, "a public key"))
        if self.waiting.pop(waiting, None) is None:
            raise MpiFormatError("no board of that serial and key is waiting here")

    def silent(self, node: tuple[int, ...]) -> None:
        """A station has sent no beat for thirty seconds: its session is over. It joins
        again when it is back."""
        board = self._at(node)
        board.current, board.pending, board.pending_said = None, None, None

    def assign(self, serial: bytes, key: bytes, node: str | Iterable[int],
               home: str | Iterable[int] | None) -> Frame:
        """Give a waiting board its place, at its unplaced address. ``key`` is the one a
        person chose it by: from here on it is that serial's key. A board that has a
        place is given no other: a person at the board makes it forget the one it has,
        and it waits again."""
        hello = self.waiting.get((_serial(serial), _octets(key, KEY_OCTETS, "a public key")))
        if hello is None:
            raise MpiFormatError("no board of that serial and key is waiting here")
        to = hardware.parse_path(node) if isinstance(node, str) else tuple(node)
        if _network_of(hardware.check_path(to)) != self.node:
            raise MpiFormatError("a principal node places a board beneath itself and nowhere else")
        if any(other.node == to and other.serial != serial for other in self.boards.values()):
            raise MpiFormatError("another board is placed there")
        at = hardware.parse_path(home) if isinstance(home, str) else home
        destination = unplaced_address(serial)
        body = pack_assign(Assign(serial, hello.fresh, to,
                                  None if at is None else tuple(at), self.key))
        sent = sign(self.seed, destination, self.address, Unit(ASSIGN, 0, 0, 1, body))
        self.boards[serial] = Board(serial, key, to)
        for waiting in [w for w in self.waiting if w[0] == serial]:
            del self.waiting[waiting]
        return destination, self.address, pack_unit(sent)

    def welcome(self, node: tuple[int, ...], asked: Join, *, secret: bytes) -> Frame:
        """Answer a join. ``secret`` is made for this welcome alone. The session it makes
        waits beside the one in use until the station confirms it, and a later welcome
        for the same station takes its place."""
        board = self._at(node)
        station = hardware.station_address(node)
        mine = exchange_public(secret)
        up, down = session_keys(
            exchange(secret, asked.exchange), fresh=asked.fresh, station=station,
            principal=self.address, station_key=board.key, principal_key=self.key,
            station_exchange=asked.exchange, principal_exchange=mine)
        board.pending = Session(up, down)
        board.pending_said = pack_confirm(Confirm(asked.fresh, asked.exchange, mine))
        body = pack_welcome(Welcome(asked.fresh, mine, self.count))
        sent = sign(self.seed, station, self.address, Unit(WELCOME, 0, 0, 1, body))
        return station, self.address, pack_unit(sent)

    def send(self, node: tuple[int, ...], unit: Unit) -> Frame:
        """One unit to one station, sealed in its session."""
        board = self._at(node)
        if board.current is None:
            raise MpiFormatError("that station has no session")
        if not sends("principal", unit.kind):
            raise MpiFormatError(f"a {KINDS[unit.kind]} is not the principal node's to send")
        station = hardware.station_address(node)
        sent = seal(board.current.down, board.current.sent, station, self.address, unit)
        board.current.sent += 1
        return station, self.address, pack_unit(sent)

    def to_group(self, kind: int, call: int, content: bytes,
                 node: tuple[int, ...] | None = None) -> Frame:
        """One unit to the bus's group, or to the group of a node of the bus: signed, with
        the next count."""
        if kind not in TO_A_GROUP:
            raise MpiFormatError("only a call and a beat are sent to a group")
        below = self.node if node is None else hardware.check_path(node)
        if _network_of(below) != self.node:
            raise MpiFormatError("the group is not of this bus")
        destination = hardware.group_address(below)
        sent = sign(self.seed, destination, self.address,
                    Unit(kind, call, 0, 1, pack_group(group_count(self.start, self.sent + 1), content)))
        self.sent += 1
        return destination, self.address, pack_unit(sent)
