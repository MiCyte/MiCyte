"""An edit leaves a document under the id its rows give it, and its readers are found.

A canonical ``lv.`` id ends in the version of the rows it names. A sandbox that reads the
document pins that segment, so the segment is the whole of what tells a reader the owner
has edited: a pin equal to it is current, a pin behind it is an update on offer.

That only works if every writer keeps the segment true. A writer that changes a row and
hands back the id it read leaves the readers reading "current" over rows they have never
seen. So the rule has one statement, :func:`micyte.core.mss.content_addressed`, and the
store has one door for an in-place edit that applies it,
``SqliteSystemDatumStoreAdapter.replace_document_content``.

The other half is the owner's question. :func:`micyte.core.sources.readers_of` answers
"who pinned this", by the same rule a reader's own page locates and judges a pin with, so
an owner is told about exactly the pins whose readers will be told.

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
from micyte.core import instance_baseline as baseline
from micyte.core.datum_documents import (
    AuthoritativeDatumDocument,
    AuthoritativeDatumDocumentSummary,
)
from micyte.core.mss import compute_mss_hash, content_addressed
from micyte.core.sources import FRESH, STALE, UNVERIFIABLE, readers_of, resolve_sources
from micyte.ports.datum_store import (
    AuthoritativeDatumDocumentCatalogResult,
    AuthoritativeDatumDocumentRequest,
)

TENANT = "fnd"
OWNER = "3-2-3-17-99-1-1-1-1-2"
READER = "3-2-3-17-99-1-1-1-1-1"
OTHER = "3-2-3-17-99-1-1-1-1-3"
SANDBOX = "test_farm"


def _doc(msn: str, sandbox: str, name: str, rows: list):
    return _make_new_doc(name, rows, metadata={}, sandbox=sandbox, msn_id=msn)[0]


def _version(document) -> str:
    return str(document.document_id).rsplit(".", 1)[-1]


def _offered(msn: str = OWNER, words: str = "the owner's"):
    return _doc(msn, "library", "anchor", [_row("1-1-1", [["1-1-1", "0-0-3", "01"], [words]])])


def _edited(document, words: str = "the owner's, edited"):
    """The same document with one more row, still under the id it was read with."""
    return dataclasses.replace(document, rows=(
        *document.rows, _row("1-1-2", [["1-1-2", "0-0-3", "02"], [words]])))


def _log(digest: str, *, msn: str = READER, owner: str = OWNER):
    rows = baseline.seeded_local_domain_rows(
        "farm", sources=((f"{owner}.library_anchor", digest),))
    return _doc(msn, SANDBOX, "lcl_domain", list(rows))


def _manifest(digest: str, *, msn: str):
    """A manifest in ``msn``'s farm sandbox, pinning ``msn``'s own ``library/anchor``."""
    cells = ["4-1-1", "rf.3-1-3", "library_anchor", "rf.3-1-12", f"sha256:{digest}",
             "rf.3-1-14", "datum_document"]
    return _doc(msn, SANDBOX, "sources", [
        _row("4-9-1", [["4-9-1", "rf.3-1-3", "sources"], ["sources"]]),
        _row("4-1-1", [cells, ["library_anchor"]])])


class ContentDecidesTheId(unittest.TestCase):
    def test_changed_rows_move_the_last_segment_and_nothing_else(self) -> None:
        offered = _offered()
        edited = _edited(offered)
        self.assertEqual(edited.document_id, offered.document_id, "the writer's mistake")

        written = content_addressed(edited)

        self.assertNotEqual(written.document_id, offered.document_id)
        self.assertEqual(written.document_id.rpartition(".")[0],
                         offered.document_id.rpartition(".")[0])
        self.assertEqual(
            _version(written),
            str(compute_mss_hash(edited)["version_hash"]).removeprefix("sha256:"))
        self.assertEqual(written.rows, edited.rows)
        self.assertEqual(written.document_name, edited.document_name)

    def test_a_document_whose_id_is_already_its_content_is_handed_back_itself(self) -> None:
        offered = _offered()
        self.assertIs(content_addressed(offered), offered)
        once = content_addressed(_edited(offered))
        self.assertIs(content_addressed(once), once, "applying the rule twice changes nothing")

    def test_an_id_with_no_version_segment_is_left_alone(self) -> None:
        legacy = dataclasses.replace(_edited(_offered()), document_id="library:anchor")
        self.assertIs(content_addressed(legacy), legacy)

    def test_a_files_id_names_its_bytes_and_is_left_alone(self) -> None:
        file_id = f"art.{OWNER}.photo.{'a' * 64}"
        held = dataclasses.replace(_edited(_offered()), document_id=file_id)
        self.assertIs(content_addressed(held), held)


class TheStoreWritesAnEditUnderItsContent(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = TemporaryDirectory(prefix="content_id_")
        self.addCleanup(self._tmp.cleanup)
        self.store = SqliteSystemDatumStoreAdapter(Path(self._tmp.name) / "authority.sqlite3")
        self.store.store_authoritative_catalog(AuthoritativeDatumDocumentCatalogResult(
            tenant_id=TENANT, documents=(), source_files={}, readiness_status={}))
        self.offered = _offered()
        self.log = _log(_version(self.offered))
        self.store.replace_documents_efficient(
            tenant_id=TENANT, replacements=[(None, self.offered), (None, self.log)])

    def held(self) -> list:
        return list(self.store.read_authoritative_datum_documents(
            AuthoritativeDatumDocumentRequest(tenant_id=TENANT)).documents)

    def test_the_edit_is_stored_under_the_new_id_and_the_prior_names_nothing(self) -> None:
        written = self.store.replace_document_content(
            tenant_id=TENANT, document_id=self.offered.document_id,
            updated_document=_edited(self.offered))

        ids = {str(document.document_id) for document in self.held()}
        self.assertIn(written.document_id, ids)
        self.assertNotIn(self.offered.document_id, ids)
        self.assertEqual(len(ids), 2, "one document moved; none was added")
        identity = self.store.read_document_version_identity(
            tenant_id=TENANT, document_id=written.document_id)
        self.assertEqual(str(identity["version_hash"]).removeprefix("sha256:"), _version(written))
        stored = self.store.read_authoritative_document(
            tenant_id=TENANT, document_id=written.document_id)
        self.assertEqual(len(stored.rows), 2)

    def test_the_readers_pin_is_behind_once_the_owner_has_edited(self) -> None:
        """The whole sentence: the owner edits, the pin stays, the reader is told."""
        before = resolve_sources(self.held(), sandbox=SANDBOX, msn=READER, versions=True)
        self.assertEqual([found.status for found in before.sources], [FRESH])

        self.store.replace_document_content(
            tenant_id=TENANT, document_id=self.offered.document_id,
            updated_document=_edited(self.offered))

        after = resolve_sources(self.held(), sandbox=SANDBOX, msn=READER, versions=True)
        [found] = after.sources
        self.assertEqual(found.status, STALE)
        self.assertTrue(found.has_update)
        self.assertEqual(found.row.recorded_hash.removeprefix("sha256:"),
                         _version(self.offered), "the pin did not move")

    def test_a_write_that_changes_no_row_keeps_the_id(self) -> None:
        written = self.store.replace_document_content(
            tenant_id=TENANT, document_id=self.offered.document_id,
            updated_document=self.offered)
        self.assertEqual(written.document_id, self.offered.document_id)
        self.assertIn(self.offered.document_id,
                      {str(document.document_id) for document in self.held()})


class AnOwnerAsksWhoPinnedIt(unittest.TestCase):
    def test_every_pin_that_names_the_document_is_found_wherever_it_is_written(self) -> None:
        offered = _offered()
        documents = [
            offered,
            _log(_version(offered)),                    # READER: on its tree, current
            _log("0" * 64, msn=OTHER),                  # OTHER: on its tree, behind
            _manifest("", msn=OWNER),                   # the owner's own farm: pins no hash
        ]

        found = readers_of(documents, document_id=offered.document_id)

        self.assertEqual(
            sorted((reader.msn, reader.sandbox, reader.row.pinned_in, reader.status)
                   for reader in found),
            sorted([(READER, SANDBOX, "local_domain", FRESH),
                    (OTHER, SANDBOX, "local_domain", STALE),
                    (OWNER, SANDBOX, "manifest", UNVERIFIABLE)]))
        self.assertEqual([reader.has_update for reader in found if reader.msn == OTHER], [True])

    def test_a_namesake_in_another_instance_has_its_own_readers(self) -> None:
        """Two instances each hold ``library/anchor``. A pin names ONE of them."""
        offered, namesake = _offered(), _offered(OTHER, "another instance's")
        documents = [offered, namesake, _log(_version(offered))]

        self.assertEqual(len(readers_of(documents, document_id=offered.document_id)), 1)
        self.assertEqual(readers_of(documents, document_id=namesake.document_id), ())

    def test_a_rows_free_index_is_enough_and_only_the_pin_carriers_are_read(self) -> None:
        offered = _offered()
        bystander = _doc(READER, SANDBOX, "fields",
                         [_row("1-1-1", [["1-1-1", "0-0-3", "01"], ["a field"]])])
        log = _log(_version(offered))
        by_id = {str(document.document_id): document for document in (offered, bystander, log)}
        index = [AuthoritativeDatumDocumentSummary(
            document_id=str(document.document_id), source_kind=document.source_kind,
            document_name=document.document_name, relative_path=document.relative_path,
            canonical_name=document.canonical_name, row_count=len(document.rows))
            for document in by_id.values()]
        loaded: list[str] = []

        def load(document_id: str) -> AuthoritativeDatumDocument:
            loaded.append(document_id)
            return by_id[document_id]

        [reader] = readers_of(index, document_id=offered.document_id, load_document=load)

        self.assertEqual((reader.msn, reader.status), (READER, FRESH))
        self.assertEqual(loaded, [str(log.document_id)], "the one document a pin is written in")

    def test_an_id_that_is_not_canonical_has_no_readers(self) -> None:
        self.assertEqual(readers_of([_offered()], document_id="library:anchor"), ())


if __name__ == "__main__":
    unittest.main()
