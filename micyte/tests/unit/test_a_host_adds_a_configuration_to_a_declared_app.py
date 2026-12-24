"""A host may ADD a configuration to a declared app, and RENAME one, without re-keying it.

Operator, 2026-11-28: *"I want the Director admin app to be something I use and select the
sandbox I want to use it for … Toggling which sandbox the app is being used for."* The
selector already existed (`AppDeclaration.variants`); what a host could not do was put its
own sandboxes on it. `register_app_variant` adds one, `relabel_app_variant` renames one, and
`AppVariant.governs` lets an added configuration draw the channels ANOTHER app governs, so the
same declaration opened from inside the admin app draws what it draws on its own.

WHAT THESE DEFEND, on a throwaway app (no host is imported here):

* **An addition is offered, after the declared ones,** and choosing it draws its families,
  its Domain tab on its own sandbox (on the host's own root), and its name in the title.
* **A rename is a name.** The id the selector posts, a bookmark and a channel's governor say
  does not move.
* **The default is the first DECLARED configuration**, whatever a host added — an unknown or
  stale `?<app>_app=` opens it.
* **`governs` brings the Channel tab**, and without it the same configuration draws none.
* **An addition never shadows a declared configuration**: refused when the app is known,
  and not read when it was registered before the app was declared.
* **Each test leaves the tables as it found them** — a host's own registrations (a combined
  run imports one) are set aside, then put back.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from micyte import channels
from micyte.engine import Engine
from micyte.ports.tool_package import ToolRequirement
from micyte.tools import _declared_hub
from micyte.tools import _registry as R
from micyte.tools._declared_hub import (
    AppDeclaration,
    AppVariant,
    Family,
    declared_hub,
    register_app_variant,
    relabel_app_variant,
)

TOOL_ID = "sample_hub_app"
OTHER_APP = "sample_other_app"
#: Synthetic msns: the portal's own, and one it hosts.
HOST = "3-2-3-99-1"
HOSTED = "3-2-3-99-2"


def _pane(name: str):
    return lambda context: {"container": "probe", "drawn": name}


DECLARED = (
    AppVariant(id="first", name="First", summary="the default",
               families=(Family("one", "One", pane=_pane("one")),), domain_sandbox="alpha"),
    AppVariant(id="second", name="Second",
               families=(Family("two", "Two", pane=_pane("two")),), domain_sandbox="beta"),
)
ADDED = AppVariant(id="added", name="Added", summary="a host's sandbox",
                   families=(Family("three", "Three", pane=_pane("three")),),
                   domain_sandbox="gamma", governs=OTHER_APP)


def _declaration(variants: tuple[AppVariant, ...] = DECLARED, tool_id: str = TOOL_ID) -> AppDeclaration:
    return AppDeclaration(tool_id=tool_id, label="Sample", summary="a sample app", icon="sample",
                          families=tuple(f for v in variants for f in v.families),
                          variants=variants, requires=ToolRequirement(), default_tab="one")


class _Governed:
    """A channel governed by ANOTHER app, which only `governs` can bring into this one."""

    channel_id = "sample_governed_elsewhere"
    label = "Sample Elsewhere"
    summary = "A sample channel another app governs."
    access = "open"
    sandbox = "gamma"
    tabs = ("standing",)
    governed_by = (OTHER_APP, "")

    def build_panel_payload(self, **_: Any) -> dict[str, Any]:
        return {"container": "sample_session"}


class _HostTablesSetAside(unittest.TestCase):
    """Every test starts with no host addition or rename and ends with what was there."""

    def setUp(self) -> None:
        for table in (_declared_hub._HOST_VARIANTS, _declared_hub._RELABELS, R.TOOL_REGISTRY):
            patcher = mock.patch.dict(table, clear=table is not R.TOOL_REGISTRY)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.hub = declared_hub(_declaration())
        R.register(self.hub())

    def draw(self, asked: str = "", *, own: str | None = None, in_focus: str = "",
             hub: type | None = None) -> dict[str, Any]:
        query: dict[str, Any] = {"sample_hub_app_app": asked} if asked else {}
        if in_focus:
            query["msn_filter"] = in_focus
        drawn: list[str] = []

        class Recorder:
            tool_id = "lcl_editor"

            def build_panel_payload(self, **kwargs: Any) -> dict[str, Any]:
                drawn.append(kwargs["sandbox_id"])
                return {"container": "domain_surface", "sandbox_id": kwargs["sandbox_id"]}

        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(_declared_hub, "LclEditorViewer", Recorder):
            if own is not None:
                (Path(tmp) / "config.json").write_text(json.dumps({"msn_id": own}),
                                                       encoding="utf-8")
            payload = (hub or self.hub)().build_panel_payload(
                engine=Engine.open(None), sandbox_id="shell", document_id="", datum_address="",
                extra_query=query, host_context={"private_dir": tmp if own is not None else ""})
        payload["_domain_drawn"] = drawn
        return payload


class AnAdditionIsOfferedAndDrawn(_HostTablesSetAside):
    def test_the_selector_offers_it_after_the_declared_ones(self) -> None:
        self.assertEqual([o["value"] for o in self.draw()["app_selector"]["options"]],
                         ["first", "second"])
        register_app_variant(TOOL_ID, ADDED)
        options = self.draw()["app_selector"]["options"]
        self.assertEqual([o["value"] for o in options], ["first", "second", "added"])
        self.assertEqual(options[-1]["label"], "Sample ~ Added")
        self.assertEqual(options[-1]["note"], "a host's sandbox")

    def test_choosing_it_draws_its_families_its_name_and_its_domain(self) -> None:
        register_app_variant(TOOL_ID, ADDED)
        payload = self.draw("added", own=HOST, in_focus=HOST)
        self.assertEqual(payload["title"], "Sample ~ Added")
        self.assertEqual(payload["app_selector"]["current"], "added")
        tabs = [t["id"] for t in payload["tabs"]]
        self.assertEqual(tabs[0], "three")
        self.assertNotIn("one", tabs)
        self.assertNotIn("two", tabs)
        self.assertEqual(tabs[-1], "domain")
        self.assertEqual(payload["active_tab"], "three", "falls back within the configuration")
        self.assertEqual(payload["_domain_drawn"], ["gamma"], "its own sandbox on the host's root")

    def test_over_a_hosted_instance_its_domain_is_the_shells_like_any_other(self) -> None:
        register_app_variant(TOOL_ID, ADDED)
        self.assertEqual(self.draw("added", own=HOST, in_focus=HOSTED)["_domain_drawn"], ["shell"])

    def test_registering_the_same_id_again_replaces_it_in_place(self) -> None:
        register_app_variant(TOOL_ID, ADDED)
        register_app_variant(TOOL_ID, AppVariant(id="later", name="Later", families=ADDED.families))
        register_app_variant(TOOL_ID, AppVariant(id="added", name="Again", families=ADDED.families))
        options = self.draw()["app_selector"]["options"]
        self.assertEqual([o["value"] for o in options], ["first", "second", "added", "later"])
        self.assertEqual(options[2]["label"], "Sample ~ Again")


class ARenameIsAName(_HostTablesSetAside):
    def test_a_declared_configuration_reads_under_the_hosts_name(self) -> None:
        relabel_app_variant(TOOL_ID, "first", "Renamed")
        payload = self.draw("first")
        self.assertEqual(payload["title"], "Sample ~ Renamed")
        self.assertEqual(payload["app_selector"]["current"], "first", "the id does not move")
        self.assertEqual([(o["value"], o["label"]) for o in payload["app_selector"]["options"]],
                         [("first", "Sample ~ Renamed"), ("second", "Sample ~ Second")])
        self.assertEqual(self.draw()["title"], "Sample ~ Renamed", "still the default")

    def test_an_added_configuration_can_be_renamed_too(self) -> None:
        register_app_variant(TOOL_ID, ADDED)
        relabel_app_variant(TOOL_ID, "added", "Elsewhere")
        self.assertEqual(self.draw("added")["title"], "Sample ~ Elsewhere")

    def test_a_blank_name_is_refused(self) -> None:
        with self.assertRaises(ValueError):
            relabel_app_variant(TOOL_ID, "first", "  ")


class TheDefaultIsTheFirstDeclared(_HostTablesSetAside):
    def test_an_unknown_name_opens_the_first_declared_configuration(self) -> None:
        register_app_variant(TOOL_ID, ADDED)
        for asked in ("", "no-such-configuration"):
            with self.subTest(asked=asked):
                payload = self.draw(asked)
                self.assertEqual(payload["app_selector"]["current"], "first")
                self.assertEqual([t["id"] for t in payload["tabs"]], ["one", "domain"])


class GovernsBringsTheChannelTab(_HostTablesSetAside):
    def setUp(self) -> None:
        super().setUp()
        channels.register(_Governed())
        self.addCleanup(channels.CHANNEL_REGISTRY.pop, _Governed.channel_id, None)

    def test_an_addition_that_governs_the_other_app_draws_its_channel(self) -> None:
        register_app_variant(TOOL_ID, ADDED)
        tabs = [t["id"] for t in self.draw("added")["tabs"]]
        self.assertEqual(tabs, ["three", "channel", "domain"])
        channel = next(t for t in self.draw("added")["tabs"] if t["id"] == "channel")
        self.assertEqual(channel["panel_payload"]["channel"]["channel_id"], _Governed.channel_id)

    def test_without_governs_the_same_configuration_draws_none(self) -> None:
        register_app_variant(TOOL_ID, AppVariant(id="added", name="Added", families=ADDED.families,
                                                 domain_sandbox="gamma"))
        self.assertEqual([t["id"] for t in self.draw("added")["tabs"]], ["three", "domain"])

    def test_a_declared_configuration_still_reads_its_own_governors(self) -> None:
        register_app_variant(TOOL_ID, ADDED)
        self.assertNotIn("channel", [t["id"] for t in self.draw("first")["tabs"]])


class AnAdditionNeverShadowsADeclaredOne(_HostTablesSetAside):
    def test_a_declared_id_is_refused(self) -> None:
        with self.assertRaises(ValueError):
            register_app_variant(TOOL_ID, AppVariant(id="second", name="Impostor",
                                                     families=ADDED.families))
        self.assertEqual(self.draw("second")["title"], "Sample ~ Second")

    def test_an_app_that_declares_no_configuration_cannot_be_given_one(self) -> None:
        single = declared_hub(AppDeclaration(
            tool_id="sample_single_app", label="Single", summary="one app", icon="sample",
            families=(Family("one", "One", pane=_pane("one")),), requires=ToolRequirement(),
            default_tab="one"))
        R.register(single())
        with self.assertRaises(ValueError):
            register_app_variant("sample_single_app", ADDED)

    def test_one_registered_before_the_app_was_declared_is_not_read(self) -> None:
        # The app is not in the registry yet, so registration cannot refuse; the declared
        # configuration still stands, and the selector does not offer the id twice.
        register_app_variant("sample_late_app", AppVariant(id="first", name="Impostor",
                                                           families=ADDED.families))
        late = declared_hub(_declaration(tool_id="sample_late_app"))
        payload = late().build_panel_payload(engine=Engine.open(None), sandbox_id="shell",
                                             document_id="", datum_address="",
                                             extra_query={"sample_late_app_app": "first"},
                                             host_context={})
        self.assertEqual(payload["title"], "Sample ~ First")
        self.assertEqual([o["value"] for o in payload["app_selector"]["options"]],
                         ["first", "second"])

    def test_the_wrong_kind_of_thing_is_refused(self) -> None:
        with self.assertRaises(TypeError):
            register_app_variant(TOOL_ID, {"id": "added"})  # type: ignore[arg-type]


class TheTablesAreLeftAsFound(unittest.TestCase):
    def test_a_test_that_registers_leaves_nothing_behind(self) -> None:
        before = (dict(_declared_hub._HOST_VARIANTS), dict(_declared_hub._RELABELS))
        case = AnAdditionIsOfferedAndDrawn("test_the_selector_offers_it_after_the_declared_ones")
        result = unittest.TestResult()
        case.run(result)
        self.assertTrue(result.wasSuccessful(), result.errors + result.failures)
        self.assertEqual((dict(_declared_hub._HOST_VARIANTS), dict(_declared_hub._RELABELS)), before)
        self.assertIsNone(R.get(TOOL_ID))

    def test_the_published_package_registers_none_of_its_own(self) -> None:
        # micyte itself adds and renames nothing; every entry is a host's. Asked of a fresh
        # interpreter, so a host imported by a combined run cannot answer for the package.
        import subprocess
        import sys

        code = ("import micyte.tools, micyte.channels; from micyte.tools import _declared_hub as h; "
                "print(len(h._HOST_VARIANTS), len(h._RELABELS))")
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                             check=True, cwd=str(Path(__file__).resolve().parents[3]))
        self.assertEqual(out.stdout.split(), ["0", "0"])


if __name__ == "__main__":
    unittest.main()
