"""An instance keeps its apps on a shelf (``micyte.engine.marketplace``).

The shelf is one group of a sandbox's tree: the child of its objects branch labelled
``apps``. An app is initialised while its node there denotes its archive. Removing it has
the node let go of the file, and nothing else: the node keeps its place, its id and what it
wears, and the file stays in the store. Initialising again points the node back at a file
the sandbox keeps. No verb here renumbers a tree, and one deletes a file: ``discard``, for
an archive nothing uses. Its slot stays on the tree, and no other file moves.
"""

from __future__ import annotations

import contextlib
import hashlib
import types
import unittest
from unittest import mock

from micyte.core.datum_ops import field_registry as fr
from micyte.core.datum_ops import local_domain as ld
from micyte.engine import marketplace
from micyte.engine.documents import write as documents
from micyte.tests.unit.test_an_app_is_one_file_read_narrowly import (
    DECLARATION,
    VERSION,
    members,
    zipped,
)
from micyte.tests.unit.test_an_entry_is_a_node_and_the_file_it_denotes import _Home, archive
from micyte.tests.unit.test_an_entry_is_taken_from_another_instance import _Two

SANDBOX = "system"
_CLAIMS = contextlib.ExitStack()


def setUpModule() -> None:
    _CLAIMS.enter_context(fr.instance_namespaces_isolated())


def tearDownModule() -> None:
    _CLAIMS.close()


def another(app_id: str, version: str = "1.0.0") -> bytes:
    """A sound archive of an app with another id."""
    return zipped(members(version={**VERSION, "app_id": app_id, "version": version},
                          declaration={**DECLARATION, "app_id": app_id}))


def sha(blob: bytes) -> str:
    return hashlib.sha256(blob).hexdigest()


class _Shelf(_Home):
    """A store made by ``init``, and the words of the shelf said about its ``system``."""

    def put(self, blob: bytes, title: str = "Board", **more) -> dict:
        out = marketplace.publish(self.store, sandbox_id=SANDBOX, title=title, blob=blob,
                                  shelf=True, **more)
        self.assertTrue(out.get("ok"), out)
        return out

    def shelf(self) -> dict:
        out = marketplace.shelf(self.store, sandbox_id=SANDBOX)
        self.assertTrue(out.get("ok"), out)
        return out

    def apps(self) -> dict[str, dict]:
        return {row["app_id"]: row for row in self.shelf()["apps"]}

    def remove(self, app_id: str) -> dict:
        return marketplace.remove(self.store, sandbox_id=SANDBOX, app_id=app_id)

    def initialise(self, slot: str, **more) -> dict:
        return marketplace.initialise(self.store, sandbox_id=SANDBOX, slot=slot, **more)

    def off(self) -> list[dict]:
        out = marketplace.uninitialised(self.store, sandbox_id=SANDBOX)
        self.assertTrue(out.get("ok"), out)
        return out["apps"]

    def nodes(self) -> dict[str, tuple]:
        """Every node of the tree: its label, what it denotes and what it wears."""
        return {node: (each.label, each.slot, each.artifact, each.icon)
                for node, each in self.log().entries.items()}


class OnTheShelf(_Shelf):
    def test_a_tree_with_no_app_has_no_shelf(self) -> None:
        before = self.held()
        self.assertEqual(self.shelf(), {"ok": True, "group": "", "apps": []})
        self.assertEqual(self.off(), [])
        self.assertEqual(self.held(), before)

    def test_the_first_app_makes_the_shelf_under_the_objects_branch(self) -> None:
        blob = archive()
        out = self.put(blob)
        log = self.log()
        group = ld.parent_of(out["node"])
        self.assertEqual((log.entries[group].label, ld.parent_of(group)),
                         ("apps", log.object_root))
        listed = self.shelf()
        self.assertEqual(listed["group"], group)
        (row,) = listed["apps"]
        self.assertEqual(
            {key: row[key] for key in ("node", "app_id", "initialised", "title", "version",
                                       "slot", "sha256")},
            {"node": out["node"], "app_id": "board", "initialised": True, "title": "Board",
             "version": "1.0.0", "slot": out["slot"], "sha256": sha(blob)})
        self.assertNotIn("problem", row)

    def test_the_shelf_is_made_once_and_holds_each_app_on_its_own_node(self) -> None:
        first = self.put(archive())
        second = self.put(another("ledger"), title="Ledger")
        again = self.put(archive("1.1.0"))
        self.assertEqual(again["node"], first["node"])
        self.assertNotEqual(second["node"], first["node"])
        self.assertEqual(ld.parent_of(second["node"]), ld.parent_of(first["node"]))
        self.assertEqual([(row["app_id"], row["title"], row["version"])
                          for row in self.shelf()["apps"]],
                         [("board", "Board", "1.1.0"), ("ledger", "Ledger", "1.0.0")])
        self.assertEqual([each.label for each in self.log().children_of(
            self.log().object_root).values()], ["apps"])

    def test_it_is_put_on_the_shelf_or_somewhere_else_and_not_both(self) -> None:
        before = self.held()
        for elsewhere in ({"under": "1-3"}, {"node": "1-3"}):
            out = marketplace.publish(self.store, sandbox_id=SANDBOX, title="Board",
                                      blob=archive(), shelf=True, **elsewhere)
            self.assertIn("one of the three", out.get("error", ""), out)
        self.assertEqual(self.held(), before)

    def test_a_tree_with_no_objects_branch_has_nowhere_to_keep_one(self) -> None:
        before = self.held()
        bare = (types.SimpleNamespace(object_root=""), self.msn, None)
        with mock.patch.object(marketplace, "_log", return_value=bare):
            out = marketplace.publish(self.store, sandbox_id=SANDBOX, title="Board",
                                      blob=archive(), shelf=True)
        self.assertIn("nowhere to keep apps", out.get("error", ""), out)
        self.assertEqual(self.held(), before)

    def test_an_entry_under_another_group_is_not_on_the_shelf(self) -> None:
        self.put(another("ledger"), title="Ledger")
        marketplace.publish(self.store, sandbox_id=SANDBOX, title="Board", blob=archive(),
                            under=self.log().object_root)
        self.assertEqual(list(self.apps()), ["ledger"])
        self.assertIn("no app 'board'", self.remove("board")["error"])

    def test_a_node_whose_file_does_not_read_says_why(self) -> None:
        self.put(archive())
        with mock.patch.object(marketplace, "decode_artifact", side_effect=ValueError("a hole")):
            (row,) = self.shelf()["apps"]
        self.assertEqual((row["initialised"], row["app_id"]), (False, "board"))
        self.assertIn("does not decode: a hole", row["problem"])
        self.assertNotIn("version", row)


class Removed(_Shelf):
    def test_the_node_lets_go_and_the_file_stays_byte_for_byte(self) -> None:
        blob = archive()
        out = self.put(blob, glyph="folder")
        worn = self.apps()["board"]["glyph"]
        files, nodes = self.files(), self.nodes()
        rows = self.store.read_artifact_document(
            tenant_id=marketplace.TENANT, document_id=files[out["slot"]]["document_id"]).rows
        gone = self.remove("board")
        self.assertEqual(gone, {"ok": True, "node": out["node"], "app_id": "board",
                                "slot": out["slot"]})
        self.assertEqual(self.shelf()["apps"], [{"node": out["node"], "app_id": "board",
                                                 "glyph": worn, "initialised": False}])
        self.assertEqual(worn, "folder")
        self.assertEqual(self.files(), files)
        self.assertEqual([row.raw for row in self.store.read_artifact_document(
            tenant_id=marketplace.TENANT,
            document_id=files[out["slot"]]["document_id"]).rows], [row.raw for row in rows])
        label, slot, _artifact, icon = nodes[out["node"]]
        self.assertEqual(self.nodes(), {**nodes, out["node"]: (label, slot, "", icon)})
        self.assertEqual(self.off(), [{"slot": out["slot"], "app_id": "board", "title": "Board",
                                       "version": "1.0.0", "sha256": sha(blob)}])

    def test_removing_one_renumbers_no_other(self) -> None:
        first = self.put(archive())
        second = self.put(another("ledger"), title="Ledger")
        third = self.put(another("almanac"), title="Almanac")
        self.assertTrue(self.remove("board").get("ok"))
        apps = self.apps()
        self.assertEqual([(apps[name]["node"], apps[name]["initialised"])
                          for name in ("board", "ledger", "almanac")],
                         [(first["node"], False), (second["node"], True),
                          (third["node"], True)])
        for out, name in ((second, "ledger"), (third, "almanac")):
            self.assertEqual(self.read(out["node"]).app_id, name)

    def test_what_is_not_there_or_not_initialised_is_not_removed(self) -> None:
        self.put(archive())
        before = self.held()
        self.assertIn("no app 'ledger' is on this sandbox's shelf", self.remove("ledger")["error"])
        self.assertIn("no app '' is on", self.remove("  ")["error"])
        self.assertEqual(self.held(), before)
        self.assertTrue(self.remove("board").get("ok"))
        before = self.held()
        self.assertIn("board is not initialised", self.remove("board")["error"])
        self.assertEqual(self.held(), before)

    def test_a_tree_with_no_shelf_has_nothing_to_remove(self) -> None:
        before = self.held()
        self.assertIn("no app 'board'", self.remove("board")["error"])
        self.assertEqual(self.held(), before)

    def test_an_app_whose_file_no_longer_reads_is_removed_without_reading_it(self) -> None:
        out = self.put(archive())
        with mock.patch.object(marketplace, "_kept", side_effect=AssertionError("read")), \
                mock.patch.object(marketplace, "_archive", side_effect=AssertionError("read")):
            self.assertTrue(self.remove("board").get("ok"))
        self.assertEqual(self.log().entries[out["node"]].artifact, "")
        self.assertIn(out["slot"], self.files())

    def test_a_refusal_to_let_go_is_the_answer(self) -> None:
        self.put(archive())
        said = {"ok": False, "error": "not now"}
        with mock.patch.object(marketplace._documents, "detach_document", return_value=said):
            self.assertEqual(self.remove("board"), said)


class Discarded(_Shelf):
    """The one verb of the shelf that deletes: an archive on no node, offered to nobody."""

    def discard(self, slot: str) -> dict:
        return marketplace.discard(self.store, sandbox_id=SANDBOX, slot=slot)

    def test_a_file_on_no_node_is_deleted_and_the_tree_is_as_it_was(self) -> None:
        blob = archive()
        out = self.put(blob)
        kept_as = self.files()[out["slot"]]["document_id"]
        self.assertTrue(self.remove("board").get("ok"))
        nodes = self.nodes()
        gone = self.discard(out["slot"])
        self.assertEqual(gone, {"ok": True, "slot": out["slot"], "app_id": "board",
                                "version": "1.0.0", "sha256": sha(blob), "bytes": len(blob)})
        self.assertEqual(self.files(), {})
        self.assertIsNone(self.store.read_artifact_document(
            tenant_id=marketplace.TENANT, document_id=kept_as))
        self.assertEqual(self.off(), [])
        # The slot is still a node of the tree, where the store now holds no file.
        self.assertEqual(self.nodes(), nodes)
        self.assertIn(out["slot"], self.log().artifacts())

    def test_no_other_file_moves_and_the_slot_is_not_given_again(self) -> None:
        first = self.put(archive())
        second = self.put(another("ledger"), title="Ledger")
        third = self.put(another("almanac"), title="Almanac")
        self.assertTrue(self.remove("board").get("ok"))
        files = self.files()
        rows = {slot: [row.raw for row in self.store.read_artifact_document(
            tenant_id=marketplace.TENANT, document_id=found["document_id"]).rows]
            for slot, found in files.items()}
        self.assertTrue(self.discard(first["slot"]).get("ok"))
        left = self.files()
        self.assertEqual(left, {slot: files[slot] for slot in (second["slot"], third["slot"])})
        for slot, found in left.items():
            self.assertEqual([row.raw for row in self.store.read_artifact_document(
                tenant_id=marketplace.TENANT, document_id=found["document_id"]).rows], rows[slot])
        for out, name in ((second, "ledger"), (third, "almanac")):
            self.assertEqual(self.read(out["node"]).app_id, name)
        again = self.put(another("planner"), title="Planner")
        self.assertNotIn(again["slot"], {first["slot"], second["slot"], third["slot"]})

    def test_the_same_bytes_put_again_are_kept_anew(self) -> None:
        blob = archive()
        out = self.put(blob)
        self.assertTrue(self.remove("board").get("ok"))
        self.assertTrue(self.discard(out["slot"]).get("ok"))
        again = self.put(blob)
        self.assertEqual((again["node"], again["sha256"], again["unchanged"]),
                         (out["node"], sha(blob), False))
        self.assertNotEqual(again["slot"], out["slot"])
        self.assertEqual(self.read(again["node"]).blob, blob)

    def test_a_file_a_node_denotes_is_refused(self) -> None:
        out = self.put(archive())
        before = self.held()
        said = self.discard(out["slot"])
        self.assertIn(f"board at {out['node']} denotes the file at {out['slot']}", said["error"])
        self.assertIn("take it off the shelf first", said["error"])
        self.assertEqual(self.held(), before)

    def test_what_is_not_a_record_this_tree_keeps_is_refused(self) -> None:
        out = self.put(archive())
        self.assertTrue(self.remove("board").get("ok"))
        before = self.held()
        log = self.log()
        record = ld.parent_of(out["slot"])
        for slot in ("", "  ", out["node"], record, ld.parent_of(record), out["slot"] + "-1",
                     record + "-99"):
            with self.subTest(slot=slot):
                said = self.discard(slot)
                self.assertFalse(said.get("ok"), said)
        self.assertIn("is not a record this sandbox keeps", self.discard(out["node"])["error"])
        self.assertIn("the store holds no file at", self.discard(record + "-99")["error"])
        self.assertIn(out["slot"], log.artifacts())
        self.assertEqual(self.held(), before)

    def test_a_record_kept_by_hand_is_not_the_shelfs_to_delete(self) -> None:
        kept = documents.file_artifact(self.store, sandbox_id=SANDBOX, name="Deed",
                                       blob=b"a deed, scanned", kind="record")
        self.assertTrue(kept.get("ok"), kept)
        before = self.held()
        said = self.discard(kept["slot"])
        self.assertIn("is not an app's archive, so it is not this shelf's to delete",
                      said["error"])
        self.assertEqual(self.held(), before)

    def test_a_file_of_another_kind_is_not_a_record(self) -> None:
        kept = documents.file_artifact(self.store, sandbox_id=SANDBOX, name="Field",
                                       blob=archive(), kind="image")
        self.assertTrue(kept.get("ok"), kept)
        before = self.held()
        self.assertIn("is not a record this sandbox keeps", self.discard(kept["slot"])["error"])
        self.assertEqual(self.held(), before)

    def test_a_file_already_deleted_says_the_store_holds_none(self) -> None:
        out = self.put(archive())
        self.assertTrue(self.remove("board").get("ok"))
        self.assertTrue(self.discard(out["slot"]).get("ok"))
        before = self.held()
        self.assertIn(f"the store holds no file at {out['slot']}",
                      self.discard(out["slot"])["error"])
        self.assertEqual(self.held(), before)

    def test_a_file_offered_to_others_is_kept_for_as_long_as_it_is_offered(self) -> None:
        out = self.put(archive())
        offered = marketplace.offer(self.store, sandbox_id=SANDBOX, node=out["node"])
        self.assertTrue(offered.get("ok"), offered)
        self.assertTrue(self.remove("board").get("ok"))
        before = self.held()
        said = self.discard(out["slot"])
        self.assertIn(f"is offered to others at {offered['at']}", said["error"])
        self.assertEqual(self.held(), before)
        self.assertIn(out["slot"], self.files())

    def test_a_store_that_refuses_the_delete_is_the_answer(self) -> None:
        out = self.put(archive())
        self.assertTrue(self.remove("board").get("ok"))
        before = self.held()
        with mock.patch.object(self.store, "delete_single_document_efficient",
                               side_effect=ValueError("authoritative_document_missing")):
            said = self.discard(out["slot"])
        self.assertIn(f"the file at {out['slot']} could not be deleted", said["error"])
        self.assertEqual(self.held(), before)


class InitialisedAgain(_Shelf):
    def test_an_app_put_back_is_as_it_was_and_nothing_is_kept_twice(self) -> None:
        out = self.put(archive(), glyph="folder")
        listed, files = self.shelf(), self.files()
        gone = self.remove("board")
        back = self.initialise(gone["slot"])
        self.assertEqual(back, {"ok": True, "node": out["node"], "slot": out["slot"],
                                "sha256": out["sha256"], "unchanged": False,
                                "app_id": "board", "version": "1.0.0"})
        self.assertEqual(self.shelf(), listed)
        self.assertEqual(self.files(), files)
        self.assertEqual(self.off(), [])

    def test_initialising_what_is_initialised_writes_nothing(self) -> None:
        out = self.put(archive())
        before = self.held()
        again = self.initialise(out["slot"])
        self.assertEqual((again["ok"], again["unchanged"], again["node"]),
                         (True, True, out["node"]))
        self.assertEqual(self.held(), before)

    def test_another_version_is_initialised_and_the_other_stays_kept(self) -> None:
        older = self.put(archive("1.0.0"))
        newer = self.put(archive("2.0.0"))
        self.assertEqual([(row["slot"], row["version"]) for row in self.off()],
                         [(older["slot"], "1.0.0")])
        back = self.initialise(older["slot"])
        self.assertEqual((back["ok"], back["node"], back["version"], back["unchanged"]),
                         (True, newer["node"], "1.0.0", False))
        self.assertEqual(self.apps()["board"]["version"], "1.0.0")
        self.assertEqual([(row["slot"], row["version"]) for row in self.off()],
                         [(newer["slot"], "2.0.0")])
        self.assertEqual(sorted(self.files()), sorted([older["slot"], newer["slot"]]))

    def test_a_file_kept_by_hand_is_put_on_a_shelf_made_for_it(self) -> None:
        blob = another("ledger", "0.3.0")
        kept = documents.file_artifact(self.store, sandbox_id=SANDBOX, name="Ledger",
                                       blob=blob, kind="record")
        self.assertTrue(kept.get("ok"), kept)
        self.assertEqual(self.shelf()["group"], "")
        self.assertEqual(self.off(), [{"slot": kept["slot"], "app_id": "ledger",
                                       "title": "Ledger", "version": "0.3.0",
                                       "sha256": sha(blob)}])
        out = self.initialise(kept["slot"], glyph="folder")
        self.assertTrue(out.get("ok"), out)
        row = self.apps()["ledger"]
        self.assertEqual((row["node"], row["title"], row["version"], row["glyph"],
                          row["initialised"]),
                         (out["node"], "Ledger", "0.3.0", "folder", True))
        self.assertEqual(self.read(out["node"]).blob, blob)

    def test_a_file_that_is_not_an_app_writes_nothing(self) -> None:
        kept = documents.file_artifact(self.store, sandbox_id=SANDBOX, name="A letter",
                                       blob=b"Dear reader,\n", kind="record")
        self.assertTrue(kept.get("ok"), kept)
        before = self.held()
        self.assertIn(f"the file at {kept['slot']} is not an app's archive",
                      self.initialise(kept["slot"])["error"])
        self.assertIn("the store holds no file at 1-1-4-2-9", self.initialise("1-1-4-2-9")["error"])
        self.assertIn("the store holds no file at ", self.initialise("")["error"])
        self.assertEqual(self.held(), before)
        self.assertEqual(self.off(), [])
        self.assertEqual(self.shelf()["group"], "")

    def test_a_file_that_is_not_the_bytes_it_was_kept_as_writes_nothing(self) -> None:
        out = self.put(archive())
        self.remove("board")
        before = self.held()
        with mock.patch.object(marketplace, "artifact_digest", return_value="0" * 64):
            self.assertIn("is not the bytes it was kept as",
                          self.initialise(out["slot"])["error"])
            self.assertEqual(self.off(), [])
        self.assertEqual(self.held(), before)

    def test_a_file_another_node_denotes_is_refused_before_anything_is_let_go(self) -> None:
        mine = self.put(archive("1.0.0"))
        theirs = marketplace.publish(self.store, sandbox_id=SANDBOX, title="Board",
                                     blob=archive("2.0.0"), under=self.log().object_root)
        self.assertTrue(theirs.get("ok"), theirs)
        before = self.held()
        out = self.initialise(theirs["slot"])
        self.assertIn(f"the file at {theirs['slot']} hangs on {theirs['node']}", out["error"])
        self.assertEqual(self.held(), before)
        self.assertEqual(self.log().entries[mine["node"]].artifact, mine["slot"])

    def test_the_same_bytes_on_another_node_are_not_published_twice_or_let_go(self) -> None:
        theirs = marketplace.publish(self.store, sandbox_id=SANDBOX, title="Board",
                                     blob=archive("2.0.0"), under=self.log().object_root)
        mine = self.put(archive("1.0.0"))
        files = self.files()
        out = marketplace.publish(self.store, sandbox_id=SANDBOX, title="Board",
                                  blob=archive("2.0.0"), shelf=True)
        self.assertIn(f"hangs on {theirs['node']}", out.get("error", ""), out)
        self.assertEqual((out["stopped_at"], out["node"]), ("attach", mine["node"]))
        self.assertEqual(self.files(), files)
        self.assertEqual(self.log().entries[mine["node"]].artifact, mine["slot"])

    def test_a_stop_between_the_two_writes_says_where(self) -> None:
        older = self.put(archive("1.0.0"))
        self.put(archive("2.0.0"))
        said = {"ok": False, "error": "not now"}
        for verb, where in (("detach_document", "detach"), ("attach_document", "attach")):
            with self.subTest(stopped_at=where), \
                    mock.patch.object(marketplace._documents, verb, return_value=said):
                out = self.initialise(older["slot"])
                self.assertEqual((out["ok"], out["error"], out["stopped_at"], out["slot"]),
                                 (False, "not now", where, older["slot"]))
        # Stopped after the node let go: the same call made again finishes it.
        back = self.initialise(older["slot"])
        self.assertEqual((back["ok"], back["unchanged"]), (True, False))
        self.assertEqual(self.apps()["board"]["version"], "1.0.0")


class WhatCanBePutBack(_Shelf):
    def test_only_records_no_node_denotes_are_read(self) -> None:
        on = self.put(archive())
        loose = documents.file_artifact(self.store, sandbox_id=SANDBOX, name="Ledger",
                                        blob=another("ledger"), kind="record")
        picture = documents.file_artifact(self.store, sandbox_id=SANDBOX, name="Almanac",
                                          blob=another("almanac"), kind="image")
        self.assertTrue(loose.get("ok") and picture.get("ok"), (loose, picture))
        with mock.patch.object(marketplace, "_kept", wraps=marketplace._kept) as kept:
            listed = self.off()
        self.assertEqual([call.args[3] for call in kept.call_args_list], [loose["slot"]])
        self.assertEqual([(row["slot"], row["app_id"]) for row in listed],
                         [(loose["slot"], "ledger")])
        self.assertNotIn(on["slot"], [row["slot"] for row in listed])


class TakenOntoTheShelf(_Two):
    def shelf(self) -> list[dict]:
        return marketplace.shelf(self.taker, sandbox_id=SANDBOX)["apps"]

    def test_a_taken_app_is_initialised_on_the_takers_shelf(self) -> None:
        out = self.take(under="", shelf=True)
        self.assertTrue(out.get("ok"), out)
        self.assertEqual(out["fetched"], True)
        (row,) = self.shelf()
        self.assertEqual((row["node"], row["app_id"], row["title"], row["initialised"],
                          "sha256:" + row["sha256"]),
                         (out["node"], "board", "Board", True, self.offered["hash"]))

    def test_an_app_removed_is_taken_again_without_a_call_to_the_giver(self) -> None:
        first = self.take(under="", shelf=True)
        self.assertTrue(marketplace.remove(self.taker, sandbox_id=SANDBOX,
                                           app_id="board").get("ok"))
        files = self.taker.artifacts_filed_in(tenant_id=marketplace.TENANT,
                                              msn_id=self.taker_msn, sandbox=SANDBOX)
        self.asked.clear()

        def nobody(call):
            raise AssertionError("the giver was asked")

        again = self.take(read=nobody, under="", shelf=True)
        self.assertEqual((again["ok"], again["fetched"], again["node"], again["slot"],
                          again["unchanged"]),
                         (True, False, first["node"], first["slot"], False))
        self.assertEqual(self.taker.artifacts_filed_in(
            tenant_id=marketplace.TENANT, msn_id=self.taker_msn, sandbox=SANDBOX), files)
        self.assertEqual([row["initialised"] for row in self.shelf()], [True])

    def test_kept_bytes_that_do_not_read_are_asked_for_again(self) -> None:
        self.take(under="", shelf=True)
        self.asked.clear()
        with mock.patch.object(marketplace, "_kept", return_value=(b"", {}, "a hole")):
            again = self.take(under="", shelf=True)
        self.assertEqual((again["ok"], again["fetched"]), (True, True))
        self.assertGreater(len(self.asked), 1)

    def test_another_hash_is_not_answered_from_what_is_kept(self) -> None:
        self.take(under="", shelf=True)
        self.asked.clear()
        out = self.take(under="", shelf=True, hash="sha256:" + "0" * 64)
        self.assertIn("is not the version asked for", out["error"])
        self.assertGreater(len(self.asked), 1)


if __name__ == "__main__":
    unittest.main()
