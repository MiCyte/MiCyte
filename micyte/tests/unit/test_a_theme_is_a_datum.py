"""A portal theme is a datum document: its rows are its colours, read by the token they set.

`micyte.core.datum_ops.theme` is the codec (a colour is 24 bits on the photon chain, a theme
is a palette of labelled colour rows); `micyte.ui.themes` is the library (the authored
anchor, one document per theme, the seeds a library is minted from, and the reader a host
hands the page). What these hold: the codec round-trips exactly and refuses what it cannot
re-emit; a colour is found by its label, not its position; the anchor grounds every field the
namespace claims, and the colour chain is 24 bits wide; the ground seed is the stylesheet's
own `:root`; the shell names no theme and the page carries the library its store keeps; and a
library written to a store reads back through the reader, refusing a broken theme by name and
a second library outright.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest import mock

from micyte.adapters.sql import SqliteSystemDatumStoreAdapter
from micyte.core.datum_documents import AuthoritativeDatumDocumentRow
from micyte.core.datum_ops import field_registry as fr
from micyte.core.datum_ops import theme as codec
from micyte.core.datum_semantics.engine import IDENTITY_POLICY_TOKEN
from micyte.engine import Engine
from micyte.ui import STATIC_DIR, themes
from micyte.ui.__main__ import main as ui_main

try:
    import flask
except ModuleNotFoundError:  # pragma: no cover - the extra is not installed
    flask = None

MSN = "3-2-3-99-2"  # synthetic: a public test names no live msn

#: The register as it stood when it was written. Append-only: this prefix never changes.
TOKENS_2026_11_25 = ("paper", "paper2", "ink", "ink2", "coal", "coal2", "line", "accent",
                     "accent2", "moss", "held", "notice", "danger", "accent-fg")


#: What this file's tests claim in the process's field registry, undone when it is done.
_CLAIMS = contextlib.ExitStack()


def setUpModule() -> None:
    """What a test tells the field registry is told to the process: a store made here says
    which numbering each of its sandboxes speaks. It is kept to this file's tests."""
    from micyte.core.datum_ops import field_registry

    _CLAIMS.enter_context(field_registry.instance_namespaces_isolated())


def tearDownModule() -> None:
    _CLAIMS.close()


def _block(css: str, selector: str) -> dict[str, str]:
    """The custom properties one rule of the stylesheet sets, ``#fff`` written out."""
    match = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", css)
    assert match, selector
    found = {}
    for name, value in re.findall(r"--([a-z0-9-]+)\s*:\s*(#[0-9a-fA-F]{3,6})\b", match.group(1)):
        value = value.lower()
        if len(value) == 4:
            value = "#" + "".join(c * 2 for c in value[1:])
        found[name] = value
    return found


class TheCodec(unittest.TestCase):
    def test_every_seed_round_trips_exactly(self) -> None:
        for theme_id, colours in themes.SEED_THEMES.items():
            with self.subTest(theme=theme_id):
                theme = codec.Theme(colours)
                self.assertEqual(codec.theme_of(codec.rows_of(theme)), theme)

    def test_a_colour_is_24_bits_red_high(self) -> None:
        self.assertEqual(codec.encode_colour("#ff0001"), "11111111" + "0" * 15 + "1")
        self.assertEqual(codec.decode_colour("0" * 8 + "1" * 8 + "0" * 8), "#00ff00")
        self.assertEqual(codec.decode_colour(codec.encode_colour("#1E6C93")), "#1e6c93")

    def test_a_colour_has_one_spelling(self) -> None:
        for bad in ("#fff", "red", "#gggggg", "1e6c93", "#1e6c93ff", None, 0xFFFFFF):
            with self.subTest(colour=bad), self.assertRaises(codec.ThemeError):
                codec.encode_colour(bad)
        for bad in ("1" * 23, "1" * 25, "2" * 24, ""):
            with self.subTest(bits=bad), self.assertRaises(codec.ThemeError):
                codec.decode_colour(bad)

    def test_a_token_name_is_one_a_stylesheet_can_take_and_is_set_once(self) -> None:
        for bad in ("Paper", "--paper", "paper ink", "paper;", "", "-paper"):
            with self.subTest(token=bad), self.assertRaises(codec.ThemeError):
                codec.Theme(((bad, "#000000"),))
        with self.assertRaises(codec.ThemeError):
            codec.Theme((("ink", "#000000"), ("ink", "#ffffff")))

    def test_a_colour_is_found_by_its_label_not_its_position(self) -> None:
        theme = codec.Theme((("paper", "#f0eedc"), ("ink", "#464646"), ("accent", "#1e6c93")))
        rows = codec.rows_of(theme)
        self.assertEqual(codec.theme_of(list(reversed(rows))).as_dict(), theme.as_dict())
        # The row the palette names is what counts, whatever its iteration number.
        renumbered = [[["6-1-9", *rows[0][0][1:]], rows[0][1]], rows[1], rows[2],
                      [["7-0-1", "~", "6-1-9", "6-1-2", "6-1-3"], ["palette"]], rows[4]]
        self.assertEqual(codec.theme_of(renumbered).as_dict(), theme.as_dict())

    def test_rows_that_do_not_make_one_palette_are_refused(self) -> None:
        rows = codec.rows_of(codec.Theme((("paper", "#f0eedc"), ("ink", "#464646"))))
        miscounted = [*rows[:3], [["8-1-1", "7-0-1", "3"], ["theme"]]]
        dangling = [rows[0], [["7-0-1", "~", "6-1-1", "6-1-7"], ["palette"]], rows[3]]
        foreign = [[["6-1-1", "rf.3-1-3", rows[0][0][2]], ["paper"]], *rows[1:]]
        for name, broken in (("count", miscounted), ("dangling", dangling),
                             ("marker", foreign), ("no top datum", rows[:3])):
            with self.subTest(name), self.assertRaises(codec.ThemeError):
                codec.theme_of(broken)
        self.assertFalse(codec.is_theme(rows[:3]))
        self.assertTrue(codec.is_theme(rows))


class TheAnchor(unittest.TestCase):
    def setUp(self) -> None:
        self.anchor = themes.library_documents(MSN)[0]
        self.rows = {r.datum_address: r.raw[0] for r in self.anchor.rows}

    def test_it_grounds_every_field_the_namespace_claims(self) -> None:
        self.assertEqual(fr.NAMESPACE_BY_SANDBOX[themes.THEME_SANDBOX], fr.THEME)
        for field in fr.fields(fr.THEME):
            with self.subTest(field=field):
                self.assertIn(fr.address(fr.THEME, field), self.rows)
        self.assertEqual(codec.marker(), "rf." + fr.address(fr.THEME, "colour"))

    def test_the_colour_chain_is_three_extents_a_count_and_the_zero(self) -> None:
        chain, address = [], fr.address(fr.THEME, "colour")
        while not address.startswith("0-0-"):
            head = self.rows[address]
            chain.append(head[2])
            address = head[1]
        self.assertEqual(address, "0-0-10")  # photon-particle-unit
        self.assertEqual(chain, ["0", "1", "256", "256", "256"])
        extents = [int(m) for m in chain if int(m) > 1]
        self.assertEqual(sum((e - 1).bit_length() for e in extents), codec.COLOUR_BITS)
        self.assertEqual(int(address.split("-")[-1]), themes.RUDIS.index("photon-particle-unit") + 1)

    def test_a_colour_row_folds_to_its_field_by_name(self) -> None:
        from micyte.core.datum_ops.archetype_shape import row_shape

        row = codec.rows_of(codec.Theme((("paper", "#f0eedc"),)))[0]
        self.assertEqual(str(row_shape(row, sandbox=themes.THEME_SANDBOX)), "L6:colour")

    def test_it_carries_every_rudi_in_order(self) -> None:
        for index, label in enumerate(themes.RUDIS, start=1):
            row = next(r for r in self.anchor.rows if r.datum_address == f"0-0-{index}")
            self.assertEqual(row.raw[1], [label])


class TheSeeds(unittest.TestCase):
    def test_the_register_only_grows(self) -> None:
        self.assertEqual(themes.THEME_TOKENS[:len(TOKENS_2026_11_25)], TOKENS_2026_11_25)
        self.assertEqual(len(set(themes.THEME_TOKENS)), len(themes.THEME_TOKENS))

    def test_every_seed_sets_every_token(self) -> None:
        for theme_id, colours in themes.SEED_THEMES.items():
            with self.subTest(theme=theme_id):
                self.assertEqual(tuple(t for t, _c in colours), themes.THEME_TOKENS)

    def test_the_ground_seed_is_the_stylesheets_root(self) -> None:
        # Until 2026-11-25 the other four were compared with their `body.theme-*` blocks too
        # (P4a, at 9fb2fdf98). P4b deleted the blocks; the mint is now the seeds' one reader.
        css = (STATIC_DIR / "portal.css").read_text(encoding="utf-8")
        ground = _block(css, ":root")
        self.assertTrue(set(themes.THEME_TOKENS) <= set(ground), "every token is a :root property")
        self.assertEqual(dict(themes.SEED_THEMES[themes.GROUND_THEME]),
                         {t: ground[t] for t in themes.THEME_TOKENS})


class TheShell(unittest.TestCase):
    """The shell names no theme: the stylesheet draws the ground, the page carries the
    library, and the script applies whatever the page carries."""

    def test_the_stylesheet_and_the_script_name_no_theme(self) -> None:
        css = (STATIC_DIR / "portal.css").read_text(encoding="utf-8")
        script = (STATIC_DIR / "portal.js").read_text(encoding="utf-8")
        for theme_id in themes.SEED_THEMES:
            with self.subTest(theme=theme_id):
                self.assertNotRegex(css, rf"\.theme-{theme_id}\b")
                if theme_id != themes.GROUND_THEME:
                    self.assertNotIn(f'"{theme_id}"', script)
        self.assertIn('getElementById("v2-portal-themes")', script)

    @unittest.skipIf(flask is None, "the local host needs the ui extra")
    def test_the_page_carries_the_library_its_store_keeps(self) -> None:
        from micyte.ui.local_host import create_local_app

        with tempfile.TemporaryDirectory(prefix="theme_page_") as tmp, \
                mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop(IDENTITY_POLICY_TOKEN, None)
            db = Path(tmp) / "s.sqlite3"
            store = SqliteSystemDatumStoreAdapter(db)
            store.read_documents_by_sandbox(tenant_id="fnd", sandbox="x")

            def carried() -> dict:
                html = create_local_app(str(db)).test_client().get(
                    "/portal/compendium").get_data(as_text=True)
                match = re.search(r'<script type="application/json" id="v2-portal-themes">'
                                  r"(.*?)</script>", html, re.S)
                self.assertIsNotNone(match, "the page carries no theme library")
                return json.loads(match.group(1))

            self.assertEqual(carried(), {"themes": [], "chosen": "", "door": ""})
            themes.write_library(store, MSN)
            page = carried()
            self.assertEqual([t["id"] for t in page["themes"]],
                             ["paper", "forest", "midnight", "ocean", "spore"])
            self.assertEqual(page["themes"][2]["tokens"], dict(themes.SEED_THEMES["midnight"]))
            # The local host keeps no one's choice: no door, so the browser's cache is all.
            self.assertEqual((page["chosen"], page["door"]), ("", ""))

    def test_the_page_keeps_only_a_choice_the_library_holds(self) -> None:
        library = {"themes": [{"id": "paper", "title": "Paper", "tokens": {}}],
                   "refused": [], "error": ""}
        with mock.patch.object(themes, "read_themes", lambda _engine: library):
            page = themes.page_themes(None, chosen="neon", door="/door")
        self.assertEqual((page["chosen"], page["door"]), ("", "/door"))
        empty = {"themes": [], "refused": [], "error": ""}
        with mock.patch.object(themes, "read_themes", lambda _engine: empty):
            self.assertEqual(themes.page_themes(None, chosen="paper", door="/door"),
                             {"themes": [], "chosen": "", "door": ""})


class TheLibrary(unittest.TestCase):
    def setUp(self) -> None:
        env = mock.patch.dict(os.environ, {}, clear=False)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop(IDENTITY_POLICY_TOKEN, None)
        tmp = tempfile.TemporaryDirectory(prefix="theme_library_")
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "s.sqlite3"
        self.store = SqliteSystemDatumStoreAdapter(self.db)

    def test_a_written_library_reads_back_ground_first(self) -> None:
        written = themes.write_library(self.store, MSN)
        self.assertEqual([d.canonical_name for d in written][:2], ["anchor", "lcl_domain"])
        library = themes.read_themes(Engine.open(self.db))
        self.assertEqual((library["error"], library["refused"]), ("", []))
        self.assertEqual([t["id"] for t in library["themes"]],
                         ["paper", "forest", "midnight", "ocean", "spore"])
        for theme in library["themes"]:
            self.assertEqual(theme["tokens"], dict(themes.SEED_THEMES[theme["id"]]))
            self.assertEqual(theme["title"], theme["id"].title())

    def test_a_second_library_is_refused_before_anything_is_written(self) -> None:
        themes.write_library(self.store, MSN)
        with self.assertRaises(themes.LibraryHeld):
            themes.write_library(self.store, "3-2-3-99-3")
        held = self.store.read_documents_by_sandbox(tenant_id=themes.TENANT,
                                                    sandbox=themes.THEME_SANDBOX)
        self.assertEqual(len(held), 2 + len(themes.SEED_THEMES))

    def test_a_broken_theme_is_refused_by_name_and_the_rest_still_answer(self) -> None:
        themes.write_library(self.store, MSN, seeds={"paper": themes.SEED_THEMES["paper"]})
        good = themes.theme_document(MSN, "dusk", themes.SEED_THEMES["midnight"])
        rows = list(good.rows)
        top = next(i for i, r in enumerate(rows) if r.datum_address == "8-1-1")
        rows[top] = AuthoritativeDatumDocumentRow(datum_address="8-1-1",
                                                  raw=[["8-1-1", "7-0-1", "99"], ["theme"]])
        broken = themes._document(MSN, "dusk", tuple(rows), role="theme")
        self.store.replace_documents_efficient(tenant_id=themes.TENANT,
                                               replacements=[(None, broken)])
        library = themes.read_themes(Engine.open(self.db))
        self.assertEqual([t["id"] for t in library["themes"]], ["paper"])
        self.assertEqual([r["id"] for r in library["refused"]], ["dusk"])
        self.assertIn("counts 99", library["refused"][0]["reason"])

    def test_a_store_with_no_library_offers_no_themes(self) -> None:
        self.store.read_documents_by_sandbox(tenant_id=themes.TENANT, sandbox="x")
        self.assertEqual(themes.read_themes(Engine.open(self.db))["themes"], [])

    def test_a_theme_id_is_a_document_name(self) -> None:
        for bad in ("Dusk", "dusk-two", "", "../x"):
            with self.subTest(theme_id=bad), self.assertRaises(codec.ThemeError):
                themes.theme_document(MSN, bad, themes.SEED_THEMES["paper"])


class TheCommand(unittest.TestCase):
    def test_seed_then_list_and_refusals(self) -> None:
        with tempfile.TemporaryDirectory(prefix="theme_cmd_") as tmp, \
                mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop(IDENTITY_POLICY_TOKEN, None)
            db = Path(tmp) / "s.sqlite3"

            def run(*argv: str) -> tuple[int, str]:
                out = StringIO()
                with redirect_stdout(out), redirect_stderr(out):
                    code = ui_main(["themes", "--db", str(db), *argv])
                return code, out.getvalue()

            self.assertEqual(run()[0], 2)  # no store
            SqliteSystemDatumStoreAdapter(db).read_documents_by_sandbox(tenant_id="fnd", sandbox="x")
            self.assertIn("keeps no theme library", run()[1])
            self.assertEqual(run("--seed")[0], 2)  # a library is kept by an instance
            code, text = run("--seed", "--msn", MSN)
            self.assertEqual(code, 0)
            self.assertIn("midnight     Midnight     14 colours", text)
            self.assertEqual(run("--seed", "--msn", MSN)[0], 1)


if __name__ == "__main__":
    unittest.main()
