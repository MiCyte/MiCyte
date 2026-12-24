"""Almanac and Director are DECLARED apps: the hub is derived from the declaration."""

from __future__ import annotations

import unittest

from micyte.engine import Engine
from micyte.tools import _registry as R
from micyte.tools._declared_hub import Family


def _render(tool_id: str, query: dict | None = None) -> dict:
    hub = R.get(tool_id)
    assert hub is not None, tool_id
    return hub.build_panel_payload(engine=Engine.open(None), sandbox_id="farm", document_id="",
                                   datum_address="", extra_query=query or {})


class AFamilyIsDrawnOneWay(unittest.TestCase):
    def test_a_family_with_no_way_or_two_ways_is_refused(self) -> None:
        with self.assertRaises(ValueError):
            Family("x", "X")
        with self.assertRaises(ValueError):
            Family("x", "X", tool=object, pane=lambda c: {})


class TheAlmanac(unittest.TestCase):
    def test_the_fields_family_stands_and_plan_and_products_do_not(self) -> None:
        """THE INVERTED LOCK (2026-11-02). This asserted that the farm families were
        ABSENT without a store — which was the rule, and which made the Almanac's Fields
        tab a door gated on the farm it exists to create. Fields is drawn everywhere now;
        Plan and Products are still a rule, and the difference is the argument: there is
        nothing to plan on a farm with no geometry, so those are tabs with nothing to
        create rather than doors.

        `taxa` stays the default tab, so what a reader lands on is unchanged.
        """
        payload = _render("almanac")
        self.assertEqual([t["id"] for t in payload["tabs"]], ["farm", "taxa", "domain"])
        self.assertEqual(payload["active_tab"], "taxa")
        self.assertEqual(payload["tab_query_param"], "almanac_tab")
        self.assertEqual(payload["title"], "Almanac")
        by_id = {t["id"]: t for t in payload["tabs"]}
        self.assertEqual(by_id["taxa"]["tool_id"], "taxonomy_browser")
        self.assertEqual(by_id["domain"]["tool_id"], "lcl_editor")

    def test_the_hub_class_is_stamped_with_its_declaring_module(self) -> None:
        hub = R.get("almanac")
        self.assertEqual(type(hub).__module__, "micyte.tools.almanac")
        self.assertEqual(type(hub).__name__, "Almanac")

    def test_it_composes_what_its_families_draw_and_the_domain_last(self) -> None:
        hub = R.get("almanac")
        self.assertEqual(hub.composes[-1], "lcl_editor")
        for tool_id in ("farm_profile", "plot_manager", "planting_map", "taxonomy_browser",
                        "taxa_product_table"):
            self.assertIn(tool_id, hub.composes)

    def test_an_unknown_tab_falls_back_to_the_first_drawn(self) -> None:
        payload = _render("almanac", {"almanac_tab": "plan"})   # absent without a store
        # The first drawn is FIELDS now, not Taxa: the rule is unchanged and what it
        # answers moved, because Fields is no longer gated away. A stale `plan` link lands
        # on the tab that can say why Plan is not there, which is the better of the two.
        self.assertEqual(payload["active_tab"], "farm")
        # Asking for no tab at all is still the declared default.
        self.assertEqual(_render("almanac")["active_tab"], "taxa")
        # And a link to the tab that DOES stand resolves to it rather than falling back,
        # which is what keeps every stored `almanac_tab=farm` working across the rename.
        self.assertEqual(_render("almanac", {"almanac_tab": "farm"})["active_tab"], "farm")


class TheDirector(unittest.TestCase):
    def setUp(self) -> None:
        # The PUBLISHED configurations and names: a host's additions and renames (a combined
        # run imports a host that makes them) are set aside, then put back.
        from unittest import mock

        from micyte.tools import _declared_hub

        for table in (_declared_hub._HOST_VARIANTS, _declared_hub._RELABELS):
            patcher = mock.patch.dict(table, clear=True)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_each_configuration_draws_its_own_families_without_a_store(self) -> None:
        # SPLIT 2026-10-27 into two configurations of one tool (`AppVariant`), because
        # the operator uses this app for two kinds of hosting. Before that there were
        # five families on one strip; now the instance roster and the registrar's card
        # index are different APPLICATIONS, which is the clearest place for the two
        # readings of "the msn_profile" this app spent 2026-10-25 separating.
        from micyte.channels.preview import channels_governed_by
        from micyte.tools.director import DECLARATION, INSTANCES_VARIANT, REGISTRAR_VARIANT

        param = DECLARATION.variant_param
        instances_app = _render("director", {param: INSTANCES_VARIANT})
        # The Channel tab is added for whatever channel names this configuration as its
        # governor (2026-11-12). The public package ships none that does — a host
        # registers its own — so it is present exactly when one is registered here.
        governed = ["channel"] if channels_governed_by("director", INSTANCES_VARIANT) else []
        self.assertEqual([t["id"] for t in instances_app["tabs"]],
                         ["instances", "establish", *governed, "domain"])
        self.assertEqual(instances_app["active_tab"], "instances")
        self.assertEqual(instances_app["title"], "Channel Admin ~ Instances")
        instances = instances_app["tabs"][0]["panel_payload"]
        # CARDS, not entries (operator, 2026-10-27).
        self.assertEqual(instances["container"], "project_gallery")
        self.assertEqual(instances["projects"], [])

        registrar = _render("director", {param: REGISTRAR_VARIANT})
        self.assertEqual([t["id"] for t in registrar["tabs"]],
                         ["directory", "types", "network", "domain"])
        self.assertEqual(registrar["title"], "Channel Admin ~ Registrar")
        self.assertEqual(registrar["tabs"][0]["tool_id"], "profile_admin_edit")
        # Profile types (2026-11-10) is the Directory's own tool by type first, so the
        # app composes nothing new and its published package is unchanged.
        self.assertEqual(registrar["tabs"][1]["tool_id"], "profile_admin_edit")

    def test_opening_an_instance_is_a_selection_and_not_an_extra_tab(self) -> None:
        """The operator on Enchir: "far too many tabs... in a page that can be backed out
        of, the project is opened." The Instances configuration's tab count does not move
        when one is opened."""
        from micyte.tools.director import DECLARATION, INSTANCE_QUERY, INSTANCES_VARIANT

        param = DECLARATION.variant_param
        before = _render("director", {param: INSTANCES_VARIANT})
        payload = _render("director", {param: INSTANCES_VARIANT,
                                       INSTANCE_QUERY: "3-2-3-17-99-1"})
        self.assertEqual(len(payload["tabs"]), len(before["tabs"]))
        opened = payload["tabs"][0]["panel_payload"]
        self.assertEqual(opened["container"], "editable_table")

    def test_the_package_names_the_lineage(self) -> None:
        from micyte.tools._packages import catalogue

        by_id = {p.package_id: p for p in catalogue()}
        self.assertEqual(by_id["director"].descends_from, "enchir")
        self.assertEqual(by_id["almanac"].descends_from, "oveure")
        self.assertTrue(by_id["director"].publishable)
        self.assertEqual(by_id["almanac"].hub_tool, "almanac")

    def test_its_domain_tab_is_the_registrars_on_the_hosts_own_root_only(self) -> None:
        """The hub handed every family the SHELL's sandbox until 2026-10-26, and on the
        operator's system root that is `system` — the one FND sandbox with no local
        domain — so the live Domain tab painted "msn magnitude (1-1-5) missing or
        undecodable". The declaration names the registrar and the hub draws it THERE.
        Opened over a hosted instance (critic, 2026-10-27: the same name drew the host's
        card index over a client's Director) the Domain tab is that instance's own tree,
        as every other tab is. Nothing rewrites `sandbox_filter` on the client."""
        from micyte.tools.director import DECLARATION, REGISTRAR_VARIANT

        self.assertEqual(DECLARATION.domain_sandbox, "registrar")
        # SINCE 2026-10-27 the host-root sandbox belongs to the CONFIGURATION, and this
        # reading is the registrar one's — so it is named, rather than relying on which
        # configuration happens to be the default.
        variant = {DECLARATION.variant_param: REGISTRAR_VARIANT}
        drawn, payload = _domain_drawn("director", own=HOST, in_focus=HOST, query=variant)
        self.assertEqual(drawn, ["registrar"])
        self.assertEqual(payload["tabs"][-1]["panel_payload"]["sandbox_id"], "registrar")
        self.assertEqual(payload["sandbox_id"], "farm", "the hub itself is the shell's")
        drawn, payload = _domain_drawn("director", own=HOST, in_focus=HOSTED, query=variant)
        self.assertEqual(drawn, ["farm"], "over a hosted instance: the shell's sandbox")
        self.assertEqual(payload["tabs"][-1]["panel_payload"]["sandbox_id"], "farm")
        self.assertEqual(payload["sandbox_id"], "farm")

    def test_a_declaration_naming_no_domain_sandbox_draws_the_shells(self) -> None:
        self.assertEqual(R.get("almanac").declaration.domain_sandbox, "")
        for in_focus in (HOST, HOSTED):
            drawn, payload = _domain_drawn("almanac", own=HOST, in_focus=in_focus)
            self.assertEqual(drawn, ["farm"])
            self.assertEqual(payload["tabs"][-1]["panel_payload"]["sandbox_id"], "farm")


#: Synthetic msns: the portal's own, and one it hosts. The host's is read from a
#: `config.json` the test writes, the way the portal reads its own.
HOST = "7-7-7-7-7-7-7-1"
HOSTED = "7-7-7-7-7-7-7-2"
_UNSET = object()


def _private_dir(tmp: str, own: str | None) -> str:
    """A private dir whose `config.json` names ``own`` — absent when ``None``, present
    and silent on the msn when ``""``."""
    import json
    from pathlib import Path

    if own is not None:
        (Path(tmp) / "config.json").write_text(
            json.dumps({"msn_id": own} if own else {"portal": "unnamed"}), encoding="utf-8")
    return tmp


def _domain_drawn(tool_id: str, *, own: str | None, in_focus: str,
                  query: dict | None = None) -> tuple[list[str], dict]:
    """Render ``tool_id`` with the Domain family's tool replaced by a recorder, on a
    portal whose own msn is ``own`` with ``in_focus`` named by the query, and return the
    sandboxes the Domain family was asked to draw beside the payload."""
    import tempfile
    from unittest import mock

    from micyte.tools import _declared_hub

    drawn: list[str] = []

    class Recorder:
        tool_id = "lcl_editor"
        wants_surface_query = True

        def build_panel_payload(self, **kwargs):
            drawn.append(kwargs["sandbox_id"])
            return {"container": "domain_surface", "sandbox_id": kwargs["sandbox_id"]}

    hub = R.get(tool_id)
    assert hub is not None, tool_id
    with tempfile.TemporaryDirectory() as tmp, \
            mock.patch.object(_declared_hub, "LclEditorViewer", Recorder):
        payload = hub.build_panel_payload(
            authority_db_file=None, sandbox_id="farm", document_id="", datum_address="",
            extra_query={**(query or {}),
                         **({"msn_filter": in_focus} if in_focus else {})},
            host_context={"private_dir": _private_dir(tmp, own)})
    return drawn, payload


class TheDomainSandboxIsAHostRootReading(unittest.TestCase):
    """`AppDeclaration.domain_sandbox` names the sandbox an app manages on the host's OWN
    instance. It is a reading of where the app was opened, not an override: the same
    declaration, opened over a hosted instance, draws that instance's shell sandbox in
    the Domain tab as in every other tab. Pinned on a throwaway declaration whose every
    family records the sandbox it was asked to draw, so "the other families unchanged"
    is measured rather than assumed."""

    def _drawn(self, *, own: str | None, in_focus: str, domain_sandbox: str = "registrar",
               host_context: object = _UNSET) -> dict[str, str]:
        import tempfile
        from unittest import mock

        from micyte.ports.tool_package import ToolRequirement
        from micyte.tools import _declared_hub
        from micyte.tools._declared_hub import AppDeclaration, declared_hub

        drawn: dict[str, str] = {}

        def recorder(name: str) -> type:
            class Recorder:
                tool_id = name

                def build_panel_payload(self, **kwargs):
                    drawn[name] = kwargs["sandbox_id"]
                    return {"container": "probe", "sandbox_id": kwargs["sandbox_id"]}

            return Recorder

        hub = declared_hub(AppDeclaration(
            tool_id="probe_app", label="Probe", summary="a probe", icon="probe",
            families=(Family("a", "A", tool=recorder("a")), Family("b", "B", tool=recorder("b"))),
            requires=ToolRequirement(), default_tab="a", domain_sandbox=domain_sandbox))
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(_declared_hub, "LclEditorViewer", recorder("domain")):
            context = ({"private_dir": _private_dir(tmp, own)} if host_context is _UNSET
                       else host_context)
            payload = hub().build_panel_payload(
                authority_db_file=None, sandbox_id="farm", document_id="", datum_address="",
                extra_query={"msn_filter": in_focus} if in_focus else {}, host_context=context)
        self.assertEqual([t["id"] for t in payload["tabs"]], ["a", "b", "domain"])
        self.assertEqual(payload["sandbox_id"], "farm", "the hub itself is always the shell's")
        return drawn

    def test_the_hub_declares_it_wants_the_host_for_this(self) -> None:
        self.assertTrue(R.get("director").wants_host_context)
        self.assertTrue(R.get("almanac").wants_host_context)

    def test_on_the_hosts_own_root_the_domain_tab_draws_the_declared_sandbox(self) -> None:
        self.assertEqual(self._drawn(own=HOST, in_focus=HOST),
                         {"a": "farm", "b": "farm", "domain": "registrar"})

    def test_over_a_hosted_instance_every_tab_draws_the_shells(self) -> None:
        self.assertEqual(self._drawn(own=HOST, in_focus=HOSTED),
                         {"a": "farm", "b": "farm", "domain": "farm"})

    def test_the_instance_in_focus_is_read_in_the_scopes_order(self) -> None:
        """`instance_scope`: an explicit msn wins, else the scoped one. The shell scopes a
        whole render to the instance the request names, and the tool-panels door hands
        the same msn through the query; both readings must agree with the rule."""
        from micyte.core.instance_scope import use_instance

        with use_instance(HOST):
            self.assertEqual(self._drawn(own=HOST, in_focus="")["domain"], "registrar")
            self.assertEqual(self._drawn(own=HOST, in_focus=HOSTED)["domain"], "farm",
                             "the query's msn wins over the scope")
        with use_instance(HOSTED):
            self.assertEqual(self._drawn(own=HOST, in_focus="")["domain"], "farm")
            self.assertEqual(self._drawn(own=HOST, in_focus=HOST)["domain"], "registrar")

    def test_a_hub_that_cannot_name_the_host_does_not_claim_to_be_on_it(self) -> None:
        """No host context; a private dir with no config; a config that names no msn; no
        instance in focus at all. Each is "cannot say", and each draws the shell's."""
        self.assertEqual(self._drawn(own=HOST, in_focus=HOST, host_context=None)["domain"], "farm")
        self.assertEqual(self._drawn(own=HOST, in_focus=HOST, host_context={})["domain"], "farm")
        self.assertEqual(self._drawn(own=None, in_focus=HOST)["domain"], "farm")
        self.assertEqual(self._drawn(own="", in_focus=HOST)["domain"], "farm")
        self.assertEqual(self._drawn(own=HOST, in_focus="")["domain"], "farm")

    def test_a_declaration_naming_no_domain_sandbox_is_the_shells_on_both(self) -> None:
        for in_focus in (HOST, HOSTED):
            self.assertEqual(self._drawn(own=HOST, in_focus=in_focus, domain_sandbox="")["domain"],
                             "farm")

    def test_the_reading_itself(self) -> None:
        """`on_the_hosts_own_root`, the primitive the hub calls, on its own."""
        import tempfile

        from micyte.tools._declared_hub import on_the_hosts_own_root

        with tempfile.TemporaryDirectory() as tmp:
            context = {"private_dir": _private_dir(tmp, HOST)}
            self.assertTrue(on_the_hosts_own_root({"msn_filter": HOST}, context))
            self.assertTrue(on_the_hosts_own_root({"msn_id": HOST}, context),
                            "`msn_id` is the query's other spelling")
            self.assertFalse(on_the_hosts_own_root({"msn_filter": HOSTED}, context))
            self.assertFalse(on_the_hosts_own_root({}, context))
            self.assertFalse(on_the_hosts_own_root({"msn_filter": HOST}, None))
            self.assertFalse(on_the_hosts_own_root({"msn_filter": HOST}, {"private_dir": ""}))


if __name__ == "__main__":
    unittest.main()
