"""An instance that already holds sandboxes begins keeping its own tree.

``docs/standards/mpi/system-tree.md`` §4: every instance keeps a tree of the sandboxes it
holds, in its core sandbox, and a store made by ``init`` keeps one from its first write. An
instance made before there was a tree to keep holds sandboxes and no tree. This is how it
begins, and what has to be true of it first:

* **its numbering can spell a tree's rows.** A core sandbox made before the base speaks an
  older numbering, and each of the three such numberings lacked two of the seven fields a
  tree is written with. Each now borrows them at the base's own address;
* **its anchor types them.** An older anchor numbers its own rows, so what a field rides on
  is found there by its label and added only where it is missing
  (``micyte.core.msl.grounded``);
* **one write, read back first.** The core sandbox's tree gains the sandboxes branch and a
  node for each sandbox, its anchor denotes them, and the instance is seated
  (``micyte.engine.provision.begin_keeping``). The verbs keep it from then on.

No instance's documents are read and no party's msn is named. The stores are ones this file
makes, and the older anchors are built here row by row, in the three shapes such anchors
come in.
"""

from __future__ import annotations

import contextlib
import dataclasses
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from micyte.agro.doc_lib import LclBuilder
from micyte.core import instance_baseline as baseline
from micyte.core import msl
from micyte.core.datum_documents import AuthoritativeDatumDocumentRow
from micyte.core.datum_ops import field_registry as fr
from micyte.core.datum_ops import local_domain as ld
from micyte.core.datum_ops.samras_deps import build_magnitude_bitstream
from micyte.core.datum_semantics.engine import IDENTITY_POLICY_TOKEN
from micyte.core.mss import content_addressed
from micyte.domains import system_tree
from micyte.domains.system_tree import rows as tree_rows
from micyte.domains.system_tree.tree import SystemTreeError
from micyte.engine import Engine, provision
from micyte.engine.documents import write as documents
from micyte.engine.local_domain import keeping
from micyte.engine.local_domain import provision as local_domain
from micyte.engine.local_domain import write as tree_verbs

BASE = msl.load_base()
TENANT = system_tree.TENANT
CORE = system_tree.CORE_SANDBOX
HOME = provision.UNREGISTERED_MSN
#: An instance made before there was a tree to keep. A fixture: no party holds it.
OLDER = "3-2-3-17-99-1-1-1-1-1"
TREE = baseline.LCL_DOCUMENT
OLDER_NUMBERINGS = (fr.REGISTRAR, fr.SYSTEM, fr.FARM)

#: What this file's tests claim in the process's field registry, undone when it is done.
_CLAIMS = contextlib.ExitStack()


def setUpModule() -> None:
    _CLAIMS.enter_context(fr.instance_namespaces_isolated())


def tearDownModule() -> None:
    _CLAIMS.close()


def _row(address: str, below: str, value: str, label: str) -> AuthoritativeDatumDocumentRow:
    return AuthoritativeDatumDocumentRow(
        datum_address=address, raw=[[address, below, value], [label]])


def _label(row) -> str:
    return row.raw[1][0]


def _by_label(rows) -> dict[str, list]:
    return {_label(row): row.raw[0] for row in rows}


def older_rows(numbering: str, *, time_unit: bool = True) -> list:
    """The rows of a core anchor as one stood before the base, in ``numbering``.

    What all three shapes share: the rudiments, the byte, the text a title is typed by, and
    the structure an instance's address is a path in. Where they differ is what this file is
    about: the registrar's shape types no moment and no whole number; the system's types a
    name of its own and already holds a row in the family a second will be added to; the
    farm's types a moment's chain and a whole number, at its own addresses."""
    rows = [
        _row("0-0-5", "~", "0-0-0", "nominal-ordinal-position"),
        _row("0-0-6", "~", "0-0-0", "nominal-incramental-unit"),
        _row("1-1-1", "0-0-5", build_magnitude_bitstream({"1", "1-1"}), "msn-SAMRAS"),
        _row("1-1-3", "0-0-6", "256", "nominal-bacillete-256"),
        _row("2-0-1", "~", "1-1-1", "SAMRAS-space-msn"),
        _row("2-1-1", "1-1-3", "64", "niu-baciloid-256-64"),
        _row(fr.address_in(numbering, "msn_id"), "2-0-1", "0", "SAMRAS-babelette-msn_id"),
        _row(fr.address_in(numbering, "title"), "2-1-1", "0", "title-babelette"),
    ]
    if time_unit:
        rows.append(_row("0-0-1", "~", "0-0-0", "time-ordinal-position"))
    if numbering == fr.SYSTEM:
        rows += [
            _row("1-2-1", "0-0-6", "100", "a-magnitude-of-its-own"),
            _row("2-1-2", "1-1-3", "32", "niu-baciloid-256-32"),
            _row(fr.address_in(numbering, "name"), "2-1-2", "0", "name-babelette"),
        ]
    if numbering == fr.FARM:
        rows += [
            _row("1-2-1", "0-0-1", "1854858600", "second"),
            _row("2-1-2", "1-2-1", "0", "second-baciloid"),
            _row("2-1-4", "1-1-3", "17", "nominal-256-17"),
            _row(fr.address_in(numbering, "nominal"), "2-1-4", "0", "nominal-babelette"),
        ]
    return sorted(rows, key=lambda row: tuple(int(p) for p in row.datum_address.split("-")))


def _wanted(numbering: str, *fields: str) -> dict[str, str]:
    """``fields`` (as the registry names them) under the base's names, each at the address
    ``numbering`` keeps it at."""
    theirs = {mine: base_name for base_name, mine in fr.MSL_FIELD_NAMES.items()}
    return {theirs.get(field, field): fr.address_in(numbering, field) for field in fields}


class AnOlderNumberingSpellsATreesRows(unittest.TestCase):
    def test_each_of_the_three_has_all_seven_fields(self) -> None:
        for numbering in OLDER_NUMBERINGS:
            with self.subTest(numbering=numbering):
                markers = tree_rows.markers_in(numbering)
                self.assertEqual(len(set(markers.__dict__.values())), len(tree_rows.FIELDS),
                                 "two fields of a tree's rows share a marker")

    def test_what_one_lacked_it_borrows_at_the_bases_own_address(self) -> None:
        """One address for one field, whichever numbering a sandbox speaks: a tree's rows
        cite the same cell for a moment everywhere, and a store later read as the base
        reads these cells as they stand."""
        borrowed = {fr.REGISTRAR: ("name", "instant"), fr.FARM: ("name", "instant"),
                    fr.SYSTEM: ("instant", "nominal")}
        for numbering, fields in borrowed.items():
            for field in fields:
                with self.subTest(numbering=numbering, field=field):
                    self.assertEqual(fr.EXTRA_FIELDS[numbering].get(field),
                                     fr.address_in(fr.MSL, field))
                    self.assertNotIn(field, fr.FIELD_ADDRESS[numbering],
                                     "a borrow is not the numbering's own definition")

    def test_a_field_a_numbering_always_had_stays_where_it_was(self) -> None:
        self.assertNotEqual(fr.address_in(fr.SYSTEM, "name"), fr.address_in(fr.MSL, "name"))
        self.assertNotEqual(fr.address_in(fr.FARM, "nominal"), fr.address_in(fr.MSL, "nominal"))

    def test_a_numbering_that_lacks_one_is_still_refused_by_the_field_it_lacks(self) -> None:
        with self.assertRaises(SystemTreeError) as refused:
            tree_rows.markers_in(fr.THEME)
        self.assertIn(f"the numbering {fr.THEME!r} has no ", str(refused.exception))


class AnOlderAnchorIsGivenWhatAFieldRidesOn(unittest.TestCase):
    """``msl.grounded``: every row found by its label, each added row where the anchor has
    room for it, riding on the anchor's own row for the datum below."""

    def test_the_chain_is_added_from_the_rudiment_up_at_addresses_found_in_the_anchor(
            self) -> None:
        before = older_rows(fr.REGISTRAR)
        rows, added = msl.grounded(
            BASE, before, _wanted(fr.REGISTRAR, "name", "instant", "nominal"))
        self.assertEqual(added, (
            "3-1-35 name-babelette",
            "1-2-1 utc-second", "2-1-2 utc-second-baciloid", "3-1-73 instant-babelette",
            "2-1-3 nominal-256-17", "3-1-31 nominal-babelette"))
        now = _by_label(rows)
        # Each rides on the ANCHOR's row for the datum below, wherever that is here, with
        # the magnitude and the label the base gives it.
        self.assertEqual(now["name-babelette"], ["3-1-35", "2-1-1", "0"])
        self.assertEqual(now["utc-second"][:2], ["1-2-1", "0-0-1"])
        self.assertEqual(now["utc-second"][2],
                         next(row.magnitude for row in BASE.rows if row.label == "utc-second"))
        self.assertEqual(now["utc-second-baciloid"], ["2-1-2", "1-2-1", "0"])
        self.assertEqual(now["instant-babelette"], ["3-1-73", "2-1-2", "0"])
        self.assertEqual(now["nominal-256-17"], ["2-1-3", "1-1-3", "17"])
        self.assertEqual(now["nominal-babelette"], ["3-1-31", "2-1-3", "0"])

    def test_every_row_the_anchor_held_is_the_row_it_was_and_the_rows_stay_in_order(
            self) -> None:
        before = older_rows(fr.REGISTRAR)
        kept = [row.raw for row in before]
        rows, added = msl.grounded(
            BASE, before, _wanted(fr.REGISTRAR, "name", "instant", "nominal"))
        self.assertEqual([row.raw for row in before], kept, "the rows handed in were changed")
        self.assertEqual([row.raw for row in rows if row.raw in kept], kept)
        self.assertEqual(len(rows), len(before) + len(added))
        addresses = [tuple(int(p) for p in row.datum_address.split("-")) for row in rows]
        self.assertEqual(addresses, sorted(addresses))

    def test_a_second_time_adds_nothing(self) -> None:
        wanted = _wanted(fr.REGISTRAR, "name", "instant", "nominal")
        rows, _ = msl.grounded(BASE, older_rows(fr.REGISTRAR), wanted)
        again, added = msl.grounded(BASE, rows, wanted)
        self.assertEqual(added, ())
        self.assertEqual([row.raw for row in again], [row.raw for row in rows])

    def test_a_row_goes_after_the_ones_its_family_already_holds(self) -> None:
        rows, added = msl.grounded(BASE, older_rows(fr.SYSTEM), _wanted(fr.SYSTEM, "instant"))
        self.assertEqual(added, ("1-2-2 utc-second", "2-1-3 utc-second-baciloid",
                                 "3-1-73 instant-babelette"))
        self.assertEqual(_by_label(rows)["a-magnitude-of-its-own"][0], "1-2-1")

    def test_a_row_the_anchor_holds_under_the_label_is_its_own_and_is_left(self) -> None:
        """The farm's shape types a moment's chain already. Whatever its rows ride on
        there, they are the anchor's: only the field's own row is added, on them."""
        before = older_rows(fr.FARM)
        rows, added = msl.grounded(BASE, before, _wanted(fr.FARM, "name", "instant"))
        self.assertEqual(added, ("3-1-35 name-babelette", "3-1-73 instant-babelette"))
        now = _by_label(rows)
        self.assertEqual(now["instant-babelette"], ["3-1-73", "2-1-2", "0"])
        self.assertEqual(now["second"], _by_label(before)["second"])
        self.assertNotIn("utc-second", now, "the label it had before is the same datum")

    def test_a_row_held_under_both_the_old_label_and_the_new_is_refused(self) -> None:
        both = [*older_rows(fr.FARM), _row("2-1-9", "1-2-1", "0", "utc-second-baciloid")]
        with self.assertRaises(msl.BaseError) as refused:
            msl.grounded(BASE, both, _wanted(fr.FARM, "instant"))
        self.assertIn("under two labels", str(refused.exception))

    def test_a_field_the_anchor_already_types_is_left_as_the_anchor_types_it(self) -> None:
        """The system's own name is typed by 32 bytes where the base types one by 64. It
        is that numbering's definition and is not the base's to change."""
        before = older_rows(fr.SYSTEM)
        rows, added = msl.grounded(BASE, before, _wanted(fr.SYSTEM, "name"))
        self.assertEqual(added, ())
        self.assertEqual([row.raw for row in rows], [row.raw for row in before])

    def assert_refused(self, rows: list, wanted: dict[str, str], *said: str) -> None:
        kept = [row.raw for row in rows]
        with self.assertRaises(msl.BaseError) as refused:
            msl.grounded(BASE, rows, wanted)
        for text in said:
            self.assertIn(text, str(refused.exception))
        self.assertEqual([row.raw for row in rows], kept)

    def test_refused_by_name(self) -> None:
        registrar = older_rows(fr.REGISTRAR)
        with self.subTest("a field the base does not name"):
            self.assert_refused(registrar, {"colour": "3-1-90"}, "has no field 'colour'")
        with self.subTest("no rudiment to count in: one is never added"):
            self.assert_refused(older_rows(fr.REGISTRAR, time_unit=False),
                                _wanted(fr.REGISTRAR, "instant"),
                                "has no time-ordinal-position to count in")
        with self.subTest("the field's address holds something else"):
            taken = [*registrar, _row("3-1-73", "2-1-1", "0", "another-babelette")]
            self.assert_refused(taken, _wanted(fr.REGISTRAR, "instant"),
                                "3-1-73", "instant-babelette", "another-babelette")
        with self.subTest("the field's label is held somewhere else"):
            elsewhere = [*registrar, _row("3-1-40", "2-1-1", "0", "instant-babelette")]
            self.assert_refused(elsewhere, _wanted(fr.REGISTRAR, "instant"),
                                "instant-babelette at 3-1-40", "3-1-73")
        with self.subTest("a label held twice"):
            twice = [*older_rows(fr.FARM), _row("2-1-9", "1-2-1", "0", "second-baciloid")]
            self.assert_refused(twice, _wanted(fr.FARM, "instant"), "'second-baciloid' twice")
        with self.subTest("a field typed by a tree is grounded where the tree is given"):
            self.assert_refused(registrar, {"lcl_id": "3-1-13"}, "is a tree's")


class ACoreAnchorIsGroundedForItsInstance(unittest.TestCase):
    def anchor(self, numbering: str):
        return provision.sandbox_document(
            OLDER, CORE, provision.ANCHOR, tuple(older_rows(numbering)),
            role="sandbox_anchor", anchor=True)

    def test_afterwards_it_holds_a_row_for_each_of_the_seven_where_its_numbering_keeps_it(
            self) -> None:
        for numbering in OLDER_NUMBERINGS:
            with self.subTest(numbering=numbering):
                before = self.anchor(numbering)
                grounded, added = local_domain.grounded_for_an_instance(
                    before, namespace=numbering)
                held = {row.datum_address for row in grounded.rows}
                self.assertEqual(
                    sorted(field for field in tree_rows.FIELDS
                           if fr.address_in(numbering, field) not in held), [])
                self.assertEqual(len(grounded.rows), len(before.rows) + len(added))
                self.assertEqual(grounded.document_id, before.document_id,
                                 "the one anchor write mints its id, and this is not it")
                again, more = local_domain.grounded_for_an_instance(
                    grounded, namespace=numbering)
                self.assertIs(again, grounded)
                self.assertEqual(more, ())

    def test_an_anchor_made_from_the_base_needs_nothing(self) -> None:
        made = provision.anchor_document(HOME, CORE, BASE, {"lcl": {"1"}, "msn": set()})
        grounded, added = local_domain.grounded_for_an_instance(made, namespace=fr.MSL)
        self.assertIs(grounded, made)
        self.assertEqual(added, ())


def _tree_document(msn: str, sandbox: str):
    requirement = next(r for r in baseline.BASELINE_DOCUMENTS if r.name == TREE)

    def build(rows):
        return provision.sandbox_document(
            msn, sandbox, baseline.provision_name(requirement), tuple(rows),
            role="local_domain", metadata={"archetype": requirement.archetype})
    return build


class ANodesTitleIsItsNameReadAsASentence(unittest.TestCase):
    """What a node is titled when it is minted for a thing stored under a name."""

    def test_every_word_the_package_has_a_spelling_for_is_written_that_way(self) -> None:
        from micyte.core import instances

        self.assertIn("agnet", instances._WORD_RENDERINGS)
        for word, spelled in instances._WORD_RENDERINGS.items():
            with self.subTest(word=word):
                self.assertEqual(keeping.titled(word), spelled)
                self.assertEqual(keeping.titled(f"north_{word}"), f"North {spelled}")
                self.assertEqual(keeping.titled(word), instances.prettify_token(word),
                                 "one table of words: a single word is spelled one way")

    def test_the_rest_reads_as_a_sentence(self) -> None:
        self.assertEqual([keeping.titled(name) for name in
                          ("barn", "hall_thermometer", "north__field", "")],
                         ["Barn", "Hall thermometer", "North field", ""])


class _Store(unittest.TestCase):
    """A store made by ``init`` (an instance that keeps its tree), and beside it an
    instance made the older way: a core sandbox, a barn and a field, each with a tree of
    its own, and a shed that holds a document and no tree."""

    NUMBERING = fr.REGISTRAR

    def setUp(self) -> None:
        env = mock.patch.dict(os.environ, {IDENTITY_POLICY_TOKEN: "mss_binary_v4"})
        env.start()
        self.addCleanup(env.stop)
        # Each test says which numbering the older instance's sandboxes speak, and one
        # pair is claimed for one numbering only: what a test claims ends with the test.
        claims = contextlib.ExitStack()
        claims.enter_context(fr.instance_namespaces_isolated())
        self.addCleanup(claims.close)
        tmp = tempfile.TemporaryDirectory(prefix="micyte_begins_keeping_")
        self.addCleanup(tmp.cleanup)
        made = provision.init_store(Path(tmp.name) / "home.sqlite3", title="Home",
                                    draft_base=True, now=1000)
        self.store = Engine.open(made.path).store
        for sandbox in (CORE, "field", "barn"):
            self.older_sandbox(sandbox)
        self.put(provision.sandbox_document(
            OLDER, "shed", provision.ANCHOR, tuple(older_rows(self.NUMBERING)),
            role="sandbox_anchor", anchor=True))
        fr.register_instance_namespace(OLDER, "shed", self.NUMBERING, source="a fixture")

    def put(self, document) -> None:
        self.store.replace_documents_efficient(tenant_id=TENANT, replacements=[(None, document)])

    def older_sandbox(self, sandbox: str, rows: list | None = None) -> dict:
        """A sandbox as an older host made one: its anchor, then its tree at the door."""
        anchor = provision.sandbox_document(
            OLDER, sandbox, provision.ANCHOR,
            tuple(older_rows(self.NUMBERING) if rows is None else rows),
            role="sandbox_anchor", anchor=True)
        self.put(anchor)
        fr.register_instance_namespace(OLDER, sandbox, self.NUMBERING, source="a fixture")
        return local_domain.provision_local_domain(
            self.store, msn=OLDER, sandbox=sandbox, namespace=self.NUMBERING, anchor=anchor,
            build_document=_tree_document(OLDER, sandbox))

    def held(self) -> dict[str, list]:
        """Every document the store holds, by id, with its rows. Asked instance by
        instance: two of them hold a sandbox of the same name."""
        found: dict[str, list] = {}
        for msn in sorted({msn for msn, _sandbox in self.store.sandboxes_holding(
                tenant_id=TENANT, name=provision.ANCHOR)}):
            for sandbox in self.store.sandbox_names(tenant_id=TENANT, msn_id=msn):
                for d in self.store.read_documents_by_sandbox(
                        tenant_id=TENANT, sandbox=sandbox, msn_id=msn):
                    found[str(d.document_id)] = [row.raw for row in d.rows]
        return found

    def tree(self):
        return system_tree.load(self.store, BASE, msn_id=OLDER).tree

    def sandboxes(self) -> list[tuple[tuple[int, ...], str, str]]:
        return [(node.path, node.name, node.title) for node in self.tree().nodes
                if len(node.path) == 3]


class ItBegins(_Store):
    def test_nothing_is_kept_until_it_begins_and_preparing_writes_nothing(self) -> None:
        self.assertFalse(keeping.keeps(self.store, OLDER))
        before = self.held()
        prepared = provision.prepare_keeping(self.store, msn_id=OLDER, now=2000)
        self.assertEqual(self.held(), before)
        self.assertEqual(prepared.numbering, self.NUMBERING)
        self.assertEqual([prior is None for prior, _doc in prepared.replacements],
                         [False, False, True], "the tree and its anchor replaced, the seats new")

    def test_the_core_sandbox_is_first_and_the_rest_follow_by_name(self) -> None:
        kept = provision.begin_keeping(self.store, msn_id=OLDER, title="The older one",
                                       now=2000)
        self.assertEqual(self.sandboxes(), [
            ((1, 4, 1), CORE, "System"), ((1, 4, 2), "barn", "Barn"),
            ((1, 4, 3), "field", "Field")])
        self.assertEqual(kept.numbered, (((1, 4, 1), CORE), ((1, 4, 2), "barn"),
                                         ((1, 4, 3), "field")))
        self.assertEqual(kept.left, ("shed",), "a sandbox with no tree of its own is left")
        # Sandboxes only: a source is minted when a document is first given an address.
        self.assertEqual([node.path for node in self.tree().nodes if len(node.path) > 3], [])

    def test_a_sandbox_made_afterwards_is_titled_as_its_name_is_spelled_everywhere_else(
            self) -> None:
        """``agnet`` is a name its owner spells ``AgNet``. A sandbox made in an instance
        that keeps its tree is given a node titled from its name, and a title-case made
        for the tree alone wrote a spelling of its own there, which is kept."""
        provision.begin_keeping(self.store, msn_id=OLDER, now=2000)
        self.older_sandbox("agnet")
        self.assertEqual(self.sandboxes()[-1], ((1, 4, 4), "agnet", "AgNet"))

    def test_the_instance_is_seated_at_its_own_node_and_nobody_else_is(self) -> None:
        provision.begin_keeping(self.store, msn_id=OLDER, title="The older one", now=2000)
        seats = self.tree().seats
        self.assertEqual([(seat.path, seat.seated, seat.title, seat.cite) for seat in seats],
                         [((1,), 2000, "The older one", None)])
        self.assertTrue(keeping.keeps(self.store, OLDER))
        self.assertEqual(sorted(system_tree.keepers(self.store)), sorted((HOME, OLDER)))

    def test_a_sandbox_is_titled_as_it_calls_itself(self) -> None:
        named = documents.name_sandbox(self.store, sandbox_id="barn", title="Red barn",
                                       msn_id=OLDER)
        self.assertTrue(named.get("written"), named)
        provision.begin_keeping(self.store, msn_id=OLDER, now=2000)
        self.assertIn(((1, 4, 2), "barn", "Red barn"), self.sandboxes())

    def test_three_documents_of_its_core_sandbox_and_nothing_else_in_the_store(self) -> None:
        before = self.held()
        kept = provision.begin_keeping(self.store, msn_id=OLDER, now=2000)
        after = self.held()
        gone, new = set(before) - set(after), set(after) - set(before)
        self.assertEqual(gone, {prior for prior, _doc in kept.replacements if prior})
        self.assertEqual(new, {str(doc.document_id) for _prior, doc in kept.replacements})
        self.assertTrue(all(f".{OLDER}.{CORE}." in document_id for document_id in gone | new))
        self.assertEqual({k: v for k, v in after.items() if k not in new},
                         {k: v for k, v in before.items() if k not in gone})

    def test_the_tree_keeps_every_row_it_held_and_the_anchor_changes_one(self) -> None:
        def rows_of(name: str) -> dict[str, list]:
            document_id = self.store.anchor_document_id(
                tenant_id=TENANT, sandbox=CORE, msn_id=OLDER) if name == provision.ANCHOR \
                else self.store.document_id_for(
                    tenant_id=TENANT, sandbox=CORE, name=name, msn_id=OLDER)
            document = self.store.read_authoritative_document(
                tenant_id=TENANT, document_id=document_id)
            return {row.datum_address: row.raw for row in document.rows}

        tree_was, anchor_was = rows_of(TREE), rows_of(provision.ANCHOR)
        kept = provision.begin_keeping(self.store, msn_id=OLDER, now=2000)
        tree_is, anchor_is = rows_of(TREE), rows_of(provision.ANCHOR)
        self.assertEqual({a: tree_is.get(a) for a in tree_was}, tree_was)
        self.assertEqual(len(tree_is) - len(tree_was), 1 + len(kept.numbered),
                         "the branch and a row for each sandbox")
        changed = [anchor_was[a][1][0] for a in anchor_was if anchor_is.get(a) != anchor_was[a]]
        self.assertEqual(changed, ["lcl-SAMRAS"], "the anchor denotes the tree it now holds")
        self.assertEqual(sorted(set(anchor_is) - set(anchor_was)),
                         sorted(said.split(" ", 1)[0] for said in kept.grounded))
        # And it types every field the tree's rows are written with.
        self.assertEqual(sorted(field for field in tree_rows.FIELDS
                                if fr.address_in(self.NUMBERING, field) not in anchor_is), [])
        log = ld.read_log(type("Tree", (), {"rows": tuple(
            AuthoritativeDatumDocumentRow(datum_address=a, raw=raw)
            for a, raw in tree_is.items())})())
        self.assertTrue(log.canonical)

    def test_the_verbs_keep_it_from_then_on(self) -> None:
        provision.begin_keeping(self.store, msn_id=OLDER, now=2000)
        # A sandbox given its tree is numbered in that write: the next ordinal.
        self.older_sandbox("orchard")
        # The one that was left is numbered when it is given its tree, as any is.
        anchor_id = self.store.anchor_document_id(tenant_id=TENANT, sandbox="shed", msn_id=OLDER)
        local_domain.provision_local_domain(
            self.store, msn=OLDER, sandbox="shed", namespace=self.NUMBERING,
            anchor=self.store.read_authoritative_document(
                tenant_id=TENANT, document_id=anchor_id),
            build_document=_tree_document(OLDER, "shed"))
        # A sandbox naming itself retitles its node.
        named = documents.name_sandbox(self.store, sandbox_id="field", title="North field",
                                       msn_id=OLDER)
        self.assertTrue(named.get("written"), named)
        self.assertEqual(self.sandboxes(), [
            ((1, 4, 1), CORE, "System"), ((1, 4, 2), "barn", "Barn"),
            ((1, 4, 3), "field", "North field"), ((1, 4, 4), "orchard", "Orchard"),
            ((1, 4, 5), "shed", "Shed")])

    def test_the_trees_own_verbs_refuse_the_branch_there_as_anywhere(self) -> None:
        provision.begin_keeping(self.store, msn_id=OLDER, now=2000)
        before = self.held()
        refused = tree_verbs.rename_node(self.store, sandbox_id=CORE, node="1-4-2",
                                         label="Mine now", msn_id=OLDER)
        self.assertFalse(refused.get("ok"), refused)
        self.assertEqual(self.held(), before)


class ItBeginsInTheSystemsNumbering(ItBegins):
    NUMBERING = fr.SYSTEM


class ItBeginsInTheFarmsNumbering(ItBegins):
    NUMBERING = fr.FARM


class WhatIsRefused(_Store):
    def assert_refused(self, msn: str, *said: str) -> None:
        before = self.held()
        with self.assertRaises(provision.ProvisionError) as refused:
            provision.begin_keeping(self.store, msn_id=msn, now=2000)
        for text in said:
            self.assertIn(text, str(refused.exception))
        self.assertEqual(self.held(), before, "a refusal wrote something")

    def test_an_instance_that_already_keeps_one(self) -> None:
        self.assert_refused(HOME, "already keeps its tree")
        provision.begin_keeping(self.store, msn_id=OLDER, now=2000)
        self.assert_refused(OLDER, "already keeps its tree")

    def test_nobody_named_and_an_instance_with_no_core_sandbox(self) -> None:
        self.assert_refused("", "say whose")
        self.assert_refused("3-2-3-17-99-1-1-1-1-2", f"has no {CORE} sandbox")

    def test_a_tree_whose_fourth_place_is_taken(self) -> None:
        """The branch has one place. A root that already holds a fourth child is not
        given the branch beside it, and is never renumbered to make room."""
        # No verb puts one there: the root holds the tree's structure, and a branch of
        # one's own is a child of its third. A tree written before that rule may hold one.
        refused = tree_verbs.define_type(self.store, sandbox_id=CORE, parent_node="1",
                                         label="Something of its own", msn_id=OLDER)
        self.assertFalse(refused.get("ok"), refused)
        tree_id = self.store.document_id_for(
            tenant_id=TENANT, sandbox=CORE, name=TREE, msn_id=OLDER)
        tree = self.store.read_authoritative_document(tenant_id=TENANT, document_id=tree_id)
        builder = LclBuilder(list(tree.rows))
        builder.define("1-4", "Something of its own")
        self.store.replace_documents_efficient(tenant_id=TENANT, replacements=[(
            tree_id, content_addressed(dataclasses.replace(
                tree, rows=(*tree.rows, *builder.overlay.values()))))])
        self.assert_refused(OLDER, "cannot be kept", "holds 4 children", "fourth")


class WhatIsPreparedIsReadBackFirst(_Store):
    def test_a_tree_that_reads_back_as_something_else_never_reaches_the_store(self) -> None:
        """The check a write of this kind gets once: what is about to be committed is
        read as a reader will read it, and has to say the tree that was meant."""
        before = self.held()
        another = system_tree.load(self.store, BASE, msn_id=HOME).tree
        with mock.patch.object(tree_rows, "read", return_value=another), \
                self.assertRaises(provision.ProvisionError) as refused:
            provision.begin_keeping(self.store, msn_id=OLDER, now=2000)
        self.assertIn("read back", str(refused.exception))
        self.assertEqual(self.held(), before)
        self.assertFalse(keeping.keeps(self.store, OLDER))


class AnAnchorThatCannotBeGrounded(_Store):
    def setUp(self) -> None:
        super().setUp()
        self.other = "3-2-3-17-99-1-1-1-1-3"
        anchor = provision.sandbox_document(
            self.other, CORE, provision.ANCHOR,
            tuple(older_rows(self.NUMBERING, time_unit=False)),
            role="sandbox_anchor", anchor=True)
        self.put(anchor)
        fr.register_instance_namespace(self.other, CORE, self.NUMBERING, source="a fixture")
        local_domain.provision_local_domain(
            self.store, msn=self.other, sandbox=CORE, namespace=self.NUMBERING, anchor=anchor,
            build_document=_tree_document(self.other, CORE))

    def test_it_is_refused_by_what_the_anchor_lacks_and_nothing_is_written(self) -> None:
        before = self.held()
        with self.assertRaises(provision.ProvisionError) as refused:
            provision.begin_keeping(self.store, msn_id=self.other, now=2000)
        self.assertIn("has no time-ordinal-position to count in", str(refused.exception))
        self.assertEqual(self.held(), before)
        self.assertFalse(keeping.keeps(self.store, self.other))


if __name__ == "__main__":
    unittest.main()
