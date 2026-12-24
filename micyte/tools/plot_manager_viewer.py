"""Delegate — the agronomics PLAN tab's authoring surface (all geometry writes live here).

Built ON the ``geospatial_projection`` base (the field/plots map): the client
(``renderClusterEditor``) renders the same feature_collection as context and lets the operator draw
a cluster region inside the field, drag / rotate / vertex-edit it, set a plot layout (grid angle
[0,90) + real-world cell size + per-side spacing) and preview the plots locally — then POST
``{field_node, region, layout}`` to ``save_cluster``, where the server packs the authoritative plots
(``pack_plots``). It also draws fields (``save_field``) and edits individual plots
(``save_plots`` / ``delete_plots``).

Every write is EFFECTIVE-DATED: geometry a contract depends on is retired rather than destroyed, so
the payload carries the viewing day and an ``effective_day`` route the save bar defaults to. The
editor reads the geometry in force on that day — you cannot reshape what you are not looking at.

Keeps ``tool_id = "plot_manager"`` so the existing wiring/registration is unchanged.
"""

from __future__ import annotations

from typing import Any

from micyte.core.document_naming import parse_canonical_document_id
from micyte.core.sources import resolve_sources
from micyte.domains.registry import agnet_profiles as _agnet
from micyte.engine import Engine, as_engine, engine_handed
from micyte.ports.datum_write_policy import DeclaredWrite
from micyte.state_machine.portal_shell.shell_schemas import (
    WORKBENCH_UI_TOOL_ROUTE,
)

from ._archetype import read_named_document, read_sandboxes_catalog, resolve_tool_sandbox
from ._registry import register
from ._requirements import FARM
from ._shared.utilities import as_text as _as_text
from .geospatial_projection_viewer import build_geospatial_payload, resolve_farm_scene
from .plot_overview_viewer import _DAY_PARAM, parse_day

_SCHEMA = "mycite.v2.portal.workbench.tool.plot_manager.v1"
_TENANT_DEFAULT = "fnd"
# The frame an empty farm opens on, in metres across — big enough to place a field inside.
_BOOTSTRAP_SPAN_M = 600.0

#: THE TRACING AID (2026-11-02). The operator: "giving them a satellite view where they can
#: zoom in on their farm and they can trace the polygons on top of the satellite view, after
#: which the satellite view isn't necessary." Until now the drawing surface was a blank
#: projection, so tracing a boundary was guesswork.
#:
#: USDA NAIP through The National Map's ArcGIS ImageServer: public domain, no key, no
#: account, no per-load billing, 0.6–1 m. Esri World Imagery and Mapbox both bill per load
#: or restrict commercial use, and a farm tracing session is hundreds of requests.
#:
#: `exportImage` rather than a tile pyramid, because this editor is NOT a web-mercator tile
#: map: `renderClusterEditor` fits a lon/lat box to a fixed 460x320 frame, and one
#: georeferenced image for exactly that box drops straight in behind the geometry. A tile
#: layer would need a second projection and a second set of bugs.
#:
#: THE BROWSER FETCHES IT. The portal neither proxies nor caches a tile: a server-side
#: image cache would be a second store of somebody else's data, and the saved artifact here
#: is the polygon — never the picture it was traced from.
NAIP_IMAGE_URL = (
    "https://imagery.nationalmap.gov/arcgis/rest/services/USGSNAIPPlus/ImageServer/"
    "exportImage?bbox={bbox}&bboxSR=4326&size={w},{h}&imageSR=4326&format=jpg&f=image"
)
#: NAIP is the National Agriculture Imagery Program: the United States only. Said in the
#: payload rather than discovered by a client outside it, who would otherwise be shown an
#: empty grid and left to guess whether the feature was broken.
NAIP_COVERAGE = "us"
NAIP_CREDIT = "Imagery: USDA NAIP via USGS The National Map (public domain)"
#: Asked for larger than the 460x320 frame so it stays legible a few steps into a zoom —
#: pan and zoom ride a transform on the viewport group, and a frame-sized image would blur
#: at exactly the magnification somebody traces a boundary at. One request, bounded.
NAIP_PIXELS = (1380, 960)


def _farm_center(engine: Engine, doc: Any) -> tuple[float, float] | None:
    """The farm's own (lon, lat) from its registrar ag-profile row, or None.

    A farm_profile's document id is ``lv.<msn>.<sandbox>.<name>.<hash>`` — the farm's registrar msn
    node is right there, and `create_farm` mints the farm against exactly that node, so an onboarded
    farm can be located even before it has any geometry.

    Reads the profile row directly rather than going through build_network_map_payload: that
    builder projects the whole network, none of which is wanted here. Registrar rows use their
    own literal markers — ``rf.3-1-2`` is the entity msn (not a title) and ``rf.3-1-1`` the HOPS
    coordinate — so this must not reuse the agro_erp ``RF_*`` set. Only called on the empty-farm
    path, and None when the farm has no registrar profile (some older sandboxes do not).

    The document is resolved through the FARM's own sources manifest (2026-08-02), so this
    cross-sandbox read is one the farm sandbox declares rather than one this module asserts by
    holding a sandbox constant. A farm that declares no manifest, or declares one without the
    profile document, gets None here — the same answer it already got for a farm with no
    registrar profile, and the empty-farm path is designed for it. Verification is skipped:
    locating a map centre does not need the pin checked, and this is a per-request path.
    """
    engine = as_engine(engine)
    parts = _as_text(getattr(doc, "document_id", "")).split(".")
    if len(parts) < 2 or not parts[1]:
        return None
    msn = parts[1]
    farm_sandbox = _as_text(getattr(parse_canonical_document_id(
        _as_text(getattr(doc, "document_id", ""))), "sandbox", ""))
    # The farm's own sandbox (its manifest) and AgNet's profile document alone: the
    # channel's sandbox also holds 47,000 rows of market lots this never needed.
    docs, err = read_sandboxes_catalog(
        engine, tenant_id=_TENANT_DEFAULT, sandboxes=(farm_sandbox,))
    if err:
        return None
    profiles_doc = read_named_document(engine, sandbox=_agnet.SANDBOX, name=_agnet.DOCUMENT)
    if profiles_doc is not None:
        docs = [*docs, profiles_doc]
    # Through the farm's manifest, by the name it declares (`agnet_agnet_profiles` since
    # 2026-11-12), and read in AgNet's numbering by AgNet's reader.
    profiles = resolve_sources(docs, sandbox=farm_sandbox).document(_agnet.DECLARED_NAME)
    for profile in _agnet.read_profiles(profiles):
        if profile.msn_id == msn:
            return _agnet.lonlat(profile.coordinate)
    return None


class PlotManagerViewer:
    tool_id = "plot_manager"
    writes = (
        DeclaredWrite(document_kind="field", action="save_field"),
        DeclaredWrite(document_kind="cluster", action="save_cluster"),
        DeclaredWrite(document_kind="cluster", action="delete_cluster"),
        DeclaredWrite(document_kind="plot", action="save_plots"),
        DeclaredWrite(document_kind="plot", action="delete_plots"),
        # A READ (the first day a reshape would be visible), declared because the route
        # has always gated it as a write. Removing the gate would LOOSEN it, and there is
        # no read policy to move it to yet, so it is kept under this one and named here
        # rather than quietly exempted.
        DeclaredWrite(document_kind="plot", action="effective_day"),
    )
    label = "Delegate"
    summary = "Draw fields and clusters, edit plots, and save the changes on an effective day."
    route = WORKBENCH_UI_TOOL_ROUTE
    #: Scoped to the instance kind this belongs to — see tools/_requirements.
    requires = FARM

    applies_to_archetype: tuple[str, ...] = ("hops_geospatial_filament",)
    applies_to_source_kind: tuple[str, ...] = ()
    wants_surface_query = True

    @engine_handed
    def build_panel_payload(
        self, *, engine: Engine, sandbox_id: str, document_id: str,
        datum_address: str, extra_query: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        doc, authority, err = resolve_farm_scene(engine, sandbox_id, document_id, tool=self)
        if err:
            return {**err, "schema": _SCHEMA}
        # The authoring surface edits the geometry in force on the PLAN tab's viewing day, the same
        # as_of every other sub-tab reads — you cannot reshape what you are not looking at. Unlike
        # the Plot overview it keeps preview=True, so a field with no drawn plots still shows the
        # grid it would get.
        day = parse_day(_as_text((extra_query or {}).get(_DAY_PARAM)))
        geo = build_geospatial_payload(doc, as_of=day, authority=authority)
        extra: dict[str, Any] = {}
        # Bootstrap case: a farm onboarded without parcels (create_farm's `parcels` is optional) has
        # NO geometry at all, so the editor's fit-to-content frame has nothing to fit — and Field
        # mode, whose whole job is to draw the first field, had no surface to draw on. Fall back to
        # the farm's own registrar coordinate so the operator can start from somewhere real.
        if not geo["feature_count"]:
            center = _farm_center(engine, doc)
            if center:
                extra["default_center"] = list(center)
                extra["default_span_m"] = _BOOTSTRAP_SPAN_M
        return {
            "schema": _SCHEMA,
            "sandbox_id": resolve_tool_sandbox(sandbox_id, doc=doc),
            # ON when there is nothing drawn yet, OFF once there is: the operator's own
            # "after which the satellite view isn't necessary". A farm with geometry opens
            # on its own shapes and turns the photograph on when it wants another field.
            "basemap": {
                "url": NAIP_IMAGE_URL,
                "pixels": list(NAIP_PIXELS),
                "coverage": NAIP_COVERAGE,
                "credit": NAIP_CREDIT,
                "default_on": not geo["feature_count"],
            },
            "document_id": _as_text(doc.document_id),
            "day": day.isoformat(),
            "day_param": _DAY_PARAM,
            **extra,
            # Every write the editor can make. save_cluster packs the authoritative plots
            # (pack_plots) inside the drawn region; effective_day is a READ — the first day a
            # reshape lands without stranding a contract, which the save bar defaults to.
            "cluster_route": "/portal/api/v2/agro/save_cluster",
            "field_route": "/portal/api/v2/agro/save_field",
            "plots_route": "/portal/api/v2/agro/save_plots",
            "delete_plots_route": "/portal/api/v2/agro/delete_plots",
            "delete_cluster_route": "/portal/api/v2/agro/delete_cluster",
            "effective_day_route": "/portal/api/v2/agro/effective_day",
            **geo,
        }


register(PlotManagerViewer())
