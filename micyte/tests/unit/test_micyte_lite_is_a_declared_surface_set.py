"""MiCyte Lite is a surface set the catalog declares, not a set of pages a host hides.

Operator, 2026-11-07: a free account's dashboard is Network, Utilities and Profile, with no
Gadgets and no Compendium. The catalog is what the activity bar draws AND what a request is
resolved against, so narrowing it there is what makes a page Lite leaves out both undrawn and
unreachable. These tests hold that, and that a set nobody declared is refused rather than
read as the full one.
"""

from __future__ import annotations

import unittest

from micyte.state_machine.portal_shell.shell_registry import (
    LITE_LANDING_SURFACE_ID,
    LITE_SURFACE_IDS,
    SURFACE_SET_LITE,
    build_portal_surface_catalog,
    resolve_portal_surface,
)
from micyte.state_machine.portal_shell.shell_schemas import (
    GADGETS_ROOT_SURFACE_ID,
    NETWORK_ROOT_SURFACE_ID,
    PROFILE_ROOT_SURFACE_ID,
    SYSTEM_ROOT_SURFACE_ID,
    UTILITIES_MARKETPLACE_SURFACE_ID,
    UTILITIES_ROOT_SURFACE_ID,
    WORKBENCH_UI_TOOL_SURFACE_ID,
)


class LiteHoldsExactlyThreePages(unittest.TestCase):
    def test_network_utilities_and_profile_and_nothing_else(self) -> None:
        lite = build_portal_surface_catalog(surface_set=SURFACE_SET_LITE)
        self.assertEqual({e.surface_id for e in lite},
                         {NETWORK_ROOT_SURFACE_ID, UTILITIES_ROOT_SURFACE_ID,
                          PROFILE_ROOT_SURFACE_ID})
        self.assertEqual(set(LITE_SURFACE_IDS), {e.surface_id for e in lite})

    def test_it_lands_on_profile(self) -> None:
        lite = build_portal_surface_catalog(surface_set=SURFACE_SET_LITE)
        self.assertEqual([e.surface_id for e in lite if e.default_surface],
                         [LITE_LANDING_SURFACE_ID])
        self.assertEqual(LITE_LANDING_SURFACE_ID, PROFILE_ROOT_SURFACE_ID)

    def test_each_entry_is_the_full_catalogs_own(self) -> None:
        full = {e.surface_id: e for e in build_portal_surface_catalog()}
        for entry in build_portal_surface_catalog(surface_set=SURFACE_SET_LITE):
            self.assertEqual((entry.label, entry.route, entry.surface_kind),
                             (full[entry.surface_id].label, full[entry.surface_id].route,
                              full[entry.surface_id].surface_kind))

    def test_the_network_flag_still_removes_the_map(self) -> None:
        lite = build_portal_surface_catalog(network_enabled=False, surface_set=SURFACE_SET_LITE)
        self.assertNotIn(NETWORK_ROOT_SURFACE_ID, {e.surface_id for e in lite})


class WhatLiteLeavesOutDoesNotResolve(unittest.TestCase):
    def test_no_side_door_by_surface_id(self) -> None:
        for surface_id in (SYSTEM_ROOT_SURFACE_ID, GADGETS_ROOT_SURFACE_ID,
                           UTILITIES_MARKETPLACE_SURFACE_ID, WORKBENCH_UI_TOOL_SURFACE_ID):
            with self.subTest(surface_id=surface_id):
                self.assertIsNone(resolve_portal_surface(surface_id, surface_set=SURFACE_SET_LITE))

    def test_what_lite_holds_resolves(self) -> None:
        for surface_id in LITE_SURFACE_IDS:
            self.assertIsNotNone(resolve_portal_surface(surface_id, surface_set=SURFACE_SET_LITE))


class AnUndeclaredSetIsRefused(unittest.TestCase):
    def test_a_typo_never_widens_to_full(self) -> None:
        with self.assertRaises(ValueError):
            build_portal_surface_catalog(surface_set="lite ")
        with self.assertRaises(ValueError):
            resolve_portal_surface(PROFILE_ROOT_SURFACE_ID, surface_set="LITE")


if __name__ == "__main__":
    unittest.main()
