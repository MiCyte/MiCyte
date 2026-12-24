"""``python -m micyte.ui app``: a directory is made as a working app, everything a host
would refuse of it is said on the developer's machine, and it packs to the one file a host
keeps (``micyte.ui.app_dev``).
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from micyte import __version__
from micyte.core.datum_ops import field_registry as fr
from micyte.engine import apps
from micyte.ui import app_archive, app_dev
from micyte.ui.__main__ import main as ui_main
from micyte.ui.app_version import engine_line

_CLAIMS = contextlib.ExitStack()


def setUpModule() -> None:
    _CLAIMS.enter_context(fr.instance_namespaces_isolated())
    # A command that opens a store takes the store's identity policy for its process
    # (`_adopt_store_policy`). Here the process is the suite's, so it is given back.
    _CLAIMS.enter_context(mock.patch.dict(os.environ))


def tearDownModule() -> None:
    _CLAIMS.close()


def run(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = ui_main(list(argv))
    return code, out.getvalue(), err.getvalue()


class Directory(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="micyte_app_dir_")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.app = self.root / "fab_jobs"

    def made(self) -> Path:
        self.assertEqual(run("app", "new", str(self.app))[0], 0)
        return self.app

    def edit(self, name: str, change) -> None:
        path = self.app / name
        said = json.loads(path.read_text(encoding="utf-8"))
        change(said)
        path.write_text(json.dumps(said), encoding="utf-8")


class TheExampleThePackageShips(unittest.TestCase):
    def test_it_is_an_app_a_host_of_this_engine_opens(self) -> None:
        problems, notes = app_dev.check(app_dev.EXAMPLE_DIR)
        self.assertEqual((problems, notes), ([], []))
        declared = app_archive.declaration(app_dev.EXAMPLE_DIR)
        self.assertEqual(declared.app_id, app_dev.EXAMPLE_ID)
        self.assertEqual(set(declared.writes), set(apps.WRITES))
        self.assertEqual(app_archive.read_archive(app_archive.pack(app_dev.EXAMPLE_DIR))
                         .declaration, declared)

    def test_its_script_uses_only_what_the_bridge_has(self) -> None:
        import re

        script = (app_dev.EXAMPLE_DIR / "app.js").read_text(encoding="utf-8")
        self.assertEqual(set(re.findall(r"MyCiteApp\.([a-z]+)\(", script)), {"register", "write"})
        self.assertEqual(set(re.findall(r'MyCiteApp\.write\(\s*"([a-z_/]+)"', script)),
                         set(apps.WRITES))
        for never in ("innerHTML", "fetch(", "XMLHttpRequest", "localStorage", "document.cookie"):
            self.assertNotIn(never, script)


class MadeCheckedPacked(Directory):
    def test_new_makes_a_working_app_under_the_id_it_is_given(self) -> None:
        code, out, _err = run("app", "new", str(self.app))
        self.assertEqual(code, 0)
        self.assertIn("app.css, app.js, app.json, declaration.json", out)
        declared = app_archive.declaration(self.app)
        self.assertEqual(declared.app_id, "fab_jobs")
        self.assertEqual(declared.containers, ("fab_jobs",))
        self.assertEqual([name for name, _fields in declared.records], ["fab_jobs_job"])
        version = json.loads((self.app / "app.json").read_text(encoding="utf-8"))
        self.assertEqual(version["engine"], engine_line(__version__))
        self.assertNotIn(app_dev.EXAMPLE_ID, (self.app / "app.js").read_text(encoding="utf-8"))
        code, out, err = run("app", "check", str(self.app))
        self.assertEqual((code, err), (0, ""))
        self.assertIn("would open this app", out)

    def test_new_writes_over_nothing_and_takes_only_an_id_a_tree_keeps(self) -> None:
        self.made()
        code, _out, err = run("app", "new", str(self.app))
        self.assertEqual(code, 1)
        self.assertIn("already there", err)
        code, _out, err = run("app", "new", str(self.root / "x"), "--id", "Fab-Jobs")
        self.assertEqual(code, 1)
        self.assertIn("is not an app id", err)
        self.assertFalse((self.root / "x").exists())

    def test_pack_writes_the_one_file_and_says_its_hash(self) -> None:
        self.made()
        code, out, _err = run("app", "pack", str(self.app))
        self.assertEqual(code, 0)
        packed = self.root / "fab_jobs-0.1.0.zip"
        blob = packed.read_bytes()
        self.assertIn(hashlib.sha256(blob).hexdigest(), out)
        read = app_archive.read_archive(blob)
        self.assertEqual(read.declaration, app_archive.declaration(self.app))
        self.assertEqual(blob, app_archive.pack(self.app), "the same directory, the same bytes")

    def test_payload_prints_what_the_frame_is_handed_on_a_store_made_beside_it(self) -> None:
        self.made()
        code, out, err = run("app", "payload", str(self.app))
        self.assertEqual(code, 0, err)
        handed = json.loads(out)
        self.assertEqual(handed["schema"], apps.PAYLOAD_SCHEMA)
        self.assertEqual(handed["sandbox"]["id"], "fab_jobs")
        self.assertTrue(handed["records"]["fab_jobs_job"]["type_node"])
        self.assertEqual(handed["problems"], [])
        self.assertTrue((self.root / "fab_jobs.dev.db").is_file())
        self.assertIn("made the record type 'fab_jobs_job'", err)
        code, out, err = run("app", "payload", str(self.app))
        self.assertEqual((code, err), (0, ""), "said again it makes nothing")

    def test_each_thing_a_host_would_refuse_is_said_and_nothing_is_packed(self) -> None:
        def engine(said): said["engine"] = "9.9"
        def surface(said): said["ui_surface"] = "somebody.elses.surface"
        def other_id(said): said["app_id"] = "another_app"
        def write(said): said["writes"] = ["notes/save_note"]
        def reserved(said): said["records"] = [{"type": "contacts", "fields": ["name"]}]
        def kind(said): said["containers"] = ["record_table"]
        def missing(said): said["script"] = "gone.js"
        def unknown(said): said["server"] = "run_me.py"

        for name, change, word in (
            ("app.json", engine, "developed for engine 9.9"),
            ("app.json", surface, "does not serve"),
            ("app.json", other_id, "says the app is"),
            ("declaration.json", write, "no host makes the write 'notes/save_note'"),
            ("declaration.json", reserved, "'contacts' cannot be declared"),
            ("declaration.json", kind, "record_table"),
            ("declaration.json", missing, "gone.js"),
            ("declaration.json", unknown, "'server'"),
        ):
            with self.subTest(change=change.__name__), tempfile.TemporaryDirectory() as tmp:
                self.app = Path(tmp) / "fab_jobs"
                self.made()
                self.edit(name, change)
                code, _out, err = run("app", "check", str(self.app))
                self.assertEqual(code, 1)
                self.assertIn(word, err)
                code, _out, err = run("app", "pack", str(self.app))
                self.assertEqual(code, 1)
                self.assertEqual(list(Path(tmp).glob("*.zip")), [])

    def test_a_script_that_would_end_its_own_tag_is_refused(self) -> None:
        self.made()
        script = self.app / "app.js"
        script.write_text(script.read_text(encoding="utf-8") + '\nvar x = "</script>";\n',
                          encoding="utf-8")
        code, _out, err = run("app", "check", str(self.app))
        self.assertEqual(code, 1)
        self.assertIn("would end its inline tag", err)

    def test_what_is_not_refused_and_probably_not_meant_is_a_note(self) -> None:
        self.made()
        (self.app / "app.js").write_text("// nothing registered\n", encoding="utf-8")
        code, out, err = run("app", "check", str(self.app))
        self.assertEqual((code, err), (0, ""))
        self.assertIn('note: app.js never calls MyCiteApp.register("fab_jobs", ...)', out)

    def test_a_directory_that_is_not_one_is_said(self) -> None:
        code, _out, err = run("app", "check", str(self.root / "nowhere"))
        self.assertEqual(code, 1)
        self.assertIn("is not a directory", err)


if __name__ == "__main__":
    unittest.main()
