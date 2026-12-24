"""A field that holds yes or no: a babelette on the anchor's two-symbol radix.

The anchor's Boolean parent (``nominal-bacillete-2``, :data:`.artifact.BOOLEAN_PARENT_LABEL`)
is a nominal radix of two symbols. A babelette backed by it types a field whose value is one
of them, ``1`` or ``0``::

    3-1-N   [3-1-N, <Boolean parent>, 0]   <field>-babelette

**Which fields are Booleans is read off the anchor.** :func:`boolean_fields` names every
field the anchor backs with its Boolean parent. A surface that offers a switch per yes/no
field, or shows one per field that is on, asks this and keeps no list of its own, so a field
grounded tomorrow is offered and shown without a change to either.

**Grounded where the field registry puts it.** :func:`grounded_boolean_rows` adds the
babelettes an anchor lacks for the fields it is given: each at the address the anchor's
namespace gives the field (a field's address IS its marker), backed by the Boolean parent
found by its LABEL — it sits at ``1-1-7`` in a registrar anchor, ``1-1-3`` in the glyph
library's and elsewhere in others. An address already held under another label is refused,
never relabelled. Idempotent: a second call adds nothing.

**On is ``1``.** :func:`is_on` reads a cell: ``1`` is on, and ``0``, an absent cell or
anything else is off. A writer that leaves an off field out says only what is claimed.

Pure: takes an anchor document the caller already holds, and touches no store.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from . import field_registry as fr
from .artifact import BOOLEAN_PARENT_LABEL, boolean_parent_of

#: The two values. A writer writes :data:`ON`; :data:`OFF` is what an off field means.
ON = "1"
OFF = "0"
BABELETTE_SUFFIX = "-babelette"


def _head(row: Any) -> list[Any]:
    raw = getattr(row, "raw", None)
    return list(raw[0]) if isinstance(raw, list) and raw and isinstance(raw[0], list) else []


def _label(row: Any) -> str:
    raw = getattr(row, "raw", None)
    return (str(raw[1][0]) if isinstance(raw, list) and len(raw) > 1
            and isinstance(raw[1], list) and raw[1] else "")


def _key(address: str) -> tuple[int, ...]:
    return tuple(int(seg) if seg.isdigit() else 0 for seg in str(address).split("-"))


def boolean_fields(anchor: Any, *, namespace: str) -> tuple[str, ...]:
    """Every field ``anchor`` types by its Boolean parent, in address order.

    A field is named by the registry (``field_registry.field_at``), so a babelette at an
    address the namespace does not name is not a field and is left out. Empty for an anchor
    with no Boolean parent."""
    parent = boolean_parent_of(anchor)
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


def grounded_boolean_rows(anchor: Any, *, namespace: str,
                          fields: Iterable[str]) -> tuple[list[Any], tuple[str, ...]]:
    """``(rows, added)``: the anchor's rows with a yes/no babelette for each of ``fields``.

    ``added`` names what this call added (``"3-1-48 residential-babelette"``), so a second
    call returns the same rows and an empty tuple. Raises ``ValueError`` naming the problem
    when the anchor has no Boolean parent, the namespace gives a field no address, or the
    address is held by a row with another label or another backing."""
    from micyte.core.datum_documents import AuthoritativeDatumDocumentRow

    rows = list(getattr(anchor, "rows", ()) or ())
    parent = boolean_parent_of(anchor)
    if not parent:
        raise ValueError(f"the anchor has no Boolean parent ({BOOLEAN_PARENT_LABEL!r}) to "
                         "type a yes/no field by")
    added: list[str] = []
    for name in fields:
        try:
            # Defined first, reservation second (`markers_for`): a yes/no field is RESERVED
            # in every namespace, and grounding it here is the reservation arriving.
            address = fr.markers_in(namespace, [name])[name].split(".", 1)[1]
        except KeyError:
            raise ValueError(f"the {namespace} namespace gives {name!r} no address") from None
        label = name + BABELETTE_SUFFIX
        held = next((row for row in rows if str(getattr(row, "datum_address", "")) == address),
                    None)
        if held is not None:
            head = _head(held)
            if _label(held) != label or len(head) < 2 or str(head[1]) != parent:
                raise ValueError(
                    f"{address} is where the {namespace} namespace keeps {label}, and this "
                    f"anchor holds {_label(held) or 'an unlabelled row'} there")
            continue
        row = AuthoritativeDatumDocumentRow(datum_address=address,
                                            raw=[[address, parent, "0"], [label]])
        at = next((i for i, other in enumerate(rows)
                   if _key(str(getattr(other, "datum_address", ""))) > _key(address)), len(rows))
        rows.insert(at, row)
        added.append(f"{address} {label}")
    return rows, tuple(added)


def is_on(value: Any) -> bool:
    """Is a yes/no cell on? Only ``1`` is."""
    return str(value if value is not None else "").strip() == ON


__all__ = [
    "BABELETTE_SUFFIX",
    "OFF",
    "ON",
    "boolean_fields",
    "grounded_boolean_rows",
    "is_on",
]
