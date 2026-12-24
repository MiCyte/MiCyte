"""An app opened on a sandbox that lacks its documents says which.

An app is enabled for sandboxes and opens on one of them. Enabling provisions nothing, so
an app can be on a sandbox that holds none of what it reads. Left to itself each of its
tools answers in its own words (an error line, an empty table), and none of them names the
document. ``build_panels`` takes one hook for this, ``lacking``: the host that keeps the
record of what is installed where answers what the sandbox does not hold, and the panel
drawn in the app's place is one sentence that names the app, the sandbox and each document.

A host that keeps no such record passes nothing, and every panel is what it was.
"""

from __future__ import annotations

import unittest
from typing import Any
from unittest import mock

from micyte.engine import Engine
from micyte.ui import panels
from micyte.ui.panels import LACKING_SCHEMA, Lacking, build_panels, lacking_panel, lacking_sentence
from micyte.ui_contract import declared, problems


class _Ledger:
    """A tool that counts how often it is built."""

    tool_id = "ledger"
    label = "Ledger"
    built = 0

    def build_panel_payload(self, **_kw: Any) -> dict[str, Any]:
        type(self).built += 1
        return {"container": "record_table", "title": "Ledger", "columns": [], "rows": [],
                "row_count": 0}


class _Diary(_Ledger):
    tool_id = "diary"
    label = "Diary"
    built = 0


def _build(lacking: Any = None, ids: tuple[str, ...] = ("ledger", "diary")) -> list[dict[str, Any]]:
    tools = {"ledger": _Ledger(), "diary": _Diary()}
    with mock.patch("micyte.tools.get", tools.get), \
            mock.patch("micyte.channels.get", lambda _tid: None):
        return build_panels(Engine.open(None), ids, sandbox_id="north_field", lacking=lacking)


class TheSentence(unittest.TestCase):
    def test_it_names_the_app_the_sandbox_and_each_document(self) -> None:
        said = lacking_sentence("Ledger", "north_field", Lacking(documents=("accounts",)))
        self.assertEqual(
            said,
            "Ledger reads accounts, and north_field holds no document by that name. "
            "Open Ledger on a sandbox that holds them, or add them to north_field.")

    def test_several_documents_are_each_named(self) -> None:
        said = lacking_sentence(
            "Ledger", "north_field", Lacking(documents=("accounts", "entries", "periods")))
        self.assertIn("Ledger reads accounts, entries and periods, and", said)
        self.assertIn("holds no documents by those names", said)

    def test_a_choice_is_given_whole(self) -> None:
        only = lacking_sentence("Ledger", "north_field", Lacking(any_of=("jobs", "orders")))
        self.assertTrue(only.startswith(
            "Ledger needs one of jobs and orders, and north_field holds none of them."))
        both = lacking_sentence(
            "Ledger", "north_field", Lacking(documents=("accounts",), any_of=("jobs", "orders")))
        self.assertIn("holds no document by that name. It also needs one of jobs and orders",
                      both)

    def test_a_field_the_anchor_does_not_define_sends_the_reader_elsewhere(self) -> None:
        """Adding a document would not help, so the sentence does not offer to."""
        said = lacking_sentence("Ledger", "north_field", Lacking(fields=("price",)))
        self.assertEqual(
            said,
            "Ledger writes price, and north_field's anchor defines no field by that name. "
            "No document added to north_field changes what its anchor defines. "
            "Open Ledger on another sandbox.")
        both = lacking_sentence("Ledger", "north_field",
                                Lacking(documents=("accounts",), fields=("price", "quantity")))
        self.assertEqual(
            both,
            "Ledger reads accounts, and north_field holds no document by that name. "
            "It also writes price and quantity, and north_field's anchor defines no fields "
            "by those names. No document added to north_field changes what its anchor "
            "defines. Open Ledger on another sandbox.")
        self.assertTrue(Lacking(fields=("price",)))

    def test_nothing_lacking_is_falsy_so_the_app_is_built(self) -> None:
        self.assertFalse(Lacking())
        self.assertTrue(Lacking(documents=("a",)))
        self.assertTrue(Lacking(any_of=("a", "b")))


class ThePanelDrawnInTheAppsPlace(unittest.TestCase):
    def setUp(self) -> None:
        _Ledger.built = _Diary.built = 0

    def test_the_app_is_not_built_and_its_panel_is_the_sentence(self) -> None:
        asked: list[str] = []

        def lacking(tool_id: str) -> Lacking | None:
            asked.append(tool_id)
            return Lacking(documents=("accounts",)) if tool_id == "ledger" else None

        ledger, diary = _build(lacking)
        self.assertEqual(asked, ["ledger", "diary"])
        self.assertEqual((_Ledger.built, _Diary.built), (0, 1))
        self.assertEqual((ledger["tool_id"], ledger["tool_label"]), ("ledger", "Ledger"))
        said = ledger["panel_payload"]
        self.assertEqual(said["schema"], LACKING_SCHEMA)
        self.assertEqual(said["title"], "Ledger")
        self.assertEqual(said["empty_text"],
                         lacking_sentence("Ledger", "north_field", Lacking(documents=("accounts",))))
        # nothing failed: it is not drawn as an error
        self.assertNotIn("error", said)
        self.assertNotEqual(diary["panel_payload"].get("schema"), LACKING_SCHEMA)

    def test_an_answer_that_lacks_nothing_builds_the_app(self) -> None:
        for answer in (None, Lacking()):
            with self.subTest(answer=answer):
                _Ledger.built = 0
                (ledger,) = _build(lambda _tid, answer=answer: answer, ids=("ledger",))
                self.assertEqual(_Ledger.built, 1)
                self.assertNotEqual(ledger["panel_payload"].get("schema"), LACKING_SCHEMA)

    def test_a_host_that_passes_nothing_draws_what_it_drew(self) -> None:
        self.assertEqual(_build(), _build(lambda _tid: None))
        self.assertEqual((_Ledger.built, _Diary.built), (2, 2))

    def test_the_panel_is_a_kind_the_shell_already_draws_with_only_its_declared_keys(self) -> None:
        said = lacking_panel("Ledger", "north_field", Lacking(documents=("accounts",)))
        self.assertIn(said["container"], declared())
        self.assertEqual(problems(said), [])

    def test_the_hook_is_exported(self) -> None:
        for name in ("LACKING_SCHEMA", "Lacking", "lacking_panel", "lacking_sentence"):
            self.assertIn(name, panels.__all__)


if __name__ == "__main__":
    unittest.main()
