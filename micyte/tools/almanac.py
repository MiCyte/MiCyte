"""Almanac — fields and plots on the local domain, and the taxa the registry holds.

Operator, 2026-10-19: "The Almanac is meant to allow for the creation of farm fields and
plots via LCL domain graph and also interfacing and filtering search for the TXA domain
nodes. Viewing TXA profiles etc." A DECLARED app (`_declared_hub`), the first; it
descends from Oveure (the local-domain core it specializes into fields and plots —
`_packages.py`, D2). Until today its farm tabs were LIFTED into "Brevat – Farmers" by
shape; they are the Almanac's now, by the same lift, and Brevat sells.

Families, in order: FIELDS is the agronomics builder's farm tab and is present EVERYWHERE
(below); Plan is its planning tab, present when the sandbox holds a `farm_profile` — shape,
not a list; Taxa is the taxa browser (the shared taxonomy, present everywhere); Products is
the farm's product profiles resolved to taxa (on a farm); Domain is the sandbox's local
domain, last, as every declared app draws it. No app sandbox (Enchir's reason: the subject
is the documents the instance already keeps).

**FIELDS IS NOT GATED ON A FARM** (2026-11-02). It was, on `sandbox_holds("farm_profile")`,
and the only surface that creates a field lives inside it — a tab gated on the state it
exists to create, which is unreachable forever. The same shape as PIM's Payment tab, whose
`configured: connected` rule hid the one form that connects a processor from the six clients
who needed it. So the tab is always drawn and says what it has: a farm's fields where there
is a farm, and otherwise what is missing and who can supply it.

PLAN STAYS GATED, and the difference is the point: there is nothing to plan on a farm with
no geometry, so Plan is a tab with nothing to create rather than a door. Products likewise.
"""

from __future__ import annotations

from micyte.ports.tool_package import DocumentRequirement, ToolRequirement

from ._declared_hub import AppDeclaration, Family, declared_hub, sandbox_holds
from ._registry import register
from .agronomics_viewer import AgronomicsViewer
from .taxa_product_table import TaxaProductTable
from .taxonomy_browser import TaxonomyBrowser

TOOL_ID = "almanac"
TAB_QUERY = "almanac_tab"
DEFAULT_TAB = "taxa"

_is_farm = sandbox_holds("farm_profile")

DECLARATION = AppDeclaration(
    tool_id=TOOL_ID,
    label="Almanac",
    summary="Your fields and plots on your own domain, and every taxon the registry holds.",
    icon="almanac",
    families=(
        # The id stays `farm` — it is the lifted tab's id in `AgronomicsViewer` and the
        # token every stored `almanac_tab=farm` link already carries. Only what a reader
        # sees changed, which is the half the operator asked about.
        Family("farm", "Fields", lift=(AgronomicsViewer, "farm"),
               composes=("farm_profile", "object_manager")),
        Family("plan", "Plan", lift=(AgronomicsViewer, "plan"), when=_is_farm,
               composes=("plot_overview", "planting_map", "planting_calendar", "plot_manager")),
        Family("taxa", "Taxa", tool=TaxonomyBrowser),
        Family("products", "Products", tool=TaxaProductTable, when=_is_farm),
    ),
    requires=ToolRequirement(documents=(
        DocumentRequirement(name="lcl_domain", archetype="local_domain_log",
                            why="the domain the fields and plots are nodes of"),
    )),
    default_tab=DEFAULT_TAB,
    tab_query=TAB_QUERY,
    applies_to_archetype=("farm_profile_identity", "taxon_record", "plantae_entry"),
)

Almanac = declared_hub(DECLARATION)
COMPOSES = Almanac.composes

register(Almanac())

__all__ = ["COMPOSES", "DECLARATION", "DEFAULT_TAB", "TAB_QUERY", "TOOL_ID", "Almanac"]
