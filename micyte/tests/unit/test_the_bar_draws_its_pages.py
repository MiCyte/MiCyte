"""The activity bar draws pages, declared once beside the catalog.

Operator, 2026-11-17: "three primary pages access via the activity bar" -- Network,
Instance, Profile. His pictures of 2026-12-10 draw FOUR cells: Network, Gadgets, Home,
Profile. The one Instance cell became two: the gallery is a page of its own, and Home is
the instance -- its Graph (the instance's own root) and its Docs, moved between by the
page's switch.

The five root surfaces all stand: a root is what a route opens and what the catalog
resolves, and a PAGE is which of the bar's cells that root sits behind.

THE SIDE BAR is the shell's, not a page's (the same pictures: a drawer headed "MiCyte"
over what is pinned, then Theme, Ports, Extensions, Tools, Applications, "Show more", and
at its foot a gear, a search field and a plus). From 2026-11-18 a page declared a menu of
its own -- the Instance page's "MiCyte - Instance" over Theme, Ports, Extensions, opened
from the two pages that came out of that cell -- and a page without one drew no button.
It is declared once now (`SIDE_BAR_ROWS` and the three of its foot) and resolved against
a catalog as the pages are (`side_bar()`); its Ports and Extensions rows still name the
instance's root with that group drawn open.

The pages are `shell_registry.PRIMARY_PAGES`, resolved by `primary_pages()` against the
SAME catalog a request is resolved against. These tests hold what a bar relies on: the
four and their order, that every root is behind exactly one cell, that a catalog which
leaves a member out leaves it off the page (and a page with nothing left is not drawn),
that a surface is on the page its ROOT is on, that an open gadget is on the page that
holds the gallery, and that the side bar opens only roots some cell holds and offers
nothing the catalog it was resolved against leaves out.

Every expectation is written out. A test that asked `PRIMARY_PAGES` what to expect would
agree with whatever it said.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path
from unittest import mock

from micyte.state_machine.portal_shell import canonical_query_for_surface_query, shell_registry
from micyte.state_machine.portal_shell.icon_sprite import SYMBOLS
from micyte.state_machine.portal_shell.shell_registry import (
    PRIMARY_PAGES,
    SIDE_BAR_ADD,
    SIDE_BAR_LISTS,
    SIDE_BAR_ROWS,
    SIDE_BAR_SEARCH,
    SIDE_BAR_SETTINGS,
    SURFACE_SET_LITE,
    build_portal_surface_catalog,
    primary_page_id_for_address,
    primary_page_id_for_surface,
    primary_pages,
    side_bar,
    surface_root_id,
)
from micyte.state_machine.portal_shell.shell_schemas import (
    GADGETS_ROOT_SURFACE_ID,
    NETWORK_INBOX_SURFACE_ID,
    NETWORK_ROOT_SURFACE_ID,
    PROFILE_ROOT_SURFACE_ID,
    ROOT_SURFACE_IDS,
    SYSTEM_ROOT_SURFACE_ID,
    UTILITIES_MARKETPLACE_SURFACE_ID,
    UTILITIES_ROOT_SURFACE_ID,
    WORKBENCH_UI_TOOL_SURFACE_ID,
)

#: The script that draws the bar, the band and the side bar.
RENDERER = (Path(__file__).resolve().parents[2]
            / "ui" / "static" / "v2_portal_shell_region_renderers.js")

#: Which cell each root is behind.
PAGE_OF_ROOT = {
    NETWORK_ROOT_SURFACE_ID: "network",
    GADGETS_ROOT_SURFACE_ID: "gadgets",
    UTILITIES_ROOT_SURFACE_ID: "home",
    SYSTEM_ROOT_SURFACE_ID: "home",
    PROFILE_ROOT_SURFACE_ID: "profile",
}


def _by_id(**kwargs):
    return {page.page_id: page for page in primary_pages(**kwargs)}


class TheBarDrawsFourPages(unittest.TestCase):
    def test_network_gadgets_home_profile_in_that_order_profile_at_the_foot(self) -> None:
        self.assertEqual(
            [(page.page_id, page.label, page.foot) for page in primary_pages()],
            [("network", "Network", False), ("gadgets", "Apps", False),
             ("home", "Home", False), ("profile", "Profile", True)])

    def test_home_holds_the_instance_and_its_documents_and_says_graph_and_docs(self) -> None:
        """The switch's words are the page's, not the catalog's: the catalog's labels for
        the two roots stand ("Utilities", "Compendium"), and what Home says for them is
        "Graph" and "Docs". Graph first, as the picture draws the switch."""
        home = _by_id()["home"]
        self.assertEqual(
            [(member.surface_id, member.label, member.route) for member in home.members],
            [(UTILITIES_ROOT_SURFACE_ID, "Graph", "/portal/utilities"),
             (SYSTEM_ROOT_SURFACE_ID, "Docs", "/portal/compendium")])
        labels = {e.surface_id: e.label for e in build_portal_surface_catalog()}
        self.assertEqual(labels[SYSTEM_ROOT_SURFACE_ID], "Compendium")
        self.assertEqual(labels[UTILITIES_ROOT_SURFACE_ID], "Utilities")

    def test_home_opens_on_its_graph(self) -> None:
        home = _by_id()["home"]
        self.assertEqual(home.landing.surface_id, UTILITIES_ROOT_SURFACE_ID)
        self.assertEqual(home.landing.route, "/portal/utilities")

    def test_the_other_three_are_one_root_each(self) -> None:
        pages = _by_id()
        for page_id, root, route in (
            ("network", NETWORK_ROOT_SURFACE_ID, "/portal/network"),
            ("gadgets", GADGETS_ROOT_SURFACE_ID, "/portal/gadgets"),
            ("profile", PROFILE_ROOT_SURFACE_ID, "/portal/profile"),
        ):
            with self.subTest(page=page_id):
                self.assertEqual([m.surface_id for m in pages[page_id].members], [root])
                self.assertEqual(pages[page_id].landing.route, route)

    def test_every_glyph_a_cell_or_a_segment_wears_is_in_the_sprite(self) -> None:
        """A glyph the sprite does not hold draws the generic mark, on the bar, silently."""
        for page in primary_pages():
            with self.subTest(page=page.page_id):
                self.assertIn(page.icon_id, SYMBOLS)
                for member in page.members:
                    self.assertIn(member.icon_id, SYMBOLS)
        rows = side_bar().rows
        for row in rows:
            with self.subTest(row=row.row_id):
                self.assertIn(row.icon_id, SYMBOLS)
        pages = primary_pages()
        self.assertEqual(len({SYMBOLS[page.icon_id] for page in pages}), 4,
                         "two cells of one bar wearing one drawing")
        home = _by_id()["home"]
        self.assertEqual(len({SYMBOLS[member.icon_id] for member in home.members}), 2,
                         "two segments of one switch wearing one drawing")
        self.assertEqual(len({SYMBOLS[row.icon_id] for row in rows}), 5,
                         "two rows of one side bar wearing one drawing")

    def test_every_glyph_the_script_names_itself_is_in_the_sprite(self) -> None:
        """The furniture has no row to declare its glyph: the band's first button, the pin
        over what is pinned, the chevron after a row's word, the three dots of a page's
        own menu, the gear at the side bar's foot. The script names each by id, and an id
        the sprite does not hold draws an empty box where a button was."""
        named = set(re.findall(r'activityIconNode\("([a-z_]+)"', RENDERER.read_text(encoding="utf-8")))
        self.assertLessEqual({"side_bar", "pin", "unfold", "more", "instance_settings"}, named)
        for icon_id in sorted(named):
            with self.subTest(icon=icon_id):
                self.assertIn(icon_id, SYMBOLS)
        # The two buttons of the band are never taken for one another.
        self.assertNotEqual(SYMBOLS["side_bar"], SYMBOLS["more"])

    def test_home_wears_the_house_and_its_documents_keep_their_own_glyph(self) -> None:
        """The picture's third cell is a house ("use Home icon glyph"). Four distinct
        drawings is not that: Home in the documents' glyph passes it, and reads as the
        Instance cell it replaced. The documents' glyph is the switch's Docs now, so the
        cell and that segment may not wear one drawing either."""
        home = _by_id()["home"]
        self.assertEqual(home.icon_id, "home")
        self.assertNotIn(SYMBOLS[home.icon_id], {SYMBOLS[member.icon_id] for member in home.members})


class EveryRootIsBehindExactlyOneCell(unittest.TestCase):
    def test_the_five_roots_and_nothing_else(self) -> None:
        behind = [surface_id for page in PRIMARY_PAGES for surface_id, _, _ in page.members]
        self.assertEqual(sorted(behind), sorted(ROOT_SURFACE_IDS))
        self.assertEqual(len(behind), len(set(behind)), "a root behind two cells")

    def test_each_root_is_behind_the_cell_it_was_put_behind(self) -> None:
        for page in PRIMARY_PAGES:
            for surface_id, _, _ in page.members:
                with self.subTest(root=surface_id):
                    self.assertEqual(page.page_id, PAGE_OF_ROOT[surface_id])

    def test_a_page_lands_only_on_a_root_of_its_own(self) -> None:
        """`landing` is an ORDER over the members, so every member is a possible landing
        (a set that keeps one member lands there) and nothing else is."""
        for page in PRIMARY_PAGES:
            with self.subTest(page=page.page_id):
                self.assertEqual(sorted(page.landing),
                                 sorted(surface_id for surface_id, _, _ in page.members))


class ASurfaceIsOnThePageItsRootIsOn(unittest.TestCase):
    def test_every_surface_the_catalog_holds(self) -> None:
        for entry in build_portal_surface_catalog():
            with self.subTest(surface=entry.surface_id):
                self.assertEqual(primary_page_id_for_surface(entry.surface_id),
                                 PAGE_OF_ROOT[surface_root_id(entry.surface_id)])

    def test_a_page_under_a_root_is_on_that_roots_page(self) -> None:
        """The cases a rule that compared surface ids would get wrong: none of these is
        a member of any page, and each is on one."""
        for surface_id, page_id in (
            (UTILITIES_MARKETPLACE_SURFACE_ID, "home"),
            (WORKBENCH_UI_TOOL_SURFACE_ID, "home"),
            (NETWORK_INBOX_SURFACE_ID, "network"),
        ):
            with self.subTest(surface=surface_id):
                self.assertNotIn(surface_id, PAGE_OF_ROOT)
                self.assertEqual(primary_page_id_for_surface(surface_id), page_id)

    def test_an_id_nothing_holds_is_where_the_resolver_would_send_it(self) -> None:
        """An unknown surface resolves to the default root, the Compendium, so the lit
        cell is that root's. Lighting nothing would be a bar that says "nowhere" over a
        page that is drawn."""
        for surface_id in ("system.no_such_surface", "", None):
            with self.subTest(surface=surface_id):
                self.assertEqual(primary_page_id_for_surface(surface_id), "home")


class AnOpenGadgetIsOnThePageThatHoldsTheGallery(unittest.TestCase):
    """A gadget opens as a query on the documents' root. By its root that is Home; what is
    open is a gadget, and the cell that says so is the one the reader pressed to find it."""

    def test_on_the_documents_root_an_open_gadget_is_on_gadgets(self) -> None:
        self.assertEqual(primary_page_id_for_surface(SYSTEM_ROOT_SURFACE_ID), "home")
        self.assertEqual(
            primary_page_id_for_address(SYSTEM_ROOT_SURFACE_ID, gadget_open=True), "gadgets")
        # By ROOT, as every page rule is: a surface under the documents' root, and an id
        # the resolver sends to that root, follow it.
        self.assertEqual(
            primary_page_id_for_address(WORKBENCH_UI_TOOL_SURFACE_ID, gadget_open=True), "gadgets")
        self.assertEqual(primary_page_id_for_address("", gadget_open=True), "gadgets")

    def test_with_no_gadget_open_an_address_is_where_its_surface_is(self) -> None:
        for entry in build_portal_surface_catalog():
            with self.subTest(surface=entry.surface_id):
                self.assertEqual(primary_page_id_for_address(entry.surface_id),
                                 primary_page_id_for_surface(entry.surface_id))

    def test_a_gadget_key_on_another_root_moves_nothing(self) -> None:
        """The keys that open a gadget mean it only on the documents' root. A stray
        ``?tool=`` on the Network page does not put the reader on Gadgets."""
        for surface_id, page_id in (
            (NETWORK_ROOT_SURFACE_ID, "network"),
            (UTILITIES_ROOT_SURFACE_ID, "home"),
            (UTILITIES_MARKETPLACE_SURFACE_ID, "home"),
            (GADGETS_ROOT_SURFACE_ID, "gadgets"),
            (PROFILE_ROOT_SURFACE_ID, "profile"),
        ):
            with self.subTest(surface=surface_id):
                self.assertEqual(
                    primary_page_id_for_address(surface_id, gadget_open=True), page_id)


class ACatalogThatLeavesAMemberOutLeavesItOffThePage(unittest.TestCase):
    def test_lite_keeps_three_cells_and_its_home_is_the_instance_alone(self) -> None:
        """Lite holds no gallery and no documents: no Gadgets cell, and Home is the
        instance's root alone. One member, so a bar draws no switch for it."""
        pages = primary_pages(surface_set=SURFACE_SET_LITE)
        self.assertEqual([page.page_id for page in pages], ["network", "home", "profile"])
        home = pages[1]
        self.assertEqual([(member.surface_id, member.label) for member in home.members],
                         [(UTILITIES_ROOT_SURFACE_ID, "Graph")])
        self.assertEqual(home.landing.surface_id, UTILITIES_ROOT_SURFACE_ID)
        self.assertEqual(home.landing.route, "/portal/utilities")
        # Its side bar is what that leaves: no tool opens over documents it does not
        # hold and no application on a gallery it does not hold, so neither row; the gear
        # reaches the instance; there is nothing to search and nowhere to add from.
        bar = side_bar(surface_set=SURFACE_SET_LITE)
        self.assertEqual([row.label for row in bar.rows], ["Theme", "Ports", "Extensions"])
        self.assertEqual(bar.settings, ("Instance settings", "/portal/utilities"))
        self.assertIsNone(bar.add)
        self.assertEqual(bar.search, "")

    def test_the_network_flag_takes_the_whole_cell(self) -> None:
        """A page with no member left is not drawn at all -- an empty cell is a link to
        a route the resolver refuses."""
        self.assertEqual([page.page_id for page in primary_pages(network_enabled=False)],
                         ["gadgets", "home", "profile"])
        self.assertEqual(
            [page.page_id
             for page in primary_pages(network_enabled=False, surface_set=SURFACE_SET_LITE)],
            ["home", "profile"])

    def test_no_member_is_offered_that_the_same_catalog_does_not_hold(self) -> None:
        for kwargs in ({}, {"network_enabled": False}, {"surface_set": SURFACE_SET_LITE},
                       {"network_enabled": False, "surface_set": SURFACE_SET_LITE}):
            routes = {e.surface_id: e.route for e in build_portal_surface_catalog(**kwargs)}
            for page in primary_pages(**kwargs):
                with self.subTest(page=page.page_id, **kwargs):
                    for member in page.members:
                        self.assertEqual(member.route, routes[member.surface_id])
                    self.assertIn(page.landing, page.members)
            bar = side_bar(**kwargs)
            for row in bar.rows:
                with self.subTest(row=row.row_id, **kwargs):
                    if row.surface_id:
                        self.assertEqual(row.route, routes[row.surface_id])
                    else:
                        self.assertEqual(row.route, "")
            for name, button in (("settings", bar.settings), ("add", bar.add)):
                with self.subTest(foot=name, **kwargs):
                    if button is not None:
                        self.assertIn(button[1], routes.values())

    def test_a_set_nobody_declared_is_refused_not_read_as_the_full_one(self) -> None:
        with self.assertRaises(ValueError):
            primary_pages(surface_set="everything")


class TheSideBarIsTheShellsOwn(unittest.TestCase):
    """The picture: a drawer headed "MiCyte" over five rows, each of which unfolds."""

    def test_the_pictures_five_rows_under_its_title(self) -> None:
        bar = side_bar()
        self.assertEqual(bar.title, "MiCyte")
        self.assertEqual(
            [(row.row_id, row.label, row.icon_id, row.list_kind, row.surface_id, row.route,
              row.query, row.page_label, row.opens) for row in bar.rows],
            [("theme", "Theme", "theme", "themes", "", "", (), "", False),
             ("ports", "Ports", "ports", "items", UTILITIES_ROOT_SURFACE_ID,
              "/portal/utilities", (("group", "ports"),), "Open Ports", False),
             ("extensions", "Extensions", "extensions", "items", UTILITIES_ROOT_SURFACE_ID,
              "/portal/utilities", (("group", "extensions"),), "Open Extensions", False),
             ("tools", "Tools", "tools", "tools", "", "", (), "", True),
             ("applications", "Apps", "applications", "items", "", "", (), "", True)])

    def test_its_foot_is_the_gear_the_field_and_the_plus(self) -> None:
        """ "Move 'add apps' etc to side bar": the way to add is at its foot, beside the
        instance's settings and the search."""
        bar = side_bar()
        self.assertEqual(bar.settings, ("Instance settings", "/portal/utilities"))
        self.assertEqual(bar.search, "Search")
        self.assertEqual(bar.add, ("Add applications", "/portal/utilities/marketplace"))

    def test_its_own_words_are_declared_with_it(self) -> None:
        """No renderer spells one: what stands over the pinned gadgets, what is said of
        the empty place under it, and what unfolds the pages no row reaches."""
        bar = side_bar()
        self.assertEqual((bar.pinned_label, bar.pinned_empty, bar.more_label),
                         ("Pinned", "Nothing is pinned.", "Show more"))

    def test_no_page_declares_a_menu_of_its_own(self) -> None:
        """Until 2026-12-10 a page held the rows (Home's, and Gadgets pointing at the same
        tuple so the two could not come apart; Network and Profile held none and drew no
        button). The band's first button opens one side bar from every page now, so there
        is no field on a page for a second list to be written in, and the resolver takes
        no page."""
        for page in (*PRIMARY_PAGES, *primary_pages()):
            with self.subTest(page=page.page_id):
                self.assertFalse(hasattr(page, "menu"))
                self.assertFalse(hasattr(page, "menu_title"))
        with self.assertRaises(TypeError):
            side_bar(page_id="home")  # type: ignore[call-arg]

    def test_a_row_unfolds_one_kind_of_list_and_only_a_hosts_list_has_a_page(self) -> None:
        """Themes and tools are already on the page (its theme library; what its search
        holds), so such a row names nowhere to go. A row whose items the host sends may
        name the page those items are set on, and then it names the word that opens it."""
        self.assertEqual(len({row.row_id for row in SIDE_BAR_ROWS}), len(SIDE_BAR_ROWS))
        for row in SIDE_BAR_ROWS:
            with self.subTest(row=row.row_id):
                self.assertIn(row.list_kind, SIDE_BAR_LISTS)
                self.assertEqual(bool(row.surface_id), bool(row.page_label))
                if not row.surface_id:
                    self.assertEqual(row.query, ())
                if row.list_kind != "items":
                    self.assertEqual((row.surface_id, row.page_label), ("", ""))
        # An unfolded list with nothing in it says so, in the row's own words. (A Theme
        # row with no theme to offer is not drawn at all.)
        for row in SIDE_BAR_ROWS:
            if row.list_kind != "themes":
                with self.subTest(empty=row.row_id):
                    self.assertTrue(row.empty_text.strip())

    def test_the_side_bar_opens_only_a_root_a_cell_holds(self) -> None:
        """A row that opened a root no page holds would open a page with no cell lit.

        Until 2026-12-10 the rule was narrower -- a row opened only a member of its OWN
        page -- and one page declared the menu. The side bar opens from every page: its
        Ports row opens the instance's root, which is Home's, and the lit cell moves to
        Home. What still may not happen is a row, or a button of the foot, that leads off
        the bar."""
        behind = {surface_id for page in PRIMARY_PAGES for surface_id, _, _ in page.members}
        for row in SIDE_BAR_ROWS:
            with self.subTest(row=row.row_id):
                if row.surface_id:
                    self.assertIn(row.surface_id, behind)
                if row.opens_on:
                    self.assertIn(row.opens_on, behind)
        for name, (surface_id, _label) in (("settings", SIDE_BAR_SETTINGS),
                                           ("search", SIDE_BAR_SEARCH), ("add", SIDE_BAR_ADD)):
            with self.subTest(foot=name):
                self.assertIn(surface_root_id(surface_id), behind)

    def test_the_root_the_side_bar_opens_is_homes_and_decides_its_cell(self) -> None:
        home = _by_id()["home"]
        self.assertIn(UTILITIES_ROOT_SURFACE_ID, [m.surface_id for m in home.members])
        # The instance's root, and a page under it, are on Home.
        self.assertEqual(primary_page_id_for_surface(UTILITIES_ROOT_SURFACE_ID), "home")
        self.assertEqual(primary_page_id_for_surface(UTILITIES_MARKETPLACE_SURFACE_ID), "home")

    def test_a_row_whose_page_the_catalog_leaves_out_keeps_its_list_and_loses_the_way_there(self) -> None:
        """No declared set drops the instance's root today, so the catalog is narrowed
        here. Ports and Extensions are still LISTS of this instance's seams, so the rows
        stay; what goes is the route of the page that root was, and the gear that opened
        it. Home is its documents alone."""
        whole = build_portal_surface_catalog()
        narrowed = tuple(e for e in whole if e.surface_id != UTILITIES_ROOT_SURFACE_ID)
        with mock.patch.object(shell_registry, "build_portal_surface_catalog",
                               return_value=narrowed):
            pages = {page.page_id: page for page in primary_pages()}
            bar = side_bar()
        self.assertEqual([(row.row_id, row.route) for row in bar.rows],
                         [("theme", ""), ("ports", ""), ("extensions", ""), ("tools", ""),
                          ("applications", "")])
        self.assertIsNone(bar.settings)
        self.assertEqual([m.label for m in pages["home"].members], ["Docs"])
        self.assertEqual(pages["home"].landing.surface_id, SYSTEM_ROOT_SURFACE_ID)

    def test_a_row_whose_items_have_nowhere_to_open_is_not_drawn(self) -> None:
        """A tool opens over the documents and an application on the gallery. Take either
        root out of the catalog and the row whose items open there goes with it -- a list
        of things that cannot be opened is not a list worth unfolding -- and with the
        documents goes the search that opened them."""
        whole = build_portal_surface_catalog()
        for gone, lost, search in ((SYSTEM_ROOT_SURFACE_ID, "tools", ""),
                                   (GADGETS_ROOT_SURFACE_ID, "applications", "Search")):
            narrowed = tuple(e for e in whole if e.surface_id != gone)
            with self.subTest(gone=gone), mock.patch.object(
                    shell_registry, "build_portal_surface_catalog", return_value=narrowed):
                bar = side_bar()
                self.assertEqual(
                    [row.row_id for row in bar.rows],
                    [row for row in ("theme", "ports", "extensions", "tools", "applications")
                     if row != lost])
                self.assertEqual(bar.search, search)

    def test_the_utilities_root_keeps_which_group_is_open_and_nothing_else(self) -> None:
        """A row's address has to survive the shell's own canonical form, or pressing
        Ports opens the diagram and the address bar then says plain Utilities."""
        for group in ("apps", "ports", "extensions", "sandboxes"):
            with self.subTest(group=group):
                self.assertEqual(
                    canonical_query_for_surface_query(
                        {"group": group, "stray": "1"}, surface_id=UTILITIES_ROOT_SURFACE_ID),
                    {"group": group})
        # A value outside the four is dropped: the address would claim an open group
        # the page does not draw.
        for off in ("wallet", "PORTS", "port", ""):
            with self.subTest(off=off):
                self.assertEqual(
                    canonical_query_for_surface_query(
                        {"group": off}, surface_id=UTILITIES_ROOT_SURFACE_ID), {})
        # A page UNDER the root has no groups to open.
        self.assertNotIn("group", canonical_query_for_surface_query(
            {"group": "ports"}, surface_id=UTILITIES_MARKETPLACE_SURFACE_ID))


if __name__ == "__main__":
    unittest.main()
