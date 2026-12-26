"""A datum's kind, read from what it refers down to (draft 0, 2026-12-24).

A datum is nothing but what it references and a magnitude beside each reference
(``docs/contracts/mss_binary_sequence/anthology-notes.txt``). A unit is a rudiment and a
magnitude; a quantity is a unit and a magnitude; a field is a quantity left open; a record
is values, each beside the field it is a value of. So what a value IS can be read by walking
down from it, with no name consulted and no table of fields asked:

    kind_of(address, rows)      the walk: every reference followed to a rudiment
    signature(kind)             one hash for "this kind of datum": the chain and every
                                magnitude below the datum, never the datum's own values,
                                never an address, never a label
    form(kind)                  one hash for its dimensional form: the chain with every
                                magnitude left out
    rudiments(kind)             the rudiments it comes down to, in the order it names them

Until this module the engine told a datum's family from its label (``"title-babelette" in
label``) or from a table keyed by a namespace and a field name, and the one key derived from
the chain, the hyphae value, names THIS datum (it folds in the leaf magnitudes) and not this
kind of datum. Nothing could ask "is this a moment", "is this a length", "is this countable".

**What is read, and what is not.** A rudiment is known by its place: ``0-0-k`` is the k-th
of layer 0, in every anthology (measured 2026-12-24: all 52 anchors of the live store number
them alike). :data:`RUDIMENTS` says what the first eight are; it is the one table here, it
is the standard's layer 0, and ``test_a_kind_is_read_from_the_chain`` holds it to the base.
Labels are never read. Addresses are followed and then dropped, so two anchors that number
the same field differently give it the same signature.

**Whose magnitude is whose.** A magnitude sits beside a reference, and it belongs to the
datum whose row holds it. The kind of a datum leaves out that datum's own magnitudes (a
record's values, a unit's size) and keeps every magnitude beneath it, which is what makes a
byte a byte. A row of references alone states no magnitude, so it adds none: it groups, and
its kind is the kinds of what it groups, each once. A table of three records and a table of
three hundred are one kind of table; the ids of one sandbox's tree and of another's are one
kind of id, however far either tree has grown.

**A magnitude on a position is a frame.** A unit rides an incremental unit (a second, a
byte). What rides an ordinal position says WHERE positions are counted from, such as an
epoch. Two epochs are two frames of one form, so :func:`form` calls positions in them the
same kind of thing and :func:`signature` does not.

**Nothing is guessed.** A reference that leads nowhere in the rows it was handed is
:class:`Unresolved`, kept in the kind and visible in both hashes; it is never read as a
rudiment and never raises.

Pure: the standard library only. It reads rows and writes nothing.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

#: The marker a document's row carries in front of an address in its sandbox's anchor.
ANCHOR_MARKER = "rf."
#: What a row of references alone carries where a row of pairs carries its first reference.
REFERENCES_ONLY = "~"
#: What a rudiment's own row points at: nothing.
NOTHING = "0-0-0"

POSITION = "position"
UNIT = "unit"

#: Layer 0 of the standard, by place: four dimensions, each as an ordinal position and as an
#: incremental unit (the owner's ``top tiu sop siu nop niu mop miu``). A rudiment past the
#: eighth is a unit of its own with no dimension among these four.
RUDIMENTS: Mapping[int, tuple[str, str]] = {
    1: ("time", POSITION), 2: ("time", UNIT),
    3: ("space", POSITION), 4: ("space", UNIT),
    5: ("nominal", POSITION), 6: ("nominal", UNIT),
    7: ("mass", POSITION), 8: ("mass", UNIT),
}

#: What the rudiments past the eighth are called when a kind is written for a person: the
#: owner's ``gold photon json``, the base's ``octet``, and ``hydrogen``, which stands for
#: matter that vibrates as the photon stands for light. Each is a thing that carries a
#: quantity the four dimensions do not name. A name here is never hashed: a rudiment is its
#: place, and one past the thirteenth is written ``rudiment-k``.
CARRIERS: Mapping[int, str] = {9: "gold", 10: "photon", 11: "json", 12: "octet", 13: "hydrogen"}


@dataclass(frozen=True)
class Rudiment:
    """The k-th datum of layer 0: where every chain ends."""

    ordinal: int

    @property
    def dimension(self) -> str:
        """``time``, ``space``, ``nominal``, ``mass``, or ``""`` for a unit of its own."""
        return RUDIMENTS.get(self.ordinal, ("", UNIT))[0]

    @property
    def aspect(self) -> str:
        """``position`` or ``unit``."""
        return RUDIMENTS.get(self.ordinal, ("", UNIT))[1]

    @property
    def carrier(self) -> str:
        """``gold``, ``photon``, ``json``, ``octet``, ``hydrogen``, or ``""``."""
        return CARRIERS.get(self.ordinal, "")


@dataclass(frozen=True)
class Unresolved:
    """A reference the rows handed in do not answer. ``why`` is a sentence."""

    token: str
    why: str


@dataclass(frozen=True)
class Strand:
    """One reference of a datum and the magnitude beside it. ``magnitude`` is ``None`` where
    the row holds references alone."""

    on: Kind
    magnitude: str | None


@dataclass(frozen=True)
class Datum:
    """A datum above layer 0: its strands, in the order its row names them."""

    strands: tuple[Strand, ...]


Kind = Rudiment | Unresolved | Datum


def _address(token: Any) -> tuple[int, int, int] | None:
    parts = token.split("-") if isinstance(token, str) else []
    if len(parts) != 3 or not all(p.isascii() and p.isdigit() for p in parts):
        return None
    return int(parts[0]), int(parts[1]), int(parts[2])


def _head(row: Any) -> list[Any]:
    raw = getattr(row, "raw", row)
    if isinstance(raw, Mapping):
        raw = raw.get("raw")
    if isinstance(raw, (list, tuple)) and raw and isinstance(raw[0], (list, tuple)):
        return list(raw[0])
    return []


def _indexed(rows: Iterable[Any] | Mapping[str, Any] | None) -> dict[str, list[Any]]:
    if rows is None:
        return {}
    if isinstance(rows, Mapping):
        return {str(address): _head(row) for address, row in rows.items()}
    out: dict[str, list[Any]] = {}
    for row in rows:
        head = _head(row)
        address = getattr(row, "datum_address", None)
        if address is None and isinstance(row, Mapping):
            address = row.get("datum_address")
        if address is None and head:
            address = head[0]
        if address is not None:
            out[str(address)] = head
    return out


def _pairs(head: list[Any]) -> list[tuple[str, str | None]]:
    """``(reference, magnitude)`` for each strand of a row's head."""
    body = [("" if token is None else str(token)) for token in head[1:]]
    if body and body[0] == REFERENCES_ONLY:
        return [(token, None) for token in body[1:]]
    return [(body[i], body[i + 1] if i + 1 < len(body) else None) for i in range(0, len(body), 2)]


def kind_of(address: str, rows: Iterable[Any] | Mapping[str, Any], *,
            anchor: Iterable[Any] | Mapping[str, Any] | None = None) -> Kind:
    """The kind of the datum at ``address`` among ``rows``.

    ``rows`` is one document: row objects (``datum_address``, ``raw``), stored row
    dictionaries, or a mapping of address to either. A reference written as a plain address
    is followed in the document it is written in. One written ``rf.<address>`` is followed in
    ``anchor``, the sandbox's anchor; with no anchor handed in it is followed in ``rows``,
    which is right for an anchor read by itself and for a closure already made one anthology.
    """
    own, base = _indexed(rows), _indexed(anchor)
    if anchor is None:
        base = own
    memo: dict[tuple[bool, str], Kind] = {}
    walking: set[tuple[bool, str]] = set()

    def walk(token: str, in_anchor: bool) -> Kind:
        text = str(token)
        if text.startswith(ANCHOR_MARKER):
            text, in_anchor = text[len(ANCHOR_MARKER):], True
        parsed = _address(text)
        if parsed is None:
            return Unresolved(str(token), "it is not an address")
        if parsed[0] == 0:
            if parsed[1] != 0 or parsed[2] < 1:
                return Unresolved(str(token), "layer 0 holds rudiments, numbered from one")
            return Rudiment(parsed[2])
        key = (in_anchor, text)
        if key in memo:
            return memo[key]
        if key in walking:
            return Unresolved(str(token), "it refers back to itself")
        head = (base if in_anchor else own).get(text)
        if head is None:
            return Unresolved(str(token), "no row is at that address in the rows handed in")
        walking.add(key)
        strands = []
        for reference, magnitude in _pairs(head):
            if reference == NOTHING:
                continue
            strands.append(Strand(walk(reference, in_anchor), magnitude))
        walking.discard(key)
        memo[key] = Datum(tuple(strands))
        return memo[key]

    return walk(address, False)


def _said(kind: Kind, *, own: bool, magnitudes: bool) -> Any:
    if isinstance(kind, Rudiment):
        return ["r", kind.ordinal]
    if isinstance(kind, Unresolved):
        return ["?"]
    strands: list[list[Any]] = []
    for strand in kind.strands:
        if strand.magnitude is None:
            # References alone: the kind of what is grouped, each kind once.
            grouped = [_said(strand.on, own=True, magnitudes=magnitudes)]
            if grouped not in strands:
                strands.append(grouped)
            continue
        below = _said(strand.on, own=False, magnitudes=magnitudes)
        strands.append([below, None if own or not magnitudes else strand.magnitude])
    return ["d", strands]


def _hash(said: Any) -> str:
    text = json.dumps(said, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(text.encode("ascii")).hexdigest()


def signature(kind: Kind) -> str:
    """One hash for this KIND of datum: what it refers down to and every magnitude on the
    way, without its own magnitudes. Two values of one field share it; so do two records of
    the same fields, two tables of such records whatever each holds, and two anchors that
    number that field differently."""
    return _hash(_said(kind, own=True, magnitudes=True))


def form(kind: Kind) -> str:
    """One hash for the datum's dimensional form: the chain alone, every magnitude left out.
    A count of seconds and a count of hours share it; ids in two trees share it."""
    return _hash(_said(kind, own=True, magnitudes=False))


def rudiments(kind: Kind) -> tuple[Rudiment, ...]:
    """The rudiments the datum comes down to, in the order its strands name them, each once."""
    seen: list[Rudiment] = []

    def gather(node: Kind) -> None:
        if isinstance(node, Rudiment):
            if node not in seen:
                seen.append(node)
        elif isinstance(node, Datum):
            for strand in node.strands:
                gather(strand.on)

    gather(kind)
    return tuple(seen)


def unresolved(kind: Kind) -> tuple[Unresolved, ...]:
    """Every reference in the kind that led nowhere. Empty for a datum read whole."""
    found: list[Unresolved] = []

    def gather(node: Kind) -> None:
        if isinstance(node, Unresolved):
            found.append(node)
        elif isinstance(node, Datum):
            for strand in node.strands:
                gather(strand.on)

    gather(kind)
    return tuple(found)


def written(kind: Kind) -> str:
    """The kind as one line a person can read, for a vector or a refusal: each strand as
    what it rides, then ``*`` and its magnitude; ``_`` where the magnitude is the datum's own
    to hold; ``{…}`` for what a row of references alone groups, each kind once. A rudiment is
    its dimension and aspect, the carrier it is, or ``rudiment-k``. It says what
    :func:`signature` hashes."""

    def say(node: Kind, own: bool) -> str:
        if isinstance(node, Rudiment):
            if node.dimension:
                return f"{node.dimension}-{node.aspect}"
            return node.carrier or f"rudiment-{node.ordinal}"
        if isinstance(node, Unresolved):
            return "?"
        parts: list[str] = []
        for strand in node.strands:
            if strand.magnitude is None:
                grouped = "{" + say(strand.on, True) + "}"
                if grouped not in parts:
                    parts.append(grouped)
            else:
                parts.append(f"{say(strand.on, False)} * {'_' if own else strand.magnitude}")
        return "(" + ", ".join(parts) + ")"

    return say(kind, True)


__all__ = ["ANCHOR_MARKER", "CARRIERS", "POSITION", "RUDIMENTS", "UNIT", "Datum", "Kind", "Rudiment",
           "Strand", "Unresolved", "form", "kind_of", "rudiments", "signature", "unresolved",
           "written"]
