"""An instance keeps its own tree true to its store, in the write that changed the store.

``micyte.engine.local_domain.keeping``; ``docs/standards/mpi/system-tree.md`` §1, §4, §5.
The system tree lists an instance's sandboxes and the documents of them that have an
address. Sandboxes and documents come and go through many verbs, and each says what its
write means for the tree:

    a sandbox is given its tree      -> it is numbered
    a sandbox names itself           -> its node says the name
    a document is taken as a source  -> it has a source node, and the version taken
    a document is re-keyed           -> its node follows it

Held here, over a store this package makes:

* each of the four, through the verb a person or a host would use, in ONE write;
* a verb that writes the system sandbox's own tree gets the instance's change made on top
  of its own, never a second copy of the document;
* saying what is already so writes nothing;
* an instance that keeps no tree is written exactly as it was before there was a keeper,
  and is asked about once;
* a tree that is kept and cannot be read refuses the verb, and the verb writes nothing.
"""

from __future__ import annotations

import contextlib
import dataclasses
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from micyte.core import instance_baseline as baseline
from micyte.core import msl
from micyte.core.datum_documents import AuthoritativeDatumDocumentRow
from micyte.core.datum_ops import field_registry as fr
from micyte.core.datum_ops import local_domain as ld
from micyte.core.datum_semantics.engine import IDENTITY_POLICY_TOKEN
from micyte.core.document_naming import parse_canonical_document_id
from micyte.core.mss import content_addressed
from micyte.domains import system_tree
from micyte.domains.system_tree import minting
from micyte.domains.system_tree.tree import SystemTreeError
from micyte.engine import Engine, provision, write_kernel
from micyte.engine.documents import write as documents
from micyte.engine.documents.rename import rename_documents
from micyte.engine.local_domain import keeping
from micyte.engine.local_domain import provision as local_domain
from micyte.engine.local_domain import system_tree as tree_writes
from micyte.engine.local_domain import write as tree_verbs
from micyte.ui.__main__ import main as command

BASE = msl.load_base()
TENANT = system_tree.TENANT
HOME = provision.UNREGISTERED_MSN
#: A second instance of the same store, which keeps no tree. A fixture: no party holds it.
OTHER = "3-2-3-17-99-1-1-1-1-1"
TREE = baseline.LCL_DOCUMENT
CLIMATE, HALL = (1, 4, 3), (1, 4, 3, 1)

#: What this file's tests claim in the process's field registry, undone when it is done.
_CLAIMS = contextlib.ExitStack()


def setUpModule() -> None:
    _CLAIMS.enter_context(fr.instance_namespaces_isolated())


def tearDownModule() -> None:
    _CLAIMS.close()


def _tree_document(msn: str, sandbox: str):
    requirement = next(r for r in baseline.BASELINE_DOCUMENTS if r.name == TREE)

    def build(rows):
        return provision.sandbox_document(
            msn, sandbox, baseline.provision_name(requirement), tuple(rows),
            role="local_domain", metadata={"archetype": requirement.archetype})
    return build


class _Home(unittest.TestCase):
    """A store made by ``init``, with a thermostat's sandbox and one module in it."""

    def setUp(self) -> None:
        env = mock.patch.dict(os.environ, {IDENTITY_POLICY_TOKEN: "mss_binary_v4"})
        env.start()
        self.addCleanup(env.stop)
        tmp = tempfile.TemporaryDirectory(prefix="micyte_keeping_")
        self.addCleanup(tmp.cleanup)
        made = provision.init_store(Path(tmp.name) / "home.sqlite3", title="Home",
                                    draft_base=True, now=1000)
        self.store_path = made.path
        self.store = Engine.open(made.path).store
        provision.enrol(self.store, sandbox="climate", title="Thermostat", manager=True, now=1001)
        provision.enrol(self.store, sandbox="climate", title="Hall thermometer", now=1002)

    def tree(self):
        return system_tree.load(self.store, BASE, msn_id=HOME).tree

    def given_its_tree(self, sandbox: str, msn: str = HOME) -> dict:
        """A new sandbox, as a host makes one: its anchor first, then its tree at the door."""
        anchor = provision.anchor_document(msn, sandbox, BASE)
        self.store.replace_documents_efficient(tenant_id=TENANT, replacements=[(None, anchor)])
        provision.claim_numbering(self.store)
        return local_domain.provision_local_domain(
            self.store, msn=msn, sandbox=sandbox, namespace=fr.MSL, anchor=anchor,
            build_document=_tree_document(msn, sandbox))

    def held(self) -> dict[str, list]:
        """Every document the store holds, by id, with its rows."""
        return {str(d.document_id): [row.raw for row in d.rows]
                for sandbox in self.store.sandbox_names(tenant_id=TENANT)
                for d in self.store.read_documents_by_sandbox(tenant_id=TENANT, sandbox=sandbox)}

    def id_of(self, sandbox: str, name: str, msn: str = HOME) -> str:
        return str(self.store.document_id_for(
            tenant_id=TENANT, sandbox=sandbox, name=name, msn_id=msn))

    def hash_of(self, sandbox: str, name: str, msn: str = HOME) -> str:
        return "sha256:" + parse_canonical_document_id(
            self.id_of(sandbox, name, msn)).version_hash.rsplit(":", 1)[-1]

    def own_tree(self, sandbox: str, msn: str = HOME):
        return ld.read_log(self.store.read_authoritative_document(
            tenant_id=TENANT, document_id=self.id_of(sandbox, TREE, msn)))


class WhatIsMeant(_Home):
    """The pure half: a tree, and what was said of it."""

    def test_a_sandbox_is_numbered_once(self) -> None:
        tree = self.tree()
        once = keeping.meant(tree, [keeping.Made(HOME, "garden")])
        self.assertEqual(once.node((1, 4, 4)).name, "garden")
        self.assertEqual(once.node((1, 4, 4)).title, "Garden")
        self.assertEqual(keeping.meant(once, [keeping.Made(HOME, "garden")]), once)
        self.assertEqual(keeping.meant(tree, [keeping.Made(HOME, "climate")]), tree)

    def test_a_version_is_fixed_once_for_each_hash(self) -> None:
        tree = self.tree()
        one, two = "ab" * 32, "sha256:" + "cd" * 32
        fixed = keeping.meant(tree, [keeping.Fixed(HOME, "climate", "hall_thermometer", one)])
        self.assertEqual(fixed.node((*HALL, 1)).hash, "sha256:" + one)
        self.assertEqual(fixed.node((*HALL, 1)).title, "version 1")
        self.assertEqual(
            keeping.meant(fixed, [keeping.Fixed(HOME, "climate", "hall_thermometer", one)]),
            fixed, "the newest version already carries it")
        moved = keeping.meant(fixed, [keeping.Fixed(HOME, "climate", "hall_thermometer", two)])
        self.assertEqual(moved.node((*HALL, 2)).hash, two)
        # The document went back to what it was: that is a version fixed anew, because the
        # newest one says otherwise.
        back = keeping.meant(moved, [keeping.Fixed(HOME, "climate", "hall_thermometer", one)])
        self.assertEqual(back.node((*HALL, 3)).hash, "sha256:" + one)
        # A retired version is not one to stand on.
        retired = minting.retire(fixed, (*HALL, 1), at=7)
        again = keeping.meant(retired, [keeping.Fixed(HOME, "climate", "hall_thermometer", one)])
        self.assertEqual(again.node((*HALL, 2)).hash, "sha256:" + one)
        # A document that had no address is given one, in a sandbox numbered for it.
        new = keeping.meant(tree, [keeping.Fixed(HOME, "garden", "beds", one)])
        self.assertEqual([(n.path, n.name or n.hash) for n in new.nodes[-3:]],
                         [((1, 4, 4), "garden"), ((1, 4, 4, 1), "beds"),
                          ((1, 4, 4, 1, 1), "sha256:" + one)])
        with self.assertRaises(SystemTreeError):
            keeping.meant(tree, [keeping.Fixed(HOME, "climate", "hall_thermometer", "abc")])

    def test_a_batch_of_renames_is_judged_as_it_ends(self) -> None:
        tree = keeping.meant(self.tree(), [keeping.Fixed(HOME, "climate", "porch", "ab" * 32)])
        porch = (*CLIMATE, 2)
        tree = minting.retitle(tree, porch, title="The porch one")
        swapped = keeping.meant(tree, [
            keeping.Renamed(HOME, "climate", "hall_thermometer", "porch"),
            keeping.Renamed(HOME, "climate", "porch", "hall_thermometer")])
        self.assertEqual((swapped.node(HALL).name, swapped.node(porch).name),
                         ("porch", "hall_thermometer"))
        # A title that was the name's own follows; a title somebody gave is kept.
        self.assertEqual((swapped.node(HALL).title, swapped.node(porch).title),
                         ("Porch", "The porch one"))
        # A document with no address has no node to follow it.
        self.assertEqual(keeping.meant(tree, [keeping.Renamed(HOME, "climate", "a", "b")]), tree)
        self.assertEqual(keeping.meant(tree, [keeping.Renamed(HOME, "nowhere", "a", "b")]), tree)
        with self.assertRaises(SystemTreeError):
            keeping.meant(tree, [keeping.Renamed(HOME, "climate", "hall_thermometer", "porch")])


class TheVerbs(_Home):
    """Each meaning through the verb that causes it, on a tree that is kept."""

    def test_a_sandbox_given_its_tree_is_numbered_in_that_write(self) -> None:
        writes: list[int] = []
        door = self.store.replace_documents_efficient

        def counted(**how):
            writes.append(len(how["replacements"]))
            return door(**how)

        anchor = provision.anchor_document(HOME, "garden", BASE)
        door(tenant_id=TENANT, replacements=[(None, anchor)])
        provision.claim_numbering(self.store)
        with mock.patch.object(self.store, "replace_documents_efficient", counted):
            local_domain.provision_local_domain(
                self.store, msn=HOME, sandbox="garden", namespace=fr.MSL, anchor=anchor,
                build_document=_tree_document(HOME, "garden"))
        # The sandbox's anchor, the instance's tree and the anchor that denotes it: one write.
        self.assertEqual(writes, [3])
        tree = self.tree()
        self.assertEqual((tree.node((1, 4, 4)).name, tree.node((1, 4, 4)).title),
                         ("garden", "Garden"))
        self.assertTrue(self.own_tree("garden").canonical)
        # A party is enrolled into it where it stands; nothing is numbered twice.
        seat = provision.enrol(self.store, sandbox="garden", title="Sprinkler", manager=True)
        self.assertEqual((seat.node, seat.minted_sandbox), ((1, 4, 4), False))

    def test_a_sandbox_that_names_itself_is_retitled_whichever_verb_named_it(self) -> None:
        named = documents.name_sandbox(self.store, sandbox_id="climate", title="Greenhouse",
                                       msn_id=HOME)
        self.assertTrue(named.get("written"), named)
        self.assertEqual(self.tree().node(CLIMATE).title, "Greenhouse")
        self.assertEqual(self.tree().node(CLIMATE).name, "climate")
        # The same node, renamed on the tree's own page.
        own = self.own_tree("climate").sandbox_node
        answer = tree_verbs.rename_node(self.store, sandbox_id="climate", node=own,
                                        label="Orangery", msn_id=HOME)
        self.assertTrue(answer.get("ok"), answer)
        self.assertEqual(self.tree().node(CLIMATE).title, "Orangery")
        # Renaming any other node of that tree says nothing about the sandbox.
        before = self.held()
        other = self.own_tree("climate").object_root
        made = tree_verbs.define_type(self.store, sandbox_id="climate", parent_node=other,
                                      label="rooms", msn_id=HOME)
        self.assertTrue(made.get("ok"), made)
        after = self.held()
        self.assertNotEqual(before, after, "the control: the verb did write")
        system = {key for key in set(before) | set(after) if ".system." in key}
        self.assertEqual({k: before.get(k) for k in system}, {k: after.get(k) for k in system})

    def test_the_system_sandbox_names_itself_in_one_copy_of_its_tree(self) -> None:
        """The verb writes the system sandbox's tree, and so does the keeper: the
        instance's change is made on the verb's rows, and the document is written once."""
        writes: list[list[str]] = []
        door = self.store.replace_documents_efficient

        def counted(**how):
            writes.append([str(prior) for prior, _doc in how["replacements"]])
            return door(**how)

        with mock.patch.object(self.store, "replace_documents_efficient", counted):
            named = documents.name_sandbox(self.store, sandbox_id="system", title="Core",
                                           msn_id=HOME)
        self.assertTrue(named.get("written"), named)
        self.assertEqual(len(writes), 1)
        self.assertEqual(len(writes[0]), len(set(writes[0])), "no document replaced twice")
        held = system_tree.load(self.store, BASE, msn_id=HOME)
        self.assertEqual(held.tree.node((1, 4, 1)).title, "Core")
        log = ld.read_log(held.domain)
        self.assertEqual((log.canonical, log.label_of(log.sandbox_node)), (True, "Core"))

    def test_a_document_taken_as_a_source_has_its_version_fixed_on_the_holders_tree(self) -> None:
        self.given_its_tree("garden")
        pinned = documents.declare_tree_source(
            self.store, sandbox_id="garden", declared_name="climate_hall_thermometer",
            msn_id=HOME)
        self.assertTrue(pinned.get("ok"), pinned)
        tree = self.tree()
        version = tree.node((*HALL, 1))
        self.assertEqual(version.hash, self.hash_of("climate", "hall_thermometer"))
        self.assertEqual(version.hash, "sha256:" + pinned["pin"])
        # The taker's tree holds the pin, and no node of the instance's tree but the version.
        self.assertEqual([entry.label for entry in self.own_tree("garden").sources().values()
                          if "hall_thermometer" in entry.label],
                         [f"{HOME}.climate_hall_thermometer"])
        self.assertIsNone(tree.node((1, 4, 4, 1)), "the taker is given no source by taking")
        # Taken again at the same hash by the instance itself, whose own tree is the one
        # being written: nothing is fixed twice, and the pin is there.
        again = documents.declare_tree_source(
            self.store, sandbox_id="system", declared_name="climate_hall_thermometer",
            msn_id=HOME)
        self.assertTrue(again.get("ok"), again)
        held = system_tree.load(self.store, BASE, msn_id=HOME)
        self.assertEqual(len(held.tree.children(HALL)), 1)
        self.assertIn(f"{HOME}.climate_hall_thermometer",
                      [entry.label for entry in ld.read_log(held.domain).sources().values()])

    def test_the_instance_takes_a_document_with_no_address_and_both_land_in_one_tree(self) -> None:
        """The pin and the node it causes are rows of the same document here."""
        self.given_its_tree("garden")
        again = documents.declare_tree_source(
            self.store, sandbox_id="system", declared_name=f"garden_{TREE}", msn_id=HOME)
        self.assertTrue(again.get("ok"), again)
        held = system_tree.load(self.store, BASE, msn_id=HOME)
        source = held.tree.node((1, 4, 4, 1))
        self.assertEqual((source.name, held.tree.node((1, 4, 4, 1, 1)).hash),
                         (TREE, "sha256:" + again["pin"]))
        log = ld.read_log(held.domain)
        self.assertTrue(log.canonical)
        self.assertIn(f"{HOME}.garden_{TREE}", [e.label for e in log.sources().values()])

    def test_a_re_keyed_document_keeps_its_address(self) -> None:
        before = self.id_of("climate", "hall_thermometer")
        done = rename_documents(self.store, tenant_id=TENANT,
                                renames=[(before, "porch_thermometer")])
        self.assertEqual(done[0]["status"], "renamed")
        tree = self.tree()
        self.assertEqual((tree.node(HALL).name, tree.node(HALL).title),
                         ("porch_thermometer", "Porch thermometer"))
        # The seat is where it was, and its node names a document the store holds.
        self.assertEqual([s.path for s in tree.seats if s.path == HALL], [HALL])
        self.assertTrue(self.id_of("climate", "porch_thermometer"))
        self.assertFalse(self.id_of("climate", "hall_thermometer"))
        self.assertEqual(provision.seated(self.store, HALL, msn_id=HOME).document,
                         "porch_thermometer")

    def test_saying_what_is_already_so_writes_nothing(self) -> None:
        before = self.held()
        for meaning in (keeping.Made(HOME, "climate"),
                        keeping.Named(HOME, "climate", "Climate"),
                        keeping.Renamed(HOME, "climate", "no_such_document", "another")):
            with self.subTest(meaning=type(meaning).__name__):
                self.assertEqual(keeping.commit(self.store, [meaning]), [])
        self.assertEqual(self.held(), before)
        # ...and a version fixed twice is written once.
        digest = self.hash_of("climate", "hall_thermometer")
        fixed = keeping.Fixed(HOME, "climate", "hall_thermometer", digest)
        self.assertEqual(len(keeping.commit(self.store, [fixed])), 2, "the tree and its anchor")
        self.assertEqual(keeping.commit(self.store, [fixed]), [])


class AKeeperCutsAVersion(_Home):
    """``fix``: the third way a version is fixed, and the one a store on a person's own
    machine can reach today."""

    def test_a_cut_is_minted_once_for_each_state_of_the_document(self) -> None:
        first = provision.fix_version(self.store, HALL)
        self.assertEqual((first.node, first.minted), ((*HALL, 1), True))
        self.assertEqual(first.hash, self.hash_of("climate", "hall_thermometer"))
        again = provision.fix_version(self.store, HALL)
        self.assertEqual((again.node, again.hash, again.minted), ((*HALL, 1), first.hash, False))
        # The document moves on (here: it is re-keyed and takes a row), and is cut again.
        document = self.store.read_authoritative_document(
            tenant_id=TENANT, document_id=self.id_of("climate", "hall_thermometer"))
        grown = content_addressed(dataclasses.replace(document, rows=(
            *document.rows, AuthoritativeDatumDocumentRow(
                datum_address="4-1-1",
                raw=[["4-1-1", fr.marker_in(fr.MSL, "title"), "a reading"], ["one"]]),)))
        self.assertNotEqual(grown.document_id, document.document_id)
        self.store.replace_documents_efficient(
            tenant_id=TENANT, replacements=[(document.document_id, grown)])
        later = provision.fix_version(self.store, HALL)
        self.assertEqual((later.node, later.minted), ((*HALL, 2), True))
        self.assertNotEqual(later.hash, first.hash)
        self.assertEqual([n.hash for n in self.tree().children(HALL)], [first.hash, later.hash])

    def test_what_is_not_a_live_source_is_refused_by_name(self) -> None:
        for node, said in ((CLIMATE, "is not a source"), ((1, 4, 9, 1), "is not a source"),
                           ((1,), "is not a source"), ((1, 4, 2, 1, 1), "is not a source")):
            with self.subTest(node=node), self.assertRaises(provision.ProvisionError) as refused:
                provision.fix_version(self.store, node)
            self.assertIn(said, str(refused.exception))
        # A source that names a document the store does not hold: nothing to be a version of.
        keeping.commit(self.store, [keeping.Fixed(HOME, "climate", "ghost", "ab" * 32)])
        ghost = (*CLIMATE, 2)
        self.assertEqual(self.tree().node(ghost).name, "ghost")
        with self.assertRaises(provision.ProvisionError) as refused:
            provision.fix_version(self.store, ghost)
        self.assertIn("holds no climate/ghost", str(refused.exception))
        # A retired source.
        held = system_tree.load(self.store, BASE, msn_id=HOME)
        self.store.replace_documents_efficient(
            tenant_id=TENANT, replacements=tree_writes.replacements(
                held, minting.retire(held.tree, HALL, at=9)))
        with self.assertRaises(provision.ProvisionError) as refused:
            provision.fix_version(self.store, HALL)
        self.assertIn("is retired", str(refused.exception))

    def test_a_re_keyed_document_is_cut_at_the_node_it_always_had(self) -> None:
        done = rename_documents(self.store, tenant_id=TENANT, renames=[
            (self.id_of("climate", "hall_thermometer"), "porch")])
        self.assertEqual(done[0]["status"], "renamed")
        cut = provision.fix_version(self.store, HALL)
        self.assertEqual((cut.node, cut.minted, cut.hash),
                         ((*HALL, 1), True, self.hash_of("climate", "porch")))

    def test_the_command_says_what_it_did(self) -> None:
        path = str(self.store_path)
        for expect in ("fixed 1-4-3-1-1: sha256:", "nothing to fix: 1-4-3-1-1 already carries"):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(command(["fix", "--db", path, "--node", "1-4-3-1"]), 0)
            self.assertIn(expect, out.getvalue())
        for node, said in (("1-4-3", "is not a source"), ("garden", "is not a node")):
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                self.assertEqual(command(["fix", "--db", path, "--node", node]), 1)
            self.assertIn(said, err.getvalue())


class AnInstanceThatKeepsNoTree(_Home):
    """Every hosted instance until it is given one. The verbs write what they always
    wrote, and the index is asked once for each write."""

    def run_the_verbs(self) -> None:
        self.given_its_tree("field", OTHER)
        self.given_its_tree("barn", OTHER)
        named = documents.name_sandbox(self.store, sandbox_id="field", title="North field",
                                       msn_id=OTHER)
        assert named.get("written"), named
        pinned = documents.declare_tree_source(
            self.store, sandbox_id="barn", declared_name=f"field_{TREE}", msn_id=OTHER,
            owner_msn=OTHER)
        assert pinned.get("ok"), pinned
        # The same batch re-keys a document of the instance that DOES keep a tree, which
        # has no address there, so nothing follows it.
        done = rename_documents(self.store, tenant_id=TENANT, renames=[
            (self.id_of("barn", TREE, OTHER), "tree_of_the_barn")])
        assert done[0]["status"] == "renamed", done

    def test_it_is_written_exactly_as_it_was_before_there_was_a_keeper(self) -> None:
        asked: list[str] = []
        real = keeping.keeps

        def counting(store, msn_id, **how):
            asked.append(msn_id)
            return real(store, msn_id, **how)

        home_before = {k: v for k, v in self.held().items() if f".{HOME}." in k}
        # The index is asked BEFORE either tree is read: a write on an instance that keeps
        # no tree parses no tree to find out what the sandbox calls itself.
        with mock.patch.object(keeping, "keeps", counting), \
                mock.patch.object(write_kernel, "_own_label") as read_for_its_name:
            self.run_the_verbs()
        read_for_its_name.assert_not_called()
        with_the_keeper = self.held()
        # One lookup for each write that could mean something: two trees given, a name, a
        # pin, a re-key.
        self.assertEqual(asked, [OTHER] * 5)
        self.assertEqual({k: v for k, v in with_the_keeper.items() if f".{HOME}." in k},
                         home_before, "the instance that keeps a tree was not written either")

        # The same verbs over a second store, with the keeper taken out.
        tmp = tempfile.TemporaryDirectory(prefix="micyte_keeping_without_")
        self.addCleanup(tmp.cleanup)
        made = provision.init_store(Path(tmp.name) / "home.sqlite3", title="Home",
                                    draft_base=True, now=1000)
        self.store = Engine.open(made.path).store
        provision.enrol(self.store, sandbox="climate", title="Thermostat", manager=True, now=1001)
        provision.enrol(self.store, sandbox="climate", title="Hall thermometer", now=1002)
        with mock.patch.object(keeping, "ride", lambda store, pairs, meanings, **how: list(pairs)):
            self.run_the_verbs()
        self.assertEqual(self.held(), with_the_keeper)


class ATreeThatCannotBeRead(_Home):
    def test_the_verb_is_refused_and_writes_nothing(self) -> None:
        """A store made from another draft of the base: its addresses may mean other
        fields, so the tree is not read, and a verb whose write means something for it
        does not go on without it."""
        self.given_its_tree("garden")
        before = self.held()
        another = "sha256:" + "00" * 32
        with mock.patch.object(msl, "version_hash", lambda base: another):
            for attempt in (
                    lambda: documents.name_sandbox(self.store, sandbox_id="garden",
                                                   title="Orchard", msn_id=HOME),
                    lambda: documents.declare_tree_source(
                        self.store, sandbox_id="garden",
                        declared_name="climate_hall_thermometer", msn_id=HOME),
                    lambda: rename_documents(self.store, tenant_id=TENANT, renames=[
                        (self.id_of("climate", "hall_thermometer"), "porch")]),
                    lambda: self.given_its_tree("orchard")):
                with self.subTest(), self.assertRaises(system_tree.AnotherBase):
                    attempt()
        after = self.held()
        # The one thing the last attempt wrote before its door: the bare anchor this
        # fixture stores first, as a host does. Nothing else moved.
        self.assertEqual({k: v for k, v in after.items() if ".orchard." not in k}, before)
        self.assertEqual(self.tree().node((1, 4, 5)), None)


if __name__ == "__main__":
    unittest.main()
