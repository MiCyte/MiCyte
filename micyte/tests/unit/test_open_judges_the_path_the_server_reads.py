"""An app frame's "open" moves the person to a shell page, judged as the SERVER reads the path.

``shellPage`` (``micyte/ui/static/v2_portal_app_bridge.js``) refuses the shell's API, its
static files and another app's frame. Until 2026-12-04 it tested the path as it was typed:
``/portal//api/v2/shell`` and ``/portal/%61pi/v2/shell`` were shell pages to it, and the API
to a server that merges slashes and decodes. Node runs the function itself here.
"""

from __future__ import annotations

import json
import subprocess
import unittest
from pathlib import Path

BRIDGE = Path(__file__).resolve().parents[2] / "ui" / "static" / "v2_portal_app_bridge.js"

PROGRAM = r"""
const fs = require("fs"); const vm = require("vm");
const src = fs.readFileSync(process.argv[1], "utf8");
const start = src.indexOf("  function shellPage(path) {");
const end = src.indexOf("\n  }\n", start) + 5;
if (start < 0 || end < 5) throw new Error("shellPage was not found");
const ctx = { window: { location: { origin: "https://portal.example" } }, URL, out: null };
vm.runInNewContext(src.slice(start, end) + "\nout = shellPage;", ctx);
const answers = {};
for (const path of JSON.parse(process.argv[2])) answers[path] = ctx.out(path);
console.log(JSON.stringify(answers));
"""

PAGES = {
    "/portal": "/portal",
    "/portal/system?x=1": "/portal/system?x=1",
    "/portal/network?view=messages#a": "/portal/network?view=messages#a",
}
REFUSED = (
    "/portal/api/v2/shell", "/portal/static/x.js", "/portal/app-frame/x",
    # ...as a server reads them: slashes merged, the path decoded, the case folded.
    "/portal//api/v2/shell", "/portal/%61pi/v2/shell", "/portal/API/v2/shell",
    "/portal/%2e%2e/elsewhere", "/portal/%zz",
    "//example.org/x", "https://example.org/", "/elsewhere", "/portal\\api", "",
)


class OpenJudgesThePathTheServerReads(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        result = subprocess.run(
            ["node", "-e", PROGRAM, str(BRIDGE), json.dumps([*PAGES, *REFUSED])],
            capture_output=True, text=True, timeout=60, check=True)
        cls.got = json.loads(result.stdout)

    def test_a_shell_page_is_opened_as_it_was_asked_for(self) -> None:
        for asked, opened in PAGES.items():
            with self.subTest(path=asked):
                self.assertEqual(self.got[asked], opened)

    def test_what_the_server_would_read_as_another_door_is_refused(self) -> None:
        for asked in REFUSED:
            with self.subTest(path=asked):
                self.assertEqual(self.got[asked], "")


if __name__ == "__main__":
    unittest.main()
