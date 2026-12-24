"""What an app that arrived as a file keeps is record types on its sandbox's tree
(``micyte.engine.apps``).

It brings no code a server runs and no archetype. Its declaration names record types; a
tree makes each beneath the app's own node; the app is handed the records of those types
and of no other; and a value a record field cannot keep is refused in a sentence.
"""

from __future__ import annotations

import contextlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from micyte.core.datum_ops import field_registry as fr
from micyte.core.datum_ops.record_spec import FIELD_CHARS, value_refusal
from micyte.core.datum_semantics.engine import IDENTITY_POLICY_TOKEN
from micyte.engine import Engine, apps, marketplace, provision
from micyte.engine.local_domain import write as tree
from micyte.ui import app_archive

SANDBOX = "fablab"
APP = "fab_jobs"
JOB = ("job", ("title* | Job", "machine", "status | Status"))
_CLAIMS = contextlib.ExitStack()


def setUpModule() -> None:
    _CLAIMS.enter_context(fr.instance_namespaces_isolated())


def tearDownModule() -> None:
    _CLAIMS.close()


class Home(unittest.TestCase):
    """A store made by ``init`` with one sandbox of a party's own."""

    def setUp(self) -> None:
        env = mock.patch.dict(os.environ, {IDENTITY_POLICY_TOKEN: "mss_binary_v4"})
        env.start()
        self.addCleanup(env.stop)
        tmp = tempfile.TemporaryDirectory(prefix="micyte_apps_")
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "home.sqlite3"
        provision.init_store(self.db, title="Home", draft_base=True, now=1000)
        self.store = Engine.open(self.db).store
        provision.enrol(self.store, sandbox=SANDBOX, title="Fab Lab", manager=True, now=1001)

    def initialise(self, *records, app_id: str = APP) -> dict:
        return apps.initialise(self.store, sandbox_id=SANDBOX, app_id=app_id,
                               records=records or (JOB,))

    def handed(self, *records, app_id: str = APP, **more) -> dict:
        return apps.handed(self.store, sandbox_id=SANDBOX, app_id=app_id, container=app_id,
                           records=records or (JOB,), **more)

    def job(self, type_node: str, **fields) -> dict:
        return tree.create_instance(self.store, sandbox_id=SANDBOX, type_node=type_node,
                                    fields=fields)


class WhatADeclarationNames(unittest.TestCase):
    def test_a_type_is_a_name_and_its_fields_in_the_trees_own_grammar(self) -> None:
        types, problems = apps.declared((JOB,))
        self.assertEqual(problems, [])
        self.assertEqual([t.token for t in types], ["job"])
        self.assertEqual([(f.name, f.required, f.label) for f in types[0].fields],
                         [("title", True, "Job"), ("machine", False, ""), ("status", False, "Status")])
        self.assertEqual(types[0].lines, ["title* | Job", "machine", "status | Status"])

    def test_what_a_tree_would_refuse_is_said_before_a_tree_is_asked(self) -> None:
        for records, word in (
            ((("contacts", ("name",)),), "built-in"),
            ((("invoice", ("name",)),), "ledger"),
            ((("lcl", ("name",)),), "keeps a document of that name"),
            ((("job", ("title", "title")),), "duplicate field"),
            ((("job", ("***",)),), "is not [a-z][a-z0-9_]*"),
            # A tree would keep each under a name of its own making, and the app's script
            # would read a field that is not there.
            ((("job", ("Bad Name!",)),), "field name 'Bad Name!'"),
            ((("job", ("title", "Second-Field | Second")),), "field name 'Second-Field'"),
        ):
            with self.subTest(records=records):
                _types, problems = apps.declared(records)
                self.assertTrue(problems and word in " ".join(problems), problems)

    def test_the_three_writes_an_app_asks_for(self) -> None:
        self.assertEqual(apps.WRITES, ("app/create_instance", "app/save_instance",
                                       "app/delete_instance"))
        self.assertEqual(apps.undeclared_writes(("app/save_instance", "notes/save_note",
                                                 "app/rename_node")),
                         ["notes/save_note", "app/rename_node"])

    def test_a_declaration_file_holds_them_bounded_and_shaped(self) -> None:
        base = {"schema": app_archive.SCHEMA, "app_id": "fab_jobs", "containers": ["fab_jobs"],
                "script": "app.js"}
        held = app_archive.parse_declaration(
            {**base, "records": [{"type": "job", "fields": ["title*", "machine"]}]})
        self.assertEqual(held.records, (("job", ("title*", "machine")),))
        self.assertEqual(app_archive.parse_declaration(base).records, ())
        many = [f"f{i}" for i in range(app_archive.MAX_RECORD_FIELDS + 1)]
        for records, word in (
            ("job", "not a list"),
            ([{"type": "job"}], "a type and its fields"),
            ([{"type": "job", "fields": ["a"], "more": 1}], "a type and its fields"),
            ([{"type": "Job", "fields": ["a"]}], "is not [a-z]"),
            ([{"type": "job", "fields": []}], "needs 1 to"),
            ([{"type": "job", "fields": many}], "needs 1 to"),
            ([{"type": "job", "fields": ["a\nb"]}], "each one line"),
            ([{"type": "job", "fields": ["x" * (app_archive.MAX_FIELD_LINE + 1)]}], "each one line"),
            ([{"type": "job", "fields": ["a"]}, {"type": "job", "fields": ["b"]}], "declared twice"),
            ([{"type": f"t{i}", "fields": ["a"]}
              for i in range(app_archive.MAX_RECORD_TYPES + 1)], "at most"),
        ):
            with self.subTest(records=str(records)[:60]), \
                    self.assertRaises(app_archive.DeclarationError) as refused:
                app_archive.parse_declaration({**base, "records": records})
            self.assertIn(word, str(refused.exception))


class AnAppOnATree(Home):
    def test_it_is_given_a_node_of_its_own_and_its_types_beneath_it(self) -> None:
        made = self.initialise()
        self.assertTrue(made["ok"], made)
        self.assertEqual(made["made"], ["job"])
        node, where = made["node"], made["types"]["job"]
        self.assertEqual(where.rpartition("-")[0], node, "the type hangs on the app's node")
        placed, refused = marketplace.place(self.store, sandbox_id=SANDBOX, app_id=APP,
                                            group=apps.RECORDS)
        self.assertEqual((placed, refused), (node, None))

    def test_its_records_are_not_beneath_the_node_its_file_hangs_on(self) -> None:
        """A node that denotes a file is a leaf. Until 2026-12-19 the types were made
        beneath the app's node on the shelf, so an app that kept records could not be given
        its file, and one that had its file could never be given a newer one."""
        from micyte.ui import app_archive, app_dev

        def packed(version: str) -> bytes:
            directory = self.db.parent / f"app_{version}"
            app_dev.new(directory, app_id=APP)
            path = directory / "app.json"
            path.write_text(path.read_text(encoding="utf-8").replace('"0.1.0"', f'"{version}"'),
                            encoding="utf-8")
            return app_archive.pack(directory)

        first = packed("0.1.0")
        records = app_archive.read_archive(first).declaration.records
        made = apps.initialise(self.store, sandbox_id=SANDBOX, app_id=APP, records=records)
        self.assertTrue(made["ok"], made)
        for blob, version in ((first, "0.1.0"), (packed("0.2.0"), "0.2.0")):
            kept = marketplace.publish(self.store, sandbox_id=SANDBOX, title="Fab jobs",
                                       blob=blob, shelf=True)
            self.assertTrue(kept["ok"], kept)
            self.assertEqual(kept["version"], version)
            self.assertNotEqual(kept["node"], made["node"])
        again = apps.initialise(self.store, sandbox_id=SANDBOX, app_id=APP, records=records)
        self.assertEqual((again["ok"], again["made"]), (True, []))

    def test_said_again_it_writes_nothing(self) -> None:
        first = self.initialise()
        before = self.db.read_bytes()
        again = self.initialise()
        self.assertEqual((again["node"], again["types"], again["made"]),
                         (first["node"], first["types"], []))
        self.assertEqual(self.db.read_bytes(), before)

    def test_a_type_of_that_name_with_other_fields_is_refused_by_name(self) -> None:
        self.initialise()
        refused = self.initialise(("job", ("title", "colour")))
        self.assertFalse(refused["ok"])
        self.assertIn("record type 'job'", refused["error"])
        self.assertIn("different fields", refused["error"])

    def test_a_type_another_part_of_the_tree_holds_is_not_the_apps(self) -> None:
        elsewhere = tree.define_type(self.store, sandbox_id=SANDBOX, parent_node="1-3",
                                     label="workshop")
        tree.define_record_type(self.store, sandbox_id=SANDBOX, parent_node=elsewhere["node"],
                                label="job", fields=list(JOB[1]))
        refused = self.initialise()
        self.assertFalse(refused["ok"])
        self.assertIn("another part of this sandbox", refused["error"])
        handed = self.handed()
        self.assertEqual(handed["records"]["job"]["rows"], [])
        self.assertEqual(handed["records"]["job"]["type_node"], "")

    def test_it_is_handed_its_own_records_and_no_others(self) -> None:
        mine = self.initialise()["types"]["job"]
        other = self.initialise(("job_2", ("title",)), app_id="other_app")["types"]["job_2"]
        self.assertTrue(self.job(mine, title="Bracket v2", machine="Ender 3", status="queued")["ok"])
        self.assertTrue(self.job(other, title="Not yours")["ok"])
        handed = self.handed(title="Fab jobs", version="0.1.0", can_write=True)
        self.assertEqual(handed["schema"], apps.PAYLOAD_SCHEMA)
        self.assertEqual(handed["container"], APP)
        self.assertEqual(handed["app"], {"id": APP, "title": "Fab jobs", "version": "0.1.0"})
        self.assertEqual(handed["sandbox"]["id"], SANDBOX)
        self.assertIs(handed["can_write"], True)
        self.assertEqual(handed["problems"], [])
        self.assertEqual(list(handed["records"]), ["job"])
        kind = handed["records"]["job"]
        self.assertEqual(kind["type_node"], mine)
        self.assertEqual(kind["title_field"], "title")
        self.assertEqual(kind["fields"], [
            {"name": "title", "label": "Job", "required": True},
            {"name": "machine", "label": "Machine", "required": False},
            {"name": "status", "label": "Status", "required": False}])
        self.assertEqual([(row["node"].rpartition("-")[0], row["fields"]) for row in kind["rows"]],
                         [(mine, {"title": "Bracket v2", "machine": "Ender 3", "status": "queued"})])
        self.assertNotIn("Not yours", str(handed))

    def test_reading_writes_nothing_and_a_type_not_made_is_said(self) -> None:
        before = self.db.read_bytes()
        handed = self.handed()
        self.assertEqual(self.db.read_bytes(), before)
        self.assertEqual(handed["records"]["job"]["rows"], [])
        self.assertEqual(handed["records"]["job"]["type_node"], "")
        self.assertIn("is not made on this sandbox yet", " ".join(handed["problems"]))

    def test_a_sandbox_that_is_not_there_is_said_and_nothing_may_be_written(self) -> None:
        handed = apps.handed(self.store, sandbox_id="nowhere", app_id=APP, container=APP,
                             records=(JOB,), can_write=True)
        self.assertIs(handed["can_write"], False)
        self.assertTrue(handed["problems"])


class WhatAFieldKeeps(Home):
    def test_the_limit_is_said_in_a_sentence_and_nothing_is_written(self) -> None:
        where = self.initialise()["types"]["job"]
        before = self.db.read_bytes()
        for value, word in (("x" * (FIELD_CHARS + 1), f"keeps {FIELD_CHARS} at most"),
                            ("José", "does not keep"), ("two\nlines", "does not keep")):
            with self.subTest(value=value[:8]):
                refused = self.job(where, title="T", machine=value)
                self.assertFalse(refused["ok"])
                self.assertIn("job record's machine", refused["error"])
                self.assertIn(word, refused["error"])
        self.assertEqual(self.db.read_bytes(), before)
        kept = self.job(where, title="T", machine="x" * FIELD_CHARS)
        self.assertTrue(kept["ok"], kept)
        saved = tree.save_instance(self.store, sandbox_id=SANDBOX, node=kept["node"],
                                   fields={"title": "T", "machine": "✓"})
        self.assertFalse(saved["ok"])
        self.assertIn("does not keep", saved["error"])

    def test_what_is_kept_reads_back_as_it_was_written(self) -> None:
        where = self.initialise()["types"]["job"]
        text = "".join(chr(code) for code in range(32, 96))
        self.assertEqual(value_refusal(text), "")
        self.assertTrue(self.job(where, title="T", machine=text)["ok"])
        self.assertEqual(self.handed()["records"]["job"]["rows"][0]["fields"]["machine"],
                         text.strip())


class TheAppsHalfOfAWrite(Home):
    def refusal(self, action: str, body: dict, writes=apps.WRITES, sandbox: str = SANDBOX) -> str:
        return apps.write_refusal(self.store, sandbox_id=sandbox, app_id=APP, writes=writes,
                                  action=action, body=body)

    def test_a_write_on_its_own_type_or_record_is_its_own(self) -> None:
        where = self.initialise()["types"]["job"]
        node = self.job(where, title="Bracket")["node"]
        self.assertEqual(self.refusal("create_instance", {"sandbox_id": SANDBOX, "type_node": where}), "")
        was = self.handed()["records"]["job"]["rows"][0]["fields"]
        for action in ("save_instance", "delete_instance"):
            self.assertEqual(self.refusal(action, {"sandbox_id": SANDBOX, "node": node,
                                                   "was": was}), "")
            padded = {name: f"  {value} " for name, value in was.items()}
            self.assertEqual(self.refusal(action, {"sandbox_id": SANDBOX, "node": node,
                                                   "was": padded}), "")

    def test_a_page_that_is_out_of_date_changes_nothing(self) -> None:
        """A node a record was deleted from is given to the next record made beside it. A
        page that read the tree before that holds the old record under the new one's
        address, so a save and a delete say what the page last read (``was``)."""
        where = self.initialise()["types"]["job"]
        first = self.job(where, title="Bracket", machine="Ender 3")["node"]
        was = self.handed()["records"]["job"]["rows"][0]["fields"]
        here = {"sandbox_id": SANDBOX, "node": first}
        both = ("save_instance", "delete_instance")
        for action in both:
            self.assertIn("carries no `was`", self.refusal(action, here))
            self.assertIn("carries no `was`", self.refusal(action, {**here, "was": "Bracket"}))

        # Somebody else changed it.
        changed = tree.save_instance(self.store, sandbox_id=SANDBOX, node=first,
                                     fields={"title": "Bracket", "machine": "QIDI Q2"})
        self.assertTrue(changed["ok"], changed)
        for action in both:
            self.assertIn("machine is now 'QIDI Q2'", self.refusal(action, {**here, "was": was}))

        # Somebody else deleted it.
        gone = tree.delete_instance(self.store, sandbox_id=SANDBOX, node=first, confirm="Bracket")
        self.assertTrue(gone["ok"], gone)
        for action in both:
            self.assertIn("keeps no record now", self.refusal(action, {**here, "was": was}))

        # And the next record made takes its address: the case the rule is for.
        second = self.job(where, title="Clamp", machine="Ender 3")["node"]
        self.assertEqual(second, first, "the tree gave the new record another address, so "
                                        "this test no longer shows the hazard it is for")
        for action in both:
            said = self.refusal(action, {**here, "was": was})
            self.assertIn("is not as this page last read it: title is now 'Clamp'", said)
        read_again = self.handed()["records"]["job"]["rows"][0]["fields"]
        for action in both:
            self.assertEqual(self.refusal(action, {**here, "was": read_again}), "")

    def test_each_thing_that_is_not_its_own_is_refused_in_its_own_words(self) -> None:
        where = self.initialise()["types"]["job"]
        node = self.job(where, title="Bracket")["node"]
        theirs = self.initialise(("job_2", ("title",)), app_id="other_app")["types"]["job_2"]
        their_record = self.job(theirs, title="Theirs")["node"]
        here = {"sandbox_id": SANDBOX}
        for action, body, more, word in (
            ("rename_node", {**here, "node": node}, {}, "no host makes the write"),
            ("define_record_type", {**here, "parent_node": where}, {}, "no host makes the write"),
            ("delete_instance", {**here, "node": node}, {"writes": apps.WRITES[:2]},
             "does not declare the write app/delete_instance"),
            ("create_instance", {"sandbox_id": "system", "type_node": where}, {}, "is opened on sandbox"),
            ("create_instance", {"type_node": where}, {}, "is opened on sandbox"),
            ("create_instance", {**here, "type_node": theirs}, {}, "is not a record type"),
            ("create_instance", {**here, "type_node": "1-3"}, {}, "is not a record type"),
            ("create_instance", here, {}, "no type_node"),
            ("save_instance", {**here, "node": their_record}, {}, "is not a record of a type"),
            ("delete_instance", {**here, "node": where}, {}, "is not a record of a type"),
            ("save_instance", here, {}, "no node"),
            ("save_instance", {**here, "node": node}, {"sandbox": ""}, "is opened on sandbox"),
        ):
            with self.subTest(action=action, body=body, more=more):
                self.assertIn(word, self.refusal(action, body, **more))


if __name__ == "__main__":
    unittest.main()
