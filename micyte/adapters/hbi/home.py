"""A home's copy: what a principal node holds of the document one device writes to.

A device on a bus calls at its home, a source of its instance's tree, and its principal
node answers it from a copy of that document, so that the call is decided on the bus
whether or not the instance can be reached (``hyphae-bus.md`` §11 and §12). This is the
copy, and the one way a call is performed on it.

**Decided as the instance decides.** The instance's door (``micyte.engine.calls``) reads a
frame against the document it holds, performs it with ``micyte.core.mpi.apply``, and lets
its store judge what changed (``micyte.core.mss.invariants``). :func:`perform` does those
three things with the same three functions, on the copy. What the door asks its gate is
answered here by the standard's default: a party seated at a source may do anything to its
own source (``micyte.domains.system_tree.seats``). A host that grants a device less will
answer a call the node has already answered *done* with something else, and the node then
shows that home as faulted (``micyte.adapters.hbi.relay``).

**What a copy holds**, and all it holds:

    rows      every row of the document, as its store writes one (``micyte.core.mpi.rows``)
    anchor    the addresses the sandbox's anchor holds: where a reference may resolve
              when it is not one of the document's own rows

A row no call can say stays in the copy as it came and is never rewritten.

**What a call costs.** The store's judgment reads the whole document, as it does at the
instance's door, so a call costs time in proportion to the rows its home holds. What the
copy can spare it does: its rows are read as datums once and carried from one call to the
next (:func:`with_changes`), not read again for each.

**How a copy travels** is a file, written from the instance's store by
:func:`read_from_store` and handed to the node by a person. The bus's standard leaves the
road open ("How the principal node comes by the file is its link's"), and a whole document
is not what a call carries.

A call that names the node itself (a profile) is not a datum of the document and is not
performed here: :func:`perform` answers ``None``, and the node keeps it for the instance.

**A home that is a sandbox.** A board may be given the principal node's own sandbox as
its home. A sandbox holds no datum document, so there is no copy to keep:
:func:`perform_at_a_sandbox` answers a call that names a datum as the door does, *no such
datum*, and leaves a call on the node itself to the instance in the same way.

Pure but for :func:`read_from_store`, which reads a store it is handed.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from micyte.core.mpi import (
    FULL_OR_OCCUPIED,
    MALFORMED,
    NO_SUCH_DATUM,
    REFUSED,
    Answer,
    Call,
    MpiFormatError,
    decode_call,
    format_path,
    parse_path,
    read_head,
)
from micyte.core.mpi.apply import active_set, apply, cursor, same
from micyte.core.mpi.call import Address, Datum, format_address, parse_address
from micyte.core.mpi.frame import Head
from micyte.core.mpi.rows import NotSayable, datum_of, raw_of
from micyte.core.mss.invariants import check_replaced_rows

SCHEMA = "micyte.hbi.home.v1"

#: The most datums a document holds: the door's own bound (``micyte.engine.calls``).
DOCUMENT_MAX = 65_535


class HomeError(ValueError):
    """Not a home's copy, or one that cannot be read."""


def _read(rows: Mapping[Address, Any]) -> tuple[dict[Address, Datum], frozenset[Address]]:
    datums: dict[Address, Datum] = {}
    opaque: set[Address] = set()
    for address, raw in rows.items():
        try:
            datums[address] = datum_of(format_address(address), raw)
        except NotSayable:
            opaque.add(address)
    return datums, frozenset(opaque)


@dataclass(frozen=True)
class Home:
    """The copy of the document at ``path``. Its rows are not changed once it is made:
    a call makes another copy (:func:`with_changes`)."""

    path: tuple[int, ...]
    rows: Mapping[Address, Any]
    anchor: frozenset[Address] = frozenset()
    #: ``rows`` as :meth:`read` gives them, once they have been read. Not part of what a
    #: copy is: two copies with the same rows are the same copy.
    _datums: tuple[dict[Address, Datum], frozenset[Address]] | None = field(
        default=None, compare=False, repr=False)

    def read(self) -> tuple[Mapping[Address, Datum], frozenset[Address]]:
        """The datums a call can name, and the addresses of the rows no call can say.
        Read once and kept: what is returned is the copy's own and is not to be changed."""
        if self._datums is None:
            object.__setattr__(self, "_datums", _read(self.rows))
        return self._datums


@dataclass(frozen=True)
class Performed:
    """What a call did: the answer, the call as it was read, and the rows that changed
    (``None`` for an address whose row is gone)."""

    answer: Answer
    call: Call | None = None
    changed: Mapping[Address, Any] | None = None


def _table(datums: Mapping[Address, Datum]):
    """The active set a frame indexes when it writes none: the door's own rule."""
    def table(head: Head) -> list[str]:
        if head.target.select == "cursor":
            at = cursor(datums)
            return [] if at is None else active_set(datums, at[0])
        return active_set(datums, parse_address(head.target.address)[0])
    return table


def perform(home: Home, bits: str) -> Performed | None:
    """Perform the call a frame says on ``home``, as the instance's door would.

    ``None`` for a call that names the node itself: it is not a datum of the document.
    A frame that names another actor, or another node, is *refused*: on a bus the session
    is the only word about who is calling, and a device calls at its own home."""
    try:
        head = read_head(bits)
    except MpiFormatError:
        return Performed(Answer(MALFORMED))
    if head.actor is not None or head.target.node is not None:
        return Performed(Answer(REFUSED))
    if head.target.select == "self":
        return None
    datums, opaque = home.read()
    try:
        call = decode_call(bits, active_set=_table(datums))
    except MpiFormatError:
        if head.verb == "edit" and head.target.select == "cursor" and cursor(datums) is None:
            return Performed(Answer(FULL_OR_OCCUPIED))
        return Performed(Answer(MALFORMED))
    target = call.target
    if call.verb in ("write", "delete") and target.address is not None:
        # A row no call can say still holds its address. Where one shares the value
        # group, which iteration is next or last cannot be told, and it is left.
        group = parse_address(target.address)[:2]
        if any(address[:2] == group for address in opaque):
            return Performed(Answer(FULL_OR_OCCUPIED), call)
    outcome = apply(datums, call, held=lambda address: address in home.anchor,
                    room=DOCUMENT_MAX - len(opaque))
    if outcome.datums is None:
        return Performed(outcome.answer, call)
    after = outcome.datums
    changed: dict[Address, Any] = {}
    for address, datum in after.items():
        held = datums.get(address)
        if held is datum:           # a datum the call left alone is handed back as it was
            continue
        if held is None or not same(datum, held):
            changed[address] = raw_of(format_address(address), datum)
    for address in datums:
        if address not in after:
            changed[address] = None
    # The store's own judgment of what changed, by the function its replace door calls.
    was = [(format_address(address), raw) for address, raw in sorted(home.rows.items())]
    now = [(format_address(address), changed.get(address, raw))
           for address, raw in sorted({**home.rows, **changed}.items())
           if changed.get(address, raw) is not None]
    if check_replaced_rows(was, now):
        return Performed(Answer(MALFORMED), call)
    return Performed(outcome.answer, call, changed)


def perform_at_a_sandbox(bits: str) -> Performed | None:
    """Decide the call a frame says at a home that is a sandbox, which holds no datum.

    As :func:`perform`: *refused* for a frame that names another actor or another node,
    ``None`` for a call on the node itself. Any other call names a datum, and the door
    answers that at a sandbox with *no such datum* before it reads further."""
    try:
        head = read_head(bits)
    except MpiFormatError:
        return Performed(Answer(MALFORMED))
    if head.actor is not None or head.target.node is not None:
        return Performed(Answer(REFUSED))
    if head.target.select == "self":
        return None
    return Performed(Answer(NO_SUCH_DATUM))


def with_changes(home: Home, changed: Mapping[Address, Any]) -> Home:
    """``home`` after a call: the rows it changed in place of the ones it held. What was
    already read of ``home`` is carried over, and only the changed rows are read anew."""
    rows = dict(home.rows)
    for address, raw in changed.items():
        if raw is None:
            rows.pop(address, None)
        else:
            rows[address] = raw
    if home._datums is None:
        return Home(home.path, rows, home.anchor)
    datums, opaque = dict(home._datums[0]), set(home._datums[1])
    for address in changed:
        datums.pop(address, None)
        opaque.discard(address)
    read, unsayable = _read({address: raw for address, raw in changed.items() if raw is not None})
    datums.update(read)
    return Home(home.path, rows, home.anchor, (datums, frozenset(opaque | unsayable)))


# -- a copy as a file --------------------------------------------------------------------

def to_json(home: Home) -> dict[str, Any]:
    return {
        "schema": SCHEMA,
        "home": format_path(home.path),
        "rows": [[format_address(address), raw] for address, raw in sorted(home.rows.items())],
        "anchor": [format_address(address) for address in sorted(home.anchor)],
    }


def dumps(home: Home) -> str:
    return json.dumps(to_json(home), ensure_ascii=False, separators=(",", ":"))


def from_json(data: Any) -> Home:
    if not isinstance(data, dict) or data.get("schema") != SCHEMA:
        raise HomeError(f"not a home's copy ({SCHEMA})")
    try:
        path = parse_path(str(data["home"]))
        rows = {parse_address(str(address)): raw for address, raw in data["rows"]}
        anchor = frozenset(parse_address(str(address)) for address in data.get("anchor") or ())
    except (KeyError, TypeError, ValueError) as exc:     # an MpiFormatError is a ValueError
        raise HomeError(f"not a whole copy of a home: {exc}") from None
    if len(rows) != len(data["rows"]):
        raise HomeError("a copy of a home holds each address once")
    if len(path) != 4 or path[:2] != (1, 4):
        raise HomeError("a home is a source of the instance's tree (1-4-s-d)")
    return Home(path, rows, anchor)


def loads(text: str) -> Home:
    try:
        return from_json(json.loads(text))
    except json.JSONDecodeError as exc:
        raise HomeError(f"not a home's copy: {exc}") from None


def read_from_store(store: Any, path: Iterable[int], *, msn_id: str = "") -> Home:
    """The copy of the document at ``path``, read from an instance's store as it stands.

    ``store`` is the instance's datum store. The node at ``path`` must be a live source
    of the instance's tree with a datum document on it. Nothing is written."""
    from micyte.core import msl
    from micyte.domains import system_tree
    from micyte.domains.system_tree import resolve as resolving

    wanted = tuple(path)
    try:
        held = system_tree.load(store, msl.load_base(), msn_id=msn_id)
    except (system_tree.NoSystemTree, system_tree.SystemTreeError) as exc:
        raise HomeError(f"this store holds no tree a home can be read from: {exc}") from None
    found = resolving.resolve(held.tree, wanted)
    if found is None or found.kind != "source" or not held.tree.live(wanted):
        raise HomeError(f"{format_path(wanted)} is not a source of this instance's tree")
    document_id = store.document_id_for(
        tenant_id=system_tree.TENANT, sandbox=found.sandbox, name=found.document,
        msn_id=held.msn_id)
    document = store.read_authoritative_document(
        tenant_id=system_tree.TENANT, document_id=document_id) if document_id else None
    if document is None:
        raise HomeError(f"{format_path(wanted)} holds no datum document")
    anchor_id = store.anchor_document_id(
        tenant_id=system_tree.TENANT, sandbox=found.sandbox, msn_id=held.msn_id)
    anchor = store.read_authoritative_document(
        tenant_id=system_tree.TENANT, document_id=anchor_id) if anchor_id else None
    return Home(
        wanted,
        {parse_address(str(row.datum_address)): row.raw for row in document.rows},
        frozenset(parse_address(str(row.datum_address))
                  for row in getattr(anchor, "rows", ()) or ()))


__all__ = ["DOCUMENT_MAX", "SCHEMA", "Home", "HomeError", "Performed", "dumps", "from_json",
           "loads", "perform", "perform_at_a_sandbox", "read_from_store", "to_json",
           "with_changes"]
