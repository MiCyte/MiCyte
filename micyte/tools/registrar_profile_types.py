"""``Profile types`` — the registrar's entity types, and where each one's profiles are kept.

Operator, 2026-11-10: *"when I use the director application for my registrar sandbox, there
is not a clear distinction or control of contact card entries vs profiles or profile types"*.

The registrar keeps two kinds of document about an entity, and this tab says which is which:

* the **contact card**, one ``registry`` row per msn, written to ``msn_contact_card``;
* the **profile**, one row in the document its kind keeps: ``legal_entity`` for legal and
  informal entities, ``natural_entity``, ``administrative_entity``.

And the TYPES themselves are the children of the ``entity_class`` node of the registrar's own
local domain (kinds), with theirs as subtypes. Each kind is shown with its archetype's fields,
its document, how many cards and profiles it has and how many of either lack the other; each
subtype with its count. Choosing a type lists its entities, and an entity opens the same
three-part detail the Directory draws.

The same tool as the Directory (``profile_admin_edit``), opened on another view: both read one
model and one set of query parameters, so a type chosen here is the Directory's type filter
too. Composing a new tool id would have changed Director's published package for a view.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

from micyte.core import archetypes as _arc
from micyte.domains.registry import directory as _dir
from micyte.engine import Engine, engine_handed

from ._archetype import read_sandbox_catalog
from ._shared.utilities import as_text as _as_text
from .profile_admin_edit_viewer import (
    _SCHEMA,
    _TENANT_DEFAULT,
    NO_TYPE,
    NODE_PARAM,
    TOOL_ID,
    TYPE_PARAM,
    ProfileAdminEditViewer,
    _notice,
    build_browse_payload,
    build_detail_payload,
)

#: The metadata key a document names its archetype under (`datum_documents` reads it).
_ARCHETYPE_KEY = "archetype"


def _rows(document: Any) -> tuple[Any, ...]:
    return tuple(getattr(document, "rows", ()) or ())


def _declares_archetype(document: Any) -> str:
    metadata = getattr(document, "document_metadata", None)
    return _as_text(metadata.get(_ARCHETYPE_KEY)) if isinstance(metadata, dict) else ""


def _note_of(document: Any) -> str:
    metadata = getattr(document, "document_metadata", None)
    return _as_text(metadata.get("note")) if isinstance(metadata, dict) else ""


def _document_view(name: str, archetype: str, document: Any, registry: Any) -> dict[str, Any]:
    """What a document is: its archetype's fields, and any field its rows carry undeclared."""
    declared = registry.get(archetype) if registry is not None else None
    fields = list(declared.declared_fields) if declared is not None else []
    seen: Counter[str] = Counter()
    for row in _rows(document):
        seen.update({f["field"] for f in _dir.row_view(row)["fields"]})
    return {
        "document": name,
        "archetype": archetype,
        "archetype_found": declared is not None,
        "fields": fields,
        "undeclared": [{"field": field, "rows": count} for field, count in sorted(seen.items())
                       if declared is not None and field not in fields],
        "rows": len(_rows(document)),
        "declared_in_metadata": _declares_archetype(document),
        "note": _note_of(document),
    }


def build_types_payload(documents: dict[str, Any], model: _dir.RegistryDirectoryModel, *,
                        registry: Any = None, selected: str = "") -> dict[str, Any]:
    kinds = model.entity_kinds
    cards: dict[str, str] = {}
    card_rows = _rows(documents.get(_dir.CARD_DOCUMENT))
    for row in card_rows:
        msn, lcl = _dir.row_msn_and_type(row)
        if msn:
            cards.setdefault(msn, lcl)
    # The document's own self-title row names the document and is no card; counted apart so
    # it is neither a card nor "a card with no msn" (which is how it read until 2026-11-11).
    title_rows = sum(1 for row in card_rows if _dir.is_self_title_row(row))
    blank_cards = sum(1 for row in card_rows
                      if not _dir.row_msn_and_type(row)[0] and not _dir.is_self_title_row(row))
    repeated_cards = len(card_rows) - title_rows - blank_cards - len(cards)

    # Every profile row, with the kind it belongs to: by its own type (``row_profile_type``:
    # its lcl_id, or an administrative row's subtype by jurisdiction), else by the document's
    # single kind. A row of a two-kind document with no type has no kind, and is counted as
    # such rather than assigned one.
    profiles: list[tuple[str, str, str, str]] = []      # (document, msn, type, kind node)
    jurisdictions: dict[str, Counter[str]] = {}         # subtype node -> jurisdiction_type counts
    unmapped: Counter[str] = Counter()
    for doc in _dir.PROFILE_DOCUMENTS:
        held_by = [k for k in kinds if k.label in doc.kinds]
        for row in _rows(documents.get(doc.document)):
            msn, _ = _dir.row_msn_and_type(row)
            lcl = _dir.row_profile_type(row, kinds)
            jurisdiction = _dir.row_jurisdiction_type(row)
            if jurisdiction:
                if lcl:
                    jurisdictions.setdefault(lcl, Counter())[jurisdiction] += 1
                else:
                    unmapped[jurisdiction] += 1
            kind = _dir.kind_of(lcl, kinds) if lcl else (held_by[0] if len(held_by) == 1 else None)
            profiles.append((doc.document, msn, lcl, kind.node if kind else ""))
    profiled = {msn for _, msn, _, _ in profiles}
    profile_kind: dict[str, str] = {}
    for _, msn, _, kind_node in profiles:
        profile_kind.setdefault(msn, kind_node)

    out_kinds: list[dict[str, Any]] = []
    notes: list[str] = []
    for kind in kinds:
        doc = _dir.profile_document_for(kind)
        mine = [p for p in profiles if p[3] == kind.node]
        kind_cards = [m for m, lcl in cards.items() if _dir.kind_of(lcl, kinds) is kind]
        typed = any(p[2] for p in mine)
        out_kinds.append({
            "node": kind.node, "label": kind.label,
            "document": doc.document if doc else "",
            "profile_label": doc.label if doc else "",
            "archetype": doc.archetype if doc else "",
            "cards": len(kind_cards),
            "profiles": len(mine),
            "cards_without_profile": sum(1 for m in kind_cards if m not in profiled),
            "cards_with_profile_of_another_kind": sum(
                1 for m in kind_cards if m in profiled and profile_kind[m] != kind.node),
            "profiles_without_card": sum(1 for p in mine if p[1] not in cards),
            "types_recorded": typed,
            # Where a profile's type is read from: legal_entity rows carry it as lcl_id; an
            # administrative row's is its jurisdiction_type crossed to a subtype.
            "type_from": ("jurisdiction_type" if kind.label == _dir.ADMIN_KIND_LABEL
                          else "lcl_id" if doc is not None and doc.document == "legal_entity"
                          else ""),
            "kind_only": sum(1 for p in mine if p[2] == kind.node),
            "subtypes": [{"node": node, "label": label,
                          "profiles": sum(1 for p in mine if p[2] == node),
                          "from": [{"value": value, "profiles": count} for value, count
                                   in sorted(jurisdictions.get(node, Counter()).items())]}
                         for node, label in kind.subtypes],
        })
        if doc is None:
            notes.append(f"{kind.label} has no profile document.")
        elif kind.subtypes and mine and not typed:
            notes.append(f"{doc.document} rows carry no type, so the {kind.label} subtypes "
                         f"({', '.join(label for _, label in kind.subtypes)}) are not used by "
                         "any profile.")
    if blank_cards:
        notes.append(f"Contact card rows with no msn_id: {blank_cards}. No entity can be found "
                     "by them, so neither the Directory nor the map lists them.")
    if repeated_cards:
        notes.append(f"Contact card rows repeating an msn already carded: {repeated_cards}. "
                     "The first row is the one read.")
    if unmapped:
        notes.append("Administrative rows whose jurisdiction_type has no administrative "
                     "subtype in directory.ADMIN_SUBTYPE_OF_JURISDICTION: "
                     + ", ".join(f"{value} {count}" for value, count in sorted(unmapped.items()))
                     + ".")
    placeholders = Counter(msn for _, msn, _, _ in profiles if _dir.is_placeholder_msn(msn))
    if placeholders:
        many = len(placeholders) != 1
        notes.append(f"{sum(placeholders.values()):,} profile rows are filed under "
                     f"{len(placeholders):,} placeholder {'msns' if many else 'msn'}"
                     " (a place followed by zeros: no "
                     "address yet): " + ", ".join(f"{msn} ({n})" for msn, n in sorted(placeholders.items()))
                     + ". Each entity needs its address to be given an msn of its own.")
    untyped_profiles = sum(1 for p in profiles if not p[3])
    if untyped_profiles:
        notes.append(f"{untyped_profiles} profile rows carry no type their document can "
                     "place in a kind.")

    docs = [_document_view(_dir.CARD_DOCUMENT, _dir.CARD_ARCHETYPE,
                           documents.get(_dir.CARD_DOCUMENT), registry)]
    docs += [_document_view(doc.document, doc.archetype, documents.get(doc.document), registry)
             for doc in _dir.PROFILE_DOCUMENTS]
    if not any(d["declared_in_metadata"] for d in docs):
        notes.append("None of these documents names its archetype in its metadata; the "
                     "pairing shown here is declared in code (directory.PROFILE_DOCUMENTS).")
    for d in docs:
        if d["declared_in_metadata"] and d["declared_in_metadata"] != d["archetype"]:
            notes.append(f"{d['document']} names {d['declared_in_metadata']} in its metadata; "
                         f"the registrar's vocabulary pairs it with {d['archetype']}.")
        elif not d["declared_in_metadata"] and any(o["declared_in_metadata"] for o in docs):
            notes.append(f"{d['document']} names no archetype in its metadata.")
    if not kinds:
        notes.append("The registrar's local domain has no single node labelled "
                     f"{_dir.ENTITY_CLASS_LABEL!r}, so it declares no entity types.")

    payload: dict[str, Any] = {
        "schema": _SCHEMA,
        "tool_id": TOOL_ID,
        "mode": "types",
        "type_param": TYPE_PARAM,
        "node_param": NODE_PARAM,
        "card": {"label": "Contact card", "count": len(cards), "rows": len(card_rows),
                 "title_rows": title_rows,
                 "untyped": sum(1 for lcl in cards.values() if not lcl),
                 "untyped_value": NO_TYPE},
        "kinds": out_kinds,
        "documents": docs,
        "notes": notes,
        "missing_documents": list(model.missing_documents),
    }
    if selected:
        kind = _dir.kind_of(selected, kinds)
        label = ("no type" if selected == NO_TYPE
                 else (kind.label_of(selected) if kind is not None else "") or selected)
        payload["selected"] = {"node": selected, "label": label,
                               "kind_label": kind.label if kind is not None else ""}
        payload["browse"] = build_browse_payload(model, profile_type=selected)
    return payload


class ProfileTypesView(ProfileAdminEditViewer):
    """The Profile types tab of Director ~ Registrar: the Directory's tool, by type first.

    Not registered: the registry holds the tool once, under its id, and this is a view of it.
    """

    label = "Profile types"
    summary = "The registrar's entity types, their archetypes and documents, and their counts."

    @engine_handed
    def build_panel_payload(
        self, *, engine: Engine, sandbox_id: str, document_id: str,
        datum_address: str, extra_query: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        documents, err = read_sandbox_catalog(
            engine, tenant_id=_TENANT_DEFAULT, sandbox=_dir.SANDBOX)
        if err:
            return _notice(err)
        by_name = _dir.registrar_documents(documents)
        if not by_name:
            return _notice("the registrar sandbox is not readable from here")
        model = _dir.build_directory_model(documents)
        query = extra_query or {}
        node = _as_text(query.get(NODE_PARAM))
        if node:
            return build_detail_payload(by_name, model, node, all_documents=list(documents))
        library, _ = read_sandbox_catalog(
            engine, tenant_id=_TENANT_DEFAULT, sandbox=_arc.ARCHETYPE_SANDBOX)
        return build_types_payload(by_name, model, registry=_arc.registry_for(library),
                                   selected=_as_text(query.get(TYPE_PARAM)))


__all__ = ["ProfileTypesView", "build_types_payload"]
