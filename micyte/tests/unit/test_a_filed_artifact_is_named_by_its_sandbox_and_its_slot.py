"""A filed artifact is named by its sandbox and its slot, and found by both.

An `art.` id has no sandbox segment — `art.<msn>.<name>.<hash>` — and an artifact's slot is
an address in one sandbox's tree. Every tree mints its first image at the same address, so a
name that is the slot alone is unique within a tree and not within an instance: the store
keeps one indexed document per `(msn, name)`, and the second sandbox to file an artifact
would replace the first sandbox's.

So the name says both (`artifact.filed_name`), and the store answers "what did THIS sandbox
file" (`artifacts_filed_in`). What is held here, on a store built from nothing:

* the name reads back to the pair it was made from, whatever the sandbox token holds;
* two sandboxes of one instance keep a file each at the same slot, the same bytes included;
* an artifact named by its slot alone — every one written before the name said more — is
  found by the sandbox its own metadata records and by no other;
* another instance's files are never answered.
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
import zipfile
from datetime import UTC, datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from micyte.adapters.sql import SqliteSystemDatumStoreAdapter
from micyte.adapters.sql import instance_archive as ia
from micyte.core.datum_documents import AuthoritativeDatumDocument, AuthoritativeDatumDocumentRow
from micyte.core.datum_ops.artifact import (
    artifact_digest,
    artifact_identity,
    decode_artifact,
    encode_artifact,
    filed_in,
    filed_name,
)
from micyte.core.document_naming import parse_canonical_document_id

TENANT = "fnd"
OURS = "3-2-3-9-1"      # synthetic: a public test names no live msn
THEIRS = "3-2-3-9-2"
SLOT = "1-1-4-1-1"      # where every baseline tree mints its first image
NOW = datetime(2026, 11, 20, 12, 0, 0, tzinfo=UTC)


def _artifact(msn: str, sandbox: str, slot: str, blob: bytes, *, qualified: bool = True,
              recorded: str | None = None) -> AuthoritativeDatumDocument:
    digest = artifact_digest(blob)
    name = filed_name(sandbox, slot) if qualified else slot
    meta = {"title": "a photograph.png", "artifact_kind": "image", "bytes": len(blob),
            "sha256": digest}
    if recorded is None:
        meta["sandbox"] = sandbox
    elif recorded:
        meta["sandbox"] = recorded
    return AuthoritativeDatumDocument(
        document_id=f"art.{msn}.{name}.{digest}", source_kind="sandbox_source",
        document_name=f"{slot}.bin", relative_path=f"{sandbox}/{slot}.bin",
        canonical_name=slot, tool_id=sandbox, document_metadata=meta,
        rows=tuple(AuthoritativeDatumDocumentRow(datum_address=address, raw=[row, []])
                   for address, row in encode_artifact(blob, boolean_parent="1-1-3")))


class TheName(unittest.TestCase):
    def test_it_reads_back_to_the_pair_it_was_made_from(self) -> None:
        for sandbox in ("trade", "cts_gis", "a_b_c", "client-3-2-3-9-1", "x_1-2"):
            with self.subTest(sandbox=sandbox):
                self.assertEqual(filed_in(filed_name(sandbox, SLOT)), (sandbox, SLOT))

    def test_it_is_one_segment_of_a_canonical_id(self) -> None:
        parsed = parse_canonical_document_id(
            f"art.{OURS}.{filed_name('cts_gis', SLOT)}.{'a' * 64}")
        self.assertEqual((parsed.prefix, parsed.msn_id, parsed.sandbox, parsed.name),
                         ("art", OURS, None, f"cts_gis_{SLOT}"))

    def test_a_files_identity_is_stated_once_for_every_door(self) -> None:
        """Filing and re-filing take a file's identity from one statement (review DRT-8);
        three doors spelled the id, the file name, the path and the tool apart."""
        digest = "a" * 64
        self.assertEqual(artifact_identity(OURS, "cts_gis", SLOT, digest), {
            "document_id": f"art.{OURS}.cts_gis_{SLOT}.{digest}",
            "document_name": f"{SLOT}.bin", "relative_path": f"cts_gis/{SLOT}.bin",
            "canonical_name": SLOT, "tool_id": "cts_gis"})
        with self.assertRaises(ValueError):
            artifact_identity(OURS, "", SLOT, digest)

    def test_a_name_with_no_sandbox_in_it_is_a_slot_alone(self) -> None:
        for name in (SLOT, "agreement", "signed_copy", "_1-1", "trade_", ""):
            with self.subTest(name=name):
                self.assertEqual(filed_in(name), ("", name))

    def test_a_pair_that_would_not_read_back_is_refused(self) -> None:
        for sandbox, slot in (("", SLOT), (" trade", SLOT), ("a.b", SLOT), ("trade", ""),
                              ("trade", "1-a"), ("trade", "1--1"), ("trade", "1-1-"),
                              ("trade", "trade_1-1")):
            with self.subTest(sandbox=sandbox, slot=slot), self.assertRaises(ValueError):
                filed_name(sandbox, slot)


class WhatASandboxFiled(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="filed_artifacts_")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = SqliteSystemDatumStoreAdapter(self.root / "store.sqlite3")
        self.first, self.second = os.urandom(2100), os.urandom(900)

    def _keep(self, *documents: AuthoritativeDatumDocument) -> list[str]:
        for document in documents:
            self.store.store_artifact_document(tenant_id=TENANT, document=document)
        return [d.document_id for d in documents]

    def _filed(self, sandbox: str, msn: str = OURS, **more) -> dict:
        return self.store.artifacts_filed_in(
            tenant_id=TENANT, msn_id=msn, sandbox=sandbox, **more)

    def _bytes(self, entry: dict) -> bytes:
        read = self.store.read_artifact_document(
            tenant_id=TENANT, document_id=entry["document_id"])
        return decode_artifact(r.raw[0] for r in read.rows)

    def test_two_sandboxes_keep_a_file_each_at_the_same_slot(self) -> None:
        a, b = self._keep(_artifact(OURS, "trade", SLOT, self.first),
                          _artifact(OURS, "notes", SLOT, self.second))
        listed = {e["document_id"] for e in self.store.list_artifact_documents(
            tenant_id=TENANT, msn_id=OURS)}
        self.assertEqual(listed, {a, b})
        self.assertEqual(self._bytes(self._filed("trade")[SLOT]), self.first)
        self.assertEqual(self._bytes(self._filed("notes")[SLOT]), self.second)

    def test_the_same_bytes_in_both_are_two_documents(self) -> None:
        a, b = self._keep(_artifact(OURS, "trade", SLOT, self.first),
                          _artifact(OURS, "notes", SLOT, self.first))
        self.assertNotEqual(a, b)
        self.assertEqual(self._filed("trade")[SLOT]["document_id"], a)
        self.assertEqual(self._filed("notes")[SLOT]["document_id"], b)

    def test_a_slot_alone_belongs_to_the_sandbox_its_document_records(self) -> None:
        old, = self._keep(_artifact(OURS, "trade", SLOT, self.first, qualified=False))
        self.assertEqual(self._filed("trade")[SLOT]["document_id"], old)
        self.assertEqual(self._filed("notes"), {})
        self.assertEqual(self._filed("notes", slot=SLOT), {})

    def test_a_slot_alone_that_records_no_sandbox_is_nobodys(self) -> None:
        self._keep(_artifact(OURS, "trade", SLOT, self.first, qualified=False, recorded=""))
        self.assertEqual(self._filed("trade"), {})
        self.assertEqual(len(self.store.list_artifact_documents(
            tenant_id=TENANT, msn_id=OURS)), 1)

    def test_a_name_that_says_its_sandbox_wins_over_what_the_metadata_says(self) -> None:
        # The id is the address; a copied or mistaken metadata value does not move a file.
        kept, = self._keep(_artifact(OURS, "trade", SLOT, self.first, recorded="notes"))
        self.assertEqual(self._filed("trade")[SLOT]["document_id"], kept)
        self.assertEqual(self._filed("notes"), {})

    def test_a_newer_file_at_a_slot_answers_before_an_older_bare_one(self) -> None:
        old, new = self._keep(
            _artifact(OURS, "trade", SLOT, self.first, qualified=False),
            _artifact(OURS, "trade", SLOT, self.second))
        self.assertEqual(self._filed("trade")[SLOT]["document_id"], new)
        self.assertNotEqual(old, new)

    def test_one_slot_can_be_asked_for_alone(self) -> None:
        self._keep(_artifact(OURS, "trade", SLOT, self.first),
                   _artifact(OURS, "trade", "1-1-4-1-2", self.second),
                   _artifact(OURS, "trade", "1-1-4-1-12", b"twelve"))
        self.assertEqual(list(self._filed("trade")), [SLOT, "1-1-4-1-12", "1-1-4-1-2"])
        only = self._filed("trade", slot="1-1-4-1-2")
        self.assertEqual(list(only), ["1-1-4-1-2"])
        self.assertEqual(only["1-1-4-1-2"]["slot"], "1-1-4-1-2")
        self.assertEqual(self._bytes(only["1-1-4-1-2"]), self.second)

    def test_one_slot_is_asked_of_the_index_by_its_names_alone(self) -> None:
        """The photograph route asks once per photograph, and once listed every artifact the
        instance holds to keep one (review B2, CORE-14)."""
        from unittest import mock

        self._keep(_artifact(OURS, "trade", SLOT, self.first),
                   _artifact(OURS, "trade", "1-1-4-1-2", self.second),
                   _artifact(OURS, "notes", "1-1-4-1-2", b"notes"))
        read: list[str] = []
        real = self.store._artifact_index

        def spy(**where):
            rows = real(**where)
            read.extend(row["name"] for row in rows)
            return rows

        with mock.patch.object(self.store, "_artifact_index", side_effect=spy):
            only = self._filed("trade", slot="1-1-4-1-2")
        self.assertEqual(self._bytes(only["1-1-4-1-2"]), self.second)
        self.assertEqual(read, [filed_name("trade", "1-1-4-1-2")])

    def test_another_instances_files_are_never_answered(self) -> None:
        self._keep(_artifact(THEIRS, "trade", SLOT, self.first),
                   _artifact(THEIRS, "trade", "1-1-4-1-2", self.second, qualified=False))
        self.assertEqual(self._filed("trade"), {})
        self.assertEqual(len(self._filed("trade", msn=THEIRS)), 2)

    def test_the_instance_and_the_sandbox_must_be_named(self) -> None:
        for msn, sandbox in (("", "trade"), (OURS, "")):
            with self.subTest(msn=msn, sandbox=sandbox), self.assertRaises(ValueError):
                self.store.artifacts_filed_in(tenant_id=TENANT, msn_id=msn, sandbox=sandbox)

    def test_an_archive_files_each_under_its_sandbox_by_its_slot(self) -> None:
        a, b = self._keep(_artifact(OURS, "trade", SLOT, b"\x89PNG\r\n\x1a\n" + self.first),
                          _artifact(OURS, "notes", SLOT, b"\x89PNG\r\n\x1a\n" + self.second))
        out = self.root / "ours.zip"
        ia.build_instance_archive(self.store, tenant_id=TENANT, msn_id=OURS, out=out, now=NOW)
        with zipfile.ZipFile(out) as archive:
            names = set(archive.namelist())
            top = next(iter(names)).split("/")[0]
            self.assertIn(f"{top}/files/trade/{SLOT} a photograph.png", names)
            self.assertIn(f"{top}/files/notes/{SLOT} a photograph.png", names)
        target = SqliteSystemDatumStoreAdapter(self.root / "target.sqlite3")
        ia.import_instance_archive(target, out)
        self.assertEqual(
            {e["document_id"] for e in target.list_artifact_documents(
                tenant_id=TENANT, msn_id=OURS)}, {a, b})
        self.assertEqual(
            target.artifacts_filed_in(tenant_id=TENANT, msn_id=OURS, sandbox="notes")[SLOT][
                "document_id"], b)


if __name__ == "__main__":
    unittest.main()
