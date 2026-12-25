"""A front end that is not the host's draws in an app frame, isolated by construction (2026-11-25).

What the server half promises, without a browser (the browser half is
``fnd_app/tests/e2e/test_a_framed_extension_is_isolated.py``): the frame document carries its
scripts inline under a nonce minted per response and its policy allows no request; only a
declared extension is framed; a framed extension cannot claim a kind anything else declares;
and the shell page runs no inline script, so its own policy can refuse every one.
"""

from __future__ import annotations

import contextlib
import importlib.util
import json
import re
import sqlite3
import tempfile
import unittest
from pathlib import Path

import micyte
from micyte.ui import STATIC_DIR, TEMPLATES_DIR
from micyte.ui.app_frame import (
    APP_FRAME_ROUTE,
    FramedExtension,
    FrameRefused,
    frame_response,
    manifest_entries,
)
from micyte.ui.app_version import engine_line
from micyte.ui.manifest import build_shell_asset_manifest
from micyte.ui.policy import (
    ENFORCED_DIRECTIVES,
    ENFORCED_POLICY,
    POLICY_HEADER,
    REPORT_ONLY_HEADER,
    SHELL_POLICY,
    SHELL_POLICY_DIRECTIVES,
)

#: What this file's tests claim in the process's field registry, undone when it is done.
_CLAIMS = contextlib.ExitStack()


def setUpModule() -> None:
    """What a test tells the field registry is told to the process: a store made here says
    which numbering each of its sandboxes speaks. It is kept to this file's tests."""
    from micyte.core.datum_ops import field_registry

    _CLAIMS.enter_context(field_registry.instance_namespaces_isolated())


def tearDownModule() -> None:
    _CLAIMS.close()


class _Fixture:
    def setUp(self) -> None:
        self.dir = tempfile.TemporaryDirectory()
        root = Path(self.dir.name)
        (root / "board.js").write_text(
            'MyCiteApp.register("fixture_board", function (p, m) { m.textContent = p.title; });\n',
            encoding="utf-8")
        (root / "board.css").write_text("main { font: 16px serif; }\n", encoding="utf-8")
        (root / "app.json").write_text(json.dumps({"schema": "micyte.app.v1", "app_id": "fixture_board_app", "version": "1.0.0",
                       "ui_surface": "mycite.v2.portal.runtime.envelope.v1",
                       "engine": engine_line(micyte.__version__)}), encoding="utf-8")
        self.extension = FramedExtension(
            extension_id="fixture_board_app", label="Fixture board",
            containers=("fixture_board",), directory=str(root),
            script="board.js", stylesheet="board.css")

    def tearDown(self) -> None:
        self.dir.cleanup()


class TheFrameDocument(_Fixture, unittest.TestCase):
    def test_only_a_declared_extension_is_framed(self) -> None:
        status, body, _ = frame_response((self.extension,), "nonesuch")
        self.assertEqual((status, body), (404, ""))
        status, _, _ = frame_response((self.extension,), "fixture_board_app")
        self.assertEqual(status, 200)

    def test_a_bundle_that_cannot_be_framed_is_answered_with_the_reason(self) -> None:
        """2026-12-03 (review): a declared file that is not there, or a script the frame
        refuses, left as an exception and the page was a bare 500."""
        (Path(self.dir.name) / "board.js").unlink()
        status, body, headers = frame_response((self.extension,), "fixture_board_app")
        self.assertEqual(status, 409)
        self.assertIn("Fixture board 1.0.0 cannot open here", body)
        self.assertTrue(headers["Content-Type"].startswith("text/plain"))

    def test_its_policy_allows_no_request_and_only_its_own_scripts(self) -> None:
        _, body, headers = frame_response((self.extension,), "fixture_board_app")
        policy = dict(d.strip().split(" ", 1) for d in headers["Content-Security-Policy"].split(";"))
        self.assertEqual(policy["default-src"], "'none'")
        self.assertEqual(policy["connect-src"], "'none'")
        self.assertEqual(policy["sandbox"], "allow-scripts")
        self.assertEqual(policy["frame-ancestors"], "'self'")
        nonce = re.fullmatch(r"'nonce-([A-Za-z0-9_-]+)'", policy["script-src"]).group(1)
        tags = re.findall(r"<script([^>]*)>", body)
        self.assertEqual(len(tags), 2, tags)
        for attributes in tags:
            self.assertEqual(attributes, f' nonce="{nonce}"')
        self.assertIn('<style nonce="' + nonce + '">', body)

    def test_a_nonce_is_minted_per_response(self) -> None:
        first = frame_response((self.extension,), "fixture_board_app")[2]["Content-Security-Policy"]
        second = frame_response((self.extension,), "fixture_board_app")[2]["Content-Security-Policy"]
        self.assertNotEqual(first, second)

    def test_it_carries_the_bridge_then_the_app_inline(self) -> None:
        _, body, _ = frame_response((self.extension,), "fixture_board_app")
        bridge = (STATIC_DIR / "v2_portal_app_bridge.js").read_text(encoding="utf-8")
        self.assertIn("<html lang=\"en\" data-mycite-app-frame>", body)
        self.assertLess(body.index(bridge), body.index('MyCiteApp.register("fixture_board"'))
        self.assertNotIn(" src=", body)
        self.assertNotIn(" href=", body)

    def test_a_script_that_would_end_its_own_tag_is_refused(self) -> None:
        Path(self.extension.directory, "board.js").write_text('var s = "</SCRIPT>";\n', encoding="utf-8")
        # Refused with the reason, as every other refusal of an app is (409); until
        # 2026-12-03 this one left as an exception and the page was a bare 500.
        status, body, headers = frame_response((self.extension,), "fixture_board_app")
        self.assertEqual(status, 409)
        self.assertIn("cannot open here", body)
        self.assertNotIn("</SCRIPT>", body)
        self.assertNotIn("Content-Security-Policy", headers)

    def test_an_extension_is_named_and_draws_something(self) -> None:
        with self.assertRaises(FrameRefused):
            FramedExtension(extension_id="../x", label="x", containers=("a",), directory=".", script="a.js")
        with self.assertRaises(FrameRefused):
            FramedExtension(extension_id="ok", label="x", containers=(), directory=".", script="a.js")


class TheShellIsToldOfIt(_Fixture, unittest.TestCase):
    def test_the_manifest_names_its_containers_and_frame_and_loads_none_of_its_files(self) -> None:
        manifest = build_shell_asset_manifest("b1", framed=(self.extension,))
        self.assertEqual(manifest["framed_extensions"], [{
            "extension_id": "fixture_board_app", "label": "Fixture board",
            "containers": ["fixture_board"], "frame_url": f"{APP_FRAME_ROUTE}/fixture_board_app?v=b1",
            "writes": []}])
        self.assertEqual(manifest_entries((self.extension,), "b1"), manifest["framed_extensions"])
        files = {m["file"] for m in manifest["scripts"]["shell_modules"]}
        self.assertNotIn("board.js", files)
        self.assertIn("v2_portal_app_bridge.js", files)

    def test_a_framed_claim_on_a_declared_kind_is_refused(self) -> None:
        claim = FramedExtension(extension_id="thief", label="x", containers=("record_table",),
                                directory=self.extension.directory, script="board.js")
        with self.assertRaises(FrameRefused) as caught:
            build_shell_asset_manifest("b1", framed=(claim,))
        self.assertIn("record_table", str(caught.exception))


class TheShellPageRunsNoInlineScript(unittest.TestCase):
    def test_every_script_in_the_page_is_a_file_or_data(self) -> None:
        page = (TEMPLATES_DIR / "portal.html").read_text(encoding="utf-8")
        for attributes in re.findall(r"<script\b([^>]*)>", page):
            with self.subTest(script=attributes.strip()):
                self.assertTrue("src=" in attributes or 'type="application/json"' in attributes)
        self.assertIsNone(re.search(r"\son[a-z]+\s*=", page), "an inline event handler")

    def test_the_policy_refuses_inline_script(self) -> None:
        script_src = next(d for d in SHELL_POLICY_DIRECTIVES if d.startswith("script-src "))
        self.assertEqual(script_src, "script-src 'self'")
        self.assertIn("object-src 'none'", SHELL_POLICY)
        # Enforced since 2026-11-26: the script directives the report-only policy states, the
        # same words, and Trusted Types is not among them.
        self.assertEqual(set(ENFORCED_DIRECTIVES) - set(SHELL_POLICY_DIRECTIVES), set())
        self.assertIn("script-src 'self'", ENFORCED_DIRECTIVES)
        self.assertNotIn("trusted-types", ENFORCED_POLICY)

    def test_the_local_host_sends_it_with_the_page_only(self) -> None:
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
            page = client.get("/portal/compendium")
            self.assertEqual(page.headers.get(REPORT_ONLY_HEADER), SHELL_POLICY)
            self.assertEqual(page.headers.get(POLICY_HEADER), ENFORCED_POLICY)
            api = client.post("/portal/api/v2/shell", json={})
            self.assertIsNone(api.headers.get(REPORT_ONLY_HEADER))
            self.assertIsNone(api.headers.get(POLICY_HEADER))
            self.assertEqual(client.get(f"{APP_FRAME_ROUTE}/nonesuch").status_code, 404)


if __name__ == "__main__":
    unittest.main()
