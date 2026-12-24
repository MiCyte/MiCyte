"""A write encodes each document once, and stores what two encodes stored.

A door needs a document's MSS-DOC.v4 encoding twice: for its version hash
(`build_document_version_identity`) and for the bitstream it stores beside it
(`_record_bitstream`). Both encoded the same rows until 2026-11-25, and the second was 34% of
that work. Inside `transport.one_encoding_per_write` — which every write door now runs in —
the same rows encode once. "The same rows" is identity: equal content in different objects
encodes again, and nothing outside a write is remembered.
"""

from __future__ import annotations

import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from micyte.adapters.sql import SqliteSystemDatumStoreAdapter
from micyte.core.datum_documents import AuthoritativeDatumDocument, AuthoritativeDatumDocumentRow
from micyte.core.mss import transport
from micyte.core.mss.datum_identity import compute_mss_hash
from micyte.core.mss.transport import (
    MssFormatError,
    encode_rows,
    one_encoding_per_write,
    transport_hash,
    unpack_bits,
)

TENANT = "fnd"
MSN = "3-2-3"          # synthetic: a public test names no live msn
SANDBOX = "probe"


def _rows(*titles: str) -> list[tuple[str, list]]:
    return [(f"4-2-{i}", [[f"4-2-{i}", "rf.3-1-2", "3-2-3-17-1", "rf.3-1-3", t], [t]])
            for i, t in enumerate(titles, start=1)]


def _counting():
    return mock.patch.object(transport, "_encode_pairs", wraps=transport._encode_pairs)


class TheReuseIsScopedToOneWrite(unittest.TestCase):
    def test_inside_a_write_the_same_rows_encode_once_in_any_order(self) -> None:
        rows = _rows("first", "second", "third")
        with _counting() as encode, one_encoding_per_write():
            first = encode_rows(rows)
            again = encode_rows(list(reversed(rows)))
        self.assertIs(again, first)
        self.assertEqual(encode.call_count, 1)

    def test_equal_content_in_other_objects_encodes_again(self) -> None:
        with _counting() as encode, one_encoding_per_write():
            first = encode_rows(_rows("first", "second"))
            other = encode_rows(_rows("first", "second"))
        self.assertEqual(encode.call_count, 2)
        self.assertEqual(other.bitstream, first.bitstream)

    def test_a_different_document_replaces_the_one_kept(self) -> None:
        a, b = _rows("a"), _rows("b", "c")
        with _counting() as encode, one_encoding_per_write():
            encode_rows(a)
            encode_rows(b)
            encode_rows(a)
        self.assertEqual(encode.call_count, 3)

    def test_outside_a_write_nothing_is_remembered(self) -> None:
        rows = _rows("first")
        with _counting() as encode:
            encode_rows(rows)
            encode_rows(rows)
        self.assertEqual(encode.call_count, 2)
        with _counting() as encode, one_encoding_per_write():
            encode_rows(rows)
        with _counting() as encode:
            encode_rows(rows)
        self.assertEqual(encode.call_count, 1)

    def test_a_refusal_is_refused_every_time(self) -> None:
        duplicated = [*_rows("first"), *_rows("again")[:1]]
        with one_encoding_per_write():
            for _ in range(2):
                with self.assertRaises(MssFormatError):
                    encode_rows(duplicated)


def _document(name: str, rows: tuple[AuthoritativeDatumDocumentRow, ...]) -> AuthoritativeDatumDocument:
    def build(version: str) -> AuthoritativeDatumDocument:
        return AuthoritativeDatumDocument(
            document_id=f"lv.{MSN}.{SANDBOX}.{name}.{version}",
            source_kind="sandbox_source", document_name=f"{name}.json",
            relative_path=f"{SANDBOX}/{name}.json", canonical_name=name,
            tool_id=SANDBOX, is_anchor=False, rows=rows, document_metadata={})

    return build(compute_mss_hash(build("0" * 64))["version_hash"].removeprefix("sha256:"))


class EveryDoorEncodesOnceAndStoresTheSame(unittest.TestCase):
    def setUp(self) -> None:
        env = mock.patch.dict(os.environ, {"MOS_CANONICAL_HASH": "mss_binary_v4"})
        env.start()
        self.addCleanup(env.stop)
        tmp = tempfile.TemporaryDirectory(prefix="one_encoding_")
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "authority.sqlite3"
        self.store = SqliteSystemDatumStoreAdapter(self.db)
        self.rows = tuple(AuthoritativeDatumDocumentRow(datum_address=a, raw=r)
                          for a, r in _rows("first", "second"))

    def stored(self, document_id: str) -> tuple[str, str, str]:
        connection = sqlite3.connect(f"file:{self.db}?mode=ro", uri=True)
        try:
            version = connection.execute(
                "SELECT version_hash FROM datum_document_semantics WHERE document_id = ?",
                (document_id,)).fetchone()[0]
            mss_hash, packed = connection.execute(
                "SELECT mss_hash, bitstream FROM datum_document_bitstream WHERE document_id = ?",
                (document_id,)).fetchone()
        finally:
            connection.close()
        return version, mss_hash, transport_hash(unpack_bits(packed))

    def assert_stored_as_two_encodes_would(self, document_id: str,
                                           rows: tuple[AuthoritativeDatumDocumentRow, ...]) -> None:
        expected = encode_rows((row.datum_address, row.raw) for row in rows).hash
        self.assertEqual(self.stored(document_id), (expected, expected, expected))

    def test_create_encodes_once(self) -> None:
        document = _document("tally", self.rows)
        with _counting() as encode:
            made = self.store.create_document_rows(tenant_id=TENANT, document=document)
        self.assertEqual(encode.call_count, 1)
        self.assert_stored_as_two_encodes_would(made["document_id"], self.rows)

    def test_append_encodes_once(self) -> None:
        made = self.store.create_document_rows(
            tenant_id=TENANT, document=_document("tally", self.rows))
        extra = AuthoritativeDatumDocumentRow(datum_address="4-2-3", raw=_rows("a", "b", "third")[2][1])
        with _counting() as encode:
            appended = self.store.append_document_rows(
                tenant_id=TENANT, document_id=made["document_id"], rows=[extra])
        self.assertEqual(encode.call_count, 1)
        self.assert_stored_as_two_encodes_would(appended["document_id"], (*self.rows, extra))

    def test_a_batch_replace_encodes_each_document_once(self) -> None:
        tally = _document("tally", self.rows)
        spare = _document("spare", (AuthoritativeDatumDocumentRow(
            datum_address="4-2-1", raw=_rows("kept aside")[0][1]),))
        with _counting() as encode:
            self.store.replace_documents_efficient(
                tenant_id=TENANT, replacements=[(None, tally), (None, spare)])
        self.assertEqual(encode.call_count, 2)
        self.assert_stored_as_two_encodes_would(tally.document_id, tally.rows)
        self.assert_stored_as_two_encodes_would(spare.document_id, spare.rows)


if __name__ == "__main__":
    unittest.main()
