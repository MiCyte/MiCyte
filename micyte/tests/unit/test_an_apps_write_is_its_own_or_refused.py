"""An app served from its directory, on the local host: framed, listed, handed its records,
and written for only when the write is its own and the page holds the key.

The host reads the app's files each time they are asked for (a changed file is served on
the next load). The shell makes an app's write and marks it with the app's id; this host
judges the app's half (``micyte.engine.apps.write_refusal``) before it asks for the key,
and the key as it does for every write.
"""

from __future__ import annotations

import base64
import contextlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from micyte.adapters.local_policy import InstanceSession
from micyte.core.datum_ops import field_registry as fr
from micyte.core.datum_semantics.engine import IDENTITY_POLICY_TOKEN
from micyte.engine import Engine, apps, provision
from micyte.ui import app_dev
from micyte.ui.app_frame import APP_FRAME_ROUTE, APP_HEADER

try:
    import flask
except ModuleNotFoundError:  # pragma: no cover - the extra is not installed
    flask = None

SANDBOX = "fablab"
APP = "fab_jobs"
TYPE = "fab_jobs_job"
_CLAIMS = contextlib.ExitStack()


def setUpModule() -> None:
    _CLAIMS.enter_context(fr.instance_namespaces_isolated())


def tearDownModule() -> None:
    _CLAIMS.close()


def basic(password: str) -> str:
    return "Basic " + base64.b64encode(f"anybody:{password}".encode()).decode()


@unittest.skipIf(flask is None, "the local host needs Flask (micyte[ui])")
class Served(unittest.TestCase):
    def setUp(self) -> None:
        from micyte.ui.local_host import create_local_app

        env = mock.patch.dict(os.environ, {IDENTITY_POLICY_TOKEN: "mss_binary_v4"})
        env.start()
        self.addCleanup(env.stop)
        tmp = tempfile.TemporaryDirectory(prefix="micyte_app_host_")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = self.root / "home.sqlite3"
        provision.init_store(self.db, title="Home", draft_base=True, now=1000)
        self.engine = Engine.open(self.db)
        provision.enrol(self.engine.store, sandbox=SANDBOX, title="Fab Lab", manager=True, now=1001)
        self.directory = self.root / APP
        app_dev.new(self.directory, app_id=APP)
        self.served = app_dev.DirectoryApp(str(self.directory), SANDBOX, "Fab jobs")
        declared = self.served.declaration()
        placed = apps.initialise(self.engine.store, sandbox_id=SANDBOX, app_id=APP,
                                 records=declared.records)
        self.type_node = placed["types"][TYPE]
        self.session = InstanceSession()
        self.key = self.session.issue()
        self.client = create_local_app(self.engine, session=self.session,
                                       apps=(self.served,)).test_client()

    def write(self, action: str, body: dict, *, key: str | None = "", app: str | None = APP,
              family: str = "app"):
        headers = {}
        if app is not None:
            headers[APP_HEADER] = app
        if key is not None:
            headers["Authorization"] = basic(key or self.key)
        return self.client.post(f"/portal/api/v2/{family}/{action}", json=body, headers=headers)

    def create(self, title: str = "Bracket", **how):
        return self.write("create_instance", {"sandbox_id": SANDBOX, "type_node": self.type_node,
                                              "fields": {"title": title, "machine": "Ender 3",
                                                         "status": "queued"}}, **how)

    def rows(self) -> list[dict]:
        shell = self.client.post("/portal/api/v2/shell", json={
            "surface_query": {"tool": APP, "sandbox_filter": "some_other_sandbox"}}).get_json()
        panel = shell["surface_payload"]["panels"][0]
        self.assertEqual((panel["tool_id"], panel["tool_label"]), (APP, "Fab jobs"))
        return panel["panel_payload"]["records"][TYPE]["rows"]


class TheHostDrawsIt(Served):
    def test_it_is_handed_its_payload_on_its_own_sandbox_whatever_the_address_says(self) -> None:
        shell = self.client.post("/portal/api/v2/shell", json={
            "surface_query": {"tool": APP, "sandbox_filter": "system"}},
            headers={"Authorization": basic(self.key)}).get_json()
        payload = shell["surface_payload"]["panels"][0]["panel_payload"]
        self.assertEqual(payload["schema"], apps.PAYLOAD_SCHEMA)
        self.assertEqual(payload["container"], APP)
        self.assertEqual(payload["sandbox"]["id"], SANDBOX)
        self.assertIs(payload["can_write"], True)
        self.assertEqual(payload["records"][TYPE]["type_node"], self.type_node)
        self.assertEqual(payload["problems"], [])

    def test_a_browser_that_was_not_given_the_key_is_told_it_only_reads(self) -> None:
        from micyte.ui.local_host import create_local_app

        def told(client, **how) -> bool:
            shell = client.post("/portal/api/v2/shell", json={"surface_query": {"tool": APP}},
                                **how).get_json()
            return shell["surface_payload"]["panels"][0]["panel_payload"]["can_write"]

        self.assertIs(told(self.client), False)
        self.assertIs(told(self.client, headers={"Authorization": basic("not the key")}), False)
        self.assertIs(told(self.client, headers={"Authorization": basic(self.key)}), True)
        unkeyed = create_local_app(self.engine, apps=(self.served,)).test_client()
        self.assertIs(told(unkeyed, headers={"Authorization": basic(self.key)}), False)

    def test_the_page_lists_it_and_is_told_to_frame_its_container(self) -> None:
        index = self.client.post("/portal/api/v2/shell", json={}).get_json()
        listed = next(p for p in index["surface_payload"]["panels"] if p["tool_id"] == "apps")
        row = listed["panel_payload"]["rows"][0]
        self.assertEqual(row["App"]["text"], "Fab jobs")
        self.assertIn(f"tool={APP}", row["App"]["href"])
        self.assertIn(f"sandbox_filter={SANDBOX}", row["App"]["href"])
        page = self.client.get("/portal/compendium").get_data(as_text=True)
        self.assertIn(f"{APP_FRAME_ROUTE}/{APP}", page)

    def test_the_frame_is_its_files_as_they_are_now(self) -> None:
        first = self.client.get(f"{APP_FRAME_ROUTE}/{APP}")
        self.assertEqual(first.status_code, 200, first.get_data(as_text=True))
        self.assertIn("sandbox allow-scripts", first.headers["Content-Security-Policy"])
        self.assertIn(f'MyCiteApp.register("{APP}"', first.get_data(as_text=True))
        script = self.directory / "app.js"
        script.write_text(script.read_text(encoding="utf-8") + "\n// changed-just-now\n",
                          encoding="utf-8")
        self.assertIn("changed-just-now",
                      self.client.get(f"{APP_FRAME_ROUTE}/{APP}").get_data(as_text=True))

    def test_a_directory_that_stops_being_an_app_says_why_and_the_page_still_opens(self) -> None:
        (self.directory / "declaration.json").write_text("{", encoding="utf-8")
        self.assertEqual(self.client.get("/portal/compendium").status_code, 200)
        self.assertEqual(self.client.get(f"{APP_FRAME_ROUTE}/{APP}").status_code, 404)
        index = self.client.post("/portal/api/v2/shell", json={}).get_json()
        listed = next(p for p in index["surface_payload"]["panels"] if p["tool_id"] == "apps")
        self.assertIn("cannot be opened", listed["panel_payload"]["rows"][0]["About"])

    def test_an_id_no_app_is_served_by_is_still_an_unknown_tool(self) -> None:
        shell = self.client.post("/portal/api/v2/shell", json={
            "surface_query": {"tool": "nobody_here"}}).get_json()
        self.assertEqual(shell["surface_payload"]["panels"][0]["panel_payload"],
                         {"error": "unknown tool: nobody_here"})


class TheHostWritesForIt(Served):
    def test_a_record_made_through_its_write_is_in_the_store_and_handed_back(self) -> None:
        made = self.create()
        self.assertEqual(made.status_code, 200, made.get_data(as_text=True))
        node = made.get_json()["node"]
        self.assertEqual(node.rpartition("-")[0], self.type_node)
        self.assertEqual(self.rows(), [{"node": node, "fields": {
            "title": "Bracket", "machine": "Ender 3", "status": "queued"}}])
        was = self.rows()[0]["fields"]
        saved = self.write("save_instance", {"sandbox_id": SANDBOX, "node": node, "was": was,
                                             "fields": {"title": "Bracket", "machine": "Ender 3",
                                                        "status": "done"}})
        self.assertEqual(saved.status_code, 200, saved.get_data(as_text=True))
        self.assertEqual(self.rows()[0]["fields"]["status"], "done")
        was = self.rows()[0]["fields"]
        unconfirmed = self.write("delete_instance", {"sandbox_id": SANDBOX, "node": node,
                                                     "was": was})
        self.assertEqual(unconfirmed.status_code, 400)
        self.assertIn("to confirm", unconfirmed.get_json()["error"])
        gone = self.write("delete_instance", {"sandbox_id": SANDBOX, "node": node,
                                              "confirm": "Bracket", "was": was})
        self.assertEqual(gone.status_code, 200, gone.get_data(as_text=True))
        self.assertEqual(self.rows(), [])

    def test_a_page_that_is_out_of_date_changes_no_record(self) -> None:
        """Two pages read one job. One deletes it and adds another, which the tree gives
        the same address. The other page, still showing the first, changes nothing."""
        node = self.create().get_json()["node"]
        stale = self.rows()[0]["fields"]
        here = {"sandbox_id": SANDBOX, "node": node}
        self.assertEqual(self.write("delete_instance", {**here, "confirm": "Bracket",
                                                        "was": stale}).status_code, 200)
        self.assertEqual(self.create("Clamp").get_json()["node"], node)
        before = self.db.read_bytes()
        for action, body in (
            ("save_instance", {**here, "was": stale,
                               "fields": {**stale, "status": "done"}}),
            ("delete_instance", {**here, "was": stale, "confirm": "Clamp"}),
            ("save_instance", {**here, "fields": {**stale, "status": "done"}}),
        ):
            with self.subTest(action=action, was="was" in body):
                refused = self.write(action, body)
                self.assertEqual(refused.status_code, 403, refused.get_data(as_text=True))
                self.assertIn("as the page last read" if "was" not in body
                              else "is not as this page last read it", refused.get_json()["error"])
        self.assertEqual(self.db.read_bytes(), before)
        self.assertEqual([row["fields"]["title"] for row in self.rows()], ["Clamp"])

    def test_the_key_is_asked_for_as_for_every_write(self) -> None:
        before = self.db.read_bytes()
        for key in (None, "not the key"):
            with self.subTest(key=key):
                self.assertEqual(self.create(key=key).status_code, 401)
        self.assertEqual(self.db.read_bytes(), before)

    def test_a_write_that_is_not_its_own_is_refused_whoever_holds_the_key(self) -> None:
        mine = self.create().get_json()["node"]
        other = apps.initialise(self.engine.store, sandbox_id=SANDBOX, app_id="other_app",
                                records=(("other_job", ("title",)),))["types"]["other_job"]
        before = self.db.read_bytes()
        here = {"sandbox_id": SANDBOX}
        for action, body, how, word in (
            ("create_instance", {**here, "type_node": other, "fields": {"title": "X"}}, {},
             "is not a record type"),
            ("create_instance", {"sandbox_id": "system", "type_node": self.type_node,
                                 "fields": {"title": "X"}}, {}, "is opened on sandbox"),
            ("rename_node", {**here, "node": mine, "label": "renamed"}, {},
             "no host makes the write"),
            ("define_record_type", {**here, "parent_node": "1-3", "label": "x",
                                    "fields": ["a"]}, {}, "no host makes the write"),
            ("save_instance", {**here, "node": mine, "fields": {"title": "X"}},
             {"family": "agro"}, "are made at app/<action>"),
            ("save_instance", {**here, "node": mine, "fields": {"title": "X"}},
             {"app": "other_app"}, "this host makes no write for that app"),
        ):
            with self.subTest(action=action, how=how):
                refused = self.write(action, body, **how)
                self.assertEqual(refused.status_code, 403, refused.get_data(as_text=True))
                self.assertIn(word, refused.get_json()["error"])
                self.assertNotIn("WWW-Authenticate", refused.headers)
        self.assertEqual(self.db.read_bytes(), before)

    def test_a_write_its_declaration_does_not_list_is_refused(self) -> None:
        import json

        node = self.create().get_json()["node"]
        path = self.directory / "declaration.json"
        said = json.loads(path.read_text(encoding="utf-8"))
        said["writes"] = ["app/create_instance", "app/save_instance"]
        path.write_text(json.dumps(said), encoding="utf-8")
        refused = self.write("delete_instance", {"sandbox_id": SANDBOX, "node": node,
                                                 "confirm": "Bracket",
                                                 "was": self.rows()[0]["fields"]})
        self.assertEqual(refused.status_code, 403)
        self.assertIn("does not declare the write app/delete_instance", refused.get_json()["error"])
        self.assertEqual(len(self.rows()), 1)

    def test_the_pages_own_write_is_as_it_was(self) -> None:
        page = self.write("define_root_type", {"sandbox_id": SANDBOX, "label": "Rooms"},
                          app=None, family="agro")
        self.assertEqual(page.status_code, 200, page.get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
