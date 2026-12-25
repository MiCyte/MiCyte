"""A browser is sent the shell's scripts and stylesheets without their comments and
indentation (``micyte/ui/served.py``, 2026-11-26), and nothing else about them changes.

The cases below are the places a comment stripper goes wrong: a ``//`` inside a string or a
regular expression, a ``/*`` inside a string, a template literal whose ``${ }`` holds a
string with a ``}`` in it, a division that looks like a regular expression, and a comment
that was the only line break between two statements.
"""

from __future__ import annotations

import contextlib
import importlib.util
import sqlite3
import tempfile
import unittest
from pathlib import Path

from micyte.ui import STATIC_DIR
from micyte.ui.served import served_bytes, served_text, strip_script, strip_style

#: What this file's tests claim in the process's field registry, undone when it is done.
_CLAIMS = contextlib.ExitStack()


def setUpModule() -> None:
    """What a test tells the field registry is told to the process: a store made here says
    which numbering each of its sandboxes speaks. It is kept to this file's tests."""
    from micyte.core.datum_ops import field_registry

    _CLAIMS.enter_context(field_registry.instance_namespaces_isolated())


def tearDownModule() -> None:
    _CLAIMS.close()


class AScriptLosesOnlyItsComments(unittest.TestCase):
    def test_comments_and_indentation_go(self) -> None:
        source = "  // a note\n  var a = 1;   /* why */\n\n\n    /* a\n       block */\n  a++;\n"
        self.assertEqual(strip_script(source), "var a = 1;\na++;\n")

    def test_what_looks_like_a_comment_inside_a_literal_stays(self) -> None:
        for line in ('var s = "http://x/*y*/";', "var s = 'a // b';",
                     "var re = /\\/\\/|\\/\\*/g;", "var re = /[/*]/;",
                     "if (/^\\/\\//.test(u)) go();"):
            with self.subTest(line=line):
                self.assertEqual(strip_script(line + "\n"), line + "\n")

    def test_a_template_literal_is_copied_and_its_expressions_are_code(self) -> None:
        source = 'var t = `a  //  ${ b /* c */ + "}" }  /* d */ ${`${e}`}`;\n'
        self.assertEqual(strip_script(source), 'var t = `a  //  ${ b + "}" }  /* d */ ${`${e}`}`;\n')

    def test_a_division_is_not_a_regular_expression(self) -> None:
        source = "x = a / b / c; y = (d) / 2 /* half */; z = e[0] / 4; // q\n"
        self.assertEqual(strip_script(source), "x = a / b / c; y = (d) / 2 ; z = e[0] / 4;\n")
        self.assertEqual(strip_script("return /a b/.test(s);\n"), "return /a b/.test(s);\n")

    def test_a_comment_that_was_a_line_break_still_is_one(self) -> None:
        self.assertEqual(strip_script("a = b /* one\n two */ c()\n"), "a = b\nc()\n")
        self.assertEqual(strip_script("return /* x */\n  value;\n"), "return\nvalue;\n")

    def test_every_shipped_script_is_smaller_and_stripping_twice_changes_nothing(self) -> None:
        for path in sorted(STATIC_DIR.glob("*.js")):
            with self.subTest(file=path.name):
                source = path.read_text(encoding="utf-8")
                once = strip_script(source)
                self.assertLess(len(once), len(source))
                self.assertEqual(strip_script(once), once)


class AStylesheetLosesOnlyItsComments(unittest.TestCase):
    def test_comments_and_indentation_go_and_strings_stay(self) -> None:
        source = '/* head */\n.a  .b {\n    content: "/* not */";\n    color: red; /* why */\n}\n'
        self.assertEqual(strip_style(source), '.a .b {\ncontent: "/* not */";\ncolor: red;\n}\n')

    def test_a_comment_glued_between_two_tokens_stays(self) -> None:
        self.assertEqual(strip_style("a { margin: 0/**/auto; }\n"), "a { margin: 0/**/auto; }\n")

    def test_every_shipped_stylesheet_is_smaller(self) -> None:
        for path in sorted(STATIC_DIR.glob("*.css")):
            with self.subTest(file=path.name):
                source = path.read_text(encoding="utf-8")
                self.assertLess(len(strip_style(source)), len(source))
                self.assertEqual(strip_style(strip_style(source)), strip_style(source))


class TheHostSendsWhatIsServed(unittest.TestCase):
    def test_only_scripts_and_stylesheets_are_stripped(self) -> None:
        self.assertEqual(served_text("a.svg", "<!-- x --> /* y */"), "<!-- x --> /* y */")

    def test_an_edited_file_is_stripped_again(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "a.js"
            path.write_text("var a = 1; // one\n")
            self.assertEqual(served_bytes(path), b"var a = 1;\n")
            path.write_text("var a = 22; // two\n")
            self.assertEqual(served_bytes(path), b"var a = 22;\n")

    def test_the_local_host_serves_the_stripped_script_and_revalidates_it(self) -> None:
        if importlib.util.find_spec("flask") is None:
            # Importing the module succeeds without Flask; making the app is what needs it.
            self.skipTest("the local host needs Flask (micyte[ui])")
        try:
            from micyte.ui.local_host import create_local_app
        except ImportError:  # pragma: no cover — flask absent
            self.skipTest("flask")
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / "store.sqlite3"
            sqlite3.connect(db).close()
            client = create_local_app(str(db)).test_client()
            name = "v2_portal_shell_core.js"
            response = client.get(f"/portal/static/{name}")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.data, served_bytes(STATIC_DIR / name))
            self.assertEqual(response.mimetype, "text/javascript")
            self.assertIn("no-cache", response.headers["Cache-Control"])
            again = client.get(f"/portal/static/{name}",
                               headers={"If-None-Match": response.headers["ETag"]})
            self.assertEqual(again.status_code, 304)
            self.assertEqual(client.get("/portal/static/../served.py").status_code, 404)


if __name__ == "__main__":
    unittest.main()
