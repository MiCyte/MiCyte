"""A field that holds a bio: lines of text, each typed as a title is.

What a profile says about who it is, in its own words. The operator (2026-12-02) took the
note's shape for it rather than a new length: a bio is lines of at most 64 characters, as a
note's are, and at most 2,048 characters in all, as a message is. Each line is a title's
worth of label bits (`labels.encode_label_bits`), so a reader decodes a bio line the way it
decodes a title, and the alphabet is a note's (printable ASCII and the line break,
`micyte.tools.note_books.unstorable`), named back to a writer rather than mangled.

**Typed per anchor, like the monogram** (`monogram_field`). The field is a babelette at the
namespace's ``bio`` address whose parent is the row the namespace's TITLE babelette names, so
a bio is typed exactly as a title and borrows no address of its own for the type::

    3-1-<title>  [3-1-<title>, 2-1-T, 0]  ...title-babelette   (held: every anchor)
    3-1-<bio>    [3-1-<bio>,   2-1-T, 0]  bio-babelette          (added here)

A door asks :func:`grounded` before it writes one, so no cell is written that its anchor
cannot read.

Pure: takes an anchor document the caller already holds, and touches no store.
"""

from __future__ import annotations

from typing import Any

from . import field_registry as fr
from .color_field import _head, _key, _label
from .labels import TITLE_BITS

FIELD = "bio"
LABEL = FIELD + "-babelette"
#: A bio's budget, in characters (one byte each in its alphabet): a message's.
BUDGET = 2048
#: The characters a line holds: a title's.
LINE_CHARS = TITLE_BITS // 8


def _address_in(namespace: str, field: str) -> str:
    try:
        return fr.markers_in(namespace, [field])[field].split(".", 1)[1]
    except KeyError:
        return ""


def _row_at(anchor: Any, address: str) -> Any:
    return next((row for row in getattr(anchor, "rows", ()) or ()
                 if str(getattr(row, "datum_address", "")) == address), None)


def title_parent_of(anchor: Any, *, namespace: str) -> str:
    """The row the namespace's title babelette is typed by, or ``""``."""
    row = _row_at(anchor, _address_in(namespace, "title"))
    head = _head(row) if row is not None else []
    return str(head[1]) if len(head) > 1 else ""


def grounded(anchor: Any, *, namespace: str) -> bool:
    """Whether ``anchor`` types the bio field: a babelette at the namespace's address, typed
    as the namespace's title is."""
    parent = title_parent_of(anchor, namespace=namespace)
    row = _row_at(anchor, _address_in(namespace, FIELD))
    head = _head(row) if row is not None else []
    return bool(parent) and row is not None and _label(row) == LABEL and \
        len(head) > 1 and str(head[1]) == parent


def grounded_bio_rows(anchor: Any, *, namespace: str) -> tuple[list[Any], tuple[str, ...]]:
    """``(rows, added)``: the anchor's rows with the bio's babelette. ``added`` names what
    this call added, so a second call returns the same rows and an empty tuple. Raises
    ``ValueError`` naming the problem when the anchor types no title, the namespace gives the
    field no address, or the address is held by another row: an address is refused, never
    relabelled."""
    from micyte.core.datum_documents import AuthoritativeDatumDocumentRow

    rows = list(getattr(anchor, "rows", ()) or ())
    parent = title_parent_of(anchor, namespace=namespace)
    if not parent:
        raise ValueError(f"the anchor types no title in the {namespace} namespace for a bio "
                         "to be typed as")
    address = _address_in(namespace, FIELD)
    if not address:
        raise ValueError(f"the {namespace} namespace gives {FIELD!r} no address")
    held = _row_at(anchor, address)
    if held is not None:
        head = _head(held)
        if _label(held) != LABEL or len(head) < 2 or str(head[1]) != parent:
            raise ValueError(f"{address} is where the {namespace} namespace keeps {LABEL}, "
                             f"and this anchor holds {_label(held) or 'an unlabelled row'} there")
        return rows, ()
    row = AuthoritativeDatumDocumentRow(datum_address=address,
                                        raw=[[address, parent, "0"], [LABEL]])
    at = next((i for i, other in enumerate(rows)
               if _key(str(getattr(other, "datum_address", ""))) > _key(address)), len(rows))
    rows.insert(at, row)
    return rows, (f"{address} {LABEL}",)


def text_of(cells: Any) -> str:
    """A stored bio as its text: each cell decoded as a title line, the lines joined by the
    line break. A cell that is not a title's worth of binary digits reads as an empty line,
    never as a guess."""
    from .datum_resolve import decode_label

    lines = []
    for cell in cells or ():
        value = "" if cell is None else str(cell).strip()
        lines.append(decode_label(value).rstrip() if len(value) == TITLE_BITS
                     and not value.strip("01") else "")
    while lines and not lines[-1]:
        lines.pop()
    return "\n".join(lines)


__all__ = ["BUDGET", "FIELD", "LABEL", "LINE_CHARS", "grounded", "grounded_bio_rows",
           "text_of", "title_parent_of"]
