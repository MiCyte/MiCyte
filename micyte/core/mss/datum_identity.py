from __future__ import annotations

import dataclasses
from collections.abc import Iterable
from typing import Any

from micyte.core.datum_documents import (
    AuthoritativeDatumDocument,
    AuthoritativeDatumDocumentRow,
)

# Address-parsing / hashing / reference-walk helpers are single-sourced from the
# canonical datum-semantics engine in core, so this module cannot drift from it.
# The engine exposes the public spellings of what used to be local underscored
# copies here; aliasing keeps this module's internal call sites unchanged.
from micyte.core.datum_semantics.engine import (
    _row_local_refs,
    build_document_version_identity,
)
from micyte.core.datum_semantics.engine import (
    datum_address_sort_key as _datum_address_sort_key,
)
from micyte.core.datum_semantics.engine import (
    format_datum_address as _format_datum_address,
)
from micyte.core.datum_semantics.engine import (
    parse_datum_address as _parse_datum_address,
)
from micyte.core.document_naming import (
    CanonicalNameError,
    address_key,
    parse_canonical_document_id,
    with_version_hash,
)


def compute_mss_hash(datum_document: AuthoritativeDatumDocument) -> dict[str, Any]:
    """Return the canonical MSS version identity for a datum document.

    Produces the same version_hash as build_document_version_identity in
    fnd_app/packages/adapters/sql/datum_semantics.py. The hash is deterministic
    over sorted rows serialized with canonical JSON (sort_keys, no whitespace).

    Returns dict with keys: policy, version_hash, canonical_payload.
    """
    # One implementation (2026-09-25): this used to build the same payload and hash it
    # again, which is two places for an identity policy to live — the flip would have
    # changed one of them.
    return build_document_version_identity(datum_document)


def content_addressed(datum_document: AuthoritativeDatumDocument) -> AuthoritativeDatumDocument:
    """The document under the id its CONTENT gives it.

    A canonical ``lv.`` id ends in the version hash of the rows it names, and that last
    segment is what another sandbox records when it pins the document
    (:mod:`micyte.core.sources`): a pin equal to it is current, a pin behind it is an update
    on offer. So a write that changes the rows moves the segment, and a write that does not
    leaves the document's readers reading "current" over rows they have never seen. This is
    the one statement of that rule for a writer that edits a document in place.

    The same segment is replaced rather than the id reassembled from its parts: the parts
    are already in the id, and a reassembly is a second place for the naming rule to live.

    Returned as it came: an id that is not canonical, which has no segment to move, and any
    prefix but ``lv`` (an ``art.`` id names its file's bytes, not its rows). A document whose
    id already carries its content is returned as the same object.
    """
    document_id = str(datum_document.document_id or "").strip()
    try:
        parsed = parse_canonical_document_id(document_id)
    except CanonicalNameError:
        return datum_document
    if parsed.prefix != "lv":
        return datum_document
    current = with_version_hash(document_id, str(compute_mss_hash(datum_document)["version_hash"]))
    if current == document_id:
        return datum_document
    return dataclasses.replace(datum_document, document_id=current)


def held_under(document_id: str, held_ids: Iterable[str]) -> tuple[str, ...]:
    """The ids among ``held_ids`` that name the document ``document_id`` named, under
    ANOTHER version: the same prefix, instance, sandbox and name, another last segment.

    A write that changes a document's rows moves its id (:func:`content_addressed`), so an
    id read before the write names nothing after it. This is how a reader holding the
    earlier id finds the document again, and how a writer learns that the page it was sent
    from is behind the store.

    In the order ``held_ids`` gave them. More than one means two documents are held at one
    address, and which of them was meant is not this function's to decide: a caller that
    follows an id follows a single answer. Empty for an id that is not canonical, which
    names no address to look under.
    """
    asked = str(document_id or "").strip()
    address = address_key(asked)
    if address is None:
        return ()
    found: list[str] = []
    for held in held_ids:
        held = str(held or "").strip()
        if not held or held == asked or held in found:
            continue
        if address_key(held) == address:
            found.append(held)
    return tuple(found)


def derive_hyphae_chain(
    datum_doc: AuthoritativeDatumDocument,
    datum_address: str,
) -> list[str]:
    """Return the hyphae rudi chain for datum_address: [0-0-1, ..., 0-0-K].

    K is the highest rudi datum iteration (layer=0, value_group=0) reachable in
    the transitive dependency closure of datum_address. Every position 1..K is
    included even if not directly referenced by datum_address.

    Raises ValueError if datum_address is not present in datum_doc.
    """
    address_map: dict[str, AuthoritativeDatumDocumentRow] = {
        row.datum_address: row for row in datum_doc.rows
    }
    if datum_address not in address_map:
        raise ValueError(f"datum_address not found in document: {datum_address!r}")

    known_addresses = set(address_map)
    dependency_map: dict[str, tuple[str, ...]] = {
        addr: _row_local_refs(row, known_addresses=known_addresses)
        for addr, row in address_map.items()
    }

    closure: list[str] = []
    seen: set[str] = set()

    def _walk(current: str) -> None:
        if current in seen:
            return
        seen.add(current)
        for dep in sorted(dependency_map.get(current, ()), key=_datum_address_sort_key):
            _walk(dep)
        closure.append(current)

    _walk(datum_address)

    rudi_in_doc = {addr for addr in address_map if _parse_datum_address(addr)[:2] == (0, 0)}
    reachable_rudi_iters = [
        _parse_datum_address(item)[2]
        for item in closure
        if item in rudi_in_doc
    ]
    if not reachable_rudi_iters:
        return []

    max_k = max(reachable_rudi_iters)
    return [
        _format_datum_address(0, 0, k)
        for k in range(1, max_k + 1)
        if _format_datum_address(0, 0, k) in rudi_in_doc
    ]
