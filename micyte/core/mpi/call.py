"""An MPI call: who, which verb, where, what; and its JSON spelling.

A call has two spellings, JSON here and bits in :mod:`.frame`
(``docs/standards/mpi/frame.md``). Both are read into the one object below, so the party
that answers a call never learns which spelling carried it.

    Call(verb, target, actor, body)
      verb     read | write | edit | delete
      target   a node of the system tree, and what is named at it:
                 self     the node's own definition (the party's profile)
                 cursor   the first blank datum of the document at the node
                 one      the datum at an address
                 run      `count` sibling datums starting at an address
      actor    None: the sender, as its transport proves it.  Otherwise a party seated
               below the sender, whose call the sender relays.
      body     a Profile, a Datum, one tuple's new value, or nothing

A datum's references are written here by ADDRESS. The bit spelling writes them as indexes
into a short table; the address is what both mean.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from .paths import (
    FIELD_MAX,
    Cite,
    MpiFormatError,
    check_cite,
    format_check,
    format_path,
    kind_of,
    node,
    parse_check,
    parse_path,
)

CALL_SCHEMA = "micyte.mpi.call.v0"
ANSWER_SCHEMA = "micyte.mpi.answer.v0"

#: The verbs, in the order of their codes. Wire constants: appended to, never renumbered.
VERBS = ("read", "write", "edit", "delete")

#: An answer's statuses, by number. Wire constants: appended to, never renumbered.
STATUS_NAMES = (
    "done",            # 0
    "refused",         # 1  no grant
    "unknown base",    # 2  the cite names a library version the instance cannot check
    "unknown node",    # 3
    "no such datum",   # 4  nothing at that address, or no such tuple in it
    "malformed",       # 5  cut short, bits left over, a reserved code, an unknown version
    "full or occupied",  # 6  a datum is already there, or the document has no blank datum
    "later",           # 7  not now; the same call may be sent again
)
DONE = 0
REFUSED, UNKNOWN_BASE, UNKNOWN_NODE, NO_SUCH_DATUM, MALFORMED, FULL_OR_OCCUPIED, LATER = range(1, 8)

#: What each verb may name. Anything else is not a call.
SELECTS = {
    "read": ("self", "cursor", "one", "run"),
    "write": ("self", "one", "run"),
    "edit": ("self", "cursor", "one"),
    "delete": ("self", "one", "run"),
}

#: An integer JSON can carry without a reader rounding it.
_JSON_SAFE = 2 ** 53 - 1

Token = int | str | bool
Address = tuple[int, int, int]


# --------------------------------------------------------------------------- #
# A datum address
# --------------------------------------------------------------------------- #
def parse_address(text: str) -> Address:
    """``"4-2-1"`` as ``(4, 2, 1)``: layer, value group, iteration. One spelling each."""
    parts = text.split("-") if isinstance(text, str) else []
    if len(parts) != 3:
        raise MpiFormatError(f"{text!r}: a datum address is layer-group-iteration")
    out = []
    for part in parts:
        if not (part.isascii() and part.isdigit()) or (len(part) > 1 and part[0] == "0"):
            raise MpiFormatError(f"{text!r}: a segment is decimal digits with no leading zero")
        out.append(int(part))
    return check_address(tuple(out))


def check_address(address: Address) -> Address:
    layer, group, iteration = address
    for value in address:
        if isinstance(value, bool) or not isinstance(value, int):
            raise MpiFormatError(f"{address!r} is not a datum address")
    if not (0 <= layer <= FIELD_MAX and 0 <= group <= FIELD_MAX
            and 1 <= iteration <= FIELD_MAX + 1):
        raise MpiFormatError(f"{address!r}: layer and group start at 0, iteration at 1")
    return (layer, group, iteration)


def format_address(address: Address) -> str:
    return "-".join(str(part) for part in check_address(address))


# --------------------------------------------------------------------------- #
# What a call carries
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class Datum:
    """One datum: refs-only (``refs``) or tuple-bearing (``tuples``), and an optional title.

    A tuple is ``(reference, value)``; a reference is the address of a lower datum; a value
    is an integer, text or a boolean."""

    tuples: tuple[tuple[str, Token], ...] = ()
    refs: tuple[str, ...] = ()
    title: str | None = None

    def references(self) -> tuple[str, ...]:
        return tuple(ref for ref, _ in self.tuples) if self.tuples else self.refs


@dataclass(frozen=True)
class Profile:
    """A party's statement of itself: the library version it speaks, its type in that
    library (the ordinal of a source in the cited library sandbox; 0 for none), its title."""

    cite: Cite
    type: int
    title: str


@dataclass(frozen=True)
class TupleEdit:
    """A new value for one tuple of a datum; its reference stays."""

    index: int
    value: Token


@dataclass(frozen=True)
class Target:
    """A node (``None``: the actor's own) and what is named at it."""

    node: tuple[int, ...] | None = None
    select: str = "self"
    address: str | None = None
    count: int = 1


@dataclass(frozen=True)
class Call:
    verb: str
    target: Target = field(default_factory=Target)
    actor: tuple[int, ...] | None = None
    body: Profile | Datum | TupleEdit | None = None


@dataclass(frozen=True)
class Answer:
    """A status and, for a read that was done, what was read.

    ``target`` then names it (``self``, or ``one`` / ``run`` with the address; never the
    cursor, which an answer resolves to an address) and exactly one of ``profile`` and
    ``datums`` is filled."""

    status: int
    target: Target | None = None
    profile: Profile | None = None
    datums: tuple[Datum, ...] = ()


# --------------------------------------------------------------------------- #
# Checks: what is, and is not, a call
# --------------------------------------------------------------------------- #
def check_token(value: Any) -> Token:
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        # A call has two spellings and a row is kept as text, so an integer is a value
        # only while it can be written in decimal. Python writes one up to a length its
        # host sets (4,300 digits unless that is changed) and raises beyond it; refused
        # here, that is a call that is malformed and not a store that fails mid-write.
        try:
            str(value)
        except ValueError:
            raise MpiFormatError("an integer longer than this host writes in decimal") from None
        return value
    if isinstance(value, str):
        check_text(value)
        return value
    raise MpiFormatError(f"{value!r} is not a value: an integer, text or a boolean")


def check_text(text: Any) -> str:
    if not isinstance(text, str):
        raise MpiFormatError(f"{text!r} is not text")
    try:
        raw = text.encode("utf-8")
    except UnicodeEncodeError:
        raise MpiFormatError("text is not UTF-8 (a lone surrogate)") from None
    if len(raw) > FIELD_MAX:
        raise MpiFormatError("text is longer than a frame can say")
    return text


def check_datum(datum: Datum, *, below: int | None = None) -> Datum:
    """The datum, refused unless it is one MSS would hold (v3 §1). ``below`` is the layer of
    the datum's own address when it is known: a reference names a strictly lower layer."""
    if not isinstance(datum, Datum):
        raise MpiFormatError("a datum is expected")
    if datum.tuples and datum.refs:
        raise MpiFormatError("a datum is refs-only or tuple-bearing, never both")
    tuples = []
    for item in datum.tuples:
        if not isinstance(item, tuple | list) or len(item) != 2:
            raise MpiFormatError("a tuple is a reference and a value")
        tuples.append((format_address(parse_address(item[0])), check_token(item[1])))
    refs = tuple(format_address(parse_address(ref)) for ref in datum.refs)
    if len(tuples) > FIELD_MAX or len(refs) > FIELD_MAX:
        raise MpiFormatError("a datum has more parts than a frame can say")
    if below is not None:
        for ref in (*refs, *(ref for ref, _ in tuples)):
            if parse_address(ref)[0] >= below:
                raise MpiFormatError(
                    f"a reference names a lower layer: {ref} is not below layer {below}")
    title = None if datum.title is None else check_text(datum.title)
    return Datum(tuples=tuple(tuples), refs=refs, title=title)


def check_profile(profile: Profile) -> Profile:
    if not isinstance(profile, Profile):
        raise MpiFormatError("a profile is expected")
    if isinstance(profile.type, bool) or not isinstance(profile.type, int) \
            or not 0 <= profile.type <= FIELD_MAX:
        raise MpiFormatError("a profile's type is a source ordinal, or 0 for none")
    return Profile(check_cite(profile.cite), profile.type, check_text(profile.title))


def check_target(target: Target) -> Target:
    if not isinstance(target, Target):
        raise MpiFormatError("a target is expected")
    where = None if target.node is None else node(target.node)
    if target.select not in ("self", "cursor", "one", "run"):
        raise MpiFormatError(f"{target.select!r} does not name a datum")
    if isinstance(target.count, bool) or not isinstance(target.count, int):
        raise MpiFormatError("a count is an integer")
    if target.select in ("self", "cursor"):
        if target.address is not None or target.count != 1:
            raise MpiFormatError(f"{target.select!r} takes no address and no count")
        return Target(where, target.select)
    layer, group, iteration = parse_address(target.address)
    if target.select == "one":
        if target.count != 1:
            raise MpiFormatError("one datum has no count; a run has")
        return Target(where, "one", format_address((layer, group, iteration)))
    if target.count < 2:
        raise MpiFormatError("a run is two datums or more; one is written as one")
    if target.count > FIELD_MAX + 1 or iteration + target.count - 1 > FIELD_MAX + 1:
        raise MpiFormatError("a run reaches past the last iteration a frame can say")
    return Target(where, "run", format_address((layer, group, iteration)), target.count)


def check_actor(actor: tuple[int, ...] | None) -> tuple[int, ...] | None:
    if actor is None:
        return None
    path = node(actor)
    if kind_of(path) not in ("sandbox", "source"):
        raise MpiFormatError("a relayed actor is seated at a sandbox or a source node")
    return path


def check_call(call: Call) -> Call:
    """The call in its one form, refused unless it is something MPI v0 says."""
    if not isinstance(call, Call):
        raise MpiFormatError("a call is expected")
    if call.verb not in VERBS:
        raise MpiFormatError(f"{call.verb!r} is not a verb")
    target = check_target(call.target)
    if target.select not in SELECTS[call.verb]:
        raise MpiFormatError(f"{call.verb} does not name {target.select}")
    body = call.body
    if call.verb in ("read", "delete"):
        if body is not None:
            raise MpiFormatError(f"{call.verb} carries no body")
    elif target.select == "self":
        body = check_profile(body)
    else:
        below = parse_address(target.address)[0] if target.address else None
        if isinstance(body, TupleEdit) and call.verb == "edit":
            if isinstance(body.index, bool) or not isinstance(body.index, int) \
                    or not 0 <= body.index <= FIELD_MAX:
                raise MpiFormatError("a tuple is named by its index, from 0")
            body = TupleEdit(body.index, check_token(body.value))
        else:
            body = check_datum(body, below=below)
    return Call(call.verb, target, check_actor(call.actor), body)


def check_answer(answer: Answer) -> Answer:
    if not isinstance(answer, Answer):
        raise MpiFormatError("an answer is expected")
    if isinstance(answer.status, bool) or not isinstance(answer.status, int) \
            or not 0 <= answer.status <= FIELD_MAX:
        raise MpiFormatError("a status is a number from 0")
    if answer.target is None:
        if answer.profile is not None or answer.datums:
            raise MpiFormatError("what was read is named by a target")
        return Answer(answer.status)
    if answer.status != DONE:
        raise MpiFormatError("only a done answer carries what was read")
    target = check_target(answer.target)
    if target.node is not None:
        raise MpiFormatError("an answer names no node: it answers the call that named it")
    if target.select == "self":
        if answer.datums:
            raise MpiFormatError("a node's own definition is a profile")
        return Answer(DONE, target, check_profile(answer.profile))
    if target.select == "cursor":
        raise MpiFormatError("an answer names the datum at the cursor by its address")
    if answer.profile is not None or len(answer.datums) != target.count:
        raise MpiFormatError(f"{target.count} datums were named")
    below = parse_address(target.address)[0]
    return Answer(DONE, target, None, tuple(check_datum(d, below=below) for d in answer.datums))


# --------------------------------------------------------------------------- #
# The JSON spelling
# --------------------------------------------------------------------------- #
def _only(obj: Any, what: str, required: tuple[str, ...], optional: tuple[str, ...]) -> dict:
    """``obj`` as a dict holding every required key and no key outside the two lists. An
    unknown key is refused, not skipped: a misspelt ``"cuont"`` must not become a count of 1."""
    if not isinstance(obj, dict):
        raise MpiFormatError(f"{what} is a JSON object")
    missing = [key for key in required if key not in obj]
    unknown = sorted(set(obj) - set(required) - set(optional))
    if missing or unknown:
        raise MpiFormatError(f"{what}: missing {missing}, unknown {unknown}")
    return obj


def _token_to_json(value: Token) -> Any:
    if isinstance(value, int) and not isinstance(value, bool) and abs(value) > _JSON_SAFE:
        return {"int": str(value)}
    return value


def _token_from_json(value: Any) -> Token:
    if isinstance(value, dict):
        text = _only(value, "a large integer", ("int",), ())["int"]
        digits = text[1:] if isinstance(text, str) and text.startswith("-") else text
        if not isinstance(digits, str) or not (digits.isascii() and digits.isdigit()) \
                or (len(digits) > 1 and digits[0] == "0") or text == "-0":
            raise MpiFormatError(f"{text!r} is not a decimal integer")
        try:
            return int(text)
        except ValueError:      # longer than this host reads: see check_token
            raise MpiFormatError("an integer longer than this host reads in decimal") from None
    if isinstance(value, float):
        raise MpiFormatError("a value is an integer, text or a boolean; not a fraction")
    return check_token(value)


def _datum_to_json(datum: Datum) -> dict:
    out: dict[str, Any] = {}
    if datum.tuples:
        out["tuples"] = [[ref, _token_to_json(value)] for ref, value in datum.tuples]
    else:
        out["refs"] = list(datum.refs)
    if datum.title is not None:
        out["title"] = datum.title
    return out


def _datum_from_json(obj: Any) -> Datum:
    obj = _only(obj, "a datum", (), ("tuples", "refs", "title"))
    if ("tuples" in obj) == ("refs" in obj):
        raise MpiFormatError("a datum has tuples or refs, one of them")
    if "refs" in obj:
        if not isinstance(obj["refs"], list):
            raise MpiFormatError("refs is a list of addresses")
        return Datum(refs=tuple(obj["refs"]), title=obj.get("title"))
    tuples = obj["tuples"]
    if not isinstance(tuples, list) or not tuples:
        raise MpiFormatError("tuples is a list of [reference, value], and not empty")
    pairs = []
    for item in tuples:
        if not isinstance(item, list) or len(item) != 2:
            raise MpiFormatError("a tuple is [reference, value]")
        pairs.append((item[0], _token_from_json(item[1])))
    return Datum(tuples=tuple(pairs), title=obj.get("title"))


def _profile_to_json(profile: Profile) -> dict:
    library: dict[str, Any] = {}
    if profile.cite.msn:
        library["msn"] = format_path(profile.cite.msn)
    library["node"] = format_path(profile.cite.node)
    library["check"] = format_check(profile.cite.check)
    return {"library": library, "type": profile.type, "title": profile.title}


def _profile_from_json(obj: Any) -> Profile:
    obj = _only(obj, "a profile", ("library", "type", "title"), ())
    library = _only(obj["library"], "a library cite", ("node", "check"), ("msn",))
    msn = parse_path(library["msn"]) if "msn" in library else ()
    cite = Cite(msn, parse_path(library["node"]), parse_check(library["check"]))
    return Profile(cite, obj["type"], obj["title"])


def _target_to_json(target: Target) -> dict:
    out: dict[str, Any] = {}
    if target.node is not None:
        out["node"] = format_path(target.node)
    if target.select == "cursor":
        out["datum"] = "cursor"
    elif target.select in ("one", "run"):
        out["datum"] = target.address
    if target.select == "run":
        out["count"] = target.count
    return out


def _target_from_json(obj: Any) -> Target:
    obj = _only(obj, "a target", (), ("node", "datum", "count"))
    where = parse_path(obj["node"]) if "node" in obj else None
    if "datum" not in obj:
        if "count" in obj:
            raise MpiFormatError("a count belongs to an address")
        return Target(where, "self")
    if obj["datum"] == "cursor":
        if "count" in obj:
            raise MpiFormatError("the cursor takes no count")
        return Target(where, "cursor")
    if "count" in obj:
        return Target(where, "run", obj["datum"], obj["count"])
    return Target(where, "one", obj["datum"])


def call_to_json(call: Call) -> dict:
    """The JSON spelling of a call, in its one canonical form (a key is present only when
    it says something)."""
    call = check_call(call)
    out: dict[str, Any] = {"schema": CALL_SCHEMA, "verb": call.verb}
    if call.actor is not None:
        out["actor"] = format_path(call.actor)
    target = _target_to_json(call.target)
    if target:
        out["target"] = target
    if isinstance(call.body, Profile):
        out["body"] = {"profile": _profile_to_json(call.body)}
    elif isinstance(call.body, Datum):
        out["body"] = {"datum": _datum_to_json(call.body)}
    elif isinstance(call.body, TupleEdit):
        out["body"] = {"tuple": call.body.index, "value": _token_to_json(call.body.value)}
    return out


def call_from_json(obj: Any) -> Call:
    """A call from its JSON spelling (a ``dict``, or the text of one)."""
    if isinstance(obj, str | bytes):
        try:
            obj = json.loads(obj)
        except ValueError as exc:
            raise MpiFormatError(f"not JSON: {exc}") from None
    obj = _only(obj, "a call", ("schema", "verb"), ("actor", "target", "body"))
    if obj["schema"] != CALL_SCHEMA:
        raise MpiFormatError(f"schema is {CALL_SCHEMA!r}")
    actor = parse_path(obj["actor"]) if "actor" in obj else None
    target = _target_from_json(obj.get("target", {}))
    body: Profile | Datum | TupleEdit | None = None
    if "body" in obj:
        raw = obj["body"]
        if not isinstance(raw, dict):
            raise MpiFormatError("a body is a JSON object")
        if "profile" in raw:
            body = _profile_from_json(_only(raw, "a body", ("profile",), ())["profile"])
        elif "datum" in raw:
            body = _datum_from_json(_only(raw, "a body", ("datum",), ())["datum"])
        else:
            raw = _only(raw, "a body", ("tuple", "value"), ())
            body = TupleEdit(raw["tuple"], _token_from_json(raw["value"]))
    return check_call(Call(obj["verb"], target, actor, body))


def answer_to_json(answer: Answer) -> dict:
    answer = check_answer(answer)
    out: dict[str, Any] = {"schema": ANSWER_SCHEMA, "status": answer.status}
    if answer.target is None:
        return out
    if answer.profile is not None:
        out["read"] = {"profile": _profile_to_json(answer.profile)}
    else:
        out["read"] = {"datum": answer.target.address,
                       "datums": [_datum_to_json(d) for d in answer.datums]}
    return out


def answer_from_json(obj: Any) -> Answer:
    if isinstance(obj, str | bytes):
        try:
            obj = json.loads(obj)
        except ValueError as exc:
            raise MpiFormatError(f"not JSON: {exc}") from None
    obj = _only(obj, "an answer", ("schema", "status"), ("read",))
    if obj["schema"] != ANSWER_SCHEMA:
        raise MpiFormatError(f"schema is {ANSWER_SCHEMA!r}")
    if "read" not in obj:
        return check_answer(Answer(obj["status"]))
    read = obj["read"]
    if isinstance(read, dict) and "profile" in read:
        read = _only(read, "what was read", ("profile",), ())
        return check_answer(Answer(obj["status"], Target(None, "self"),
                                   _profile_from_json(read["profile"])))
    read = _only(read, "what was read", ("datum", "datums"), ())
    if not isinstance(read["datums"], list) or not read["datums"]:
        raise MpiFormatError("datums is a list, and not empty")
    datums = tuple(_datum_from_json(d) for d in read["datums"])
    target = (Target(None, "one", read["datum"]) if len(datums) == 1
              else Target(None, "run", read["datum"], len(datums)))
    return check_answer(Answer(obj["status"], target, None, datums))


__all__ = [
    "ANSWER_SCHEMA",
    "CALL_SCHEMA",
    "DONE",
    "SELECTS",
    "STATUS_NAMES",
    "VERBS",
    "Answer",
    "Call",
    "Datum",
    "Profile",
    "Target",
    "TupleEdit",
    "answer_from_json",
    "answer_to_json",
    "call_from_json",
    "call_to_json",
    "check_address",
    "check_answer",
    "check_call",
    "check_datum",
    "check_profile",
    "check_target",
    "check_text",
    "check_token",
    "format_address",
    "parse_address",
]
