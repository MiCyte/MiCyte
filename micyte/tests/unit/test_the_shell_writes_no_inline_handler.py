"""The shell's scripts write no inline event handler, because the page's policy refuses them
(2026-11-26, ``micyte/ui/policy.py``).

A browser measurement cannot see this alone: an ``onerror`` written into a picture's markup
runs only when that picture fails to load, so a run where every picture loads reports nothing,
and the enforced policy would then have refused the handler on the operator's screen. Ten such
handlers were found this way and replaced by one listener (``img[data-hide-broken]``,
``v2_portal_workbench_renderers.js``, which micyte.com's demos load too). This reads the scripts themselves.
"""

from __future__ import annotations

import re
import unittest

from micyte.ui import STATIC_DIR

#: An attribute named on<event>= with a quoted value, as markup a script writes carries it:
#: ``' alt="" onerror="..."'``. Not tied to its tag: the ten found were each on a line of a
#: concatenation whose ``<img`` was on the line before.
INLINE_HANDLER = re.compile(r"""\son[a-z]+\s*=\s*\\?["']""", re.IGNORECASE)
#: Script that runs from a string, which the policy refuses as well.
FROM_A_STRING = re.compile(r"""\beval\s*\(|\bnew\s+Function\s*\(|\bset(?:Timeout|Interval)\s*\(\s*["'`]""")
#: A link that runs script when followed.
SCRIPT_LINK = re.compile(r"""href\s*=\s*\\?["']\s*javascript:""", re.IGNORECASE)


class TheShellWritesNoInlineHandler(unittest.TestCase):
    def test_no_script_writes_markup_with_an_inline_handler(self) -> None:
        found = []
        for path in sorted(STATIC_DIR.glob("*.js")):
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if line.lstrip().startswith(("//", "*")):
                    continue
                for rx in (INLINE_HANDLER, FROM_A_STRING, SCRIPT_LINK):
                    if rx.search(line):
                        found.append(f"{path.name}:{number}: {line.strip()[:100]}")
        self.assertEqual(found, [], "the page's policy refuses these; use a listener instead")

    def test_a_broken_picture_is_hidden_by_one_listener(self) -> None:
        shell = (STATIC_DIR / "v2_portal_workbench_renderers.js").read_text(encoding="utf-8")
        self.assertIn('document.addEventListener("error"', shell)
        self.assertIn("data-hide-broken", shell)
        self.assertTrue(re.search(r'data-hide-broken"\)\)\s*\{\s*target\.style\.display = "none"', shell))

    def test_the_patterns_find_what_they_are_for(self) -> None:
        for line in ("'<img src=\"' + s + '\" onerror=\"this.remove()\">'", '<a href="x" onclick="go()">',
                     "'\" alt=\"\" loading=\"lazy\" onerror=\"this.style.display=\\'none\\'\">';",
                     '"<b onclick=\\"go()\\">"'):
            self.assertTrue(INLINE_HANDLER.search(line), line)
        self.assertFalse(INLINE_HANDLER.search("img.onerror = function () {};"))
        self.assertFalse(INLINE_HANDLER.search("var x = { onload: 'a' };"))
        self.assertTrue(FROM_A_STRING.search('setTimeout("go()", 5)'))
        self.assertFalse(FROM_A_STRING.search("setTimeout(go, 5)"))
        self.assertTrue(SCRIPT_LINK.search("'<a href=\\\"javascript:void(0)\\\">'"))


if __name__ == "__main__":
    unittest.main()
