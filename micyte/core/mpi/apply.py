"""What a call does to a document's datums, and what it answers.

``docs/standards/mpi/frame.md`` §2, §6 and §7, as one function. It is handed the datums a
document holds and a call that names a datum, the cursor or a run, and returns the answer
and, when the call changed something, the datums as they then are.

    read     the datum, the run, or the first blank datum under its address
    write    make what was not there: the next free iteration of its value group
    edit     change what is: the whole datum, or one tuple of it
    delete   remove the last datums of a value group

It decides nothing about who may call: the caller has asked the gate already. It stores
nothing. The node itself (a profile) is not a datum of the document and is not handled here.

Pure.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from .call import (
    DONE,
    FULL_OR_OCCUPIED,
    MALFORMED,
    NO_SUCH_DATUM,
    Address,
    Answer,
    Call,
    Datum,
    Target,
    TupleEdit,
    format_address,
    parse_address,
)

Datums = Mapping[Address, Datum]


@dataclass(frozen=True)
class Outcome:
    """The answer, and the document's datums after the call (``None``: nothing changed)."""

    answer: Answer
    datums: dict[Address, Datum] | None = None


def blank(datum: Datum) -> bool:
    """Tuple-bearing, and every value the empty text (§7)."""
    return bool(datum.tuples) and all(isinstance(v, str) and v == "" for _, v in datum.tuples)


def cursor(datums: Datums) -> Address | None:
    """The document's first blank datum in canonical order, read from it as it stands."""
    return min((address for address, datum in datums.items() if blank(datum)), default=None)


def active_set(datums: Datums, layer: int) -> list[str]:
    """The lower datums that ``layer``'s datums reference, in canonical order: the table a
    frame indexes when it writes none of its own (§5)."""
    used = {parse_address(ref) for address, datum in datums.items() if address[0] == layer
            for ref in datum.references()}
    return [format_address(address) for address in sorted(used)]


def same(one: Datum, other: Datum) -> bool:
    """Whether two datums are the same datum. A boolean is not the integer it equals, so
    the values are compared with their kinds."""
    def kinds(datum: Datum):
        return (tuple((ref, type(value), value) for ref, value in datum.tuples),
                datum.refs, datum.title)
    return kinds(one) == kinds(other)


def _references(datum: Datum, layer: int, datums: Datums,
                held: Callable[[Address], bool]) -> Answer | None:
    """``None`` when every reference names a datum that is there, in a lower layer."""
    for ref in datum.references():
        address = parse_address(ref)
        if address[0] >= layer:
            return Answer(MALFORMED)
        if address not in datums and not held(address):
            return Answer(NO_SUCH_DATUM)
    return None


def _edit(datums: Datums, at: Address, body: Datum | TupleEdit,
          held: Callable[[Address], bool]) -> Outcome:
    old = datums.get(at)
    if old is None:
        return Outcome(Answer(NO_SUCH_DATUM))
    if isinstance(body, TupleEdit):
        if body.index >= len(old.tuples):
            return Outcome(Answer(NO_SUCH_DATUM))
        tuples = list(old.tuples)
        tuples[body.index] = (tuples[body.index][0], body.value)
        new = Datum(tuples=tuple(tuples), refs=old.refs, title=old.title)
    else:
        refused = _references(body, at[0], datums, held)
        if refused is not None:
            return Outcome(refused)
        new = body
    if same(new, old):
        return Outcome(Answer(DONE))
    return Outcome(Answer(DONE), {**datums, at: new})


def apply(datums: Datums, call: Call, *, held: Callable[[Address], bool] = lambda _a: False,
          room: int | None = None) -> Outcome:
    """Perform ``call`` (already checked: :func:`~micyte.core.mpi.call.check_call`) on
    ``datums``.

    ``held`` says whether a lower datum that is not one of ``datums`` is there all the same:
    the document's anchor holds it. ``room`` is the most datums the document may hold; a
    ``write`` that would pass it is answered *full or occupied*."""
    verb, target = call.verb, call.target
    if target.select == "self":
        raise ValueError("the node itself is not a datum of its document")
    if target.select == "cursor":
        at = cursor(datums)
        if at is None:
            return Outcome(Answer(FULL_OR_OCCUPIED))
        if verb == "read":
            return Outcome(Answer(DONE, Target(None, "one", format_address(at)), None,
                                  (datums[at],)))
        return _edit(datums, at, call.body, held)

    layer, group, first = parse_address(target.address)
    count = target.count if target.select == "run" else 1
    last = max((k for (lyr, grp, k) in datums if (lyr, grp) == (layer, group)), default=0)

    if verb == "write":
        # Checked before any address is built: a run's count is the caller's word.
        if first != last + 1 or (room is not None and len(datums) + count > room):
            return Outcome(Answer(FULL_OR_OCCUPIED))
        refused = _references(call.body, layer, datums, held)
        if refused is not None:
            return Outcome(refused)
        made = {(layer, group, first + i): call.body for i in range(count)}
        return Outcome(Answer(DONE), {**datums, **made})

    if first + count - 1 > last:
        return Outcome(Answer(NO_SUCH_DATUM))
    addresses = [(layer, group, first + i) for i in range(count)]
    if any(address not in datums for address in addresses):
        return Outcome(Answer(NO_SUCH_DATUM))
    if verb == "read":
        return Outcome(Answer(DONE, Target(None, target.select, target.address, target.count),
                              None, tuple(datums[address] for address in addresses)))
    if verb == "edit":
        return _edit(datums, addresses[0], call.body, held)
    # delete: only the last datums of the group, so the rest keep their addresses and the
    # group stays 1 .. K; and nothing another datum still references.
    gone = set(addresses)
    if addresses[-1][2] != last or any(
            parse_address(ref) in gone
            for address, datum in datums.items() if address not in gone
            for ref in datum.references()):
        return Outcome(Answer(FULL_OR_OCCUPIED))
    return Outcome(Answer(DONE), {a: d for a, d in datums.items() if a not in gone})


__all__ = ["Outcome", "active_set", "apply", "blank", "cursor", "same"]
