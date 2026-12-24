"""What the portal's icon sprite contains — the one statement of it.

The rail draws its glyphs from a single sprite by external ``<use>``, and an external
``<use>`` pointing at a symbol the sprite does not contain **instantiates an empty box,
draws nothing, and reports nothing**. No console error, no network failure, no exception:
the slot is simply blank, and it looks like a CSS problem.

So membership has to be decided somewhere that knows the sprite's contents, and the browser
is not that place — the renderer has only a URL. This is that place, and the builder reads
the same table, so "what the sprite has" and "what the server is willing to name" cannot
drift apart. ``test_portal_icon_sprite`` rebuilds and byte-compares to keep the built file
in step with it.

Measured before this existed: `activity_icon_id_for_surface` can return ``workbench_ui`` and
a per-farm tool, neither of which is in the sprite; ``ExportManager.tool_id`` is
``export`` while the sprite carries ``export_manager``; and of the channels only ``agnet``
has a glyph, so a second channel was blank by construction. Three live blank slots, none of
them visible to any test.
"""

from __future__ import annotations

#: ``symbol id -> source leaflet stem``.
#:
#: A CLASS gets a glyph; an archetype inherits its class's; a tool declares its own. Where a
#: class has no glyph of its own it is absent here and resolution falls to its parent, which
#: is the same rule the viewscope lookup uses one layer down.
#:
#: A bare stem means the ``mycite-ui`` pool; a stem carrying a dot names its pool explicitly,
#: which is how the taxonomy reaches ``mycite-ag-family`` for the one glyph the UI pool has
#: no plant for.
SYMBOLS: dict[str, str] = {
    # --- the five root surfaces + the rail's furniture --------------------------------
    # (2026-08-21: the rail became exactly the five fixed surfaces — Compendium wears
    # the server rack, Utilities a plain gear, Network the MiCyte spore mark, and the
    # two new roots bring their own glyphs. The old `system` / `network` / `settings`
    # leaflets stay in the pool for the kind_* tree below.)
    "system": "mycite.server",
    # The operator's mycelium mark replaced the four-stroke spore on 2026-10-18 ("a poorly
    # designed MyCite logo for the network page that needs replaced"). The software ships
    # its leaflet (static/icons/leaflets). The old `micyte_mark` leaflet left the pool on 2026-11-13.
    "network": "mycelium_mark",
    "utilities": "gear",
    # THE FOUR-CELL BAR (2026-12-10). The operator's pictures draw Network, Gadgets, Home,
    # Profile. Gadgets wears four shapes, no two alike (it wore four frames alike, the
    # pool's `gallery`, which stays in the pool); Home is a house as one mass, its own
    # stem beside the outlined `home` a class wears; and Home's switch says Graph with
    # linked nodes. The id `gallery` is kept: it is the Gadgets root's, and a label
    # changes where an id does not.
    "gallery": "four_shapes",
    "home": "home_solid",
    "graph": "graph_nodes",
    "profile_interface": "profile_circle",
    "generic": "mss_box_datum_samras",
    "workbench_ui": "mss_tdatum_table",
    # --- the side bar (2026-12-10; the instance's menu from 2026-11-18) -----------------
    # The operator's sketch of 2026-11-18 drew a painter's palette for Theme, a wall socket
    # for Ports and a plug for Extensions. A port is the seam and an extension is what
    # fills it, so the two marks are a pair, and the instance diagram draws its Ports and
    # Extensions groups with the same two. Each is its own stem: none borrows a glyph
    # another entry holds.
    "theme": "palette",
    "ports": "socket",
    "extensions": "plug",
    # His mock-up of 2026-12-10 draws the rest: two lines, the lower one shorter, on the
    # band's first button (it was three bars alike, the pool's `menu`, which stays in the
    # pool); a pin over what is pinned; three stacked cubes for Tools; a triangle over a
    # square and a circle for Applications; and after each row's word an up-down chevron,
    # because the row unfolds where it stands. `more` is a page's OWN menu, at the far end
    # of the band from the side bar's button: three dots, so the two are never taken for
    # one another. `instance_settings` is the gear at the side bar's foot, in outline as
    # the picture draws it (Home's own glyph on the bar is the house; the gear as one mass
    # stays `utilities`). Seven stems of their own, shipped with the software.
    "side_bar": "two_lines",
    # `page_menu` (the three bars the band wore until 2026-12-11) stayed here one build
    # after the band stopped drawing it: the sprite in the shared pool is published BEFORE
    # the portal is, so an id the running build still asks for cannot leave with the build
    # that stops asking. It left with the next change to this table.
    "pin": "pin",
    "tools": "cubes",
    "applications": "shapes_outline",
    "unfold": "chevron_up_down",
    "more": "more_dots",
    "instance_settings": "gear_outline",
    # --- the discs of Home's graph (2026-12-11) -------------------------------------------
    # The operator's picture draws the instance as a house in OUTLINE on its disc (the bar's
    # Home is the same house as one mass, `home`), and "the Gadget Marketplace icon in
    # home" as four squares with one turned. The house is the pool's own; the squares are a
    # stem shipped with the software. Every other disc wears a glyph this table already
    # holds (the socket, the plug, the sliders, the four shapes, the database, the person,
    # the mycelium).
    "home_line": "home",
    "marketplace": "squares_turned",
    # The chip his picture draws beside the socket: Devices, on Home and on its tile (H4).
    "devices": "chip",
    # --- the Network page's head (2026-11-18) -------------------------------------------
    # The operator's mockup: beside the search, two speech bubbles for Messages and a bell
    # for Notifications; each opens a page with a way back. Three stems of their own.
    "messages": "chats",
    "notifications": "bell",
    "back": "back",
    # --- core tools and channels (icon_id is the tool_id unless the tool declares one) --
    # (agro_calendar, home_config and rolodex left with the calendar-only rail,
    # 2026-08-16 — their capacities render through the document layer now.)
    # THE TILES OF THE GADGETS PAGE (2026-12-10). The operator's mock-up of the page draws
    # each application and each instrument as a glyph on a dark tile, at a tile's weight:
    # a 2-unit line where the chrome's is 1.5, or a mass. Seven were drawn for it and ship
    # as leaflets (static/icons/leaflets); each is its own stem, and the pool's older
    # drawings stay where the class tree below still reads them.
    #
    # The month sheet, hung on its two rings (`kind_event_log` keeps the pool's `calendar`).
    "calendar": "calendar_month",
    "lcl_editor": "sort_relationship",
    "sources_manager": "link",
    # The CRM (the hub's id stays `quiar`, which install records name): the handshake,
    # shipped as a leaflet (2026-11-29, the operator: "rename the Quiar application to CRM
    # and use the handshake glyph"), and redrawn in place from his mock-up of the Gadgets
    # page (2026-12-10: "Fix CRM glyph design"). No other entry wears it.
    "quiar": "handshake",
    # The ERP (the hub's id stays `brevat`): a receipt with a torn foot, as the mock-up draws
    # it. Its own stem, because the pool's `receipt` is `kind_invoice`'s. It wore the till
    # (`pos`) until 2026-12-10; `kind_offer` and `kind_market_log` still do.
    "brevat": "torn_receipt",
    # Enchir is the OTHER end from brevat: not a till, a body of work. `content_engine`
    # is used by no other entry — checked against the table rather than assumed, after a
    # first pass reached for `gallery`, which the Gadgets root already holds. A borrowed
    # icon is two things that look alike in a tree, which is what this table prevents.
    "enchir": "content_engine",
    # The knowledge shelf: a pencil, the writing end. The same object as the pool's `edit`
    # (which `kind_note` keeps), drawn at a tile's weight.
    "oveure": "pencil",
    # The two DECLARED apps (2026-10-19), as the mock-up of 2026-12-10 draws them: the
    # scarecrow for the Almanac (the figure that stands in a field; it wore `mycite.field`),
    # and the fedora for Channel Admin (the one who keeps a channel; the hub's id stays
    # `director`, and it wore `mycite.hierarchy`).
    "almanac": "scarecrow",
    "director": "fedora",
    # Taxes (2026-12-16): the stamp, the mark a paid duty has carried since there were
    # duties. Held by no other entry; the pool's `receipt` is `kind_invoice`'s and the torn
    # one is the ERP's, and a third receipt would be three apps that look alike on one page.
    "taxes": "mycite.stamp",
    # The Client Portal (the hub's ids stay `pim*`): a globe inside a scalloped ring, the
    # seal on a document, as the mock-up of 2026-12-10 draws it. It wore a business card
    # (`mycite.address_card`). The package said `folder` until 2026-10-07, a stem this pool
    # never held, so the gallery drew the generic box for it (and for Grantor, whose package
    # icon it never asked for).
    "pim": "globe_seal",
    # --- the payment methods a client's own checkout may offer (2026-10-27) ------------
    # Each is a marketplace item AND a switch on PIM's Payment tab, so each needs a symbol
    # the sprite actually contains — an external `<use>` naming one it does not draws
    # nothing and reports nothing, which is what this table exists to prevent.
    #
    # MICYTE-DRAWN AND DELIBERATELY NOT THE VENDORS' MARKS. Apple Pay, Venmo and Cash App
    # each publish an asset kit with its own placement, clear-space and colour rules, and a
    # redrawn approximation of a trademark is worse than a plain glyph: it is wrong AND it
    # claims to be theirs. These say what the method IS — tap a wallet, pay a person, hand
    # over cash — and the LABEL beside them carries the name. Shipping the real marks is a
    # decision with licence terms attached, so it is the operator's.
    "card_payment": "mycite.payment",
    "apple_pay": "wallet_tap",
    "venmo": "peer_transfer",
    "cash_app": "cash_note",
    "quiar_overview": "tools",
    "project_manager": "tools",
    # Contacts, the tool and the instrument that reads every sandbox's: an address book, as
    # the mock-up of 2026-12-10 draws it. It wore the person (`profile`), which the class
    # tree's `kind_profile` and `kind_contacts` keep.
    "contacts_manager": "address_book",
    "job_manager": "tools",
    # `export`, not `export_manager`: the rail sends a tool's id, and ExportManager's is
    # `export`. The sprite carried the module name, so that slot drew nothing.
    "export": "archive",
    # The barn since 2026-11-30 (the operator's profile mock-up: "the icons I want to
    # represent AGNET, glyphs, and registrar"). AgNet is a channel, the one the farms meet
    # in; the broadcast mark it wore says LIVE on a profile now.
    "agnet": "glyph:barn",
    # Director-HandyWork, a trade directory's app: its kinds of work and its profiles.
    "handywork": "mycite.job",
    "grantor": "subject_congregation",  # the roster of client aliases the channel serves
    # A host's admin app over the accounts it keeps (invitations, sign-ins): the keys.
    "system_admin": "mycite.keys",
    # The board channel (2026-10-18): a seat per member, an office per seat. A GOVERNING
    # body's glyph, not the grantor's congregation — two channels on one profile page must
    # not wear the same mark (the table's own rule).
    "board": "mycite.governing_entity",
    # The convention (TASK-2026-09-11-001 P4): one id serves the surface AND the open
    # channel that offers it up — the base structure every tree is made of, a template.
    "convention": "sort_ztemplate",
    # --- the class tree ----------------------------------------------------------------
    "kind_profile": "profile",
    "kind_entity_profile": "organization",
    "kind_admin_entity_profile": "location",
    "kind_system_profile": "system",
    "kind_product_profile": "inventory",
    "kind_plantae_profile": "mycite-ag-family.leafy_green",
    "kind_project": "mss_stack",
    "kind_record": "pages",
    "kind_registry": "mss_tdatum_table",
    "kind_classification": "sort_relationship",
    "kind_contacts": "profile",
    "kind_roster": "subject_congregation",
    "kind_log": "time",
    "kind_invoice": "receipt",
    # WHAT MOVED, not what a thing is: `kind_product_profile` already holds the
    # crates (the product as a standing fact), so the movement log takes the parcels
    # — goods in transit in and out of a store (2026-09-12).
    "kind_stock_log": "mss_box_datumzparcels",
    # A tax ledger (2026-12-16): a ruled sheet. Not the app's stamp: the app is a tile on a
    # page of apps and this is a document in a list of documents, and neither list holds
    # another sheet.
    "kind_tax_ledger": "mycite.sheet",
    "kind_offer": "pos",  # the standing offers — the selling end, like the market log
    "kind_note": "edit",
    "kind_planting": "location",  # a batch put somewhere — the siting end
    # Its OWN glyph, not the registry's table or the log's clock: a class that borrows
    # another's icon is two classes that look alike in a tree, which is the one thing
    # these are here to prevent.
    "kind_site_analytics": "mycite.analytics",
    # The standing arrangement, not the receipt — `kind_invoice` already holds that.
    "kind_subscription": "billing",
    "kind_drawing": "mycite.image",
    "kind_event_log": "calendar",
    "kind_network_log": "network",
    "kind_job_log": "tools",
    # A trade's profile: the badge, not the person — `kind_profile` and `kind_contacts`
    # already hold that mark, and this class is the one a directory of trades is made of.
    "kind_trade_profile": "mycite.badge",
    # A DOOR, and its own: `home` was unclaimed in the pool (99 stems were, measured
    # 2026-09-02 against this table's values), and a canvassing log is precisely a list of
    # houses. Borrowing `kind_job_log`'s wrench would have put two different classes side
    # by side in one instance's tree wearing one mark, which is what every note in this
    # table is about.
    "kind_canvass_log": "home",
    # WHERE A PLACE IS (2026-11-29): a house's point, a street's outline, a region's
    # government, in the canvassing sandbox. The map: `home` is the canvass log's door and
    # `location` is a planting's and an administrative entity's; `mycite.map` was unclaimed.
    "kind_place_profile": "mycite.map",
    # A JOB AS A DOCUMENT, and its service lines. Distinct glyphs on purpose: `kind_job_log`
    # already holds `tools`, which five entries in this table share, and the note above
    # says why that matters — "a class that borrows another's icon is two classes that look
    # alike in a tree". Measured 2026-09-02 on the deployed activity rail, where `quiar`
    # and `job_manager` both resolved to `tools` and drew the same wrench side by side.
    # `contract` is the agreed piece of work; `hardware` is one service performed under it.
    "kind_job_profile": "contract",
    "kind_job_service": "hardware",
    "kind_market_log": "pos",          # a till, not a generic payment card
    "kind_event": "ticket",
    "kind_measure": "mss_lense_spacial",
    # A SETTINGS DOCUMENT — rows of choices a client makes (`mail_policy` first): three
    # sliders, drawn for it (2026-10-16). Not `gear`, which Utilities wears on the rail, and
    # not the pool's old `settings` hex nut, which reads as `kind_job_service`'s hardware.
    "kind_settings": "sliders",
    # One party's copy of a conversation under a contract (2026-12-02): the envelope,
    # unclaimed in the pool. Not `chats`, which the Messages view itself wears, and not the
    # pool's `thread`, which draws a node on a hexagon, not a conversation.
    "kind_message_log": "mail",
    # A person's values sealed to the hidden address (2026-12-02, `addressing`): the padlock,
    # unclaimed in the pool. Not `secret`, a shield that reads as a guard rather than a value
    # kept shut, and not `keys`, which is what opens it.
    "kind_addressed_values": "lock",
    # --- the Compendium's landing ----------------------------------------------------------
    # A SANDBOX as the instance's landing draws it (operator, 2026-10-18: "show the sandboxes
    # as items using a database server glyph"). Drawn for it: a three-tier cylinder with a
    # status light per tier. Not `system`, the rack the Compendium itself wears on the rail —
    # the page and the things on it would look alike — and not the pool's plain `data`
    # cylinder, which says "a database" without the server.
    "sandbox": "database_server",
    # --- the profile (2026-11-30, the operator's mock-up) -----------------------------------
    # A stem ``glyph:<title>`` is a drawing of the glyph library's own seed, drawn into the
    # sprite from the same path data the library files: the mark a tree's node wears and the
    # one the page draws are one drawing. The three tiles under a profile's name: its kind,
    # whether it is live, and how many it is connected to. Not ``kind_*``: those name datum
    # types, each with a glyph of its own in the tree (`test_a_type_wears_its_glyph...`).
    "organization": "glyph:legal entity",
    "person": "glyph:person",
    "live": "broadcast",
    "connections": "glyph:link",
    # The two headings: the channels a profile is in, and the sources it offers up ("a new
    # icon for sources overall").
    "channels": "glyph:television",
    "sources": "glyph:books",
    # A resource is drawn with the face of the sandbox it is made from, which its own node
    # under meta wears; until a tree dresses that node, these are the marks the operator drew
    # for the three a profile offers. Named for the sandbox, as a channel's is for the channel.
    "glyph": "glyph:glyph mark",
    "registrar": "glyph:scroll",
    "taxonomy": "mycite-ag-family.leafy_green",
}

#: What a rail item falls back to. The sprite must always contain it — if the fallback is
#: itself missing, every unknown id draws nothing and the fallback has achieved nothing.
GENERIC_ICON_ID = "generic"


def icon_id_or_generic(icon_id: object) -> str:
    """``icon_id`` when the sprite has it, else the generic glyph.

    Decided HERE rather than in the renderer, which knows only a URL. The renderer's comment
    used to claim "the sprite either has that symbol or the generic one is used"; nothing
    implemented the second half, and the ``if/else`` chain that had — drawing a circle for
    anything it did not know — was deleted when the sprite replaced it.
    """
    token = str(icon_id or "").strip()
    return token if token in SYMBOLS else GENERIC_ICON_ID


__all__ = ["GENERIC_ICON_ID", "SYMBOLS", "icon_id_or_generic"]
