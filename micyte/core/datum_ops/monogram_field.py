"""A field that holds a monogram: up to three ASCII characters, a babelette on ``niu-baciloid-256-3``.

The operator, 2026-11-30: a monogram is "a new datum type of an existing datum type family
... 3 ASCII fields (like the name datum being 16 ... and title being 64)". The family is the
nominal radix read as characters, and the anchor says so in three rows, each found by its
LABEL, never by its address::

    1-1-N   [1-1-N, 0-0-6, 256]   nominal-bacillete-256   the nominal radix (every anchor)
    2-1-M   [2-1-M, 1-1-N, 3]     niu-baciloid-256-3      three characters of it
    3-1-K   [3-1-K, 2-1-M, 0]     monogram-babelette      the field typed by them

A colour (`color_field`) is three digits of the same radix read as one magnitude; a monogram
reads them as three characters. The baciloid's label is what tells a reader which, so each
has its own row and neither borrows the other's.

**A value is the 24 binary digits**, eight a character, zero-padded on the right, the way a
title holds its label bits (`labels.encode_label_bits`). :func:`text_of` reads one, and
:func:`bits_of` writes one from what a person types. Nothing else is a monogram: a cell
holding anything else reads as none, never as a guess.

**Where a name has no monogram**, :func:`initials` draws one from it, and the caller says
the monogram was drawn rather than chosen.

Pure: takes an anchor document the caller already holds, and touches no store.
"""

from __future__ import annotations

from typing import Any

from . import field_registry as fr
from .color_field import NOMINAL_RADIX_LABEL, _address_of, _head, _key, _label

FIELD = "monogram"
PARENT_LABEL = "niu-baciloid-256-3"
LABEL = FIELD + "-babelette"
WIDTH = 3
BITS = 8 * WIDTH


def text_of(value: Any) -> str:
    """A stored monogram as its characters, or ``""`` when the cell holds none: anything
    but exactly :data:`BITS` binary digits whose characters are printable ASCII."""
    text = "" if value is None else str(value).strip()
    if len(text) != BITS or text.strip("01"):
        return ""
    chars = []
    for index in range(0, BITS, 8):
        code = int(text[index:index + 8], 2)
        if code == 0:
            break
        if not 33 <= code <= 126:
            return ""
        chars.append(chr(code))
    return "".join(chars)


def bits_of(value: Any) -> tuple[str, str]:
    """``(bits, refusal)``: a typed monogram as the cell a row holds. One to three printable
    ASCII characters with no space, kept as typed (a monogram's case is the brand's).
    Empty is ``("", "")``, which clears it."""
    text = "" if value is None else str(value).strip()
    if not text:
        return "", ""
    if len(text) > WIDTH:
        return "", f"a monogram is at most {WIDTH} characters, and {text!r} is {len(text)}"
    if any(not 33 <= ord(ch) <= 126 for ch in text):
        return "", "a monogram is letters, digits and marks from plain ASCII, with no space"
    body = format(int.from_bytes(text.encode("ascii"), "big"), f"0{8 * len(text)}b")
    return body.ljust(BITS, "0"), ""


def initials(title: Any) -> str:
    """What a name is drawn as when it has no monogram: the first letter of each of its
    first three words, upper case ("Fruitful Network Development" -> ``FND``). Only a word
    that starts with a letter counts, so an instance named by its msn has no initials
    (``""``) rather than three digits of an address; a name of one word gives one letter."""
    words = str(title or "").replace("-", " ").replace("_", " ").split()
    picked = [w[0] for w in words if w[:1].isascii() and w[:1].isalpha()]
    return "".join(picked[:WIDTH]).upper()


def monogram_parent_of(anchor: Any) -> str:
    """The anchor address of ``niu-baciloid-256-3``, or ``""`` when the anchor has none."""
    return _address_of(anchor, PARENT_LABEL)


def grounded(anchor: Any, *, namespace: str) -> bool:
    """Whether ``anchor`` types the monogram field: a babelette at the namespace's address,
    on ``niu-baciloid-256-3``. A door asks before it writes one, so no cell is written that
    its anchor cannot read."""
    parent = monogram_parent_of(anchor)
    try:
        address = fr.markers_in(namespace, [FIELD])[FIELD].split(".", 1)[1]
    except KeyError:
        return False
    return bool(parent) and any(
        str(getattr(row, "datum_address", "")) == address and _label(row) == LABEL
        and len(_head(row)) > 1 and str(_head(row)[1]) == parent
        for row in getattr(anchor, "rows", ()) or ())


def grounded_monogram_rows(anchor: Any, *, namespace: str) -> tuple[list[Any], tuple[str, ...]]:
    """``(rows, added)``: the anchor's rows with ``niu-baciloid-256-3`` and the monogram's
    babelette. ``added`` names what this call added, so a second call returns the same rows
    and an empty tuple. Raises ``ValueError`` naming the problem when the anchor has no
    nominal radix, the namespace gives the field no address, or the address is held by
    another row: an address is refused, never relabelled."""
    from micyte.core.datum_documents import AuthoritativeDatumDocumentRow

    rows = list(getattr(anchor, "rows", ()) or ())
    added: list[str] = []

    def insert(address: str, head_rest: list[str], label: str) -> None:
        row = AuthoritativeDatumDocumentRow(datum_address=address,
                                            raw=[[address, *head_rest], [label]])
        at = next((i for i, other in enumerate(rows)
                   if _key(str(getattr(other, "datum_address", ""))) > _key(address)), len(rows))
        rows.insert(at, row)
        added.append(f"{address} {label}")

    parent = monogram_parent_of(anchor)
    if not parent:
        radix = _address_of(anchor, NOMINAL_RADIX_LABEL)
        if not radix:
            raise ValueError(f"the anchor has no nominal radix ({NOMINAL_RADIX_LABEL!r}) "
                             "to draw a monogram's three characters from")
        held = {str(getattr(row, "datum_address", "")) for row in rows}
        parent = next(f"2-1-{n}" for n in range(1, len(rows) + 2) if f"2-1-{n}" not in held)
        insert(parent, [radix, str(WIDTH)], PARENT_LABEL)
    try:
        address = fr.markers_in(namespace, [FIELD])[FIELD].split(".", 1)[1]
    except KeyError:
        raise ValueError(f"the {namespace} namespace gives {FIELD!r} no address") from None
    held_row = next((row for row in rows
                     if str(getattr(row, "datum_address", "")) == address), None)
    if held_row is not None:
        head = _head(held_row)
        if _label(held_row) != LABEL or len(head) < 2 or str(head[1]) != parent:
            raise ValueError(
                f"{address} is where the {namespace} namespace keeps {LABEL}, and this "
                f"anchor holds {_label(held_row) or 'an unlabelled row'} there")
    else:
        insert(address, [parent, "0"], LABEL)
    return rows, tuple(added)
