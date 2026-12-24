"""An instance mints beneath its sandboxes branch: allocated, never reused, retired and
never removed.

``docs/standards/mpi/system-tree.md`` §4 to §8, held on the model
(``micyte.domains.system_tree``: the tree, a mint, a retirement, a seat, a profile) and on
the one writer of its rows (``micyte.engine.local_domain.system_tree``). The rule the others
rest on is the second: an ordinal handed out again re-points everything that named what
used to be there, so a retired node keeps its row and its ordinal.
"""

from __future__ import annotations

import contextlib
import dataclasses
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from micyte.core import msl
from micyte.core.datum_ops import field_registry as fr
from micyte.core.datum_ops import local_domain as ld
from micyte.core.datum_semantics.engine import IDENTITY_POLICY_TOKEN
from micyte.core.document_naming import parse_canonical_document_id
from micyte.core.instance_baseline import LCL_DOCUMENT
from micyte.core.mpi import Cite, check_of
from micyte.domains import system_tree
from micyte.domains.system_tree import minting, resolve, rows, seats
from micyte.domains.system_tree import tree as trees
from micyte.domains.system_tree.tree import Node, Seat, SystemTreeError, Tree
from micyte.engine import Engine, provision
from micyte.engine.local_domain import system_tree as tree_writes

BASE = msl.load_base()
HASH = "sha256:" + "ab" * 32

LIBRARY, ITS_BASE, VERSION = (1, 4, 2), (1, 4, 2, 1), (1, 4, 2, 1, 1)
CLIMATE, HALL = (1, 4, 3), (1, 4, 3, 1)

#: What this file's tests claim in the process's field registry, undone when it is done.
_CLAIMS = contextlib.ExitStack()


def setUpModule() -> None:
    """A store made here says which numbering each of its sandboxes speaks, and that is
    told to the process. It is kept to this file's tests."""
    _CLAIMS.enter_context(fr.instance_namespaces_isolated())


def tearDownModule() -> None:
    _CLAIMS.close()


def _home() -> Tree:
    tree = minting.new_tree(title="Home", at=100)
    tree, _system = minting.mint(tree, (1,), title="System", name="system")
    tree, library = minting.mint(tree, (1,), title="Library", name="library")
    tree, source = minting.mint(tree, library.path, title="MSL base", name="anchor")
    tree, _ = minting.mint(tree, source.path, title="base 0", hash=HASH)
    tree, climate = minting.mint(tree, (1,), title="Climate", name="climate")
    tree, _ = minting.mint(tree, climate.path, title="Hall thermometer", name="hall")
    return tree


class Minting(unittest.TestCase):
    def test_a_sandbox_is_minted_beneath_the_branch_and_never_beside_it(self) -> None:
        tree = _home()
        self.assertEqual([n.path for n in tree.children((1,))], [(1, 4, 1), LIBRARY, CLIMATE])
        self.assertEqual([n.path for n in tree.nodes],
                         [(1,), (1, 4, 1), LIBRARY, ITS_BASE, VERSION, CLIMATE, HALL])
        self.assertIsNone(tree.node((1, 4)), "the branch is a place, and names nothing")

    def test_a_child_takes_one_past_the_highest_ordinal_ever_used(self) -> None:
        _tree, made = minting.mint(_home(), CLIMATE, title="Porch", name="porch")
        self.assertEqual(made.path, (*CLIMATE, 2))

    def test_a_retired_ordinal_is_never_handed_out_again(self) -> None:
        tree, porch = minting.mint(_home(), CLIMATE, title="Porch", name="porch")
        tree = minting.retire(tree, porch.path, at=500)
        self.assertEqual(tree.node(porch.path).retired, 500)
        self.assertFalse(tree.live(porch.path))
        self.assertEqual(minting.next_ordinal(tree, CLIMATE), 3)
        tree, again = minting.mint(tree, CLIMATE, title="Porch", name="porch")
        self.assertEqual(again.path, (*CLIMATE, 3), "the name is free again; the ordinal is not")
        self.assertEqual(resolve.named(tree, CLIMATE, "porch").path, (*CLIMATE, 3))
        # The last sandbox retired, the next one still comes after it.
        tree = minting.retire(tree, CLIMATE, at=600)
        tree, garden = minting.mint(tree, (1,), title="Garden", name="garden")
        self.assertEqual(garden.path, (1, 4, 4))

    def test_nothing_is_minted_under_what_is_retired_absent_a_version_or_off_the_branch(self) -> None:
        tree = minting.retire(_home(), CLIMATE, at=5)
        for parent in (CLIMATE, HALL, (1, 4, 9), VERSION, (), (1, 4), (1, 3), (1, 1, 2)):
            with self.subTest(parent=parent), self.assertRaises((SystemTreeError, ValueError)):
                minting.mint(tree, parent, title="x", name="x")

    def test_an_instance_does_not_retire_itself_and_retiring_twice_is_once(self) -> None:
        tree = _home()
        with self.assertRaises(SystemTreeError):
            minting.retire(tree, (1,), at=5)
        with self.assertRaises(SystemTreeError):
            minting.retire(tree, (1, 4, 9), at=5)
        once = minting.retire(tree, HALL, at=5)
        self.assertIs(minting.retire(once, HALL, at=9), once)

    def test_two_live_siblings_do_not_share_a_name(self) -> None:
        with self.assertRaises(SystemTreeError):
            minting.mint(_home(), (1,), title="Again", name="climate")
        with self.assertRaises(SystemTreeError):
            minting.mint(_home(), CLIMATE, title="Again", name="hall")


class Seats(unittest.TestCase):
    def test_a_seat_is_at_a_live_node_once_and_never_at_a_version(self) -> None:
        tree = minting.seat(_home(), HALL, at=200, title="Hall")
        self.assertEqual(tree.seat(HALL), Seat(HALL, 200, "Hall"))
        for where in (HALL, VERSION, (1, 4, 9), (1, 4)):
            with self.subTest(where=where), self.assertRaises((SystemTreeError, ValueError)):
                minting.seat(tree, where, at=201)
        with self.assertRaises(SystemTreeError):
            minting.seat(minting.retire(tree, CLIMATE, at=5), CLIMATE, at=6)

    def test_a_profile_is_the_seats_and_the_node_is_written_once(self) -> None:
        """A party's title is its own words. Written to the node, the instance's tree would
        change whenever a party said something about itself, and a module could retitle a
        node of a tree it may only be seated in."""
        tree = minting.seat(_home(), HALL, at=200, title="Hall thermometer")
        cite = Cite((), VERSION, check_of(HASH))
        tree = minting.state_profile(tree, HALL, cite=cite, type=0, title="Thermometer")
        tree = minting.state_profile(tree, HALL, cite=cite, type=2, title="Hall")
        seat = tree.seat(HALL)
        self.assertEqual((seat.cite, seat.type, seat.title, seat.seated), (cite, 2, "Hall", 200))
        self.assertEqual(tree.nodes, _home().nodes, "no node moved, and none was retitled")
        with self.assertRaises(SystemTreeError):
            minting.state_profile(tree, CLIMATE, cite=cite, type=0, title="unseated")

    def test_what_a_seat_may_do_by_default_is_its_rank(self) -> None:
        tree = minting.seat(minting.seat(_home(), CLIMATE, at=1), HALL, at=2)
        (principal,) = seats.default_grants(tree, (1,), msn_id="0-0")
        self.assertEqual((principal.actor_id, principal.sandbox_ids), ("operator:0-0", {"*"}))
        (manager,) = seats.default_grants(tree, CLIMATE, msn_id="0-0")
        self.assertEqual((manager.actor_id, manager.tool_ids, manager.sandbox_ids,
                          manager.document_kinds), ("seat:1-4-3", {"mpi"}, {"climate"}, {"*"}))
        (module,) = seats.default_grants(tree, HALL, msn_id="0-0")
        self.assertEqual((module.sandbox_ids, module.document_kinds),
                         ({"climate"}, {"source:1-4-3-1", "profile:1-4-3-1"}))
        self.assertEqual(seats.default_grants(tree, LIBRARY, msn_id="0-0"), (), "not seated")
        retired = minting.retire(tree, CLIMATE, at=9)
        self.assertEqual(seats.default_grants(retired, HALL, msn_id="0-0"), (),
                         "a seat under a retired node is granted nothing")

    def test_below_is_strict(self) -> None:
        self.assertTrue(seats.below(CLIMATE, HALL))
        self.assertTrue(seats.below((1,), CLIMATE))
        for above, under in ((CLIMATE, CLIMATE), (HALL, CLIMATE), (CLIMATE, (1, 4, 4, 1))):
            self.assertFalse(seats.below(above, under), (above, under))


class Resolving(unittest.TestCase):
    def test_what_a_path_names_is_read_from_its_branch_and_its_depth(self) -> None:
        tree = _home()
        got = [(r.kind, r.sandbox, r.document, r.hash)
               for r in (resolve.resolve(tree, p) for p in ((1,), CLIMATE, HALL, VERSION))]
        self.assertEqual(got, [("instance", "", "", ""), ("sandbox", "climate", "", ""),
                               ("source", "climate", "hall", ""),
                               ("version", "library", "anchor", HASH)])
        self.assertIsNone(resolve.resolve(tree, (1, 4, 7)))

    def test_a_cite_is_held_only_for_a_live_version_whose_hash_begins_with_the_check(self) -> None:
        tree = _home()
        good = Cite((), VERSION, check_of(HASH))
        self.assertTrue(resolve.holds(tree, good))
        self.assertTrue(resolve.holds(tree, Cite((3, 2), VERSION, good.check), own=(3, 2)))
        self.assertFalse(resolve.holds(tree, Cite((3, 2), VERSION, good.check)),
                         "another instance's library is not this one's")
        self.assertFalse(resolve.holds(tree, Cite((), VERSION, good.check ^ 1)))
        self.assertFalse(resolve.holds(tree, Cite((), (*ITS_BASE, 2), good.check)))
        self.assertFalse(resolve.holds(minting.retire(tree, LIBRARY, at=3), good))


class ATreeThatIsNotOne(unittest.TestCase):
    def test_each_way_of_being_broken_is_refused(self) -> None:
        for broken in (
            Tree((Node(CLIMATE, name="x"),)),                                    # no root
            Tree((Node((1,)), Node(HALL, name="x"))),                            # no parent
            Tree((Node((1,)), Node(CLIMATE, name="a"), Node(CLIMATE, name="b"))),  # twice
            Tree((Node((1,)), Node(CLIMATE))),                                   # names nothing
            Tree((Node((1,)), Node(CLIMATE, name="a", hash=HASH))),              # a hash, not a version
            Tree((Node((1,)), Node((1, 3), name="a"))),                          # off the branch
            Tree((Node((1,)), Node((1, 4), name="a"))),                          # the branch itself
            Tree((Node((1,), retired=5),)),                                      # the instance retired
            Tree((Node((1,)),), (Seat((1, 4, 4), 1),)),                          # a seat at no node
            Tree((Node((1,)),), (Seat((1,), 1), Seat((1,), 2))),                 # seated twice
        ):
            with self.subTest(tree=broken), self.assertRaises(SystemTreeError):
                trees.check_tree(broken)
        # The control: the tree these are broken from is one.
        whole = _home()
        self.assertIs(trees.check_tree(whole), whole)


class TheRows(unittest.TestCase):
    """The tree as a store holds it: nodes as rows of the system sandbox's local domain,
    seats as rows of the document beside it."""

    def setUp(self) -> None:
        env = mock.patch.dict(os.environ, {IDENTITY_POLICY_TOKEN: "mss_binary_v4"})
        env.start()
        self.addCleanup(env.stop)
        tmp = tempfile.TemporaryDirectory(prefix="micyte_system_tree_")
        self.addCleanup(tmp.cleanup)
        made = provision.init_store(Path(tmp.name) / "home.sqlite3", title="Home",
                                    draft_base=True, now=1000)
        self.store = Engine.open(made.path).store
        provision.enrol(self.store, sandbox="climate", title="Thermostat", manager=True, now=1001)
        provision.enrol(self.store, sandbox="climate", title="Hall thermometer", now=1002)
        self.held = system_tree.load(self.store, BASE)

    def written(self, after: Tree, rows_held=None):
        return tree_writes.written(
            self.held.domain.rows if rows_held is None else rows_held,
            self.held.tree.nodes, after.nodes, self.held.markers)

    def reread(self, lcl_rows) -> tuple[Node, ...]:
        return rows.read_nodes(dataclasses.replace(self.held.domain, rows=tuple(lcl_rows)),
                               self.held.markers)

    def test_what_is_written_is_what_is_read(self) -> None:
        tree, porch = minting.mint(self.held.tree, CLIMATE, title="Porch", name="porch")
        tree, cut = minting.mint(tree, porch.path, title="first cut", hash=HASH)
        tree = minting.retire(tree, HALL, at=77)
        lcl_rows, node_set = self.written(tree)
        self.assertEqual(self.reread(lcl_rows), tuple(sorted(tree.nodes, key=lambda n: n.path)))
        self.assertLessEqual({"1-4", "1-4-3", "1-4-3-1", "1-4-3-2", "1-4-3-2-1"}, node_set)
        self.assertEqual(cut.path, (*CLIMATE, 2, 1))
        # ...and it is an ordinary local domain still: read as one, canonical, with the branch.
        log = ld.read_log(dataclasses.replace(self.held.domain, rows=tuple(lcl_rows)))
        self.assertEqual((log.canonical, log.sandbox_root), (True, "1-4"))
        self.assertEqual(log.label_of("1-4-3-2"), "Porch")

    def test_a_retired_node_keeps_its_row_so_its_ordinal_is_never_free(self) -> None:
        retired = minting.retire(self.held.tree, HALL, at=77)
        lcl_rows, node_set = self.written(retired)
        self.assertIn("1-4-3-1", node_set)
        again = dataclasses.replace(self.held, domain=dataclasses.replace(
            self.held.domain, rows=tuple(lcl_rows)))
        tree = rows.read(again.domain, self.held.seated.rows, self.held.markers)
        self.assertEqual(tree.node(HALL).retired, 77)
        tree, porch = minting.mint(tree, CLIMATE, title="Porch", name="hall_thermometer")
        self.assertEqual(porch.path, (*CLIMATE, 2), "the name is free again; the ordinal is not")
        # The writer holds the same rule by itself: a new node at an ordinal already used
        # is refused, whatever tree it is handed.
        forged = Tree((*(n for n in retired.nodes if n.path != HALL),
                       Node(HALL, title="Porch", name="porch")), retired.seats)
        with self.assertRaises(SystemTreeError) as refused:
            tree_writes.written(lcl_rows, tuple(n for n in retired.nodes if n.path != HALL),
                                forged.nodes, self.held.markers)
        self.assertIn("never one used before", str(refused.exception))

    def test_nothing_else_is_done_to_a_node(self) -> None:
        tree = self.held.tree

        def changed(path, **how) -> Tree:
            return Tree(tuple(dataclasses.replace(n, **how) if n.path == path else n
                              for n in tree.nodes), tree.seats)

        gone = Tree(tuple(n for n in tree.nodes if n.path != HALL), tree.seats)
        skipped = Tree((*tree.nodes, Node((*CLIMATE, 7), title="Far", name="far")), tree.seats)
        for after, said in ((gone, "retired, never removed"),
                            (changed(CLIMATE, name="elsewhere"),
                             "stored under the name it was made with"),
                            (changed(VERSION, hash="sha256:" + "cd" * 32),
                             "fixes the hash it was minted with"),
                            (changed(HALL, title=" Hall "), "no space around it"),
                            (changed(HALL, title="x" * 65), "at most"),
                            (skipped, "not the next node under 1-4-3")):
            with self.subTest(said=said), self.assertRaises(SystemTreeError) as refused:
                self.written(after)
            self.assertIn(said, str(refused.exception))
        # A retirement is for good, and a retired node is not touched again.
        was = minting.retire(tree, HALL, at=77)
        lcl_rows, _ = self.written(was)
        for after, said in ((tree, "retired for good"),
                            (Tree(tuple(dataclasses.replace(n, title="Renamed")
                                        if n.path == HALL else n for n in was.nodes),
                                  was.seats), "retired for good"),
                            (Tree(tuple(dataclasses.replace(n, name="elsewhere")
                                        if n.path == HALL else n for n in was.nodes),
                                  was.seats), "retired for good")):
            with self.subTest(after_retiring=said), self.assertRaises(SystemTreeError) as refused:
                tree_writes.written(lcl_rows, was.nodes, after.nodes, self.held.markers)
            self.assertIn(said, str(refused.exception))
        # The control: the tree as it is writes nothing new.
        same, _ = self.written(tree)
        self.assertEqual([r.raw for r in same], [r.raw for r in self.held.domain.rows])

    def test_a_title_follows_and_a_re_keyed_source_keeps_its_node(self) -> None:
        """A title is a label, so it is rewritten where it stands; a source the instance
        re-keyed says the new name from the same row. Neither moves an address, mints a
        node or changes what the anchor denotes."""
        tree = self.held.tree
        before = {definition[0]: row.datum_address
                  for row in self.held.domain.rows
                  if (definition := rows.definition(row)) is not None}
        renamed = minting.rebind(minting.retitle(tree, HALL, title="Porch thermometer"),
                                 HALL, name="porch_thermometer")
        renamed = minting.retitle(renamed, CLIMATE, title="Greenhouse")
        lcl_rows, node_set = self.written(renamed)
        self.assertEqual(node_set, set(before), "no node came or went")
        after = {definition[0]: row.datum_address
                 for row in lcl_rows if (definition := rows.definition(row)) is not None}
        self.assertEqual(after, before, "every row is at the address it had")
        read = rows.read(dataclasses.replace(self.held.domain, rows=tuple(lcl_rows)),
                         self.held.seated.rows, self.held.markers)
        self.assertEqual(read, renamed)
        self.assertEqual((read.node(HALL).title, read.node(HALL).name),
                         ("Porch thermometer", "porch_thermometer"))
        self.assertEqual((read.node(CLIMATE).title, read.node(CLIMATE).name),
                         ("Greenhouse", "climate"))
        # Every reader of a local domain reads the same title: the cell and the tail both.
        log = ld.read_log(dataclasses.replace(self.held.domain, rows=tuple(lcl_rows)))
        self.assertEqual((log.label_of("1-4-3"), log.label_of("1-4-3-1")),
                         ("Greenhouse", "Porch thermometer"))
        self.assertTrue(log.canonical)
        # The pure rules refuse what is not theirs to change.
        for change, said in (
                (lambda: minting.retitle(tree, trees.ROOT, title="Mine"), "is not retitled"),
                (lambda: minting.retitle(tree, VERSION, title="v9"), "is not retitled"),
                (lambda: minting.rebind(tree, CLIMATE, name="elsewhere"), "is not a source"),
                (lambda: minting.rebind(tree, HALL, name=""), "would name nothing"),
                (lambda: minting.retitle(minting.retire(tree, HALL, at=5), HALL, title="x"),
                 "keeps the title it had"),
                (lambda: minting.rebind(minting.retire(tree, HALL, at=5), HALL, name="x"),
                 "names what it named")):
            with self.subTest(said=said), self.assertRaises(SystemTreeError) as refused:
                change()
            self.assertIn(said, str(refused.exception))
        # Saying what is already so changes nothing.
        self.assertIs(minting.retitle(tree, HALL, title=tree.node(HALL).title), tree)
        self.assertIs(minting.rebind(tree, HALL, name=tree.node(HALL).name), tree)

    def test_the_branch_is_planted_once_at_the_fourth_place_and_nowhere_else(self) -> None:
        held = list(self.held.domain.rows)
        again, node_set = tree_writes.planted(held)
        self.assertEqual([r.raw for r in again], [r.raw for r in held], "planted once")
        self.assertIn("1-4", node_set)
        # A sandbox's own tree has no branch, and takes one only while its fourth place is free.
        garden = self.store.read_authoritative_document(
            tenant_id=system_tree.TENANT, document_id=self.store.document_id_for(
                tenant_id=system_tree.TENANT, sandbox="climate", name=LCL_DOCUMENT))
        self.assertEqual(rows.branch_of(garden), "")
        with self.assertRaises(SystemTreeError):
            rows.read_nodes(garden, self.held.markers)
        planted, _ = tree_writes.planted(garden.rows)
        self.assertEqual(rows.branch_of(dataclasses.replace(garden, rows=tuple(planted))), "1-4")
        from micyte.agro.doc_lib import LclBuilder

        builder = LclBuilder(list(garden.rows))
        builder.define("1-4", "shed")
        taken = [*garden.rows, *builder.overlay.values()]
        self.assertEqual(rows.branch_of(dataclasses.replace(garden, rows=tuple(taken))), "",
                         "a fourth branch of another name is its owner's, not the instance's")
        with self.assertRaises(SystemTreeError) as refused:
            tree_writes.planted(taken)
        self.assertIn("beside the first three", str(refused.exception))

    def test_seats_are_rows_of_their_own_document_and_read_back_whole(self) -> None:
        cite = Cite((3, 2), VERSION, 7)
        tree = minting.state_profile(self.held.tree, HALL, cite=cite, type=4, title="Hall")
        written = rows.seat_rows(tree.seats, self.held.markers)
        self.assertEqual(rows.read_seats(written, self.held.markers), tree.seats)
        self.assertEqual({str(r.datum_address).rsplit("-", 1)[0] for r in written},
                         {f"{rows.LAYER}-{rows.SEAT_GROUP}"})
        self.assertEqual([s.title for s in tree.seats], ["Home", "Thermostat", "Hall"])
        self.assertEqual([tree.node(s.path).title for s in tree.seats][1:],
                         ["Climate", "Hall thermometer"], "the nodes keep their own titles")
        # A profile changes the seats document and no row of the tree.
        replaced = tree_writes.replacements(self.held, tree)
        self.assertEqual([parse_canonical_document_id(str(new.document_id)).name
                          for _old, new in replaced], [rows.SEATS_DOCUMENT])


if __name__ == "__main__":
    unittest.main()
