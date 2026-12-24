"""A page declares the views it opens in its place: Network's Messages and Notifications,
and Profile's Accounts, Account settings and Edit profile.

Operator, 2026-11-18, with a mockup of the Network page: the search "off the 'tabs page'",
and "next to it are messages and noticfication, each of those two are like pages that can
be backed out of". A view is the page's own root opened with a selection -- the shape of a
menu row that opens a place -- so it has an address, a reload keeps it, and the bar keeps the
page lit. The declaration is `PrimaryPage.views`; the address accepts the vocabulary
`network_root_surface_query.NETWORK_ROOT_VIEWS` states. These tests hold the two together.

Operator, 2026-11-30, of the profile's tabs: they "don't make a lot of sense ... uses pages
that can be backed out of instead", and of its Session block, "Account settings ... on a page
that can be backed out of". So Profile declares three, which its own body opens.

Every expectation is written out.
"""

from __future__ import annotations

import unittest
from unittest import mock

from micyte.core.network_root_surface_query import (
    NETWORK_ROOT_DEFAULT_VIEW,
    NETWORK_ROOT_VIEWS,
    normalize_network_surface_query,
)
from micyte.state_machine.portal_shell import canonical_query_for_surface_query, shell_registry
from micyte.state_machine.portal_shell.icon_sprite import SYMBOLS
from micyte.state_machine.portal_shell.shell_registry import (
    PRIMARY_PAGES,
    SURFACE_SET_LITE,
    primary_page_id_for_surface,
    primary_pages,
)
from micyte.state_machine.portal_shell.shell_schemas import NETWORK_ROOT_SURFACE_ID


def _views(**kwargs) -> dict[str, list[tuple[str, str, str, tuple]]]:
    return {page.page_id: [(v.view_id, v.label, v.route, v.query) for v in page.views]
            for page in primary_pages(**kwargs)}


class TheNetworkPageDeclaresTwoViews(unittest.TestCase):
    def test_messages_then_notifications_and_the_profiles_three(self) -> None:
        self.assertEqual(_views(), {
            "network": [
                ("messages", "Messages", "/portal/network", (("view", "messages"),)),
                ("notifications", "Notifications", "/portal/network",
                 (("view", "notifications"),)),
            ],
            "gadgets": [],
            "home": [],
            "profile": [
                ("accounts", "Accounts", "/portal/profile", (("view", "accounts"),)),
                ("settings", "Account settings", "/portal/profile", (("view", "settings"),)),
                ("edit", "Edit profile", "/portal/profile", (("view", "edit"),)),
            ],
        })

    def test_a_lite_set_keeps_them_and_a_portal_without_the_network_has_none(self) -> None:
        self.assertEqual([v[0] for v in _views(surface_set=SURFACE_SET_LITE)["network"]],
                         ["messages", "notifications"])
        self.assertNotIn("network", _views(network_enabled=False))

    def test_each_says_what_arrives_there_until_it_holds_anything(self) -> None:
        network = next(page for page in PRIMARY_PAGES if page.page_id == "network")
        for view in network.views:
            with self.subTest(view=view.view_id):
                self.assertTrue(view.empty_title.startswith("No "))
                self.assertTrue(view.empty_text.endswith("."))

    def test_each_has_a_glyph_of_its_own(self) -> None:
        network = next(page for page in PRIMARY_PAGES if page.page_id == "network")
        self.assertEqual([SYMBOLS.get(v.icon_id) for v in network.views], ["chats", "bell"])
        # And the way back the head draws for every view.
        self.assertEqual(SYMBOLS.get("back"), "back")
        glyphs = [stem for key, stem in SYMBOLS.items()]
        for stem in ("chats", "bell", "back"):
            self.assertEqual(glyphs.count(stem), 1, f"{stem} is borrowed by another entry")

    def test_a_view_is_on_its_page(self) -> None:
        # A view is its page's root with a selection, so the bar lights the page.
        for page in PRIMARY_PAGES:
            for view in page.views:
                self.assertEqual(primary_page_id_for_surface(view.surface_id), page.page_id)


class TheAddressAcceptsTheDeclaredViews(unittest.TestCase):
    def test_the_vocabulary_is_the_map_and_the_declared_views(self) -> None:
        network = next(page for page in PRIMARY_PAGES if page.page_id == "network")
        declared = {value for view in network.views for key, value in view.query if key == "view"}
        self.assertEqual(NETWORK_ROOT_VIEWS, {NETWORK_ROOT_DEFAULT_VIEW} | declared)
        self.assertEqual(NETWORK_ROOT_DEFAULT_VIEW, "map")

    def test_a_view_survives_the_canonical_address_and_anything_else_is_the_map(self) -> None:
        for asked, kept in (("messages", "messages"), ("notifications", "notifications"),
                            ("map", "map"), ("", "map"), ("system_logs", "map"),
                            ("../profile", "map")):
            with self.subTest(asked=asked):
                query, _ = normalize_network_surface_query({"view": asked} if asked else {})
                self.assertEqual(query["view"], kept)
                canonical = canonical_query_for_surface_query(
                    {"view": asked} if asked else {}, surface_id=NETWORK_ROOT_SURFACE_ID)
                self.assertEqual(canonical["view"], kept)

    def test_a_view_whose_root_the_catalog_lacks_is_not_offered(self) -> None:
        real = shell_registry.build_portal_surface_catalog

        def without_network(**kwargs):
            return tuple(e for e in real(**kwargs) if e.surface_id != NETWORK_ROOT_SURFACE_ID)

        with mock.patch.object(shell_registry, "build_portal_surface_catalog", without_network):
            self.assertNotIn("network", _views())


if __name__ == "__main__":
    unittest.main()
