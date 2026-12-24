"""A hover style needs a pointer that hovers; and a stylesheet's braces balance.

HOVER. On a phone a tap leaves the element "hovered" until the next tap elsewhere, so a
hover style sticks: the owner's design review (2026-12-06) saw a profile row stay blue, a
tile keep a blue border and a card stay dark after a tap, and asked for hover styles to be
limited "to devices that can hover, with the `hover: hover` media query". Every selector
that hovers, in the shell's stylesheet and in the styles its scripts write, stands under
``@media (hover: hover)``. A rule that also serves focus keeps its focus half where it was.

BRACES. A stray closing brace is not an error a browser reports: it reads the brace as the
start of the next rule's selector and drops that rule. One did, from 2026-12-06 (an edit
that removed a block's rules and left its closing brace): every record table on the
operator's portal lost its frame, and nothing failed. The stylesheet's braces balance.
"""
from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

STATIC = Path(__file__).resolve().parents[2] / "ui" / "static"
HOVER_QUERY = re.compile(r"\(\s*hover\s*:\s*hover\s*\)")
GROUPING = ("@media", "@supports", "@container", "@layer", "@document")
#: One double-quoted string on one line of a script.
QUOTED = re.compile(r"\"(?:[^\"\\\n]|\\.)*\"")


def _skip(text: str, i: int) -> int:
    """Past the comment or string starting at ``i``; ``i`` itself when neither does."""
    if text.startswith("/*", i):
        end = text.find("*/", i + 2)
        return len(text) if end < 0 else end + 2
    if text[i] in "\"'":
        quote, i = text[i], i + 1
        while i < len(text) and text[i] != quote:
            i += 2 if text[i] == "\\" else 1
        return i + 1
    return i


def _blocks(text: str):
    """``(prelude, body, line)`` for each block at this level, and the line of each brace
    that closes nothing (``stray``)."""
    blocks, stray, start, i = [], [], 0, 0
    while i < len(text):
        nxt = _skip(text, i)
        if nxt != i:
            i = nxt
            continue
        c = text[i]
        if c == ";":
            start = i + 1
        elif c == "}":
            stray.append(text.count("\n", 0, i) + 1)
            start = i + 1
        elif c == "{":
            depth, j = 1, i + 1
            while j < len(text) and depth:
                nxt = _skip(text, j)
                if nxt != j:
                    j = nxt
                    continue
                depth += {"{": 1, "}": -1}.get(text[j], 0)
                j += 1
            blocks.append((text[start:i], text[i + 1:j - 1], text.count("\n", 0, i) + 1))
            i = start = j
            continue
        i += 1
    return blocks, stray


def _selector(prelude: str) -> str:
    return re.sub(r"/\*.*?\*/", "", prelude, flags=re.S).strip()


def stray_braces(text: str) -> list[int]:
    """The line of every closing brace that closes nothing, at any depth."""
    blocks, stray = _blocks(text)
    for prelude, body, _line in blocks:
        if _selector(prelude).startswith(GROUPING):
            stray.extend(stray_braces(body))
    return stray


def hover_outside(text: str, held: bool = False) -> list[str]:
    """Each selector that hovers and does not stand under ``@media (hover: hover)``."""
    found = []
    for prelude, body, line in _blocks(text)[0]:
        head = _selector(prelude)
        if head.startswith(GROUPING):
            found.extend(hover_outside(body, held or bool(HOVER_QUERY.search(head))))
        elif ":hover" in head and not held:
            found.append(f"line {line}: {head[:70]}")
    return found


def script_styles() -> list[tuple[str, str]]:
    """``(where, css)`` for each string a shell script writes that holds a hover rule."""
    out = []
    for path in sorted(STATIC.glob("*.js")):
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            for literal in QUOTED.findall(line):
                if ":hover" not in literal or "{" not in literal:
                    continue
                try:
                    css = json.loads(literal)
                except ValueError:
                    continue
                out.append((f"{path.name}:{number}", css))
    return out


class AHoverStyleNeedsAPointerThatHovers(unittest.TestCase):
    def test_the_shells_stylesheet_has_no_brace_that_closes_nothing(self) -> None:
        self.assertEqual(stray_braces((STATIC / "portal.css").read_text(encoding="utf-8")), [])

    def test_no_hover_in_the_shells_stylesheet_outside_a_pointer_that_hovers(self) -> None:
        text = (STATIC / "portal.css").read_text(encoding="utf-8")
        self.assertIn(":hover", text)
        self.assertEqual(hover_outside(text), [])

    def test_no_hover_in_a_scripts_styles_outside_a_pointer_that_hovers(self) -> None:
        styles = script_styles()
        self.assertGreaterEqual(len(styles), 10, "the scan found the scripts' hover rules")
        found = [f"{where} {miss}" for where, css in styles for miss in hover_outside(css)]
        self.assertEqual(found, [])
        self.assertEqual([where for where, css in styles if stray_braces(css)], [])

    def test_the_reading_finds_what_it_is_for(self) -> None:
        # The scan's own proof: each of these must be found, and each wrapped one not.
        self.assertEqual(stray_braces(".a { color: red; }\n}\n.b { color: blue; }"), [2])
        self.assertEqual(stray_braces("@media (x) { .a { } } }"), [1])
        self.assertEqual(hover_outside(".a:hover, .a:focus { color: red; }"),
                         ["line 1: .a:hover, .a:focus"])
        self.assertEqual(hover_outside("@media (max-width: 9px) { .a:hover { } }"),
                         ["line 1: .a:hover"])
        self.assertEqual(hover_outside("@media (hover: hover) { .a:hover { } }"), [])
        self.assertEqual(hover_outside("@media (hover:hover){@container x (y){.a:hover{}}}"), [])
        self.assertEqual(hover_outside("/* .a:hover { } */ .b { content: '.c:hover{'; }"), [])


if __name__ == "__main__":
    unittest.main()
