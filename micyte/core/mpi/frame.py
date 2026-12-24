"""The MPI v0 frame: a call, or an answer, as one bit sequence.

The specification is ``docs/standards/mpi/frame.md``; this is its Python reference, and the
vectors in ``docs/standards/mpi/vectors/`` are generated from it (:mod:`.vectors`).

    call    := ver verb actor node datum body
    answer  := ver 100 g(status) [ status 0 only:  0 | 1 datum read ]

    ver     := g(0)
    verb    := 3 bits      000 read   001 write   010 edit   011 delete
    actor   := 0 | 1 path
    node    := 0 | 1 path
    datum   := 00 | 01 | 10 addr | 11 addr g(n-2)
    addr    := g(layer) g(value group) g(iteration - 1)
    path    := g(count) count x g(ordinal - 1)

A frame is built from MSS's primitives (the gamma code, the fixed field, the reference
width, the integer and boolean magnitudes, the packed form), imported from the MSS reference
rather than written again. What differs from an MSS v3 stream is stated in the
specification: the lower layers are cited instead of carried, a layer's active set is a list
instead of a bitmap, and text is its bytes.

A frame's references are indexes into a table. The table is written in the frame (``uses``),
or it is the active set of the target layer in the document the receiver holds; in the
second case the decoder is handed that set (``active_set``), because the frame alone does
not say it.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from itertools import pairwise

from ..mss.document_codec import MssFormatError, _g_encode, _ref_width
from ..mss.magnitude import (
    MAG_BOOL,
    MAG_INT,
    MAG_TEXT,
    MagnitudeError,
    decode_magnitude,
    encode_magnitude,
)
from ..mss.transport import pack_bits, unpack_bits
from .call import (
    DONE,
    SELECTS,
    STATUS_NAMES,
    VERBS,
    Answer,
    Call,
    Datum,
    Profile,
    Target,
    TupleEdit,
    check_answer,
    check_call,
    format_address,
    parse_address,
)
from .paths import (
    CHECK_BITS,
    MpiFormatError,
    Reader,
    encode_cite,
    encode_path,
    fixed,
    format_check,
    format_path,
    g,
    kind_of,
    node,
    read_cite,
    read_path,
)

#: The version this module writes and reads: the first code of every frame.
VERSION = 0

#: The verb code of an answer. 5 to 7 are reserved and refused.
ANSWER_CODE = 4

_SELECT_CODE = {"self": 0, "cursor": 1, "one": 2, "run": 3}
_SELECT_NAME = {code: name for name, code in _SELECT_CODE.items()}

#: A frame holds at most this many references and tuples in all, and a reference table at
#: most this many entries. It bounds what a decoder builds from a frame of any size.
PARTS_MAX = 2 ** 16 - 1

ActiveSet = Sequence[str] | Callable[["Head"], Sequence[str]] | None

#: One field of a frame: what it says, and its bits.
Field = tuple[str, str]


@dataclass(frozen=True)
class Head:
    """What a receiver reads before it can read the body: enough to find the document."""

    verb: str
    target: Target
    actor: tuple[int, ...] | None
    body_at: int


# --------------------------------------------------------------------------- #
# Pieces
# --------------------------------------------------------------------------- #
def _text(text: str) -> str:
    raw = text.encode("utf-8")
    return g(len(raw)) + (format(int.from_bytes(raw, "big"), f"0{8 * len(raw)}b") if raw else "")


def _read_text(reader: Reader, what: str) -> str:
    length = reader.count(what, 8)
    raw = reader.fixed(8 * length, what).to_bytes(length, "big")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        raise MpiFormatError(f"{what} is not UTF-8") from None


def _value(value: object) -> list[Field]:
    """``g(kind)`` and the magnitude: an integer and a boolean as MSS writes them (v3 §4),
    text as its length and its bytes."""
    if isinstance(value, str):
        return [("kind 1: text", g(MAG_TEXT)), (f"value {value!r}", _text(value))]
    kind, magnitude = encode_magnitude(value)
    name = "kind 2: a boolean" if kind == MAG_BOOL else "kind 0: an integer"
    return [(name, g(kind)), (f"value {value!r}", _g_encode(magnitude))]


def _read_value(reader: Reader) -> object:
    kind = reader.g("a value's kind")
    if kind == MAG_TEXT:
        return _read_text(reader, "a text value")
    if kind not in (MAG_INT, MAG_BOOL):
        raise MpiFormatError(f"unknown value kind {kind}")
    try:
        return decode_magnitude(kind, reader.big("a value"))
    except MagnitudeError as exc:
        raise MpiFormatError(str(exc)) from None


def _addr(address: str) -> str:
    layer, group, iteration = parse_address(address)
    return g(layer) + g(group) + g(iteration - 1)


def _read_addr(reader: Reader, what: str) -> str:
    layer = reader.g(what)
    group = reader.g(what)
    return format_address((layer, group, reader.g(what) + 1))


def _ascending(addresses: Sequence[str], what: str, error: type[Exception]) -> list[str]:
    """``addresses`` as a list, refused unless strictly ascending in canonical order."""
    out = list(addresses)
    keys = [parse_address(a) for a in out]
    if any(a >= b for a, b in pairwise(keys)):
        raise error(f"{what} is in canonical order, each address once")
    if len(out) > PARTS_MAX:
        raise error(f"{what} holds at most {PARTS_MAX} addresses")
    return [format_address(k) for k in keys]


def _stored(active_set: ActiveSet, head: Head) -> list[str]:
    """The stored active set a frame indexes, from what the receiver handed the decoder."""
    if active_set is None:
        raise MpiFormatError(
            "this frame indexes the active set its receiver holds, and none was given")
    table = active_set(head) if callable(active_set) else active_set
    try:
        return _ascending(table, "an active set", ValueError)
    except MpiFormatError as exc:        # the receiver's own table, not the frame, is wrong
        raise ValueError(f"the active set handed to the decoder: {exc}") from None


class _Parts:
    """The count of references and tuples a frame has named so far."""

    __slots__ = ("seen",)

    def __init__(self) -> None:
        self.seen = 0

    def add(self, count: int) -> None:
        self.seen += count
        if self.seen > PARTS_MAX:
            raise MpiFormatError(f"a frame names at most {PARTS_MAX} references and tuples")


def _object(datum: Datum, table: Sequence[str], parts: _Parts) -> list[Field]:
    """One datum as MSS v3 §4 shapes it: shape, arity, references or tuples, title."""
    width = _ref_width(len(table))
    index = {address: i for i, address in enumerate(table)}
    out: list[Field] = []
    if datum.tuples:
        parts.add(len(datum.tuples))
        out += [("shape: tuple-bearing", "0"), (f"arity {len(datum.tuples)}", g(len(datum.tuples)))]
        for ref, value in datum.tuples:
            out.append((f"reference {index[ref]}: {ref}", fixed(index[ref], width)))
            out += _value(value)
    else:
        parts.add(len(datum.refs))
        out += [("shape: refs-only", "1"), (f"arity {len(datum.refs)}", g(len(datum.refs)))]
        out += [(f"reference {index[ref]}: {ref}", fixed(index[ref], width)) for ref in datum.refs]
    if datum.title is None:
        return [*out, ("no title", "0")]
    return [*out, ("a title", "1"), (f"title {datum.title!r}", _text(datum.title))]


def _read_object(reader: Reader, table: Sequence[str], parts: _Parts) -> Datum:
    width = _ref_width(len(table))
    refs_only = reader.bit("a datum's shape")
    arity = reader.count("a datum's arity", width if refs_only else width + 2)
    parts.add(arity)

    def reference() -> str:
        index = reader.fixed(width, "a reference")
        if index >= len(table):
            raise MpiFormatError("a reference past the end of its table")
        return table[index]

    if refs_only:
        refs, tuples = tuple(reference() for _ in range(arity)), ()
    elif arity == 0:
        raise MpiFormatError("a datum with no tuples is refs-only")
    else:
        refs, tuples = (), tuple((reference(), _read_value(reader)) for _ in range(arity))
    title = _read_text(reader, "a title") if reader.bit("a title") else None
    return Datum(tuples=tuples, refs=refs, title=title)


def _profile(profile: Profile) -> list[Field]:
    cite = profile.cite
    holder = format_path(cite.msn) if cite.msn else "the receiving instance"
    whole = encode_cite(cite)
    msn = encode_path(cite.msn)
    return [
        (f"cite, msn: {holder}", msn),
        (f"cite, node: {format_path(cite.node)}", whole[len(msn):-CHECK_BITS]),
        (f"cite, check: {format_check(cite.check)}", whole[-CHECK_BITS:]),
        (f"type {profile.type}", g(profile.type)),
        (f"title {profile.title!r}", _text(profile.title)),
    ]


def _read_profile(reader: Reader) -> Profile:
    cite = read_cite(reader)
    return Profile(cite, reader.g("a profile's type"), _read_text(reader, "a profile's title"))


def _table(datums: Sequence[Datum]) -> list[str]:
    """The table a frame writes for these datums: what they reference, in canonical order."""
    return [format_address(a) for a in sorted({parse_address(ref)
                                               for datum in datums for ref in datum.references()})]


def _written_uses(table: Sequence[str]) -> list[Field]:
    return [("uses: a table follows", "1"), (f"table size {len(table)}", g(len(table))),
            *((f"table {i}: {a}", _addr(a)) for i, a in enumerate(table))]


def _read_written_uses(reader: Reader, below: int | None) -> list[str]:
    count = reader.count("uses", 3)
    if count > PARTS_MAX:
        raise MpiFormatError(f"uses holds at most {PARTS_MAX} addresses")
    table = _ascending([_read_addr(reader, "uses") for _ in range(count)], "uses", MpiFormatError)
    if below is not None and table and parse_address(table[-1])[0] >= below:
        raise MpiFormatError(f"a reference names a lower layer: uses reach layer {below}")
    return table


def _layer(target: Target) -> int | None:
    return parse_address(target.address)[0] if target.address else None


# --------------------------------------------------------------------------- #
# A call
# --------------------------------------------------------------------------- #
def _named(target: Target) -> list[Field]:
    """``datum``: what is named at the node."""
    code = fixed(_SELECT_CODE[target.select], 2)
    if target.select == "self":
        return [("datum: the node itself", code)]
    if target.select == "cursor":
        return [("datum: the cursor", code)]
    if target.select == "one":
        return [("datum: one", code), (f"address {target.address}", _addr(target.address))]
    return [("datum: a run", code), (f"address {target.address}", _addr(target.address)),
            (f"run of {target.count}", g(target.count - 2))]


def _head(call: Call) -> list[Field]:
    target = call.target
    out: list[Field] = [(f"version {VERSION}", g(VERSION)),
                        (f"verb: {call.verb}", fixed(VERBS.index(call.verb), 3))]
    if call.actor is None:
        out.append(("actor: the sender", "0"))
    else:
        out += [("actor: relayed", "1"),
                (f"actor {format_path(call.actor)}", encode_path(call.actor[1:]))]
    if target.node is None:
        out.append(("node: the actor's own", "0"))
    else:
        out += [("node: named", "1"),
                (f"node {format_path(target.node)}", encode_path(target.node[1:]))]
    return out + _named(target)


def call_fields(call: Call, *, active_set: Sequence[str] | None = None) -> list[Field]:
    """The frame of a call as its fields in order, each with what it says. The frame is
    their bits joined; a field of no bits (a reference into a table of one) is left out."""
    call = check_call(call)
    out = _head(call)
    body = call.body
    if isinstance(body, Profile):
        out += _profile(body)
    elif isinstance(body, TupleEdit):
        if body.index > PARTS_MAX - 1:
            raise MpiFormatError(f"a tuple index is at most {PARTS_MAX - 1}")
        out += [("form: one tuple", "0"), (f"tuple {body.index}", g(body.index)),
                *_value(body.value)]
    elif body is not None:
        if call.verb == "edit":
            out.append(("form: the whole datum", "1"))
        table = _table([body])
        stored = None if active_set is None else _ascending(active_set, "an active set", ValueError)
        if stored is not None and set(table) <= set(stored):
            out.append(("uses: the stored active set", "0"))
            table = stored
        else:
            out += _written_uses(table)
        out += _object(body, table, _Parts())
    return [(label, bits) for label, bits in out if bits]


def encode_call(call: Call, *, active_set: Sequence[str] | None = None) -> str:
    """The frame of a call.

    With no ``active_set`` a datum's references are written against a table the frame
    carries. Given the target layer's stored active set, they index it instead and the frame
    carries no table, when every reference is in that set."""
    return "".join(bits for _, bits in call_fields(call, active_set=active_set))


def read_head(bits: str) -> Head:
    """The head of a call frame: verb, actor, node and what is named, and where its body
    starts. A receiver reads this first, finds the document, and then reads the body."""
    reader = Reader(bits)
    _version(reader)
    code = reader.fixed(3, "the verb")
    if code >= len(VERBS):
        raise MpiFormatError("an answer, or a reserved verb code, is not a call")
    return _read_head(reader, VERBS[code])


def _version(reader: Reader) -> None:
    version = reader.g("the version")
    if version != VERSION:
        raise MpiFormatError(f"MPI version {version} is not read here (this is v{VERSION})")


def _read_node(reader: Reader, what: str) -> tuple[int, ...] | None:
    if not reader.bit(what):
        return None
    return node((1, *read_path(reader, what)))


def _read_select(reader: Reader) -> Target:
    """``datum``: what is named, without its node."""
    select = _SELECT_NAME[reader.fixed(2, "what is named")]
    if select in ("self", "cursor"):
        return Target(None, select)
    address = _read_addr(reader, "an address")
    if select == "one":
        return Target(None, "one", address)
    count = reader.g("a run's length") + 2
    if parse_address(address)[2] + count - 1 > 2 ** 32:
        raise MpiFormatError("a run reaches past the last iteration a frame can say")
    return Target(None, "run", address, count)


def _read_head(reader: Reader, verb: str) -> Head:
    actor = _read_node(reader, "the actor")
    if actor is not None and kind_of(actor) not in ("sandbox", "source"):
        raise MpiFormatError("a relayed actor is seated at a sandbox or a source node")
    where = _read_node(reader, "the node")
    named = _read_select(reader)
    if named.select not in SELECTS[verb]:
        raise MpiFormatError(f"{verb} does not name {named.select}")
    return Head(verb, Target(where, named.select, named.address, named.count), actor, reader.at)


def decode_call(bits: str, active_set: ActiveSet = None) -> Call:
    """The call a frame says.

    ``active_set`` is the active set of the target layer in the document the receiver holds:
    the lower datums that layer's datums reference, in canonical order (MSS v3 §3). It is
    needed only by a frame that writes no table of its own, and may be a function of the
    frame's :class:`Head` so a receiver can find the document first."""
    head = read_head(bits)
    reader = Reader(bits)
    reader.at = head.body_at
    target, verb = head.target, head.verb
    body: Profile | Datum | TupleEdit | None = None
    if verb in ("read", "delete"):
        pass
    elif target.select == "self":
        body = _read_profile(reader)
    elif verb == "edit" and not reader.bit("an edit's form"):
        index = reader.g("a tuple index")
        if index > PARTS_MAX - 1:
            raise MpiFormatError(f"a tuple index is at most {PARTS_MAX - 1}")
        body = TupleEdit(index, _read_value(reader))
    else:
        if reader.bit("uses"):
            table = _read_written_uses(reader, _layer(target))
        else:
            table = _stored(active_set, head)
        body = _read_object(reader, table, _Parts())
    reader.end()
    return _checked(check_call, Call(verb, target, head.actor, body))


def _checked(check, value):
    """A decoded frame is held to the same rules as a call made in Python: what the bits
    say must be something MPI says."""
    try:
        return check(value)
    except MpiFormatError:
        raise
    except (TypeError, ValueError) as exc:        # pragma: no cover - a check's own defect
        raise MpiFormatError(str(exc)) from None


# --------------------------------------------------------------------------- #
# An answer
# --------------------------------------------------------------------------- #
def answer_fields(answer: Answer) -> list[Field]:
    """The frame of an answer as its fields in order. What was read carries its own table."""
    answer = check_answer(answer)
    name = STATUS_NAMES[answer.status] if answer.status < len(STATUS_NAMES) else "not named"
    out: list[Field] = [(f"version {VERSION}", g(VERSION)), ("an answer", fixed(ANSWER_CODE, 3)),
                        (f"status {answer.status}: {name}", g(answer.status))]
    if answer.status != DONE:
        return out
    if answer.target is None:
        return [*out, ("nothing was read", "0")]
    out += [("what was read follows", "1"), *_named(answer.target)]
    if answer.profile is not None:
        return out + _profile(answer.profile)
    table = _table(answer.datums)
    parts = _Parts()
    out += _written_uses(table)
    for datum in answer.datums:
        out += _object(datum, table, parts)
    return [(label, bits) for label, bits in out if bits]


def encode_answer(answer: Answer) -> str:
    """The frame of an answer."""
    return "".join(bits for _, bits in answer_fields(answer))


def decode_answer(bits: str) -> Answer:
    reader = Reader(bits)
    _version(reader)
    if reader.fixed(3, "the verb") != ANSWER_CODE:
        raise MpiFormatError("not an answer")
    status = reader.g("the status")
    if status != DONE or not reader.bit("whether something was read"):
        reader.end()
        return Answer(status)
    named = _read_select(reader)
    if named.select == "cursor":
        raise MpiFormatError("an answer names the datum at the cursor by its address")
    if named.select == "self":
        answer = Answer(DONE, named, _read_profile(reader))
    else:
        if not reader.bit("uses"):
            raise MpiFormatError("an answer writes the table its references index")
        table = _read_written_uses(reader, _layer(named))
        if named.count * 3 > reader.left:
            raise MpiFormatError("cut off in a run: more datums promised than bits left")
        parts = _Parts()
        answer = Answer(DONE, named, None,
                        tuple(_read_object(reader, table, parts) for _ in range(named.count)))
    reader.end()
    return _checked(check_answer, answer)


def decode(bits: str, active_set: ActiveSet = None) -> Call | Answer:
    """Whatever a frame says: a call or an answer."""
    reader = Reader(bits)
    _version(reader)
    code = reader.fixed(3, "the verb")
    if code == ANSWER_CODE:
        return decode_answer(bits)
    if code > ANSWER_CODE:
        raise MpiFormatError(f"verb code {code} is reserved")
    return decode_call(bits, active_set)


# --------------------------------------------------------------------------- #
# Bytes
# --------------------------------------------------------------------------- #
def pack(bits: str) -> bytes:
    """A frame as bytes: the MSS packed form (``docs/standards/mss/v4-transport.md`` §6),
    a ``1`` put in front of the bits and the whole read as a big-endian integer."""
    try:
        return pack_bits(bits)
    except MssFormatError as exc:
        raise MpiFormatError(str(exc)) from None


def unpack(raw: bytes) -> str:
    """The bits of a packed frame. Zero bytes in front of it are not part of it."""
    try:
        return unpack_bits(bytes(raw))
    except MssFormatError as exc:
        raise MpiFormatError(str(exc)) from None


__all__ = [
    "ANSWER_CODE",
    "PARTS_MAX",
    "VERSION",
    "Field",
    "Head",
    "answer_fields",
    "call_fields",
    "decode",
    "decode_answer",
    "decode_call",
    "encode_answer",
    "encode_call",
    "pack",
    "read_head",
    "unpack",
]
