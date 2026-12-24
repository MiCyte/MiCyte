"""The glyph library — the one sandbox whose documents are drawings other trees wear.

One instance holds it (``field_registry.GLYPH``); every other tree holds COPIES, each
re-keyed under the slot of its own glyph branch where it was imported. So "which glyphs could
this node wear" has two answers: the ones its sandbox holds, and the library's. This module is
the one reader of the second, for the picker that offers them and the door that imports one.
"""

from __future__ import annotations

from typing import Any

from micyte.core import instance_baseline as baseline
from micyte.core.document_naming import parse_canonical_document_id
from micyte.core.instance_scope import use_instance

from . import field_registry as _fr
from . import local_domain as _ld

#: The library's sandbox, by the namespace token that declares its numbering.
LIBRARY_SANDBOX = _fr.GLYPH


#: How two glyph titles are compared, stated with the tree that holds them.
title_key = _ld.title_key


def library_glyphs(store: Any, *, tenant_id: str = "fnd", msn_id: str = "") -> dict[str, Any]:
    """``{title key: document}`` for every drawing the library holds, in slot order.

    The library files its drawings on its glyph branch (and, before 2026-08-20's migration,
    on its document branch); both are slots whose label is the drawing's title, so both
    are read, and a reserved slot (the anchor, the log) is neither. ``{}`` when no library
    is reachable: the caller then offers nothing from it and says so, rather than failing.

    ``msn_id`` names the library's owner where the caller knows it; blank reads the sandbox
    by name, which the store answers only while one instance holds it — the library's rule.
    """
    try:
        documents = list(store.read_documents_by_sandbox(
            tenant_id=tenant_id, sandbox=LIBRARY_SANDBOX, **({"msn_id": msn_id} if msn_id else {})))
    except Exception:                                   # no library, or one the door refuses
        return {}
    tree = next((d for d in documents if d.canonical_name in baseline.LOCAL_DOMAIN_NAMES), None)
    if tree is None:
        return {}
    owner = msn_id or parse_canonical_document_id(str(tree.document_id)).msn_id
    with use_instance(owner):
        log = _ld.read_log(tree)
    by_name = {d.canonical_name: d for d in documents}
    out: dict[str, Any] = {}
    for slot, entry in {**log.icons(), **log.slots()}.items():
        title = title_key(entry.label)
        document = by_name.get(slot)
        if document is not None and title not in out and not log.is_reserved(slot):
            out[title] = document
    return out


def library_drawings(store: Any, *, tenant_id: str = "fnd",
                     msn_id: str = "") -> dict[str, tuple[str, str]]:
    """``{title key: (document id, version)}`` — :func:`library_glyphs` without the rows.

    The library's tree is read (it says which slot holds which title), and each drawing is
    named by the store's index with the version the store recorded for its rows. For a
    reader that decodes through a memo keyed on that version (the node card's picker), so a
    drawing's rows are read only when the memo misses. Same order, same rule for a reserved
    slot, and the same ``{}`` when no library is reachable.
    """
    try:
        tree = None
        for name in sorted(baseline.LOCAL_DOMAIN_NAMES):
            document_id = store.document_id_for(tenant_id=tenant_id, sandbox=LIBRARY_SANDBOX,
                                                name=name, msn_id=msn_id)
            if document_id:
                tree = store.read_authoritative_document(tenant_id=tenant_id,
                                                         document_id=document_id)
                break
        if tree is None:
            return {}
        owner = msn_id or parse_canonical_document_id(str(tree.document_id)).msn_id
        with use_instance(owner):
            log = _ld.read_log(tree)
        entries = {slot: entry for slot, entry in {**log.icons(), **log.slots()}.items()
                   if not log.is_reserved(slot)}
        listed = store.document_versions_by_name(tenant_id=tenant_id, sandbox=LIBRARY_SANDBOX,
                                                 names=entries, msn_id=owner)
    except Exception:                                   # no library, or one the door refuses
        return {}
    out: dict[str, tuple[str, str]] = {}
    for slot, entry in entries.items():
        title = title_key(entry.label)
        if slot in listed and title not in out:
            out[title] = listed[slot]
    return out


__all__ = ["LIBRARY_SANDBOX", "library_drawings", "library_glyphs", "title_key"]
