"""The MSL base: the bundled table, and the anchor rows made from it.

``docs/standards/mpi/msl.md`` is the rule: every base datum has one address, the same in
every anchor made from the library, and a published address keeps its meaning for good.
``base.json`` beside this file is the table itself, as data. Nothing in the package names a
base address in code: a reader asks for a field by name (:meth:`Base.field`).

    load_base()                 the bundled table, checked
    anchor_rows(base, trees)    the rows of an anchor made from it
    grounded(base, rows, wanted)   an anchor that was NOT made from it, given what some of
                                its fields ride on
    made_from(base, document)   whether a stored anchor is one of those
    said_base(document)         the base an anchor says it was made from

**A structure is a slot.** Two rows hold a SAMRAS structure (``lcl``, ``msn``).
The table fixes where each one sits; what it holds is the tree of the anchor it is in, so
``anchor_rows`` compiles each for the node set it is handed. The library's own version is
the table with every structure empty, which is what makes its hash the same on every
machine (:func:`version_hash`).

**A draft binds nothing.** While ``status`` is ``draft`` an address may still move, so a
host makes a store from it only when it is told to (``micyte.engine.provision``).

**A withdrawn address is given to nothing else.** The table lists the addresses it once
gave and took back (``withdrawn``). A row at one of them is refused when the table is
read: a document written while the address meant one thing must never be read, later, as
saying another.

Pure: the standard library and ``micyte.core``.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

BASE_SCHEMA = "micyte.msl.base.v1"
DRAFT, PUBLISHED = "draft", "published"

#: What a reference to a field is written as in a document's row.
MARKER_PREFIX = "rf."

_FILE = Path(__file__).with_name("base.json")
_ROW_KEYS = frozenset(
    {"address", "rudiment", "on", "magnitude", "and", "structure", "space", "label", "field",
     "is", "was"})


class BaseError(ValueError):
    """The table is not one a store can be made from."""


def _order(address: str) -> tuple[int, int, int]:
    parts = address.split("-") if isinstance(address, str) else []
    if len(parts) != 3 or not all(p.isascii() and p.isdigit() and str(int(p)) == p for p in parts):
        raise BaseError(f"{address!r} is not a datum address (layer-group-iteration)")
    layer, group, iteration = (int(p) for p in parts)
    return layer, group, iteration


@dataclass(frozen=True)
class BaseRow:
    """One base datum. Exactly one of ``rudiment`` (layer 0), ``structure`` (a slot),
    ``space`` (the ids of a structure) and ``magnitude`` (a unit or a field) says what it
    is; ``on`` is the lower datum it is defined on."""

    address: str
    label: str
    rudiment: bool = False
    on: str = ""
    magnitude: str = ""
    structure: str = ""
    space: str = ""
    field: str = ""
    says: str = ""
    #: The pairs a row holds after its first, each ``(what it rides, how many)``: a kelvin
    #: is so many vibrations of hydrogen AND one second.
    more: tuple[tuple[str, str], ...] = ()

    #: The labels this datum was written under before, in an earlier draft or in the anchors
    #: that were in use before there was a base. An older anchor that holds one of them holds
    #: this datum (:func:`grounded`). They are not part of the table's hash.
    was: tuple[str, ...] = ()

    @property
    def pairs(self) -> tuple[tuple[str, str], ...]:
        """Every ``(what it rides, how many)`` of a row of magnitudes, the first first."""
        return ((self.on, self.magnitude), *self.more) if self.magnitude else ()


@dataclass(frozen=True)
class Base:
    version: int
    status: str
    rows: tuple[BaseRow, ...]
    #: The addresses this table once gave and has taken back. No row sits at one.
    withdrawn: tuple[str, ...] = ()

    @property
    def draft(self) -> bool:
        return self.status == DRAFT

    @property
    def fields(self) -> dict[str, str]:
        return {row.field: row.address for row in self.rows if row.field}

    @property
    def structures(self) -> dict[str, str]:
        """Each structure's name and the address of its slot."""
        return {row.structure: row.address for row in self.rows if row.structure}

    def field(self, name: str) -> str:
        """The address of the field ``name``. A name the table does not hold is an error,
        never a guess: a wrong address reads another field's values as this one's."""
        try:
            return self.fields[name]
        except KeyError:
            raise BaseError(f"base {self.version} has no field {name!r}") from None

    def marker(self, name: str) -> str:
        return MARKER_PREFIX + self.field(name)

    def field_at(self, reference: Any) -> str:
        """The name of the field a row's reference names, or ``""``."""
        token = str(reference or "")
        if token.startswith(MARKER_PREFIX):
            token = token[len(MARKER_PREFIX):]
        for name, address in self.fields.items():
            if address == token:
                return name
        return ""


def read_base(data: Any) -> Base:
    """``data`` (the parsed file) as a base, refused unless it is whole: every address once
    and in canonical order, every ``on`` and ``space`` a row of a lower layer, every field
    and structure named once."""
    if not isinstance(data, dict) or data.get("schema") != BASE_SCHEMA:
        raise BaseError(f"a base table says schema {BASE_SCHEMA!r}")
    version, status = data.get("version"), data.get("status")
    if isinstance(version, bool) or not isinstance(version, int) or version < 0:
        raise BaseError("a base's version is a whole number")
    if status not in (DRAFT, PUBLISHED):
        raise BaseError(f"a base is {DRAFT!r} or {PUBLISHED!r}")
    if (status == DRAFT) != (version == 0):
        raise BaseError("version 0 is the draft, and only the draft is version 0")
    withdrawn = data.get("withdrawn", [])
    if not isinstance(withdrawn, list) or len(set(map(str, withdrawn))) != len(withdrawn):
        raise BaseError("a base lists its withdrawn addresses, each once")
    for address in withdrawn:
        _order(address)
    rows: list[BaseRow] = []
    seen: dict[str, BaseRow] = {}
    names: dict[str, str] = {}
    for item in data.get("rows") or ():
        if not isinstance(item, dict) or set(item) - _ROW_KEYS:
            raise BaseError(f"a base row holds only {sorted(_ROW_KEYS)}: {item!r}")
        address = item.get("address")
        layer = _order(address)[0]
        if address in withdrawn:
            raise BaseError(f"{address} was withdrawn, and a withdrawn address is given to "
                            "nothing else")
        if rows and _order(rows[-1].address) >= _order(address):
            raise BaseError(f"{address}: rows are in canonical order, each address once")
        rudiment = item.get("rudiment")
        more = item.get("and", [])
        if not isinstance(more, list) or not all(
                isinstance(pair, list) and len(pair) == 2
                and all(isinstance(cell, str) and cell for cell in pair) for pair in more):
            raise BaseError(f"{address}: 'and' lists further pairs, each [what it rides, "
                            "how many], both written as text")
        was = item.get("was", [])
        if not isinstance(was, list) or not all(isinstance(old, str) and old for old in was):
            raise BaseError(f"{address}: 'was' lists the labels this datum had before")
        row = BaseRow(
            address=address, label=str(rudiment or item.get("label") or ""),
            rudiment=bool(rudiment), on=str(item.get("on") or ""),
            magnitude=str(item.get("magnitude") or ""), structure=str(item.get("structure") or ""),
            space=str(item.get("space") or ""), field=str(item.get("field") or ""),
            says=str(item.get("is") or ""), more=tuple((pair[0], pair[1]) for pair in more),
            was=tuple(was))
        if not row.label:
            raise BaseError(f"{address}: a base datum has a label")
        kinds = [bool(row.rudiment), bool(row.structure), bool(row.space), bool(row.magnitude)]
        if sum(kinds) != 1:
            raise BaseError(f"{address}: a row is a rudiment, a structure, a space, or a "
                            "magnitude on a lower datum, and exactly one of them")
        if row.rudiment != (layer == 0) or (row.rudiment and row.on):
            raise BaseError(f"{address}: layer 0 holds the rudiments, and nothing else does")
        if row.more and not row.magnitude:
            raise BaseError(f"{address}: only a row of magnitudes holds a further pair")
        if row.more and _order(address)[1] != len(row.pairs):
            raise BaseError(f"{address}: a row of {len(row.pairs)} pairs sits in value group "
                            f"{len(row.pairs)}")
        below = row.space or row.on
        if not row.rudiment:
            for under in (below, *(pair[0] for pair in row.more)):
                if under not in seen or _order(under)[0] >= layer:
                    raise BaseError(f"{address}: {under!r} is not a row of a lower layer")
            if row.space and not seen[below].structure:
                raise BaseError(f"{address}: a space spans a structure, and {below} is not one")
        for kind, name in (("field", row.field), ("structure", row.structure)):
            if name and names.setdefault(f"{kind}:{name}", address) != address:
                raise BaseError(f"{address}: the {kind} {name!r} is named twice")
        for label in (row.label, *row.was):
            if names.setdefault(f"label:{label}", address) != address:
                raise BaseError(f"{address}: the label {label!r} is another datum's, now or "
                                "before, so an older anchor could not say which it holds")
        seen[address] = row
        rows.append(row)
    if not rows:
        raise BaseError("a base table holds rows")
    return Base(version=version, status=status, rows=tuple(rows), withdrawn=tuple(withdrawn))


@cache
def load_base() -> Base:
    """The table this package ships."""
    return read_base(json.loads(_FILE.read_text(encoding="utf-8")))


def anchor_rows(base: Base, trees: Mapping[str, Iterable[str]] | None = None) -> tuple[Any, ...]:
    """The rows of an anchor made from ``base``, each structure compiled for the node set
    ``trees`` gives it (none: empty). A tree the table has no slot for is refused."""
    from micyte.core.datum_documents import AuthoritativeDatumDocumentRow
    from micyte.core.datum_ops.samras_deps import build_magnitude_bitstream

    given = {str(name): {str(node) for node in nodes} for name, nodes in (trees or {}).items()}
    unknown = sorted(set(given) - set(base.structures))
    if unknown:
        raise BaseError(f"base {base.version} has no structure {unknown[0]!r}")
    out = []
    for row in base.rows:
        if row.rudiment:
            head = [row.address, "~", "0-0-0"]
        elif row.space:
            head = [row.address, "~", row.space]
        elif row.structure:
            head = [row.address, row.on, build_magnitude_bitstream(given.get(row.structure, set()))]
        else:
            head = [row.address, *(cell for pair in row.pairs for cell in pair)]
        out.append(AuthoritativeDatumDocumentRow(datum_address=row.address, raw=[head, [row.label]]))
    return tuple(out)


def _label_of(row: Any) -> str:
    raw = getattr(row, "raw", None)
    if isinstance(raw, (list, tuple)) and len(raw) > 1 and isinstance(raw[1], (list, tuple)) \
            and raw[1] and raw[1][0] is not None:
        return str(raw[1][0]).strip()
    return ""


def _placed(row: Any) -> tuple[int, ...]:
    """Where a row of an older anchor sits, for ordering: its address as numbers. Such an
    anchor is read as it is, so an address this module would not have written sorts
    somewhere and is never refused here."""
    return tuple(int(part) if part.isascii() and part.isdigit() else 0
                 for part in str(getattr(row, "datum_address", "")).split("-"))


def grounded(base: Base, rows: Iterable[Any],
             wanted: Mapping[str, str]) -> tuple[list[Any], tuple[str, ...]]:
    """``(rows, added)``: the rows of an anchor that was not made from ``base``, with what
    each field of ``wanted`` rides on there.

    ``wanted`` is ``{a field, as the base names it: the address this anchor's numbering
    keeps it at}``. An older anchor numbers its own rows, so nothing of it is found by an
    address: **every row is found by its label**. For each field, the chain the base types
    it by is walked from the rudiment up (a field rides on a magnitude, which rides on a
    magnitude, which rides on a rudiment), and at each step:

    - a row the anchor holds under the base's label, or under a label the base says the
      datum had before (``was``), is the anchor's own, and is left exactly as it is,
      whatever it rides on there;
    - a row it lacks is added at the next free address of the base row's family (its
      layer and group), riding on the anchor's own row for the datum below, with the
      base's magnitude and label.

    The field's own row is the exception, and has to be: a field's address is the marker
    every cell cites, so it goes where ``wanted`` says and nowhere else.

    Refused, by name (:class:`BaseError`), and nothing is returned: a field the base does
    not name; a rudiment the anchor lacks (there is nothing to count in, and a rudiment is
    never added); a label the anchor holds twice; the field's address held under another
    label; the field's label held at another address; and a field typed by a structure
    (a node of a tree), which is grounded where the tree is given and not here.

    ``added`` names what this call added (``"2-1-4 second-baciloid"``), in the order
    added. A second call returns the same rows and an empty tuple."""
    from micyte.core.datum_documents import AuthoritativeDatumDocumentRow

    held = list(rows)
    table = {row.address: row for row in base.rows}
    fields = {row.field: row for row in base.rows if row.field}
    added: list[str] = []

    def at(address: str) -> Any:
        return next((row for row in held
                     if str(getattr(row, "datum_address", "")) == address), None)

    def labelled(label: str, *before: str) -> Any:
        """The anchor's row under ``label``, or under a label the datum had ``before``."""
        found = [row for row in held if _label_of(row) in (label, *before)]
        if len(found) > 1:
            raise BaseError(f"this anchor holds {_label_of(found[0])!r} twice, at "
                            f"{found[0].datum_address} and {found[1].datum_address}"
                            if _label_of(found[0]) == _label_of(found[1]) else
                            f"this anchor holds {label!r} under two labels, "
                            f"{_label_of(found[0])!r} at {found[0].datum_address} and "
                            f"{_label_of(found[1])!r} at {found[1].datum_address}")
        return found[0] if found else None

    def add(address: str, pairs: Iterable[tuple[str, str]], label: str) -> None:
        key = _order(address)
        place = next((i for i, other in enumerate(held) if _placed(other) > key), len(held))
        held.insert(place, AuthoritativeDatumDocumentRow(
            datum_address=address,
            raw=[[address, *(cell for pair in pairs for cell in pair)], [label]]))
        added.append(f"{address} {label}")

    def riding(datum: BaseRow) -> str:
        """Where this anchor holds ``datum``, added with what it rides on if it lacks it."""
        if datum.structure or datum.space:
            raise BaseError(f"{datum.label} is a tree's: a field typed by one is grounded "
                            "where the tree is given")
        mine = labelled(datum.label, *datum.was)
        if mine is not None:
            return str(mine.datum_address)
        if datum.rudiment:
            raise BaseError(f"this anchor has no {datum.label} to count in")
        below = [(riding(table[on]), magnitude) for on, magnitude in datum.pairs]
        family = _order(datum.address)[:2]
        ordinal = max((placed[2] for placed in map(_placed, held)
                       if len(placed) == 3 and placed[:2] == family), default=0) + 1
        address = f"{family[0]}-{family[1]}-{ordinal}"
        add(address, below, datum.label)
        return address

    for name, address in wanted.items():
        field = fields.get(str(name))
        if field is None:
            raise BaseError(f"base {base.version} has no field {name!r}")
        _order(address)
        present = at(str(address))
        if present is not None:
            if _label_of(present) != field.label:
                raise BaseError(
                    f"{address} is where this anchor's numbering keeps {field.label}, and "
                    f"the anchor holds {_label_of(present) or 'an unlabelled row'} there")
            continue
        elsewhere = labelled(field.label)
        if elsewhere is not None:
            raise BaseError(
                f"this anchor holds {field.label} at {elsewhere.datum_address}, and its "
                f"numbering keeps the field at {address}")
        add(str(address), [(riding(table[field.on]), field.magnitude)], field.label)
    return held, tuple(added)


#: Where an anchor made from a base says which one (``micyte.engine.provision`` writes it).
MADE_FROM = "msl_base"


def said_base(document: Any) -> str:
    """The hash of the base an anchor says it was made from, or ``""`` when it says none."""
    said = (getattr(document, "document_metadata", None) or {}).get(MADE_FROM)
    return str(said.get("hash") or "") if isinstance(said, Mapping) else ""


def made_from(base: Base, document: Any) -> bool:
    """Whether ``document`` is an anchor made from ``base``.

    Two things, and both: it SAYS so (its metadata names this base's hash), and it HOLDS
    the base (every base datum at its address, as the table spells it; a structure's own
    contents are the tree's and are not compared). The first alone is a sentence somebody
    wrote. The second alone cannot tell this version from a later one that only adds rows.
    An anchor made from another draft says another hash and is not one of these, which is
    what keeps a reader from spelling its cells with this table's addresses."""
    if said_base(document) != version_hash(base):
        return False
    held: dict[str, Any] = {}
    for row in getattr(document, "rows", None) or ():
        held[str(getattr(row, "datum_address", ""))] = getattr(row, "raw", None)
    slots = set(base.structures.values())
    for row in anchor_rows(base):
        raw = held.get(row.datum_address)
        if not (isinstance(raw, (list, tuple)) and len(raw) == 2
                and isinstance(raw[0], (list, tuple)) and len(raw[0]) == len(row.raw[0])
                and isinstance(raw[1], (list, tuple))):
            return False
        compared = 2 if row.datum_address in slots else len(row.raw[0])
        if [str(cell) for cell in raw[0][:compared]] != [str(cell) for cell in row.raw[0][:compared]]:
            return False
        if [str(cell) for cell in raw[1]] != [str(cell) for cell in row.raw[1]]:
            return False
    return True


def version_hash(base: Base) -> str:
    """The hash of this library version: the MSS-DOC.v4 hash of the table's rows with every
    structure empty. It covers the rows and nothing else (no instance, no sandbox, no filing
    metadata), so it is the same wherever the package is installed and whichever identity
    policy a store is keyed under. A cite's check is its first 32 bits
    (``micyte.core.mpi.check_of``)."""
    from micyte.core.mss.transport import encode_rows

    return str(encode_rows((row.datum_address, row.raw) for row in anchor_rows(base)).hash)
