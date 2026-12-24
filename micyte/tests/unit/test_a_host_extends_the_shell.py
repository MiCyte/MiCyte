"""A host extends the shell without editing it.

The shell and its renderers are the package's (`micyte.ui`). A host draws its own containers by
declaring a `ShellExtension`: its script is loaded after every package module (so the renderers'
kit exists when it runs), its stylesheet after the package's (so its rules follow in the
cascade), and both are served by the host, so the package's file list never names them.
"""

from __future__ import annotations

import re
import unittest

from micyte.ui import STATIC_DIR, TEMPLATES_DIR
from micyte.ui.manifest import (
    PORTAL_SHELL_MODULE_FILES,
    ShellExtension,
    build_shell_asset_manifest,
    extension_asset_files,
    shell_asset_files,
)

EXTENSION = ShellExtension(
    module_id="host_cards",
    script="host_cards.js",
    stylesheet="host_cards.css",
    url_prefix="/portal/static/host/",
    exports=({"global": "HostCards", "required_callables": ("renderCard",)},),
)


class AHostExtensionIsDeclaredNotEdited(unittest.TestCase):
    def setUp(self) -> None:
        self.manifest = build_shell_asset_manifest("b1", extensions=(EXTENSION,))

    def test_it_loads_after_every_package_module(self) -> None:
        modules = self.manifest["scripts"]["shell_modules"]
        self.assertEqual(modules[-1]["module_id"], "host_cards")
        self.assertEqual([m["file"] for m in modules[:-1]], list(PORTAL_SHELL_MODULE_FILES))
        last = modules[-1]
        self.assertEqual(last["url"], "/portal/static/host/host_cards.js?v=b1")
        self.assertEqual(last["load_phase"], "startup_critical")
        self.assertEqual(last["exports"],
                         [{"global": "HostCards", "required_callables": ["renderCard"]}])

    def test_its_stylesheet_follows_the_packages(self) -> None:
        sheets = self.manifest["styles"]["extensions"]
        self.assertEqual([s["url"] for s in sheets], ["/portal/static/host/host_cards.css?v=b1"])
        template = (TEMPLATES_DIR / "portal.html").read_text(encoding="utf-8")
        package_link = template.index("['styles']['portal_css']['url']")
        self.assertGreater(template.index("['styles'].get('extensions')"), package_link)

    def test_the_package_lists_only_its_own_files(self) -> None:
        self.assertNotIn("host_cards.js", shell_asset_files(self.manifest))
        self.assertNotIn("host_cards.css", shell_asset_files(self.manifest))
        self.assertEqual(extension_asset_files(self.manifest), ["host_cards.js", "host_cards.css"])
        for name in shell_asset_files(self.manifest):
            with self.subTest(file=name):
                self.assertTrue((STATIC_DIR / name).is_file())

    def test_no_extension_is_the_package_alone(self) -> None:
        bare = build_shell_asset_manifest("b1")
        self.assertEqual(bare["styles"]["extensions"], [])
        self.assertEqual(extension_asset_files(bare), [])


class TheRenderersHandAHostTheirKit(unittest.TestCase):
    """A host's script is another file and cannot see inside the renderers' closure, so the
    helpers it draws with are handed over on `window.__MYCITE_V2_RENDER_KIT`."""

    def test_the_kit_names_every_helper(self) -> None:
        source = (STATIC_DIR / "v2_portal_workbench_renderers.js").read_text(encoding="utf-8")
        match = re.search(r"window\.__MYCITE_V2_RENDER_KIT = \{([^}]*)\}", source)
        self.assertIsNotNone(match, "the renderers no longer export their kit")
        keys = set(re.findall(r"(\w+):", match.group(1)))
        self.assertEqual(keys, {"asList", "asObject", "asText", "escapeHtml", "copyText",
                                "serverRefusal", "setSurfaceQueries", "declareChannelState"})


if __name__ == "__main__":
    unittest.main()
