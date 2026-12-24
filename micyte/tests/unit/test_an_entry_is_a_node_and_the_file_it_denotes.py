"""An entry is a node of a tree and the file it denotes (``micyte.engine.marketplace``).

An app kept for others to take is not a new kind of document. Its node is labelled with
the app's id, the node denotes the app's archive, kept as a file is kept, the file's title
is what the app is called, and the node wears a glyph. ``publish`` writes that with the
verbs a tree already has; ``read`` takes it off and answers nothing it has not checked.
"""

from __future__ import annotations

import contextlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from micyte.core.datum_ops import field_registry as fr
from micyte.core.datum_ops import local_domain as ld
from micyte.core.datum_semantics.engine import IDENTITY_POLICY_TOKEN
from micyte.core.instance_baseline import LOCAL_DOMAIN_NAMES
from micyte.engine import Engine, marketplace, provision
from micyte.engine.documents import write as documents
from micyte.tests.unit.test_an_app_is_one_file_read_narrowly import (
    DECLARATION,
    VERSION,
    members,
    zipped,
)
from micyte.ui import app_archive

TENANT = marketplace.TENANT
SANDBOX = "system"
SHELF = "1-3"
_CLAIMS = contextlib.ExitStack()


def setUpModule() -> None:
    _CLAIMS.enter_context(fr.instance_namespaces_isolated())


def tearDownModule() -> None:
    _CLAIMS.close()


def archive(version: str = "1.0.0", **changes) -> bytes:
    return zipped(members(version={**VERSION, "version": version}, **changes))


class _Home(unittest.TestCase):
    """A store made by ``init``: one instance, its ``system`` sandbox and that tree."""

    def setUp(self) -> None:
        env = mock.patch.dict(os.environ, {IDENTITY_POLICY_TOKEN: "mss_binary_v4"})
        env.start()
        self.addCleanup(env.stop)
        tmp = tempfile.TemporaryDirectory(prefix="micyte_entry_")
        self.addCleanup(tmp.cleanup)
        made = provision.init_store(Path(tmp.name) / "home.sqlite3", title="Home",
                                    draft_base=True, now=1000)
        self.msn = made.msn_id
        self.store = Engine.open(made.path).store

    def publish(self, blob: bytes, **more) -> dict:
        more.setdefault("under", SHELF)
        return marketplace.publish(self.store, sandbox_id=SANDBOX, title="Board", blob=blob,
                                   **more)

    def read(self, node: str):
        return marketplace.read(self.store, sandbox_id=SANDBOX, node=node)

    def log(self):
        tree = next(d for d in self.store.read_documents_by_sandbox(
            tenant_id=TENANT, sandbox=SANDBOX, msn_id=self.msn)
            if d.canonical_name in LOCAL_DOMAIN_NAMES)
        return ld.read_log(tree)

    def files(self) -> dict[str, dict]:
        return self.store.artifacts_filed_in(tenant_id=TENANT, msn_id=self.msn, sandbox=SANDBOX)

    def held(self) -> dict[str, list]:
        documents_held = self.store.read_documents_by_sandbox(
            tenant_id=TENANT, sandbox=SANDBOX, msn_id=self.msn)
        return {str(d.document_id): [row.raw for row in d.rows] for d in documents_held} | {
            slot: found["document_id"] for slot, found in self.files().items()}


class Published(_Home):
    def test_an_entry_reads_back_as_what_was_published(self) -> None:
        blob = archive()
        out = self.publish(blob)
        self.assertTrue(out.get("ok"), out)
        self.assertEqual((out["app_id"], out["version"], out["unchanged"]),
                         ("board", "1.0.0", False))
        entry = self.read(out["node"])
        self.assertIsInstance(entry, marketplace.Entry, entry)
        self.assertEqual((entry.node, entry.app_id, entry.title, entry.slot),
                         (out["node"], "board", "Board", out["slot"]))
        self.assertEqual(entry.blob, blob)
        self.assertEqual(entry.archive.digest, app_archive.read_archive(blob).digest)
        self.assertEqual(entry.archive.version.version, "1.0.0")

    def test_it_is_a_node_under_its_group_denoting_a_kept_record(self) -> None:
        out = self.publish(archive())
        log = self.log()
        node = log.entries[out["node"]]
        self.assertEqual((ld.parent_of(out["node"]), node.label, node.slot, node.artifact),
                         (SHELF, "board", "", out["slot"]))
        kinds = {entry.label: kind for kind, entry in log.artifact_kinds().items()}
        self.assertEqual(ld.parent_of(out["slot"]), kinds["record"],
                         "an app's zip is a record somebody keeps, filed with the records")
        self.assertEqual(log.entries[out["slot"]].label, "Board", "the title is the file's")
        self.assertEqual(sorted(self.files()), [out["slot"]])

    def test_a_newer_version_lands_on_the_same_node_and_the_older_file_stays(self) -> None:
        first = self.publish(archive("1.0.0"))
        newer = self.publish(archive("1.1.0"))
        self.assertTrue(newer.get("ok"), newer)
        self.assertEqual(newer["node"], first["node"], "one app is one node")
        self.assertNotEqual(newer["slot"], first["slot"])
        self.assertEqual(self.read(first["node"]).archive.version.version, "1.1.0")
        self.assertEqual(sorted(self.files()), sorted((first["slot"], newer["slot"])))
        older = self.store.read_artifact_document(
            tenant_id=TENANT, document_id=self.files()[first["slot"]]["document_id"])
        self.assertIsNotNone(older, "an address that fixed the older version still finds it")

    def test_the_same_call_again_writes_nothing(self) -> None:
        self.publish(archive("1.0.0"))
        self.publish(archive("1.1.0"))
        before = self.held()
        again = self.publish(archive("1.1.0"))
        self.assertEqual((again["ok"], again["unchanged"]), (True, True))
        self.assertEqual(self.held(), before)

    def test_bytes_already_kept_are_pointed_at_and_never_kept_twice(self) -> None:
        first = self.publish(archive("1.0.0"))
        self.publish(archive("1.1.0"))
        back = self.publish(archive("1.0.0"))
        self.assertEqual((back["ok"], back["slot"], back["unchanged"]),
                         (True, first["slot"], False))
        self.assertEqual(len(self.files()), 2)
        self.assertEqual(self.read(first["node"]).archive.version.version, "1.0.0")

    def test_an_entry_named_by_its_node_is_given_the_file(self) -> None:
        first = self.publish(archive("1.0.0"))
        newer = self.publish(archive("1.1.0"), under="", node=first["node"])
        self.assertEqual((newer["ok"], newer["node"]), (True, first["node"]))
        self.assertEqual(self.read(first["node"]).archive.version.version, "1.1.0")

    def test_an_apps_id_is_a_label_the_tree_keeps_as_written(self) -> None:
        """One app is one node because its id IS the node's label. The archive admits only
        an id a tree spells as it is written; this is where the two rules meet."""
        for app_id in ("a", "board", "board_app", "a1_b2", "x" * app_archive.MAX_APP_ID):
            blob = zipped(members(version={**VERSION, "app_id": app_id},
                                  declaration={**DECLARATION, "app_id": app_id}))
            with self.subTest(app_id=app_id):
                out = self.publish(blob)
                self.assertTrue(out.get("ok"), out)
                self.assertEqual(self.log().entries[out["node"]].label, app_id)
                self.assertEqual(self.read(out["node"]).app_id, app_id)

    def test_a_publish_that_stopped_is_finished_by_the_same_call(self) -> None:
        first = self.publish(archive("1.0.0"))
        with mock.patch.object(marketplace._documents, "attach_document",
                               return_value={"ok": False, "error": "the power went"}):
            stopped = self.publish(archive("1.1.0"))
        self.assertEqual((stopped["ok"], stopped["stopped_at"], stopped["node"]),
                         (False, "attach", first["node"]))
        self.assertIsInstance(self.read(first["node"]), dict, "it denotes no file meanwhile")
        done = self.publish(archive("1.1.0"))
        self.assertEqual((done["ok"], done["slot"], done["unchanged"]),
                         (True, stopped["slot"], False))
        self.assertEqual(len(self.files()), 2, "the newer file was kept once")
        self.assertEqual(self.read(first["node"]).archive.version.version, "1.1.0")

    def test_it_wears_the_glyph_it_was_given(self) -> None:
        out = self.publish(archive(), glyph="folder")
        self.assertTrue(out.get("ok"), out)
        entry = self.read(out["node"])
        self.assertEqual((entry.glyph, self.log().entries[entry.glyph_slot].label),
                         ("folder", "folder"))


class NotPublished(_Home):
    def nothing_written(self, **call) -> dict:
        before = self.held()
        out = marketplace.publish(self.store, sandbox_id=SANDBOX, title="Board", **call)
        self.assertFalse(out.get("ok"), out)
        self.assertEqual(self.held(), before)
        return out

    def test_bytes_that_are_not_an_app_write_nothing(self) -> None:
        for what, blob in {"not a zip": b"a photograph",
                           "a zip with one member too many": zipped(members(extra_json=b"{}")),
                           "a script that would end its tag": archive(board_js=b"'</script>'")}.items():
            with self.subTest(what):
                out = self.nothing_written(blob=blob, under=SHELF)
                self.assertIn("not an app's archive", out["error"])

    def test_it_is_published_under_a_group_or_on_a_node_and_not_both(self) -> None:
        self.assertIn("one of the three", self.nothing_written(blob=archive())["error"])
        self.assertIn("one of the three",
                      self.nothing_written(blob=archive(), under=SHELF, node="1-3-1")["error"])

    def test_a_node_that_is_not_there_or_denotes_a_document_is_not_an_entry(self) -> None:
        self.assertIn("is not a node of this tree",
                      self.nothing_written(blob=archive(), node="1-3-9")["error"])
        made = documents.create_document(self.store, sandbox_id=SANDBOX, title="Minutes",
                                         kind="text", under=SHELF)
        self.assertTrue(made.get("ok"), made)
        self.assertIn("denotes a document",
                      self.nothing_written(blob=archive(), node=made["node"])["error"])

    def test_a_group_that_is_not_there_is_refused_by_the_tree(self) -> None:
        self.nothing_written(blob=archive(), under="1-9")

    def test_a_tree_that_would_label_the_app_otherwise_is_said_before_the_file_is_kept(self) -> None:
        with mock.patch.object(marketplace._tree, "define_type", return_value={
                "ok": True, "node": "1-3-7", "label": "bored", "created": True}):
            out = self.nothing_written(blob=archive(), under=SHELF)
        self.assertEqual((out["stopped_at"], out["node"]), ("node", "1-3-7"))
        self.assertIn("would label 'board' as 'bored'", out["error"])


class NotAnEntry(_Home):
    def refused(self, node: str, said: str) -> None:
        out = self.read(node)
        self.assertIsInstance(out, dict, out)
        self.assertFalse(out.get("ok"))
        self.assertIn(said, out["error"])

    def test_a_node_that_is_not_there(self) -> None:
        self.refused("1-3-9", "is not a node of this tree")

    def test_a_node_that_denotes_no_file(self) -> None:
        self.refused(SHELF, "denotes no kept file")

    def test_a_node_that_denotes_a_file_which_is_not_an_app(self) -> None:
        from micyte.engine.local_domain import write as tree

        node = tree.define_type(self.store, sandbox_id=SANDBOX, parent_node=SHELF,
                                label="porch")["node"]
        kept = documents.file_artifact(self.store, sandbox_id=SANDBOX, name="The porch",
                                       blob=b"\x89PNG not really", kind="image", node=node)
        self.assertTrue(kept.get("ok"), kept)
        self.refused(node, "is not an app's archive")

    def test_bytes_that_are_not_what_the_file_was_kept_as_are_not_answered(self) -> None:
        """The decoder skips any row it takes for a header and raises nothing, so rows of
        another shape decode to no bytes at all. The digest is what says these are the
        bytes."""
        out = self.publish(archive())
        for what, decoded in {"other bytes": archive("9.9.9"), "no bytes": b""}.items():
            with self.subTest(what), mock.patch.object(marketplace, "decode_artifact",
                                                       return_value=decoded):
                self.refused(out["node"], "is not the bytes it was kept as")

    def test_a_file_the_store_no_longer_holds(self) -> None:
        out = self.publish(archive())
        with mock.patch.object(self.store, "artifacts_filed_in", return_value={}):
            self.refused(out["node"], "the store holds none there")
        with mock.patch.object(self.store, "read_artifact_document", return_value=None):
            self.refused(out["node"], "could not be read")

    def test_a_file_kept_with_no_digest_is_not_answered(self) -> None:
        out = self.publish(archive())
        filed = {slot: {**found, "version_hash": ""} for slot, found in self.files().items()}
        with mock.patch.object(self.store, "artifacts_filed_in", return_value=filed):
            self.refused(out["node"], "is not the bytes it was kept as")

    def test_rows_that_do_not_decode(self) -> None:
        out = self.publish(archive())
        with mock.patch.object(marketplace, "decode_artifact", side_effect=ValueError("a hole")):
            self.refused(out["node"], "does not decode: a hole")


if __name__ == "__main__":
    unittest.main()
