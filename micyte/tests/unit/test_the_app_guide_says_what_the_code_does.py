"""``docs/wiki/85-writing-an-app.md`` is read against the code.

The page is what somebody outside this repository writes an app from, with an assistant
that has nothing else. A page like that is only as good as it is true, so each thing it
states that the code also states is compared here: the two files ``app new`` writes, the
payload a frame is handed, the three writes and their bodies, the bridge's functions, the
commands, and every limit it gives as a number.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from micyte import __version__
from micyte.core.datum_ops import field_registry as fr
from micyte.core.datum_ops.record_spec import FIELD_CHARS
from micyte.core.datum_semantics.engine import IDENTITY_POLICY_TOKEN
from micyte.engine import Engine, actions, apps, provision
from micyte.engine.local_domain import write as tree
from micyte.ui import STATIC_DIR, app_archive, app_dev, app_frame
from micyte.ui.__main__ import main as ui_main
from micyte.ui.app_version import engine_line, parse_app_version
from micyte.ui.envelope import PORTAL_RUNTIME_ENVELOPE_SCHEMA

GUIDE = Path(__file__).resolve().parents[3] / "docs" / "wiki" / "85-writing-an-app.md"
APP = "fab_jobs"
_CLAIMS = contextlib.ExitStack()


def setUpModule() -> None:
    _CLAIMS.enter_context(fr.instance_namespaces_isolated())


def tearDownModule() -> None:
    _CLAIMS.close()


def blocks(kind: str) -> list[str]:
    return re.findall(r"```" + kind + r"\n(.*?)```", GUIDE.read_text(encoding="utf-8"), re.S)


def said(schema: str) -> dict:
    """The page's one JSON block of that schema."""
    found = [json.loads(text) for text in blocks("json") if f'"schema": "{schema}"' in text]
    assert len(found) == 1, (schema, len(found))
    return found[0]


@unittest.skipUnless(GUIDE.is_file(), "the documentation is not beside this checkout")
class TheGuide(unittest.TestCase):
    def setUp(self) -> None:
        self.text = GUIDE.read_text(encoding="utf-8")
        tmp = tempfile.TemporaryDirectory(prefix="micyte_app_guide_")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_its_two_files_are_the_ones_app_new_writes(self) -> None:
        app_dev.new(self.root / APP, app_id=APP)
        for name, schema in (("app.json", "micyte.app.v1"),
                             ("declaration.json", app_archive.SCHEMA)):
            with self.subTest(file=name):
                made = json.loads((self.root / APP / name).read_text(encoding="utf-8"))
                self.assertEqual(said(schema), made)
        version = parse_app_version(said("micyte.app.v1"))
        self.assertEqual(version.engine, engine_line(__version__))
        self.assertEqual(version.ui_surface, PORTAL_RUNTIME_ENVELOPE_SCHEMA)
        declared = app_archive.parse_declaration(said(app_archive.SCHEMA))
        self.assertEqual(declared.writes, apps.WRITES)

    def test_its_payload_is_the_one_a_frame_is_handed(self) -> None:
        declared = app_archive.parse_declaration(said(app_archive.SCHEMA))
        with mock.patch.dict(os.environ, {IDENTITY_POLICY_TOKEN: "mss_binary_v4"}):
            provision.init_store(self.root / "home.sqlite3", title="Home", draft_base=True)
            store = Engine.open(self.root / "home.sqlite3").store
            provision.enrol(store, sandbox=APP, title=APP, manager=True)
            placed = apps.initialise(store, sandbox_id=APP, app_id=APP, records=declared.records)
            made = tree.create_instance(
                store, sandbox_id=APP, type_node=placed["types"]["fab_jobs_job"],
                fields={"title": "Bracket v2", "machine": "Ender 3", "status": "queued"})
            self.assertTrue(made["ok"], made)
            handed = apps.handed(store, sandbox_id=APP, app_id=APP,
                                 container=declared.containers[0], records=declared.records,
                                 title="Fab jobs", version="0.1.0", can_write=True)
        self.assertEqual(said(apps.PAYLOAD_SCHEMA), handed)
        for key in handed:
            if key not in ("schema", "container", "title", "records"):
                self.assertIn(f"| `{key}", self.text, f"the table does not explain {key}")

    def test_the_writes_it_shows_are_the_three_and_their_bodies_are_the_verbs(self) -> None:
        shown: dict[str, set[str]] = {}
        for text in blocks("js"):
            for action, body in re.findall(
                    r'MyCiteApp\.write\("app/([a-z_]+)",\s*\{(.*?)\n\}\)', text, re.S):
                shown[action] = set(re.findall(r"^\s{2}([a-z_]+):", body, re.M))
        self.assertEqual(set(shown), set(apps.ACTIONS))
        for action, keys in shown.items():
            with self.subTest(action=action):
                verb = {argument.body_key for argument in actions.get(action).arguments}
                # A save and a delete also say what the page last read of the record.
                read = set() if action == "create_instance" else {apps.WAS}
                self.assertEqual(keys - {"sandbox_id"}, verb | read)
                self.assertIn("sandbox_id", keys)
        example = (GUIDE.parents[2] / "micyte/ui/app_example/app.js").read_text(encoding="utf-8")
        self.assertEqual(example.count(f"{apps.WAS}: row.fields"), 2,
                         "the app `app new` copies does not send what it last read")
        self.assertEqual(set(re.findall(r'"(app/[a-z_]+)"', self.text)), set(apps.WRITES))

    def test_the_bridges_functions_are_the_ones_it_lists(self) -> None:
        bridge = (STATIC_DIR / app_frame.BRIDGE_SCRIPT).read_text(encoding="utf-8")
        inner = bridge[bridge.index("window.MyCiteApp = {"):bridge.index('post({ type: "ready" })')]
        has = set(re.findall(r"^\s{6}([a-z]+): function", inner, re.M))
        self.assertEqual(has, {"register", "write", "open"})
        self.assertEqual(set(re.findall(r"\| `MyCiteApp\.([a-z]+)\(", self.text)), has)
        self.assertEqual(set(re.findall(r"MyCiteApp\.([a-z]+)\(", self.text)), has)
        self.assertIn(f"up to {re.search(r'MAX_HEIGHT = ([0-9]+)', bridge).group(1)} pixels",
                      self.text)

    def test_every_limit_it_gives_is_the_codes(self) -> None:
        for sentence in (
            f"at most {FIELD_CHARS} characters",
            f"A value over {FIELD_CHARS} characters",
            f"A field is {FIELD_CHARS} plain characters",
            f"at most {app_archive.MAX_RECORD_TYPES}.",
            f"At most {app_archive.MAX_RECORD_FIELDS} fields",
            f"{app_archive.MAX_SUMMARY} characters at most",
            f"one line, {app_archive.MAX_TITLE} characters at most",
            f"{app_archive.MAX_APP_ID} characters at most",
            f"at most {app_archive.MAX_PACKED >> 20} MiB",
        ):
            with self.subTest(sentence=sentence):
                self.assertIn(sentence, self.text)
        self.assertEqual(app_archive.MAX_MEMBERS, 4)
        self.assertIn("at most four members", self.text)

    def test_what_it_says_the_frame_will_not_do_is_the_frames_policy(self) -> None:
        policy = app_frame.frame_policy("n")
        for held in ("default-src 'none'", "connect-src 'none'", "form-action 'none'",
                     "img-src data: blob:", "sandbox allow-scripts"):
            self.assertIn(held, policy)
        self.assertNotIn("allow-forms", policy)
        self.assertNotIn("allow-same-origin", policy)
        self.assertNotIn("unsafe-eval", policy)
        for refused in ("</script", "</style"):
            self.assertIn(f"`{refused}`", self.text)
        self.assertTrue(app_frame.inline_refusal("app.js", 'var x = "</SCRIPT>";'))
        self.assertTrue(app_frame.inline_refusal("app.css", "a{} </Style>"))

    def test_every_command_it_gives_is_one_the_package_has(self) -> None:
        shown = set(re.findall(r"python -m micyte\.ui app ([a-z]+)", self.text))
        self.assertEqual(shown, {"new", "check", "serve", "payload", "pack"})
        for verb in shown:
            out = io.StringIO()
            with self.subTest(verb=verb), contextlib.redirect_stdout(out), \
                    self.assertRaises(SystemExit) as left:
                ui_main(["app", verb, "--help"])
            self.assertEqual(left.exception.code, 0)
            if verb == "serve":
                for flag in ("--db", "--sandbox", "--host", "--port"):
                    self.assertIn(flag, out.getvalue())
                    self.assertIn(f"`{flag}`", self.text)

    def test_the_example_it_points_at_is_where_it_says(self) -> None:
        self.assertIn("`micyte/ui/app_example/`", self.text)
        self.assertEqual(app_dev.EXAMPLE_DIR.name, "app_example")
        self.assertTrue((app_dev.EXAMPLE_DIR / "app.js").is_file())


if __name__ == "__main__":
    unittest.main()
