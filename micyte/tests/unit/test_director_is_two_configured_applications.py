"""Director is TWO applications over one registered tool, and its profiles are cards.

Operator, 2026-10-27: *"Since I am using the director app for both the registrar sandbox
hosting and the Grantee sandbox hosting, the actual app should be considered as two
different application, configured for both sandboxes. The actual switch is done by having
the app name read as 'Director ~ <Sandbox_name>' … Also the handled profiles for each
should be cards and not entries."*

WHAT THESE DEFEND:

* **The tool_id does not move.** Ids are persisted — an install record keys a client's
  configuration by `installed_packages.<tool_id>`, the Compendium address names it, the
  rail pins it. Two applications had to be two CONFIGURATIONS, not two registrations,
  or the app would have silently un-installed wherever it stands.
* **A configuration draws only its own families.** The two readings of "the msn_profile"
  this app spent 2026-10-25 separating are now in different applications; a tab cannot be
  mistaken for its sibling when the sibling is not on the screen.
* **The name carries the configuration**, and the selector offers the other one.
* **The roster is cards**, through the container Enchir's gallery already produced — and
  opening one still sets the same param, so a bookmark into an opened instance survives.
* **Every other declared app is untouched.** `variants` defaults to empty, and an app
  with none must behave exactly as it did.

These read the PUBLISHED declaration, so a host's own additions and names
(`register_app_variant`, `relabel_app_variant` — a combined run imports a host that makes
them) are set aside for this module and put back after it.
`test_a_host_adds_a_configuration_to_a_declared_app` holds what a host may add.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from micyte import channels
from micyte.engine import Engine
from micyte.tools import _declared_hub
from micyte.tools.director import (
    DECLARATION,
    INSTANCE_QUERY,
    INSTANCES_VARIANT,
    REGISTRAR_VARIANT,
    TOOL_ID,
    VARIANTS,
    Director,
)

# A host's additions, its names and its CHANNELS: the app is opened over every channel app
# nobody wrote a configuration for (`over_channels`), so a host's channel left registered
# while its configuration is set aside would be offered here as nobody's.
_SET_ASIDE = [mock.patch.dict(_declared_hub._HOST_VARIANTS, clear=True),
              mock.patch.dict(_declared_hub._RELABELS, clear=True),
              mock.patch.dict(channels.CHANNEL_REGISTRY, clear=True)]


def setUpModule() -> None:
    for patcher in _SET_ASIDE:
        patcher.start()


def tearDownModule() -> None:
    for patcher in reversed(_SET_ASIDE):
        patcher.stop()


def _draw(asked: str = "") -> dict:
    query = {DECLARATION.variant_param: asked} if asked else {}
    return Director().build_panel_payload(
        engine=Engine.open(None), sandbox_id="system", document_id="",
        datum_address="", extra_query=query)


class TheAppIsStillOneRegistration(unittest.TestCase):
    def test_the_tool_id_is_unchanged(self) -> None:
        # The id is persisted. A rename is a migration; a relabel is free.
        self.assertEqual(TOOL_ID, "director")
        self.assertEqual(Director.tool_id, "director")

    def test_both_configurations_come_from_the_one_class(self) -> None:
        for asked in (INSTANCES_VARIANT, REGISTRAR_VARIANT):
            self.assertEqual(_draw(asked)["schema"], DECLARATION.payload_schema)

    def test_composes_names_every_configuration_s_tools(self) -> None:
        # One class, one composition claim — and it must cover what ANY configuration can
        # draw, or the claim under-reports the app the moment the selector moves.
        composed = set(Director.composes)
        self.assertIn("profile_admin_edit", composed)   # registrar only
        self.assertIn("farm_onboarding", composed)      # grantee only
        self.assertIn("entity_profile_table", composed)  # registrar only


class TheNameIsTheSwitch(unittest.TestCase):
    def test_the_title_reads_director_tilde_sandbox(self) -> None:
        self.assertEqual(_draw(REGISTRAR_VARIANT)["title"], "Channel Admin ~ Registrar")
        self.assertEqual(_draw(INSTANCES_VARIANT)["title"], "Channel Admin ~ Instances")

    def test_the_selector_offers_every_configuration_in_order(self) -> None:
        # The published app's own configurations; a host's would follow them, in the order
        # `configurations()` reads (none here, set aside above).
        self.assertEqual(DECLARATION.configurations(), VARIANTS)
        selector = _draw()["app_selector"]
        self.assertEqual([o["value"] for o in selector["options"]],
                         [v.id for v in DECLARATION.configurations()])
        self.assertEqual([o["label"] for o in selector["options"]],
                         [f"Channel Admin ~ {v.name}" for v in VARIANTS])

    def test_the_selector_names_the_param_it_sets(self) -> None:
        selector = _draw()["app_selector"]
        self.assertEqual(selector["param"], DECLARATION.variant_param)
        self.assertEqual(selector["param"], "director_app")

    def test_the_first_configuration_is_the_default(self) -> None:
        self.assertEqual(_draw()["app_selector"]["current"], VARIANTS[0].id)

    def test_an_unknown_name_opens_the_default_rather_than_refusing(self) -> None:
        # The param comes from a URL a person can edit. A stale bookmark should open the
        # app, not a refusal.
        self.assertEqual(_draw("no-such-configuration")["title"],
                         f"Channel Admin ~ {VARIANTS[0].name}")


class EachConfigurationDrawsOnlyItsOwn(unittest.TestCase):
    def test_the_instances_app_holds_the_roster_and_not_the_card_index(self) -> None:
        ids = [t["id"] for t in _draw(INSTANCES_VARIANT)["tabs"]]
        self.assertIn("instances", ids)
        self.assertIn("establish", ids)
        self.assertNotIn("directory", ids)
        self.assertNotIn("network", ids)

    def test_registrar_holds_the_card_index_and_not_the_roster(self) -> None:
        ids = [t["id"] for t in _draw(REGISTRAR_VARIANT)["tabs"]]
        self.assertIn("directory", ids)
        self.assertIn("network", ids)
        self.assertNotIn("instances", ids)

    def test_each_one_still_ends_with_its_own_domain_tab(self) -> None:
        # Quiar's and Enchir's rule: the sandbox's local domain is always last.
        for asked in (INSTANCES_VARIANT, REGISTRAR_VARIANT):
            self.assertEqual([t["id"] for t in _draw(asked)["tabs"]][-1], "domain")

    def test_the_active_tab_falls_back_within_the_configuration(self) -> None:
        # `default_tab` is "instances", which the registrar configuration does not hold.
        # It must open on a tab it HAS rather than on a name that is not there.
        payload = _draw(REGISTRAR_VARIANT)
        self.assertIn(payload["active_tab"], [t["id"] for t in payload["tabs"]])

    def test_the_host_root_sandbox_is_the_configuration_s(self) -> None:
        by_id = {v.id: v for v in VARIANTS}
        self.assertEqual(by_id[REGISTRAR_VARIANT].domain_sandbox, "registrar")
        # The grantee configuration reads the shell's sandbox everywhere, which over a
        # hosted instance is that instance's own tree.
        self.assertEqual(by_id[INSTANCES_VARIANT].domain_sandbox, "")


class TheHandledProfilesAreCards(unittest.TestCase):
    def _roster(self) -> dict:
        return next(t["panel_payload"] for t in _draw(INSTANCES_VARIANT)["tabs"]
                    if t["id"] == "instances")

    def test_the_roster_is_a_gallery_and_not_a_table(self) -> None:
        pane = self._roster()
        self.assertEqual(pane["container"], "project_gallery")
        self.assertNotIn("columns", pane)
        self.assertNotIn("rows", pane)

    def test_opening_a_card_sets_the_same_param_the_table_picked_with(self) -> None:
        # The drill-in does not move: `_client_profile_pane` still answers this param and
        # still offers `back`, so a bookmark into an opened instance keeps working.
        self.assertEqual(self._roster()["pick_param"], INSTANCE_QUERY)

    def test_the_empty_state_is_the_same_container(self) -> None:
        # A pane that fell back to a table when it had nothing to show would tell a reader
        # the surface changed shape, when what changed is that there is no store.
        pane = self._roster()
        self.assertEqual(pane["container"], "project_gallery")
        self.assertTrue(pane["empty_text"])


class EveryOtherDeclaredAppIsUntouched(unittest.TestCase):
    def test_an_app_with_no_variants_draws_as_before(self) -> None:
        from micyte.tools.almanac import DECLARATION as ALMANAC

        self.assertEqual(ALMANAC.variants, ())
        payload = __import__(
            "micyte.tools.almanac", fromlist=["Almanac"]).Almanac().build_panel_payload(
            authority_db_file=None, sandbox_id="system", document_id="", datum_address="")
        self.assertEqual(payload["title"], ALMANAC.label)
        self.assertNotIn("app_selector", payload)


if __name__ == "__main__":
    unittest.main()
