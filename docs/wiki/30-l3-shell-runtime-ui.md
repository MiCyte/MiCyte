# 30 — L3 shell, runtime and UI

> Status: as-built
>
> [← Overview](00-overview-and-glossary.md)

The portal page is described by the shell state machine in `micyte/state_machine/`, composed per request by the host runtime, and rendered by the JavaScript shell.

## Parts

| Part | Location | Role |
|---|---|---|
| Shell state machine | [`micyte/state_machine/portal_shell/`](../../micyte/state_machine/portal_shell/README.md) | Shell dataclasses, the surface catalog, the canonical query, tool eligibility. Pure: no I/O |
| Lenses | `micyte/state_machine/lens/` | Encode and decode a datum value for display ([81](81-lens-authoring-guide.md)) |
| NIMM and AITAS | `micyte/state_machine/nimm/`, `micyte/state_machine/aitas/` | The staged-mutation contract and its context model |
| Runtime | host application, `instances/_shared/runtime/` | Composes the page bundle for a request (`portal_shell_runtime.py`), the palette endpoints (`portal_palette_runtime.py`), the mutation lifecycle (`portal_datum_workbench_mutation_runtime.py`) |
| Flask host | host application, `instances/_shared/portal_host/app.py` | Routes, page rendering, the host's own shell extension |
| JS shell, page and manifest | [`micyte/ui/`](../../micyte/ui/__init__.py) | The scripts, stylesheet, icons and page (`static/`, `templates/`); `manifest.py` says what the page loads; a host adds its own containers with a `ShellExtension` |
| Envelope and panel loop | [`micyte/ui/envelope.py`](../../micyte/ui/envelope.py), [`micyte/ui/panels.py`](../../micyte/ui/panels.py) | The frame every shell request is answered in; the loop that builds each tool's panel |
| Local host | [`micyte/ui/local_host.py`](../../micyte/ui/local_host.py) | The shell over a store on one machine, with no hosting service ([83](83-running-the-shell-locally.md)) |

## Surfaces

`build_portal_surface_catalog()` in `shell_registry.py` lists 21 surfaces under five roots:

| Root | Route | Children |
|---|---|---|
| Compendium (`system.root`) | `/portal/compendium` | `system.tools.workbench_ui` (`/portal/system/tools/workbench-ui`), which hosts every tool |
| Network (`network.root`) | `/portal/network` | `browser`, `p2p`, `inbox`, `profile` |
| Gadgets (`gadgets.root`) | `/portal/gadgets` | None |
| Profile (`profile.root`) | `/portal/profile` | None |
| Utilities (`utilities.root`) | `/portal/utilities` | `apps`, `marketplace`, `contracts`, `published`, `tools`, `ports`, `peripherals`, `wallet`, `extensions`, `grantee_profile`, `tool_exposure` |

`/portal/system` redirects (302) to `/portal/compendium` with the query preserved.

## Four pages

The bar does not draw the five roots. `PRIMARY_PAGES` in `shell_registry.py` groups them into four pages, and `primary_pages()` resolves that declaration against the catalog a request is given:

| Page | Roots | Its switch draws | Its views | Pressing its cell opens |
|---|---|---|---|---|
| Network | Network | nothing | Messages, Notifications | Network |
| Apps | Apps | nothing | none | Apps |
| Home | Utilities (drawn as "Graph"), Compendium (drawn as "Docs") | Graph, Docs | none | Utilities, or Compendium where the catalog holds no Utilities |
| Profile | Profile | nothing | none | Profile (the bar's foot) |

Gadgets and Home were one page, Instance, from 2026-11-17 to 2026-12-10, and its switch drew Docs and Gadgets. The page was labelled Gadgets until 2026-12-24 and is Apps since; its id, route and stylesheet names still say `gadgets`.

A page with no root in the catalog is not drawn, so a catalog built with `network_enabled=False` has three pages, and the Lite set, which holds neither the gallery nor the Compendium, draws Network, Home and Profile with Utilities as Home's one root. `primary_page_id_for_surface()` answers through a surface's root, which is how a child surface lights its page's cell. `primary_page_id_for_address()` answers for an address: a tool's address is a query on the Compendium root, and an open tool is on the page that holds the gallery, so it lights Apps and draws no switch.

A page's roots are its `members`, and a page with two or more gets a switch above the workbench, one segment each. On Home that is Graph and Docs. A segment is lit on its own root; on a surface under a root (a Utilities tab) both are drawn and neither is lit. It travels in the activity bar's region as `page_switch` (`{}` when the open page has one root), so the composition is still two regions. No route, label or landing moved: the pages are a grouping the bar draws, not new surfaces.

The side bar is the shell's, not a page's. It is declared once in `shell_registry.py` and `side_bar()` resolves it against the catalog a request is given, as a page is resolved. `SIDE_BAR_ROWS` holds its five rows, each a `SideBarRow`: Theme, Ports, Extensions, Tools and Applications. A row unfolds one kind of list (`list_kind`). `themes` and `tools` are lists the page already holds (the options of its theme select; what its tool search holds) and are drawn from there; `items` come with the row, from the host. Ports and Extensions each name the page their list ends in, the Utilities root with `group=ports` or `group=extensions`. Tools and Applications name the root their items open on (`opens_on`), and a catalog without that root draws no such row, which is why the Lite set draws three. The foot is three controls, each a root a catalog may leave out: a gear to the instance's own page (`SIDE_BAR_SETTINGS`), a field that opens the page's tool search (`SIDE_BAR_SEARCH`), and a plus to the marketplace (`SIDE_BAR_ADD`). The words of its own furniture (`Pinned`, `Show more`) are declared beside the rows, so no renderer spells one. From 2026-11-18 to 2026-12-10 a page declared a menu of its own (`PrimaryPage.menu`), Apps and Home shared one titled "MiCyte - Instance", and Network and Profile drew no button.

It travels beside the switch as `page_menu` (the key kept its name): `{title, labels, pinned, rows, more, foot}`. A row is `{id, label, icon_id, list, empty, opens, open}`, with `items` where the host lists them and `page` (`{label, href, active}`) where the list ends in a page; `open` is true on the row whose page is the open address. `pinned` is the gadgets the instance keeps on its rail. `more` is the host's own pages that no row reaches (`{id, label, href, active}`), and a client door sends none. `foot` holds `settings`, `search` and `add`, each only where its root can be addressed. A door rebuilds every address at its own, drops what it cannot address, and sends no plus when it serves no marketplace.

A host may let an instance arrange the page its apps are drawn on. The page's payload then carries `can_arrange`, `arrange_route` and `arrange_msn`, each tile carries `off_page`, and the tiles arrive in the kept order. A press held for half a second loosens the page (a button that is drawn only while it holds the focus does the same for a keyboard): a tile is carried to a new place among its own group, the minus on its corner takes it off the page, and the plus on a tile under "Not on this page" puts it back. Arrow keys move the focused tile and Delete takes it off. The page posts `{msn_id, order, off}` to `arrange_route` once, when it is tightened (Done, Esc, a press on its ground) or left while loose, and only if it changed; a refusal is said on the page, which stays loose. A tile taken off is drawn on no launcher: not on the page, the rail or the side bar's `pinned`. It keeps its pin and stays installed, so the side bar's Applications still lists it and putting it back restores it everywhere. Where motion is reduced nothing sways or slides.

The side bar's button is the first thing in the title row on every page. It opens the side bar as a drawer from the left edge (a native `<dialog>`: Esc, a press outside it, or its close button shuts it, and focus returns to the button). Nothing lights the button; the row for the open address is drawn unfolded, with its last entry marked. A row's list is written when the row is unfolded. The theme select is one node, bound once, and it stays in the title row's slot: where the side bar lists themes the select is not drawn, and a choice in the Theme row sets the select and dispatches its `change`. It is never moved into the drawer, never drawn twice and never recreated. A tool chosen in the Tools row is opened the way a choice in the tool search is. The foot's field closes the drawer and opens the tool search in the title row (`data-app-search="yes"` on the row) until the search is left by a press elsewhere or by Esc; on a page with a head of its own, the head stands down for as long.

A page may also declare views (`PrimaryPage.views`, a tuple of `PageView`): pages its head opens in the page's own place, each with a way back. A view is the page's root with a query, so it has an address, a reload keeps it, and the bar keeps the page lit. Network declares two, `view=messages` and `view=notifications`; `network_root_surface_query.NETWORK_ROOT_VIEWS` is the vocabulary the address accepts (`map` is the default, and anything else is read as `map`). Views travel beside the side bar as `page_views`: `{page_id, items, open}`, each item `{id, label, icon_id, href, active}`, and `open` the open view's `{id, label, back_href, back_label}` or `{}`. A view draws no map; until the contract inbox and contract-carried notices fill them, each shows what will arrive there.

Profile declares three, `view=accounts`, `view=settings` and `view=edit` (`PROFILE_VIEWS` in `shell_schemas.py`), which are what the profile's tabs and its Session block were until 2026-11-30. The page opens each from its own body rather than from buttons in the head. The head's middle holds the session: the instance's monogram (the registrar's, else the name's initials) and a chevron, which opens Accounts, where the instances this sign-in may open, the accounts the phone app keeps, and Sign out are. The profile's last row opens Account settings (the theme, the privacy policy, the operator's client sign-ins, Delete account), and its Edit profile button opens the two documents a profile is drawn from. Choosing another instance on Accounts lands on that instance's profile (`switchSandbox(..., {leave: ["view"]})`). The head carries the page's id (`data-page-id`) for what one page draws differently: Profile's three bars stand at the head's end, and on a phone over the end of its capsule.

A page that declares views has a head of its own (`data-page-head="own"` on the title row): the page's one search (the network browser's, or on the operator's portal a search over the same map; the map's sheet then draws none; on Profile the session's monogram instead of a search) and the view buttons, and neither the tool search nor the theme select. Apps and Home keep the tool search; the theme is the side bar's Theme row on every page, and on Profile's Account settings as well. A page's own drop-down menu (Network's Sign in, Messages and Notifications; Profile's three bars) stands at the title row's end, under three dots, since the side bar took the row's start. With a view open (`data-page-view`) the head is a back button and the view's name. Back is an anchor to the page's address; when this page was loaded by a press of the view's button on the page, moments before, it goes back through history instead (the note is taken once, as the page loads, so it never outlives that entry), so a phone's own back gesture and the button agree. A client door builds the views at its own addresses and keeps `view` in its address, dropping the default.

`group` is the Utilities root's one selection key, and it names the level of the instance graph the page draws ([92](92-ports-as-four-layers.md#the-instance-graph)). `canonical_query_for_surface_query` keeps it only when it names one of `UTILITIES_GROUPS` (`apps`, `ports`, `extensions`, `sandboxes`, `settings`, `devices`). The instance's facts carry the answer as `open_group`, and the graph draws that part's own level, or the first level when there is no group or it names a part this door does not draw. A press on a part's disc sets it through the shell (`setSurfaceQueries`), and after the page redraws the keyboard's focus is on the small house that goes back, or on the part just left.

On a screen 700px wide or narrower the bar is one capsule at the foot of the screen: 51px tall (`--size-bottom-bar`), standing 27px off each side of a 402px screen and the same share of a narrower one (`--bar-side`), equal cells with a glyph and its name, the open page's cell a lighter capsule inside it, all in opaque colours. It stands on the open page's own ground (`--bar-ground`: the paper, or the panel's colour under the documents' plane), with no sheet, grip or band of its own. The operator's pictures of 2026-12-10 draw it so. It was a capsule from 2026-11-17, stood in a sheet with a grip from 2026-11-24, and ran from edge to edge from 2026-12-06 after the design handoff of 2026-12-05. It stands inside the device's home-indicator band, not a whole band above it: its bottom margin (`--bar-foot`) is `env(safe-area-inset-bottom)` less 12px, and never under 8px. A web view that ends above that band and still reports it would spend the band twice, so inside the phone app `installFootBand()` in `v2_portal_shell_core.js` compares the screen's height with the page's; when the app has kept a band back it sets `data-foot-band="outside"` on the shell, and the bar stands 8px off the page's foot. The capsule is the one shape in the stylesheet that is not the barely rounded `--radius`: `--radius-pill` is read by the bar and its cells, by the controls of the phone's top bar, and by nothing else, and `test_the_portal_is_plain.py` names each reader and holds that.

At the same width the title row is one solid bar in the same colour, 56px (`--size-top-bar`) and the status-bar inset together, so a clock the device draws in white stands on the bar. A button on it is a 44px disc a shade above the bar (`--coal-button`) with a lit rim (`--coal-rim`), 16px in from the screen's side: the side bar's button first, at the left, and at the row's end either a search glass or the page's own menu. The operator's pictures of 2026-12-10 draw them so; from 2026-12-06 a button was its glyph with no ground. The tool search is the glass until it is pressed ("Search icon instead of search bar"): then its field takes the row's middle, and gives it back when it is left. A page with a head of its own draws no glass. A field on the bar (the switch, a search) is a pill a step lighter than the bar (`--coal-raised`), 40px tall, with no edge and no shadow. The switch's open segment is a capsule inside its pill, in the bar's own colour and the open cell's ink, and it alone wears its glyph. No page says its name in the row on a phone: the bottom bar's lit cell says it. From 2026-11-18 to 2026-12-06 the row had no ground and its controls stood on the page as capsules.

On a phone the open side bar takes 88% of the screen (24rem at most) and pushes the page aside by exactly that; what is pushed past the screen's edge is clipped, not scrolled to. Its head is the bar carried across: the bar's colour from the screen's top, the bar's height and the inset together, its title under the clock. The pushed page's own button comes to rest just past the drawer's edge, and the drawer's close button stands exactly on it, unpainted. Under the head: what is pinned (a phone's bar draws no pinned gadget, so this is where a phone finds them), the rows, `Show more`, and the foot's gear, field and plus. A browser without `:has()` draws the drawer over the page instead. A desk's sheet is 22rem at most, covers the page, and draws its close button; a desk keeps its title bar, the search as a field, and its barely rounded boxes. `test_the_phones_top_row_is_a_bar.py` holds the rules, `test_the_side_bar.py` the drawing in every theme, and `test_the_phone_frame_as_drawn.py` the whole frame: both bars on every top-level screen, and all chrome together under 30% of a 390px phone's height.

An open app names itself in that bar: its name, and under it `App · ` and whose it is. The shell marks the bar (`data-app-open="yes"`) when the workbench it drew is a tool's, and on a phone the stylesheet then hides the page's switch and the tool search, shows a search button that swaps the search in when pressed, and hides the strip under the bar that would say the name again.

On Network at that width the bar is a browser's between the row's two discs: the side bar's button, the address field (a globe and the address as read, `domain/page`, with `…` standing for the middle of a longer path), reload beside the field, and the page's own menu at the row's end. The page's tabs are joined to the bar under it, with a plus that takes the address field. The map's slide-up sheet ends where the page does, above the bottom bar, 8px in from each side, opaque, its top corners rounded by `--radius-sheet`. The browser's own sheet (bookmarks and recently visited) has no height at rest on a phone and is not there to press: pressing the address raises it, and so does the row "Bookmarks and recent" of the page's own menu. `--bar-zone` restates the numbers the bar is drawn with, beside `--bar-foot`. `test_the_network_page_as_drawn.py` and `test_the_network_address_bar.py` hold the drawing.

An app's tabs (`renderTabbed`) never cut a tab at the screen's edge. When the row cannot show every tab whole, or holds more than five on a phone, it keeps the leading ones and puts the rest, in the declared order, under a last tab named More; when the open tab is one of those, More carries its name and the accent. A strip some other renderer draws still scrolls inside itself and fades at the side that has more. `test_tabs_are_one_row.py` holds both.

A choice between views of one thing is one segmented control, `.v2-seg`: a row of options a thumb high, each with its word, the chosen one filled in the strong ink. The Network page's Map, Channels and Profiles are drawn with it.

## A request

1. The page route calls `_render_surface`, which embeds a bootstrap shell request and the JS module manifest (`PORTAL_SHELL_MODULE_CONTRACTS`) into `portal.html`.
2. `v2_portal_shell.js` loads the declared modules in order. `v2_portal_shell_core.js` posts the request to `POST /portal/api/v2/shell`.
3. `run_portal_shell_entry` resolves the instance scope from the store's portal-authority snapshot, resolves the surface (an unknown surface falls back to `system.root` with `allowed=False`), and builds the surface's bundle.
4. `build_shell_composition_payload` assembles two regions: the activity bar and the workbench. The envelope schema is `mycite.v2.portal.runtime.envelope.v1`.
5. The client validates the envelope and dispatches each region to its renderer: `v2_portal_shell_region_renderers.js` (the activity bar: the page cells, pinned tools, the Profile slot, and the open page's switch and menu) and `v2_portal_workbench_renderers.js` (everything else: the Compendium, the tool host, document tables, forms).

## Navigation is query state

Selection travels as `surface_query`. `canonical_query_for_surface_query` in `shell.py` keeps only the keys each surface names and always adds `msn_filter`, the instance the page is on. On the Compendium and the tool host the keys include `document`, `mode`, `sandbox_filter` (inferred from an `lv.` document id when absent), `tools` (a comma-separated list of open tool ids), `view` and `doc_view`.

The reducer (`reduce_portal_shell_state`) and its transitions are still in the tree but are not used: `REDUCER_OWNED_SURFACE_IDS` is empty, so no surface is reducer-owned and the client's `dispatchTransition` does nothing.

## Tool palette

The menubar search lists tools that apply to the current selection. It calls `GET /portal/api/tools/eligible` for a selected datum and `GET /portal/api/visualizers/for-sandbox` for a sandbox. `recognize_applicable_tools` in `tool_eligibility.py` matches a document's archetype and source kind (widened by its hyphae chain) against each tool's `applies_to_archetype` and `applies_to_source_kind`. Whether a tool is offered on a sandbox at all is `instance_can_use` ([46](46-the-applications-as-built.md#why-a-tool-shows-on-one-sandbox-and-not-another)).

## Writes

`POST /portal/api/v2/mutations/<action>` runs the mutation lifecycle (`stage`, `validate`, `preview`, `apply`, `discard`) for datum workbench and datum document targets. A workbook apply decodes the edited WORKBOOK-YAML, compiles it to ops, plans the migration and applies it ([10](10-l1-core-engine.md#editing-a-sandbox)). Tools post to their own declared routes, and each write is checked against the write policy ([`micyte/ports/datum_write_policy/`](../../micyte/ports/datum_write_policy/README.md)).

`micyte/state_machine/nimm/` defines the same lifecycle as a contract (`StagingArea`, `NimmDirectiveEnvelope`, `MutationContractRuntimeHandler`). The live mutation runtime implements the lifecycle directly and does not subclass the handler.

## Known gaps

- `shell.py` and `shell_state.py` both define `PortalScope`, `PortalShellChrome`, `PortalFocusSegment`, `PortalShellState`, `PortalShellTransition`, `PortalShellRequest`, `PortalSurfaceCatalogEntry` and `PortalShellResolution`.
- `micyte/state_machine/mediation_surface/` is an empty scaffold.
- The read path renders a SQL projection, not WORKBOOK-YAML ([10](10-l1-core-engine.md#read-path-and-write-path)).
