"""A page holding the id it read is answered with the document, not with another one.

A canonical ``lv.`` id ends in the version of the rows it names, and an edit that changes a
row moves it (:func:`micyte.core.mss.content_addressed`). So an id read before an edit names
nothing after it, and whoever still holds it (a page that was open, a link that was kept, a
second tab) is asking for that document as it is now.

:func:`micyte.core.mss.held_under` is how it is found: the ids held at the same address
(prefix, instance, sandbox, name) under another version. The workbench's read follows a
single answer. Before it did, a request for an id the store no longer held was answered
with the listing's preferred document, drawn as though it had been asked for.

Fixture instances only: county 99 does not exist.
"""

from __future__ import annotations

import dataclasses
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from micyte.adapters.sql import SqliteSystemDatumStoreAdapter
from micyte.agro.doc_lib import _make_new_doc, _row
from micyte.core.mss import held_under
from micyte.ports.datum_store import AuthoritativeDatumDocumentCatalogResult
from micyte.tools.workbench_ui.service import _GLOBAL_SURFACE_CACHE, WorkbenchUiReadService

TENANT = "fnd"
MSN = "3-2-3-17-99-1-1-1-1-1"
OTHER = "3-2-3-17-99-1-1-1-1-2"
SANDBOX = "test_farm"


def _doc(name: str, words: str, *, msn: str = MSN, sandbox: str = SANDBOX):
    rows = [_row("1-1-1", [["1-1-1", "0-0-3", "01"], [words]])]
    return _make_new_doc(name, rows, metadata={}, sandbox=sandbox, msn_id=msn)[0]


def _edited(document, words: str):
    """One more row, still under the id the document was read with."""
    return dataclasses.replace(document, rows=(
        *document.rows, _row("1-1-2", [["1-1-2", "0-0-3", "02"], [words]])))


class AnEarlierIdFindsTheDocument(unittest.TestCase):
    def setUp(self) -> None:
        self.read = _doc("plantings", "as read").document_id
        self.now = _doc("plantings", "as it is now").document_id
        self.assertNotEqual(self.read, self.now, "premise: other rows are another id")

    def test_the_same_address_under_another_version_is_found(self) -> None:
        self.assertEqual(held_under(self.read, [self.now]), (self.now,))

    def test_the_id_itself_is_not_another_version_of_itself(self) -> None:
        self.assertEqual(held_under(self.read, [self.read]), ())

    def test_a_namesake_elsewhere_is_another_document(self) -> None:
        elsewhere = [
            _doc("plantings", "x", msn=OTHER).document_id,
            _doc("plantings", "x", sandbox="other_farm").document_id,
            _doc("harvests", "x").document_id,
        ]
        self.assertEqual(held_under(self.read, elsewhere), ())

    def test_two_at_one_address_are_both_answered_in_the_order_given(self) -> None:
        third = _doc("plantings", "a third time").document_id
        self.assertEqual(held_under(self.read, [third, "", self.now, third]), (third, self.now))

    def test_an_id_that_names_no_address_finds_nothing(self) -> None:
        self.assertEqual(held_under("plantings", [self.now]), ())
        self.assertEqual(held_under("", [self.now]), ())
        self.assertEqual(held_under(self.read, ["library:anchor", "plantings"]), ())


class TheWorkbenchReadFollowsTheId(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = TemporaryDirectory(prefix="earlier_id_")
        self.addCleanup(self._tmp.cleanup)
        self.db = Path(self._tmp.name) / "authority.sqlite3"
        self.store = SqliteSystemDatumStoreAdapter(self.db)
        self.store.store_authoritative_catalog(AuthoritativeDatumDocumentCatalogResult(
            tenant_id=TENANT, documents=(), source_files={}, readiness_status={}))
        self.plantings = _doc("plantings", "as read")
        self.harvests = _doc("harvests", "another document")
        self.store.replace_documents_efficient(tenant_id=TENANT, replacements=[
            (None, self.plantings), (None, self.harvests)])
        _GLOBAL_SURFACE_CACHE.clear()
        self.addCleanup(_GLOBAL_SURFACE_CACHE.clear)
        # What a request that names no document draws. The tests below mean something
        # only while that is NOT the document being followed.
        self.preferred = self.drawn("")
        self.assertEqual(self.preferred, self.harvests.document_id, "premise")

    def drawn(self, document_id: str) -> str:
        surface = WorkbenchUiReadService(self.db).read_surface(
            portal_instance_id=TENANT, portal_domain="example.com",
            surface_query={"document": document_id, "sandbox_filter": SANDBOX,
                           "msn_filter": MSN})
        return str(surface["document_id"])

    def edit(self) -> str:
        written = self.store.replace_document_content(
            tenant_id=TENANT, document_id=self.plantings.document_id,
            updated_document=_edited(self.plantings, "added since"))
        self.assertNotEqual(written.document_id, self.plantings.document_id,
                            "premise: the edit moved the id")
        return str(written.document_id)

    def test_the_id_read_before_an_edit_draws_the_document_as_it_is_now(self) -> None:
        self.assertEqual(self.drawn(self.plantings.document_id), self.plantings.document_id)
        written = self.edit()
        self.assertEqual(self.drawn(self.plantings.document_id), written)
        self.assertEqual(self.drawn(written), written)

    def test_an_id_no_document_was_ever_held_under_still_draws_the_preferred_one(self) -> None:
        self.edit()
        never = _doc("orchards", "never stored").document_id
        self.assertEqual(self.drawn(never), self.preferred)

    def test_two_documents_at_the_address_are_not_chosen_between(self) -> None:
        # Not a state an edit leaves: the same-id door can be handed any id, so the
        # address can be made to hold two. Which was meant is not the read's to guess.
        self.edit()
        self.store.replace_documents_efficient(tenant_id=TENANT, replacements=[
            (None, _doc("plantings", "a second document at the address"))])
        self.assertEqual(self.drawn(self.plantings.document_id), self.preferred)


if __name__ == "__main__":
    unittest.main()
