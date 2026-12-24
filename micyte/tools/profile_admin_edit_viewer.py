"""``profile_admin_edit`` — browse any registry node, then curate its entries.

What it is for
--------------
The registry knows 235 nodes and holds very little about most of them. 121 of the 123 farm
legal entities have no instance of their own, so the registrar is their directory, and until now
nothing could edit that directory except the map-shaped MSN Node Manager — which only sees the
177 nodes that publish an ag profile, and only edits the ag profile itself.

This browses the **card directory**, so a township with no farm stand is still findable, and it
edits the scalar **entries** on a profile row.

It drew and wrote the **events** that say when a farm is open until 2026-11-30, when the
operator moved every piece of farm material to AgNet ("There is a ton of leftover farm-related
material in the register. That should only exist in Agnet"). The event logs are AgNet's now and
are edited on the farm's AgNet profile (``registrar_portal``); this directory shows what the
registrar holds — who an entity is, where, and how to reach it — and no farm's type or hours.

How it relates to the Network Browser
-------------------------------------
Same model — :mod:`micyte.domains.registry.directory`. The Browser is the read surface and stays
read-only; this is the write surface. Sharing ``build_directory_model`` / ``build_profile`` means
the operator edits exactly what the Browser shows, including sections from documents neither
module names, because a profile is assembled by scanning the sandbox rather than from a list.
"""

from __future__ import annotations

from typing import Any

from micyte.domains.registry import addressing as _ad
from micyte.domains.registry import directory as _dir
from micyte.engine import Engine, engine_handed
from micyte.ports.datum_write_policy import DeclaredWrite
from micyte.state_machine.portal_shell.shell_schemas import WORKBENCH_UI_TOOL_ROUTE

from ._archetype import read_sandbox_catalog
from ._registry import register
from ._requirements import REGISTRAR
from ._shared.utilities import as_text as _as_text

_TENANT_DEFAULT = "fnd"
_SCHEMA = "mycite.v2.portal.workbench.tool.profile_admin_edit.v1"
TOOL_ID = "profile_admin_edit"

NODE_PARAM = "profile_node"
REGION_PARAM = "profile_region"
QUERY_PARAM = "profile_q"
#: Narrows the list to one profile type: a kind (every entity of it) or a subtype. ``none``
#: lists the cards that carry no type at all, which is a state worth finding, not hiding.
TYPE_PARAM = "profile_type"
NO_TYPE = "none"

#: Who the detail is drawn for. ``registrar`` is Director's Directory: every field, and the
#: forms. ``visitor`` is someone else's profile seen from the walkthrough: nothing editable,
#: the card's published fields only (a business's email among them since 2026-12-02, never a
#: person's), and a natural person's profile row only through a lens that stands for them.
#: One payload read by two audiences leaks the private reading unless the builder is told
#: which one it is drawing for.
AUDIENCE_REGISTRAR = "registrar"
AUDIENCE_VISITOR = "visitor"
_VISITOR_CARD_FIELDS = frozenset({"lcl_id", "dns", "website"})
_VISITOR_PROFILE_DOCUMENTS = frozenset({"legal_entity", _dir.ADMIN_ENTITY_DOCUMENT})
#: The same rule for a PROFILE row a visitor is shown, and for the same reason it is a list
#: of what is published, not of what is withheld: a row gains cells over time, and a cell the
#: registrar's vocabulary has no word for arrives under its marker, which no list of private
#: names would match. A business's email and phone are on it (2026-12-02): a legal entity's
#: values are addressed to the VISIBLE address, so every reader reads them (`addressing`).
_VISITOR_PROFILE_FIELDS = frozenset({"title", "lcl_id", "dns", "website", "jurisdiction_type",
                                     "region_polygon_ref", "bio", "email", "nominal"})
_VISITOR_FIELDS = {"card": _VISITOR_CARD_FIELDS, "profile": _VISITOR_PROFILE_FIELDS}
#: A PERSON's row, for a visitor who stands for them (is them, or holds a contract with
#: them): their values are addressed to the HIDDEN address, and that visitor's lens opens
#: them. Any other visitor is not shown the row at all.
_PERSON_DOCUMENT = "natural_entity"
#: What a person's row is labelled for every reader but the registrar.
PERSON_ROW_LABEL = "person"
_VISITOR_PERSON_FIELDS = frozenset({"ruiqi_id", "email", "nominal", "website", "bio"})

SAVE_ENTRY_ROUTE = "/portal/api/v2/registrar/save_profile_entry"
#: Where the form sends a photo: the page crops it square and re-encodes it, the door checks
#: and cleans the bytes again (`profile_photo_runtime`).
SET_PHOTO_ROUTE = "/portal/api/v2/registrar/set_profile_photo"
#: Where the registrar's own view reads a PERSON's photo: sealed to the hidden address, so
#: never on the open photo route (`addressing`).
PERSON_PHOTO_ROUTE = "/portal/api/v2/registrar/person_photo/"

#: How many nodes an unfiltered browse lists. The directory is 235 nodes; showing all of them
#: with no filter makes the search box look broken. The payload always reports the true total
#: beside the shown count so a truncation is never mistaken for an empty registry.
_BROWSE_LIMIT = 60

#: Which documents' rows carry editable fields, and what to call each field in the form. Kept in
#: step with ``registrar_write_runtime.EDITABLE`` by a test rather than by hope: a field offered
#: here that the runtime refuses is a form that silently does nothing.
#:
#: ``farm_profile`` was removed here on 2026-08-22, in step with its retirement from
#: ``registrar_write_runtime.EDITABLE``. The form had been offering six fields the runtime
#: could not write — the document left this sandbox in Phase 3b — which is the exact failure
#: the note above names: "a field offered here that the runtime refuses is a form that
#: silently does nothing". Farm sections still RENDER, because ``_editable_rows`` returns
#: sections with no declared fields; they are read-only until the agnet anchor declares
#: writable field babelettes.
#:
#: ``lcl_id`` on ``legal_entity`` is the profile's TYPE (2026-11-10). It is drawn as a select of
#: the row's kind and that kind's subtypes, never a text box, and the runtime checks the value
#: the same way: a type outside the row's kind is refused, because a kind move also changes the
#: contact card's type and is a separate act.
#:
#: ``mailing_msn`` (2026-11-29) is where the entity's mail goes when it is not its legal
#: address: the msn of a house the registrar holds, typed as an address and checked by the
#: runtime, which refuses the entity's own msn and anything above a house.
#:
#: ``brand_color`` (2026-11-29) is a business's brand colours, up to ten, typed in one box as
#: ``#rrggbb`` separated by commas; the runtime stores each as its 24 bits.
#:
#: ``monogram`` (2026-11-30) is the letters a business is shown by (a session, a profile's
#: face), one to three printable ASCII characters; the runtime stores them as 24 bits. Offered
#: only where the registrar's anchor types the field (`monogram_field.grounded`): the runtime
#: refuses it anywhere else, and a box that is always refused is the silent form above.
#:
#: ``bio`` (2026-12-02) is what a business says about itself, plain text in a note's shape
#: (lines of 64 characters, 2,048 in all), offered where the anchor types it as the monogram
#: is. ``photo_ref`` is its picture: never typed, only uploaded through
#: :data:`SET_PHOTO_ROUTE` or removed, which is the host's takedown.
EDITABLE_FIELDS: dict[str, tuple[tuple[str, str], ...]] = {
    "legal_entity": (("lcl_id", "Type"), ("dns", "DNS"), ("email", "Email"), ("nominal", "Phone"),
                     ("mailing_msn", "Mailing address (msn)"),
                     ("brand_color", "Brand colours (#rrggbb, up to 10)"),
                     ("monogram", "Monogram (up to 3 letters)"),
                     ("bio", "Bio (up to 2,048 characters)"), ("photo_ref", "Photo")),
    "registry": (("dns", "DNS"), ("email", "Email"), ("website", "Website")),
    # A person (2026-12-02): what they are reached by and what they say, each sealed to the
    # hidden address by the door that writes it, and shown here opened, for the registrar
    # that keeps them.
    "natural_entity": (("email", "Email"), ("nominal", "Phone"),
                       ("bio", "Bio (up to 2,048 characters)"), ("photo_ref", "Photo")),
}
#: The field a profile's type is written to.
TYPE_FIELD = "lcl_id"
#: Fields a row holds as a RUN, shown in one box with their values joined. Read by the last
#: value alone, the box would show one colour of five, and a save would keep only that one.
RUN_FIELDS = frozenset({"brand_color"})
#: Fields a row holds as a run of LINES, shown in one text box with the lines joined by line
#: breaks: a bio.
TEXT_FIELDS = frozenset({"bio"})


def _notice(message: str) -> dict[str, Any]:
    return {"schema": _SCHEMA, "tool_id": TOOL_ID, "mode": "browse", "notice": message}


# --------------------------------------------------------------------------- #
# Browse
# --------------------------------------------------------------------------- #
def _matches(node: _dir.Node, needle: str) -> bool:
    if not needle:
        return True
    haystack = " ".join([node.title, node.msn_id, node.dns, node.website,
                         node.region_label, node.county_label]).lower()
    return needle in haystack


def _effective_type(node: _dir.Node) -> str:
    """The most specific type on record: the profile's when it carries one, else the card's."""
    return node.profile_type or node.entity_kind


def _type_label(node: _dir.Node, kinds: tuple[_dir.EntityKind, ...]) -> str:
    """``legal · llc``: the kind, then the subtype when the profile names one."""
    kind = _dir.kind_of(_effective_type(node), kinds)
    if kind is None:
        return node.entity_kind_label or node.entity_kind
    sub = node.profile_type if node.profile_type and node.profile_type != kind.node else ""
    return f"{kind.label} · {kind.label_of(sub) or sub}" if sub else kind.label


def _of_type(node: _dir.Node, wanted: str) -> bool:
    if not wanted:
        return True
    held = _effective_type(node)
    if wanted == NO_TYPE:
        return not held
    return held == wanted or held.startswith(wanted + "-")


def _type_options(model: _dir.RegistryDirectoryModel) -> list[dict[str, Any]]:
    """Every kind and subtype, each with how many listed nodes it would show."""
    out: list[dict[str, Any]] = []
    for kind in model.entity_kinds:
        out.append({"value": kind.node, "label": kind.label, "depth": 0,
                    "count": sum(1 for n in model.nodes if _of_type(n, kind.node))})
        out += [{"value": node, "label": label, "depth": 1,
                 "count": sum(1 for n in model.nodes if _of_type(n, node))}
                for node, label in kind.subtypes]
    untyped = sum(1 for n in model.nodes if not _effective_type(n))
    if untyped:
        out.append({"value": NO_TYPE, "label": "no type", "depth": 0, "count": untyped})
    return out


def build_browse_payload(model: _dir.RegistryDirectoryModel, *, region: str = "",
                         needle: str = "", profile_type: str = "") -> dict[str, Any]:
    needle = needle.strip().lower()
    selected = [n for n in model.nodes
                if (not region or n.region_node == region or n.county_node == region)
                and _of_type(n, profile_type) and _matches(n, needle)]
    selected.sort(key=lambda n: (n.title.lower(), n.msn_id))
    return {
        "schema": _SCHEMA,
        "tool_id": TOOL_ID,
        "mode": "browse",
        "node_param": NODE_PARAM,
        "region_param": REGION_PARAM,
        "query_param": QUERY_PARAM,
        "type_param": TYPE_PARAM,
        "selected_region": region,
        "selected_type": profile_type,
        "type_options": _type_options(model),
        "query": needle,
        "total_nodes": len(model.nodes),
        "match_count": len(selected),
        "shown_count": min(len(selected), _BROWSE_LIMIT),
        "regions": [
            {"node": r.node, "label": r.label, "depth": r.depth,
             "jurisdiction_type": r.jurisdiction_type, "node_count": r.node_count}
            for r in model.regions if r.node_count
        ],
        "nodes": [
            {"msn_id": n.msn_id, "title": n.title, "entity_kind": n.entity_kind,
             "entity_kind_label": n.entity_kind_label,
             "type_label": _type_label(n, model.entity_kinds), "region_label": n.region_label,
             "county_label": n.county_label, "dns": n.dns}
            for n in selected[:_BROWSE_LIMIT]
        ],
        "missing_documents": list(model.missing_documents),
    }


# --------------------------------------------------------------------------- #
# Detail
# --------------------------------------------------------------------------- #
def _type_control(value: str, kinds: tuple[_dir.EntityKind, ...], label: str,
                  document: str = "") -> dict[str, Any] | None:
    """The Type select for a profile row, or ``None``.

    Offered: the row's kind and its subtypes, then every other kind the row's DOCUMENT keeps
    (``legal_entity`` keeps legal and informal), each with its subtypes. Choosing one of those
    is a kind move, which also changes the contact card's type (2026-11-11); each option says
    its kind so the form can say so before it saves. ``None`` when the row's type is not one the
    entity_class branch declares: there is then no kind to offer a choice within, and the
    detail says so in its notes instead.
    """
    kind = _dir.kind_of(value, kinds)
    if kind is None or not kind.holds(value):
        return None
    held = _dir.profile_document_named(document)
    others = [k for k in kinds if k is not kind and held is not None and k.label in held.kinds]
    options: list[dict[str, Any]] = []
    for each in (kind, *others):
        options.append({"value": each.node, "label": f"{each.label}, no subtype",
                        "kind": each.node, "kind_label": each.label})
        options += [{"value": node, "label": sub, "kind": each.node, "kind_label": each.label}
                    for node, sub in each.subtypes]
    return {
        "field": TYPE_FIELD, "label": label, "value": value,
        "kind": kind.node, "kind_label": kind.label,
        "other_kinds": [k.label for k in others],
        "options": options,
    }


def _derived_type_field(view: dict[str, Any], kinds: tuple[_dir.EntityKind, ...],
                        labels: dict[str, str]) -> dict[str, Any] | None:
    """An administrative row's type, shown as a field: its jurisdiction_type crossed to the
    registrar's subtype (``directory.ADMIN_SUBTYPE_OF_JURISDICTION``). Read-only, because
    the row stores the jurisdiction, not the type."""
    jurisdiction = next((f["value"] for f in view["fields"] if f["field"] == "jurisdiction_type"), "")
    if not jurisdiction or any(f["field"] == TYPE_FIELD for f in view["fields"]):
        return None
    subtype = _dir.ADMIN_SUBTYPE_OF_JURISDICTION.get(jurisdiction, "")
    admin = next((k for k in kinds if k.label == _dir.ADMIN_KIND_LABEL), None)
    node = next((n for n, label in (admin.subtypes if admin else ()) if label == subtype), "")
    return {"field": "type", "field_label": "type", "value": node,
            "display": (f"{labels.get(node, subtype)} (from jurisdiction_type {jurisdiction})"
                        if node else f"none: jurisdiction_type {jurisdiction} has no "
                                     "administrative subtype"),
            "derived": True}


def _opened(view: dict[str, Any], *, msn_id: str, lens: Any) -> dict[str, Any]:
    """``view`` with each addressed value read through ``lens``: a code opened where the
    reader stands for the row's subject, the mask where it does not."""
    if not any(_ad.is_code(f.get("value")) for f in view["fields"]):
        return view
    return {**view, "fields": [
        {**f, "value": _ad.read(f["value"], subject=msn_id, field=f["field"], lens=lens)}
        if _ad.is_code(f.get("value")) else f for f in view["fields"]]}


def _entry(document: str, view: dict[str, Any], *, part: str, kinds: tuple[_dir.EntityKind, ...],
           labels: dict[str, str], audience: str,
           untyped: frozenset[str] = frozenset(), msn_id: str = "",
           lens: Any = None, person: bool = False) -> dict[str, Any]:
    """One row of one part, annotated with the fields a form may set.

    A row from a document with no declared editable fields is still returned: it is what the
    node holds, and hiding it would make the editor a different view of the data than the
    Browser shows. A person's values are read through ``lens`` (`addressing`).
    """
    view = _opened(view, msn_id=msn_id, lens=lens)
    fields = [dict(f) for f in view["fields"]]
    if audience == AUDIENCE_VISITOR:
        # Every part, and a part with no list publishes nothing: the card was narrowed and
        # the profile row beside it was not, so a visitor read whatever the row held.
        published = (_VISITOR_PERSON_FIELDS if document == _PERSON_DOCUMENT
                     else _VISITOR_FIELDS.get(part, frozenset()))
        if part == "card" and not person:
            # A business's card email is its public contact (`addressing`: VISIBLE).
            published = published | {"email"}
        fields = [f for f in fields if f["field"] in published]
    for f in fields:
        if f["field"] == "nominal":
            # The registrar's phone is a borrowed field; a reader is told what it holds.
            f["field_label"] = "phone"
        if f["field"] == TYPE_FIELD:
            f["field_label"] = "type"
            if labels.get(f["value"]):
                f["display"] = f"{labels[f['value']]} ({f['value']})"
    derived = _derived_type_field(view, kinds, labels) if part == "profile" else None
    if derived is not None:
        fields.insert(0, derived)
    held: dict[str, str] = {}
    for f in view["fields"]:
        name = f["field"]
        held[name] = (", ".join(v for v in (held.get(name, ""), f["value"]) if v)
                      if name in RUN_FIELDS
                      else "\n".join((*([held[name]] if name in held else []), f["value"]))
                      if name in TEXT_FIELDS else f["value"])
    editable: list[dict[str, Any]] = []
    if audience == AUDIENCE_REGISTRAR:
        for key, label in EDITABLE_FIELDS.get(document, ()):
            if key in untyped:
                continue
            if person and part == "card" and key == "email":
                # A person's email is on their profile row, sealed (`addressing`); a card's
                # cell is plain, so the card offers none (the door refuses one too).
                continue
            value = held.get(_RUNTIME_FIELD_SOURCE.get(key, key), "")
            if key == TYPE_FIELD:
                control = _type_control(value, kinds, label, document)
                if control is not None:
                    editable.append(control)
                continue
            if key in TEXT_FIELDS:
                editable.append({"field": key, "label": label, "value": value.rstrip("\n"),
                                 "multiline": True, "max_chars": 2048})
                continue
            if key == "photo_ref":
                # The row's view leaves its msn out (`row_view`), so the caller names whose
                # row this is.
                msn = msn_id
                # The slot rides on the address so a new picture is a new address; the open
                # route answers by the row, never by a slot the page names.
                # A person's photo is addressed like their name: never the open route, the
                # registrar's own, which opens it for the registrar alone.
                base = PERSON_PHOTO_ROUTE if document == _PERSON_DOCUMENT else _dir.PHOTO_PATH
                editable.append({"field": key, "label": label, "value": value, "photo": {
                    "src": f"{base}{msn}?s={value}" if value and msn else "",
                    "accept": "image/png,image/jpeg", "side": 512}})
                continue
            editable.append({"field": key, "label": label, "value": value})
    # A row's label is read by everyone who is sent the row, and a person's could be a slug
    # of their name (a card their own instance declared): outside the registrar it is the
    # same word for every person, as their title is.
    label = (PERSON_ROW_LABEL if audience != AUDIENCE_REGISTRAR
             and (person or document == _PERSON_DOCUMENT) else view["label"])
    return {"document": document, "part": part, "datum_address": view["datum_address"],
            "label": label, "fields": fields, "editable": editable}


def _person_title(documents: list[Any], msn_id: str, lens: Any) -> str:
    """A person's name as ``lens`` opens it, or ``""`` (the node's title, the mask, stands)."""
    if lens is None or not lens.stands(msn_id):
        return ""
    facts = _dir.entity_facts(documents, [msn_id], lens=lens).get(msn_id) or {}
    title = _as_text(facts.get("title"))
    return title if facts.get("kind") == "natural" and title != _ad.MASK else ""


def retitled(model: _dir.RegistryDirectoryModel, documents: list[Any],
             lens: Any) -> _dir.RegistryDirectoryModel:
    """``model`` with each person ``lens`` stands for listed by their name, so the registrar
    that keeps the names finds people by them."""
    import dataclasses

    people = [n.msn_id for n in model.nodes if n.title == _ad.MASK]
    if lens is None or not people:
        return model
    facts = _dir.entity_facts(documents, [m for m in people if lens.stands(m)], lens=lens)
    names = {m: _as_text(f.get("title")) for m, f in facts.items()
             if f.get("kind") == "natural" and _as_text(f.get("title")) not in ("", _ad.MASK)}
    if not names:
        return model
    return dataclasses.replace(model, nodes=tuple(
        dataclasses.replace(n, title=names[n.msn_id]) if n.msn_id in names else n
        for n in model.nodes))


def _held(entry: dict[str, Any], field: str) -> str:
    return next((f["value"] for f in entry["fields"] if f["field"] == field), "")


def _notes(card: dict[str, Any] | None, card_kind: _dir.EntityKind | None, card_type: str,
           profiles: list[dict[str, Any]], kinds: tuple[_dir.EntityKind, ...],
           msn_id: str = "") -> list[str]:
    """Every way the card and the profile disagree, in words. Nothing here is corrected."""
    notes: list[str] = []
    if card is None:
        notes.append("No contact card. This entity is not in the card directory, so the "
                     "Directory list, the map and the network cannot find it.")
    elif not card_type:
        notes.append("The contact card carries no type.")
    elif card_kind is None:
        notes.append(f"The contact card's type {card_type} is not one of the registrar's "
                     "entity kinds.")
    if card_kind is not None and not profiles:
        expected = _dir.profile_document_for(card_kind)
        where = expected.document if expected else "no profile document"
        notes.append(f"No profile. The card says {card_kind.label}, and {where} has no row "
                     "for this entity.")
    if len(profiles) > 1:
        notes.append(f"{len(profiles)} profile rows carry this msn; the Directory list reads "
                     "the first.")
    if msn_id and _dir.is_placeholder_msn(msn_id):
        notes.append("This msn is a placeholder: a place followed by zeros, with no county, "
                     "street or house. "
                     + (f"Its {len(profiles)} profile rows are separate entities with no address "
                        "yet; each needs its address to be given an msn of its own."
                        if len(profiles) > 1 else
                        "The entity has no address yet; with one, it can be given a real msn."))
    for entry in profiles:
        doc = _dir.profile_document_named(entry["document"])
        if card_kind is not None and doc is not None and card_kind.label not in doc.kinds:
            notes.append(f"The profile is kept in {doc.document}, which holds "
                         f"{' and '.join(doc.kinds)} entities; the card says {card_kind.label}.")
        derived = next((f for f in entry["fields"] if f.get("derived")), None)
        if derived is not None and not derived["value"]:
            notes.append(f"The profile's type is {derived['display']}.")
        value = _held(entry, TYPE_FIELD) or (derived["value"] if derived is not None else "")
        own = _dir.kind_of(value, kinds) if value else None
        if value and (own is None or not own.holds(value)):
            notes.append(f"The profile's type {value} is not one of the registrar's entity "
                         "types, so it cannot be changed here.")
        elif own is not None and card_kind is not None and own.node != card_kind.node:
            notes.append(f"The card says {card_kind.label}; the profile's type is "
                         f"{own.label_of(value)}, a {own.label} type.")
        card_dns = _held(card, "dns") if card is not None else ""
        profile_dns = _held(entry, "dns")
        if card_dns and profile_dns and card_dns != profile_dns:
            notes.append(f"DNS differs: the card has {card_dns}, the profile has {profile_dns}. "
                         "The card's is the one the network publishes.")
    return notes


#: A form field's name is the runtime's, but the value shown comes from the marker's own label
#: in the field registry, and the two do not always match. Empty since the ``farm_profile``
#: retirement — its ``parcel_number``/``identification`` and ``county``/``region_polygon_ref``
#: were the only pairs that differed. Every field now offered is named the same on both sides,
#: so ``_editable_rows`` falls through to the key itself. Kept because the next renamed field
#: belongs here, and a form showing blank for a slot that holds data is the bug it prevents.
_RUNTIME_FIELD_SOURCE: dict[str, str] = {}

def _untyped_fields(documents: dict[str, Any]) -> frozenset[str]:
    """The fields the form leaves out because the registrar's anchor does not type them yet:
    the monogram and the bio, each until its babelette is grounded."""
    from micyte.core.datum_ops import bio_field, monogram_field
    from micyte.core.datum_ops import field_registry as _fr

    anchor = documents.get("anchor")
    return frozenset(
        field.FIELD for field in (monogram_field, bio_field)
        if anchor is None or not field.grounded(anchor, namespace=_fr.REGISTRAR))


def build_detail_payload(documents: dict[str, Any], model: _dir.RegistryDirectoryModel,
                         msn_id: str, *, all_documents: list[Any],
                         audience: str = AUDIENCE_REGISTRAR, lens: Any = None) -> dict[str, Any]:
    """One entity in three parts: its contact card, its profile, and what else is on record.

    ``entries`` keeps every row, each with its ``part``; ``parts`` names what each part is
    (document, archetype) and ``notes`` says where the card and the profile disagree.

    ``lens`` is the reader's (`addressing`): a person's values are opened through it, and a
    visitor is shown a person's row only when it stands for them.
    """
    profile = _dir.build_profile(all_documents, msn_id, model=model)
    lcl = model.lcl_labels
    kinds = model.entity_kinds
    node = model.node(msn_id)
    visitor = audience == AUDIENCE_VISITOR

    card_row = _dir.card_row(documents, msn_id)
    # The kind decides (`addressing`): a natural row, or a card typed natural with none yet.
    person = (any(s.document == _PERSON_DOCUMENT for s in profile.sections)
              or msn_id in _dir.person_msns(documents, kinds))
    card = (_entry(_dir.CARD_DOCUMENT, _dir.row_view(card_row), part="card", kinds=kinds,
                   labels=lcl, audience=audience, person=person)
            if card_row is not None else None)
    card_type = node.entity_kind if node is not None else ""
    card_kind = _dir.kind_of(card_type, kinds)
    profiles: list[dict[str, Any]] = []
    also: list[dict[str, Any]] = []
    untyped = _untyped_fields(documents)
    for section in profile.sections:
        is_profile = _dir.profile_document_named(section.document) is not None
        stands = (section.document == _PERSON_DOCUMENT and lens is not None
                  and lens.stands(msn_id))
        if visitor and (not is_profile or (section.document not in _VISITOR_PROFILE_DOCUMENTS
                                           and not stands)):
            continue
        for row in section.rows:
            entry = _entry(section.document, row, part="profile" if is_profile else "also",
                           kinds=kinds, labels=lcl, audience=audience, untyped=untyped,
                           msn_id=msn_id, lens=lens)
            (profiles if is_profile else also).append(entry)
    shown = (_dir.profile_document_named(profiles[0]["document"]) if profiles
             else _dir.profile_document_for(card_kind))

    # The card's values are the card part's to show now; the identity block keeps what is
    # the entity's rather than one document's (msn, type, place).
    identity = [(label, value) for label, value in profile.identity
                if label not in ("entity kind", "dns", "website")]
    if node is not None and (node.entity_kind or node.profile_type):
        identity.insert(1, ("type", _type_label(node, kinds)))
    return {
        "schema": _SCHEMA,
        "tool_id": TOOL_ID,
        "mode": "detail",
        "node_param": NODE_PARAM,
        "back": {"label": "Back to nodes", "param": NODE_PARAM, "value": ""},
        "read_only": visitor,
        "msn_id": msn_id,
        "title": _person_title(all_documents, msn_id, lens) or profile.title or msn_id,
        "identity": [{"label": label, "value": value} for label, value in identity],
        # The place chain is READ-ONLY here on purpose. Every rung is an msn segment, so
        # changing one is a re-addressing of the node and everything under it — a migration,
        # not a field edit. Showing it says where the node stands and, when a rung reads wrong,
        # names exactly which one.
        "place": [
            {"depth": level.depth, "band": level.band, "node": level.node,
             "label": level.label, "has_polygon": level.has_polygon}
            for level in profile.place
        ],
        "contains": [dict(entry) for entry in profile.contains],
        "entries": [*([card] if card is not None else []), *profiles, *also],
        "parts": {
            "card": {"label": "Contact card", "document": _dir.CARD_DOCUMENT,
                     "archetype": _dir.CARD_ARCHETYPE,
                     "summary": "What the network publishes about this entity, one card per "
                                "msn. Its type is the kind; the profile names the subtype."},
            "profile": {"label": shown.label if shown else "Profile",
                        "document": shown.document if shown else "",
                        "archetype": shown.archetype if shown else "",
                        "summary": "The row in the document this kind of entity is kept in."},
            "also": {"label": "Also on record",
                     "summary": "Rows other registrar documents hold for this entity. "
                                "Read-only here."},
        },
        "notes": [] if visitor else _notes(card, card_kind, card_type, profiles, kinds, msn_id),
        "routes": {
            "save_entry": SAVE_ENTRY_ROUTE,
            "set_photo": SET_PHOTO_ROUTE,
        },
        "editable_documents": [] if visitor else sorted(EDITABLE_FIELDS),
    }


# --------------------------------------------------------------------------- #
class ProfileAdminEditViewer:
    """Browse the registry and edit a node's entries."""

    tool_id = TOOL_ID
    writes = (
        DeclaredWrite(document_kind="registrar_profile", action="save_profile_entry"),
        DeclaredWrite(document_kind="registrar_profile", action="set_profile_photo"),
    )
    label = "Profile Admin"
    summary = "Browse any registry node and curate its profile entries."
    route = WORKBENCH_UI_TOOL_ROUTE
    #: Scoped to the instance kind this belongs to — see tools/_requirements.
    requires = REGISTRAR

    applies_to_archetype: tuple[str, ...] = ()
    applies_to_source_kind: tuple[str, ...] = ()
    wants_surface_query = True

    @engine_handed
    def build_panel_payload(
        self, *, engine: Engine, sandbox_id: str, document_id: str,
        datum_address: str, extra_query: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        # The registrar sandbox and nothing else: every document this tool draws is one
        # (2026-09-20; the whole-catalog read parsed the 138 MB blob for its 46 MB share).
        documents, err = read_sandbox_catalog(
            engine, tenant_id=_TENANT_DEFAULT, sandbox=_dir.SANDBOX)
        if err:
            return _notice(err)
        by_name = _dir.registrar_documents(documents)
        if not by_name:
            return _notice("the registrar sandbox is not readable from here")
        # The registrar's documents alone (2026-11-30): a farm's AgNet profile — its type, its
        # coordinate, its hours — is AgNet's, drawn on AgNet Profiles. Until then the list
        # carried an "ag profile" column and flagged every township and trade without one.
        # Director is the registrar's own view: its lens is the custodian's, which opens what
        # the registrar keeps sealed (`addressing`). A host that keeps no hidden address
        # installs none, and a person reads as the mask.
        lens = _ad.custodian_lens(engine)
        model = retitled(_dir.build_directory_model(documents), list(documents), lens)
        query = extra_query or {}
        node = _as_text(query.get(NODE_PARAM))
        if node:
            return build_detail_payload(by_name, model, node, all_documents=list(documents),
                                        lens=lens)
        return build_browse_payload(model, region=_as_text(query.get(REGION_PARAM)),
                                    needle=_as_text(query.get(QUERY_PARAM)),
                                    profile_type=_as_text(query.get(TYPE_PARAM)))


register(ProfileAdminEditViewer())
