"""Files that follow a re-key are re-filed in ONE transaction, read one at a time.

An artifact's slot is the n-th file of its kind on a tree, so deleting one re-addresses
every later file, and each file's name carries its slot (`artifact.filed_name`). The tree
editor re-files them through `refile_artifact_documents`: the renamed files written, the
old ids and the dropped files removed, all or nothing. What is held here, on a store built
from nothing:

* a delete's whole re-file — renames and the removal together — leaves each slot answering
  with the bytes that moved into it, and the dropped file gone;
* a file whose new id is a neighbour's OLD id (the same bytes, one slot along) survives
  the removal of that old id, in the order that would lose it;
* the documents may be a generator reading the same store as it goes;
* anything refused, or a generator that raises, writes and removes nothing;
* another sandbox's and another instance's files are never touched.
"""

from __future__ import annotations

import dataclasses
import os
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from micyte.adapters.sql import SqliteSystemDatumStoreAdapter
from micyte.adapters.sql.datum_store import NonCanonicalDocumentIdError, NonCatalogPrefixError
from micyte.core.datum_documents import AuthoritativeDatumDocument, AuthoritativeDatumDocumentRow
from micyte.core.datum_ops.artifact import (
    artifact_digest,
    decode_artifact,
    encode_artifact,
    filed_name,
)
from micyte.core.document_naming import format_canonical_document_id, parse_canonical_document_id

TENANT = "fnd"
OURS = "3-2-3-9-1"      # synthetic: a public test names no live msn
THEIRS = "3-2-3-9-2"
SANDBOX = "trade"


def _artifact(msn: str, sandbox: str, address: str, blob: bytes) -> AuthoritativeDatumDocument:
    """A file as the tree files it: named by its sandbox and slot, recording its sandbox."""
    digest = artifact_digest(blob)
    return AuthoritativeDatumDocument(
        document_id=f"art.{msn}.{filed_name(sandbox, address)}.{digest}",
        source_kind="sandbox_source", document_name=f"{address}.bin",
        relative_path=f"{sandbox}/{address}.bin", canonical_name=address, tool_id=sandbox,
        document_metadata={"title": "a photograph.png", "artifact_kind": "image",
                           "bytes": len(blob), "sha256": digest, "sandbox": sandbox},
        rows=tuple(AuthoritativeDatumDocumentRow(datum_address=row_address, raw=[row, []])
                   for row_address, row in encode_artifact(blob, boolean_parent="1-1-3")))


def slot(n: int) -> str:
    return f"1-1-4-1-{n}"


class _Store(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = SqliteSystemDatumStoreAdapter(os.path.join(tmp.name, "s.sqlite3"))
        self.blobs = {n: b"file %d " % n + bytes([n]) * 300 for n in range(1, 5)}

    def file(self, n: int, blob: bytes, *, msn: str = OURS, sandbox: str = SANDBOX) -> None:
        self.store.store_artifact_document(
            tenant_id=TENANT, document=_artifact(msn, sandbox, slot(n), blob))

    def filed(self, *, msn: str = OURS, sandbox: str = SANDBOX) -> dict[str, dict]:
        return self.store.artifacts_filed_in(tenant_id=TENANT, msn_id=msn, sandbox=sandbox)

    def bytes_at(self, address: str, **where) -> bytes:
        found = self.store.read_artifact_document(
            tenant_id=TENANT, document_id=self.filed(**where)[address]["document_id"])
        return decode_artifact(row.raw[0] for row in found.rows)

    def moved(self, moves: dict[str, str], filed: dict[str, dict]):
        """The re-filed documents, read from the store as they are yielded."""
        for old, new in moves.items():
            document = self.store.read_artifact_document(
                tenant_id=TENANT, document_id=filed[old]["document_id"])
            parsed = parse_canonical_document_id(str(document.document_id))
            yield dataclasses.replace(
                document,
                document_id=format_canonical_document_id(
                    prefix="art", msn_id=parsed.msn_id, sandbox=None,
                    name=filed_name(SANDBOX, new), version_hash=parsed.version_hash),
                document_name=f"{new}.bin", relative_path=f"{SANDBOX}/{new}.bin")

    def delete_first(self, n: int) -> dict[str, int]:
        """Re-file as the tree editor does when the first of ``n`` files is deleted."""
        filed = self.filed()
        # Highest slot first: the order in which a written id meets a neighbour's old one.
        moves = {slot(i): slot(i - 1) for i in range(n, 1, -1)}
        return self.store.refile_artifact_documents(
            tenant_id=TENANT, documents=self.moved(moves, filed),
            remove=[filed[old]["document_id"] for old in moves] + [filed[slot(1)]["document_id"]])


class ADeleteIsReFiledWhole(_Store):
    def test_each_slot_answers_with_the_bytes_that_moved_into_it(self) -> None:
        for n, blob in self.blobs.items():
            self.file(n, blob)
        out = self.delete_first(4)
        self.assertEqual(out, {"written": 3, "removed": 4})
        self.assertEqual(sorted(self.filed()), [slot(1), slot(2), slot(3)])
        self.assertEqual([self.bytes_at(slot(i)) for i in (1, 2, 3)],
                         [self.blobs[2], self.blobs[3], self.blobs[4]])
        held = [entry["document_id"] for entry in
                self.store.list_artifact_documents(tenant_id=TENANT, msn_id=OURS)]
        self.assertEqual(len(held), 3)

    def test_a_new_id_that_is_a_neighbours_old_id_survives(self) -> None:
        self.blobs[3] = self.blobs[2]
        for n, blob in self.blobs.items():
            self.file(n, blob)
        out = self.delete_first(4)
        # Three written, and of the four old ids one was just written again.
        self.assertEqual(out, {"written": 3, "removed": 3})
        self.assertEqual([self.bytes_at(slot(i)) for i in (1, 2, 3)],
                         [self.blobs[2], self.blobs[2], self.blobs[4]])

    def test_another_sandbox_and_another_instance_are_untouched(self) -> None:
        for n, blob in self.blobs.items():
            self.file(n, blob)
        self.file(1, b"theirs", sandbox="cts_gis")
        self.file(1, b"elsewhere", msn=THEIRS)
        self.delete_first(4)
        self.assertEqual(self.bytes_at(slot(1), sandbox="cts_gis"), b"theirs")
        self.assertEqual(self.bytes_at(slot(1), msn=THEIRS), b"elsewhere")

    def test_nothing_asked_is_nothing_done(self) -> None:
        self.assertEqual(self.store.refile_artifact_documents(tenant_id=TENANT),
                         {"written": 0, "removed": 0})


class ARefusalWritesNothing(_Store):
    def setUp(self) -> None:
        super().setUp()
        for n in (1, 2, 3):
            self.file(n, self.blobs[n])
        self.before = self.filed()

    def unchanged(self) -> None:
        self.assertEqual(self.filed(), self.before)

    def test_a_generator_that_raises_part_way(self) -> None:
        def broken():
            yield from self.moved({slot(2): slot(1)}, self.before)
            raise LookupError("the second file is not stored")

        with self.assertRaises(LookupError):
            self.store.refile_artifact_documents(
                tenant_id=TENANT, documents=broken(),
                remove=[self.before[slot(1)]["document_id"]])
        self.unchanged()

    def test_a_document_that_is_not_an_artifact(self) -> None:
        moved = next(self.moved({slot(2): slot(1)}, self.before))
        catalog = dataclasses.replace(moved, document_id="lv." + moved.document_id[4:])
        with self.assertRaises(NonCatalogPrefixError):
            self.store.refile_artifact_documents(
                tenant_id=TENANT, documents=[catalog],
                remove=[self.before[slot(1)]["document_id"]])
        self.unchanged()

    def test_a_removal_that_is_not_an_artifact(self) -> None:
        with self.assertRaises(NonCatalogPrefixError):
            self.store.refile_artifact_documents(
                tenant_id=TENANT, documents=self.moved({slot(2): slot(1)}, self.before),
                remove=[f"lv.{OURS}.{SANDBOX}.notes.{'0' * 64}"])
        self.unchanged()

    def test_a_document_id_that_is_not_canonical(self) -> None:
        moved = next(self.moved({slot(2): slot(1)}, self.before))
        with self.assertRaises(NonCanonicalDocumentIdError):
            self.store.refile_artifact_documents(
                tenant_id=TENANT, documents=[dataclasses.replace(moved, document_id="art.x")])
        self.unchanged()

    def test_one_id_given_twice(self) -> None:
        moved = next(self.moved({slot(2): slot(1)}, self.before))
        with self.assertRaises(ValueError):
            self.store.refile_artifact_documents(tenant_id=TENANT, documents=[moved, moved])
        self.unchanged()


if __name__ == "__main__":
    unittest.main()
