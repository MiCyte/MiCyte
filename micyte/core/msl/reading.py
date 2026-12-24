"""What a document says, in the base's words.

A document made against the base keeps each value beside a reference to the field it is a
value of (``micyte.core.mpi.rows`` is the row's grammar). Nothing else is needed to read
one: no archetype, and no table kept beside it. This module reads a document's rows as
tables, one for each value group (the datums that share a layer and a group):

    read(rows, base)      the groups, each with a column per field its entries name
    shown(column, value)  one value as a person reads it

**The rules.** An *entry* is a tuple-bearing datum. A *blank* entry is one whose every
value is the empty text (``docs/standards/mpi/frame.md`` §7): made, and not yet filled. A
*column* is a field the group's entries reference, in the order they are first named; an
entry that names one field twice fills two columns.

**What a reference names.** A document's references resolve in its own rows, then in its
anchor's (the door reads them the same way, ``micyte.engine.calls``). So a column is named
by the datum the document itself holds at that address (its title, or the address when it
has none); and only when the document holds none there, by the base: its field's name, or
its label for a row that is not a field. An address neither holds is named by itself. A
document that defines a datum of its own where the base has a field has said something
else there, and is not read as the base's field.

A datum that is not an entry is never dropped: it is listed under ``others`` with what it
is, so a reader of the tables can see what they leave out.

Pure.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from micyte.core.mpi.apply import blank as _blank
from micyte.core.mpi.call import parse_address
from micyte.core.mpi.paths import MpiFormatError
from micyte.core.mpi.rows import datum_of

from . import Base

#: The base's field whose value is a moment, shown as a time.
MOMENT = "instant"

#: The base's field whose value is a title: text, kept as the bits of its characters and
#: shown as the text.
TITLE = "title"

#: What a datum that is not an entry is.
REFERS, EMPTY, UNSAYABLE = "refers", "empty", "unsayable"


@dataclass(frozen=True)
class Column:
    """One field of a group. ``occurrence`` is 1 for the first tuple of an entry that names
    the field and 2 for the second; ``field`` is the base's name for it, or ``""``."""

    reference: str
    name: str
    field: str = ""
    says: str = ""
    occurrence: int = 1

    @property
    def label(self) -> str:
        return self.name if self.occurrence == 1 else f"{self.name} ({self.occurrence})"


@dataclass(frozen=True)
class Entry:
    """``values`` has one item for each column of the entry's group; ``None`` where the
    entry does not name that field."""

    address: str
    values: tuple[Any, ...]
    blank: bool
    title: str | None = None


@dataclass(frozen=True)
class Group:
    layer: int
    group: int
    columns: tuple[Column, ...]
    entries: tuple[Entry, ...]

    @property
    def blank(self) -> int:
        return sum(1 for entry in self.entries if entry.blank)

    @property
    def filled(self) -> tuple[Entry, ...]:
        return tuple(entry for entry in self.entries if not entry.blank)


@dataclass(frozen=True)
class Other:
    """A datum that is not an entry: it only refers to lower datums, holds nothing, or is a
    row no call can say."""

    address: str
    what: str
    title: str = ""
    references: tuple[str, ...] = ()


@dataclass(frozen=True)
class Reading:
    groups: tuple[Group, ...] = ()
    others: tuple[Other, ...] = ()

    @property
    def entries(self) -> int:
        return sum(len(group.entries) for group in self.groups)

    @property
    def blank(self) -> int:
        return sum(group.blank for group in self.groups)


def _order(address: str) -> tuple[int, int, int]:
    try:
        return parse_address(address)
    except MpiFormatError:
        # Not an address this grammar reads: sorted after every one that is.
        return (1 << 62, 0, 0)


def read(rows: Iterable[Any], base: Base) -> Reading:
    """``rows`` (a document's, each with ``datum_address`` and ``raw``) as tables."""
    datums: list[tuple[tuple[int, int, int], str, Any]] = []
    others: list[Other] = []
    own: set[str] = set()
    titles: dict[str, str] = {}
    for row in rows:
        address = str(getattr(row, "datum_address", ""))
        own.add(address)
        try:
            datum = datum_of(address, getattr(row, "raw", None))
        except MpiFormatError:
            # A row no call can say, or an address the grammar does not read: listed,
            # never read as something close to it.
            others.append(Other(address, UNSAYABLE))
            continue
        if datum.title:
            titles[address] = datum.title
        if datum.tuples:
            datums.append((parse_address(address), address, datum))
        else:
            others.append(Other(address, REFERS if datum.refs else EMPTY,
                                title=datum.title or "", references=tuple(datum.refs)))

    says = {row.address: row.says for row in base.rows}
    labels = {row.address: row.label for row in base.rows}
    grouped: dict[tuple[int, int], list[tuple[str, Any]]] = {}
    for (layer, group, _iteration), address, datum in sorted(datums, key=lambda each: each[0]):
        grouped.setdefault((layer, group), []).append((address, datum))

    groups = []
    for (layer, group), members in sorted(grouped.items()):
        # A column is (the reference, which time the entry names it).
        keys: list[tuple[str, int]] = []
        for _address, datum in members:
            seen: dict[str, int] = {}
            for reference, _value in datum.tuples:
                seen[reference] = seen.get(reference, 0) + 1
                if (reference, seen[reference]) not in keys:
                    keys.append((reference, seen[reference]))
        columns = tuple(
            Column(reference=reference, name=titles.get(reference) or reference,
                   occurrence=occurrence)
            if reference in own else
            Column(reference=reference,
                   name=base.field_at(reference) or labels.get(reference) or reference,
                   field=base.field_at(reference), says=says.get(reference, ""),
                   occurrence=occurrence)
            for reference, occurrence in keys)
        entries = []
        for address, datum in members:
            held: dict[tuple[str, int], Any] = {}
            seen = {}
            for reference, value in datum.tuples:
                seen[reference] = seen.get(reference, 0) + 1
                held[(reference, seen[reference])] = value
            entries.append(Entry(address=address, values=tuple(held.get(key) for key in keys),
                                 blank=_blank(datum), title=datum.title))
        groups.append(Group(layer=layer, group=group, columns=columns, entries=tuple(entries)))
    return Reading(groups=tuple(groups),
                   others=tuple(sorted(others, key=lambda other: _order(other.address))))


def shown(column: Column, value: Any) -> Any:
    """``value`` as a person reads it: a moment as its UTC time, a title as its text, a
    truth value as a word, nothing as the empty text, and anything else as it is stored (a
    number stays a number).

    Only the field's meaning decides, never the look of the value: a whole number in any
    other column is that number, however much it resembles a count of seconds, and a run of
    ones and zeros in any other column is that run."""
    if value is None or value == "":
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if column.field == MOMENT and isinstance(value, int):
        try:
            return datetime.fromtimestamp(value, tz=UTC).strftime("%Y-%m-%d %H:%M:%S UTC")
        except (OverflowError, OSError, ValueError):
            return value   # further than a calendar reaches: the count itself
    if column.field == TITLE and isinstance(value, str):
        from micyte.core.datum_ops.datum_resolve import decode_label

        # A title that is already text comes back as it is.
        return decode_label(value)
    return value


__all__ = ["EMPTY", "MOMENT", "REFERS", "TITLE", "UNSAYABLE", "Column", "Entry", "Group", "Other",
           "Reading", "read", "shown"]
