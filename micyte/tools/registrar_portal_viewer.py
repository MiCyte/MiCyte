"""AgNet Profiles (tool_id ``registrar_portal``) — AgNet's farms, markets and stores, and when
they are open.

A farm keeps its IDENTITY in the registrar: its msn node, its card, its legal row. What AgNet
says about it — its type, where it is, its owners, and the hours its market or stand keeps — is
AgNet's (the operator, 2026-11-30: farm material "should only exist in Agnet", the way a trade
directory's profiles are further expressed in its own channel). This tool is where that is searched,
viewed, edited and created. It was the "MSN Node Manager" over the registrar until then; the id
is persisted and is kept.

It is a *composition*, not a re-implementation:

* BROWSE (no ``registrar_profile`` param): the existing ``network_map`` pane beside the
  existing ``entity_profile_table`` pane, both projected from a single
  :func:`network_map_viewer.build_network_map_payload` read over the registrar and AgNet (via
  the pure :func:`entity_profile_table.build_entity_table_from_net`). A "+ New profile"
  toolbar button opens the create modal.
* DETAIL (``registrar_profile=<label>``): the selected profile's identity card + inline
  fields, its event entries in AgNet's logs (each editable, and "+ New event"), and a back-out
  affordance — the generic select→detail→back mechanic.

Selection is keyed on the profile's UNIQUE ``label`` (an entity's msn node is NOT unique
— one entity can host several profiles). Writes round-trip through the AgNet write family
(``/portal/api/v2/agro/{create,save}_ag_profile`` and ``{create,save,delete}_event``), every
one judged against the ``agnet`` sandbox it lands in.
"""

from __future__ import annotations

from typing import Any

from micyte.core.datum_ops import field_registry as _fr
from micyte.core.datum_ops.event_vocabulary import (
    KIND_HOLIDAY,
    KIND_OFF_SEASON,
    KIND_OPEN_HOURS,
    STRUCTURE_HC,
    STRUCTURE_QC,
    UNIT_DAY,
    UNIT_HOUR,
    UNIT_MINUTE,
    EventVocabulary,
    ordinal,
)
from micyte.domains.registry import addressing as _ad
from micyte.domains.registry import agnet_vocabulary as _av
from micyte.engine import Engine, engine_handed
from micyte.ports.datum_write_policy import DeclaredWrite
from micyte.state_machine.portal_shell.shell_schemas import (
    REGISTRAR_SANDBOX_TOKEN as _REGISTRAR,
)
from micyte.state_machine.portal_shell.shell_schemas import (
    WORKBENCH_UI_TOOL_ROUTE,
)

from ._archetype import document_sandbox, read_sandboxes_catalog
from ._registry import register
from ._requirements import REGISTRAR
from ._shared.utilities import as_text as _as_text
from ._shared.utilities import row_head as _row_head
from .entity_profile_table import build_entity_table_from_net
from .network_map_viewer import (
    _NAME,
    _NODE,
    MAP_SANDBOXES,
    _doc_name,
    _pairs,
    _row_label,
    build_network_map_payload,
    iter_event_log_entries,
)

_TENANT_DEFAULT = "fnd"
_SCHEMA = "mycite.v2.portal.workbench.tool.registrar_portal.v1"
_FOCUS_PARAM = "registrar_profile"
_CREATE_ROUTE = "/portal/api/v2/agro/create_ag_profile"
_SAVE_ROUTE = "/portal/api/v2/agro/save_ag_profile"
#: An event entry is AgNet's (2026-11-30), so it is written through AgNet's family, into the
#: sandbox the write gate judges it against.
EVENT_ROUTES = {action: f"/portal/api/v2/agro/{action}"
                for action in ("create_event", "save_event", "delete_event")}
#: Where every write this tool makes lands.
_AGNET = _av.SANDBOX
_ENTITY_DOC_NAMES = ("legal_entity", "administrative_entity", "natural_entity")
_NAME_PART = _fr.marker_in(_fr.REGISTRAR, "ruiqi_id")  # rf.3-1-4 — natural_entity given/family name parts

# ag-profile TYPE options offered when creating / editing a profile. Value is the lcl node
# written to rf.3-1-13; the map derives the substance glyph + section from it.
#
# BUILT FROM THE TREE (2026-11-11, `_type_options`). This list was the only source until the
# operator regrouped ag_profile into producer / hub / consumer, and it offered the
# pre-2026-09-09 addresses, which in the current registrar tree sit under `classes` — every
# profile created here was written in a numbering only the map's translation could read.
# What stays below is the fallback for a tree that labels no ag category.
_TYPE_OPTIONS: list[dict[str, str]] = [
    {"value": "1-2-1", "label": "Producer — farm"},
    {"value": "1-2-1-2", "label": "Producer — orchard"},
    {"value": "1-2-1-4", "label": "Producer — farm stand"},
    {"value": "1-2-1-5", "label": "Producer — apiary"},
    {"value": "1-2-1-6", "label": "Producer — vineyard"},
    {"value": "1-2-2", "label": "Farmers market"},
    {"value": "1-2-3", "label": "CSA"},
    {"value": "1-2-4", "label": "Food hub"},
    {"value": "1-2-5", "label": "Seed / input supplier"},
    {"value": "1-2-6", "label": "Organization"},
    {"value": "1-2-7", "label": "Administrative"},
]


def _notice(msg: str) -> dict[str, Any]:
    return {"schema": _SCHEMA, "tool_id": "registrar_portal", "mode": "browse",
            "notice": msg}


def _registrar_entities(docs: list[Any]) -> list[dict[str, str]]:
    """The registrar's entities (legal / administrative / natural), deduped by msn node,
    for the create picker: adding a profile reuses an existing entity's msn node."""
    seen: dict[str, str] = {}
    for doc in docs:
        if document_sandbox(doc) != _REGISTRAR or _doc_name(doc) not in _ENTITY_DOC_NAMES:
            continue
        for r in getattr(doc, "rows", ()) or ():
            pairs = _pairs(_row_head(r))
            msn = pairs.get(_NODE, [""])[0]
            if not msn:
                continue  # the doc's own identity row (no entity node)
            name = pairs.get(_NAME, [""])[0]
            if not name:  # natural_entity: given + family name parts
                parts = pairs.get(_NAME_PART, [])
                # A person's name is addressed (`addressing`): a part held as a code is
                # listed as the mask, never as the code or the row's label.
                if any(_ad.is_code(p) for p in parts):
                    seen.setdefault(msn, _ad.MASK)
                    continue
                name = " ".join(parts).strip()
            seen.setdefault(msn, name or _row_label(r) or msn)
    return [{"msn_node": m, "name": n}
            for m, n in sorted(seen.items(), key=lambda kv: kv[1].lower())]


def _type_options(docs: Any) -> list[dict[str, str]]:
    """Every node of AgNet's ``ag_profile`` subtree, labelled by its path
    ("Hub — farmers market host"); :data:`_TYPE_OPTIONS` when the tree labels none."""
    vocabulary = _av.vocabulary(docs)
    if not vocabulary.category_labels:
        return list(_TYPE_OPTIONS)
    return [{"value": node,
             "label": " — ".join(part.replace("_", " ") for part in path).capitalize()}
            for node, _label in vocabulary.category_labels
            for path in [vocabulary.category_path(node)] if path]


def _browse_payload(net: dict[str, Any], docs: list[Any]) -> dict[str, Any]:
    # hide_csa suppresses the map's "CSA pickups" widget strip (not wanted in the node
    # manager); hide_events suppresses the events aside (the entity table owns the surface).
    map_payload = {**net, "hide_events": True, "hide_csa": True, "detail_param": _FOCUS_PARAM}
    table_payload = build_entity_table_from_net(
        net, sandbox_id=_AGNET, detail_param=_FOCUS_PARAM)
    return {
        "schema": _SCHEMA,
        "tool_id": "registrar_portal",
        "mode": "browse",
        "sandbox_id": _AGNET,
        "create_route": _CREATE_ROUTE,
        "save_route": _SAVE_ROUTE,
        "type_options": _type_options(docs),
        "entities": _registrar_entities(docs),
        "profile_count": net.get("profile_count", 0),
        "composite": {
            "schema": _SCHEMA,
            "container": "composite",
            "direction": "row",
            "sandbox_id": _AGNET,
            "panes": [
                {"tool_id": "network_map", "label": "Map", "panel_payload": map_payload},
                {"tool_id": "entity_profile_table", "label": "Entity Profiles",
                 "panel_payload": table_payload},
            ],
        },
    }


#: The event kinds and time units an entry may name, by leaf ordinal, as the form words them.
_KIND_WORDS = {KIND_OPEN_HOURS: "Open hours", KIND_OFF_SEASON: "Off season", KIND_HOLIDAY: "Holiday"}
_UNIT_WORDS = {UNIT_DAY: "days", UNIT_HOUR: "hours", UNIT_MINUTE: "minutes"}
#: The event classes in the order the form offers them: farm stand first, the commonest.
_CLASS_ORDINALS = (3, 1, 2, 4, 5, 6)


def _labels(docs: Any) -> dict[str, str]:
    from micyte.core.datum_ops import local_domain as _ld

    tree = _av.local_domain(docs)
    return ({str(node): str(getattr(entry, "label", "") or "")
             for node, entry in _ld.read_log(tree).entries.items()} if tree is not None else {})


def _pretty(label: str) -> str:
    return label.replace("_", " ").capitalize()


def event_options(vocabulary: EventVocabulary, labels: dict[str, str]) -> dict[str, Any]:
    """The event form's choices, as AgNet's tree spells them, and what a new entry starts as
    (weekly, farm stand, open hours, minutes)."""
    weekly, seasonal = vocabulary.node("structure", STRUCTURE_HC), vocabulary.node("structure", STRUCTURE_QC)
    classes = [vocabulary.node("class", k) for k in _CLASS_ORDINALS]
    return {
        "structures": [
            {"value": weekly, "label": "Weekly"},
            {"value": seasonal, "label": "Seasonal"},
        ],
        "seasonal_structure": seasonal,
        "classes": [{"value": c, "label": _pretty(labels.get(c, c))} for c in classes if c in labels],
        "kinds": [{"value": vocabulary.node("kind", k), "label": w} for k, w in _KIND_WORDS.items()],
        "units": [{"value": vocabulary.node("unit", u), "label": w} for u, w in _UNIT_WORDS.items()],
        "defaults": {"structure": weekly, "event_class": vocabulary.node("class", 3),
                     "event_kind": vocabulary.node("kind", KIND_OPEN_HOURS),
                     "time_unit": vocabulary.node("unit", UNIT_MINUTE)},
    }


def event_entries(docs: Any, msn: str, vocabulary: EventVocabulary,
                  labels: dict[str, str]) -> list[dict[str, Any]]:
    """Every entry AgNet's logs hold for ``msn`` — closures included, since an off season is
    edited like any other entry — each addressed by its log and row."""
    out: list[dict[str, Any]] = []
    for document in _av.event_logs(docs):
        log = _doc_name(document)
        for entry in iter_event_log_entries(document, vocabulary):
            if entry.get("node") != msn:
                continue
            kind, unit = entry.get("event_kind", ""), entry.get("span_unit", "")
            out.append({
                "log": log,
                "datum_address": entry.get("datum_address", ""),
                "label": entry.get("label", ""),
                "title": entry.get("title", ""),
                "event_class": entry.get("event_class", ""),
                "event_class_label": _pretty(labels.get(entry.get("event_class", ""), "")),
                "event_kind": kind,
                "event_kind_label": _KIND_WORDS.get(ordinal(kind), "") if vocabulary.is_("kind", kind) else "",
                "structure": entry.get("structure", ""),
                "stamps": list(entry.get("stamps") or []),
                "span": entry.get("span", 0),
                "span_unit": unit,
                "span_unit_label": _UNIT_WORDS.get(ordinal(unit), "") if vocabulary.is_("unit", unit) else "",
            })
    return out


def _detail_payload(net: dict[str, Any], focus: str, docs: Any = ()) -> dict[str, Any]:
    back = {"label": "Back to profiles", "param": _FOCUS_PARAM, "value": ""}
    p = next((x for x in net.get("profiles", []) if x.get("label") == focus), None)
    if p is None:
        return {"schema": _SCHEMA, "tool_id": "registrar_portal", "mode": "detail",
                "sandbox_id": _AGNET, "back": back,
                "notice": f"profile {focus!r} not found"}
    msn = _as_text(p.get("msn_node"))
    vocabulary, labels = _av.vocabulary(docs), _labels(docs)
    events = event_entries(docs, msn, vocabulary, labels)
    lat, lon = p.get("lat"), p.get("lon")
    coord = f"{lat:.5f}, {lon:.5f}" if isinstance(lat, (int, float)) and isinstance(lon, (int, float)) else ""
    fields = [
        {"label": "Type", "value": _as_text(p.get("subtype") or p.get("category_label"))},
        {"label": "Class", "value": _as_text(p.get("color_class_label"))},
        {"label": "Region", "value": _as_text(p.get("region"))},
        {"label": "County", "value": _as_text(p.get("county"))},
        {"label": "Website", "value": _as_text(p.get("dns"))},
        {"label": "MSN node", "value": msn},
        {"label": "Coordinate", "value": coord},
    ]
    return {
        "schema": _SCHEMA,
        "tool_id": "registrar_portal",
        "mode": "detail",
        "sandbox_id": _AGNET,
        "back": back,
        "type_options": _type_options(docs),
        "profile": {"title": _as_text(p.get("name") or p.get("label")),
                    "samras_node": msn, "has_visual": False},
        "fields": fields,
        "events": events,
        "event_count": len(events),
        "routes": dict(EVENT_ROUTES),
        "event_options": event_options(vocabulary, labels),
        # A new entry defaults to the profile's own place: a stand is at the farm unless
        # somebody says otherwise.
        "default_coordinate": ({"lon": lon, "lat": lat}
                               if isinstance(lat, (int, float)) and isinstance(lon, (int, float)) else None),
        "edit": {
            "save_route": _SAVE_ROUTE,
            "sandbox_id": _AGNET,
            "label": _as_text(p.get("label")),
            "datum_address": _as_text(p.get("datum_address")),
            "msn_node": msn,
            "name": _as_text(p.get("name")),
            "dns": _as_text(p.get("dns")),
            "lcl_type": _as_text(p.get("lcl_node")),
            "lon": lon,
            "lat": lat,
        },
    }


class RegistrarPortalViewer:
    """Search / view · edit · create AgNet's profiles, and the event entries each keeps."""

    tool_id = "registrar_portal"
    writes = (
        DeclaredWrite(document_kind="ag_profile", action="create_ag_profile"),
        DeclaredWrite(document_kind="ag_profile", action="save_ag_profile"),
        # The event entries left the registrar's Directory with the logs (2026-11-30).
        DeclaredWrite(document_kind="agnet_event", action="create_event"),
        DeclaredWrite(document_kind="agnet_event", action="save_event"),
        DeclaredWrite(document_kind="agnet_event", action="delete_event"),
    )
    label = "AgNet Profiles"
    summary = "Search, view, edit and create AgNet's farm, market and store profiles, and their hours."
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
        # The map's two sandboxes: the registrar says where and who, AgNet what and when.
        docs, err = read_sandboxes_catalog(
            engine, tenant_id=_TENANT_DEFAULT, sandboxes=MAP_SANDBOXES)
        if err:
            return _notice(err)
        # One catalog read → one classification, reused for the map, the table and the
        # per-profile detail/event lookups (they can never drift).
        net = build_network_map_payload(docs, sandbox_id=_AGNET)
        if net.get("error"):
            return _notice(_as_text(net["error"]))
        focus = _as_text((extra_query or {}).get(_FOCUS_PARAM))
        if focus:
            return _detail_payload(net, focus, docs)
        return _browse_payload(net, docs)


# Self-register on import.
register(RegistrarPortalViewer())
