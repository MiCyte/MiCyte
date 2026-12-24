"""An app carries one version file, and a host opens it only where it was built to run (2026-11-26).

The operator, 2026-11-26: every app carries "some kind of versioning method using a single
file" — the hash of the archetypes its datum documents are built against, the UI surface it is
made for and its version, and the engine version it is developed for; "the main thing likely to
change more frequently is the datum doc resources". So an app is refused where an archetype it
pins differs, and not where one it never touches does; the library's one digest is a notice,
never a refusal. And an app writes only through the shell, to a route it declares, into a
sandbox it is configured for (``micyte.ui.app_frame.write_refusal``; the host's half is
``fnd_app/tests/unit/test_a_framed_app_writes_only_where_it_is_configured.py``).
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import micyte
from micyte.ui.app_frame import (
    APP_WRITE_PREFIX,
    FramedExtension,
    FrameRefused,
    frame_response,
    manifest_entries,
    write_refusal,
)
from micyte.ui.app_version import (
    SCHEMA,
    AppVersionError,
    engine_line,
    library_digest,
    library_moved,
    parse_app_version,
    version_refusals,
)
from micyte.ui.envelope import PORTAL_RUNTIME_ENVELOPE_SCHEMA

A, B = "a" * 64, "b" * 64
SURFACE = PORTAL_RUNTIME_ENVELOPE_SCHEMA


def _file(**over) -> dict:
    return {"schema": SCHEMA, "app_id": "board", "version": "1.2.0", "ui_surface": SURFACE,
            "engine": engine_line(micyte.__version__), "archetypes": {"natural_entity": A},
            "archetype_library": library_digest({"natural_entity": A, "legal_entity": B}), **over}


class TheVersionFile(unittest.TestCase):
    def test_it_is_read_whole_or_refused_by_name(self) -> None:
        app = parse_app_version(_file())
        self.assertEqual((app.app_id, app.version, dict(app.archetypes)),
                         ("board", "1.2.0", {"natural_entity": A}))
        for bad, why in (({"schema": "x"}, "not a micyte.app.v1"), ({"ui_surface": ""}, "names no ui_surface"),
                         ({"engine": "0.6.0"}, "not major.minor"),
                         ({"archetypes": {"natural_entity": "short"}}, "not pinned by a document hash"),
                         ({"archetype_library": "x"}, "not a sha256")):
            with self.subTest(bad=bad), self.assertRaisesRegex(AppVersionError, why):
                parse_app_version(_file(**bad))

    def test_an_app_opens_where_what_it_pins_is_held(self) -> None:
        app = parse_app_version(_file())
        held = {"natural_entity": A, "legal_entity": B}
        self.assertEqual(version_refusals(app, held_archetypes=held, ui_surfaces=(SURFACE,),
                                          engine=micyte.__version__), [])

    def test_a_changed_archetype_it_reads_refuses_it_and_one_it_does_not_never_does(self) -> None:
        app = parse_app_version(_file())
        moved = version_refusals(app, held_archetypes={"natural_entity": B}, ui_surfaces=(SURFACE,),
                                 engine=micyte.__version__)
        self.assertEqual(moved, [f"archetype 'natural_entity' is {B[:12]}… here and the app was "
                                 f"built against {A[:12]}…"])
        gone = version_refusals(app, held_archetypes={}, ui_surfaces=(SURFACE,), engine=micyte.__version__)
        self.assertIn("which this library does not hold", gone[0])
        # Another archetype moved: the app still opens, and the library digest says it moved.
        held = {"natural_entity": A, "legal_entity": A}
        self.assertEqual(version_refusals(app, held_archetypes=held, ui_surfaces=(SURFACE,),
                                          engine=micyte.__version__), [])
        self.assertTrue(library_moved(app, held))
        self.assertFalse(library_moved(app, {"natural_entity": A, "legal_entity": B}))

    def test_a_surface_or_an_engine_line_it_was_not_made_for_refuses_it(self) -> None:
        app = parse_app_version(_file(engine="0.5"))
        out = version_refusals(app, held_archetypes={"natural_entity": A}, ui_surfaces=("other.v2",),
                               engine="0.6.3")
        self.assertEqual(len(out), 2, out)
        self.assertIn(f"made for the {SURFACE!r} surface", out[0])
        self.assertIn("developed for engine 0.5 and this host runs 0.6.3", out[1])
        self.assertEqual(version_refusals(parse_app_version(_file(engine="0.6")),
                                          held_archetypes={"natural_entity": A}, ui_surfaces=(SURFACE,),
                                          engine="0.6.9"), [], "a patch release keeps the line")


class TheFrameIsRefusedWithoutIt(unittest.TestCase):
    def setUp(self) -> None:
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.root = Path(self.dir.name)
        (self.root / "board.js").write_text("MyCiteApp.register('board', function () {});\n",
                                            encoding="utf-8")
        self.board = FramedExtension(extension_id="board", label="Board", containers=("board",),
                                     directory=str(self.root), script="board.js",
                                     package_id="boards", writes=("notes/save_note",))

    def test_no_file_no_frame(self) -> None:
        status, body, headers = frame_response((self.board,), "board")
        self.assertEqual(status, 409)
        self.assertIn("has no app.json", body)
        self.assertNotIn("Content-Security-Policy", headers)

    def test_the_hosts_refusals_are_named_in_place_of_the_app(self) -> None:
        (self.root / "app.json").write_text(json.dumps(_file()), encoding="utf-8")
        status, body, _ = frame_response((self.board,), "board",
                                         refusals=lambda v: ["archetype 'natural_entity' moved"])
        self.assertEqual(status, 409)
        self.assertIn("Board 1.2.0 cannot open here:\n- archetype 'natural_entity' moved", body)
        status, body, _ = frame_response((self.board,), "board", refusals=lambda v: [])
        self.assertEqual(status, 200)
        self.assertIn("MyCiteApp.register", body)


class AnAppWritesOnlyWhatItDeclaresWhereItIsConfigured(unittest.TestCase):
    def setUp(self) -> None:
        self.board = FramedExtension(extension_id="board", label="Board", containers=("board",),
                                     directory=".", script="board.js", package_id="boards",
                                     writes=("notes/save_note",))

    def test_the_shell_is_told_which_writes_it_may_make(self) -> None:
        (entry,) = manifest_entries((self.board,))
        self.assertEqual(entry["writes"], ["notes/save_note"])

    def test_each_condition_refuses_on_its_own(self) -> None:
        path = APP_WRITE_PREFIX + "notes/save_note"
        self.assertEqual(write_refusal(self.board, path=path, sandbox_id="box",
                                       configured_sandboxes=("box",)), "")
        self.assertIn("does not declare the write",
                      write_refusal(self.board, path=APP_WRITE_PREFIX + "notes/delete_note",
                                    sandbox_id="box", configured_sandboxes=("box",)))
        self.assertIn("not configured for sandbox 'other'",
                      write_refusal(self.board, path=path, sandbox_id="other",
                                    configured_sandboxes=("box",)))
        self.assertIn("not configured for sandbox '(none)'",
                      write_refusal(self.board, path=path, sandbox_id="", configured_sandboxes=("box",)))
        self.assertIn("does not frame", write_refusal(None, path=path, sandbox_id="box",
                                                      configured_sandboxes=("box",)))

    def test_a_write_is_a_declared_route_of_a_named_package(self) -> None:
        with self.assertRaisesRegex(FrameRefused, "not family/action"):
            FramedExtension(extension_id="x", label="x", containers=("a",), directory=".",
                            script="a.js", package_id="p", writes=("../shell",))
        with self.assertRaisesRegex(FrameRefused, "names no package"):
            FramedExtension(extension_id="x", label="x", containers=("a",), directory=".",
                            script="a.js", writes=("notes/save_note",))


if __name__ == "__main__":
    unittest.main()
