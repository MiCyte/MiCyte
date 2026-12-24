"""Rename a document: a re-key, never a content edit.

A document's name is part of its id and no part of its hash. So a rename writes the same
rows under another id, and every pin that names the document by its hash goes on reading
it. :func:`plan_rename` decides one rename and proves the hash did not move;
:func:`rename_documents` re-keys several documents in one pass through the store's door.

It lived in a host's workbench runtime until 2026-12-09. The local-domain verbs call it
(moving a node re-keys the writings filed under it), so it is here, where a store on any
machine has it.

**The order a batch is handed to the store in is this module's, not the caller's.** The
store applies a batch one rename after another. A rename that lands on a name before the
document holding it has left would write over that document's place in the index, and where
the two hold the same rows it would write the very id the other still has, which the other's
own rename then removes: one document gone, and an answer that says both were renamed. So a
rename is handed over only once every document of the batch holding its new name has been
(:func:`_handed_in_order`). The answer keeps the order the caller gave.

A refusal is a :class:`ValueError` whose message starts with a token a caller can match
(``anchor_rename_forbidden``, ``new_name_required``, ``new_name_invalid``,
``new_name_reserved``, ``document_id_not_canonical``, ``document_not_found``,
``name_taken_in_sandbox``, ``rename_would_move_hash``).
"""

from __future__ import annotations

import dataclasses
from collections.abc import Sequence
from typing import Any

from micyte.core.document_naming import (
    CanonicalNameError,
    _sanitize_segment,
    format_canonical_document_id,
    parse_canonical_document_id,
)
from micyte.core.mss import compute_mss_hash
from micyte.ports.datum_store import (
    AuthoritativeDatumDocument,
    AuthoritativeDatumDocumentRequest,
)


def _as_text(value: object) -> str:
    if value is None:
        return ""
    return str(value).strip()


def document_msn_of(document: Any) -> str:
    """A document's msn from its canonical id — the other half of its address."""
    try:
        return _as_text(parse_canonical_document_id(_as_text(document.document_id)).msn_id)
    except CanonicalNameError:
        return ""


def document_sandbox_of(document: Any) -> str:
    """A document's sandbox from its canonical id, empty when it has none."""
    try:
        return _as_text(parse_canonical_document_id(_as_text(document.document_id)).sandbox)
    except CanonicalNameError:
        return ""


#: Names the naming taxonomy reserves for a sandbox's root document. A rename onto
#: one of these would mint a second anchor by name, which the anchor-resolution path
#: reads positionally.
RESERVED_DOCUMENT_NAMES = frozenset({"anchor", "anthology"})


def plan_rename(
    document: Any, *, new_name: str,
) -> tuple[Any, str, str, Any]:
    """``(renamed document, new id, canonical name, parsed old id)`` — the re-key itself.

    Everything a rename decides about ONE document, and nothing about the others. Both the
    single rename and the bulk one below plan through this, because the invariant that
    matters — the content hash must not move — has to be asserted the same way in both or
    one of the two paths is the one that silently stales every pin naming the document.

    Raises :class:`ValueError` whose message starts with one of the tokens the module's
    docstring lists.
    """
    document_id = _as_text(getattr(document, "document_id", ""))
    if document.is_anchor:
        # An anchor is its sandbox's root and every document in the sandbox depends
        # on it. Refused server-side even though the UI hides the affordance: the UI
        # is not the gate.
        raise ValueError("anchor_rename_forbidden")
    requested = _as_text(new_name)
    if not requested:
        raise ValueError("new_name_required")
    canonical_name = _sanitize_segment(requested)
    if not canonical_name:
        raise ValueError("new_name_invalid")
    if canonical_name in RESERVED_DOCUMENT_NAMES:
        raise ValueError("new_name_reserved")
    try:
        parsed = parse_canonical_document_id(document_id)
    except CanonicalNameError as exc:
        raise ValueError(f"document_id_not_canonical: {exc}") from exc
    if canonical_name == parsed.name:
        return None, document_id, canonical_name, parsed

    # Rows, anchor rows, source_kind and document_metadata VERBATIM — only the
    # naming fields move. Anything else here would be a content edit wearing a
    # rename's name.
    renamed = AuthoritativeDatumDocument(
        document_id=document_id,  # replaced below, once the hash is proven stable
        source_kind=document.source_kind,
        document_name=canonical_name,
        relative_path=document.relative_path,
        canonical_name=canonical_name,
        tool_id=document.tool_id,
        source_authority=document.source_authority,
        document_metadata=document.document_metadata,
        is_anchor=document.is_anchor,
        anchor_document_name=document.anchor_document_name,
        anchor_document_path=document.anchor_document_path,
        anchor_rows=document.anchor_rows,
        rows=document.rows,
        warnings=document.warnings,
    )
    recomputed = _as_text(compute_mss_hash(renamed).get("version_hash"))
    if recomputed.startswith("sha256:"):
        recomputed = recomputed[len("sha256:") :]
    if recomputed != parsed.version_hash:
        # Unreachable while the name stays outside the hash — which is exactly the
        # property worth failing loudly about, because if it ever stops holding, a
        # rename would silently stale every pin that names this document.
        raise ValueError(
            "rename_would_move_hash: a rename must be a re-key, not a content edit "
            f"({parsed.version_hash[:12]}… -> {recomputed[:12]}…)"
        )
    new_document_id = format_canonical_document_id(
        prefix=parsed.prefix,
        msn_id=parsed.msn_id,
        sandbox=parsed.sandbox,
        name=canonical_name,
        version_hash=parsed.version_hash,
    )
    return (
        dataclasses.replace(renamed, document_id=new_document_id),
        new_document_id,
        canonical_name,
        parsed,
    )


@dataclasses.dataclass(frozen=True, eq=False)
class _Rename:
    """One planned re-key: the id the document has, the document it becomes, the name it
    leaves and the name it lands on, each name as ``(msn, sandbox, name)``. Two are the same
    only when they are the same one: a rename is not compared by what its document holds."""

    prior_id: str
    renamed: Any
    leaves: tuple[str, str, str]
    lands: tuple[str, str, str]


def _handed_in_order(planned: Sequence[_Rename]) -> list[tuple[str, Any]]:
    """``(prior id, document)`` pairs for the store's door, in an order it can apply.

    The door applies a batch one pair after another, and it files a document under its
    name: the document already there is put out of the index, and one with the same rows
    has the same id. So a rename is handed over only when NO document of the batch still
    holds the name it lands on: each time, the FIRST rename in the caller's order that can
    go. A batch whose order already works is therefore handed over exactly as it was given.

    Names that go round in a ring (two documents trading names) have no such order. The
    ring is opened at a rename whose document does not become an id some document of the
    batch still has; the document it displaces is filed again at the end of the index's
    order, which is what a trade has always cost. A ring whose documents ALL hold the same
    rows has no such rename. Each of its documents becomes an id that exists, so each is
    written in place over that id: the rows there do not change, the document's own
    metadata arrives with its name, and nothing is removed.

    Each rename is of another document (:func:`rename_documents` refuses one listed twice),
    so no two leave the same name.
    """
    waiting = list(planned)
    held = {rename.leaves for rename in waiting}

    def gone(*renames: _Rename) -> None:
        for rename in renames:
            waiting.remove(rename)
            held.discard(rename.leaves)

    out: list[tuple[str, Any]] = []
    while waiting:
        first = next((rename for rename in waiting if rename.lands not in held), None)
        if first is not None:
            out.append((first.prior_id, first.renamed))
            gone(first)
            continue
        # Every rename left lands on a name another one left still holds: rings, and
        # nothing else. Walk from the first to the ring it leads into.
        by_name = {rename.leaves: rename for rename in waiting}
        ring: list[_Rename] = []
        at = waiting[0]
        while not any(at is seen for seen in ring):
            ring.append(at)
            at = by_name[at.lands]
        ring = ring[next(i for i, seen in enumerate(ring) if seen is at):]
        still_had = {rename.prior_id for rename in waiting}
        opener = next((rename for rename in ring
                       if str(rename.renamed.document_id) not in still_had), None)
        if opener is not None:
            out.append((opener.prior_id, opener.renamed))
            gone(opener)
            continue
        out.extend((str(rename.renamed.document_id), rename.renamed) for rename in ring)
        gone(*ring)
    return out


def rename_documents(
    store: Any, *, tenant_id: str,
    renames: Sequence[tuple[str, str]],
) -> list[dict[str, str]]:
    """Re-key SEVERAL documents in ONE pass. ``renames`` is ``(document_id, new_name)``.

    **Why this exists.** A rename done one document at a time re-reads the catalog and
    rewrites the whole snapshot on every call. Measured on a 407 MB store: 6 to 8 seconds
    and about 300 MB of transient allocation EACH, so a restructure whose subtree carried
    ten writings would have cost a person seventy seconds and the worker a gigabyte, which
    is the shape of the out-of-memory kill the bulk store door was written to prevent. One
    catalog read, one snapshot write, semantics per changed document.

    The collision check is against the PLANNED end state rather than the live catalog,
    because in a batch a name is legitimately freed by another step: shifting siblings
    up moves ``note_2-2`` onto ``note_2-1`` precisely because ``note_2-1`` leaves it.
    Checking each against what is on disk would refuse the whole class.

    The caller's order says nothing about which of two such steps the store is handed
    first: that is :func:`_handed_in_order`'s, so a document keeps its place in the index
    and none is written over. The answer lists the renames as the caller gave them.
    """
    plan = [(document_id, _as_text(new_name)) for document_id, new_name in renames]
    if not plan:
        return []
    listed = [document_id for document_id, _name in plan]
    twice = next((document_id for document_id in listed if listed.count(document_id) > 1), "")
    if twice:
        # One document, one rename. Listed twice it would be written under both names: the
        # door checks that every prior exists before it writes any, and both do.
        raise ValueError(f"document_listed_twice: {twice}")
    # The floor comes from the INDEX (ids and names); each moving document is read on its
    # own (2026-09-25). Before, the whole catalog was read for both.
    index = store.read_document_index(AuthoritativeDatumDocumentRequest(tenant_id=tenant_id))
    moving = {document_id for document_id, _name in plan}
    # (msn, sandbox, name) held by everything that is NOT moving — the floor a batch may
    # not land on.
    #
    # The MSN is part of the key, and it was not until 2026-08-20. A sandbox NAME stopped
    # identifying a sandbox when every instance gained its own called `system`, so keyed on
    # the name alone this refused a batch that renamed three instances' `system/lcl` to
    # `lcl_domain` — three legitimate documents in three different sandboxes, read as one
    # collision. It is the same defect `resolve_sources` and `namespace_for_sandbox` each
    # had to fix, in the same place: the pair is the address.
    settled: set[tuple[str, str, str]] = set()
    for document in index.documents:
        if document.document_id in moving:
            continue
        try:
            settled.add((document_msn_of(document), document_sandbox_of(document),
                         _as_text(document.canonical_name)))
        except Exception:  # pragma: no cover - a malformed row is not this verb's to fix
            continue

    renames_planned: list[_Rename] = []
    landed: set[tuple[str, str, str]] = set()
    done: list[dict[str, str]] = []
    for document_id, new_name in plan:
        moving_document = store.read_authoritative_document(
            tenant_id=tenant_id, document_id=document_id, allow_catalog_fallback=True)
        if moving_document is None:
            raise ValueError(f"document_not_found: {document_id}")
        renamed, new_document_id, canonical_name, parsed = plan_rename(
            moving_document, new_name=new_name)
        key = (parsed.msn_id or "", parsed.sandbox or "", canonical_name)
        if key in settled or key in landed:
            raise ValueError(f"name_taken_in_sandbox: {canonical_name}")
        landed.add(key)
        if renamed is None:
            done.append({"from": parsed.name, "to": canonical_name,
                         "document_id": document_id, "status": "unchanged"})
            continue
        renames_planned.append(_Rename(
            prior_id=document_id, renamed=renamed,
            leaves=(parsed.msn_id or "", parsed.sandbox or "", parsed.name), lands=key))
        done.append({"from": parsed.name, "to": canonical_name,
                     "document_id": new_document_id, "prior_document_id": document_id,
                     "version_hash": parsed.version_hash, "status": "renamed"})
    if not renames_planned:
        return done
    replacements = _handed_in_order(renames_planned)
    # The store door keeps the `documents` index inside this same transaction: each
    # re-keyed name goes back under the row id it had, so the catalog order keeps it in
    # place, and the persisted projection is stamped with the tables' version read after
    # the write. NOTHING writes that index after the door. Until 2026-10-29 a second writer
    # followed here on its own connection: it deleted the rows the door had just keyed and
    # inserted them again without an id, which moved every renamed document to the end of
    # the catalog order and left the projection stale, rebuilt whole on the next read.
    #
    # A re-keyed document that has an address in its instance's own tree keeps it: the
    # source's node follows the document to its new name, in this transaction
    # (``micyte.engine.local_domain.keeping``). Left to a second write, a failure between
    # the two would leave an address that names nothing and no line to say which document
    # it had been.
    from micyte.engine.local_domain import keeping

    replacements = keeping.ride(
        store, replacements,
        [keeping.Renamed(each.leaves[0], each.leaves[1], each.leaves[2], each.lands[2])
         for each in renames_planned if each.leaves[1]],
        tenant_id=tenant_id)
    store.replace_documents_efficient(tenant_id=tenant_id, replacements=replacements)
    return done


__all__ = [
    "RESERVED_DOCUMENT_NAMES",
    "document_msn_of",
    "document_sandbox_of",
    "plan_rename",
    "rename_documents",
]
