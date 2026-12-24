"""Agronomics — the portal's primary tool: FARM / PLAN / NETWORK tabs.

Renders a ``container:"tabbed"`` payload. The FARM tab is a COMPOSITE of two existing
single-purpose viewers laid out side by side; PLAN and NETWORK are blank scaffolds that
future agronomics sub-component tools slot into:

    ┌─ Agronomics ──[ FARM ][ PLAN ][ NETWORK ]──┐
    │  Farm Profile (map)   │  LCL ID Space (tree) │   ← FARM tab
    └────────────────────────────────────────────┘

Each pane is just another tool's panel_payload, carried under a generic ``container:
"composite"`` payload that the client's composite renderer lays out and delegates back to
each pane's own renderer; the tabs are a ``container:"tabbed"`` wrapper switched client-side
(no shell reload). This is the abstraction seam: a composite/tab is a declaration of panes,
so a section can be reworked (or new sub-tools assembled) without touching the sub-tools.
``farm_profile`` and ``samras_structure`` remain available standalone (still selectable in
the menubar search).
"""

from __future__ import annotations

from typing import Any

from micyte.core.instance_baseline import LOCAL_DOMAIN_NAMES
from micyte.core.instance_scope import resolve_msn
from micyte.core.instances import list_farm_instances
from micyte.engine import Engine, as_engine, engine_handed
from micyte.ports.tool_package import DocumentRequirement, ToolRequirement
from micyte.state_machine.portal_shell.shell_schemas import (
    WORKBENCH_UI_TOOL_ROUTE,
)

from ._archetype import read_sandbox_catalog, read_sandboxes_catalog
from ._shared.utilities import as_text as _as_text
from ._viewscope import viewscope_pane
from .entity_profile_table import EntityProfileTable
from .farm_profile_viewer import FarmProfileViewer
from .geospatial_projection_viewer import (
    NO_FARM_PROFILE,
    NO_SANDBOX,
    build_geospatial_payload,
    resolve_farm_profile,
)
from .local_domain_viewer import build_record_view
from .network_map_viewer import MAP_SANDBOXES, NetworkMapViewer, build_network_map_base
from .object_profiles_view import build_object_rows
from .objects_viewer import ObjectsViewer, _load_object_profiles
from .planting_calendar_viewer import PlantingCalendarViewer
from .planting_map_viewer import PlantingMapViewer
from .plot_manager_viewer import PlotManagerViewer
from .plot_overview_viewer import PlotOverviewViewer
from .taxa_product_table import TaxaProductTable

_SCHEMA = "mycite.v2.portal.workbench.tool.agronomics.v1"

#: The tools whose panes this builder composes — the FARM / PLAN / NETWORK / Flora &
#: Fauna panes, lifted whole into `brevat` on a farm sandbox.
#:
#: A LIBRARY's declaration rather than a hub's, because that is what this module became
#: when `agronomics` left the rail. It is typed here and not derived, because these panes
#: are built inline (three `ObjectsViewer` calls with different `filter_kinds`, a map base
#: built once for three sub-tabs) rather than from a table — so
#: `test_tool_registry_shape.TheCompositionClaimsAreTrue` proves each entry by finding its
#: class instantiated in this module's own source. A name added here that nothing builds
#: fails that test.
COMPOSES: tuple[str, ...] = (
    "farm_profile", "plot_overview", "plot_manager", "object_manager",
    "planting_map", "planting_calendar", "network_map", "entity_profile_table",
    "taxa_product_table",
)
# The LCL id-space is the agronomics structure of interest; default the right pane to it.
_DEFAULT_STRUCTURE = "lcl"
# The txa taxonomy lives in its own dedicated sandbox (not agro_erp); the Taxonomy Domain
# tab reads it there. See scripts/bootstrap_taxonomy_anchor.py.
_TAXONOMY_SANDBOX = "taxonomy"


def _list_farms(engine: Engine, *, msn_id: str = "") -> list[str]:
    """Farm sandboxes, discovered by shape — see micyte.core.instances.

    Returns [] when the store is unreadable or holds no farm. It used to return
    a single hard-coded farm name in both cases, which claimed a farm existed on the
    strength of a failed read and named one farm in code; the FARM selector now
    renders empty instead of pointing at a farm it never confirmed.

    SCOPED TO ONE INSTANCE (2026-11-02). This store holds every instance's sandboxes, so
    an unscoped answer is every farm FND hosts — and the caller's fallback when nothing is
    selected is ``farms[0]``, which is then whichever farm the catalog happens to yield
    first. That default was unreachable only because the Almanac's farm family was gated
    on the shell's own sandbox holding a farm_profile; ungating it, which is what makes
    the Fields door reachable at all, would have shown one client another client's fields,
    plots, structures, livestock and employees. The gate was doing two jobs and only one
    of them was its own.

    ``msn_id`` blank means no instance is in focus, and the answer is then every farm:
    that is the operator's reading on a root with no instance selected, not a widening —
    `resolve_msn` already prefers an explicit msn and the shell fills a request that names
    none with the portal's own before any tool runs.
    """
    engine = as_engine(engine)
    docs, err = read_sandbox_catalog(engine, tenant_id="fnd")
    if err:
        return []
    wanted = _as_text(msn_id)
    return [instance.sandbox for instance in list_farm_instances(docs)
            if not wanted or _as_text(getattr(instance, "msn_id", "")) == wanted]


def _pretty_farm(sandbox: str) -> str:
    return sandbox.replace("_", " ").title()


#: What the FIELDS tab says on an instance that has no farm to show fields of.
#:
#: The tab is drawn there at all because the only surface that creates a field is inside it
#: (`almanac` states the rule and the PIM Payment precedent). Drawn, it must then say
#: something true. Five record viewers each reporting "farm_profile document not found" is
#: not it, and neither is a Create button: a client CANNOT create their own farm sandbox
#: today, and the reason is not a missing surface.
#:
#: A farm is an instance whose sandbox speaks the FARM numbering — `lcl_id` at 3-1-5 and
#: `txa_id` at 3-1-1 — because that is the only numbering in which a node can say "I am a
#: record" (`datum_resolve._KIND_BY_MARKER` holds exactly one instance marker, and the
#: registrar numbering every client sandbox speaks has no equivalent). So a farm needs a
#: new farm-namespaced sandbox, and a grantee's write grant is derived from the sandboxes
#: that ALREADY exist on their instance (`datum_write_authorization.resolve_grants`) — it
#: cannot cover one that does not. Whether that grant should widen is a permission
#: decision, not a surface: it is recorded as an escalation, and until it is taken the
#: honest thing for this pane to do is name the act and who can perform it.
_NO_FARM_TITLE = "Fields"
_NO_FARM_TEXT = (
    "There is no farm on this instance yet, so there are no fields to draw on. "
    "A farm is its own sandbox — Fruitful Network Development onboards it for you, and "
    "once it exists this tab is where you trace your field boundaries and lay out plots."
)


def _has_no_farm(engine: Engine, sandbox: str) -> bool:
    """Whether this instance HAS no farm — which is not the same as not being able to tell.

    Only two answers mean it: no sandbox resolved to a farm, and a sandbox that resolved
    but holds no `farm_profile`. A store that cannot be read says nothing about whether a
    farm exists, so it keeps the error state the five sub-panes already draw rather than
    being told it has no farm — the difference `geospatial_projection_viewer`'s error
    codes exist to carry, and the difference between an empty state and a broken one.
    """
    engine = as_engine(engine)
    if not sandbox:
        # No farm was selectable. `_list_farms` is scoped to the instance in focus, so an
        # empty answer here is this instance's, and a store failure would have made the
        # catalog read below fail too.
        _docs, err = read_sandbox_catalog(engine, tenant_id="fnd")
        return not err
    _doc, err = resolve_farm_profile(engine, sandbox, "", tool=FarmProfileViewer())
    return bool(err) and _as_text(err.get("error_code")) in (NO_SANDBOX, NO_FARM_PROFILE)


def _no_farm_pane(sandbox: str) -> dict[str, Any]:
    """The FIELDS tab for an instance with no farm: one notice, not five error states."""
    return {
        "schema": _SCHEMA, "container": "record_table", "sandbox_id": sandbox,
        "title": _NO_FARM_TITLE, "configured": False,
        "columns": ["field"], "rows": [], "row_count": 0, "count_label": "",
        "empty_text": _NO_FARM_TEXT, "why_not": _NO_FARM_TEXT,
    }


class AgronomicsViewer:
    """Compose farm_profile + the LCL structure viewer into one two-pane section."""

    tool_id = "agronomics"
    label = "Agronomics"
    summary = "Farm profile map beside the LCL id-space tree — the two agronomics views together."
    route = WORKBENCH_UI_TOOL_ROUTE
    # Surfaces wherever EITHER sub-tool would: the agro_erp sandbox has both the
    # hops_geospatial_filament (farm_profile) and samras_taxonomy (lcl) archetypes.
    #: A FARM's surface. `applies_to_archetype` already scopes it when a document is in
    #: focus; this scopes it when nothing is — the menubar palette with no selection used to
    #: offer every tool everywhere, so a handyman searching their own instance found the
    #: agronomics hub and opened somebody's farm.
    requires = ToolRequirement(
        documents=(
            DocumentRequirement(
                name="farm_profile", archetype="farm_profile_identity",
                why="the farm this hub is a view of"),
        ),
    )
    applies_to_archetype: tuple[str, ...] = ("hops_geospatial_filament", "samras_taxonomy")
    applies_to_source_kind: tuple[str, ...] = ()
    # Pass the surface_query through so the right pane's structure <select> works.
    wants_surface_query = True
    #: What this builder composes. See `COMPOSES`.
    composes: tuple[str, ...] = COMPOSES

    @engine_handed
    def build_panel_payload(
        self,
        *,
        engine: Engine,
        sandbox_id: str,
        document_id: str,
        datum_address: str,
        extra_query: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        eq = extra_query or {}
        # FARM selector: the tool operates on whichever farm sandbox is chosen (farm_sandbox
        # surface param), defaulting to the doc's sandbox. Validated against the discovered
        # farm list so a stale/invalid token falls back to the first discovered farm rather
        # than to a farm named in code. The resolved ``sandbox`` is threaded to every
        # farm-specific sub-tool below; "" when the store holds no farm at all.
        # WHICH INSTANCE'S farms. `on_the_hosts_own_root`'s own rule, which every declared
        # hub already follows: the query's msn_filter (or msn_id), else the scoped one.
        in_focus = resolve_msn(_as_text(eq.get("msn_filter")) or _as_text(eq.get("msn_id")))
        farms = _list_farms(engine, msn_id=in_focus)
        explicit = _as_text(eq.get("farm_sandbox"))
        requested = explicit or sandbox_id
        if requested in farms:
            sandbox = requested
        elif explicit:
            # An EXPLICITLY-selected farm that does not currently resolve (e.g. a
            # farm mid-rekey whose documents momentarily span two msns, so it is
            # filtered out of the discovered list) must NOT silently fall through
            # to another farm's data. Fail closed: "" renders "no farm" downstream
            # rather than one instance's data under another's selection.
            sandbox = ""
        else:
            # No explicit selection (fresh open / stale doc sandbox): default to
            # the first discovered farm, a rule not a name. "" when none exist.
            sandbox = farms[0] if farms else ""

        # Shared tabbed-hub builder — the single place that assembles a `container:"tabbed"`
        # payload and VALIDATES active_tab against the real tab ids (a stale/removed tab token
        # falls back to the default, then the first tab, instead of rendering blank). Every
        # nested hub (FARM / NETWORK / Flora & Fauna) and the outer Agronomics hub go through
        # it so the sub-tab structure is consistent. `force` wins over the query param
        # (unused since the inventory takeover left with the old-model panes; kept as the
        # seam a future takeover would use).
        def _hub(title: str, query_param: str, default: str, tabs: list[dict[str, Any]],
                 *, farm_selector: dict[str, Any] | None = None, force: str = "") -> dict[str, Any]:
            ids = [t["id"] for t in tabs]
            active = force if (force and force in ids) else (_as_text(eq.get(query_param)) or default)
            if active not in ids:
                active = default if default in ids else (ids[0] if ids else "")
            hub: dict[str, Any] = {
                "schema": _SCHEMA, "container": "tabbed", "title": title, "sandbox_id": sandbox,
                "active_tab": active, "tab_query_param": query_param, "tabs": tabs,
            }
            if farm_selector is not None:
                hub["farm_selector"] = farm_selector
            return hub

        # Full-tab takeover: an expand-view node (local_view = its record-view token) shifts
        # the FARM tab from the map+tree composite into a full-width record table of that
        # node's child instances, with a back affordance the renderer turns into a ← bar.
        local_view = _as_text(eq.get("local_view"))
        record_table = (
            build_record_view(local_view, engine=engine, sandbox_id=sandbox)
            if local_view else None
        )
        if record_table is not None:
            farm_panel = {
                **record_table,
                "back": {"label": "Back to farm view", "param": "local_view", "value": ""},
            }
        elif _has_no_farm(engine, sandbox):
            # NO FARM ON THIS INSTANCE. Asked before the five sub-panes are built rather
            # than after: each of them resolves the same absent document and each would
            # report it separately, which is how "wolf has always errored the same way"
            # became five identical error states on one tab.
            farm_panel = _no_farm_pane(sandbox)
        else:
            # Left pane: the farm-profile map (resolves its own doc by archetype).
            farm_payload = FarmProfileViewer().build_panel_payload(
                engine=engine,
                sandbox_id=sandbox,
                document_id=document_id,
                datum_address=datum_address,
            )
            # Right pane: the LOCAL DOMAIN viewer (the SAMRAS lcl tree extended with
            # expand-to-table instance containers), defaulted to the lcl id-space.
            # LOCAL DOMAIN — the sandbox's OWN lcl, drawn by its archetype. Per sandbox is
            # the point: a datum document is offered as a source file other sandboxes
            # import, and an import APPENDS to the importing sandbox's local domain. So this
            # resolves `lcl` in whichever farm is selected and never a shared one, and the
            # name index resolves local-first for the same reason — `1-1-1` is a different
            # node in every lcl there is.
            lcl_payload = viewscope_pane(
                # BOTH spellings, canonical first. The document was renamed on 2026-08-20
                # and this pane resolves it by name; asking for one literal would have
                # drawn "nothing here" over every farm's own classification.
                engine, sandbox=sandbox, names=LOCAL_DOMAIN_NAMES,
            )
            # FARM = a summary HUB (nested tabbed): Overview (stat tiles + identity + map) beside
            # typed sub-sections that reuse the existing tools. Selecting an object row opens its
            # profile page (TASK-006); an Inventory/Plots/Clusters tile jumps to the PLAN tab.
            sub_kw = {"engine": engine, "sandbox_id": sandbox,
                      "document_id": "", "datum_address": ""}
            # counts for the Overview
            geo = {}
            fp_doc, _fp_err = resolve_farm_profile(engine, sandbox, "", tool=FarmProfileViewer())
            if fp_doc is not None:
                gp = build_geospatial_payload(fp_doc)
                geo = {k: gp.get(k, 0) for k in ("field_count", "plot_count", "cluster_count", "structure_count")}
            op_doc = _load_object_profiles(engine, sandbox)
            obj_rows = build_object_rows(op_doc) if op_doc is not None else []
            n_live = sum(1 for o in obj_rows if o.get("kind") == "livestock")
            n_ppl = sum(1 for o in obj_rows if o.get("kind") == "employee")
            # The SALES / OFFERING / INVENTORY panes and their tiles are GONE (old-model
            # pane cleanup, TASK-2026-08-14-002): they spoke the pre-archetype record
            # model into documents NO live sandbox holds — measured before removal, every
            # one rendered its empty state on every farm — while the hub these tabs are
            # LIFTED into (brevat) carries the modern Supply / Sales / Offering ledgers
            # beside them. Two ledgers on one hub, one of them dead; the dead one left.
            stat_payload = {
                "schema": _SCHEMA, "container": "stat_tiles", "sandbox_id": sandbox, "title": "Farm at a glance",
                "tiles": [
                    # THE PLUS THE OPERATOR ASKED FOR, and it is first because that is where
                    # a farmer with no fields yet looks: "when the almanac field tab is
                    # selected a user is prompted with a plus icon to create their field"
                    # (2026-11-01). The surface that traces one is the Plan tab's Plot
                    # sub-tab — `save_field` lives there, under the satellite aid — so the
                    # plus goes TO it rather than being a second drawing surface. A stat
                    # tile with no `tab` renders DISABLED, which is why the Fields count
                    # beside it was a dead button until today.
                    {"label": "Trace a field", "value": "+", "tab": "__plan"},
                    {"label": "Fields", "value": geo.get("field_count", 0), "tab": "__plan"},
                    {"label": "Structures", "value": geo.get("structure_count", 0), "tab": "infrastructure"},
                    {"label": "Livestock", "value": n_live, "tab": "animals"},
                    {"label": "People", "value": n_ppl, "tab": "people"},
                    {"label": "Plots", "value": geo.get("plot_count", 0), "tab": "__plan"},
                    {"label": "Clusters", "value": geo.get("cluster_count", 0), "tab": "__plan"},
                ],
            }
            overview = {
                "schema": _SCHEMA, "container": "composite", "direction": "column",
                "title": "Overview", "sandbox_id": sandbox,
                "panes": [
                    {"tool_id": "farm_stats", "label": "", "panel_payload": stat_payload},
                    {"tool_id": "farm_profile", "label": "Farm Profile", "panel_payload": farm_payload},
                ],
            }
            infra_payload = ObjectsViewer().build_panel_payload(
                **sub_kw, filter_kinds=["barn", "greenhouse", "tunnel", "custom_area", "tractor"])
            animals_payload = ObjectsViewer().build_panel_payload(**sub_kw, filter_kinds=["livestock"])
            people_payload = ObjectsViewer().build_panel_payload(**sub_kw, filter_kinds=["employee"])
            farm_panel = _hub("Farm", "farm_section", "overview", [
                {"id": "overview", "label": "Overview", "panel_payload": overview},
                {"id": "infrastructure", "label": "Infrastructure", "panel_payload": infra_payload},
                {"id": "animals", "label": "Animals", "panel_payload": animals_payload},
                {"id": "people", "label": "People", "panel_payload": people_payload},
                # The Contracts tab is GONE (Phase 1: the `contracts` document does not
                # exist live), and the Sales / Offering sub-tabs followed it in the
                # old-model pane cleanup — see the note above the stat tiles.
                {"id": "local", "label": "Local Domain", "panel_payload": lcl_payload},
            ])
        # PLAN tab: a nested tabbed HUB (like FARM / NETWORK / Flora & Fauna), partitioned by what
        # the operator is doing rather than by tool (operator spec):
        #   Plot     — the farm's DEFINED fields/clusters/plots, read-only, zoomed to the field.
        #              No authoring, and no fabricated live_preview plots (plot_overview passes
        #              preview=False) — a viewing surface must not invent geometry.
        #   Planting — the default: the map + inventory rail (the plots x days calendar navigator
        #              and the contract-creation map popup land here in later phases).
        #   Delegate — ALL geometry authoring: draw fields / clusters, edit plots.
        # PLAN was the only top-level tab that never went through _hub; routing it through the same
        # helper is what "solidify the sub-tab structure" means here — active_tab is validated
        # against the real ids, so a stale plan_section token falls back instead of rendering blank.
        _kw = {"engine": engine, "sandbox_id": sandbox,
               "document_id": "", "datum_address": ""}
        # The Inventory-management TAKEOVER and the Planting inventory rail are GONE with
        # the old-model panes (see the FARM note): both were the pre-archetype supply
        # table, and every live render was its empty state. The planting map's own batch
        # rail (`_consumption.available_batches`) is untouched — it reads documents, not
        # the retired panes — and re-points to the modern ledger when farm supply lands
        # there (a recorded gate, not this cleanup's).
        #
        # plan_day is the PLAN tab's single viewing date, shared by every sub-tab: geometry is
        # effective-dated, so the maps render the epoch this day falls in.
        plot_overview_payload = PlotOverviewViewer().build_panel_payload(**_kw, extra_query=eq)
        # Planting = the map over the plots x days calendar navigator. Both read the same
        # plan_day, so the map's geometry and the calendar's window always describe the
        # same moment.
        planting_panel = {
            "schema": _SCHEMA, "container": "composite", "direction": "column",
            "title": "Planting", "sandbox_id": sandbox,
            "panes": [
                # Planting's map is the Plot overview PLUS occupancy shading and the contract
                # popup; Plot itself stays a pure viewing surface.
                {"tool_id": "planting_map", "label": "Map",
                 "panel_payload": PlantingMapViewer().build_panel_payload(**_kw, extra_query=eq)},
                {"tool_id": "planting_calendar", "label": "Calendar",
                 "panel_payload": PlantingCalendarViewer().build_panel_payload(**_kw, extra_query=eq)},
            ],
        }
        delegate_payload = PlotManagerViewer().build_panel_payload(**_kw, extra_query=eq)
        # `tool_id` on the two tabs whose payloads name no container: the client draws them
        # by TOOL (`__MYCITE_V2_TOOL_RENDERERS`), and the tabbed renderer's only way to know
        # which is the tab's hint. Without it both tabs printed "No renderer for ." — found
        # 2026-10-11 by the micyte.com demo, the first time anyone clicked Plot there.
        plan_panel = _hub("Plan", "plan_section", "planting", [
            {"id": "plot", "label": "Plot", "tool_id": PlotOverviewViewer.tool_id,
             "panel_payload": plot_overview_payload},
            {"id": "planting", "label": "Planting", "panel_payload": planting_panel},
            {"id": "delegate", "label": "Delegate", "tool_id": PlotManagerViewer.tool_id,
             "panel_payload": delegate_payload},
        ])
        # NETWORK tab: the resources mycelium_network publishes via its source-binary
        # manifest — the cross-sandbox seam (agro_erp loads mycelium_network's produced
        # binaries, "some, not all"): boundary polygons + fnd_ag_profiles points +
        # calendar (ic-hops cyclical) events. Rendered by the network_map tool renderer.
        #
        # NETWORK is a nested tabbed hub that partitions the network by role (operator spec):
        #   Operation (main) — public food-access points (CSAs / farmers markets / markets /
        #     farm stands): the MAP over the Agro Calendar (all events are public recurrences →
        #     they live here). No entity table — Operation is a map + calendar surface.
        #   Peer — other farms, co-ops, other legal/administrative/informal entities: map + table.
        #   Logistic — suppliers: map + table.
        # Each sub-tab filters the same one classification (network_map_viewer._section_for)
        # via the network_section param, so map + table + calendar always agree. The map
        # suppresses its own events aside (hide_events) — events belong to the Operation
        # calendar; Peer/Logistic's table owns the right pane.
        # The map base, built ONCE for the whole NETWORK tab. Its three sub-tabs previously
        # rebuilt it six times over — three maps, two entity tables and the calendar — for a
        # payload that differs only in which section its profiles and events are filtered to.
        # Everything costly in it (the manifest walk, the boundary geometry, the features) is
        # section-independent, so the other five builds bought nothing.
        #
        # Lazy: a request that opens on FARM or PLAN never pays for it. Defensive: if the base
        # cannot be built the sub-tools fall back to their own path and report the error
        # themselves, rather than the tab going blank on a shared failure.
        _net_base: list[dict[str, Any] | None] = []

        def _network_base() -> dict[str, Any] | None:
            if not _net_base:
                docs, err = read_sandboxes_catalog(engine, tenant_id="fnd",
                                                   sandboxes=MAP_SANDBOXES)
                _net_base.append(
                    None if err else build_network_map_base(docs, sandbox_id=sandbox))
            return _net_base[0]

        # The geometry every NETWORK sub-tab draws is the SAME object on all three maps (one
        # base). It used to be hoisted onto the hub and re-joined by the renderer so the
        # response carried it once; since 2026-10-18 every map is the atlas, and the host
        # door publishes a map's ground as a versioned asset the browser fetches in parts
        # (`network_ground.publish_grounds`) — one publish for one object, and no response
        # carries the geometry at all.
        def _network_section_panel(section: str, *, with_calendar: bool) -> dict[str, Any]:
            sec_eq = {**eq, "network_section": section}
            base = _network_base()
            section_map = {**NetworkMapViewer().build_panel_payload(
                **_kw, extra_query=sec_eq, network_base=base), "hide_events": True}
            if with_calendar:
                # Operation = the map alone. It was the map stacked over the Agro
                # Calendar until the operator retired that tool completely
                # (2026-08-16); the network's cadences are no longer drawn anywhere.
                return {
                    "schema": _SCHEMA, "container": "composite", "direction": "column",
                    "title": section.title(), "sandbox_id": sandbox,
                    "panes": [
                        {"tool_id": "network_map", "label": "Map", "panel_payload": section_map},
                    ],
                }
            # Peer / Logistic = the map beside the entity-profile table.
            section_table = EntityProfileTable().build_panel_payload(
                **_kw, extra_query=sec_eq, network_base=base)
            return {
                "schema": _SCHEMA, "container": "composite", "direction": "row",
                "title": section.title(), "sandbox_id": sandbox,
                "panes": [
                    {"tool_id": "network_map", "label": "Map", "panel_payload": section_map},
                    {"tool_id": "entity_profile_table", "label": "Entity Profiles",
                     "panel_payload": section_table},
                ],
            }

        network_payload = _hub("Network", "network_view", "operation", [
            {"id": "operation", "label": "Operation",
             "panel_payload": _network_section_panel("operation", with_calendar=True)},
            {"id": "peer", "label": "Peer",
             "panel_payload": _network_section_panel("peer", with_calendar=False)},
            {"id": "logistic", "label": "Logistic",
             "panel_payload": _network_section_panel("logistic", with_calendar=False)},
        ])
        # TAXONOMY DOMAIN tab: a 2-pane composite — the vertical txa cluster tree (read
        # from the dedicated ``taxonomy`` sandbox, produce icons + closest-parent fallback,
        # opened down to the crop-profile taxa) beside a grouped/filterable product-profile
        # table (agro_erp product_profiles keyed by txa lineage).
        # The tree itself lives in the shared ``taxonomy`` sandbox, but its
        # crop-expansion reads product_profiles from the ACTIVE FARM — pass the
        # resolved farm so each instance opens the tree down to its own crops
        # (was hardcoded to one farm, so every instance opened the same one's).
        # The taxonomy is the one local domain that is NOT per sandbox: `txa` is the shared
        # space every sandbox cites, which is why this names _TAXONOMY_SANDBOX rather than
        # the selected farm. Same container, different scope.
        taxonomy_tree = viewscope_pane(
            engine, sandbox=_TAXONOMY_SANDBOX, names=("txa",),
        )
        taxa_table = TaxaProductTable().build_panel_payload(
            engine=engine, sandbox_id=sandbox,
            document_id="", datum_address="", extra_query=eq,
        )
        # Flora & Fauna: a nested tabbed hub whose subtabs toggle between the product-profile
        # cards and the taxonomy node cluster graph. Each page mainly displays info / sub-nodes;
        # its renderer also hosts an "add" affordance that jumps to the PLAN tab's inventory
        # management with a pre-queued entry (agronomics_tab=plan + inventory_new=<product node>).
        taxonomy_payload = _hub("Flora & Fauna", "flora_section", "products", [
            {"id": "products", "label": "Product Profiles", "panel_payload": taxa_table},
            {"id": "cluster", "label": "Cluster Graph", "panel_payload": taxonomy_tree},
        ])
        # FARM / PLAN / NETWORK / Flora & Fauna tabs. Tab switching is client-side in the
        # ``tabbed`` container renderer (no shell reload); ``active_tab`` lets an overlay/
        # surface_query param (agronomics_tab) re-open on a chosen tab. An inventory takeover
        # FORCES PLAN so the Flora & Fauna "add" jump (which only sets inventory_new) still
        # lands on the manager. The FARM selector rides in the tab strip; switching sets the
        # farm_sandbox surface param and refetches the whole tool on the chosen farm.
        return _hub(
            "Agronomics", "agronomics_tab", "farm",
            [
                {"id": "farm", "label": "FARM", "panel_payload": farm_panel},
                {"id": "plan", "label": "PLAN", "panel_payload": plan_panel},
                {"id": "network", "label": "NETWORK", "panel_payload": network_payload},
                {"id": "taxonomy", "label": "Flora & Fauna", "panel_payload": taxonomy_payload},
            ],
            farm_selector={
                "param": "farm_sandbox", "current": sandbox,
                "options": [{"value": f, "label": _pretty_farm(f)} for f in farms],
            },
        )


# Self-register on import.
# register(AgronomicsViewer())  # retired TASK-2026-08-14-002 Farmers phase: the
# standalone hub's tabs are LIFTED into `brevat` when a sandbox holds farm_profile
# (Brevat – Farmers). The module survives as the farm-tab library the lift builds.
