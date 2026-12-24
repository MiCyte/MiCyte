"""Several new msn nodes in ONE append: `minting.mint_children`.

`mint_child` appends once per node, and each append rewrites the name table. A window that
minted 102 street, house and occupant nodes (2026-11-11) spent about six seconds on each: ten
minutes with the portal stopped. The batch makes the same decisions and writes the same rows,
appended once. What these pin:

* the batch writes exactly the rows `mint_child` writes one at a time, in the same order, at the
  same addresses: one past the highest sibling, never a gap;
* a parent may be a node minted earlier in the same call (street, house, occupant together);
* one append: every node reports the same new document;
* every refusal `mint_child` makes, plus a name asked for twice under one parent, and on any
  refusal nothing is written.

Fixture addresses only: county 99 does not exist.
"""

from __future__ import annotations

import sqlite3
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from micyte.adapters.sql import SqliteSystemDatumStoreAdapter
from micyte.core import archetypes as arc
from micyte.core.datum_documents import AuthoritativeDatumDocument, AuthoritativeDatumDocumentRow
from micyte.core.datum_ops.labels import encode_label_bits
from micyte.core.mss.datum_identity import compute_mss_hash
from micyte.domains.registry import minting
from micyte.ports.datum_store import AuthoritativeDatumDocumentCatalogResult
from micyte.tools import _address_space as asp
from micyte.tools import _node_names as nn

TENANT = "fnd"
MSN = "3-2-3-17-99-1-1-1-1-1"
TOWN = "3-2-3-17-99-1-1"
MSN_MARKER, TITLE_MARKER = "rf.3-1-2", "rf.3-1-3"


def _name_row(index: int, address: str, title: str) -> AuthoritativeDatumDocumentRow:
    return AuthoritativeDatumDocumentRow(
        datum_address=f"4-2-{index}",
        raw=[[f"4-2-{index}", MSN_MARKER, address, TITLE_MARKER, encode_label_bits(title)]])


def _named(sandbox: str, name: str, rows: tuple) -> AuthoritativeDatumDocument:
    def build(version: str) -> AuthoritativeDatumDocument:
        return AuthoritativeDatumDocument(
            document_id=f"lv.{MSN}.{sandbox}.{name}.{version}",
            source_kind="sandbox_source", document_name=f"{name}.json",
            relative_path=f"{sandbox}/{name}.json", canonical_name=name,
            tool_id=sandbox, is_anchor=False, rows=rows, document_metadata={})
    return build(compute_mss_hash(build("0" * 64))["version_hash"].removeprefix("sha256:"))


class _Store:
    """A registrar name table with a gap (1, 2 and 4 under the town; 3 was deleted)."""

    def __init__(self, root: Path) -> None:
        self.db = root / "authority.sqlite3"
        self.store = SqliteSystemDatumStoreAdapter(self.db)
        self.store.store_authoritative_catalog(AuthoritativeDatumDocumentCatalogResult(
            tenant_id=TENANT, documents=(), source_files={}, readiness_status={}))
        self.store.replace_documents_efficient(tenant_id=TENANT, replacements=[
            (None, _named("registrar", "address_nodes", (
                _name_row(1, TOWN, "fixture_town"),
                _name_row(2, f"{TOWN}-1", "aurora_street"),
                _name_row(3, f"{TOWN}-2", "main_street"),
                _name_row(4, f"{TOWN}-4", "hill_road"),
            ))),
            (None, _named("archetype", "record", (
                AuthoritativeDatumDocumentRow(datum_address="4-1-1", raw=[
                    ["4-1-1", MSN_MARKER, arc.REQUIRED_FILLER, TITLE_MARKER, arc.REQUIRED_FILLER],
                    ["record"]]),
            ))),
        ])
        # Only a document carrying the role marker is an archetype the name index reads.
        with sqlite3.connect(self.db) as cx:
            cx.execute(
                "UPDATE datum_document_semantics SET canonical_payload_json = "
                "json_set(canonical_payload_json, '$.document_metadata', json(?)) "
                "WHERE tenant_id=? AND document_id LIKE '%.archetype.%'",
                (f'{{"{arc.ROLE_KEY}":"{arc.ROLE_VALUE}"}}', TENANT))
            cx.commit()

    def fresh(self):
        nn._INDEX_CACHE.clear()
        registry = arc.registry_for(self.store.read_documents_by_sandbox(
            tenant_id=TENANT, sandbox=arc.ARCHETYPE_SANDBOX))
        names = nn.build_name_index(self.store, tenant_id=TENANT, sandbox="registrar",
                                    registry=registry)
        return names, asp.build_address_space(names, key_field="msn_id")

    def rows(self) -> list:
        document = next(d for d in self.store.read_documents_by_sandbox(
            tenant_id=TENANT, sandbox="registrar") if d.canonical_name == "address_nodes")
        return [(r.datum_address, r.raw) for r in document.rows]

    def document_id(self) -> str:
        return self.store.document_id_for(tenant_id=TENANT, sandbox="registrar",
                                          name="address_nodes")


class TheBatchWritesWhatOneAtATimeWrites(unittest.TestCase):
    def setUp(self) -> None:
        self._dir = TemporaryDirectory(prefix="mint_children_")
        self.addCleanup(self._dir.cleanup)
        root = Path(self._dir.name)
        (root / "a").mkdir()
        (root / "b").mkdir()
        self.batch, self.single = _Store(root / "a"), _Store(root / "b")

    def test_a_street_its_house_and_its_occupant_in_one_call(self) -> None:
        names, space = self.batch.fresh()
        before = self.batch.document_id()
        minted = minting.mint_children(
            self.batch.store, tenant_id=TENANT, names=names, space=space, children=[
                (TOWN, "sample_drive"),
                (f"{TOWN}-5", "1_sample_drive"),
                (f"{TOWN}-5-1", "corner_grocery"),
                (TOWN, "elm_street"),
            ])
        self.assertEqual([m.address for m in minted],
                         [f"{TOWN}-5", f"{TOWN}-5-1", f"{TOWN}-5-1-1", f"{TOWN}-6"])
        self.assertEqual({(m.document_id, m.prior_document_id) for m in minted},
                         {(self.batch.document_id(), before)}, "one append, one new version")

        # The same four, one `mint_child` each, on the twin store.
        def one(parent: str, title: str) -> str:
            names, space = self.single.fresh()
            return minting.mint_child(self.single.store, tenant_id=TENANT, parent=parent,
                                      title=title, names=names, space=space).address

        street = one(TOWN, "sample_drive")
        house = one(street, "1_sample_drive")
        one(house, "corner_grocery")
        one(TOWN, "elm_street")
        self.assertEqual(self.batch.rows(), self.single.rows())

        names, space = self.batch.fresh()
        self.assertEqual([step["label"] for step in space.path(f"{TOWN}-5-1-1")],
                         ["fixture_town", "sample_drive", "1_sample_drive", "corner_grocery"])


class ARefusalWritesNothing(unittest.TestCase):
    def setUp(self) -> None:
        self._dir = TemporaryDirectory(prefix="mint_children_refused_")
        self.addCleanup(self._dir.cleanup)
        self.s = _Store(Path(self._dir.name))

    def _refused(self, children) -> str:
        names, space = self.s.fresh()
        before = self.s.document_id()
        with self.assertRaises(minting.MintRefused) as caught:
            minting.mint_children(self.s.store, tenant_id=TENANT, names=names, space=space,
                                  children=children)
        self.assertEqual(self.s.document_id(), before, "nothing written")
        return str(caught.exception)

    def test_a_parent_nobody_named(self) -> None:
        self.assertIn("is not an address the space holds",
                      self._refused([(TOWN, "sample_drive"), (f"{TOWN}-9-9", "nowhere_lane")]))

    def test_a_name_a_sibling_already_carries(self) -> None:
        self.assertIn("already has a child named",
                      self._refused([(TOWN, "elm_street"), (TOWN, "hill_road")]))

    def test_a_name_asked_for_twice(self) -> None:
        self.assertIn("is asked for twice",
                      self._refused([(TOWN, "elm_street"), (TOWN, "elm_street")]))

    def test_an_empty_name(self) -> None:
        self.assertIn("needs a name", self._refused([(TOWN, "elm_street"), (TOWN, " ")]))


if __name__ == "__main__":
    unittest.main()
