"""Portal surface catalog and tool registry builders and resolvers."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from micyte.core.network_root_surface_query import (
    NETWORK_VIEW_MESSAGES,
    NETWORK_VIEW_NOTIFICATIONS,
    NETWORK_VIEW_QUERY_KEY,
)
from micyte.core.scalars import as_text

if TYPE_CHECKING:
    # Lazy at runtime to break the circular import with shell.py (Phase 12a).
    from .shell import PortalToolRegistryEntry

from .shell_schemas import (
    GADGETS_ROOT_ROUTE,
    GADGETS_ROOT_SURFACE_ID,
    NETWORK_BROWSER_ROUTE,
    NETWORK_BROWSER_SURFACE_ID,
    NETWORK_INBOX_ROUTE,
    NETWORK_INBOX_SURFACE_ID,
    NETWORK_P2P_ROUTE,
    NETWORK_P2P_SURFACE_ID,
    NETWORK_PROFILE_ROUTE,
    NETWORK_PROFILE_SURFACE_ID,
    NETWORK_ROOT_ROUTE,
    NETWORK_ROOT_SURFACE_ID,
    PROFILE_ROOT_ROUTE,
    PROFILE_ROOT_SURFACE_ID,
    PROFILE_VIEW_ACCOUNTS,
    PROFILE_VIEW_EDIT,
    PROFILE_VIEW_QUERY_KEY,
    PROFILE_VIEW_SETTINGS,
    REDUCER_OWNED_SURFACE_IDS,
    SYSTEM_ROOT_ROUTE,
    SYSTEM_ROOT_SURFACE_ID,
    TOOL_SURFACE_IDS,
    UTILITIES_APPS_ROUTE,
    UTILITIES_APPS_SURFACE_ID,
    UTILITIES_CONTRACTS_ROUTE,
    UTILITIES_CONTRACTS_SURFACE_ID,
    UTILITIES_EXTENSIONS_ROUTE,
    UTILITIES_EXTENSIONS_SURFACE_ID,
    UTILITIES_GRANTEE_PROFILE_ROUTE,
    UTILITIES_GRANTEE_PROFILE_SURFACE_ID,
    UTILITIES_GROUP_QUERY_KEY,
    UTILITIES_MARKETPLACE_ROUTE,
    UTILITIES_MARKETPLACE_SURFACE_ID,
    UTILITIES_PERIPHERALS_ROUTE,
    UTILITIES_PERIPHERALS_SURFACE_ID,
    UTILITIES_PORTS_ROUTE,
    UTILITIES_PORTS_SURFACE_ID,
    UTILITIES_PUBLISHED_ROUTE,
    UTILITIES_PUBLISHED_SURFACE_ID,
    UTILITIES_ROOT_ROUTE,
    UTILITIES_ROOT_SURFACE_ID,
    UTILITIES_TOOL_EXPOSURE_ROUTE,
    UTILITIES_TOOL_EXPOSURE_SURFACE_ID,
    UTILITIES_TOOLS_ROUTE,
    UTILITIES_TOOLS_SURFACE_ID,
    UTILITIES_WALLET_ROUTE,
    UTILITIES_WALLET_SURFACE_ID,
    WORKBENCH_UI_TOOL_ENTRYPOINT_ID,
    WORKBENCH_UI_TOOL_ROUTE,
    WORKBENCH_UI_TOOL_SURFACE_ID,
)
from .shell_state import PortalSurfaceCatalogEntry

#: The two surface sets a portal can serve. FULL is every surface this catalog declares.
#: LITE is MiCyte Lite (operator, 2026-11-07): the dashboard of an account that cannot
#: change its instance -- a free account, which is still its own small instance
#: (2026-10-09); Lite changes what it SEES, never what it is.
SURFACE_SET_FULL = "full"
SURFACE_SET_LITE = "lite"
SURFACE_SETS = (SURFACE_SET_FULL, SURFACE_SET_LITE)

#: What Lite holds: the Network map, Utilities (the instance, drawn static, with nothing to
#: select and no Marketplace) and Profile. No Compendium and no Gadgets, and therefore no
#: tool surface: every tool opens on one of those two pages, so a Lite catalog that left
#: either out but kept a tool would be a side door into the page it removed.
LITE_SURFACE_IDS = (NETWORK_ROOT_SURFACE_ID, UTILITIES_ROOT_SURFACE_ID, PROFILE_ROOT_SURFACE_ID)

#: Where a Lite account lands: which instance this is, and its account with its host.
LITE_LANDING_SURFACE_ID = PROFILE_ROOT_SURFACE_ID


@dataclass(frozen=True)
class SideBarRow:
    """One row of the side bar: a word, a glyph, and the list it unfolds where it stands.

    The operator's mock-up (2026-12-10) draws each row with an up-down chevron after its
    word: pressed, the row opens its list in place, and pressed again it closes. What the
    list IS differs (`list_kind`): the themes this page can wear, the tools its search
    holds, or items the host sends with the row. A row whose list has a page of its own
    names it: ``surface_id`` and the ``query`` that root opens with ("Ports" is the
    instance's root with its ports group open), and ``page_label`` is the word of the
    list's last row, the one that opens that page.
    """

    row_id: str
    label: str
    icon_id: str
    list_kind: str
    surface_id: str = ""
    query: tuple[tuple[str, str], ...] = ()
    page_label: str = ""
    #: What the unfolded row says when its list holds nothing.
    empty_text: str = ""
    #: The root this row's items OPEN ON. A catalog that leaves that root out draws no
    #: such row: a list of things that cannot be opened is not a list worth unfolding.
    opens_on: str = ""


@dataclass(frozen=True)
class PageView:
    """A page the head opens IN PLACE of its page's own, and backs out of (2026-11-18).

    The operator's mockup of the Network page: beside the search, a Messages button and a
    Notifications button, "each of those two are like pages that can be backed out of". A
    view is a member root opened with a selection -- the shape of a menu row that opens a
    place -- so it has an address, a reload keeps it and the bar keeps the page lit. What
    it shows until it holds anything is ``empty_title`` and ``empty_text``.
    """

    view_id: str
    label: str
    icon_id: str
    surface_id: str
    query: tuple[tuple[str, str], ...]
    empty_title: str = ""
    empty_text: str = ""


@dataclass(frozen=True)
class PrimaryPage:
    """One of the pages the activity bar draws.

    The bar draws PAGES, not root surfaces (2026-11-17): Network, Gadgets, Home, Profile
    (four since 2026-12-10; Gadgets and Home were one Instance cell). A root surface is
    still what a route opens and what the catalog resolves; a page is which cell that root
    sits behind. Declared once, here, beside the catalog, so every bar a portal draws --
    the full rail, a Lite rail, a narrow screen's bottom bar -- reads the same pages and
    none of them keeps a list of its own.
    """

    page_id: str
    label: str
    icon_id: str
    #: The root surfaces behind this cell, in the order the page's own switch draws them,
    #: each with the word the switch says for it and the glyph it wears there.
    members: tuple[tuple[str, str, str], ...]
    #: The same roots in the order the page tries to OPEN on. Pressing the cell lands on
    #: the first one the catalog holds, so a set that keeps only one member (Lite keeps
    #: Utilities) still has a landing and no rule of its own.
    landing: tuple[str, ...]
    #: Drawn at the bar's foot rather than in its list.
    foot: bool = False
    #: THE PAGE'S VIEWS: what its head's buttons open in the page's place. A page that
    #: declares views has a head of its OWN: its search and these buttons, and nothing else
    #: -- no tool search, no theme select (the operator: "The theme selection doesn't need to
    #: additionally be here on the network page").
    views: tuple[PageView, ...] = ()
    #: THE VIEWS AS ROWS OF A DROP-DOWN (2026-11-30): the head's three bars open them, beside
    #: what the page itself adds there (the operator: "When the three bars are selected I want
    #: them to show a similar drop-down pop-up ... 'sign in', 'messages', 'notifications', add
    #: book marks"), so the head is the page's address bar and nothing else.
    views_in_menu: bool = False


#: THE SIDE BAR (2026-12-10). The operator's mock-up: a drawer from the left, headed
#: "MiCyte", holding what is pinned, then Theme, Ports, Extensions, Tools and Applications,
#: each a row that unfolds, then the rest under "Show more", and at its foot the settings,
#: the search and the way to add ("Move 'add apps' etc to side bar").
#:
#: IT IS THE SHELL'S, NOT A PAGE'S. From 2026-11-18 a page declared a menu of its own (the
#: Instance page's "MiCyte - Instance": Theme, Ports, Extensions) and a page without one
#: drew no button. The band's first button opens this on every page now, so it is declared
#: once, here, and resolved against a catalog as a page is (`side_bar`).
SIDE_BAR_TITLE = "MiCyte"
#: What a row's list is. THEMES and TOOLS are already on the page (its theme library; what
#: its search holds) and are drawn from there; ITEMS come with the row, from the host.
SIDE_BAR_LIST_THEMES = "themes"
SIDE_BAR_LIST_TOOLS = "tools"
SIDE_BAR_LIST_ITEMS = "items"
SIDE_BAR_LISTS = (SIDE_BAR_LIST_THEMES, SIDE_BAR_LIST_TOOLS, SIDE_BAR_LIST_ITEMS)
SIDE_BAR_ROWS: tuple[SideBarRow, ...] = (
    SideBarRow("theme", "Theme", "theme", SIDE_BAR_LIST_THEMES),
    # Ports and Extensions are two groups of the instance as its root draws it, so each
    # list ends in the row that opens that root with its group open.
    SideBarRow("ports", "Ports", "ports", SIDE_BAR_LIST_ITEMS, UTILITIES_ROOT_SURFACE_ID,
               ((UTILITIES_GROUP_QUERY_KEY, "ports"),), page_label="Open Ports",
               empty_text="Nothing here opens a port yet."),
    SideBarRow("extensions", "Extensions", "extensions", SIDE_BAR_LIST_ITEMS,
               UTILITIES_ROOT_SURFACE_ID, ((UTILITIES_GROUP_QUERY_KEY, "extensions"),),
               page_label="Open Extensions",
               empty_text="No extension is connected here yet."),
    # A tool opens over the documents, and an application on the Gadgets page: a set that
    # holds neither (Lite) draws neither row.
    SideBarRow("tools", "Tools", "tools", SIDE_BAR_LIST_TOOLS,
               empty_text="No tools here yet.", opens_on=SYSTEM_ROOT_SURFACE_ID),
    # What is installed opens from the list; the way to add one is the list's last row and
    # the foot's plus (`SIDE_BAR_ADD`), so this row names no page of its own.
    SideBarRow("applications", "Apps", "applications", SIDE_BAR_LIST_ITEMS,
               empty_text="No applications installed yet.",
               opens_on=GADGETS_ROOT_SURFACE_ID),
)
#: THE FOOT. The gear opens the instance's own page, which is where its ports, extensions
#: and applications are set; the field is the way to the page's search, which opens what
#: stands over the documents; the plus opens where a gadget is found and added. Each is a
#: root a catalog may leave out, and then the foot draws no such control.
SIDE_BAR_SETTINGS: tuple[str, str] = (UTILITIES_ROOT_SURFACE_ID, "Instance settings")
SIDE_BAR_SEARCH: tuple[str, str] = (SYSTEM_ROOT_SURFACE_ID, "Search")
SIDE_BAR_ADD: tuple[str, str] = (UTILITIES_MARKETPLACE_SURFACE_ID, "Add applications")
#: THE WORDS OF ITS OWN FURNITURE, said here with the rest so no renderer spells one: what
#: stands over the pinned gadgets, what a reader who cannot see the empty place under it is
#: told, and what unfolds the pages no row reaches.
SIDE_BAR_PINNED = "Pinned"
SIDE_BAR_PINNED_EMPTY = "Nothing is pinned."
SIDE_BAR_MORE = "Show more"

PRIMARY_PAGES: tuple[PrimaryPage, ...] = (
    PrimaryPage(
        page_id="network",
        label="Network",
        icon_id="network",
        members=((NETWORK_ROOT_SURFACE_ID, "Network", "network"),),
        landing=(NETWORK_ROOT_SURFACE_ID,),
        # The operator's mockup (2026-11-18): the search "off the 'tabs page'", and "next to
        # it are messages and notification". What each will hold is the program's P5 (the
        # contract inbox; a newer version of a resource a contract names); until then each
        # says what arrives there.
        views=(
            PageView("messages", "Messages", "messages", NETWORK_ROOT_SURFACE_ID,
                     ((NETWORK_VIEW_QUERY_KEY, NETWORK_VIEW_MESSAGES),),
                     empty_title="No messages yet",
                     empty_text="Messages from the instances you hold contracts with "
                                "will arrive here."),
            PageView("notifications", "Notifications", "notifications", NETWORK_ROOT_SURFACE_ID,
                     ((NETWORK_VIEW_QUERY_KEY, NETWORK_VIEW_NOTIFICATIONS),),
                     empty_title="No notifications yet",
                     empty_text="When a resource you hold under a contract has a newer "
                                "version, you will be told here."),
        ),
        views_in_menu=True,
    ),
    # GADGETS AND HOME (2026-12-10). The operator's pictures draw four cells: Network,
    # Gadgets, Home, Profile. The one Instance cell of 2026-11-17 held the documents, the
    # gallery and the instance's own page behind a switch and a menu; the gallery is a page
    # of its own now, and Home is the instance: its Graph (the instance's root, which draws
    # what the instance holds) and its Docs.
    PrimaryPage(
        page_id="gadgets",
        label="Apps",
        icon_id="gallery",
        members=((GADGETS_ROOT_SURFACE_ID, "Apps", "gallery"),),
        landing=(GADGETS_ROOT_SURFACE_ID,),
    ),
    PrimaryPage(
        page_id="home",
        label="Home",
        icon_id="home",
        members=(
            (UTILITIES_ROOT_SURFACE_ID, "Graph", "graph"),
            (SYSTEM_ROOT_SURFACE_ID, "Docs", "sandbox"),
        ),
        # The Graph first, as the picture opens. A set that keeps only one of the two (Lite
        # keeps the instance's root) still lands, and draws no switch.
        landing=(UTILITIES_ROOT_SURFACE_ID, SYSTEM_ROOT_SURFACE_ID),
    ),
    PrimaryPage(
        page_id="profile",
        label="Profile",
        icon_id="profile_interface",
        members=((PROFILE_ROOT_SURFACE_ID, "Profile", "profile_interface"),),
        landing=(PROFILE_ROOT_SURFACE_ID,),
        foot=True,
        # The operator's mock-up (2026-11-30): no search at the top ("I shifted it upward"),
        # and the tabs, the session block and the account rows become pages the profile
        # opens in its place and backs out of. The monogram in the head opens Accounts; the
        # "Account settings" row and Edit profile open the other two. In the three bars'
        # drop-down too, so each is one press from anywhere on the page.
        views=(
            PageView("accounts", "Accounts", "profile_interface", PROFILE_ROOT_SURFACE_ID,
                     ((PROFILE_VIEW_QUERY_KEY, PROFILE_VIEW_ACCOUNTS),)),
            PageView("settings", "Account settings", "kind_settings", PROFILE_ROOT_SURFACE_ID,
                     ((PROFILE_VIEW_QUERY_KEY, PROFILE_VIEW_SETTINGS),)),
            PageView("edit", "Edit profile", "kind_note", PROFILE_ROOT_SURFACE_ID,
                     ((PROFILE_VIEW_QUERY_KEY, PROFILE_VIEW_EDIT),)),
        ),
        views_in_menu=True,
    ),
)


@dataclass(frozen=True)
class PrimaryPageSegment:
    """One member of a page as a catalog holds it: the root, its word, glyph and route."""

    surface_id: str
    label: str
    icon_id: str
    route: str


@dataclass(frozen=True)
class ResolvedSideBarRow:
    """A side bar row as ONE catalog holds it: the declaration's, with its page's route
    (``""`` for a row with no page, and for one whose root the catalog leaves out)."""

    row_id: str
    label: str
    icon_id: str
    list_kind: str
    surface_id: str
    route: str
    query: tuple[tuple[str, str], ...]
    page_label: str
    empty_text: str
    #: Whether the row's items are things that OPEN (an application, a tool) rather than
    #: things that are read (a port): a door drops an item of the first kind it cannot
    #: open, and keeps the word of one of the second.
    opens: bool


@dataclass(frozen=True)
class ResolvedSideBar:
    """The side bar as ONE catalog holds it. ``settings`` and ``add`` are ``(label,
    route)``, or ``None`` when the catalog does not hold that root; ``search`` is the
    field's word, or ``""`` when the catalog holds nothing a search would open."""

    title: str
    rows: tuple[ResolvedSideBarRow, ...]
    settings: tuple[str, str] | None
    add: tuple[str, str] | None
    search: str
    pinned_label: str
    pinned_empty: str
    more_label: str


@dataclass(frozen=True)
class ResolvedPageView:
    """A view as ONE catalog holds it: the declaration's, with its root's route."""

    view_id: str
    label: str
    icon_id: str
    surface_id: str
    route: str
    query: tuple[tuple[str, str], ...]
    empty_title: str
    empty_text: str


@dataclass(frozen=True)
class ResolvedPrimaryPage:
    """A page as ONE catalog holds it: the members present, and where the cell lands.

    ``members`` is every member root the catalog holds: what makes the page exist, what the
    cell can land on, what lights it, and what the page's SWITCH draws when there are two
    or more. Lite's Home is the instance's root alone: one member, and no switch.

    Until 2026-12-10 a page also carried ``segments``, its members less the ones a menu row
    opened (the instance's root was reached through the menu and stood off the switch).
    Home's Graph IS that root, so the two lists are one.
    """

    page_id: str
    label: str
    icon_id: str
    foot: bool
    members: tuple[PrimaryPageSegment, ...]
    landing: PrimaryPageSegment
    views: tuple[ResolvedPageView, ...] = ()
    views_in_menu: bool = False


# Phase 12a: PortalToolRegistryEntry now lives canonically in shell.py only.
# Top-level import would create a cycle (shell.py imports this module at
# module load), so the functions below resolve the class lazily.


def build_portal_surface_catalog(
    *, network_enabled: bool = True, surface_set: str = SURFACE_SET_FULL,
) -> tuple[PortalSurfaceCatalogEntry, ...]:
    """Every surface this portal serves, roots first.

    ``surface_set`` narrows the catalog to a declared set (`SURFACE_SETS`): LITE keeps
    `LITE_SURFACE_IDS` and lands on `LITE_LANDING_SURFACE_ID`. Narrowed HERE, where the
    activity bar and the resolver both read, so a surface Lite leaves out is neither drawn
    nor resolvable -- hiding it in one and not the other would leave a door. An unknown
    set is refused rather than read as FULL: a typo must not widen what an account sees.
    """
    if surface_set not in SURFACE_SETS:
        raise ValueError(f"unknown surface set {surface_set!r}; expected one of {SURFACE_SETS}")
    full = _full_surface_catalog(network_enabled=network_enabled)
    if surface_set == SURFACE_SET_FULL:
        return full
    return tuple(
        replace(entry, default_surface=entry.surface_id == LITE_LANDING_SURFACE_ID)
        for entry in full
        if entry.surface_id in LITE_SURFACE_IDS
    )


def _full_surface_catalog(*, network_enabled: bool) -> tuple[PortalSurfaceCatalogEntry, ...]:
    # `network_enabled` gates the NETWORK root surface. DEFAULT True — zero
    # behaviour change. When an instance sets it False the NETWORK entry is
    # ABSENT from the catalog entirely, so it never paints in the activity bar
    # (the activity builder iterates this catalog) and never resolves as a
    # launchable surface. The flag is threaded from the instance config
    # (V2PortalHostConfig.network_enabled, read from private/config.json).
    #
    # The Network page IS the browser (convention section 4a): a browser of
    # msn_id nodes, with a P2P messaging centre beside it (4b). The pre-existing
    # root entry keeps its id and route so bookmarks and the activity bar are
    # undisturbed, but it is labelled for what it actually presents — a
    # contract/event LOG — rather than continuing to claim the page's name.
    network_root_entry: tuple[PortalSurfaceCatalogEntry, ...] = (
        (
            PortalSurfaceCatalogEntry(
                surface_id=NETWORK_ROOT_SURFACE_ID,
                label="Network",
                route=NETWORK_ROOT_ROUTE,
                root_surface_id=NETWORK_ROOT_SURFACE_ID,
                surface_kind="network_root",
                page_owner="network",
            ),
        )
        if network_enabled
        else ()
    )
    # The Network page's two tabs (convention section 4): a browser of msn_id
    # nodes, and the inter-instance messaging centre. They are SUB-surfaces, so
    # they sit with the other sub-surfaces below rather than among the three
    # roots — the catalog's shape is "roots first, then everything else", and the
    # activity bar depends on it.
    #
    # Gated by the same flag as the root: the network module is optional, and a
    # sub-surface that survived the flag would be a side door into a module the
    # instance turned off.
    network_tab_entries: tuple[PortalSurfaceCatalogEntry, ...] = (
        (
            # "Browser" is no longer a TAB (operator, 2026-08-17): the Network page is
            # the map, and this is where its GEAR leads. The surface, route and payload
            # are unchanged — the tab went, the capability did not — and the label now
            # says what the page is rather than what the map already does.
            PortalSurfaceCatalogEntry(
                surface_id=NETWORK_BROWSER_SURFACE_ID,
                label="Network settings",
                route=NETWORK_BROWSER_ROUTE,
                root_surface_id=NETWORK_ROOT_SURFACE_ID,
                surface_kind="network_browser",
                page_owner="network",
            ),
            PortalSurfaceCatalogEntry(
                surface_id=NETWORK_P2P_SURFACE_ID,
                label="P2P",
                route=NETWORK_P2P_ROUTE,
                root_surface_id=NETWORK_ROOT_SURFACE_ID,
                surface_kind="network_p2p",
                page_owner="network",
            ),
            # The map's other two destinations. INBOX carries what P2P and the System
            # Log tab held: contracts down the left, each one's history on the right.
            # PROFILE is this instance's own node, in the same card the map draws for
            # anyone else's.
            PortalSurfaceCatalogEntry(
                surface_id=NETWORK_INBOX_SURFACE_ID,
                label="Inbox",
                route=NETWORK_INBOX_ROUTE,
                root_surface_id=NETWORK_ROOT_SURFACE_ID,
                surface_kind="network_inbox",
                page_owner="network",
            ),
            PortalSurfaceCatalogEntry(
                surface_id=NETWORK_PROFILE_SURFACE_ID,
                label="This instance",
                route=NETWORK_PROFILE_ROUTE,
                root_surface_id=NETWORK_ROOT_SURFACE_ID,
                surface_kind="network_profile",
                page_owner="network",
            ),
        )
        if network_enabled
        else ()
    )
    return (
        PortalSurfaceCatalogEntry(
            surface_id=SYSTEM_ROOT_SURFACE_ID,
            label="Compendium",
            route=SYSTEM_ROOT_ROUTE,
            root_surface_id=SYSTEM_ROOT_SURFACE_ID,
            surface_kind="system_workspace",
            page_owner="system",
            default_surface=True,
        ),
        *network_root_entry,
        # The two roots the 2026-08-21 shell reorganization added. GADGETS is the
        # launcher page the rail's per-app / per-instrument items moved to; PROFILE is
        # the identity surface anchored at the foot of the rail. Roots, deliberately:
        # the operator's depiction names the activity bar's five entries as the
        # portal's top-level axes, superseding the 2026-06-05 three-root pin.
        PortalSurfaceCatalogEntry(
            surface_id=GADGETS_ROOT_SURFACE_ID,
            label="Apps",
            route=GADGETS_ROOT_ROUTE,
            root_surface_id=GADGETS_ROOT_SURFACE_ID,
            surface_kind="gadgets_root",
            page_owner="gadgets",
        ),
        PortalSurfaceCatalogEntry(
            surface_id=PROFILE_ROOT_SURFACE_ID,
            label="Profile",
            route=PROFILE_ROOT_ROUTE,
            root_surface_id=PROFILE_ROOT_SURFACE_ID,
            surface_kind="profile_root",
            page_owner="profile",
        ),
        PortalSurfaceCatalogEntry(
            surface_id=UTILITIES_ROOT_SURFACE_ID,
            label="Utilities",
            route=UTILITIES_ROOT_ROUTE,
            root_surface_id=UTILITIES_ROOT_SURFACE_ID,
            surface_kind="utilities_root",
            page_owner="utilities",
        ),
        PortalSurfaceCatalogEntry(
            surface_id=UTILITIES_TOOL_EXPOSURE_SURFACE_ID,
            label="Tool Exposure",
            route=UTILITIES_TOOL_EXPOSURE_ROUTE,
            root_surface_id=UTILITIES_ROOT_SURFACE_ID,
            surface_kind="utilities_tool_exposure",
            page_owner="utilities",
        ),
        # Phase 14b: four dedicated Utilities surfaces. The legacy
        # tool-exposure entry above remains registered for one transition
        # cycle so
        # external bookmarks resolve via a 302 redirect at the HTTP layer.
        PortalSurfaceCatalogEntry(
            surface_id=UTILITIES_EXTENSIONS_SURFACE_ID,
            label="Extensions",
            route=UTILITIES_EXTENSIONS_ROUTE,
            root_surface_id=UTILITIES_ROOT_SURFACE_ID,
            surface_kind="utilities_extensions",
            page_owner="utilities",
        ),
        PortalSurfaceCatalogEntry(
            surface_id=UTILITIES_GRANTEE_PROFILE_SURFACE_ID,
            label="Grantee Profile",
            route=UTILITIES_GRANTEE_PROFILE_ROUTE,
            root_surface_id=UTILITIES_ROOT_SURFACE_ID,
            surface_kind="utilities_grantee_profile",
            page_owner="utilities",
        ),
        PortalSurfaceCatalogEntry(
            surface_id=UTILITIES_TOOLS_SURFACE_ID,
            label="Tool visibility",
            route=UTILITIES_TOOLS_ROUTE,
            root_surface_id=UTILITIES_ROOT_SURFACE_ID,
            surface_kind="utilities_tools",
            page_owner="utilities",
        ),
        PortalSurfaceCatalogEntry(
            surface_id=UTILITIES_PERIPHERALS_SURFACE_ID,
            label="Service status",
            route=UTILITIES_PERIPHERALS_ROUTE,
            root_surface_id=UTILITIES_ROOT_SURFACE_ID,
            surface_kind="utilities_peripherals",
            page_owner="utilities",
        ),
        # What this instance HOLDS on behalf of an alias: service keys, the AWS
        # identities behind the FND service module, and whether a payment instrument
        # is on file. A VIEW, never a write path -- minting and rotation keep their
        # own operator-gated routes.
        PortalSurfaceCatalogEntry(
            surface_id=UTILITIES_WALLET_SURFACE_ID,
            label="Key pass wallet",
            route=UTILITIES_WALLET_ROUTE,
            root_surface_id=UTILITIES_ROOT_SURFACE_ID,
            surface_kind="utilities_wallet",
            page_owner="utilities",
        ),
        # The seams this instance has FILLED. Beside Tools rather than under it: a
        # tool is offered to a person and a binding is not offered to anyone -- it
        # acts for a farm it names, so what an operator needs to see is not whether
        # it is exposed but whether it is PERMITTED.
        PortalSurfaceCatalogEntry(
            surface_id=UTILITIES_PORTS_SURFACE_ID,
            label="Ports",
            route=UTILITIES_PORTS_ROUTE,
            root_surface_id=UTILITIES_ROOT_SURFACE_ID,
            surface_kind="utilities_ports",
            page_owner="utilities",
        ),
        *network_tab_entries,
        # The HOLDINGS the Utilities page manages (convention section 3).
        # Tools/Peripherals above are POSTURE views; these are a manager for what
        # the instance holds. "Published" is the operator's Resource Management
        # tab — the enforced publication surface, and the only publish path.
        # Apps replaced the Tool Libraries / View Packages / Datum Packages stub
        # shelves (TASK-2026-08-14-002 Phase 1): a package already bundles tools,
        # provisioning and declared writes, so it is the one holding that existed.
        PortalSurfaceCatalogEntry(
            surface_id=UTILITIES_APPS_SURFACE_ID,
            label="Install and update",
            route=UTILITIES_APPS_ROUTE,
            root_surface_id=UTILITIES_ROOT_SURFACE_ID,
            surface_kind="utilities_apps",
            page_owner="utilities",
        ),
        PortalSurfaceCatalogEntry(
            surface_id=UTILITIES_CONTRACTS_SURFACE_ID,
            label="Contracts",
            route=UTILITIES_CONTRACTS_ROUTE,
            root_surface_id=UTILITIES_ROOT_SURFACE_ID,
            surface_kind="utilities_contracts",
            page_owner="utilities",
        ),
        PortalSurfaceCatalogEntry(
            surface_id=UTILITIES_PUBLISHED_SURFACE_ID,
            label="Publishing",
            route=UTILITIES_PUBLISHED_ROUTE,
            root_surface_id=UTILITIES_ROOT_SURFACE_ID,
            surface_kind="utilities_published",
            page_owner="utilities",
        ),
        # The marketplace, as a TAB. It was the Utilities ROOT from the 2026-10-18 brief
        # until the operator superseded that on 2026-10-24 — "the market place should not
        # be the landing tab of the utilities page" — so the root now draws what this
        # instance HOLDS and shopping is one of the places you go from it.
        PortalSurfaceCatalogEntry(
            surface_id=UTILITIES_MARKETPLACE_SURFACE_ID,
            label="Marketplace",
            route=UTILITIES_MARKETPLACE_ROUTE,
            root_surface_id=UTILITIES_ROOT_SURFACE_ID,
            surface_kind="utilities_marketplace",
            page_owner="utilities",
        ),
        PortalSurfaceCatalogEntry(
            surface_id=WORKBENCH_UI_TOOL_SURFACE_ID,
            label="Workbench UI",
            route=WORKBENCH_UI_TOOL_ROUTE,
            root_surface_id=SYSTEM_ROOT_SURFACE_ID,
            surface_kind="tool_surface",
            page_owner="system",
            tool_id="workbench_ui",
        ),
    )


def build_portal_tool_registry_entries() -> tuple[PortalToolRegistryEntry, ...]:
    from .shell import PortalToolRegistryEntry  # lazy to break import cycle
    return (
        PortalToolRegistryEntry(
            tool_id="workbench_ui",
            label="Workbench UI",
            surface_id=WORKBENCH_UI_TOOL_SURFACE_ID,
            entrypoint_id=WORKBENCH_UI_TOOL_ENTRYPOINT_ID,
            route=WORKBENCH_UI_TOOL_ROUTE,
            read_write_posture="read-only",
            required_capabilities=("datum_recognition",),
            default_workbench_visible=True,
            # Workbench UI is the universal datum grid; appears in the palette
            # for both sandbox-source and system-anthology documents.
            applies_to_source_kind=("sandbox_source", "system_anthology"),
            summary="Read-only SQL datum grid with additive directive-overlay inspection.",
        ),
        # portal-tool-overlay-restructure: the 7 operator-facing legacy operator
        # extension tools (ext_aws_email / ext_analytics / ext_newsletter /
        # ext_paypal / ext_connect / ext_grantee_profile / ext_resources) were
        # dissolved. Their public /__fnd/* ingest + admin routes and the
        # _build_* payload builders they used remain; only the portal-shell
        # extension surface + renderers were removed.
    )


def resolve_portal_surface(
    surface_id: object, *, network_enabled: bool = True, surface_set: str = SURFACE_SET_FULL,
) -> PortalSurfaceCatalogEntry | None:
    """The catalog entry for ``surface_id``, as this instance's catalog holds it.

    ``network_enabled`` must be threaded from the instance's config. It defaults to
    True to match ``build_portal_surface_catalog``, but the default is the one thing
    a caller resolving a REQUEST must not take: leaving it out builds the catalog
    the flag was set to prevent, so ``network.root`` resolves — launchable and
    allowed — on an instance that turned the network module off. The catalog builder
    gates the surface and the entries above say a sub-surface that survived the flag
    would be a side door; a resolver that rebuilds the catalog with the flag on is
    that same side door, reached from the other end.
    """
    normalized_surface_id = as_text(surface_id)
    for entry in build_portal_surface_catalog(
        network_enabled=network_enabled, surface_set=surface_set
    ):
        if entry.surface_id == normalized_surface_id:
            return entry
    return None


def resolve_portal_tool_registry_entry(tool_id: object = "", *, surface_id: object = "") -> PortalToolRegistryEntry | None:
    normalized_tool_id = as_text(tool_id)
    normalized_surface_id = as_text(surface_id)
    for entry in build_portal_tool_registry_entries():
        if normalized_tool_id and entry.tool_id == normalized_tool_id:
            return entry
        if normalized_surface_id and entry.surface_id == normalized_surface_id:
            return entry
    return None


def canonical_route_for_surface(surface_id: object) -> str:
    entry = resolve_portal_surface(surface_id)
    return entry.route if entry is not None else SYSTEM_ROOT_ROUTE


def surface_root_id(surface_id: object) -> str:
    entry = resolve_portal_surface(surface_id)
    return entry.root_surface_id if entry is not None else SYSTEM_ROOT_SURFACE_ID


def primary_pages(
    *, network_enabled: bool = True, surface_set: str = SURFACE_SET_FULL,
) -> tuple[ResolvedPrimaryPage, ...]:
    """The pages a bar draws for this catalog, in declared order.

    Resolved against the SAME catalog the resolver reads (`build_portal_surface_catalog`),
    so a member the catalog leaves out is not offered and a page with no member left is
    not drawn: Network goes with ``network_enabled=False``, Lite draws no Gadgets page, and
    Lite's Home is the instance's root alone. Hiding a cell here and not in the catalog, or
    the reverse, would be a door.
    """
    catalog = {
        entry.surface_id: entry
        for entry in build_portal_surface_catalog(
            network_enabled=network_enabled, surface_set=surface_set)
    }
    resolved = []
    for page in PRIMARY_PAGES:
        members = tuple(
            PrimaryPageSegment(surface_id, label, icon_id, catalog[surface_id].route)
            for surface_id, label, icon_id in page.members
            if surface_id in catalog
        )
        if not members:
            continue
        # A view whose root the catalog leaves out is not offered, for the reason a member
        # is not: it would otherwise be a door to a surface the set does not hold.
        views = tuple(
            ResolvedPageView(
                view_id=view.view_id, label=view.label, icon_id=view.icon_id,
                surface_id=view.surface_id, route=catalog[view.surface_id].route,
                query=view.query, empty_title=view.empty_title, empty_text=view.empty_text)
            for view in page.views
            if view.surface_id in catalog
        )
        by_id = {member.surface_id: member for member in members}
        landing = next((by_id[sid] for sid in page.landing if sid in by_id), members[0])
        resolved.append(ResolvedPrimaryPage(
            page_id=page.page_id, label=page.label, icon_id=page.icon_id, foot=page.foot,
            members=members,
            landing=landing,
            views=views, views_in_menu=page.views_in_menu and bool(views)))
    return tuple(resolved)


def side_bar(
    *, network_enabled: bool = True, surface_set: str = SURFACE_SET_FULL,
) -> ResolvedSideBar:
    """The side bar this catalog draws: the declared rows it can use, and the foot it can
    reach.

    Resolved against the SAME catalog the pages are (`primary_pages`). A row whose items
    open on a root the catalog leaves out is not drawn (``opens_on``); a row whose own
    PAGE is left out keeps its list and ends without the row that opens the page (its
    route is ``""``); and a button of the foot goes with its root. Lite holds the
    instance's root and neither gallery, documents nor marketplace: Theme, Ports and
    Extensions, the gear, and neither field nor plus.
    """
    catalog = {
        entry.surface_id: entry
        for entry in build_portal_surface_catalog(
            network_enabled=network_enabled, surface_set=surface_set)
    }

    def foot(declared: tuple[str, str]) -> tuple[str, str] | None:
        surface_id, label = declared
        return (label, catalog[surface_id].route) if surface_id in catalog else None

    return ResolvedSideBar(
        title=SIDE_BAR_TITLE,
        rows=tuple(
            ResolvedSideBarRow(
                row_id=row.row_id, label=row.label, icon_id=row.icon_id,
                list_kind=row.list_kind, surface_id=row.surface_id,
                route=catalog[row.surface_id].route if row.surface_id in catalog else "",
                query=row.query, page_label=row.page_label, empty_text=row.empty_text,
                opens=bool(row.opens_on))
            for row in SIDE_BAR_ROWS
            if not row.opens_on or row.opens_on in catalog
        ),
        settings=foot(SIDE_BAR_SETTINGS),
        add=foot(SIDE_BAR_ADD),
        search=SIDE_BAR_SEARCH[1] if SIDE_BAR_SEARCH[0] in catalog else "",
        pinned_label=SIDE_BAR_PINNED,
        pinned_empty=SIDE_BAR_PINNED_EMPTY,
        more_label=SIDE_BAR_MORE,
    )


def primary_page_id_for_surface(surface_id: object) -> str:
    """Which page a surface is on: the one whose members hold the surface's ROOT.

    The root, not the surface id: a page under the instance's root is on Home, and a rule
    that compared surface ids would light no cell for it.

    BY ITS ROOT ALONE, and one address needs more: `primary_page_id_for_address`.
    """
    root = surface_root_id(surface_id)
    for page in PRIMARY_PAGES:
        if any(member == root for member, *_ in page.members):
            return page.page_id
    return ""


def primary_page_id_for_address(surface_id: object, *, gadget_open: bool = False) -> str:
    """Which page an ADDRESS is on: its surface's page, unless it opens a gadget.

    A gadget opens as a QUERY on the documents' root, so by its root an open app is on the
    page that holds the documents. A reader who pressed a tile in the gallery would then be
    told they had left it for Home. What is open is a gadget, so the page is the one that
    holds the gallery, and pressing its cell is the way back to it. The host says whether
    the address opens one (it knows which queries do); which page holds the gallery is the
    declaration's.
    """
    if gadget_open and surface_root_id(surface_id) == SYSTEM_ROOT_SURFACE_ID:
        for page in PRIMARY_PAGES:
            if any(member == GADGETS_ROOT_SURFACE_ID for member, *_ in page.members):
                return page.page_id
    return primary_page_id_for_surface(surface_id)


def is_tool_surface(surface_id: object) -> bool:
    return as_text(surface_id) in TOOL_SURFACE_IDS


def requires_shell_state_machine(surface_id: object) -> bool:
    return as_text(surface_id) in REDUCER_OWNED_SURFACE_IDS
