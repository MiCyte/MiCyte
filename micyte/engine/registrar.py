"""What the registrar a store holds says about an entity.

The registrar is one sandbox (:data:`micyte.domains.registry.directory.SANDBOX`): one
instance of a store holds it, and every instance reads it. What it says about ONE entity is
three small documents' worth (:data:`~micyte.domains.registry.directory.ENTITY_DOCUMENTS`),
so those are read by name. The sandbox as a whole is large (its address nodes alone are most
of it), and nothing here needs the rest.

Reading the rows is :func:`micyte.domains.registry.directory.entity_facts`, which takes
documents somebody else read and touches no store. This module is the half that reads the
store, so that a verb handed a store can ask what its registrar holds. A store with no
registrar holds no entry: every question is answered with nothing.

Until 2026-12-09 these two functions were a host's (they are its text, moved).
"""

from __future__ import annotations

from typing import Any

from micyte.agro.doc_lib import TENANT
from micyte.core.datum_ops.datum_resolve import as_text
from micyte.domains.registry import directory as _dir


def fact_documents(store: Any, *, tenant_id: str = TENANT) -> list[Any]:
    """The registrar's three small documents an entity's facts are read from, by name."""
    out = []
    for name in _dir.ENTITY_DOCUMENTS:
        document_id = store.document_id_for(tenant_id=tenant_id, sandbox=_dir.SANDBOX, name=name)
        document = (store.read_authoritative_document(tenant_id=tenant_id,
                                                      document_id=document_id)
                    if document_id else None)
        if document is not None:
            out.append(document)
    return out


def entity_facts(store: Any, msn_ids: Any, *, tenant_id: str = TENANT) -> dict[str, dict[str, str]]:
    """``{msn: {msn, title, kind, email, phone, website}}`` for each entity the registrar
    holds (`directory.entity_facts`); an msn it holds nothing for is absent."""
    wanted = [as_text(m) for m in (msn_ids or ()) if as_text(m)]
    return _dir.entity_facts(fact_documents(store, tenant_id=tenant_id), wanted) if wanted else {}


__all__ = ["entity_facts", "fact_documents"]
