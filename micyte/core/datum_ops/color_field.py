"""A field that holds a colour: a babelette on the anchor's three-digit nominal baciloid.

A colour is three base-256 digits, red, green and blue: a single field of 16,777,216
values, any one of which takes 24 bits to write. The anchor says so in three rows, each
found by its LABEL, never by its address::

    1-1-N   [1-1-N, 0-0-6, 256]   nominal-bacillete-256   the nominal radix (every anchor)
    2-1-M   [2-1-M, 1-1-N, 3]     nominal-256-3           three digits of it
    3-1-K   [3-1-K, 2-1-M, 0]     <field>-babelette       a field typed by them

The baciloid's ``3`` is how many fields the value has, and the babelette's ``0`` is the empty
value every babelette is written with. That is the ``nominal-256-17`` pattern the phone
already uses (``nominal-babelette``), with three digits in place of seventeen.

**A value is the 24 binary digits**, red first, the magnitude's own form, the way a title
holds its label bits. :func:`hex_of` reads one as ``#rrggbb``, and :func:`bits_of` writes one
from what a person types (``#rrggbb``, ``rrggbb`` or the short ``#rgb``). Nothing else is a
colour. A cell holding anything else reads as no colour, never as a guess.

**Which fields are colours is read off the anchor** (:func:`color_fields`), as
`boolean_field` reads which fields are yes/no. A surface that draws a swatch per colour
field asks this and keeps no list of its own.

**Grounded where the field registry puts it** (:func:`grounded_color_rows`). The baciloid is
written where the anchor lacks one, at the first free ``2-1-*`` address, and found by its
label ever after. Then each field's babelette is written at the field's own address. An
address held under another label is refused, never relabelled. A second call adds nothing.

Pure: takes an anchor document the caller already holds, and touches no store.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

from . import field_registry as fr

#: The radix the digits are drawn from, and the baciloid of three of them.
NOMINAL_RADIX_LABEL = "nominal-bacillete-256"
COLOR_PARENT_LABEL = "nominal-256-3"
DIGITS = 3
BITS = 8 * DIGITS
VALUES = 256 ** DIGITS
BABELETTE_SUFFIX = "-babelette"

_HEX = re.compile(r"#?([0-9a-fA-F]{3}|[0-9a-fA-F]{6})")


def _head(row: Any) -> list[Any]:
    raw = getattr(row, "raw", None)
    return list(raw[0]) if isinstance(raw, list) and raw and isinstance(raw[0], list) else []


def _label(row: Any) -> str:
    raw = getattr(row, "raw", None)
    return (str(raw[1][0]) if isinstance(raw, list) and len(raw) > 1
            and isinstance(raw[1], list) and raw[1] else "")


def _key(address: str) -> tuple[int, ...]:
    return tuple(int(seg) if seg.isdigit() else 0 for seg in str(address).split("-"))


def _address_of(anchor: Any, label: str) -> str:
    for row in getattr(anchor, "rows", ()) or ():
        if _label(row) == label:
            return str(getattr(row, "datum_address", ""))
    return ""


def color_parent_of(anchor: Any) -> str:
    """The anchor address of ``nominal-256-3``, or ``""`` when the anchor has none."""
    return _address_of(anchor, COLOR_PARENT_LABEL)


def color_fields(anchor: Any, *, namespace: str) -> tuple[str, ...]:
    """Every field ``anchor`` types by ``nominal-256-3``, in address order.

    A field is named by the registry (``field_registry.field_at``), so a babelette at an
    address the namespace does not name is not a field and is left out."""
    parent = color_parent_of(anchor)
    if not parent:
        return ()
    found = []
    for row in getattr(anchor, "rows", ()) or ():
        head = _head(row)
        if len(head) < 2 or str(head[1]) != parent:
            continue
        name = fr.field_at_in(namespace, str(head[0]))
        if name:
            found.append((_key(str(head[0])), name))
    return tuple(name for _key_, name in sorted(found))


def grounded_color_rows(anchor: Any, *, namespace: str,
                        fields: Iterable[str]) -> tuple[list[Any], tuple[str, ...]]:
    """``(rows, added)``: the anchor's rows with ``nominal-256-3`` and a colour babelette for
    each of ``fields``.

    ``added`` names what this call added (``"2-1-4 nominal-256-3"``, ``"3-1-63
    brand_color-babelette"``), so a second call returns the same rows and an empty tuple.
    Raises ``ValueError`` naming the problem when the anchor has no nominal radix, the
    namespace gives a field no address, or an address is held by another row."""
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

    parent = color_parent_of(anchor)
    if not parent:
        radix = _address_of(anchor, NOMINAL_RADIX_LABEL)
        if not radix:
            raise ValueError(f"the anchor has no nominal radix ({NOMINAL_RADIX_LABEL!r}) "
                             "to draw a colour's three digits from")
        held = {str(getattr(row, "datum_address", "")) for row in rows}
        parent = next(f"2-1-{n}" for n in range(1, len(rows) + 2) if f"2-1-{n}" not in held)
        insert(parent, [radix, str(DIGITS)], COLOR_PARENT_LABEL)
    for name in fields:
        try:
            # Defined first, reservation second (`markers_for`), as a yes/no field is.
            address = fr.markers_in(namespace, [name])[name].split(".", 1)[1]
        except KeyError:
            raise ValueError(f"the {namespace} namespace gives {name!r} no address") from None
        label = name + BABELETTE_SUFFIX
        held_row = next((row for row in rows
                         if str(getattr(row, "datum_address", "")) == address), None)
        if held_row is not None:
            head = _head(held_row)
            if _label(held_row) != label or len(head) < 2 or str(head[1]) != parent:
                raise ValueError(
                    f"{address} is where the {namespace} namespace keeps {label}, and this "
                    f"anchor holds {_label(held_row) or 'an unlabelled row'} there")
            continue
        insert(address, [parent, "0"], label)
    return rows, tuple(added)


def hex_of(value: Any) -> str:
    """A stored colour as ``#rrggbb``, or ``""`` when the cell holds no colour: anything but
    exactly :data:`BITS` binary digits."""
    text = "" if value is None else str(value).strip()
    if len(text) != BITS or text.strip("01"):
        return ""
    return f"#{int(text, 2):06x}"


def bits_of(value: Any) -> tuple[str, str]:
    """``(bits, error)``: a typed colour as the 24 binary digits a cell holds.

    ``#rrggbb``, ``rrggbb`` and the short ``#rgb`` are colours, in either case;
    ``("", "")`` for an empty value, which an optional field takes as "none given"."""
    text = "" if value is None else str(value).strip()
    if not text:
        return "", ""
    match = _HEX.fullmatch(text)
    if not match:
        return "", f"{text!r} is not a colour: write it as #rrggbb"
    digits = match.group(1)
    if len(digits) == 3:
        digits = "".join(c * 2 for c in digits)
    return f"{int(digits, 16):0{BITS}b}", ""


__all__ = [
    "BABELETTE_SUFFIX",
    "BITS",
    "COLOR_PARENT_LABEL",
    "DIGITS",
    "NOMINAL_RADIX_LABEL",
    "VALUES",
    "bits_of",
    "color_fields",
    "color_parent_of",
    "grounded_color_rows",
    "hex_of",
]
