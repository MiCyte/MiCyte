"""An app is kept as one file, and that file is read narrowly (``micyte.ui.app_archive``).

A zip from somebody else is bytes nobody here wrote. The reader admits exactly what the app
frame can use (a version file, a declaration, one script, at most one stylesheet, flat
names) and refuses everything else by name; it runs none of it. Each refusal below is a zip
made to break that one rule and no other.
"""

from __future__ import annotations

import ast
import contextlib
import hashlib
import io
import json
import os
import tempfile
import tracemalloc
import unittest
import warnings
import zipfile
import zlib
from pathlib import Path

from micyte.ui import app_archive, app_frame
from micyte.ui.app_archive import ArchiveRefused

VERSION = {"schema": "micyte.app.v1", "app_id": "board", "version": "1.0.0",
           "ui_surface": "micyte.test.surface.v1", "engine": "0.6"}
DECLARATION = {"schema": app_archive.SCHEMA, "app_id": "board",
               "summary": "A board of columns.", "containers": ["board_columns"],
               "script": "board.js", "stylesheet": "board.css"}
SCRIPT = b"MyCiteApp.register('board_columns', function (payload, mount) {});\n"
STYLE = b"main { font: inherit; }\n"


def members(*, version: dict | None = None, declaration: dict | None = None,
            **files: bytes) -> dict[str, bytes]:
    """The four members of a sound archive, with any of them replaced. A member named in
    ``files`` with ``None`` is left out; ``board_js`` reads as ``board.js``."""
    out = {"app.json": json.dumps(version or VERSION).encode(),
           "declaration.json": json.dumps(declaration or DECLARATION).encode(),
           "board.js": SCRIPT, "board.css": STYLE}
    for key, data in files.items():
        name = key if "." in key else ".".join(key.rsplit("_", 1))
        if data is None:
            out.pop(name, None)
        else:
            out[name] = data
    return out


def zipped(files: dict[str, bytes], *, shape=None, method: int = zipfile.ZIP_DEFLATED) -> bytes:
    """A zip of ``files`` as they are given, with no rule applied. ``shape`` may change a
    member's ``ZipInfo`` before it is written."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        for name, data in files.items():
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = method
            if shape is not None:
                shape(info)
            archive.writestr(info, data)
    return out.getvalue()


def rewritten(blob: bytes, name: str, *, local: int, central: int, width: int, change) -> bytes:
    """``blob`` with one field of ``name``'s two headers changed in place: the field
    ``width`` bytes wide at ``local`` in its local header and at ``central`` in its entry
    of the directory. For what the zip writer will not write."""
    out = bytearray(blob)
    seen = 0
    for signature, at, names_at in ((b"PK\x03\x04", local, 30), (b"PK\x01\x02", central, 46)):
        start = 0
        while (found := out.find(signature, start)) != -1:
            if out[found + names_at:found + names_at + len(name)] == name.encode():
                was = int.from_bytes(out[found + at:found + at + width], "little")
                out[found + at:found + at + width] = change(was).to_bytes(width, "little")
                seen += 1
            start = found + 4
    assert seen == 2, f"{name}: {seen} header(s) rewritten, expected its two"
    return bytes(out)


def app_directory(root: Path, **changes) -> Path:
    """An app's directory, as its author keeps it."""
    root.mkdir()
    for name, data in members(**changes).items():
        (root / name).write_bytes(data)
    return root


def declared(**changes) -> dict:
    return {**DECLARATION, **changes}


class _Scratch(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="micyte_app_archive_")
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def refused(self, blob: bytes, said: str) -> None:
        with self.assertRaises(ArchiveRefused) as caught:
            app_archive.read_archive(blob)
        self.assertIn(said, str(caught.exception))


class Packing(_Scratch):
    def test_a_directory_packs_to_the_same_bytes_each_time_and_reads_back(self) -> None:
        app = app_directory(self.tmp / "board")
        (app / "README.md").write_text("for its author; not part of the app\n")
        blob = app_archive.pack(app)
        self.assertEqual(app_archive.pack(app), blob)
        os.utime(app / "board.js", (1, 1))
        self.assertEqual(app_archive.pack(app), blob, "when a file was touched is not the app")
        read = app_archive.read_archive(blob)
        self.assertEqual(dict(read.files), members())
        self.assertEqual((read.version.app_id, read.version.version), ("board", "1.0.0"))
        self.assertEqual(read.declaration, app_archive.Declaration(
            app_id="board", containers=("board_columns",), script="board.js",
            stylesheet="board.css", summary="A board of columns."))
        self.assertEqual((read.digest, read.packed),
                         (hashlib.sha256(blob).hexdigest(), len(blob)))

    def test_an_app_without_a_stylesheet_is_three_members(self) -> None:
        app = app_directory(self.tmp / "board", declaration=declared(stylesheet=""),
                            board_css=None)
        self.assertEqual(sorted(app_archive.read_archive(app_archive.pack(app)).files),
                         ["app.json", "board.js", "declaration.json"])

    def test_a_directory_that_is_not_an_app_is_not_packed(self) -> None:
        cases = {
            "no version file": (dict(app_json=None), "app.json is not a file"),
            "no declaration": (dict(declaration_json=None), "declaration.json is not a file"),
            "the script it names is not there": (dict(board_js=None), "board.js is not a file"),
            "a declaration the frame would refuse": (
                dict(declaration=declared(writes=["not a route"])), "is not family/action"),
            "a script too large to carry": (
                dict(board_js=b" " * (app_archive.MAX_MEMBER + 1)), "holds more than"),
            # These two are found only by reading back what was packed.
            "a script that would end its tag": (
                dict(board_js=b"var a = '</script>';"), "would end its inline tag"),
            "a version file for another app": (
                dict(version={**VERSION, "app_id": "other"}), "says the app is"),
        }
        for what, (changes, said) in cases.items():
            with self.subTest(what), self.assertRaises(ArchiveRefused) as caught:
                app_archive.pack(app_directory(self.tmp / what.replace(" ", "_"), **changes))
            self.assertIn(said, str(caught.exception))

    def test_a_linked_file_is_not_followed(self) -> None:
        app = app_directory(self.tmp / "board", board_js=None)
        outside = self.tmp / "elsewhere.js"
        outside.write_bytes(SCRIPT)
        try:
            (app / "board.js").symlink_to(outside)
        except (OSError, NotImplementedError):
            self.skipTest("this file system makes no links")
        with self.assertRaises(ArchiveRefused) as caught:
            app_archive.pack(app)
        self.assertIn("board.js is not a file in the directory", str(caught.exception))


class WhatTheZipMayHold(_Scratch):
    def test_bytes_that_are_not_an_apps_zip(self) -> None:
        self.refused(b"not a zip", "not a zip file")
        self.refused(b"\0" * (app_archive.MAX_PACKED + 1), "an app's is at most")
        with self.assertRaises(ArchiveRefused):
            app_archive.read_archive("a path, not bytes")  # type: ignore[arg-type]

    def test_a_fifth_member(self) -> None:
        self.refused(zipped(members(extra_json=b"{}")), "holds 5 members")

    def test_a_name_that_is_not_flat_and_lower_case(self) -> None:
        for name in ("js/board.js", "../board.js", "/board.js", "Board.js", "board.JS",
                     "board.txt", "board.js/", ".js", "board..js", "b\\board.js"):
            files = members(board_js=None)
            files[name] = SCRIPT
            with self.subTest(name=name):
                self.refused(zipped(files), "is not a flat lower-case")

    def test_a_name_that_is_there_twice(self) -> None:
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as archive, warnings.catch_warnings():
            warnings.simplefilter("ignore")
            archive.writestr("app.json", b"{}")
            archive.writestr("app.json", b"{}")
        self.refused(out.getvalue(), "app.json is in the zip twice")

    def test_a_member_that_is_not_plain_bytes(self) -> None:
        def linked(info: zipfile.ZipInfo) -> None:
            if info.filename == "board.js":
                info.create_system = 3
                info.external_attr = 0o120777 << 16

        self.refused(rewritten(zipped(members()), "board.js", local=6, central=8, width=2,
                               change=lambda flags: flags | 0x1), "board.js is encrypted")
        self.refused(zipped(members(), shape=linked), "board.js is a link")
        self.refused(zipped(members(), method=zipfile.ZIP_BZIP2),
                     "compressed in a way this reader does not open")

    def test_a_member_larger_than_a_member_may_be(self) -> None:
        blob = zipped(members(board_js=b"\0" * (app_archive.MAX_MEMBER + 1)))
        self.assertLess(len(blob), app_archive.MAX_PACKED, "small packed: the zip itself passes")
        self.refused(blob, "board.js says it holds")

    def test_a_member_is_not_unpacked_past_the_limit_whatever_it_says(self) -> None:
        """A megabyte of deflate can hold a gigabyte, and what a member says it holds is
        the zip's own claim. This script says it is as long as SCRIPT and holds 48 MiB;
        reading it must not unpack that to find out."""
        said = len(SCRIPT)
        blob = zipped(members(board_js=b"\0" * (48 << 20)))
        self.assertLess(len(blob), app_archive.MAX_PACKED)
        blob = rewritten(blob, "board.js", local=22, central=24, width=4, change=lambda _: said)
        blob = rewritten(blob, "board.js", local=14, central=16, width=4,
                         change=lambda _: zlib.crc32(b"\0" * said))
        tracemalloc.start()
        try:
            with contextlib.suppress(ArchiveRefused):
                app_archive.read_archive(blob)
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        self.assertLess(peak, 4 * app_archive.MAX_MEMBER)

    def test_a_member_that_holds_another_length_than_it_says(self) -> None:
        """What a member says it holds is the zip's own claim, so it is counted as it is
        read: one that says less than it holds, or more, is refused."""
        for wrong in (-5, 5):
            blob = rewritten(zipped(members(), method=zipfile.ZIP_STORED), "board.js",
                             local=22, central=24, width=4, change=lambda said, w=wrong: said + w)
            with self.subTest(says=wrong), self.assertRaises(ArchiveRefused) as caught:
                app_archive.read_archive(blob)
            self.assertIn("board.js", str(caught.exception))

    def test_the_two_files_every_app_carries(self) -> None:
        self.refused(zipped(members(app_json=None)), "holds no app.json")
        self.refused(zipped(members(declaration_json=None)), "holds no declaration.json")
        self.refused(zipped(members(app_json=b"{not json")), "app.json is not JSON")
        self.refused(zipped(members(app_json=b"\xff\xfe")), "app.json is not JSON")
        self.refused(zipped(members(version={**VERSION, "schema": "another"})),
                     "app.json not a micyte.app.v1 file")
        self.refused(zipped(members(version={**VERSION, "app_id": "other"})),
                     "says the app is 'board' and app.json says 'other'")

    def test_what_a_declaration_may_say(self) -> None:
        cases = {
            "another schema": (declared(schema="micyte.app.declaration.v0"), "not a micyte.app.declaration.v1 file"),
            "a field the schema does not hold": (declared(author="Somebody"), "says 'author'"),
            "a title of two lines": (declared(title="Board\nof jobs"), "title is not one line"),
            "no app id": (declared(app_id=""), "names no app_id"),
            "an id that is not lower case": (declared(app_id="Board"), "app_id 'Board' is not lower-case words"),
            "an id a tree would fold": (declared(app_id="board__app"), "app_id 'board__app' is not lower-case words"),
            "an id a tree would trim": (declared(app_id="board_"), "app_id 'board_' is not lower-case words"),
            "an id longer than a label": (declared(app_id="b" * (app_archive.MAX_APP_ID + 1)), "characters at most"),
            "no container": (declared(containers=[]), "draws no container"),
            "containers that are not a list": (declared(containers="board_columns"), "containers is not a list"),
            "a container named twice": (declared(containers=["a", "a"]), "containers names one thing twice"),
            "a container that is not a token": (declared(containers=["Board Columns"]), "container 'Board Columns'"),
            "no script": (declared(script=""), "script '' is not a flat lower-case .js"),
            "a script that is not a script": (declared(script="board.css"), "is not a flat lower-case .js"),
            "a script in a folder": (declared(script="js/board.js"), "is not a flat lower-case .js"),
            "a stylesheet that is not one": (declared(stylesheet="board.js"), "is not a flat lower-case .css"),
            "a write that is not a route": (declared(writes=["../../etc"]), "is not family/action"),
            "a summary of two lines": (declared(summary="one\ntwo"), "summary is not one line"),
            "a summary too long for a card": (declared(summary="x" * (app_archive.MAX_SUMMARY + 1)),
                                              "summary is not one line"),
        }
        for what, (declaration, said) in cases.items():
            with self.subTest(what):
                self.refused(zipped(members(declaration=declaration)), said)

    def test_only_what_the_declaration_names(self) -> None:
        self.refused(zipped(members(board_css=None)), "holds no board.css, which its declaration names")
        self.refused(zipped(members(board_js=None)), "holds no board.js, which its declaration names")
        self.refused(zipped(members(declaration=declared(stylesheet=""))),
                     "holds board.css, which its declaration does not name")

    def test_a_file_the_frame_could_not_carry_inline(self) -> None:
        self.refused(zipped(members(board_js=b"\xff\xfe\x00")), "board.js is not UTF-8 text")
        self.refused(zipped(members(board_js=b"var a = '</SCRIPT>';")), "would end its inline tag")
        self.refused(zipped(members(board_css=b"a::after { content: '</style>'; }")),
                     "would end its inline tag")

    def test_writes_are_carried_as_declared_and_name_their_app(self) -> None:
        blob = zipped(members(declaration=declared(writes=["notes/save_note"])))
        self.assertEqual(app_archive.read_archive(blob).declaration.writes, ("notes/save_note",))


class Unpacking(_Scratch):
    def test_the_members_are_written_into_a_directory_of_their_own(self) -> None:
        blob = zipped(members())
        read = app_archive.unpack(blob, self.tmp / "board")
        self.assertEqual({p.name: p.read_bytes() for p in (self.tmp / "board").iterdir()},
                         members())
        self.assertEqual(read.digest, hashlib.sha256(blob).hexdigest())

    def test_a_directory_that_is_already_there_is_left_as_it_is(self) -> None:
        there = self.tmp / "board"
        there.mkdir()
        (there / "kept.txt").write_text("somebody's")
        with self.assertRaises(ArchiveRefused) as caught:
            app_archive.unpack(zipped(members()), there)
        self.assertIn("already there", str(caught.exception))
        self.assertEqual([p.name for p in there.iterdir()], ["kept.txt"])

    def test_a_refused_archive_makes_no_directory(self) -> None:
        with self.assertRaises(ArchiveRefused):
            app_archive.unpack(zipped(members(extra_json=b"{}")), self.tmp / "board")
        self.assertFalse((self.tmp / "board").exists())


class TheFrameDrawsWhatWasUnpacked(_Scratch):
    def test_the_extension_is_built_from_the_declaration(self) -> None:
        app_archive.unpack(zipped(members(declaration=declared(writes=["notes/save_note"]))),
                           self.tmp / "board")
        extension = app_archive.framed(self.tmp / "board", title="Board")
        self.assertEqual(extension, app_frame.FramedExtension(
            extension_id="board", label="Board", containers=("board_columns",),
            directory=str(self.tmp / "board"), script="board.js", stylesheet="board.css",
            package_id="board", writes=("notes/save_note",)))
        document = app_frame.frame_document(extension, "n0nce")
        self.assertIn(SCRIPT.decode(), document)
        self.assertIn(STYLE.decode(), document)
        self.assertEqual(app_archive.framed(self.tmp / "board").label, "board",
                         "called by its id until a host says what it is called")

    def test_an_app_that_writes_nothing_names_no_package(self) -> None:
        app_archive.unpack(zipped(members()), self.tmp / "board")
        self.assertEqual(app_archive.framed(self.tmp / "board").package_id, "")

    def test_a_directory_without_a_declaration_is_not_framed(self) -> None:
        (self.tmp / "empty").mkdir()
        with self.assertRaises(ArchiveRefused):
            app_archive.framed(self.tmp / "empty")


class NothingInAnArchiveIsRun(unittest.TestCase):
    """What arrives in an app's zip is sent to a browser, inside the frame, and nowhere
    else. The modules that touch its bytes (the archive, the entry's verbs, and the reading
    of a kept file off the wire) import nothing that could run them, and call nothing that
    reads text as code. A new import here is argued in this table."""

    ALLOWED = {
        "micyte/ui/app_archive.py": {
            "__future__", "hashlib", "io", "json", "re", "zipfile", "zlib", "collections.abc",
            "dataclasses", "pathlib", ".app_frame", ".app_version"},
        "micyte/engine/marketplace.py": {
            "__future__", "hashlib", "collections.abc", "dataclasses", "typing", "micyte.core",
            "micyte.core.datum_ops", "micyte.core.datum_ops.artifact",
            "micyte.core.datum_ops.datum_resolve", "micyte.core.instance_baseline",
            "micyte.core.mpi", "micyte.domains", "micyte.domains.system_tree",
            "micyte.domains.system_tree.tree", "micyte.engine.documents",
            "micyte.engine.local_domain", "micyte.engine.write_kernel",
            "micyte.ports.datum_write_policy.contracts", "micyte.ui",
            "micyte.ui.app_archive"},
        "micyte/core/mpi/files.py": {
            "__future__", "collections.abc", "typing", "micyte.core.mss.magnitude", ".call",
            ".paths"},
    }
    RUNS_TEXT = {"exec", "eval", "compile", "__import__"}

    def test_they_import_only_this_and_call_nothing_that_runs_text(self) -> None:
        root = Path(__file__).resolve().parents[3]
        for name, allowed in self.ALLOWED.items():
            tree = ast.parse((root / name).read_text(encoding="utf-8"))
            imported, called = set(), set()
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    imported.update(alias.name for alias in node.names)
                elif isinstance(node, ast.ImportFrom):
                    imported.add("." * node.level + (node.module or ""))
                elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                    called.add(node.func.id)
            with self.subTest(module=name):
                self.assertEqual(imported, allowed)
                self.assertEqual(called & self.RUNS_TEXT, set())


if __name__ == "__main__":
    unittest.main()
