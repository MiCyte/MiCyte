"""A stored row and a datum of a call are the same datum.

A datum document keeps each datum as a row, ``[[address, token, …], [title]]``
(``micyte.core.mss.document_adapter`` is the grammar). A call names the same thing as a
:class:`~micyte.core.mpi.call.Datum`. This module reads each as the other, exactly:

    tuple-bearing   [address, "rf.<reference>", value, …]     value: an integer, text, a boolean
    refs-only       [address, "~", reference, …]

``datum_of(raw_of(address, datum)) == datum`` for every datum a call can carry.

A row that a call cannot say is refused (:class:`NotSayable`), never read as something
close to it: an edit names a tuple by its index, so a reader that dropped one tuple would
aim every later index at the wrong value.

Pure.
"""

from __future__ import annotations

from typing import Any

from .call import Datum, format_address, parse_address
from .paths import MpiFormatError

#: How a row writes a reference to a field. A refs-only row writes the bare address.
MARKER = "rf."
REFS_ONLY = "~"


class NotSayable(MpiFormatError):
    """A stored row that is not a datum a call can carry."""


def _reference(token: Any, layer: int) -> str | None:
    """The address a row's reference token names, or ``None`` when it names no lower
    datum (a rudiment's row points at ``0-0-0``, which is nothing)."""
    text = token[len(MARKER):] if isinstance(token, str) and token.startswith(MARKER) else token
    try:
        address = parse_address(text)
    except MpiFormatError:
        return None
    return format_address(address) if address[0] < layer else None


def datum_of(address: str, raw: Any) -> Datum:
    """The datum a stored row holds."""
    head = raw[0] if isinstance(raw, list) and raw and isinstance(raw[0], list) else None
    if not head:
        raise NotSayable(f"the row at {address} has no head")
    layer = parse_address(address)[0]
    title: str | None = None
    if len(raw) > 1:
        slot = raw[1]
        if isinstance(slot, str):
            title = slot
        elif isinstance(slot, list) and slot and isinstance(slot[0], str):
            title = slot[0]
    body = head[1:]
    if body and body[0] == REFS_ONLY:
        # MSS reads a refs-only row the same way: a reference that names no lower datum is
        # not one of its references (document_adapter._resolve_ref).
        refs = tuple(ref for ref in (_reference(t, layer) for t in body[1:]) if ref is not None)
        return Datum(refs=refs, title=title)
    if not body:
        return Datum(title=title)
    if len(body) % 2:
        raise NotSayable(f"the row at {address} has a reference with no value")
    tuples = []
    for i in range(0, len(body), 2):
        ref = _reference(body[i], layer)
        value = body[i + 1]
        if ref is None or not isinstance(value, int | str):   # a bool is an int
            raise NotSayable(f"the row at {address} holds a tuple a call cannot carry")
        tuples.append((ref, value))
    return Datum(tuples=tuple(tuples), title=title)


def raw_of(address: str, datum: Datum) -> list[Any]:
    """The row that holds ``datum`` at ``address``."""
    if datum.tuples:
        head: list[Any] = [address]
        for ref, value in datum.tuples:
            head += [MARKER + ref, value]
    else:
        head = [address, REFS_ONLY, *datum.refs] if datum.refs else [address]
    return [head] if datum.title is None else [head, [datum.title]]


__all__ = ["MARKER", "REFS_ONLY", "NotSayable", "datum_of", "raw_of"]
