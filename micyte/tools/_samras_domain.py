"""A SAMRAS domain, drawn by depth: the face of a document that defines a SAMRAS structure.

Operator, 2026-11-19, with a sketch of the TXA domain: "SAMRAS ... is largely just representing
the structural relationships between profile data docs that are given respective ids from that
SAMRAS structure ... the isolated sandbox that holds it keeps rudimentary entries in a singular
datum doc for scientific title, common name, TXA_id etc. then in other separate datum docs
profiles are constructed by type, so like plantae profiles then denote the information that is
not contained already for nodes."

So the face carries two things, both read from data:

* **the structure**: every node the anchor's magnitude denotes, with the title its defining
  document gives it and how many children it has. Compact (``[address, title, children]``), because the
  client drills the tree with no round trip and txa is 4,696 nodes;
* **the profiles**: every row another document in the sandbox holds for a node, grouped by the
  document it came from (its TYPE).

**A profile document is found, never named.** Its rows lead with the field the sandbox calls
``<structure>_id``. In the taxonomy sandbox that marker (``rf.3-1-1``) is ``txa_id`` in EVERY
document, the local domain and the title registry included, so three exclusions are by
identity: the anchor, the defining document, and the local domain. A fourth is by shape: a
document that declares no archetype and whose rows hold only the id and a title is a second
title sheet (``txa_registry``), not information the node lacks. Everything else that leads with
the id is a profile: ``plantae_entry`` ("Crops") and ``taxon_seasons`` today, and the next
collection with no code change.

Pure apart from :func:`build_samras_domain_payload`, which reads one sandbox and hands the
documents to :func:`build_samras_domain`.
"""

from __future__ import annotations

from typing import Any

from micyte.core.datum_ops import field_registry as _fr
from micyte.core.datum_ops.datum_resolve import cached_index, decode_label, iter_marker_pairs
from micyte.core.instance_baseline import LOCAL_DOMAIN_NAMES, is_local_domain
from micyte.engine import Engine, as_engine

from ._archetype import document_sandbox, find_anchor, find_local_domain, read_sandbox_catalog
from ._shared.utilities import as_text as _as_text
from ._shared.utilities import row_head as _row_head
from ._shared.utilities import row_tail_label as _tail_label
from .samras_structure_viewer import (
    build_magnitude_tree,
    defining_document,
    discover_samras_structures,
)

SCHEMA = "micyte.v2.portal.samras_domain.v1"
CONTAINER = "samras_domain"
#: The archetype a local domain's document declares. With the names above, how a local domain
#: is told apart where a document is EXCLUDED: it rides a SAMRAS structure too, and it has its
#: own face. The one to read is found by `_archetype.find_local_domain`.
_LOCAL_DOMAIN_ARCHETYPE = "local_domain_log"
_TITLE_FIELD = "title"
_SLOT_FIELD = "lcl_id"


def _name(document: Any) -> str:
    """The document's name: its canonical name, else its file name without ``.json``."""
    named = (_as_text(getattr(document, "canonical_name", ""))
             or _as_text(getattr(document, "document_name", "")))
    return named[:-5] if named.endswith(".json") else named


def _metadata(document: Any) -> dict[str, Any]:
    return dict(getattr(document, "document_metadata", None) or {})


def _is_local_domain(document: Any) -> bool:
    return (is_local_domain(_name(document))
            or _as_text(_metadata(document).get("archetype")) == _LOCAL_DOMAIN_ARCHETYPE)


def _field(sandbox: str, marker: str) -> str:
    """The field ``marker`` names in ``sandbox``, or the marker itself when none is declared."""
    body = marker[3:] if marker.startswith("rf.") else marker
    try:
        return _fr.field_at(sandbox, body) or marker
    except KeyError:
        return marker


def _pairs(row: Any) -> list[tuple[str, Any]]:
    return [(m, v) for m, v in iter_marker_pairs(list(_row_head(row) or [])) if m.startswith("rf.")]


def _rows(document: Any) -> tuple[Any, ...]:
    return tuple(getattr(document, "rows", ()) or ())


def structure_defined_by(docs: Any, *, sandbox: str, document: Any) -> tuple[str, str, Any]:
    """``(structure, magnitude address, anchor)`` when ``document`` defines a SAMRAS structure
    of ``sandbox`` other than the local domain's, else ``("", "", None)``.

    Asked of the anchor and resolved BY IDENTITY: the document is the one
    ``defining_document`` returns for a structure the anchor denotes."""
    if document is None or _is_local_domain(document):
        return "", "", None
    anchor = find_anchor(docs, sandbox=sandbox)
    if anchor is None:
        return "", "", None
    wanted = _as_text(getattr(document, "document_id", ""))
    for ref in discover_samras_structures(anchor):
        if ref["name"] in LOCAL_DOMAIN_NAMES or ref["name"] == "lcl":
            continue
        defining = defining_document(docs, sandbox=sandbox, structure=ref["name"])
        if defining is not None and _as_text(getattr(defining, "document_id", "")) == wanted:
            return ref["name"], ref["magnitude_addr"], anchor
    return "", "", None


def _is_title_sheet(document: Any, *, sandbox: str, id_field: str) -> bool:
    """A document with no declared archetype whose rows hold only the id and a title."""
    if _as_text(_metadata(document).get("archetype")):
        return False
    shapes = {tuple(_field(sandbox, m) for m, _ in _pairs(row)) for row in _rows(document)}
    shapes.discard(())
    return bool(shapes) and all(set(shape) <= {id_field, _TITLE_FIELD} for shape in shapes)


def profile_documents(docs: Any, *, sandbox: str, structure: str, anchor: Any,
                      defining: Any) -> list[Any]:
    """Every document of ``sandbox`` holding rows for nodes of ``structure`` (see the module)."""
    id_field = f"{structure}_id"
    excluded = {_as_text(getattr(d, "document_id", "")) for d in (anchor, defining) if d is not None}
    found = []
    for document in docs:
        if document_sandbox(document) != sandbox:
            continue
        if _as_text(getattr(document, "document_id", "")) in excluded or _is_local_domain(document):
            continue
        if getattr(document, "is_anchor", False):
            continue
        leads = any(_field(sandbox, pairs[0][0]) == id_field
                    for pairs in (_pairs(row) for row in _rows(document)) if pairs)
        if not leads or _is_title_sheet(document, sandbox=sandbox, id_field=id_field):
            continue
        found.append(document)
    return sorted(found, key=_name)


def _type_label(document: Any) -> str:
    """What the profile type is called where it is shown: its collection, else its name."""
    named = _as_text(_metadata(document).get("collection")) or _name(document)
    text = named.replace("_", " ").strip()
    return text[:1].upper() + text[1:]


def build_samras_domain(docs: Any, *, sandbox: str, document: Any) -> dict[str, Any] | None:
    """The face's payload, or ``None`` when ``document`` defines no SAMRAS structure here."""
    structure, magnitude_addr, anchor = structure_defined_by(docs, sandbox=sandbox, document=document)
    if not structure:
        return None
    built = build_magnitude_tree(anchor, magnitude_addr, document)
    base = {"schema": SCHEMA, "container": CONTAINER, "sandbox_id": sandbox,
            "document_id": _as_text(getattr(document, "document_id", "")),
            "structure": structure, "title": _name(document)}
    if built is None:
        return {**base, "error": f"the {structure} magnitude ({magnitude_addr}) is missing or "
                                 "undecodable in the anchor"}
    denoted = built["denoted"]
    id_field = f"{structure}_id"
    local = find_local_domain(docs, sandbox=sandbox)
    slots = cached_index(local) if local is not None else None

    profiles: dict[str, list[dict[str, Any]]] = {}
    types = []
    for source in profile_documents(docs, sandbox=sandbox, structure=structure,
                                    anchor=anchor, defining=document):
        label = _type_label(source)
        entries = placed = 0
        for row in _rows(source):
            pairs = _pairs(row)
            if not pairs or _field(sandbox, pairs[0][0]) != id_field:
                continue
            entries += 1
            node = _as_text(pairs[0][1])
            if node not in denoted:
                continue
            placed += 1
            fields = []
            for marker, value in pairs[1:]:
                name = _field(sandbox, marker)
                text = _as_text(value)
                if name == _SLOT_FIELD:
                    shown = (slots.resolve(text) if slots is not None else "") or text
                else:
                    shown = decode_label(text)
                fields.append({"label": name.replace("_", " "), "value": shown})
            profiles.setdefault(node, []).append({
                "type": label, "document": _name(source),
                "label": _tail_label(row), "fields": fields,
            })
        types.append({"label": label, "document": _name(source),
                      "archetype": _as_text(_metadata(source).get("archetype")),
                      "entries": entries, "placed": placed})

    # [address, title, children] in address order. The parent is the address less its last
    # segment and a profile count is the profiles map's, so neither is sent 4,696 times.
    nodes = [[n["full_slug"], n["label"], n["count"]] for n in built["nodes"]]
    # The nodes the structure denotes and the document defines no row for (2026-11-20). An
    # empty title cannot say this: a row may define a node and title it "". A surface that
    # offers to retitle a node needs to know there is a row to rewrite before it offers.
    undefined = [n["full_slug"] for n in built["nodes"] if n["full_slug"] not in built["defined"]]
    return {
        **base,
        "nodes": nodes,
        "undefined": undefined,
        "profiles": profiles,
        "types": types,
        "denoted_count": len(denoted),
        "defined_count": len(built["defined"] & denoted),
        "profiled_count": len(profiles),
        "roots": [n["full_slug"] for n in built["nodes"] if not n["parent_slug"]],
        "max_depth": max((n["depth"] for n in built["nodes"]), default=0),
    }


def _named_for_a_structure(engine: Engine, *, sandbox: str,
                          document_id: str, tenant_id: str) -> bool:
    """Whether ``document_id`` carries the name of a structure ``sandbox``'s anchor denotes.

    A structure's defining document is the one NAMED for it (`defining_document`), so a
    document whose name the anchor does not denote cannot define one, and only the documents
    that can are left to the identity check in :func:`structure_defined_by`. Read from the
    anchor alone, one document. An id that does not parse is not decided here (``True``).
    """
    engine = as_engine(engine)
    from micyte.core.document_naming import CanonicalNameError, parse_canonical_document_id

    if not engine.configured:
        return False
    try:
        parsed = parse_canonical_document_id(_as_text(document_id))
    except CanonicalNameError:
        return True
    store = engine.store
    anchor_id = store.document_id_for(tenant_id=tenant_id, sandbox=sandbox, name="anchor",
                                      msn_id=parsed.msn_id)
    anchor = (store.read_authoritative_document(tenant_id=tenant_id, document_id=anchor_id)
              if anchor_id else None)
    if anchor is None:
        return False
    denoted = {ref["name"] for ref in discover_samras_structures(anchor)}
    return parsed.name in denoted - set(LOCAL_DOMAIN_NAMES) - {"lcl"}


def build_samras_domain_payload(engine: Engine, *, sandbox: str,
                                document_id: str, tenant_id: str = "fnd") -> dict[str, Any] | None:
    """Read ``sandbox`` and build the face for ``document_id``; ``None`` when it defines no
    structure (the caller falls through to its other faces).

    The document view asks this of every document it opens, so the whole sandbox is read
    only for a document NAMED like a structure the anchor denotes (:func:`_named_for_a_structure`);
    every other document is answered from the anchor alone."""
    engine = as_engine(engine)
    if not _named_for_a_structure(engine, sandbox=sandbox, document_id=document_id,
                                  tenant_id=tenant_id):
        return None
    docs, error = read_sandbox_catalog(engine, tenant_id=tenant_id, sandbox=sandbox)
    if error:
        return None
    document = next((d for d in docs if _as_text(getattr(d, "document_id", "")) == document_id), None)
    if document is None:
        return None
    return build_samras_domain(docs, sandbox=sandbox, document=document)


__all__ = [
    "CONTAINER", "SCHEMA", "build_samras_domain", "build_samras_domain_payload",
    "profile_documents", "structure_defined_by",
]
