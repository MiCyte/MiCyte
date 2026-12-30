"""The kit is one place: its looks in ``kit.css``, its motions in ``v2_portal_kit.js``.

A surface that needs a sheet that slides up, a switch whose mark glides, a search that
gives Cancel its room, a skeleton, a button that shows its work, a press that must be held,
a menu that opens out of its button or an on/off switch declares the kit's and says only
where its own things sit in it. Before the kit there were two slide-up sheets, each with its
own drag code and its own stops, and a change to how a sheet feels was two changes.

Held here, of the files alone:

* THE PAGE LOADS IT: the stylesheet before the page's own (so a page's rule places a kit
  part and wins the cascade), the script before the renderers that call it;
* NOBODY ELSE DEFINES A KIT PART: outside ``kit.css`` no rule's selector begins with a
  ``.kit-`` class. A page may write ``.its-page .kit-sheet__head { ... }`` to place a part;
  it may not restyle the part for everyone;
* THE KIT IS PLAIN: every corner reads ``--radius`` (or ``--radius-sheet``, a sheet's two
  shoulders), there is no shadow, every motion reads a ``--kit-dur-*`` token or is a named
  keyframe that reduced motion stops, and a colour is a token, never a literal;
* EVERY PART IS ON THE SPECIMEN: ``kit_specimen.html`` draws each block of the stylesheet
  once, so the page a person opens to see the kit cannot fall behind it;
* WHAT THE SCRIPT PROMISES, THE MANIFEST CHECKS: each function the manifest requires of
  ``MyCiteKit`` is one the script hands out.
"""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from micyte.ui.manifest import PORTAL_SHELL_MODULE_CONTRACTS, build_shell_asset_manifest

STATIC = REPO_ROOT / "micyte" / "ui" / "static"
KIT_CSS = STATIC / "kit.css"
KIT_JS = STATIC / "v2_portal_kit.js"
SPECIMEN = STATIC / "kit_specimen.html"
TEMPLATE = REPO_ROOT / "micyte" / "ui" / "templates" / "portal.html"

_COMMENT = re.compile(r"/\*.*?\*/", re.S)
_RULE = re.compile(r"([^{}]+)\{([^{}]*)\}")


def _rules(css: str) -> list[tuple[str, str]]:
    """Every (selector, body) of a stylesheet, at-rule wrappers looked through."""
    return [(sel.strip(), body) for sel, body in _RULE.findall(_COMMENT.sub("", css))]


class TheKitIsOnePlace(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.css = KIT_CSS.read_text(encoding="utf-8")
        cls.js = KIT_JS.read_text(encoding="utf-8")
        cls.specimen = SPECIMEN.read_text(encoding="utf-8")

    def test_the_page_loads_the_kit_before_what_uses_it(self) -> None:
        template = TEMPLATE.read_text(encoding="utf-8")
        kit, page = template.find("['styles']['kit_css']"), template.find("['styles']['portal_css']")
        self.assertTrue(0 <= kit < page, "the page links kit.css before portal.css")
        manifest = build_shell_asset_manifest("b")
        self.assertEqual(list(manifest["styles"])[:2], ["kit_css", "portal_css"])
        self.assertTrue(manifest["styles"]["kit_css"]["url"].split("?")[0].endswith("/kit.css"))
        order = [c["module_id"] for c in PORTAL_SHELL_MODULE_CONTRACTS]
        self.assertIn("kit", order)
        users = [c["module_id"] for c in PORTAL_SHELL_MODULE_CONTRACTS
                 if "MyCiteKit" in (STATIC / c["file"]).read_text(encoding="utf-8") and c["module_id"] != "kit"]
        self.assertTrue(users, "no shell module uses the kit: nothing to order it before")
        for user in users:
            self.assertLess(order.index("kit"), order.index(user), user)
        kit_contract = next(c for c in PORTAL_SHELL_MODULE_CONTRACTS if c["module_id"] == "kit")
        self.assertEqual(kit_contract["load_phase"], "startup_critical")

    def test_nobody_else_defines_a_kit_part(self) -> None:
        strays: list[str] = []
        for sheet in sorted(STATIC.rglob("*.css")):
            if sheet == KIT_CSS:
                continue
            for selector, _ in _rules(sheet.read_text(encoding="utf-8")):
                for one in selector.split(","):
                    if one.strip().startswith(".kit-"):
                        strays.append(f"{sheet.name}: {one.strip()}")
        self.assertEqual(strays, [], "a kit part restyled outside kit.css")
        # ... and the kit styles nothing but itself (the two custom-property blocks aside).
        foreign = [sel for sel, _ in _rules(self.css)
                   if not all(part.strip().startswith((".kit-", ":root", "from", "to", "@")) or
                              re.fullmatch(r"\d+%", part.strip()) for part in sel.split(","))]
        self.assertEqual(foreign, [])

    def test_the_kit_is_plain(self) -> None:
        bare = _COMMENT.sub("", self.css)
        radii = set(re.findall(r"border-radius:\s*([^;]+);", bare))
        self.assertLessEqual(radii, {"var(--radius)", "inherit", "var(--radius-sheet) var(--radius-sheet) 0 0"}, radii)
        self.assertNotIn("box-shadow", bare)
        self.assertEqual(re.findall(r"#[0-9a-fA-F]{3,8}\b|rgba?\(", bare), [], "a colour is a token")
        # Motion: a transition's time is a kit token; an animation is one of the named
        # keyframes, and each of those is stopped where motion is to be reduced.
        for value in re.findall(r"transition:\s*([^;]+);", bare):
            if value.strip() == "none":
                continue
            for part in value.split(","):
                self.assertRegex(part, r"var\(--kit-dur-[123]\)|\b0s\b", part.strip())
        names = set(re.findall(r"@keyframes\s+([\w-]+)", bare))
        used = {m for m in re.findall(r"animation:\s*([\w-]+)", bare) if m != "none"}
        self.assertEqual(used, names)
        reduced = "".join(re.findall(r"@media \(prefers-reduced-motion: reduce\)\s*\{(.*?)\n\}", bare, re.S))
        self.assertIn("--kit-dur-1", reduced)
        for name in names:
            owner = next(sel for sel, body in _rules(bare) if f"animation: {name}" in body)
            self.assertIn(owner.split("[")[0].split(":")[0], reduced, f"{name} runs under reduced motion")

    def test_every_part_is_on_the_specimen(self) -> None:
        blocks = sorted(set(re.findall(r"\.kit-([a-z]+)\b", _COMMENT.sub("", self.css))))
        self.assertGreaterEqual(len(blocks), 9, blocks)
        missing = [b for b in blocks
                   if f"kit-{b}" not in self.specimen and f'data-kit="{b}"' not in self.specimen
                   and f"kit.{b}(" not in self.specimen]
        self.assertEqual(missing, [], "a kit part the specimen page does not draw")
        self.assertIn('href="kit.css"', self.specimen)
        self.assertIn('src="v2_portal_kit.js"', self.specimen)

    def test_the_script_hands_out_what_the_manifest_requires(self) -> None:
        contract = next(c for c in PORTAL_SHELL_MODULE_CONTRACTS if c["module_id"] == "kit")
        handed = re.search(r"window\.MyCiteKit\s*=\s*\{([^}]*)\}", self.js)
        self.assertIsNotNone(handed)
        names = {part.split(":")[0].strip() for part in handed.group(1).split(",") if part.strip()}
        required = {name for export in contract["exports"] for name in export.get("required_callables", ())}
        self.assertTrue(required)
        self.assertLessEqual(required, names, required - names)
        for name in required:
            self.assertRegex(self.js, rf"function {name}\(", name)


if __name__ == "__main__":
    unittest.main()
