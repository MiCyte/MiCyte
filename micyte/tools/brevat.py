"""Brevat — the generalized ERP hub: the stock, the books, and what is for sale.

    ┌─ Brevat ─[ OVERVIEW ][ PRODUCTS ][ SUPPLY ][ SALES ][ OFFERING ]─┐
    │   see where it stands · what it makes · what it bought ·         │
    │                what it sold · what it offers                     │
    └──────────────────────────────────────────────────────────────────┘

A composite, not a new renderer — the seam ``agronomics_viewer`` established and ``quiar``
carries: each tab is another tool's ``panel_payload`` under ``container:"tabbed"``, so the
ERP can be rearranged, or a vertical assembled from the same parts, without touching the
tools themselves.

The generalized lineage is Brevat, and it sells: products, supply, sales and the standing
offer. Generic Brevat deliberately holds NO farm geometry: a ``farm_profile`` stays what
makes a sandbox a farm, and the operator's rule keeps profile-like documents in the
``system`` sandbox.

## The farm tabs were lifted here by shape until 2026-10-19; they are the Almanac's

A sandbox holding a ``farm_profile`` IS a farm — the house rule for instance kind — and
until 2026-10-19 this hub appended the farm tabs (built by the ``agronomics_viewer``
LIBRARY) exactly there and titled itself "Brevat – Farmers". The operator then named the
Almanac as the home of fields, plots and taxa, and a tool belongs to one lineage: the
Almanac (`almanac.py`, a DECLARED app descending from Oveure) lifts the Farm and Plan tabs
now and draws the taxa itself. Brevat is Brevat on a farm too.

The ledger tabs are the Farmers-phase REBUILD (`ledger_books`): append-path tables whose
rows are the minted archetypes — `invoice` for supply and sales (the document carries
the direction), `offer` for the standing offers — provisioned by the Brevat package.
The Overview derives from the same row builders the tables use, so a figure here and
the table it summarizes cannot disagree.
"""

from __future__ import annotations

from typing import Any

from micyte.core.datum_ops.datum_resolve import as_text
from micyte.engine import Engine, as_engine, engine_handed, panel_kwargs
from micyte.ports.tool_package import DocumentRequirement, ToolRequirement
from micyte.state_machine.portal_shell.shell_schemas import WORKBENCH_UI_TOOL_ROUTE

from ._composition import composed_ids
from ._registry import register
from .ledger_books import OfferLedger, ProductCatalog, SalesLedger, SupplyLedger
from .stock_ledger import StockLedger

TOOL_ID = "brevat"
_SCHEMA = "mycite.v2.portal.workbench.tool.brevat.v1"
_TENANT_DEFAULT = "fnd"

#: The query parameter the client switches on — its own, so the three hubs cannot read
#: each other's active tab out of one URL (`agronomics_tab`, `erp_tab`, this).
TAB_QUERY = "brevat_tab"
DEFAULT_TAB = "overview"


def _overview(*, engine: Engine, sandbox: str) -> dict[str, Any]:
    """The books at a glance, from the SAME row builders the three tables use."""
    engine = as_engine(engine)
    from micyte.core import archetypes as arc

    from . import _node_names as nn
    from ._viewscope import read_document
    from .job_manager import _document_named
    from .ledger_books import (
        ENTRY_ARCHETYPE,
        OFFER_ARCHETYPE,
        OFFER_DOC,
        SALES_DOC,
        SUPPLY_DOC,
        entry_rows,
        ledger_totals,
        offer_rows,
    )

    if not engine.configured or not sandbox:
        return {"schema": _SCHEMA, "container": "synopsis", "title": "Overview",
                "items": [], "count_label": "no sandbox selected"}


    store = engine.store
    library = store.read_documents_by_sandbox(
        tenant_id=_TENANT_DEFAULT, sandbox=arc.ARCHETYPE_SANDBOX)
    registry = arc.registry_for(library)
    names = nn.name_index_for(
        store, tenant_id=_TENANT_DEFAULT, sandbox=sandbox, registry=registry)
    anchor_id = _document_named(
        store, tenant_id=_TENANT_DEFAULT, sandbox=sandbox, name="anchor")
    authority = None
    if anchor_id:
        from ._hops_dates import chrono_authority

        authority = chrono_authority(
            read_document(store, tenant_id=_TENANT_DEFAULT, document_id=anchor_id))

    def _doc(name: str):
        doc_id = _document_named(
            store, tenant_id=_TENANT_DEFAULT, sandbox=sandbox, name=name)
        return (read_document(store, tenant_id=_TENANT_DEFAULT, document_id=doc_id)
                if doc_id else None)

    # `items: [{label, figure}]` — the shape `renderSynopsis` READS. The first cut said
    # `figures: [{label, value, detail}]` and rendered "Nothing to summarize" over three
    # real answers: correct by its own lights, unreadable by the client, caught only by
    # the screenshot — the recurring lesson every hub in this file's lineage carries.
    # And the FIGURE is short by design (the oveure lesson, same screenshot family): it
    # is the no-shrink column, so a sentence there crushes the label to nothing.
    items = []
    for label, name, kind in (("Supply", SUPPLY_DOC, "entry"),
                              ("Sales", SALES_DOC, "entry"),
                              ("Offers", OFFER_DOC, "offer")):
        document = _doc(name)
        if document is None:
            items.append({"label": f"{label} — no {name} document yet; install ERP",
                          "figure": "none"})
            continue
        if kind == "entry":
            totals = ledger_totals(entry_rows(
                document, sandbox=sandbox, archetype=registry.get(ENTRY_ARCHETYPE),
                names=names, authority=authority))
            items.append({"label": label,
                          # No `$` of its own: `money` renders one now, and this line used to
                          # supply the symbol that function was missing.
                          "figure": f"{totals['total']} · {totals['entries']} entries"})
        else:
            rows = offer_rows(
                document, sandbox=sandbox, archetype=registry.get(OFFER_ARCHETYPE),
                names=names)
            items.append({"label": label, "figure": f"{len(rows)} standing offers"})
    return {
        "schema": _SCHEMA, "container": "synopsis", "sandbox_id": sandbox,
        "title": "The books", "items": items,
    }


#: ``(tab id, label, a FACTORY or None)`` — ``None`` marks the composite the hub builds
#: itself. Order is the order of the work: see where it stands, what it makes, what it
#: bought, what it sold, what it offers.
TABS: tuple[tuple[str, str, Any], ...] = (
    ("overview", "Overview", None),
    # `ProductCatalog`, not `ProductDocumentViewer`: the viewer is READ-ONLY (no
    # `writes`) over the twelve-pair agro_erp shape, which no instance in the live
    # store holds — measured 2026-09-02, zero `product_profiles` documents outside
    # FND's `agnet`. So the tab could not fill and nothing could ever fill it. The
    # catalog reads the `offering_record` rows the class library already calls a
    # `product_profile` and declares the write that appends one. The viewer stays the
    # LIBRARY it was retired into — `build_product_rows` still feeds `_consumption`
    # and the Flora & Fauna table, untouched.
    ("products", "Products", ProductCatalog),
    # WHAT IS ON HAND (TASK-2026-09-12-001). Beside Supply and Sales rather than inside
    # either: a delivery and a sale are both movements and the balance is their sum, so a
    # log that lived under one of them would answer half the question. The measure a count
    # is relative to is the PRODUCT's, which is why this tab sits after Products.
    ("stock", "Stock", StockLedger),
    ("supply", "Supply", SupplyLedger),
    ("sales", "Sales", SalesLedger),
    ("offering", "Offering", OfferLedger),
)

#: What this hub composes: its own tabs, PLUS the farm panes it lifts whole from the
#: `agronomics_viewer` library when the sandbox holds a `farm_profile`. The lifted half
#: is named by that module, not re-typed here — the hub composes whatever the builder
#: builds, and two lists of the same thing drift.
COMPOSES: tuple[str, ...] = composed_ids(
    factory() for _tab, _label, factory in TABS if factory is not None
)


class Brevat:
    """The surfaces an instance that sells goods needs, in one place."""

    tool_id = TOOL_ID
    label = "ERP"
    # UI copy: the rail hover. One sentence from the user's side — the each-tab-is-
    # the-standalone-tool rule lives in the class docstring, not in a tooltip.
    summary = "Track products, supply, sales and your standing offer."
    route = WORKBENCH_UI_TOOL_ROUTE
    container = "tabbed"
    applies_to_archetype: tuple[str, ...] = ()
    applies_to_source_kind: tuple[str, ...] = ()
    wants_surface_query = True
    #: What this hub composes. See `COMPOSES`.
    composes: tuple[str, ...] = COMPOSES
    #: follows the instance switcher.
    icon = "brevat"
    #: ANY-OF: a farm (the specialization lights by shape), or an instance already
    #: holding one of the modern ledger documents. An instance with neither has nothing
    #: this hub can show — installing the Brevat app provisions the ledgers and the gate
    #: opens with them.
    requires = ToolRequirement(documents_any=(
        DocumentRequirement(
            name="farm_profile", archetype="farm_profile_identity",
            why="a farm — a sandbox that sells what it grows"),
        DocumentRequirement(
            name="invoices", archetype="invoice",
            why="the supply book"),
        DocumentRequirement(
            name="sales", archetype="invoice",
            why="the sales book — invoice-shaped rows; the document is the direction"),
        DocumentRequirement(
            name="offering", archetype="offer",
            why="the standing offers"),
    ))
    # No `writes`: each pane owns its own, and `_write_owners` refuses a second
    # declaration of an action — the composite rule all three hubs share.

    @engine_handed
    def build_panel_payload(
        self, *, engine: Engine, sandbox_id: str, document_id: str,
        datum_address: str, extra_query: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        query = dict(extra_query or {})
        sandbox = as_text(sandbox_id)
        panes: list[dict[str, Any]] = []
        for tab_id, label, tool in TABS:
            try:
                if tool is None:
                    payload = _overview(
                        engine=engine, sandbox=sandbox)
                    pane_tool_id = "brevat_overview"
                else:
                    instance = tool()
                    pane_tool_id = instance.tool_id
                    kwargs: dict[str, Any] = {
                        **panel_kwargs(instance, engine),
                        "sandbox_id": sandbox,
                        "document_id": (
                            document_id if query.get(TAB_QUERY) == tab_id else ""),
                        "datum_address": (
                            datum_address if query.get(TAB_QUERY) == tab_id else ""),
                    }
                    # Only for tools that DECLARE they read it: `ProductDocumentViewer`
                    # (a library since Phase 1) predates `wants_surface_query` and its
                    # signature refuses the kwarg — found on the deployed build, where
                    # the Products tab rendered its own failure envelope.
                    if getattr(instance, "wants_surface_query", False):
                        kwargs["extra_query"] = query
                    payload = instance.build_panel_payload(**kwargs)
            except Exception as exc:  # pragma: no cover — defensive
                payload = {"schema": _SCHEMA, "error": f"{tab_id} pane failed: {exc}"}
                pane_tool_id = tab_id
            panes.append({
                "id": tab_id,
                "label": label,
                "tool_id": pane_tool_id,
                "panel_payload": payload,
            })

        # The farm tabs were LIFTED here by shape until 2026-10-19; they are the
        # Almanac's now (`almanac.py`, one tool, one lineage). Brevat sells.
        ids = [pane["id"] for pane in panes]
        active = as_text(query.get(TAB_QUERY)) or DEFAULT_TAB
        if active not in ids:
            active = DEFAULT_TAB
        return {
            "schema": _SCHEMA,
            "container": "tabbed",
            "title": "ERP",
            "sandbox_id": sandbox,
            "active_tab": active,
            "tab_query_param": TAB_QUERY,
            "tabs": panes,
        }


register(Brevat())

__all__ = ["DEFAULT_TAB", "TABS", "TAB_QUERY", "Brevat"]
