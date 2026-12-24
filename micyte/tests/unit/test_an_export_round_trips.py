"""An instance's archive restores into an empty store as the instance it was taken from.

What `micyte.adapters.sql.instance_archive` promises, held on a store built from nothing with
two instances in it:

* EXACT: every document comes back with its own id and the same version hash, and every kept
  file byte for byte. A restore that is merely plausible is the failure this exists to prevent.
* ONLY THE INSTANCE: the other instance's documents and files are not in the archive.
* NOTHING IS WRITTEN UNTIL EVERYTHING IS PROVEN: a damaged entry, a store that already holds
  the instance, or a process hashing under another identity policy is refused with the target
  store untouched.
* A file whose rows the encoder would not reproduce travels with its rows and still restores.
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from micyte.adapters.sql import SqliteSystemDatumStoreAdapter
from micyte.adapters.sql import instance_archive as ia
from micyte.core.datum_documents import AuthoritativeDatumDocument, AuthoritativeDatumDocumentRow
from micyte.core.datum_ops.artifact import artifact_digest, decode_artifact, encode_artifact
from micyte.core.datum_semantics.engine import (
    IDENTITY_POLICY_TOKEN,
    build_document_version_identity,
)
from micyte.core.mss.datum_identity import compute_mss_hash

TENANT = "fnd"
OURS = "3-2-3-9-1"      # synthetic: a public test names no live msn
THEIRS = "3-2-3-9-2"
BOOLEAN_PARENT = "1-1-3"
NOW = datetime(2026, 11, 7, 23, 0, 0, tzinfo=UTC)


def _row(iteration: int, node: str, title: str) -> AuthoritativeDatumDocumentRow:
    address = f"4-2-{iteration}"
    return AuthoritativeDatumDocumentRow(
        datum_address=address, raw=[[address, "rf.3-1-2", node, "rf.3-1-3", title], [title]])


def _document(msn: str, sandbox: str, name: str, *rows: AuthoritativeDatumDocumentRow):
    def build(version: str) -> AuthoritativeDatumDocument:
        return AuthoritativeDatumDocument(
            document_id=f"lv.{msn}.{sandbox}.{name}.{version}", source_kind="sandbox_source",
            document_name=f"{name}.json", relative_path=f"{sandbox}/{name}.json",
            canonical_name=name, tool_id=sandbox, rows=rows,
            document_metadata={"title": name})

    return build(compute_mss_hash(build("0" * 64))["version_hash"].removeprefix("sha256:"))


def _artifact(msn: str, slot: str, title: str, blob: bytes, *, chunk: int = 1024,
              label: list[str] | None = None) -> AuthoritativeDatumDocument:
    """An `art.` document in the shape the host's upload writes it."""
    digest = artifact_digest(blob)
    return AuthoritativeDatumDocument(
        document_id=f"art.{msn}.{slot}.{digest}", source_kind="sandbox_source",
        document_name=f"{slot}.bin", relative_path=f"probe/{slot}.bin", canonical_name=slot,
        tool_id="probe",
        document_metadata={"title": title, "artifact_kind": "record", "bytes": len(blob),
                           "sha256": digest, "sandbox": "probe"},
        rows=tuple(AuthoritativeDatumDocumentRow(datum_address=address, raw=[row, label or []])
                   for address, row in encode_artifact(blob, boolean_parent=BOOLEAN_PARENT,
                                                       chunk=chunk)))


class _TwoInstances(unittest.TestCase):
    def setUp(self) -> None:
        self._env = mock.patch.dict(os.environ, {}, clear=False)
        self._env.start()
        self.addCleanup(self._env.stop)
        os.environ.pop(IDENTITY_POLICY_TOKEN, None)
        tmp = tempfile.TemporaryDirectory(prefix="instance_archive_")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = SqliteSystemDatumStoreAdapter(self.root / "source.sqlite3")
        self.documents = [
            _document(OURS, "probe", "tally", _row(1, "3-2-3-17-1", "first"),
                      _row(2, "3-2-3-17-2", "second")),
            _document(OURS, "probe", "spare", _row(1, "3-2-3-17-3", "kept aside")),
            _document(OURS, "notes", "minutes", _row(1, "3-2-3-17-4", "a meeting")),
        ]
        self.theirs = _document(THEIRS, "probe", "tally", _row(1, "3-2-3-17-9", "not ours"))
        self.store.replace_documents_efficient(
            tenant_id=TENANT,
            replacements=[(None, d) for d in (*self.documents, self.theirs)])
        self.blobs = {
            "1-1-2-1": b"%PDF-1.7\n" + os.urandom(3000) + b"\n%%EOF\n",
            "1-1-2-2": b"\x00\x00\x07 leading zeros",
            "1-1-2-3": b"",
        }
        self.files = [_artifact(OURS, "1-1-2-1", "signed agreement", self.blobs["1-1-2-1"]),
                      _artifact(OURS, "1-1-2-2", "notes.txt", self.blobs["1-1-2-2"]),
                      _artifact(OURS, "1-1-2-3", "empty", self.blobs["1-1-2-3"])]
        for document in (*self.files, _artifact(THEIRS, "1-1-2-1", "theirs", b"not ours")):
            self.store.store_artifact_document(tenant_id=TENANT, document=document)

    def _export(self, name: str = "ours.zip", **kw) -> ia.ArchiveReport:
        return ia.build_instance_archive(self.store, tenant_id=TENANT, msn_id=OURS,
                                         out=self.root / name, now=NOW, **kw)

    def _empty(self, name: str = "target.sqlite3") -> SqliteSystemDatumStoreAdapter:
        return SqliteSystemDatumStoreAdapter(self.root / name)


class ItRestoresExactly(_TwoInstances):
    def test_an_instance_round_trips_into_an_empty_store(self) -> None:
        report = self._export()
        self.assertEqual((report.documents, report.files), (3, 3))
        target = self._empty()
        restored = ia.import_instance_archive(target, report.path)
        self.assertEqual(restored, {"ok": True, "msn_id": OURS, "tenant_id": TENANT,
                                    "documents": 3, "files": 3, "differ": []})
        for original in self.documents:
            back = target.read_authoritative_document(tenant_id=TENANT,
                                                      document_id=original.document_id)
            self.assertIsNotNone(back, original.document_id)
            self.assertEqual(build_document_version_identity(back)["version_hash"],
                             build_document_version_identity(original)["version_hash"])
            self.assertEqual([r.to_dict() for r in back.rows],
                             [r.to_dict() for r in original.rows])
        for original in self.files:
            back = target.read_artifact_document(tenant_id=TENANT, document_id=original.document_id)
            self.assertEqual(decode_artifact(r.raw[0] for r in back.rows),
                             self.blobs[original.canonical_name])
        self.assertIsNone(target.read_authoritative_document(
            tenant_id=TENANT, document_id=self.theirs.document_id))

    def test_the_archive_holds_the_instance_and_nothing_else(self) -> None:
        report = self._export()
        _root, manifest = ia.read_manifest(report.path)
        self.assertEqual(manifest["msn_id"], OURS)
        self.assertEqual(sorted(e["document_id"] for e in manifest["documents"]),
                         sorted(d.document_id for d in self.documents))
        self.assertEqual(sorted(e["document_id"] for e in manifest["files"]),
                         sorted(d.document_id for d in self.files))
        with zipfile.ZipFile(report.path) as archive:
            names = set(archive.namelist())
            top = f"micyte-instance-{OURS}-20261107"
            self.assertIn(f"{top}/README.md", names)
            self.assertIn(f"{top}/documents/notes/minutes.json", names)
            # A file is the file: named by its slot and title, an extension from its bytes.
            self.assertEqual(archive.read(f"{top}/files/probe/1-1-2-1 signed agreement.pdf"),
                             self.blobs["1-1-2-1"])
            self.assertEqual(archive.read(f"{top}/files/probe/1-1-2-2 notes.txt"),
                             self.blobs["1-1-2-2"])
            self.assertNotIn(THEIRS, "".join(archive.read(n).decode("utf-8", "replace")
                                             for n in names if n.endswith(".json")))

    def test_the_same_instance_writes_the_same_bytes(self) -> None:
        self.assertEqual(self._export("one.zip").sha256, self._export("two.zip").sha256)

    def test_a_file_the_encoder_would_not_write_travels_with_its_rows(self) -> None:
        blob = os.urandom(1500)
        odd = _artifact(OURS, "1-1-2-4", "labelled", blob, label=["a label"])
        halves = _artifact(OURS, "1-1-2-5", "half chunks", blob, chunk=512)
        for document in (odd, halves):
            self.store.store_artifact_document(tenant_id=TENANT, document=document)
        _root, manifest = ia.read_manifest(self._export().path)
        entries = {e["slot"]: e for e in manifest["files"]}
        self.assertFalse(entries["1-1-2-4"]["rebuild"])
        self.assertEqual((entries["1-1-2-5"]["rebuild"], entries["1-1-2-5"]["chunk"]), (True, 512))
        target = self._empty()
        self.assertTrue(ia.import_instance_archive(target, self.root / "ours.zip")["ok"])
        for document in (odd, halves):
            back = target.read_artifact_document(tenant_id=TENANT, document_id=document.document_id)
            self.assertEqual([r.raw for r in back.rows], [r.raw for r in document.rows])


class ItRefusesBeforeItWrites(_TwoInstances):
    def _damaged(self, report: ia.ArchiveReport) -> Path:
        damaged = self.root / "damaged.zip"
        with zipfile.ZipFile(report.path) as source, zipfile.ZipFile(damaged, "w") as out:
            for info in source.infolist():
                data = source.read(info)
                if info.filename.endswith(".pdf"):
                    data = data[:-1] + bytes([data[-1] ^ 1])
                out.writestr(info, data)
        return damaged

    def test_a_damaged_entry_is_refused_and_the_store_is_untouched(self) -> None:
        target = self._empty()
        with self.assertRaisesRegex(ia.ArchiveError, "damaged"):
            ia.import_instance_archive(target, self._damaged(self._export()))
        self.assertEqual(ia._held_ids(target, tenant_id=TENANT, msn_id=OURS), [])

    def test_a_document_rewritten_with_its_manifest_is_refused_by_its_hash(self) -> None:
        # The entry and the manifest agree, so no checksum catches this: only the version
        # hash, recomputed from the rows, says the document is not the one the store held.
        import hashlib
        import json

        report = self._export()
        forged = self.root / "forged.zip"
        with zipfile.ZipFile(report.path) as source:
            names = source.namelist()
            top = names[0].split("/", 1)[0]
            target_path = "documents/notes/minutes.json"
            body = json.loads(source.read(f"{top}/{target_path}"))
            body["rows"][0]["raw"][1] = ["a different meeting"]
            data = (json.dumps(body, sort_keys=True, separators=(",", ":")) + "\n").encode()
            manifest = json.loads(source.read(f"{top}/manifest.json"))
            for entry in manifest["documents"]:
                if entry["path"] == target_path:
                    entry.update(sha256=hashlib.sha256(data).hexdigest(), bytes=len(data))
            with zipfile.ZipFile(forged, "w") as out:
                for name in names:
                    if name == f"{top}/{target_path}":
                        out.writestr(name, data)
                    elif name == f"{top}/manifest.json":
                        out.writestr(name, json.dumps(manifest))
                    else:
                        out.writestr(name, source.read(name))
        target = self._empty()
        with self.assertRaisesRegex(ia.ArchiveError, "does not hash to the version"):
            ia.import_instance_archive(target, forged)
        self.assertEqual(ia._held_ids(target, tenant_id=TENANT, msn_id=OURS), [])

    def test_a_store_that_already_holds_the_instance_is_refused(self) -> None:
        report = self._export()
        target = self._empty()
        self.assertTrue(ia.import_instance_archive(target, report.path)["ok"])
        with self.assertRaisesRegex(ia.ArchiveError, "already holds 6 document"):
            ia.import_instance_archive(target, report.path)

    def test_a_process_under_another_identity_policy_is_refused(self) -> None:
        report = self._export()
        os.environ[IDENTITY_POLICY_TOKEN] = "mss_binary_v4"
        with self.assertRaisesRegex(ia.ArchiveError, f"unset {IDENTITY_POLICY_TOKEN}"):
            ia.verify_instance_archive(report.path)

    def test_an_instance_larger_than_the_ceiling_leaves_no_file(self) -> None:
        with self.assertRaises(ia.ArchiveTooLarge):
            self._export(max_bytes=2048)
        self.assertFalse((self.root / "ours.zip").exists())

    def test_an_instance_the_store_does_not_hold_is_named(self) -> None:
        with self.assertRaisesRegex(ia.ArchiveEmpty, "holds no document of 3-2-3-9-7"):
            ia.build_instance_archive(self.store, tenant_id=TENANT, msn_id="3-2-3-9-7",
                                      out=self.root / "none.zip")


class TheCommandLine(_TwoInstances):
    def test_inspect_then_import(self) -> None:
        report = self._export()
        self.assertEqual(ia.main(["inspect", str(report.path)]), 0)
        target = self.root / "cli.sqlite3"
        self.assertEqual(ia.main(["import", str(report.path), "--db", str(target)]), 0)
        self.assertEqual(ia.main(["import", str(report.path), "--db", str(target)]), 2)
        self.assertEqual(len(ia._held_ids(SqliteSystemDatumStoreAdapter(target),
                                          tenant_id=TENANT, msn_id=OURS)), 6)


if __name__ == "__main__":
    unittest.main()
