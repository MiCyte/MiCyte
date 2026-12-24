"""A door that removes a document clears every table keyed on it, through one list (review
CORE-9), and every write door runs in one envelope (review CORE-15).

The delete door and the artifact refile each carried their own list of per-document tables,
and the refile's had already lost the append log. `_PER_DOCUMENT_TABLES` is the one list; a
table the schema keys on ``(tenant_id, document_id)`` is either on it or named here with the
reason it is handled apart, so the next table added cannot be missed by one door.
"""

from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path

from micyte.adapters.sql import datum_store as ds
from micyte.adapters.sql._sqlite import open_sqlite

#: Keyed on a document, and cleared apart from the list, each for its reason.
_HANDLED_APART = {
    "documents": "the index row: every removing door drops or re-points it itself",
    "document_row_appends": "keyed as base OR result; `_purge_document_rows` clears both",
}


def _keyed_on_a_document(db: Path) -> set[str]:
    with sqlite3.connect(db) as connection:
        tables = [name for (name,) in connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'")]
        return {table for table in tables
                if {"tenant_id", "document_id"} <= {
                    row[1] for row in connection.execute(f"PRAGMA table_info({table})")}}


class ARemovalClearsEveryPerDocumentTable(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="per_document_")
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "store.sqlite3"
        with open_sqlite(self.db):  # the first writable open lays the store's schema
            pass
        self.assertIn("document_row_appends", _keyed_on_a_document(self.db))

    def test_every_table_keyed_on_a_document_is_on_the_list_or_named_apart(self) -> None:
        keyed = _keyed_on_a_document(self.db)
        self.assertEqual(sorted(keyed - set(ds._PER_DOCUMENT_TABLES)), sorted(_HANDLED_APART))
        self.assertEqual(sorted(set(ds._PER_DOCUMENT_TABLES) - keyed), [],
                         "the list names a table the schema does not key on a document")

    def test_the_purge_clears_the_append_log_on_either_side(self) -> None:
        """The refile's own list lacked the append log: a removed document's appends stayed,
        as the base of one and as the result of another."""
        connection = sqlite3.connect(self.db)
        self.addCleanup(connection.close)
        columns = list(connection.execute("PRAGMA table_info(document_row_appends)"))

        def append(document_id: str, base: str, seq: int) -> None:
            values = {"tenant_id": "t", "document_id": document_id, "base_document_id": base}
            row = [values.get(name, seq if "INT" in (kind or "").upper() else f"{name}-{seq}")
                   for _cid, name, kind, *_rest in columns]
            connection.execute(f"INSERT INTO document_row_appends VALUES "
                               f"({', '.join('?' for _ in columns)})", row)

        append("lv.next", "lv.gone", 1)      # the removed document is the base
        append("lv.gone", "lv.before", 2)    # the removed document is the result
        append("lv.kept", "lv.other", 3)
        ds._purge_document_rows(connection, "t", "lv.gone")
        self.assertEqual(sorted(connection.execute(
            "SELECT document_id FROM document_row_appends")), [("lv.kept",)])


class EveryWriteRunsInOneEnvelope(unittest.TestCase):
    def test_a_raise_rolls_back_and_puts_the_connections_temp_store_back(self) -> None:
        connection = sqlite3.connect(":memory:", isolation_level=None)
        self.addCleanup(connection.close)
        connection.execute("CREATE TABLE t (x INTEGER)")
        connection.execute("PRAGMA temp_store = FILE")
        with self.assertRaises(RuntimeError), ds._memory_temp_store(connection):
            self.assertEqual(connection.execute("PRAGMA temp_store").fetchone()[0], 2)
            connection.execute("BEGIN IMMEDIATE")
            connection.execute("INSERT INTO t VALUES (1)")
            raise RuntimeError("the write failed before its commit")
        self.assertFalse(connection.in_transaction)
        self.assertEqual(connection.execute("SELECT COUNT(*) FROM t").fetchone()[0], 0)
        self.assertEqual(connection.execute("PRAGMA temp_store").fetchone()[0], 1)

    def test_no_door_spells_the_envelope_out_again(self) -> None:
        source = Path(ds.__file__).read_text(encoding="utf-8")
        self.assertEqual(source.count('"PRAGMA temp_store = MEMORY"'), 1,
                         "a door sets temp_store itself; use `_memory_temp_store`")


if __name__ == "__main__":
    unittest.main()
