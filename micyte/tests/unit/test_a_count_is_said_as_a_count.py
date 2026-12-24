"""A count is said as a count: "1 row", "2 rows", "1,240 rows", never "row(s)".

The owner's design handoff (2026-12-06) listed "3526 document(s)", "1 tab(s)", "2 grouping(s)
and file(s)" and "4 address(es)" among the defects of the app, and asked for real plurals
with thousands separated. The shell's scripts say a count through
``MyCiteDisplay.countOf`` (``v2_portal_display_kit.js``); a tool says it in Python. This
holds both: no string the shell's scripts draw, and no string a tool, the shell's server
side or a channel writes, carries "(s)" or "(es)" after a word.
"""
from __future__ import annotations

import ast
import re
import unittest
from pathlib import Path

MICYTE = Path(__file__).resolve().parents[2]
#: A word followed by "(s)" or "(es)": "row(s)", "address(es)". Not "http(s)" in a URL rule:
#: that is a scheme, and no tool draws it.
HEDGED = re.compile(r"[a-z]\((?:s|es)\)")
#: One quoted string on one line of a script.
QUOTED = re.compile(r"\"(?:[^\"\\\n]|\\.)*\"|'(?:[^'\\\n]|\\.)*'")
#: A file this holds whose string cannot be changed here: editing it needs the owner's word.
#: Each says what it still draws, so the list is a debt and not a door.
NOT_YET: dict[str, str] = {}


def _script_strings(path: Path) -> list[tuple[int, str]]:
    out = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        code = line.strip()
        if code.startswith(("//", "*", "/*")):
            continue
        out.extend((number, text) for text in QUOTED.findall(line))
    return out


def _python_strings(path: Path) -> list[tuple[int, str]]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    docstrings = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            first = node.body[0] if node.body else None
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                docstrings.add(id(first.value))
    return [(node.lineno, node.value) for node in ast.walk(tree)
            if isinstance(node, ast.Constant) and isinstance(node.value, str)
            and id(node) not in docstrings]


class ACountIsSaidAsACount(unittest.TestCase):
    def test_no_script_of_the_shell_draws_a_hedged_plural(self) -> None:
        scripts = sorted((MICYTE / "ui" / "static").glob("*.js"))
        self.assertTrue(scripts)
        found = [f"{path.name}:{number}: {text[:80]}"
                 for path in scripts for number, text in _script_strings(path)
                 if HEDGED.search(text)]
        self.assertEqual(found, [], "say the count through MyCiteDisplay.countOf")

    def test_no_tool_or_channel_writes_a_hedged_plural(self) -> None:
        files = [path for folder in ("tools", "ui", "channels")
                 for path in sorted((MICYTE / folder).glob("*.py"))]
        self.assertTrue(files)
        found = [f"{path.relative_to(MICYTE)}:{number}: {text[:80]}"
                 for path in files if str(path.relative_to(MICYTE)) not in NOT_YET
                 for number, text in _python_strings(path) if HEDGED.search(text)]
        self.assertEqual(found, [], "1 row, 2 rows, 1,240 rows: say which")

    def test_each_file_not_yet_held_still_owes_its_plural(self) -> None:
        # The day one is fixed, it leaves the list, so the list cannot outlive its debt.
        for name in NOT_YET:
            strings = _python_strings(MICYTE / name)
            self.assertTrue(any(HEDGED.search(text) for _, text in strings), name)

    def test_the_shells_count_is_said_with_its_plural_and_its_thousands(self) -> None:
        kit = (MICYTE / "ui" / "static" / "v2_portal_display_kit.js").read_text(encoding="utf-8")
        self.assertIn("countOf: countOf", kit)
        self.assertIn('toLocaleString("en-US")', kit)
        self.assertIn('number === 1 ? one : (many || one + "s")', kit)


if __name__ == "__main__":
    unittest.main()
