"""SAMRAS paths as an MPI frame writes them, and the system tree's address forms.

A SAMRAS id is its path: the ordinal of each node on the way down from the root. An msn is
one (the registrar's tree); an ``lcl_id`` is another (a local domain's tree, and the system
sandbox's is the instance's own, ``docs/standards/mpi/system-tree.md``). Both are written
the same way, in text and in bits:

    text    ordinals joined by '-', each one decimal with no leading zero:  1-4-5-3
    bits    g(count), then g(ordinal - 1) for each ordinal

An ordinal starts at 1, so a zero is not a path segment in either spelling: text refuses
it, and no bit pattern spells it.

The bit primitives are MSS's own (``docs/standards/mss/v3-document-wire.md`` §2), imported
from the reference codec so a frame cannot drift from them.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from ..mss.document_codec import MssFormatError, _fixed_decode, _fixed_encode, _g_decode, _g_encode

#: No gamma-coded field of a frame holds a value above this, except an integer value a
#: datum carries (which, as in MSS, has no upper bound).
FIELD_MAX = 2 ** 32 - 1

#: The root of a system tree: the instance.
ROOT = (1,)

#: The branch of a system tree that holds the instance's sandboxes: the root's fourth child,
#: in every system tree (``system-tree.md`` §1). Its ordinal is in every address beneath it.
BRANCH = 4

#: What a path of the system tree names: the instance, or, beneath the branch, a sandbox,
#: a source of it, a version of that source.
NODE_KINDS = ("instance", "sandbox", "source", "version")

#: The policy a version's hash is made under is not this module's business; a cite keeps the
#: first 32 bits of whatever ``sha256:`` hash the version carries.
CHECK_BITS = 32


class MpiFormatError(ValueError):
    """A path, a call or a frame that the MPI grammar does not allow."""


class Reader:
    """A cursor over a bit string. Every read is refused when it would pass the end."""

    __slots__ = ("at", "bits")

    def __init__(self, bits: str) -> None:
        if not isinstance(bits, str) or bits.strip("01"):
            raise MpiFormatError("a frame holds only '0' and '1'")
        self.bits = bits
        self.at = 0

    @property
    def left(self) -> int:
        return len(self.bits) - self.at

    def big(self, what: str) -> int:
        """One gamma code of any size (an integer value)."""
        try:
            value, self.at = _g_decode(self.bits, self.at)
        except MssFormatError:
            raise MpiFormatError(f"cut off in {what}") from None
        return value

    def g(self, what: str) -> int:
        """One gamma-coded field: a count, an ordinal, a segment, a code."""
        value = self.big(what)
        if value > FIELD_MAX:
            raise MpiFormatError(f"{what} is above 2^32 - 1")
        return value

    def fixed(self, width: int, what: str) -> int:
        try:
            value, self.at = _fixed_decode(self.bits, self.at, width)
        except MssFormatError:
            raise MpiFormatError(f"cut off in {what}") from None
        return value

    def bit(self, what: str) -> bool:
        return self.fixed(1, what) == 1

    def count(self, what: str, least_bits_each: int = 1) -> int:
        """A count of things that follow, refused when they cannot fit in what is left.

        Every item takes at least ``least_bits_each`` bits, so a count the frame cannot hold
        is refused here, with the numbers. (Without this the first missing item would be
        refused instead; a count never makes the reader build anything ahead of the bits.)"""
        value = self.g(what)
        if value * least_bits_each > self.left:
            raise MpiFormatError(f"cut off in {what}: {value} promised, {self.left} bits left")
        return value

    def end(self) -> None:
        if self.left:
            raise MpiFormatError(f"bits left after the end: {self.left}")


def g(value: int) -> str:
    """The gamma code of a field. Refuses a negative value or one above :data:`FIELD_MAX`."""
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= FIELD_MAX:
        raise MpiFormatError(f"{value!r} is not a field value (0 to 2^32 - 1)")
    return _g_encode(value)


def fixed(value: int, width: int) -> str:
    try:
        return _fixed_encode(value, width)
    except MssFormatError as exc:
        raise MpiFormatError(str(exc)) from None


# --------------------------------------------------------------------------- #
# A path
# --------------------------------------------------------------------------- #
def check_path(ordinals: Iterable[int]) -> tuple[int, ...]:
    """The path as a tuple, refused unless every ordinal is an integer from 1 to 2^32."""
    out = tuple(ordinals)
    for ordinal in out:
        if isinstance(ordinal, bool) or not isinstance(ordinal, int):
            raise MpiFormatError(f"{ordinal!r} is not an ordinal")
        if not 1 <= ordinal <= FIELD_MAX + 1:
            raise MpiFormatError(f"an ordinal is 1 to 2^32, not {ordinal}")
    return out


def parse_path(text: str) -> tuple[int, ...]:
    """``"1-5-3"`` as ``(1, 5, 3)``. One spelling per path: decimal digits, no leading zero."""
    if not isinstance(text, str) or not text:
        raise MpiFormatError("a path is ordinals joined by '-'")
    out = []
    for part in text.split("-"):
        if not (part.isascii() and part.isdigit()):
            raise MpiFormatError(f"{text!r}: an ordinal is decimal digits")
        if part[0] == "0":
            raise MpiFormatError(f"{text!r}: an ordinal starts at 1 and has no leading zero")
        out.append(int(part))
    return check_path(out)


def format_path(ordinals: Iterable[int]) -> str:
    out = check_path(ordinals)
    if not out:
        raise MpiFormatError("an empty path has no text spelling")
    return "-".join(str(o) for o in out)


def encode_path(ordinals: Iterable[int]) -> str:
    """``g(count)`` then ``g(ordinal - 1)`` for each. The empty path is ``g(0)``."""
    out = check_path(ordinals)
    return g(len(out)) + "".join(g(o - 1) for o in out)


def read_path(reader: Reader, what: str = "a path") -> tuple[int, ...]:
    count = reader.count(f"the length of {what}")
    return tuple(reader.g(f"an ordinal of {what}") + 1 for _ in range(count))


def decode_path(bits: str) -> tuple[int, ...]:
    """A path that is the whole of ``bits``."""
    reader = Reader(bits)
    out = read_path(reader)
    reader.end()
    return out


# --------------------------------------------------------------------------- #
# The system tree: an instance's own tree
# --------------------------------------------------------------------------- #
def node(path: str | Iterable[int]) -> tuple[int, ...]:
    """A path of the system tree that a call may name, checked: the instance (``1``), or a
    node beneath its sandboxes branch (``1-4-s``, ``1-4-s-r``, ``1-4-s-r-v``).

    Four things are refused, each by name: a path that does not begin with ``1``, a path
    under another branch, the branch by itself, and a path past a version."""
    out = parse_path(path) if isinstance(path, str) else check_path(path)
    if not out or out[0] != ROOT[0]:
        raise MpiFormatError("a path of the system tree starts at its instance, which is 1")
    if len(out) == 1:
        return out
    if out[1] != BRANCH:
        raise MpiFormatError(
            f"a call names the instance or a node beneath its sandboxes (1-{BRANCH}), not a "
            f"node under 1-{out[1]}")
    if len(out) == 2:
        raise MpiFormatError(f"1-{BRANCH} is the branch that holds the sandboxes, and names none")
    if len(out) > len(NODE_KINDS) + 1:
        raise MpiFormatError("a path of the system tree ends at a version")
    return out


def kind_of(path: str | Iterable[int]) -> str:
    """What a path of the system tree names, read from its branch and its segment count and
    from nothing else."""
    out = node(path)
    return NODE_KINDS[0] if len(out) == 1 else NODE_KINDS[len(out) - 2]


def sandbox_of(path: str | Iterable[int]) -> tuple[int, ...]:
    """The sandbox node a path is at or beneath; the empty path for the instance."""
    out = node(path)
    return out[:3] if len(out) > 1 else ()


def source_of(path: str | Iterable[int]) -> tuple[int, ...]:
    """The source node a path is at or beneath; the empty path for the instance and for a
    sandbox."""
    out = node(path)
    return out[:4] if len(out) > 3 else ()


def address(msn: str | Iterable[int], path: str | Iterable[int]) -> str:
    """The address among instances: the msn, then the path without its root."""
    holder = parse_path(msn) if isinstance(msn, str) else check_path(msn)
    if not holder:
        raise MpiFormatError("an address among instances starts with an msn")
    return format_path(holder + node(path)[1:])


def under(msn: str | Iterable[int], text: str) -> tuple[int, ...]:
    """The node of the system tree that ``text`` names under the instance ``msn``.

    The boundary is given, never guessed from a segment count: the caller says whose
    address this is."""
    holder = parse_path(msn) if isinstance(msn, str) else check_path(msn)
    whole = parse_path(text)
    if not holder or whole[:len(holder)] != holder:
        raise MpiFormatError(f"{text!r} is not an address under {format_path(holder)!r}")
    return node((*ROOT, *whole[len(holder):]))


# --------------------------------------------------------------------------- #
# A cite: which library version a party speaks
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class Cite:
    """The address of a library version and a check on its content.

    ``msn`` is the instance that offers the library; the empty path means the instance the
    cite is sent to. ``node`` is a version node of that instance's system tree. ``check`` is
    the first 32 bits of the version's hash."""

    msn: tuple[int, ...]
    node: tuple[int, ...]
    check: int


def check_cite(cite: Cite) -> Cite:
    if not isinstance(cite, Cite):
        raise MpiFormatError("a profile names its library with a cite")
    msn = check_path(cite.msn)
    path = node(cite.node)
    if kind_of(path) != "version":
        raise MpiFormatError(f"a cite names a version: a path 1-{BRANCH}-s-r-v")
    if isinstance(cite.check, bool) or not isinstance(cite.check, int) \
            or not 0 <= cite.check < 2 ** CHECK_BITS:
        raise MpiFormatError("a cite's check is 32 bits")
    return Cite(msn, path, cite.check)


def check_of(hash_text: str) -> int:
    """The first 32 bits of a ``sha256:<hex>`` hash, as a cite carries them."""
    prefix, _, digest = hash_text.partition(":") if isinstance(hash_text, str) else ("", "", "")
    if prefix != "sha256" or len(digest) != 64 or digest.strip("0123456789abcdef"):
        raise MpiFormatError("a hash is 'sha256:' and 64 lowercase hex digits")
    return int(digest[:CHECK_BITS // 4], 16)


def format_check(check: int) -> str:
    """A check as text: eight lowercase hex digits."""
    return format(check, "08x")


def parse_check(text: str) -> int:
    if not isinstance(text, str) or len(text) != 8 or text.strip("0123456789abcdef"):
        raise MpiFormatError("a check is eight lowercase hex digits")
    return int(text, 16)


def encode_cite(cite: Cite) -> str:
    cite = check_cite(cite)
    return encode_path(cite.msn) + encode_path(cite.node[1:]) + fixed(cite.check, CHECK_BITS)


def read_cite(reader: Reader) -> Cite:
    msn = read_path(reader, "a cite's msn")
    rest = read_path(reader, "a cite's node")
    path = node((*ROOT, *rest)) if rest else ROOT
    if kind_of(path) != "version":
        raise MpiFormatError(f"a cite names a version: {BRANCH}-s-r-v under its instance")
    return Cite(msn, path, reader.fixed(CHECK_BITS, "a cite's check"))


__all__ = [
    "BRANCH",
    "CHECK_BITS",
    "FIELD_MAX",
    "NODE_KINDS",
    "ROOT",
    "Cite",
    "MpiFormatError",
    "Reader",
    "address",
    "check_cite",
    "check_of",
    "check_path",
    "decode_path",
    "encode_cite",
    "encode_path",
    "fixed",
    "format_check",
    "format_path",
    "g",
    "kind_of",
    "node",
    "parse_check",
    "parse_path",
    "read_cite",
    "read_path",
    "sandbox_of",
    "source_of",
    "under",
]
