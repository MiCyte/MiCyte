"""The package's container kinds: what each panel payload carries from Python to the browser.

Each :class:`~micyte.ui_contract.contract.Kind` below is one value of a payload's ``container``.
The sentences were written from the builders and the renderers together; the ratchets (the
public ``micyte/tests/unit/test_the_ui_contract_is_whole.py``, and the host's own over its
renderers and demo payloads) hold both sides to them, and
``required`` was not written by hand at all: it is the keys every builder of the kind writes
in its own literal and every published demo payload carries.

The viewscope's kinds are not listed one by one: they are ``viewscope_<c>`` for each ``c`` in
``micyte.core.datum_ops.viewscope.CONTAINERS``, so a container the viewscope gains is a kind here
without a second list to keep in step.
"""

from __future__ import annotations

from micyte.core.datum_ops.viewscope import CONTAINERS as _VIEWSCOPE_CONTAINERS

from .contract import COMMON, Kind, declare

COMMON.update({
    "configured": ("Boolean stating whether the service behind the pane answers for this instance; a false "
        "value makes the Python hub (micyte/tools/pim_overview.py) omit the tab entirely, and no "
        "browser renderer reads it."),
    "container": ("String naming the payload kind; the browser looks it up in "
        "window.__MYCITE_V2_CONTAINER_RENDERERS to pick the renderer, and an empty string means "
        "there is nothing to draw (see the \"\" kind)."),
    "count_label": ("String drawn beside the title as a short tally (for example \"12 row(s)\" or \"3 waiting\"); "
        "empty or absent means no tally."),
    "empty_text": ("String shown in place of the content when the list or table it would draw has no entries; "
        "renderers fall back to their own default sentence when it is absent."),
    "error": ("String; when present and non-empty the renderer (through MyCiteDisplay.errorOr, or the "
        "shell's dispatcher when no renderer is found) draws only this message as an error and "
        "stops."),
    "note": ("String drawn as a small explanatory line, usually under the content; empty or absent means "
        "no note."),
    "notice": ("String shown as a one-line notice above the content (often the reason the pane is empty or "
        "partial); empty string or absent means no notice."),
    "sandbox_id": ("String id of the sandbox the payload was built for; renderers that write send it back in "
        "their POST body (together with the active instance's msn from "
        "window.__MYCITE_V2_ACTIVE_INSTANCE_MSN) so the write lands in the same sandbox."),
    "schema": ("String naming the versioned schema of the tool or runtime that built the payload (for "
        "example \"mycite.v2.portal.workbench.tool.<tool>.v1\"); no renderer branches on it, and "
        "editable_table only uses it to build a unique datalist element id."),
    "title": ("String heading drawn at the top of the pane; omitted or empty means no heading or a "
        "renderer default."),
    "why_not": ("String explaining why a pane is not configured, set alongside configured=false; read by "
        "the Python hub that assembles tabs (micyte/tools/pim_overview.py), which omits the pane "
        "and lists this sentence on the Home tab, and read by no browser renderer."),
})

declare(
    Kind(
        name="almanac",
        summary=("The Almanac taxa browser (tree, search, a profile per taxon and optional planting "
                 "seasons), drawn by the deferred module v2_portal_almanac.js "
                 "(window.MicyteAlmanac.mount) with the whole payload as its dataset."),
        keys={
            "count": ("Integer number of nodes."),
            "generated_at": ("Optional string timestamp, only set when the dataset is built by the publishing "
                "script rather than by the portal tool."),
            "nodes": ("List of taxon rows {id, p, d, name, rank, rs, c, sci?, x?, xr?, xn?}: id is the "
                "taxon's SAMRAS address, p its parent address, d its depth, rank a rank word, rs "
                "\"stored\" or \"inferred\", c the direct-child count, sci the scientific name when it "
                "differs from name. x is 1 on a group whose members can all interbreed (a classifier "
                "row says so), xr on a taxon beneath one is that group's address, and xn is how the "
                "group and its members are written (\"Canis Canidae\", \"Canis Canidae.lupus\")."),
            "attached": ("Optional object keyed by the address of a group whose members can interbreed: "
                "the view attached at it, a list of parts {of, g, ids}. The first part is the group's "
                "own members (of and g empty); a member divided into groups of breeds follows as one "
                "part per group (of the member, g the group) and one for what it holds in no group "
                "(g empty). ids are taxon addresses in name order. Absent where nothing is marked."),
            "open": ("String taxon address to open as a profile once the browser is ready (from the txa "
                "query parameter); empty means start at the tree."),
            "profiles": ("Object keyed by taxon address whose values are {<kingdom>: {name, lcl_id, "
                "label?, collection, credit?}} profile summaries for this instance, keyed by the "
                "kingdom the taxon sits in (plantae, animalia; taxon under none). credit is {by, "
                "licence, source, licence_url?}: who made the photograph, the licence it is kept "
                "under and where it is from, present only when all three are on file."),
            "ranks": ("List of rank-name strings in order."),
            "roots": ("List of address strings of nodes with no parent."),
            "seasons": ("Optional object {stages, places, crops, here, asked: {place, from, to}, note, "
                "verdicts?, dates?} holding planting-calendar data for the season filter."),
            "source": ("Object {sandbox, document, structure, msn} naming where the taxonomy was read "
                "from."),
            "view": ("String browser view named by the taxa_view query parameter, kept so a deep link "
                "survives a reload."),
        },
    ),
    Kind(
        name="calendar",
        summary=("A month/week calendar of dated events gathered from the sandbox's documents (or "
                 "merged across sandboxes with toggle chips), with per-event iCalendar download."),
        required=frozenset({"events", "excluded", "sources"}),
        keys={
            "event_count": ("Integer number of events."),
            "events": ("List of {document, archetype, datum_address, starts, ends, day, title, who, where, "
                "kind, price, sandbox?, all_day?, marker?, open?}: starts/ends are ISO 8601 date-times, "
                "day an ISO date, and who/where/kind resolved node labels. A job document's day or time "
                "also carries all_day (its stamp is a day), marker (a day stamp with a span of 0, a "
                "mark on that day only) and open (the job waits on the customer); for an all_day "
                "event ends is the midnight after its last day, and an event without all_day names "
                "its last day in ends."),
            "excluded": ("List of {source, surface} naming date sources this calendar deliberately does not "
                "read and where they are shown instead."),
            "ics_route": ("String route that returns one event as an .ics file."),
            "max_events": ("Integer cap on the number of events sent."),
            "sandbox_notes": ("List of {sandbox, note} explaining sandboxes skipped or empty in a merge (merged "
                "calendar only)."),
            "sandboxes": ("List of {id, event_count}, one per sandbox in an instance-wide merge, drawn as "
                "toggle chips (merged calendar only)."),
            "sources": ("List of {document, archetype, dated, undated, sandbox?} saying which documents "
                "were read and how many rows could and could not be dated."),
            "truncated": ("Boolean; true when more than max_events events existed."),
            "undated": ("Integer total of rows that could not be dated, summed over sources."),
        },
    ),
    Kind(
        name="crm_contact_page",
        summary=("The CRM's New contact page, opened from Home: a person's name, phone, email and "
                 "birthday, and an Address section (state, city, street) the server resolves to a "
                 "house; no msn is shown."),
        required=frozenset({"page_param", "submit", "title"}),
        keys={
            "cities": ("List of {value, label} towns; the city select keeps those whose value starts with the "
                "picked state's value and a hyphen."),
            "page_param": ("String surface-query parameter naming the open page (\"crm_page\"); the close "
                "button and a save set it to \"\" to return Home."),
            "states": ("List of {value, label} states offered in the Address section."),
            "submit": ("Object {route, sandbox_id, success_label}: the page posts {sandbox_id, msn_id, name, "
                "phone, email, birthday, node_state, node_city, node_address} to route."),
        },
    ),
    Kind(
        name="crm_home",
        summary=("The CRM's Home: a month calendar drawn four ways (compact, stacked, details, list) "
                 "with a year view and search, what is booked next, two dashed tiles that open the "
                 "New contact and New job pages, the jobs still open, and the year so far."),
        required=frozenset({"calendar", "open_jobs", "page_param", "pages", "title"}),
        keys={
            "answer": ("Object {route, sandbox_id, success_label}: where a waiting job filed as its own "
                "document is said to have been answered (`job` its document's name, `open` false); "
                "absent draws no button."),
            "calendar": ("Object: a calendar payload (see the calendar kind) whose events are drawn on the month, "
                "the day list and Upcoming."),
            "open_jobs": ("List of {title, who, where, kinds, day, price_cents, reason, reason_label, document, "
                "datum_address, source}: jobs marked as waiting on the customer or booked with no date, "
                "waiting first; reason is \"waiting\" or \"no_date\" and reason_label its words."),
            "page_param": ("String surface-query parameter a tile sets to open its page (\"crm_page\")."),
            "pages": ("List of {id, label}, one dashed tile each, in order; clicking one sets page_param to its "
                "id."),
            "today": ("String ISO date the server built the page on."),
            "year": ("Object {year, jobs, priced_jobs, income_cents, average_cents, by_type: [{kind, jobs, "
                "priced_jobs, income_cents, average_cents}], doors_knocked, undated_jobs, "
                "expenses_recorded} for the year so far; average_cents is over priced jobs only and "
                "null when none is priced, doors_knocked is null when there is no canvass log, and "
                "expenses_recorded false says the income is not profit; null or absent draws no year "
                "section."),
        },
    ),
    Kind(
        name="crm_job_page",
        summary=("The CRM's New job page, opened from Home: search a contact or add a new one (with an "
                 "Address section), any number of days or times, services with glyphs and quantities, "
                 "a price, notes, a waiting-on-the-customer switch and up to four photographs."),
        required=frozenset({"contacts", "page_param", "services", "submit", "title"}),
        keys={
            "cities": ("List of {value, label} towns for the Address section, filtered by the picked state."),
            "contacts": ("List of {value, name, where, person, site} contacts to search; person and site are "
                "the addresses the job is filed against, and an empty site asks for the Address "
                "section."),
            "glyphs": ("Object keyed by glyph slot: {title, view_box, paths} faces drawn beside a service through "
                "window.PortalGlyph.markup."),
            "page_param": ("String surface-query parameter naming the open page; the close button and a save set "
                "it to \"\" to return Home."),
            "services": ("List of {value, label, group, depth, glyph} services offered, grouped in the select by "
                "group; glyph names a key of glyphs or is empty."),
            "services_notice": ("String said in place of the services list when the tree offers none."),
            "states": ("List of {value, label} states for the Address section."),
            "submit": ("Object {route, sandbox_id, success_label}: the page posts {sandbox_id, msn_id, "
                "customer_name, person?, site?, site_state?, site_city?, site_address?, new_contact?: "
                "{name, phone, email}, events: [{starts, ends, all_day}], services_pick, "
                "services_pick_quantities, pay, note, open, attachments?: [{data}]} to route."),
            "today": ("String ISO date the first day or time defaults to."),
        },
    ),
    Kind(
        name="channel_preview",
        summary=("An app's Channel tab: the channel's name, type and access chips, pickers for "
                 "which channel and which member to preview as, and the channel's own session drawn "
                 "inside a window frame."),
        required=frozenset({"channel_param", "title", "viewer_param"}),
        keys={
            "channel": ("Object {channel_id, label, summary, access, type} where type is the channel type "
                "{id, label, summary, provisional, interface_by_role, roles, post_types} or null."),
            "channel_param": ("String query-parameter name for the channel pick (\"channel_preview\")."),
            "channels": ("List of {value, label, current} offered when the app governs more than one "
                "channel; choosing one sets the channel_preview query parameter."),
            "viewer_param": ("String query-parameter name for the viewer pick (\"channel_viewer\")."),
            "viewers": ("Object {current, options: [{value, label}]} of members to preview as (only for "
                "channels that vary by viewer); choosing one sets the channel_viewer query "
                "parameter."),
            "window": ("Object {title, note, session}: session is the channel's own payload (with *_door "
                "keys removed and preview: true) drawn through the shell's dispatcher."),
        },
    ),
    Kind(
        name="channel_session",
        summary=("A channel's interface as a member or visitor sees it: a head with the channel's "
                 "name and access, a tab bar, and one pane per tab (declared member/class/place "
                 "sections, or AgNet's profiles, demand pricing, supply and coverage panes)."),
        keys={
            "active_tab": ("String tab name opened first; defaults to the last tab."),
            "asset_origin": ("String origin (scheme and host) a session's own logos and photographs are fetched "
                "from when it is drawn on another origin — a public address page or a client door, "
                "neither of which forwards the host's open channel routes."),
            "channel": ("Object {channel_id, label, summary, access, tabs: [string], channel_type?, "
                "tab_specs?, identity?, filters?, funnel?}: tabs are tab names in order; a declared "
                "channel adds tab_specs [{id, kind, label, subject, icon, ...}], identity {node, "
                "label, icon}, member filters [{key, tab, icon}] (a filter on no tab, such as "
                "trade, has tab \"\") and funnel, the glyph slot the search's filter button wears."),
            "columns": ("List of column-name strings; read only when a record_table payload (container "
                "\"record_table\", no channel) is handed to this renderer directly through "
                "window.PortalChannelRenderers.render."),
            "coverage": ("Object of integer counts {documents_read, lots_total, days, lots_on_day, "
                "undecodable_on_day, aligned_on_day, unaligned_on_day, products_known, markets, "
                "taxonomy_*} plus subject_msn and notes: [string] (AgNet)."),
            "demand": ("Object {market, markets, day, days, product_filter, product_names, products} "
                "holding the selected market day's demand prices (AgNet)."),
            "finder": ("Object {places: [[msn, label]], trades: [{id, label, icon}]}: what a declared "
                "channel's one search finds besides its tabs' own nodes and members: every county "
                "of its states and the communities of each county a member works (a community "
                "is in its county by address), and the general trades a member may name."),
            "icons": ("Object mapping a glyph slot to {title, view_box, paths} for the channel's "
                "identity, tab buttons, filters, finder trades and class nodes."),
            "listing": ("Optional object {href}: where a business asks the channel's host for a listing; "
                "drawn as a \"List your business\" panel whose button opens it in another page."),
            "profiles": ("Object {profiles, groups, totals, located, unlocated, live, sources, document, "
                "missing_documents, not_on_registrar, still} describing the channel's member "
                "profiles for the profiles tab (AgNet)."),
            "projection": ("Object citing the published demand projection {published, name, artifact, served, "
                "path, sha256, bytes, created_at, documents, current, stale_documents, "
                "unpublished_documents, schema?}; when served and current the browser fetches it, "
                "re-derives the demand view and checks it against demand (AgNet)."),
            "published_binary": ("Object with the same citation shape for the channel's published still (the "
                "snapshot another instance rebuilds documents from) (AgNet)."),
            "refresh_endpoint": ("String authenticated route that rebuilds this session for a new day/product/market "
                "pick (AgNet only); also used as the base for fetching the published projection."),
            "rows": ("List of objects keyed by columns; read only on the same record_table path."),
            "search": ("String the declared channel's search opens holding: the q query parameter, "
                "its words single-spaced, at most 80 characters, so a link from outside the channel "
                "lands on what it finds."),
            "sections": ("Object keyed by tab id for a declared channel; each value is {kind, label, ...} "
                "where kind decides the pane (members carry members and empty_text, classes and "
                "places carry their nodes and members_tab, taxa carries dataset (the almanac "
                "container's payload) and photos (artifact slot to the address its photograph is "
                "served at) or a note where the sandbox holds no tree, any other kind a \"Coming "
                "soon.\" note)."),
            "supply": ("Object {status, reason} for the supply tab; today always {status: \"empty\", reason: "
                "...} (AgNet)."),
            "taxonomy": ("Object {loaded, nodes, totals, icons, icon_url_prefix, expand_to, sources, "
                "missing_documents} with the classification tree for the products tab, or {loaded: "
                "false} (AgNet)."),
        },
    ),
    Kind(
        name="chart",
        summary=("A small chart in one of five modes: ranked bars, a donut, a split bar, a "
                 "month-by-month column strip, or usage meters."),
        required=frozenset({"empty_text", "mode", "title"}),
        keys={
            "active": ("String key of the column drawn as selected (series mode)."),
            "mode": ("String chart mode: \"rank\" (default), \"donut\", \"split\", \"series\" or \"meter\"."),
            "one_hue": ("Boolean; true draws every bar of a ranking in the first palette colour, for a "
                "list whose rows are one measure and not parts of a whole (rank mode)."),
            "param": ("String surface-query parameter set to a column's key when it is clicked (series "
                "mode). Absent, the columns are drawn as a still strip and nothing is a button."),
            "rows": ("List of {label, used, included, pct, used_bytes, included_bytes, note?} for meter "
                "mode: used/included/pct are display strings and the *_bytes integers size the "
                "bar. A row whose included_bytes is 0 has no ceiling to be a share of: it draws "
                "its used figure and no track. note is a sentence under the row."),
            "series": ("List of {key, count, label?, secondary?, swatch?} for every mode except meter: "
                "count is a number, secondary a number drawn as the shaded foot of a series column, "
                "swatch an integer 1-6 picking a palette colour."),
            "surface": ("Optional string overriding the client-shell surface class (\"facts\" by default)."),
        },
    ),
    Kind(
        name="composite",
        summary=("Several panes laid out side by side (a row that folds on narrow screens) or "
                 "stacked, each pane drawn by its own renderer."),
        required=frozenset({"panes"}),
        keys={
            "direction": ("String \"column\" to stack panes vertically; any other value or absence lays them "
                "out as a row."),
            "document_id": ("String id of the document the composite was built from (farm profile and job "
                "document views)."),
            "panes": ("List of {panel_payload, label?, tool_id?, weight?}: panel_payload is any container "
                "payload, label a pane heading, tool_id a tool renderer that wins over the "
                "container renderer, weight a positive number giving the pane a larger share of the "
                "row."),
            "permitted": ("Boolean stating whether the waiting sign-ups could be read (signup_opening only)."),
            "widgets": ("Boolean; true keeps each pane at its natural height instead of stretching to equal "
                "height."),
            "wrap": ("Boolean; true lets a row of panes wrap onto more lines instead of scrolling "
                "sideways."),
        },
    ),
    Kind(
        name="deferred",
        summary=("A placeholder for a tab whose content was not built yet; the parent tabbed "
                 "renderer shows \"Loading...\" and fetches the real pane."),
        drawn_by="parent",
        drawn_by_note=("Drawn by the tabbed renderer: a tab entry with deferred=true is fetched "
                       "again by re-posting with tab_query_param set to the tab id, and this "
                       "panel_payload is never handed to a container renderer (none is registered "
                       "for \"deferred\")."),
        required=frozenset({"deferred", "tab", "title"}),
        keys={
            "deferred": ("Boolean, always true, repeating the tab entry's own deferred flag."),
            "tab": ("String id of the tab this placeholder stands for."),
        },
    ),
    Kind(
        name="domain_surface",
        summary=("The LCL editor: a sandbox's local domain drawn as an interactive node graph, with "
                 "a side card for the selected node (rename, move, delete, icon, documents, "
                 "writings) and any record panes under it."),
        required=frozenset({"actions", "actions_root", "defined_count", "denoted_count", "empty_text", "icons", "limits", "log", "msn_id", "nodes", "routes", "sandbox_id", "select_param", "selected_node", "structure", "structures", "undenoted_nodes", "undenoted_reason"}),
        keys={
            "actions": ("List of {node, label} action nodes under actions_root, offered in the side card's "
                "action picker as answers a node can point at."),
            "actions_root": ("String address of the actions branch of the tree."),
            "back": ("Object {label, icon_id, icon_sprite, href, shell_request}: where the tree was reached "
                "from, drawn as a small disc over its root that goes back there. Set by a host that "
                "has such a place (the level of the instance graph its sandbox stands on); absent, "
                "no way back is drawn."),
            "card": ("Object describing the selected node for the side card (title, parent, children, "
                "descendants, documents, note, save/delete actions with confirm text, icon choice); "
                "present only when a node is selected."),
            "collapse": ("List of node addresses to start collapsed."),
            "defined_count": ("Integer number of denoted addresses with a title."),
            "denoted_count": ("Integer number of addresses the structure denotes."),
            "expand": ("List of node addresses to open initially."),
            "icons": ("Object mapping a glyph slot to {title, view_box, paths} for every glyph the tree's "
                "nodes wear."),
            "library_icons": ("Object of glyph faces {slot: {title, view_box, paths}} offered for choosing a "
                "node's icon; present only when the card allows it."),
            "limits": ("Object {line_chars, note_chars, title_chars} of integer input limits."),
            "log": ("Object {root, kinds: [{value, label, headed}], slots: [{slot, title, node, kind, "
                "...}], unassigned} describing the document slots of the local-domain log."),
            "msn_id": ("String msn of the active instance."),
            "nodes": ("List of node objects {full_slug, parent_slug, label, kind_below?, doc?, "
                "documents_below?, icon?, is_slot?, slot?, placed?, options?, denoted_by?, unassigned?, "
                "is_decision?, framed?, source?, open_href?, ...}: full_slug/parent_slug are SAMRAS "
                "addresses, open_href is the address of the document the node holds (a press on a "
                "node with nothing beneath it opens it), "
                "doc describes a document written at the node, placed marks a document placed "
                "under a class node rather than a tree row, framed draws the node's glyph inside "
                "corner brackets (an archetype), source is {msn, sandbox, label, archetype} for a "
                "source pin, unassigned marks a document no node points at (the nodes the "
                "Unassigned filter keeps, counted by log.unassigned)."),
            "panes": ("List of {panel_payload, tool_id?} record panes for the selected node, painted "
                "under the card by their own renderers."),
            "routes": ("Object of POST routes by verb {create_document, attach_document, detach_document, "
                "file_artifact, set_node_icon, save_note, rename_node, move_node, delete_node, "
                "insert_node, define_type, define_root_type, save_node_note}; every POST carries "
                "sandbox_id and msn_id. Beside them view_document, the GET door that answers a "
                "document drawn as a panel for a card's View; a host that serves no such door "
                "leaves it out, and no View is drawn."),
            "sandbox_title": ("String display name of the sandbox for the title bar; the renderer falls back to "
                "sandbox_id."),
            "select_param": ("String surface-query parameter that records the selected node (default "
                "\"lcl_node\")."),
            "selected_node": ("String address of the selected node, or empty."),
            "source_updates": ("Object mapping a node address to a sentence saying the document pinned at that "
                "node has a newer version (set by the workbench runtime)."),
            "structure": ("String SAMRAS structure drawn (\"lcl\" by default)."),
            "structures": ("List of {name, has_titles} structures the anchor denotes."),
            "top_level": ("Object {node, label}: the node a branch named at the top of the tree is filed "
                "under (the objects branch of a tree that keeps one root), which the dialog that "
                "asks for its name says; both empty where such a branch becomes a root beside the "
                "others."),
            "undenoted_nodes": ("List of addresses used by rows but not denoted by the structure."),
            "undenoted_reason": ("String explaining undenoted_nodes."),
        },
    ),
    Kind(
        name="editable_table",
        summary=("An editable record table: rows with an edit row and row actions, an add row, an "
                 "optional filter/search bar with CSV export, a face switch (table, map of regions, "
                 "card gallery), back and pick bars."),
        required=frozenset({"columns", "fields", "row_count", "rows"}),
        keys={
            "add_label": ("String label of the add-row button."),
            "availability_note": ("String note drawn under the table (for example that only the next N jobs are "
                "shown)."),
            "back": ("Object {label, param, params?} for the back bar; pressing it clears the named "
                "surface query parameters."),
            "city_options": ("List of {value, label, parent} cities named by an address field's "
                "city_options_key, filtered by the chosen state."),
            "columns": ("List of column-name strings; column 0 is the record's own address when "
                "identity_column is true."),
            "computed_columns": ("List of {key, label} read-only columns appended after the editable ones."),
            "editing": ("Object of field values for a row to open in edit mode, keyed by field name plus "
                "datum_address (\"\" for a new row)."),
            "export": ("Object {route, tool_id, label} for a CSV of the rows on screen."),
            "fields": ("List of field specs {name, label, kind?, keys?, options_key?, datalist_key?, "
                "state_options_key?, city_options_key?, placeholder?, required_text?, edit_hint?}, "
                "one per editable column; kind \"date\" or \"datetime\" draws a date input, and an "
                "*_options_key names the top-level payload key that holds that field's option list."),
            "filters": ("Object {param_prefix, search: {param, value, placeholder, columns}, facets: "
                "[{param, label, all_label, value, options}], matched, total, active, params, "
                "unmatched}; present only when the table has a filter bar."),
            "gallery": ("Object {cards: [{datum_address, title, subtitle, badge, lines}], card_count, "
                "open_label, empty_text}: the narrowed rows drawn as cards."),
            "identity_column": ("Boolean; false means column 0 is not the record address and every column has a "
                "field."),
            "kind_options": ("List of {value, label} options named by a field's options_key (kinds)."),
            "lifecycle": ("Optional boolean; true adds an inventory status column (days until spoiled, waste, "
                "retire toggle)."),
            "options_truncated": ("Integer count of address options left out of the lists."),
            "pick": ("Optional object {label, param, options: [{value, label}], go_label} drawn as a "
                "picker that sets surface query param."),
            "project_options": ("List of {value, label} options named by a field's options_key (projects)."),
            "region_map": ("Object {feature_collection, regions, region_count, level, level_label, "
                "facet_param, active, unplaced, unoutlined, ...}: the narrowed rows drawn as the "
                "regions they fall in."),
            "row_actions": ("List of per-row actions {key, mode, label?, title, ...}: mode \"post\" adds {route, "
                "extra, confirm}, \"toggle\" adds {field, on: {label, extra}, off: {label, extra}}, "
                "\"param\" adds {param, value_key}, \"nav\" has no extra keys."),
            "row_count": ("Integer number of rows."),
            "rows": ("List of row objects keyed by column name, each also carrying datum_address."),
            "save_route": ("String route that saves a new or edited row; with sandbox_id and at least one "
                "field it makes the table writable."),
            "service_area": ("String address of the region the address options were drawn from."),
            "site_options": ("List of {value, label} options named by a field's options_key (sites)."),
            "state_options": ("List of {value, label} states named by an address field's state_options_key."),
            "tags": ("Optional object {options: [{value, label}], route, missing_text}: the words a "
                "row may be filed under. The book draws a Tag face grouping rows by their tags "
                "and a card's toggles, posting {datum_address, tags} to route."),
            "taxon_options": ("List of {value, label} options named by a field's options_key (taxa)."),
            "trade_options": ("List of {value, label} options named by a field's options_key (trades)."),
            "truncated_to": ("Integer row cap applied to the Quiar overview's upcoming-jobs table."),
            "views": ("Object {param, value, options: [{id, label, active}]} naming which face is shown "
                "(table, map or gallery; the contacts book adds list, address and tag)."),
        },
    ),
    Kind(
        name="entity_profile_table",
        summary=("Network entity profiles grouped by entity class, with icons, facet selects "
                 "(class, region, category) and a search box; drawn by the same renderer as "
                 "taxa_product_table."),
        required=frozenset({"facets", "groups", "icon_url_prefix", "products"}),
        keys={
            "detail_param": ("Optional string surface-query parameter; when set, clicking an entity row sets it "
                "to the row's label (used to open an entity's detail page)."),
            "facet_fields": ("List of facet field-name strings, in the order their selects are drawn."),
            "facets": ("Object mapping each facet field name to a sorted list of the values present, used "
                "to fill the facet selects."),
            "groups": ("List of group headers {addr, parent, depth, label, scientific?, icon_ref, "
                "product_count}: addr is the group key that products point at through taxon, parent "
                "the enclosing group (or empty)."),
            "icon_url_prefix": ("String URL prefix for icons: an icon_ref is drawn as <prefix><icon_ref>.svg "
                "(default \"/assets/icons/\")."),
            "products": ("List of rows {taxon, name, subtitle, meta: [{label, value}], search, icon_ref, "
                "slug?, label?, ...facet fields}: taxon names the group the row sits under, search "
                "is the lower-case text the search box matches, and each facet field named in "
                "facet_fields holds the row's value for that facet."),
            "sprite_href": ("Optional string URL of an SVG sprite whose #<icon> symbols draw nodes without an "
                "icon_ref."),
        },
    ),
    Kind(
        name="export_preview",
        summary=("A preview table of the rows a CSV export would contain, with a count and a "
                 "download link that carries the same filter."),
        required=frozenset({"archetype", "archetypes_available", "columns", "document", "documents", "download_params", "download_route", "filter_text", "filters", "matched", "preview_rows", "rows", "sandbox", "truncated"}),
        keys={
            "archetype": ("String archetype whose fields name the columns; shown in the header."),
            "archetypes_available": ("List of archetype-name strings that match rows of the chosen document."),
            "columns": ("List of column-name strings in export order; an address column expanded to a "
                "mailing address is followed by \"<column>_address\"."),
            "document": ("String name of the chosen document; shown in the header."),
            "documents": ("List of document-name strings in the sandbox that could be exported."),
            "download_params": ("Object of query parameters {sandbox_id, document, archetype, columns, filter} "
                "appended to download_route for the CSV link."),
            "download_route": ("String URL of the CSV download route."),
            "filter_text": ("String raw filter as typed; shown under the header when non-empty."),
            "filters": ("Object mapping field name to required value, parsed from the export_filter query "
                "(\"field=value,field=value\")."),
            "matched": ("Integer number of rows that match the filter in the whole document."),
            "preview_rows": ("Integer number of rows in rows (at most 50)."),
            "reason": ("String; when present the renderer shows only this sentence (no document picked, "
                "unknown document, no archetype, and so on)."),
            "rows": ("List of objects keyed by the column names (string values); at most 50 rows are "
                "sent as the preview."),
            "sandbox": ("String sandbox the export is scoped to."),
            "truncated": ("Integer count of matching rows beyond the export cap (20000)."),
        },
    ),
    Kind(
        name="fact_rows",
        summary=("A short list of plain statements under a title, each with at most one act: a "
                 "button at its right (a link, a tab of the surrounding hub, or a further pane it "
                 "reveals in place), or the whole row as the way into what it names."),
        required=frozenset({"rows", "title"}),
        keys={
            "lede": "Optional sentence drawn under the title, before the rows: what the rows share.",
            "rows": ("List of {text, strong?, detail?, badge?, action? | open?}. text is the "
                "statement; strong, when true, draws it as a name and not a sentence; detail is a "
                "quieter line under it, a string or a link object {text, href, after?}; badge "
                "{label, tone?} is one status word on a pill (tone \"neutral\" for a qualifier). "
                "action {label, href? | tab? | reveals?} draws one outlined button: href makes it "
                "an anchor, tab switches the enclosing tabs to that id, and reveals is a panel "
                "payload drawn under the row when the button is pressed and hidden when it is "
                "pressed again. open {param, value} makes the whole row one button, ending in a "
                "chevron, that sets that surface query parameter; rows that open are drawn "
                "together as one outlined list."),
            "surface": ("Optional string overriding the client-shell surface class (\"facts\" by "
                "default); \"panel\" draws the whole kind as a filled panel with no outline."),
        },
    ),
    Kind(
        name="inbox",
        summary=("A mail reader: a Load button, a paged message list, the open message with "
                 "attachments, and Triage / Forward / Send reply actions; the payload carries "
                 "routes only and every message is fetched on demand."),
        required=frozenset({"cursor", "cursor_param", "empty_text", "page_size", "providers", "routes", "sandbox_id", "title", "triage_note", "unconnected_text"}),
        keys={
            "cursor": ("String of digits: the offset in the newest-first list to open at, taken from the "
                "surface query; empty means the first page."),
            "cursor_param": ("String surface-query parameter the renderer records the cursor under on every page "
                "turn."),
            "page_size": ("Integer number of messages per page (the renderer falls back to 50)."),
            "providers": ("List of provider-name strings offered in a select for drafting a reply; empty "
                "hides the select."),
            "routes": ("Object {list, message, triage, send, forward, attachment} of POST routes the pane "
                "calls; each call carries msn_id and sandbox_id."),
            "triage_note": ("String tooltip on the Triage button saying that triage sends nothing."),
            "unconnected_text": ("String appended to the refusal when a call answers not_connected or "
                "not_configured."),
        },
    ),
    Kind(
        name="local_tree",
        summary=("The lcl id-space tree from the retired Local Domain viewer; built only as input "
                 "to the LCL editor, which re-labels it domain_surface."),
        drawn_by="none",
        drawn_by_note=("micyte/tools/local_domain_viewer.py is not registered as a tool; its "
                       "payload is consumed in Python by micyte/tools/lcl_editor.py (which re-emits "
                       "it as domain_surface, including on the error path), so no local_tree "
                       "payload reaches the browser and no renderer is registered for it."),
        keys={
            "nodes": ("List of SAMRAS tree nodes from SamrasStructureViewer, each extended with "
                "can_create_instance and can_define_type affordance flags."),
            "structure": ("String structure drawn (\"lcl\" by default); spread from the SAMRAS structure viewer "
                "payload along with document_id, magnitude, has_titles, structures, "
                "denoted/defined/empty/undenoted counts and undenoted_nodes/status/reason."),
        },
    ),
    Kind(
        name="node_graph",
        summary=("A graph of round discs joined by lines, one disc in the middle: an instance and "
                 "its parts, or one part and what it holds. The renderer decides where each disc "
                 "stands and nothing else; which discs there are, which lines join them and what "
                 "a press on each does are the payload's."),
        required=frozenset({"centre", "items", "label", "level", "lines", "nodes", "static", "summary"}),
        keys={
            "centre": ("String id of the node drawn in the middle; every other node is seated around it "
                "by the lines that lead to it."),
            "icon_sprite": ("String URL of the SVG icon sprite a node's icon_id is a symbol of; without it a "
                "node that names an icon_id is drawn as an empty disc."),
            "items": ("Object mapping an item key to what its overlay says: {label, icon_id? or badge?, "
                "state?, note?, lead, facts: [{term, refs: [item key], none} or {term, text}], "
                "action: {label, href} or {}}. A fact with refs lists other items, each opening in "
                "the same overlay; none is said when it lists nothing. Empty when static."),
            "label": ("String naming the whole drawing for a reader who cannot see it (the instance's "
                "name, or a part's \"of\" it)."),
            "level": ("String naming which part's own level is drawn, or empty for the first level (the "
                "instance and its parts)."),
            "lines": ("List of [node id, node id] pairs, each drawn as one straight line. A line is "
                "structure (this holds that); the lines leading away from centre decide where "
                "each node is seated."),
            "nodes": ("List of node objects {id, label, size, icon_id?, badge?, state?, note?, hint?, "
                "query?, href?, shell_request?, item?}. size is one of hub, large, part, member, "
                "back (the small disc that goes back). icon_id is a symbol of icon_sprite; badge "
                "names a seam's kind and is drawn in its place; neither is an empty disc. state "
                "is working or refused and is drawn as a ring, with note written beneath the "
                "name; hint is read with the name and not drawn. A press does the first of: "
                "query, an object of surface-query values set through the shell (the page "
                "redraws at that level); href, a link, followed in place through the shell when "
                "shell_request (a portal shell request for the same page) comes with it; item, "
                "a key of items whose overlay opens. A node with none is drawn and opens "
                "nothing."),
            "static": ("Boolean; true draws the same graph unlit with nothing to press, no link and "
                "nothing focusable, as one image named by summary."),
            "summary": ("String sentence saying what the instance holds; the drawing's description for a "
                "screen reader, and its whole name when static."),
        },
    ),
    Kind(
        name="objects_panel",
        summary=("A list of a farm's typed objects (barns, tractors, animals, people) with + New, "
                 "edit and delete, each opening an object profile editor."),
        required=frozenset({"create_route", "delete_route", "filter_kinds", "kinds", "objects", "sandbox_id", "save_route"}),
        keys={
            "create_route": ("String route that creates an object."),
            "delete_route": ("String route that deletes an object; the POST carries sandbox_id, object_node, "
                "confirm and msn_id."),
            "filter_kinds": ("List of kind-value strings the panel was narrowed to (empty means all kinds)."),
            "kinds": ("List of {value, label, group, geo} object kinds offered in the + New select."),
            "objects": ("List of {node, name, kind, attrs, is_geo}: node is the object's local-domain "
                "address, attrs an object of attribute values summarised on the row, is_geo whether "
                "the kind carries geometry."),
            "save_route": ("String route that saves an edited object."),
        },
    ),
    Kind(
        name="planting_calendar",
        summary=("A Gantt-style planting chart: one row per plot, one bar per contract span over a "
                 "window of days, with day, span and cluster controls."),
        required=frozenset({"bars", "days", "rows"}),
        keys={
            "bars": ("List of {plot_node, contract_addr, start, end, product_name, product_node, batch, "
                "referent, gestation_days, color, whole_cluster}: start/end are ISO date-times and "
                "whole_cluster says the contract covers the plot's whole cluster."),
            "cluster_focus": ("String cluster node the chart is narrowed to, or empty."),
            "cluster_label": ("String label of cluster_focus."),
            "cluster_param": ("String surface-query parameter for the cluster focus (\"plan_cluster\")."),
            "contract_count": ("Integer number of contract spans on the farm."),
            "data_range": ("Object {start, end} of ISO date-times spanning every contract, or an empty object "
                "when there are none."),
            "day": ("String ISO date the window is anchored on."),
            "day_param": ("String surface-query parameter for the anchor day (\"plan_day\")."),
            "days": ("List of ISO date strings, one per column of the window."),
            "hidden_row_count": ("Integer number of free plots left out by the row cap."),
            "in_window_count": ("Integer number of contracts with a bar inside the window."),
            "plot_count": ("Integer number of plots on the farm."),
            "row_count": ("Integer number of rows shown."),
            "rows": ("List of {plot_node, label, occupied, cluster_node} plots shown, occupied ones "
                "first."),
            "span": ("String key of the window length (\"14\", \"35\" or \"91\")."),
            "span_options": ("List of {value, label} window lengths."),
            "span_param": ("String surface-query parameter for the window length (\"plan_span\")."),
        },
    ),
    Kind(
        name="project_gallery",
        summary=("A grid of cards (projects, writings, profiles or instances), each opening its "
                 "item by setting a surface query parameter, with an optional \"+ New\" card."),
        required=frozenset({"count_label", "empty_text", "pick_param", "projects", "title"}),
        keys={
            "layout": ("Optional string \"list\": cards of words rather than pictures, one to a row: "
                "each is its name, its excerpt under it, then its badges and meta; new_card is "
                "drawn as a button beside the title."),
            "new_card": ("Optional object {label, value}; draws a leading \"+\" card that sets pick_param to "
                "value."),
            "pick_param": ("String surface-query parameter set to a card's slug when it is clicked (default "
                "\"enchir_project\")."),
            "projects": ("List of cards {slug, name, excerpt?, feature?: {src, name}, photographs?, hidden?, "
                "status_word?, status?, badges?, meta?, url?}: excerpt replaces the picture with text, "
                "photographs and hidden are integer counts, meta replaces the default status/count "
                "line, badges is a list of {label, tone?} drawn before meta (tone \"neutral\" for a "
                "qualifier, otherwise the accent)."),
            "site": ("String origin (scheme and host) of the client's site the cards were read from "
                "(Enchir only)."),
        },
    ),
    Kind(
        name="project_page",
        summary=("One project opened for arranging: editable name, summary and bio, a summary line, "
                 "the photographs (feature choice, order, captions, hide), an optional video, an "
                 "upload control and one Save."),
        required=frozenset({"address", "back", "bio", "document", "feature", "marketing_name", "name", "photographs", "site", "slug", "status", "status_word", "submit", "summary", "upload_action", "url", "video"}),
        keys={
            "address": ("String street address of the project, drawn on the summary line."),
            "back": ("Object {label, param, value}; back button that sets surface query param to value "
                "(\"\" returns to the gallery)."),
            "bio": ("String longer description, paragraphs separated by blank lines."),
            "document": ("String name of the project document the profile is derived from, or empty."),
            "feature": ("String ref of the featured photograph."),
            "marketing_name": ("String marketing name, drawn on the page's summary line with status_word and "
                "address."),
            "name": ("String project name."),
            "photographs": ("List of {ref, src, name, title, hidden}: ref is the pool path, src the full URL, "
                "title the caption, hidden a boolean."),
            "site": ("String origin of the client's site."),
            "slug": ("String slug of the project on the client's site."),
            "status": ("String status word as stored."),
            "status_word": ("String human status word drawn on the page."),
            "submit": ("Object {route, sandbox_id, success_label, fixed: {slug}} the Save button POSTs the "
                "page's fields to."),
            "summary": ("String one-paragraph summary."),
            "upload_action": ("Object {route, sandbox_id, fixed: {slug}, success_label, record: {route, kind, "
                "project?, role?}}: a new photograph is posted to route first and then recorded in "
                "the books through record.route."),
            "url": ("String public URL of the project's page."),
            "video": ("Object {embed, title} for an embedded tour video, or null."),
        },
    ),
    Kind(
        name="record_form",
        summary=("A form: a title, inputs built from a field list (text, select, textarea, checkbox "
                 "groups, file), and one submit button that POSTs the values to a route and "
                 "refetches the panels."),
        required=frozenset({"fields", "submit_action", "submit_label", "title"}),
        keys={
            "fields": ("List of {key, label, type, value, placeholder?, options?, secondary?, wide?, "
                "prose?, quantity?, accept?}: type is \"text\" (default), \"select\", \"textarea\", "
                "\"checkboxes\" or \"file\"; options are {value, label, disabled?, group?, depth?} (a "
                "select draws options that share a group under that heading); "
                "secondary fields hide behind a \"More\" disclosure; quantity adds a number box per "
                "checkbox; accept is the file input's accept list."),
            "intro": ("String introductory sentence (onboarding tools only)."),
            "more_label": ("Optional string label of the disclosure that holds secondary fields (default "
                "\"More\")."),
            "submit_action": ("Object {route, sandbox_id?, datum_address?, fixed?, fields_key?, confirm?, "
                "danger?, quiet?, icon?, primary?, success_label?}: the POST goes to route with "
                "sandbox_id, msn_id, the fixed key/values and the field values (nested under "
                "fields_key when set); confirm {text, expect | expect_field, key?} requires typing "
                "a word before posting; danger and quiet restyle the button."),
            "submit_label": ("String text of the submit button (default \"Save\")."),
            "submit_note": ("String small print drawn inside the submit button under its label."),
            "surface": ("Optional string overriding the client-shell surface class (\"sheet\" with fields, "
                "\"action\" without)."),
        },
    ),
    Kind(
        name="record_table",
        summary=("A read-only table: a title and tally, optional notice, find box, back button and "
                 "picker, one row per record, optional per-row Show/Hide detail and extra tables "
                 "beneath."),
        required=frozenset({"columns", "row_count", "rows"}),
        keys={
            "active_tab": ("String tab name of the convention channel currently shown."),
            "back": ("Optional object {param, value, label}; drawn as a back button that sets surface "
                "query param to value."),
            "channel_id": ("String id of the channel app that built the table (the convention channel)."),
            "chosen": ("Object {state, city, street} of the currently chosen canvassing addresses."),
            "city_options": ("List of {value, label, parent} cities for the canvassing picker."),
            "column_kinds": ("Optional object mapping column name to \"number\", \"date\", \"path\" or \"text\", "
                "overriding the kind the display kit infers from the cell values (which sets "
                "alignment and wrapping)."),
            "columns": ("List of column-name strings, which are also the header text and the keys looked up "
                "in each row."),
            "contact_route": ("String route that creates a client at a door (canvassing table)."),
            "current": ("String, first 12 characters of the library convention tree's current version."),
            "detail_key": ("String naming a row field whose value, when it is a non-empty object, is drawn as "
                "a hidden key/value list opened by a Show/Hide button in an extra last column."),
            "detail_label": ("String header for the Show/Hide column added by detail_key."),
            "detail_prose": ("Boolean; true styles the detail list as prose."),
            "extra_tables": ("List of {title, columns: [string], rows: [object]} drawn as further plain tables "
                "under the main one."),
            "filter": ("Optional boolean; true always draws a find-in-list box, false never does, and "
                "absent draws one only for more than 20 rows in the client shell."),
            "filter_placeholder": ("Optional string placeholder for the find box (default \"Find...\")."),
            "frame": ("Optional object {glyph, name, kind, subtitle, lifecycle, address, version, source, "
                "sandbox, updated, hash}; when present (and the displayer module is loaded) the "
                "table is drawn inside the displayer's record frame instead of the plain layout."),
            "header_fields": ("Optional list of {label, value} facts drawn at the top of the displayer frame "
                "(frame mode only)."),
            "knocked_count": ("Integer count of rows already knocked (canvassing table)."),
            "map": ("Optional object {view [x, y, w, h], paths [{key, label, d}], chosen_path, path_param, "
                "points [{row, x, y}], point_r, point_r_max, note, label, list_label} drawing the rows as points over "
                "outlined paths, the default face with the table a face away; a point is its row by index, "
                "so choosing it ticks the row's selection box. Clicking chosen_path takes every point on "
                "it; another path sets surface query path_param to its key. {empty_text} alone says why "
                "there is no map."),
            "new_button": ("Optional object {label, param, value} drawn as the pane's filled button beside the "
                "title; pressing it sets surface query param to value (what it opens is the pane's to "
                "draw when the param says so)."),
            "offered": ("Integer number of house addresses on the chosen street (canvassing table)."),
            "outcome_options": ("List of {value, label} knock outcomes from the sandbox's local domain."),
            "params": ("Object {state, city, street} naming the surface query parameters of the canvassing "
                "pickers."),
            "pick": ("Optional object {label, param, options: [{value, label}], go_label} drawn as a "
                "select plus button that sets surface query param to the chosen value."),
            "pricing": ("Object {billed_cents, offers_count, subscriptions, held_unpriced, books_present, "
                "overhead_cents, overhead_projected, margin_cents} summarising the operator's priced "
                "services."),
            "row_class_key": ("String naming a row field; rows whose value for it is truthy are drawn flagged "
                "(class is-flagged)."),
            "row_count": ("Integer number of rows."),
            "row_open": ("Optional object {param, value_key or key, values?, label}; the first cell of each "
                "row becomes a button that sets surface query param to the row's value_key field, "
                "limited to values when given."),
            "rows": ("List of objects keyed by column name; a cell is a string or number, a link "
                "object {text, href, after?, new_tab?} drawn as an anchor (new_tab opens it beside "
                "the page), or a copy object {copy, text?} "
                "drawn as a button that puts copy on the clipboard."),
            "save_route": ("String route that records a knock (canvassing table)."),
            "selection": ("Optional object {key, label_key, export?, review?}: a checkbox per row and a bar "
                "acting on the chosen rows. export {label, filename, source?, columns [{key, label}], "
                "fallback?} writes a CSV in the browser (source names a row field holding the values); "
                "review {label, title, toggles [{value, label}], route, sandbox_id, day, submit_label, "
                "success_label, disabled_text} lists the chosen rows with a toggle per option and posts "
                "{entries [{<key>, types}], day} once."),
            "seam": ("Object {port, declared, bound, permitted, next_step} describing the port binding "
                "behind a Client Portal seam-fed table (Analytics, Email)."),
            "state_options": ("List of {value, label} states for the canvassing picker."),
            "street_options": ("List of {value, label, parent} streets of the chosen city for the canvassing "
                "picker."),
            "surface": ("Optional string overriding the client-shell surface class (\"facts\" by default for "
                "this kind)."),
            "tabs": ("List of tab-name strings of the convention channel."),
            "total": ("Optional total passed to the displayer's record body (frame mode only)."),
            "truncated": ("Integer count of addresses not included in rows (canvassing table)."),
            "writable": ("Boolean; whether the instance has a canvassing log to record knocks into."),
        },
    ),
    Kind(
        name="samras_domain",
        summary=("A document that defines a SAMRAS structure (such as the taxonomy) drawn level by "
                 "level, each node with the profile rows the sandbox holds for it, with node "
                 "retitling when can_edit is true."),
        required=frozenset({"document_id", "sandbox_id", "structure", "title"}),
        keys={
            "can_edit": ("Boolean added by the host's document view to allow retitling; absent "
                "means read-only."),
            "defined_count": ("Integer number of denoted addresses the document defines."),
            "denoted_count": ("Integer number of denoted addresses."),
            "document_id": ("String canonical id of the defining document."),
            "max_depth": ("Integer deepest depth."),
            "nodes": ("List of [address, title, child_count] triples in address order; a node's parent is "
                "its address without the last segment."),
            "profiled_count": ("Integer number of nodes with at least one profile."),
            "profiles": ("Object mapping a node address to a list of {type, document, label, fields: "
                "[{label, value}]} profile rows held for that node."),
            "roots": ("List of root addresses."),
            "structure": ("String structure name (for example \"txa\")."),
            "types": ("List of {label, document, archetype, entries, placed} profile documents found for "
                "the structure: entries is the row count, placed the rows whose node the structure "
                "denotes."),
            "undefined": ("List of addresses the structure denotes but the document defines no row for (so "
                "there is no title to rewrite)."),
        },
    ),
    Kind(
        name="settings_list",
        summary=("A list of settings, each a labelled switch or choice with optional explanatory "
                 "lines, and one Save button that POSTs every value."),
        required=frozenset({"configured", "empty_text", "notice", "risks_label", "settings", "stops_label", "title", "why_not"}),
        keys={
            "read_only_note": ("String shown instead of the Save bar when there is no submit route."),
            "risks_label": ("String term printed before each setting's risks line (default \"Risks\")."),
            "settings": ("List of {key, label, control?, value, options?, stops?, risks?, note?, tally?, "
                "tally_count?}: control \"choice\" draws a select over options [{value, label}], "
                "anything else a toggle whose value is a boolean (or \"true\"/\"1\"); stops and risks "
                "are drawn after stops_label and risks_label."),
            "stops_label": ("String term printed before each setting's stops line (default \"Stops\")."),
            "submit_action": ("Object {route, fields_key?, icon?}; with a route the controls are enabled and Save "
                "POSTs {msn_id, <fields_key or \"settings\">: {key: value}} to it; without one the "
                "controls are disabled."),
            "submit_label": ("String text of the Save button (default \"Save\")."),
        },
    ),
    Kind(
        name="site_preview",
        summary=("The client's live site in an iframe, with a page picker and an open-in-new-tab "
                 "link."),
        required=frozenset({"domain", "empty_text", "notice", "pages", "preview_param", "preview_token", "sandbox_attr", "site_url", "title"}),
        keys={
            "domain": ("String domain shown beside the title."),
            "pages": ("List of {path, label}; with more than one, a select reloads the frame at that "
                "path."),
            "preview_param": ("String query parameter added to every framed URL so the site's analytics can drop "
                "the portal's own visit."),
            "preview_token": ("String value for preview_param."),
            "sandbox_attr": ("String value for the iframe's sandbox attribute."),
            "site_url": ("String absolute http(s) URL of the site; anything else draws empty_text instead of "
                "a frame."),
        },
    ),
    Kind(
        name="sources_panel",
        summary=("A sandbox's source manifest: the pinned external sources with their status and an "
                 "update or re-pin button each, coverage counts, and buttons to add available "
                 "undeclared sources."),
        required=frozenset({"tool_id"}),
        keys={
            "coverage": ("Object {sandbox, manifest_present, declared, statuses: {status: count}, faithful, "
                "updates, undeclared_available, notes} summarising the manifest."),
            "manifest_document": ("String name of the manifest document (\"network_sources\" in the registrar sandbox, "
                "otherwise the default manifest name)."),
            "manifest_document_id": ("String canonical id of the manifest document, or empty when it does not exist."),
            "manifest_present": ("Boolean; whether the sandbox has a manifest."),
            "rows": ("List of {address, declared_name, sandbox, document_name, kind, hash_family, "
                "recorded_hash, status, detail, has_update, pinned_in, can_repin}: status is the "
                "verification verdict and can_repin whether a re-pin button is offered."),
            "tool_id": ("String \"sources_manager\"; the nested dispatcher paintPanelInto looks it up in "
                "window.__MYCITE_V2_TOOL_RENDERERS before the container registry (no tool renderer "
                "is registered under it)."),
            "undeclared": ("List of source-name strings that are available but not declared; each becomes an "
                "add button that POSTs add_source."),
            "verified": ("Boolean; whether recorded hashes were checked against the catalog."),
        },
    ),
    Kind(
        name="stat_tiles",
        summary=("A grid of big-number tiles, each optionally a button that switches the "
                 "surrounding tabbed hub to a named tab."),
        required=frozenset({"tiles", "title"}),
        keys={
            "surface": ("Optional string overriding the client-shell surface class (\"facts\" by default)."),
            "tiles": ("List of {label, value, tab?}; value is drawn as given (0 when absent) and tab, "
                "when set, makes the tile switch the enclosing tabs to that id (\"__plan\" means the "
                "\"plan\" tab). A tile with no tab is a figure and not a button."),
            "wide": ("Boolean; true gives each tile room for a longer figure and label (a row of four "
                "across a full-width pane, where the default grid packs them smaller)."),
        },
    ),
    Kind(
        name="synopsis",
        summary=("A small figures list: a title and tally, an optional value-column heading, and "
                 "label/figure rows."),
        required=frozenset({"items", "title"}),
        keys={
            "edit_action": ("Optional object {param, value}; draws a pencil button that sets surface query "
                "param to value (default \"1\")."),
            "grouping": ("String grouping of the job synopsis: \"trade\" or a period grouping."),
            "item_count": ("Integer number of items."),
            "items": ("List of {label, figure} rows; both are strings drawn as-is (figure is already "
                "formatted, for example \"$120.00\")."),
            "jobs": ("Integer number of jobs counted (job synopsis only)."),
            "total": ("String formatted money total of all priced jobs, or \"—\" when none (job synopsis "
                "only)."),
            "unpriced": ("Integer number of jobs counted but not summed because they have no price (job "
                "synopsis only)."),
            "value_label": ("String heading over the figure column; absent means no column heading."),
        },
    ),
    Kind(
        name="tabbed",
        summary=("A tab strip over one body; clicking a tab draws that tab's own panel payload "
                 "client-side, fetching it first if it was sent as a deferred stub."),
        required=frozenset({"active_tab", "tab_query_param", "tabs", "title"}),
        keys={
            "active_tab": ("String id of the tab to open first; falls back to the first tab when it names no "
                "tab in tabs."),
            "app_selector": ("Optional object {param, current, label, options: [{value, label, note}]} drawn as "
                "a select above the strip when it has more than one option; changing it sets the "
                "surface query param to the chosen variant id."),
            "farm_selector": ("Optional object {param, current, options: [{value, label}]} drawn as a select in "
                "the tab strip when it has more than one option; changing it sets the surface query "
                "param (default \"farm_sandbox\") and refetches; its only writer is the Agronomics "
                "hub in micyte/tools/agronomics_viewer.py, whose tool registration is commented out "
                "and whose tabs are lifted into other hubs without it, so no live payload carries "
                "it today."),
            "groups": ("Optional list of {id, label} heads; a tab whose group names one is drawn under it. "
                "The strip draws one head per group, where its first member stands; a group with one "
                "member is that member under the group's label, and a group with more draws its "
                "members in a row under the strip, opening on the one last opened. A group id is "
                "the browser's only: the tab param, a deferred fetch and a deep link name the member."),
            "permitted": ("Boolean stating whether the caller was allowed to read the sign-in directory "
                "(signin_manager only), so a reader can tell an empty realm from a refusal."),
            "seam": ("Object {port, declared, bound, permitted, next_step} describing the email port "
                "binding behind the Client Portal Email tab (permitted and declared are \"yes\"/\"no\" strings)."),
            "tab_query_param": ("String surface-query parameter name that records the open tab (so a reload reopens "
                "it) and that is posted to fetch a deferred tab."),
            "tabs": ("List of {id, label, tool_id?, deferred?, icon?, group?, panel_payload} tab entries; group "
                "names one of groups; icon is a "
                "logical icon name the tab draws as its glyph, with the label kept for assistive "
                "technology (and hidden on a phone); panel_payload "
                "is any container payload drawn into the body (a tool renderer keyed by tool_id "
                "wins over the container renderer), null draws a \"no sub-tools yet\" placeholder, "
                "and deferred=true means the payload is fetched on first open."),
        },
    ),
    Kind(
        name="taxa_product_table",
        summary=("Product profiles grouped under their taxonomy lineage, with an icon per group and "
                 "product, facet selects and a search box (the same renderer as "
                 "entity_profile_table)."),
        required=frozenset({"facets", "groups", "icon_url_prefix", "products"}),
        keys={
            "detail_param": ("Optional string surface-query parameter; when set, clicking an entity row sets it "
                "to the row's label (used to open an entity's detail page)."),
            "facet_fields": ("List of facet field-name strings, in the order their selects are drawn."),
            "facets": ("Object mapping each facet field name to a sorted list of the values present, used "
                "to fill the facet selects."),
            "groups": ("List of group headers {addr, parent, depth, label, scientific?, icon_ref, "
                "product_count}: addr is the group key that products point at through taxon, parent "
                "the enclosing group (or empty)."),
            "icon_url_prefix": ("String URL prefix for icons: an icon_ref is drawn as <prefix><icon_ref>.svg "
                "(default \"/assets/icons/\")."),
            "products": ("List of rows {taxon, name, subtitle, meta: [{label, value}], search, icon_ref, "
                "slug?, label?, ...facet fields}: taxon names the group the row sits under, search "
                "is the lower-case text the search box matches, and each facet field named in "
                "facet_fields holds the row's value for that facet."),
            "sprite_href": ("Optional string URL of an SVG sprite whose #<icon> symbols draw nodes without an "
                "icon_ref."),
        },
    ),
    Kind(
        name="taxonomy_dendro",
        summary=("The shared taxonomy (txa) drawn as a collapsible dendrogram with an icon per "
                 "node; Python still builds this payload, but only as input to other Python (see "
                 "dead_renderers)."),
        required=frozenset({"defined_count", "denoted_count", "icon_url_prefix", "nodes"}),
        keys={
            "defined_count": ("Integer number of denoted addresses that have a title."),
            "denoted_count": ("Integer number of addresses the structure denotes."),
            "document_id": ("String id of the txa document read."),
            "empty_count": ("Integer number of denoted addresses without a title."),
            "expand_to": ("List of node addresses to open initially (the lineages of the farm's crop "
                "profiles)."),
            "has_titles": ("Boolean; whether the txa titles document was found."),
            "icon_url_prefix": ("String URL prefix for icon_ref (drawn as <prefix><icon_ref>.svg)."),
            "iconed_count": ("Integer number of nodes with an icon (own or inherited)."),
            "nodes": ("List of {full_slug, parent_slug, depth, count, has_children, label, "
                "scientific_name, common_name, icon_ref, icon_inherited}: full_slug is the node's "
                "SAMRAS address, label the common name (or a prettified scientific name), "
                "icon_inherited whether icon_ref came from the nearest ancestor."),
            "orientation": ("String layout orientation; the builder sends \"vertical\" (root on top)."),
            "sprite_href": ("Optional string URL of an SVG sprite for nodes that carry an icon id instead of "
                "icon_ref."),
            "structure": ("String name of the SAMRAS structure decoded."),
        },
    ),
    Kind(
        name="",
        summary=("A refusal: nothing to draw; the shell shows the reason sentence in place of a "
                 "pane."),
        drawn_by="none",
        drawn_by_note=("No renderer is registered for the empty string; the top-level tool "
                       "dispatcher (renderToolPanelBody in v2_portal_shell_core.js) prints reason. "
                       "The nested dispatcher used inside tabbed and composite (paintPanelInto in "
                       "v2_portal_workbench_renderers.js) reads only error, so a refusal nested in "
                       "a tab shows \"No renderer for\" instead of its reason."),
        required=frozenset({"reason"}),
        keys={
            "archetype": ("String archetype the builder resolved before refusing (for example the one with no "
                "viewscope)."),
            "archetypes": ("List of archetype-name strings that do match the document's rows, sent when the "
                "asked archetype matched none."),
            "document_id": ("String id of the document that was asked for, when one was named."),
            "reason": ("String sentence saying why there is nothing to draw (for example \"<sandbox> has no "
                "txa document\")."),
        },
    ),
)

#: One payload shape for every viewscope container (`micyte/tools/_viewscope.py` builds it, and one
#: `mount` in `v2_portal_viewscope.js` draws it); which keys a payload fills depends on the container.
_VIEWSCOPE_KEYS = {
    "acts": ("List of {key, label, title, route, action, icon, confirm} declared acts; each is drawn as "
        "a button that POSTs {action, sandbox_id, msn_id, document, datum_address} to route, after "
        "a browser confirm when confirm is non-empty."),
    "address_space": ("Boolean true when the tree is a lazily-browsed address space built from the name index "
        "rather than from the document's rows."),
    "archetype": ("String name of the archetype whose viewscope drew the document; shown in the header."),
    "archetype_class": ("String name of the profile class the archetype belongs to (from the archetype library), or "
        "empty."),
    "archetype_note": ("String note from the archetype's declaration (or, for an address-space tree, why the "
        "document is browsed rather than listed); shown under the header when non-empty."),
    "archetypes_available": ("List of archetype-name strings that match rows in this document, i.e. the other archetypes "
        "it could be drawn as."),
    "columns": ("List of {field, label, primitive} column descriptors, one per slot."),
    "datum_address": ("String datum address of the first matching row (the one subject); enables the Edit bar and "
        "the acts bar and is posted with saves to /portal/api/v2/viewscope/save_viewscope_row."),
    "declared_container": ("String container the viewscope declares (\"slot_grid\", \"record_line\", \"tree\" or "
        "\"glyph_canvas\") before the builder adjusted it (a slot_grid over several rows is sent as "
        "record_line)."),
    "document_id": ("String canonical id of the document drawn."),
    "document_name": ("String canonical name of the document drawn; shown in the header and sent back with edits "
        "and acts."),
    "glyph_error": ("String; non-empty means the rows did not decode into a glyph and the renderer shows this "
        "reason instead of a drawing."),
    "groups": ("List of {name, slots: [slot]} where each slot is {field, label, primitive, values: "
        "[string], present, editable, not_editable_because, names?: [string], choices?: "
        "[{value,label}], choice_of?, rings?, bounds?, undecoded?, icon_url_prefix?, reference?, "
        "reference_reason?}; primitive is one of field_pair, text, node_chip, map_ring, reference, "
        "symbol, and a reference slot may carry a nested viewscope payload in reference."),
    "key_field": ("String field whose SAMRAS address value nests the tree (\"txa_id\", \"lcl_id\" or \"msn_id\")."),
    "lines": ("List of {datum_address, slots: [slot]} rows, one per matching document row, where each "
        "slot carries at least field, values and names."),
    "matched_rows": ("Integer number of rows that match the archetype and were drawn."),
    "max_depth": ("Integer deepest depth in nodes."),
    "names_indexed": ("Integer count of node names in the name index used to label addresses."),
    "nodes": ("Flat depth-first list of {address, label, depth, children, datum_address?, slots?, named?, "
        "descendants?, loaded?}; children is the direct-child count, descendants the whole-subtree "
        "count, and loaded=false means the children must be fetched."),
    "opened": ("Integer count of nodes expanded in this opening view (address-space browse only)."),
    "path": ("List of node objects from the outermost ancestor down to root, drawn as a breadcrumb "
        "(address-space browse only)."),
    "paths": ("List of {d, fill} where d is an SVG path string and fill a boolean (filled versus "
        "stroked)."),
    "reason": ("String explaining why there are no nodes (for example no tree key among the slots); shown "
        "when nodes is empty."),
    "root": ("String address the browse is opened at (empty for the top); address-space browse only."),
    "root_label": ("String label of root (address-space browse only)."),
    "roots": ("Integer number of top-level nodes."),
    "row_count": ("Integer number of rows in the whole document; shown as \"<matched_rows> of <row_count> "
        "rows\"."),
    "sandbox": ("String sandbox that holds the document; sent back with edits and acts and with lazy tree "
        "fetches."),
    "space_sources": ("List of {source, archetype, named} name tables merged into the address space "
        "(address-space browse only)."),
    "space_total": ("Integer number of addresses in the whole address space (address-space browse only)."),
    "total": ("Integer total addresses in the space (address-space browse only)."),
    "view_box": ("String SVG viewBox for the drawing (\"0 0 512 512\" when absent)."),
    "viewscope_source": ("String saying where the viewscope came from: written for this archetype or inherited from "
        "its profile class."),
    "warnings": ("List of strings: problems met while loading the archetype library and classes."),
}
_VIEWSCOPE_UNWRITTEN: dict[str, str] = {}
_VIEWSCOPE_SUMMARIES = {
    "glyph_canvas": ("A glyph document drawn as SVG paths at several sizes."),
    "record_line": ("A document with several rows of one archetype drawn as a table: one line per row, one "
        "column per declared slot."),
    "slot_grid": ("One subject (a profile, a boundary) drawn as named groups of labelled slots, with an Edit "
        "mode for editable slots and a row of act buttons."),
    "tree": ("A hierarchy of SAMRAS addresses drawn as an indented, collapsible table, either from the "
        "document's rows or as a lazily-fetched address space."),
}

declare(*(
    Kind(name=f"viewscope_{container}",
         summary=_VIEWSCOPE_SUMMARIES.get(
             container, f"A document drawn as the viewscope container {container!r}."),
         required=frozenset({"archetype", "archetype_class", "archetype_note", "archetypes_available", "declared_container", "document_id", "document_name", "matched_rows", "names_indexed", "row_count", "sandbox", "viewscope_source", "warnings"}),
         keys=_VIEWSCOPE_KEYS, unwritten=_VIEWSCOPE_UNWRITTEN)
    for container in _VIEWSCOPE_CONTAINERS
))
