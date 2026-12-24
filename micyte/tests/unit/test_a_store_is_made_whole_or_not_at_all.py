"""``init`` makes a store whole or not at all, and ``enrol`` changes one in a single write.

``micyte.engine.provision``. A store is the instance, its own tree and its library; an
anchor's structure denotes the tree; the library is filed under the hash a party cites. A
step that fails leaves what was there: no file from a failed ``init``, no node from a
failed ``enrol``.

A sandbox is born with its local domain, the tree a person organizes its documents in:
``system`` from ``init`` and each sandbox ``enrol`` makes, in the same transaction as its
anchor. The library holds none, because its anchor is the base under the base's own hash.
"""

from __future__ import annotations

import contextlib
import dataclasses
import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from micyte.core import instance_baseline as baseline
from micyte.core import msl
from micyte.core.datum_ops import field_registry as fr
from micyte.core.datum_ops import local_domain as ld
from micyte.core.datum_ops.samras_deps import build_magnitude_bitstream, discover_samras_structures
from micyte.core.datum_semantics.engine import IDENTITY_POLICY_TOKEN
from micyte.core.document_naming import parse_canonical_document_id
from micyte.core.mpi import DONE, Call, Target
from micyte.core.mss import content_addressed
from micyte.domains import system_tree
from micyte.domains.system_tree import seats
from micyte.domains.system_tree.rows import SEATS_DOCUMENT
from micyte.engine import Engine, provision
from micyte.engine.calls import Sender

TENANT = system_tree.TENANT
TREE = baseline.LCL_DOCUMENT
HOME = provision.UNREGISTERED_MSN


#: What this file's tests claim in the process's field registry, undone when it is done.
_CLAIMS = contextlib.ExitStack()


def setUpModule() -> None:
    """What a test tells the field registry is told to the process: a store made here says
    which numbering each of its sandboxes speaks. It is kept to this file's tests."""
    from micyte.core.datum_ops import field_registry

    _CLAIMS.enter_context(field_registry.instance_namespaces_isolated())


def tearDownModule() -> None:
    _CLAIMS.close()


class _Store(unittest.TestCase):
    def setUp(self) -> None:
        env = mock.patch.dict(os.environ, {IDENTITY_POLICY_TOKEN: "mss_binary_v4"})
        env.start()
        self.addCleanup(env.stop)
        tmp = tempfile.TemporaryDirectory(prefix="micyte_init_")
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.db = self.dir / "home.sqlite3"

    def _made(self) -> provision.Made:
        return provision.init_store(self.db, title="Home", draft_base=True, now=1000)

    def _tree(self):
        return system_tree.load(Engine.open(self.db).store, msl.load_base()).tree

    def _anchor(self, sandbox: str):
        store = Engine.open(self.db).store
        return store.read_authoritative_document(
            tenant_id=TENANT, document_id=store.anchor_document_id(tenant_id=TENANT, sandbox=sandbox))

    def _structure(self, sandbox: str, name: str) -> str:
        return {s.name: s.bitstream for s in discover_samras_structures(self._anchor(sandbox))}[name]

    def _local_domain(self, sandbox: str):
        """The sandbox's tree document, or ``None`` when it holds none."""
        store = Engine.open(self.db).store
        document_id = store.document_id_for(tenant_id=TENANT, sandbox=sandbox, name=TREE)
        return store.read_authoritative_document(
            tenant_id=TENANT, document_id=document_id) if document_id else None

    def assertBornWithItsTree(self, sandbox: str) -> None:
        tree = self._local_domain(sandbox)
        self.assertIsNotNone(tree, f"{sandbox} holds no local domain")
        log = ld.read_log(tree)
        self.assertTrue(log.canonical, "the tree is in the shape every tool reads")
        nodes = baseline.seeded_node_set(tree.rows)
        self.assertGreater(len(nodes), 20)
        # the anchor denotes exactly the nodes the tree holds ...
        self.assertEqual(self._structure(sandbox, "lcl"), build_magnitude_bitstream(nodes))
        # ... and is still an anchor made from the base, which is what claims its numbering
        base = msl.load_base()
        self.assertTrue(msl.made_from(base, self._anchor(sandbox)))
        # written in the base's numbering: a node's id and its title, where the base keeps them
        cited = {cell for row in tree.rows for cell in row.raw[0]
                 if isinstance(cell, str) and cell.startswith(msl.MARKER_PREFIX)}
        own = {base.marker("lcl_id"), base.marker("title")}
        if sandbox == system_tree.CORE_SANDBOX:
            # The instance's tree: beneath its sandboxes branch a node also says the name
            # it is stored under or the hash it fixes, and when it was retired.
            self.assertEqual(log.sandbox_root, "1-4")
            self.assertLessEqual(own | {base.marker("name"), base.marker("source_hash")}, cited)
            self.assertLessEqual(cited, own | {base.marker(field) for field in
                                               ("name", "source_hash", "instant")})
        else:
            self.assertEqual(log.sandbox_root, "", "only the system sandbox's tree holds sandboxes")
            self.assertEqual(cited, own)
        self.assertEqual(tree.document_metadata.get("archetype"), "local_domain_log")


class Init(_Store):
    def test_a_new_store_is_the_instance_its_own_tree_and_its_library(self) -> None:
        made = self._made()
        base = msl.load_base()
        self.assertEqual((made.msn_id, made.library, made.library_hash),
                         (provision.UNREGISTERED_MSN, (1, 4, 2, 1, 1), msl.version_hash(base)))
        tree = self._tree()
        # The two sandboxes, and the one document that has an address at birth: the base,
        # which a party cites. An anchor and a tree are listed by their own sandbox.
        self.assertEqual(
            [(n.path, n.name or n.hash) for n in tree.nodes],
            [((1,), ""), ((1, 4, 1), "system"),
             ((1, 4, 2), "library"), ((1, 4, 2, 1), "anchor"), ((1, 4, 2, 1, 1), made.library_hash)])
        self.assertEqual([(s.path, s.title) for s in tree.seats], [((1,), "Home")],
                         "the instance is the principal, and its title is its seat's")
        store = Engine.open(self.db).store
        self.assertEqual(set(store.sandbox_names(tenant_id=TENANT)), {"system", "library"})
        self.assertEqual(system_tree.keepers(store), (provision.UNREGISTERED_MSN,))

    def test_the_anchor_denotes_the_tree_and_the_library_denotes_none(self) -> None:
        self._made()
        nodes = baseline.seeded_node_set(self._local_domain("system").rows)
        self.assertLessEqual({"1-4", "1-4-1", "1-4-2", "1-4-2-1", "1-4-2-1-1"}, nodes)
        self.assertEqual(self._structure("system", "lcl"), build_magnitude_bitstream(nodes))
        empty = build_magnitude_bitstream(set())
        self.assertEqual({self._structure("library", name) for name in ("lcl", "msn")}, {empty})
        # One kind of tree: an anchor holds a structure for local domains and one for msns.
        self.assertEqual(sorted(s.name for s in discover_samras_structures(self._anchor("system"))),
                         ["lcl", "msn"])

    def test_the_library_is_filed_under_the_hash_a_party_cites(self) -> None:
        made = self._made()
        store = Engine.open(self.db).store
        held = store.anchor_document_id(tenant_id=TENANT, sandbox="library")
        self.assertEqual(held.rsplit(".", 1)[1], made.library_hash.split(":")[1])

    def test_the_instances_own_sandbox_is_born_with_its_tree_and_the_library_with_none(self) -> None:
        self._made()
        self.assertBornWithItsTree("system")
        # The library's anchor IS the base, under the base's hash (the test above). A tree
        # would need that anchor recompiled to denote it: another document, another hash.
        self.assertIsNone(self._local_domain("library"))
        store = Engine.open(self.db).store
        self.assertEqual(
            sorted(store.document_id_for(tenant_id=TENANT, sandbox="system", name=name) != ""
                   for name in ("anchor", SEATS_DOCUMENT, TREE)), [True, True, True])

    def test_the_anchor_follows_the_tree_as_the_instance_mints_and_retires(self) -> None:
        """The instance's tree is its sandbox's local domain, so one structure of one anchor
        denotes it all: what a person arranged and what the instance minted."""
        self._made()
        store = Engine.open(self.db).store

        def denoted() -> str:
            nodes = baseline.seeded_node_set(self._local_domain("system").rows)
            self.assertEqual(self._structure("system", "lcl"), build_magnitude_bitstream(nodes))
            return self._structure("system", "lcl")

        before = denoted()
        provision.enrol(store, sandbox="climate", title="Thermostat", manager=True, now=2000)
        self.assertNotEqual(denoted(), before, "a new sandbox is a new node of the tree")
        self.assertBornWithItsTree("system")
        # The same through the call door, which also rewrites that tree: a module is
        # seated, then retired by a call.
        module = provision.enrol(store, sandbox="climate", title="Hall", now=3000)
        nodes = denoted()
        said = Engine.open(self.db).call(
            Call("delete", Target(module.node)), sender=Sender((1,)),
            grants=lambda held, who: seats.default_grants(held.tree, who, msn_id=held.msn_id),
            now=4000)
        self.assertEqual(said.status, DONE)
        self.assertEqual(self._tree().node(module.node).retired, 4000)
        self.assertEqual(denoted(), nodes,
                         "a retired node keeps its place: the structure is as it was")
        self.assertBornWithItsTree("system")

    def test_a_retired_nodes_row_moves_one_family_up_and_keeps_its_node(self) -> None:
        """The address of a row is its arity. A retirement is one pair more, so the row is
        written again one family higher; the node it defines, and every other row, stay."""
        self._made()
        store = Engine.open(self.db).store
        module = provision.enrol(store, sandbox="climate", title="Hall", now=3000)

        def rows() -> dict[str, tuple[str, int]]:
            return {str(row.raw[0][2]): (str(row.datum_address).rsplit("-", 1)[0],
                                         (len(row.raw[0]) - 1) // 2)
                    for row in self._local_domain("system").rows}

        before = rows()
        self.assertEqual(before["1-4-3-1"], ("4-4", 4))
        said = Engine.open(self.db).call(
            Call("delete", Target(module.node)), sender=Sender((1,)),
            grants=lambda held, who: seats.default_grants(held.tree, who, msn_id=held.msn_id),
            now=4000)
        self.assertEqual(said.status, DONE)
        after = rows()
        self.assertEqual(after.pop("1-4-3-1"), ("4-5", 5))
        before.pop("1-4-3-1")
        self.assertEqual(after, before)
        # ...and the ordinal is not handed out again.
        again = provision.enrol(store, sandbox="climate", title="Hall", name="hall_two", now=5000)
        self.assertEqual(again.node, (1, 4, 3, 2))

    def test_a_store_as_it_is_made_is_claimed_whole(self) -> None:
        self._made()
        with fr.instance_namespaces_isolated():
            claimed = provision.claim_numbering(Engine.open(self.db).store)
        self.assertEqual(claimed, ((HOME, "library"), (HOME, "system")))

    def test_the_store_is_its_keepers_alone(self) -> None:
        self._made()
        self.assertEqual(stat.S_IMODE(self.db.stat().st_mode), 0o600)

    def test_a_store_that_is_there_is_never_opened(self) -> None:
        self._made()
        before = self.db.read_bytes()
        with self.assertRaises(provision.ProvisionError):
            self._made()
        self.assertEqual(self.db.read_bytes(), before)

    def test_a_draft_base_makes_a_store_only_when_told_to(self) -> None:
        self.assertTrue(msl.load_base().draft, "this test goes when the base is published")
        with self.assertRaises(provision.ProvisionError) as refused:
            provision.init_store(self.db, title="Home")
        self.assertIn("draft", str(refused.exception))
        self.assertFalse(self.db.exists())

    def test_a_process_keyed_another_way_is_refused_before_anything_is_written(self) -> None:
        os.environ.pop(IDENTITY_POLICY_TOKEN)
        with self.assertRaises(provision.ProvisionError) as refused:
            self._made()
        self.assertIn(IDENTITY_POLICY_TOKEN, str(refused.exception))
        self.assertEqual(list(self.dir.iterdir()), [])

    def test_a_write_that_fails_leaves_no_file(self) -> None:
        from micyte.adapters.sql.datum_store import SqliteSystemDatumStoreAdapter as Adapter

        with mock.patch.object(Adapter, "replace_documents_efficient",
                               side_effect=RuntimeError("disk")), self.assertRaises(RuntimeError):
            self._made()
        self.assertEqual(list(self.dir.iterdir()), [])

    def test_the_store_and_its_tree_are_one_write(self) -> None:
        from micyte.adapters.sql.datum_store import SqliteSystemDatumStoreAdapter as Adapter

        with mock.patch.object(Adapter, "replace_documents_efficient", autospec=True,
                               side_effect=Adapter.replace_documents_efficient) as door, \
                mock.patch.object(Adapter, "create_document_rows", autospec=True) as other:
            self._made()
        self.assertEqual((door.call_count, other.call_count), (1, 0))
        written = [(prior, parse_canonical_document_id(document.document_id))
                   for prior, document in door.call_args.kwargs["replacements"]]
        self.assertEqual([(prior, parsed.sandbox, parsed.name) for prior, parsed in written],
                         [(None, "system", "anchor"), (None, "system", SEATS_DOCUMENT),
                          (None, "system", TREE), (None, "library", "anchor")])

    def test_every_document_is_filed_under_what_it_holds(self) -> None:
        """An anchor is recompiled twice on its way into a new store (for its sandbox's tree,
        and in the instance's sandbox for the nodes minted beneath its sandboxes branch),
        and it is filed under the id its final rows give."""
        self._made()
        store = Engine.open(self.db).store
        provision.enrol(store, sandbox="climate", title="Thermostat", manager=True, now=2000)
        provision.enrol(store, sandbox="climate", title="Hall", now=2000)
        held = [d for sandbox in store.sandbox_names(tenant_id=TENANT)
                for d in store.read_documents_by_sandbox(tenant_id=TENANT, sandbox=sandbox)]
        self.assertEqual(len(held), 7)
        for document in held:
            self.assertEqual(content_addressed(document).document_id, document.document_id)
        # The control: the check tells a document from one with a row fewer.
        tree = self._local_domain("climate")
        self.assertNotEqual(
            content_addressed(dataclasses.replace(tree, rows=tree.rows[:-1])).document_id,
            tree.document_id)

    def test_a_tree_is_written_in_the_bases_numbering_whatever_the_sandbox_is_called(self) -> None:
        """``system`` is also the name of an older numbering, and the registry answers by
        NAME for a pair nobody has claimed (and has no answer at all for most names). Nothing
        is claimed while a store is being made, so a tree seeded by asking the registry would
        be written in another numbering there, or refused, and written in the right one in
        any process that had opened such a store before."""
        made_in = {}
        for claimed_first in (False, True):
            path = self.dir / f"claimed_{claimed_first}.sqlite3"
            with fr.instance_namespaces_isolated():
                # What a new process knows: no claim at all.
                for pair in list(fr.registered_instance_namespaces()):
                    if pair[0] == HOME:
                        fr._REGISTERED_INSTANCE_NAMESPACES.pop(pair)
                fr._claims_changed()
                if claimed_first:
                    for sandbox in ("system", "library", "farm"):
                        fr.register_instance_namespace(HOME, sandbox, fr.MSL)
                else:
                    # The control: unclaimed, the name decides, and decides wrongly.
                    self.assertEqual(fr.namespace_for_sandbox("system", msn_id=HOME), fr.SYSTEM)
                    self.assertNotEqual(ld.domain_markers(fr.SYSTEM), ld.domain_markers(fr.MSL))
                    with self.assertRaises(KeyError):
                        fr.namespace_for_sandbox("farm", msn_id=HOME)
                provision.init_store(path, title="Home", draft_base=True, now=1000)
                store = Engine.open(path).store
                provision.enrol(store, sandbox="farm", title="Greenhouse", manager=True, now=1000)
                made_in[claimed_first] = {
                    str(d.document_id): [row.raw for row in d.rows]
                    for sandbox in store.sandbox_names(tenant_id=TENANT)
                    for d in store.read_documents_by_sandbox(tenant_id=TENANT, sandbox=sandbox)}
                self.assertEqual(fr.namespace_for_sandbox("farm", msn_id=HOME), fr.MSL,
                                 "and what was made is claimed")
        self.assertEqual(len(made_in[False]), 6)
        self.assertEqual(made_in[False], made_in[True])
        self.db = self.dir / "claimed_False.sqlite3"
        for sandbox in ("system", "farm"):
            self.assertBornWithItsTree(sandbox)


class Enrol(_Store):
    def setUp(self) -> None:
        super().setUp()
        self._made()
        self.store = Engine.open(self.db).store

    def test_a_module_is_given_a_document_of_its_own_in_a_sandbox_made_for_it(self) -> None:
        seat = provision.enrol(self.store, sandbox="climate", title="Hall thermometer", now=2000)
        self.assertEqual((seat.node, seat.rank, seat.document, seat.minted_sandbox),
                         ((1, 4, 3, 1), "module", "hall_thermometer", True))
        tree = self._tree()
        self.assertEqual([(n.path, n.name, n.title) for n in tree.children((1, 4, 3))],
                         [((1, 4, 3, 1), "hall_thermometer", "Hall thermometer")],
                         "its document is the sandbox's first source: an anchor and a tree are "
                         "given an address when something outside the sandbox names them")
        self.assertEqual((tree.node((1, 4, 3)).name, tree.node((1, 4, 3)).title),
                         ("climate", "Climate"))
        self.assertBornWithItsTree("climate")
        self.assertEqual(tree.seat((1, 4, 3, 1)).seated, 2000)
        self.assertEqual(tree.seat((1, 4, 3, 1)).title, "Hall thermometer")
        self.assertIsNone(tree.seat((1, 4, 3, 1)).cite, "the party states its own profile")
        document_id = self.store.document_id_for(
            tenant_id=TENANT, sandbox="climate", name="hall_thermometer")
        self.assertEqual(self.store.count_document_rows(tenant_id=TENANT, document_id=document_id), 0)
        self.assertEqual(self._structure("system", "lcl"), build_magnitude_bitstream(
            baseline.seeded_node_set(self._local_domain("system").rows)))

    def test_a_manager_is_seated_at_the_sandbox_and_a_second_is_refused(self) -> None:
        first = provision.enrol(self.store, sandbox="climate", title="Thermostat", manager=True)
        self.assertEqual((first.node, first.rank, first.document), ((1, 4, 3), "manager", ""))
        tree = self._tree()
        self.assertEqual((tree.seat((1, 4, 3)).title, tree.node((1, 4, 3)).title),
                         ("Thermostat", "Climate"),
                         "the party is called by its seat; the node is titled by what it names")
        self.assertEqual(tree.children((1, 4, 3)), (), "a manager is given no document")
        module = provision.enrol(self.store, sandbox="climate", title="Hall")
        self.assertEqual((module.node, module.minted_sandbox), ((1, 4, 3, 1), False))
        with self.assertRaises(provision.ProvisionError):
            provision.enrol(self.store, sandbox="climate", title="Another", manager=True)

    def test_a_partys_title_is_its_own_words_and_its_node_is_titled_by_its_document(self) -> None:
        """A node's title is a label of a tree (64 ASCII characters). A party's is what a
        frame can carry, so it is kept on the seat."""
        title = "Küche, Thermometer № 2 — " + "sehr lang " * 12
        seat = provision.enrol(self.store, sandbox="climate", title=title, name="kitchen", now=2000)
        tree = self._tree()
        self.assertEqual(tree.seat(seat.node).title, title)
        self.assertEqual(tree.node(seat.node).title, "Kitchen")
        (party,) = (p for p in provision.parties(self.store) if p.node == seat.node)
        self.assertEqual(party.title, title)

    def test_what_is_refused_writes_nothing(self) -> None:
        provision.enrol(self.store, sandbox="climate", title="Hall")
        before = self._tree()
        for refused in (dict(sandbox="system", title="x"), dict(sandbox="library", title="x"),
                        dict(sandbox="climate", title="Hall"), dict(sandbox="Not a name", title="x"),
                        dict(sandbox="climate", title="x", name="anchor"),
                        dict(sandbox="climate", title="!!!")):
            with self.assertRaises(provision.ProvisionError, msg=refused):
                provision.enrol(self.store, **refused)
        self.assertEqual(self._tree(), before)

    def test_a_party_is_not_given_a_name_the_sandbox_or_a_library_keeps(self) -> None:
        """Four document names are a sandbox's own (its anchor and its tree, under either
        spelling of each): the door answers a read of them and nothing else, so a party's
        document under one could never be written by its own party. Two sandbox names are
        read as a library by name: a party's sandbox under one would dress the next tree
        made from whatever that party wrote."""
        provision.enrol(self.store, sandbox="climate", title="Hall")
        before, held = self._tree(), sorted(self.store.sandbox_names(tenant_id=TENANT))
        for name in ("anchor", "anthology", "lcl_domain", "lcl"):
            for sandbox in ("climate", "garden"):
                with self.assertRaises(provision.ProvisionError, msg=(sandbox, name)) as refused:
                    provision.enrol(self.store, sandbox=sandbox, title="x", name=name)
                self.assertIn("keeps for itself", str(refused.exception))
        for sandbox in ("glyph", "archetype"):
            for manager in (True, False):
                with self.assertRaises(provision.ProvisionError, msg=sandbox) as refused:
                    provision.enrol(self.store, sandbox=sandbox, title="x", manager=manager)
                self.assertIn("a library is read by", str(refused.exception))
        self.assertEqual(self._tree(), before)
        self.assertEqual(sorted(self.store.sandbox_names(tenant_id=TENANT)), held)
        # A title that only happens to spell one is given a name of its own by saying so.
        seat = provision.enrol(self.store, sandbox="climate", title="Anchor", name="anchor_winch")
        self.assertEqual(seat.document, "anchor_winch")

    def test_a_sandbox_the_instances_tree_does_not_number_is_not_enrolled_into(self) -> None:
        stray = provision.anchor_document(provision.UNREGISTERED_MSN, "garden", msl.load_base())
        self.store.replace_documents_efficient(tenant_id=TENANT, replacements=[(None, stray)])
        with self.assertRaises(provision.ProvisionError) as refused:
            provision.enrol(self.store, sandbox="garden", title="Rain gauge")
        self.assertIn("does not number", str(refused.exception))

    def test_a_seat_is_one_write_or_none(self) -> None:
        from micyte.adapters.sql.datum_store import SqliteSystemDatumStoreAdapter as Adapter

        before = self._tree()
        with mock.patch.object(Adapter, "replace_documents_efficient",
                               side_effect=RuntimeError("disk")) as door, \
                self.assertRaises(RuntimeError):
            provision.enrol(self.store, sandbox="climate", title="Hall")
        self.assertEqual(door.call_count, 1, "the tree, its anchor, the seats and the new documents, at once")
        self.assertEqual(self._tree(), before)
        self.assertNotIn("climate", self.store.sandbox_names(tenant_id=TENANT))


if __name__ == "__main__":
    unittest.main()
