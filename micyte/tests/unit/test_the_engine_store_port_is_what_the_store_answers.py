"""The store a tool is handed answers `EngineStorePort`, and its index answers what SQL did.

`micyte.ports.datum_store.EngineStorePort` is everything a tool may ask of `Engine.store`: the
interface a native core would have to answer to stand beneath every tool. These hold the SQLite
adapter to it — every declared method present, taking every keyword the port names — and hold
the index methods (`DocumentIndexPort`) to the raw statements tools used to run through the
adapter's private connection, over a store where two instances share a sandbox name.
"""

from __future__ import annotations

import inspect
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from micyte.adapters.sql import SqliteSystemDatumStoreAdapter
from micyte.core.datum_documents import AuthoritativeDatumDocument, AuthoritativeDatumDocumentRow
from micyte.core.mss.datum_identity import compute_mss_hash
from micyte.ports.datum_store import DocumentIndexPort, EngineStorePort

TENANT = "fnd"
ONE, TWO = "3-2-3", "3-2-4"      # synthetic: a public test names no live msn

#: (msn, sandbox, name, is_anchor). `system` is held by both instances, as every instance's
#: own sandbox is; `registrar` and `farm` by one each.
HELD = (
    (ONE, "system", "anthology", True), (ONE, "system", "msn_profile", False),
    (TWO, "system", "anthology", True), (TWO, "system", "msn_profile", False),
    (TWO, "system", "contacts", False),
    (ONE, "registrar", "anchor", True), (ONE, "registrar", "legal_entity", False),
    (TWO, "farm", "anchor", True), (TWO, "farm", "plots", False),
)


def _document(msn: str, sandbox: str, name: str, anchor: bool) -> AuthoritativeDatumDocument:
    rows = (AuthoritativeDatumDocumentRow(
        datum_address="4-2-1", raw=[["4-2-1", "rf.3-1-2", "3-2-3-17-1", "rf.3-1-3", name], [name]]),)

    def build(version: str) -> AuthoritativeDatumDocument:
        return AuthoritativeDatumDocument(
            document_id=f"lv.{msn}.{sandbox}.{name}.{version}", source_kind="sandbox_source",
            document_name=f"{name}.json", relative_path=f"{sandbox}/{name}.json",
            canonical_name=name, tool_id=sandbox, is_anchor=anchor, rows=rows,
            document_metadata={})

    return build(compute_mss_hash(build("0" * 64))["version_hash"].removeprefix("sha256:"))


class TheStoreAnswersThePort(unittest.TestCase):
    def test_every_declared_method_takes_every_keyword_the_port_names(self) -> None:
        with tempfile.TemporaryDirectory(prefix="port_") as tmp:
            store = SqliteSystemDatumStoreAdapter(Path(tmp) / "a.sqlite3")
            self.assertIsInstance(store, EngineStorePort)
            for name, declared in inspect.getmembers(EngineStorePort, inspect.isfunction):
                if name.startswith("_"):
                    continue
                with self.subTest(method=name):
                    held = inspect.signature(getattr(store, name)).parameters
                    for param in list(inspect.signature(declared).parameters)[1:]:
                        self.assertIn(param, held, f"{name} takes no {param!r}")


class AStoreWithNoFile(unittest.TestCase):
    """An index read of a store whose file does not exist yet answers "nothing" — except the
    holders read, whose memo must tell "nobody holds it" from "there was no store to ask"."""

    def test_the_holders_read_refuses_and_the_others_answer_empty(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "never_written.sqlite3"
            store = SqliteSystemDatumStoreAdapter(missing)
            with self.assertRaises(sqlite3.Error):
                store.sandbox_holders(tenant_id="fnd", sandbox="registrar")
            self.assertEqual(store.sandbox_names(tenant_id="fnd"), ())
            self.assertEqual(store.sandboxes_holding(tenant_id="fnd", name="x"), [])
            self.assertEqual(store.document_ids_by_name(tenant_id="fnd", sandbox="s"), {})
            self.assertFalse(missing.exists(), "an index read created the store")


class TheIndexAnswersWhatTheSqlDid(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory(prefix="index_")
        cls.db = Path(cls._tmp.name) / "a.sqlite3"
        cls.store = SqliteSystemDatumStoreAdapter(cls.db)
        for held in HELD:
            cls.store.create_document_rows(tenant_id=TENANT, document=_document(*held))

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    def sql(self, statement: str, *params: str) -> list[tuple[str, ...]]:
        with closing(sqlite3.connect(f"file:{self.db}?mode=ro", uri=True)) as connection:
            return connection.execute(statement, params).fetchall()

    def test_it_is_an_index_port(self) -> None:
        self.assertIsInstance(self.store, DocumentIndexPort)

    def test_sandbox_names(self) -> None:
        self.assertEqual(self.store.sandbox_names(tenant_id=TENANT), tuple(sorted(
            s for (s,) in self.sql("SELECT DISTINCT sandbox FROM documents WHERE tenant_id=?", TENANT))))
        self.assertEqual(self.store.sandbox_names(tenant_id=TENANT, msn_id=ONE), ("registrar", "system"))

    def test_sandbox_holders(self) -> None:
        self.assertEqual(self.store.sandbox_holders(tenant_id=TENANT, sandbox="system"), {ONE, TWO})
        self.assertEqual(self.store.sandbox_holders(tenant_id=TENANT, sandbox="system", name="contacts"),
                         {TWO})
        self.assertEqual(self.store.sandbox_holders(tenant_id=TENANT, sandbox="nowhere"), frozenset())

    def test_document_ids_by_name(self) -> None:
        every = self.store.document_ids_by_name(tenant_id=TENANT, sandbox="registrar")
        self.assertEqual(every, dict(self.sql(
            "SELECT name, document_id FROM documents WHERE tenant_id=? AND sandbox=?",
            TENANT, "registrar")))
        mine = self.store.document_ids_by_name(tenant_id=TENANT, sandbox="system", msn_id=TWO)
        self.assertEqual(mine, dict(self.sql(
            "SELECT name, document_id FROM documents WHERE tenant_id=? AND sandbox=? AND msn_id=?",
            TENANT, "system", TWO)))
        self.assertEqual(set(mine), {"anthology", "msn_profile", "contacts"})
        asked = self.store.document_ids_by_name(
            tenant_id=TENANT, sandbox="system", names=["contacts", "absent", ""], msn_id=TWO)
        self.assertEqual(asked, {"contacts": mine["contacts"]})

    def test_names_are_asked_in_chunks_the_database_accepts(self) -> None:
        many = [f"n{i}" for i in range(1200)] + ["legal_entity"]
        self.assertEqual(set(self.store.document_ids_by_name(
            tenant_id=TENANT, sandbox="registrar", names=many)), {"legal_entity"})

    def test_the_anchor_is_asked_for_by_its_flag(self) -> None:
        (anthology,) = self.sql(
            "SELECT document_id FROM documents WHERE sandbox='system' AND msn_id=? AND is_anchor=1", ONE)
        self.assertEqual(self.store.anchor_document_id(
            tenant_id=TENANT, sandbox="system", msn_id=ONE), anthology[0])
        self.assertEqual(self.store.anchor_document_id(tenant_id=TENANT, sandbox="nowhere"), "")

    def test_a_store_with_no_file_yet_holds_nothing(self) -> None:
        with tempfile.TemporaryDirectory(prefix="nofile_") as tmp:
            empty = SqliteSystemDatumStoreAdapter(Path(tmp) / "never.sqlite3")
            self.assertEqual(empty.sandbox_names(tenant_id=TENANT), ())
            self.assertEqual(empty.document_ids_by_name(tenant_id=TENANT, sandbox="system"), {})
            self.assertFalse((Path(tmp) / "never.sqlite3").exists(), "a read created the store")


if __name__ == "__main__":
    unittest.main()
