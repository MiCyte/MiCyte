"""A store on this disk opens in a browser: the package's shell, with no hosting service.

`micyte.ui.local_host` serves the package's page and files and answers the shell's one
request, through the same panel loop (`micyte.ui.panels.build_panels`) and the same envelope
(`micyte.ui.envelope`) a hosted portal uses. What these hold: the page loads only files the
host serves; the bare page is the tools index, every tool a link; `?tool=` draws that tool,
handed the engine and the sandbox and instance the address names; one tool's failure is its
own pane's; and the host answers no write.
"""

from __future__ import annotations

import contextlib
import re
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from micyte.core.instance_scope import active_instance_msn
from micyte.engine import Engine, engine_handed
from micyte.ui.envelope import PORTAL_RUNTIME_ENVELOPE_SCHEMA, PORTAL_RUNTIME_REQUIRED_ENVELOPE_KEYS
from micyte.ui.panels import build_panels

try:
    import flask
except ModuleNotFoundError:  # pragma: no cover - the extra is not installed
    flask = None

MSN = "3-2-3"  # synthetic: a public test names no live msn


#: What this file's tests claim in the process's field registry, undone when it is done.
_CLAIMS = contextlib.ExitStack()


def setUpModule() -> None:
    """What a test tells the field registry is told to the process: a store made here says
    which numbering each of its sandboxes speaks. It is kept to this file's tests."""
    from micyte.core.datum_ops import field_registry

    _CLAIMS.enter_context(field_registry.instance_namespaces_isolated())


def tearDownModule() -> None:
    _CLAIMS.close()


class _Probe:
    """A tool that reports what it was handed."""

    tool_id = "probe_tool"
    label = "Probe"
    summary = "Reports what it was handed."

    @engine_handed
    def build_panel_payload(self, *, engine, sandbox_id="", document_id="", datum_address=""):
        return {"container": "synopsis", "title": "Probe", "engine": repr(engine),
                "sandbox": sandbox_id, "instance": active_instance_msn(), "items": []}


class _Broken(_Probe):
    tool_id = "broken_tool"

    def build_panel_payload(self, **_kw):
        raise RuntimeError("no rows")


def _registered(*tools):
    by_id = {tool.tool_id: tool for tool in tools}
    return mock.patch("micyte.tools.get", side_effect=lambda tid: by_id.get(tid))


class ThePanelLoop(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = Engine.open("/nonexistent/store.sqlite3")

    def test_a_tool_is_handed_the_engine_the_sandbox_and_the_instance(self) -> None:
        with _registered(_Probe()):
            (panel,) = build_panels(self.engine, ["probe_tool"], sandbox_id="farm",
                                    surface_query={"msn_id": MSN})
        self.assertEqual(panel["tool_label"], "Probe")
        self.assertEqual(panel["panel_payload"]["engine"], repr(self.engine))
        self.assertEqual(panel["panel_payload"]["sandbox"], "farm")
        self.assertEqual(panel["panel_payload"]["instance"], MSN)

    def test_a_failure_and_an_unknown_id_are_their_own_panes(self) -> None:
        with _registered(_Probe(), _Broken()):
            broken, unknown, probe = build_panels(
                self.engine, ["broken_tool", "no_such_tool", "probe_tool"])
        self.assertEqual(broken["panel_payload"], {"error": "tool failed: no rows"})
        self.assertEqual(unknown["panel_payload"], {"error": "unknown tool: no_such_tool"})
        self.assertEqual(probe["panel_payload"]["title"], "Probe")

    def test_the_hosts_hooks_gate_and_finish(self) -> None:
        with _registered(_Probe()):
            (refused,) = build_panels(self.engine, ["probe_tool"], gate=lambda tid: False)
            (finished,) = build_panels(
                self.engine, ["probe_tool"], sandbox_id="farm",
                finish=lambda payload, **kw: {**payload, "finished": kw})
        self.assertIn("not enabled", refused["panel_payload"]["error"])
        self.assertEqual(finished["panel_payload"]["finished"],
                         {"tool_id": "probe_tool", "sandbox_id": "farm", "msn_id": ""})

    def test_host_context_reaches_only_a_tool_that_declares_it(self) -> None:
        seen = []

        class _Wants(_Probe):
            tool_id = "wants_tool"
            wants_host_context = True

            def build_panel_payload(self, *, host_context=None, **_kw):
                seen.append(host_context)
                return {}

        context = {"fact": 1}
        with _registered(_Probe(), _Wants()):
            build_panels(self.engine, ["probe_tool", "wants_tool"], host_context=context)
        self.assertEqual(seen, [context])
        self.assertIsNot(seen[0], context, "each tool gets its own copy")


class TheEnvelope(unittest.TestCase):
    """A host names its own surfaces; it cannot re-route the package's."""

    def tearDown(self) -> None:
        from micyte.ui import envelope

        envelope._HOST_SURFACES.pop("probe.surface", None)
        envelope._HOST_SURFACES.pop("system.root", None)

    def test_an_undeclared_surface_falls_back_to_the_system_root(self) -> None:
        from micyte.ui.envelope import route_for_surface

        self.assertEqual(route_for_surface("probe.surface"), "/portal/compendium")

    def test_a_declared_host_surface_carries_its_route_and_schema(self) -> None:
        from micyte.ui.envelope import (
            build_portal_runtime_envelope,
            declare_host_surface,
            route_for_surface,
            surface_schema_for_surface,
        )

        declare_host_surface("probe.surface", route="/portal/probe", schema="probe.surface.v1")
        self.assertEqual(route_for_surface("probe.surface"), "/portal/probe")
        self.assertEqual(surface_schema_for_surface("probe.surface"), "probe.surface.v1")
        envelope = build_portal_runtime_envelope(
            portal_scope=None, requested_surface_id="probe.surface", surface_id="probe.surface",
            entrypoint_id="", read_write_posture="", reducer_owned=False, canonical_route="",
            canonical_query=None, canonical_url="", shell_state=None, surface_payload=None,
            shell_composition=None, warnings=None, error=None)
        self.assertEqual(envelope["canonical_route"], "/portal/probe")
        self.assertEqual(envelope["surface_payload"], {"schema": "probe.surface.v1"})

    def test_a_declaration_cannot_re_route_a_package_surface(self) -> None:
        from micyte.ui.envelope import declare_host_surface, route_for_surface

        declare_host_surface("system.root", route="/elsewhere", schema="x")
        self.assertEqual(route_for_surface("system.root"), "/portal/compendium")
        with self.assertRaises(ValueError):
            declare_host_surface("probe.surface", route="", schema="x")


@unittest.skipIf(flask is None, "the local host needs Flask (micyte[ui])")
class TheLocalHost(unittest.TestCase):
    def setUp(self) -> None:
        from micyte.ui.local_host import create_local_app

        self._dir = tempfile.TemporaryDirectory()
        self.db = Path(self._dir.name) / "store.sqlite3"
        sqlite3.connect(self.db).close()
        self.client = create_local_app(str(self.db), rail=["probe_tool"]).test_client()

    def tearDown(self) -> None:
        self._dir.cleanup()

    def _shell(self, **query):
        response = self.client.post("/portal/api/v2/shell", json={
            "schema": "mycite.v2.portal.shell.request.v1", "surface_query": query})
        self.assertEqual(response.status_code, 200)
        return response.get_json()

    def test_the_page_loads_only_what_the_host_serves(self) -> None:
        page = self.client.get("/portal/compendium?sandbox_filter=farm")
        self.assertEqual(page.status_code, 200)
        html = page.get_data(as_text=True)
        self.assertIn('"surface_query": {"sandbox_filter": "farm"}', html)
        urls = set(re.findall(r'(?:src|href)="(/portal/static/[^"]+)"', html))
        urls |= set(re.findall(r'"url": "(/portal/static/[^"]+)"', html))
        self.assertGreater(len(urls), 10)
        for url in sorted(urls):
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_the_bare_page_is_the_tools_index(self) -> None:
        from micyte.tools import TOOL_REGISTRY

        envelope = self._shell(sandbox_filter="farm")
        self.assertEqual(envelope["schema"], PORTAL_RUNTIME_ENVELOPE_SCHEMA)
        self.assertEqual(set(PORTAL_RUNTIME_REQUIRED_ENVELOPE_KEYS) - set(envelope), set())
        (panel,) = envelope["surface_payload"]["panels"]
        self.assertEqual(panel["panel_payload"]["container"], "record_table")
        links = [row["Tool"]["href"] for row in panel["panel_payload"]["rows"]]
        self.assertEqual(len(links), len(TOOL_REGISTRY))
        for tool_id in TOOL_REGISTRY:
            self.assertIn(f"/portal/compendium?tool={tool_id}&sandbox_filter=farm", links)

    def test_a_tool_opens_in_the_workbench_and_its_rail_cell_is_lit(self) -> None:
        with _registered(_Probe()):
            envelope = self._shell(tool="probe_tool", sandbox_filter="farm", msn_filter=MSN)
        (panel,) = envelope["surface_payload"]["panels"]
        self.assertEqual(panel["panel_payload"]["sandbox"], "farm")
        self.assertEqual(panel["panel_payload"]["instance"], MSN)
        self.assertEqual(envelope["canonical_url"],
                         f"/portal/compendium?tool=probe_tool&sandbox_filter=farm&msn_filter={MSN}")
        items = envelope["shell_composition"]["regions"]["activity_bar"]["items"]
        self.assertEqual([(i["item_id"], i["active"]) for i in items],
                         [("tools", False), ("probe_tool", True)])
        self.assertEqual(envelope["surface_payload"]["chrome"]["back"]["href"],
                         f"/portal/compendium?sandbox_filter=farm&msn_filter={MSN}")

    def test_the_rails_sprite_is_served(self) -> None:
        envelope = self._shell()
        sprite = envelope["shell_composition"]["regions"]["activity_bar"]["icon_sprite"]
        self.assertEqual(self.client.get(sprite).status_code, 200)

    def test_it_answers_no_write(self) -> None:
        for route in ("/portal/api/v2/mutations/apply", "/portal/api/v2/mutations/stage",
                      "/portal/api/v2/viewscope/save_viewscope_row"):
            self.assertEqual(self.client.post(route, json={}).status_code, 404, route)


class TheCommand(unittest.TestCase):
    def test_a_missing_store_is_refused_before_anything_serves(self) -> None:
        from micyte.ui.__main__ import main

        with mock.patch("sys.stderr"):
            self.assertEqual(main(["serve", "--db", "/nonexistent/store.sqlite3"]), 2)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
