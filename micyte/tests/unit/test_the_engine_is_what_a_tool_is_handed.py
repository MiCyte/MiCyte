"""A tool is handed an engine, never the store's path.

`micyte.engine.Engine` is the handle: `configured`, `store`, `identity()` and `directory`, and
nothing a tool could use to reach around it. These hold what it answers — unconfigured,
over a fixture store, after a write — and the migration door: `engine_handed` turns a legacy
caller's path into an engine in one place and refuses being handed both.
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from typing import Any

from micyte.adapters.sql import SqliteSystemDatumStoreAdapter
from micyte.core.datum_documents import AuthoritativeDatumDocument, AuthoritativeDatumDocumentRow
from micyte.core.mss.datum_identity import compute_mss_hash
from micyte.engine import (
    Engine,
    EngineNotConfigured,
    as_engine,
    engine_handed,
    panel_kwargs,
    takes_engine,
)

TENANT = "fnd"
MSN = "3-2-3"          # synthetic: a public test names no live msn


def _document(name: str) -> AuthoritativeDatumDocument:
    rows = (AuthoritativeDatumDocumentRow(
        datum_address="4-2-1", raw=[["4-2-1", "rf.3-1-2", "3-2-3-17-1", "rf.3-1-3", name], [name]]),)

    def build(version: str) -> AuthoritativeDatumDocument:
        return AuthoritativeDatumDocument(
            document_id=f"lv.{MSN}.probe.{name}.{version}", source_kind="sandbox_source",
            document_name=f"{name}.json", relative_path=f"probe/{name}.json",
            canonical_name=name, tool_id="probe", is_anchor=False, rows=rows,
            document_metadata={})

    return build(compute_mss_hash(build("0" * 64))["version_hash"].removeprefix("sha256:"))


class WhatTheEngineAnswers(unittest.TestCase):
    def test_with_no_store(self) -> None:
        engine = Engine.open(None)
        self.assertFalse(engine.configured)
        self.assertEqual(engine.identity(), ("", None))
        self.assertIsNone(engine.directory)
        with self.assertRaises(EngineNotConfigured):
            _ = engine.store

    def test_over_a_store_and_across_a_write(self) -> None:
        with tempfile.TemporaryDirectory(prefix="engine_") as tmp:
            db = Path(tmp) / "authority.sqlite3"
            SqliteSystemDatumStoreAdapter(db).create_document_rows(
                tenant_id=TENANT, document=_document("first"))
            engine = Engine.open(db)
            self.assertTrue(engine.configured)
            self.assertEqual(engine.directory, db.parent)
            self.assertIs(engine.store, Engine.open(db).store, "one adapter per store")
            location, before = engine.identity()
            self.assertEqual(location, str(db.resolve()))
            # One store under two spellings is one memo key: the location is resolved.
            (Path(tmp) / "elsewhere").mkdir()
            roundabout = Engine.open(Path(tmp) / "elsewhere" / ".." / db.name)
            self.assertEqual(roundabout.identity()[0], location)
            self.assertIsNotNone(before)
            engine.store.create_document_rows(tenant_id=TENANT, document=_document("second"))
            self.assertNotEqual(engine.identity()[1], before, "a write is a new version")

    def test_an_engine_is_itself_and_equal_by_store(self) -> None:
        engine = Engine.open("/nowhere/authority.sqlite3")
        self.assertIs(Engine.open(engine), engine)
        self.assertIs(as_engine(engine), engine)
        self.assertEqual(engine, Engine.open("/nowhere/authority.sqlite3"))
        self.assertEqual(len({engine, Engine.open("/nowhere/authority.sqlite3")}), 1)


class _Handed:
    @engine_handed
    def build_panel_payload(self, *, engine: Engine, sandbox_id: str) -> dict[str, Any]:
        return {"engine": engine, "sandbox_id": sandbox_id}


class _Legacy:
    def build_panel_payload(self, *, authority_db_file: Any, sandbox_id: str) -> dict[str, Any]:
        return {"path": authority_db_file}


class TheMigrationDoor(unittest.TestCase):
    def test_a_legacy_callers_path_becomes_an_engine(self) -> None:
        got = _Handed().build_panel_payload(authority_db_file="/x/a.sqlite3", sandbox_id="s")
        self.assertEqual(got["engine"], Engine.open("/x/a.sqlite3"))

    def test_a_path_handed_as_the_engine_is_opened(self) -> None:
        got = _Handed().build_panel_payload(engine=Path("/x/a.sqlite3"), sandbox_id="s")["engine"]
        self.assertIsInstance(got, Engine)
        self.assertEqual(got, Engine.open("/x/a.sqlite3"))

    def test_an_engine_passes_through_and_none_is_unconfigured(self) -> None:
        engine = Engine.open("/x/a.sqlite3")
        self.assertIs(_Handed().build_panel_payload(engine=engine, sandbox_id="s")["engine"], engine)
        self.assertFalse(_Handed().build_panel_payload(sandbox_id="s")["engine"].configured)

    def test_being_handed_both_is_refused(self) -> None:
        with self.assertRaises(TypeError):
            _Handed().build_panel_payload(engine=Engine.open("/x/a"), authority_db_file="/x/b",
                                          sandbox_id="s")

    def test_the_host_hands_each_tool_what_it_takes(self) -> None:
        engine = Engine.open("/x/a.sqlite3")
        self.assertTrue(takes_engine(_Handed()))
        self.assertFalse(takes_engine(_Legacy()))
        self.assertEqual(panel_kwargs(_Handed(), engine), {"engine": engine})
        self.assertEqual(panel_kwargs(_Legacy(), engine), {"authority_db_file": Path("/x/a.sqlite3")})


class EveryPackageToolIsHandedTheEngine(unittest.TestCase):
    def test_every_registered_tool_and_channel(self) -> None:
        import micyte.channels as channels
        from micyte.tools import TOOL_REGISTRY

        tools = {tid: t for tid, t in TOOL_REGISTRY.items() if type(t).__module__.startswith("micyte.")}
        held = {cid: c for cid, c in channels.CHANNEL_REGISTRY.items()
                if type(c).__module__.startswith("micyte.")}
        self.assertGreater(len(tools), 40)
        refusing = sorted(tid for tid, t in {**tools, **held}.items() if not takes_engine(t))
        self.assertEqual(refusing, [])


if __name__ == "__main__":
    unittest.main()
