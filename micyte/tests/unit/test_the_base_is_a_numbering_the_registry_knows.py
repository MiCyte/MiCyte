"""The MSL base is a numbering the field registry knows, and the two give out one address once.

Two tables hand out addresses in the same space (layer 3, value group 1): the base
(``micyte/core/msl/base.json``) and the field registry
(``micyte.core.datum_ops.field_registry``). Until the registry knew the base they could not
be compared, and the base's first draft took an address the registry had already given to
another field. These hold what was put right, in both directions:

* **the registry's table for the base IS the base's**, under the names the registry already
  uses. It is read from the base, so there is no second copy to drift;
* **a field the archetype library's numbering already holds sits at the address it has
  there**; a field that is new to the base sits where NO numbering has anything, defined,
  borrowed or reserved; and no reservation takes an address the base holds;
* **a sandbox is claimed for the base's numbering when its anchor is made from the base**:
  it says so and it holds the base's rows. ``init`` and ``enrol`` claim what they make, and
  a process that only opens the store claims the same sandboxes
  (``provision.claim_numbering``). Without the claim the registry answers for ``system`` by
  its NAME, which is another numbering, and nothing raises;
* **an anchor made from the base can hold a local domain as it stands**: nothing has to be
  added to it, and the seed is written with the base's own markers;
* **a store made from another draft is refused by name.** A draft's address may move, so
  rows written under one draft are not read under another: its tree is not loaded, its
  sandboxes are not claimed, and a call to it is answered *unknown base*.

No address is written in this file. The store is one the package makes; no instance's
documents are read and no party's msn is named.
"""

from __future__ import annotations

import contextlib
import dataclasses
import importlib.util
import json
import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from micyte.adapters.sql import open_mos_store
from micyte.core import instance_baseline, msl
from micyte.core.datum_ops import field_registry as fr
from micyte.core.datum_ops import local_domain as ld
from micyte.core.datum_ops.samras_deps import grounded_anchor_rows
from micyte.core.mpi import UNKNOWN_BASE, Call, Target
from micyte.domains import system_tree
from micyte.engine import Engine, provision
from micyte.engine.calls import Sender

TENANT = "fnd"
HOME = provision.UNREGISTERED_MSN
BASE = msl.load_base()
OTHERS = sorted(fr.NAMESPACES - {fr.MSL})


#: What this file's tests claim in the process's field registry, undone when it is done.
_CLAIMS = contextlib.ExitStack()


def setUpModule() -> None:
    """What a test tells the field registry is told to the process: a store made here says
    which numbering each of its sandboxes speaks. It is kept to this file's tests."""
    from micyte.core.datum_ops import field_registry

    _CLAIMS.enter_context(field_registry.instance_namespaces_isolated())


def tearDownModule() -> None:
    _CLAIMS.close()


def _known(name: str) -> str:
    """The registry's name for the base's field ``name``."""
    return fr.MSL_FIELD_NAMES.get(name, name)


class TheRegistrysTableIsTheBases(unittest.TestCase):
    def test_it_holds_every_field_of_the_base_at_the_bases_address(self) -> None:
        self.assertIn(fr.MSL, fr.NAMESPACES)
        self.assertEqual(fr.FIELD_ADDRESS[fr.MSL],
                         {_known(name): address for name, address in BASE.fields.items()})
        self.assertEqual(len(fr.FIELD_ADDRESS[fr.MSL]), len(BASE.fields), "two fields, one name")
        for name, address in BASE.fields.items():
            self.assertEqual(fr.address(fr.MSL, _known(name)), address)
            self.assertEqual(fr.marker(fr.MSL, _known(name)), BASE.marker(name))
            self.assertEqual(fr.field_at(fr.MSL, BASE.marker(name)), _known(name))

    def test_a_field_is_renamed_only_to_a_name_the_registry_already_had(self) -> None:
        elsewhere = {field for namespace in OTHERS
                     for table in (fr.FIELD_ADDRESS, fr.EXTRA_FIELDS)
                     for field in table.get(namespace, {})}
        for base_name, registry_name in fr.MSL_FIELD_NAMES.items():
            self.assertIn(base_name, BASE.fields, "a rename of a field the base does not have")
            self.assertNotEqual(base_name, registry_name)
            self.assertIn(registry_name, elsewhere,
                          f"{registry_name!r} is a name no other numbering answers to")

    def test_nothing_of_it_is_borrowed_and_every_address_is_in_the_group_the_registry_numbers(
            self) -> None:
        self.assertEqual(fr.EXTRA_FIELDS.get(fr.MSL, {}), {})
        self.assertEqual(fr.writable_fields(fr.MSL), frozenset(fr.FIELD_ADDRESS[fr.MSL]))
        for address in fr.FIELD_ADDRESS[fr.MSL].values():
            self.assertTrue(address.startswith("3-1-"), address)

    def test_no_sandbox_name_speaks_it(self) -> None:
        """A sandbox is the base's by what its anchor is, never by what it is called."""
        self.assertNotIn(fr.MSL, fr.NAMESPACE_BY_SANDBOX.values())


class OneAddressIsGivenOnce(unittest.TestCase):
    def test_a_field_the_archetype_library_holds_sits_where_it_holds_it(self) -> None:
        library = fr.FIELD_ADDRESS[fr.ARCHETYPE]
        shared = {field: address for field, address in fr.FIELD_ADDRESS[fr.MSL].items()
                  if field in library}
        self.assertGreaterEqual(
            set(shared), {"msn_id", "title", "mss_source_binary", "lcl_id", "nominal", "name"})
        for field, address in shared.items():
            self.assertEqual(address, library[field], field)

    def test_a_field_new_to_the_base_means_one_thing_at_its_address_in_every_numbering(
            self) -> None:
        """A field the base adds sits where no numbering had anything, so a document
        written before the base reads under it as it stands. A numbering may since have
        BORROWED such a field (an instance's own tree is written with a moment, which no
        older numbering had), and then only under the base's name and at the base's
        address: one address for one field, whichever numbering a sandbox speaks. It is
        never a numbering's own definition or reservation, which would be a second table
        to keep in step with the base, and nothing else is ever at that address."""
        library = fr.FIELD_ADDRESS[fr.ARCHETYPE]
        new = {field: address for field, address in fr.FIELD_ADDRESS[fr.MSL].items()
               if field not in library}
        self.assertTrue(new, "the base adds nothing of its own")
        for field, address in new.items():
            for namespace in OTHERS:
                for kind, table in (("defines", fr.FIELD_ADDRESS),
                                    ("reserves", fr.RESERVED_NEW_FIELDS)):
                    held = table.get(namespace, {})
                    taken = [other for other, at in held.items() if at == address]
                    self.assertEqual(taken, [], f"{field} at {address}: {namespace} {kind} it")
                    self.assertNotIn(field, held, f"{namespace} {kind} {field!r} for itself")
                borrowed = fr.EXTRA_FIELDS.get(namespace, {})
                self.assertIn([other for other, at in borrowed.items() if at == address],
                              ([], [field]),
                              f"{namespace} borrows something else at {field}'s {address}")
                self.assertEqual(borrowed.get(field, address), address,
                                 f"{namespace} borrows {field!r} somewhere else")
                if fr.has_field(namespace, field):
                    self.assertEqual(fr.address_in(namespace, field), address)

    def test_some_numbering_borrows_a_field_new_to_the_base(self) -> None:
        """What the rule above is for. With no such borrow it would hold of nothing."""
        self.assertEqual(fr.EXTRA_FIELDS[fr.REGISTRAR].get("instant"),
                         fr.FIELD_ADDRESS[fr.MSL]["instant"])
        self.assertNotIn("instant", fr.FIELD_ADDRESS[fr.ARCHETYPE])

    def test_no_reservation_takes_an_address_or_a_name_the_base_holds(self) -> None:
        reserved = fr.RESERVED_NEW_FIELDS[fr.MSL]
        self.assertTrue(reserved, "the uniform reservations apply to this numbering too")
        held = fr.FIELD_ADDRESS[fr.MSL]
        self.assertEqual(sorted(set(reserved.values()) & set(held.values())), [])
        self.assertEqual(sorted(set(reserved) & set(held)), [])

    def test_a_reserved_field_is_reserved_at_one_address_in_this_numbering_as_in_the_others(
            self) -> None:
        for field, address in fr.RESERVED_NEW_FIELDS[fr.MSL].items():
            elsewhere = {fr.RESERVED_NEW_FIELDS[namespace][field] for namespace in OTHERS
                         if field in fr.RESERVED_NEW_FIELDS[namespace]}
            self.assertLessEqual(elsewhere, {address}, field)


class ALocalDomainCanBeWrittenInIt(unittest.TestCase):
    def test_the_node_marker_reads_as_a_type_and_the_title_marker_is_the_bases(self) -> None:
        node, title = ld.domain_markers(fr.MSL)
        self.assertEqual((node, title), (BASE.marker("lcl_id"), BASE.marker("title")))
        self.assertEqual(ld.kind_of_marker(node), ld.NODE_KIND_TYPE)

    def test_the_seed_cites_only_what_the_base_defines(self) -> None:
        rows = instance_baseline.seeded_local_domain_rows(fr.MSL)
        self.assertTrue(rows)
        defined = {BASE.marker(name) for name in BASE.fields}
        cited = {cell for row in rows for cell in row.raw[0]
                 if isinstance(cell, str) and cell.startswith(msl.MARKER_PREFIX)}
        self.assertTrue(cited)
        self.assertLessEqual(cited, defined)

    def test_an_anchor_made_from_the_base_needs_nothing_added_to_hold_one(self) -> None:
        anchor = provision.anchor_document(HOME, "climate", BASE)
        rows, added = grounded_anchor_rows(anchor, namespace=fr.MSL)
        self.assertEqual(added, ())
        self.assertEqual([row.raw for row in rows], [row.raw for row in anchor.rows])


class WhatIsMadeFromTheBase(unittest.TestCase):
    """``msl.made_from``: the anchor says so, and holds the rows. Both."""

    def setUp(self) -> None:
        self._env = mock.patch.dict(os.environ, {"MOS_CANONICAL_HASH": "mss_binary_v4"})
        self._env.start()
        self.addCleanup(self._env.stop)
        self.anchor = provision.anchor_document(HOME, "climate", BASE)

    def _with_rows(self, change) -> object:
        rows = [dataclasses.replace(row, raw=[list(row.raw[0]), list(row.raw[1])])
                for row in self.anchor.rows]
        change(rows)
        return dataclasses.replace(self.anchor, rows=tuple(rows))

    def test_an_anchor_the_package_made_is(self) -> None:
        self.assertTrue(msl.made_from(BASE, self.anchor))

    def test_its_structures_hold_whatever_tree_the_sandbox_has(self) -> None:
        grown = provision.anchor_document(HOME, "climate", BASE,
                                          {name: {"1", "1-1", "1-2"} for name in BASE.structures})
        self.assertNotEqual([row.raw for row in grown.rows], [row.raw for row in self.anchor.rows])
        self.assertTrue(msl.made_from(BASE, grown))

    def test_one_that_says_nothing_or_says_another_base_is_not(self) -> None:
        silent = dataclasses.replace(self.anchor, document_metadata={"role": "sandbox_anchor"})
        self.assertFalse(msl.made_from(BASE, silent))
        said = dict(self.anchor.document_metadata[msl.MADE_FROM])
        self.assertEqual(msl.said_base(self.anchor), msl.version_hash(BASE))
        self.assertEqual(msl.said_base(silent), "")
        # The record is the one this package writes: a mapping with the hash in it. The
        # hash on its own, where the record should be, is a thing nothing here wrote, and
        # it says nothing.
        for other in ({**said, "hash": "sha256:" + "0" * 64}, {**said, "hash": ""}, "a sentence",
                      msl.version_hash(BASE), None):
            lying = dataclasses.replace(
                self.anchor, document_metadata={**self.anchor.document_metadata, msl.MADE_FROM: other})
            self.assertFalse(msl.made_from(BASE, lying), other)
            if not isinstance(other, dict):
                self.assertEqual(msl.said_base(lying), "", other)

    def test_one_that_says_so_and_holds_other_rows_is_not(self) -> None:
        field_at = next(i for i, row in enumerate(self.anchor.rows)
                        if row.datum_address == BASE.field("title"))
        slot_at = next(i for i, row in enumerate(self.anchor.rows)
                       if row.datum_address == BASE.structures["lcl"])

        def relabelled(rows): rows[field_at].raw[1][0] = "another-babelette"
        def retyped(rows): rows[field_at].raw[0][1] = BASE.field("msn_id")
        def resized(rows): rows[field_at].raw[0][2] = "1"
        def missing(rows): del rows[field_at]
        def slot_moved(rows): rows[slot_at].raw[0][1] = "0-0-1"
        def slot_renamed(rows): rows[slot_at].raw[1][0] = "txa-SAMRAS"

        for change in (relabelled, retyped, resized, missing, slot_moved, slot_renamed):
            self.assertFalse(msl.made_from(BASE, self._with_rows(change)), change.__name__)

    def test_a_row_the_sandbox_added_for_itself_changes_nothing(self) -> None:
        from micyte.core.datum_documents import AuthoritativeDatumDocumentRow as Row

        own = Row(datum_address="3-2-1", raw=[["3-2-1", BASE.field("title"), "0"], ["its-own"]])
        self.assertTrue(msl.made_from(BASE, self._with_rows(lambda rows: rows.append(own))))


class _Store(unittest.TestCase):
    """A store made by ``init``. A test begins knowing no claim for the instance, whatever
    ran before it in the process, and every claim it makes is rewound when it ends."""

    def setUp(self) -> None:
        self._env = mock.patch.dict(os.environ, {"MOS_CANONICAL_HASH": "mss_binary_v4"})
        self._env.start()
        self.addCleanup(self._env.stop)
        self.enterContext(fr.instance_namespaces_isolated())
        self.forget()
        self._dir = TemporaryDirectory(prefix="base_numbering_")
        self.addCleanup(self._dir.cleanup)
        self.path = Path(self._dir.name) / "home.sqlite3"

    def make(self):
        provision.init_store(self.path, title="Home", draft_base=True, now=1000)
        return open_mos_store(self.path)

    def forget(self) -> None:
        """What a new process knows: no claim at all."""
        for pair in list(fr.registered_instance_namespaces()):
            if pair[0] == HOME:
                fr._REGISTERED_INSTANCE_NAMESPACES.pop(pair)
        fr._claims_changed()


class AStoreMadeFromTheBaseIsClaimed(_Store):
    def test_init_claims_the_two_sandboxes_it_makes(self) -> None:
        self.assertEqual(fr.claimed_namespace(HOME, "system"), "")
        self.make()
        for sandbox in ("system", provision.LIBRARY_SANDBOX):
            self.assertEqual(fr.claimed_namespace(HOME, sandbox), fr.MSL)
            self.assertEqual(fr.namespace_for_sandbox(sandbox, msn_id=HOME), fr.MSL)

    def test_enrol_claims_the_sandbox_it_makes_and_a_second_party_changes_nothing(self) -> None:
        store = self.make()
        self.assertEqual(fr.claimed_namespace(HOME, "climate"), "")
        provision.enrol(store, sandbox="climate", title="Climate", manager=True, now=1001)
        self.assertEqual(fr.namespace_for_sandbox("climate", msn_id=HOME), fr.MSL)
        provision.enrol(store, sandbox="climate", title="Hall", now=1002)
        self.assertEqual(fr.namespace_for_sandbox("climate", msn_id=HOME), fr.MSL)

    def test_unclaimed_the_core_sandbox_is_answered_for_by_its_name(self) -> None:
        """Why the claim exists: the fallback is another numbering, and it does not raise."""
        self.make()
        self.forget()
        self.assertEqual(fr.namespace_for_sandbox("system", msn_id=HOME), fr.SYSTEM)
        self.assertNotEqual(fr.marker(fr.SYSTEM, "title"), fr.marker(fr.MSL, "title"))
        with self.assertRaises(KeyError):
            fr.namespace_for_sandbox(provision.LIBRARY_SANDBOX, msn_id=HOME)

    def test_a_process_that_only_opens_the_store_claims_the_same_sandboxes(self) -> None:
        store = self.make()
        provision.enrol(store, sandbox="climate", title="Climate", manager=True, now=1001)
        self.forget()
        self.assertEqual(
            provision.claim_numbering(open_mos_store(self.path)),
            ((HOME, "climate"), (HOME, provision.LIBRARY_SANDBOX), (HOME, "system")))
        for sandbox in ("system", provision.LIBRARY_SANDBOX, "climate"):
            self.assertEqual(fr.namespace_for_sandbox(sandbox, msn_id=HOME), fr.MSL)
        self.assertEqual(len(provision.claim_numbering(store)), 3, "a second claim is not an error")

    def test_the_local_host_claims_when_it_opens_the_store(self) -> None:
        if importlib.util.find_spec("flask") is None:
            # Importing the module succeeds without Flask; making the app is what needs it.
            self.skipTest("the local host needs Flask (micyte[ui])")
        from micyte.ui.local_host import create_local_app

        self.make()
        self.forget()
        create_local_app(str(self.path))
        self.assertEqual(fr.namespace_for_sandbox("system", msn_id=HOME), fr.MSL)

    def test_a_sandbox_whose_anchor_is_not_made_from_the_base_is_left_alone(self) -> None:
        store = self.make()
        copied = provision.sandbox_document(
            HOME, "copied", provision.ANCHOR, msl.anchor_rows(BASE), role="sandbox_anchor",
            anchor=True)
        store.replace_documents_efficient(tenant_id=TENANT, replacements=[(None, copied)])
        self.forget()
        claimed = provision.claim_numbering(store)
        self.assertNotIn((HOME, "copied"), claimed)
        self.assertEqual(fr.claimed_namespace(HOME, "copied"), "")
        self.assertIn((HOME, "system"), claimed)

    def test_a_pair_claimed_for_another_numbering_is_refused_by_name(self) -> None:
        store = self.make()
        self.forget()
        fr.declare_instance_namespace(HOME, "system", fr.REGISTRAR, source="a test")
        with self.assertRaises(ValueError) as refused:
            provision.claim_numbering(store)
        self.assertIn(fr.REGISTRAR, str(refused.exception))
        self.assertIn(fr.MSL, str(refused.exception))

    def test_a_store_that_keeps_no_system_tree_claims_nothing(self) -> None:
        """Even when an anchor in it is made from the base: nothing here made that sandbox."""
        other = open_mos_store(Path(self._dir.name) / "other.sqlite3")
        other.replace_documents_efficient(tenant_id=TENANT, replacements=[
            (None, provision.anchor_document(HOME, "loose", BASE))])
        self.assertEqual(provision.claim_numbering(other), ())
        self.assertEqual(fr.claimed_namespace(HOME, "loose"), "")
        self.assertEqual(provision.claim_numbering(other, msn_id=HOME), ((HOME, "loose"),),
                         "named, an instance's sandboxes are looked at whoever keeps a system tree")

    def test_the_local_host_opens_over_a_store_that_is_not_there_yet(self) -> None:
        if importlib.util.find_spec("flask") is None:
            # Importing the module succeeds without Flask; making the app is what needs it.
            self.skipTest("the local host needs Flask (micyte[ui])")
        from micyte.ui.local_host import create_local_app

        missing = Path(self._dir.name) / "not_yet.sqlite3"
        create_local_app(str(missing))
        self.assertFalse(missing.exists(), "opening the page made a store")
        self.assertEqual([pair for pair in fr.registered_instance_namespaces() if pair[0] == HOME], [])


class AStoreMadeFromAnotherDraft(_Store):
    """The same table with one field somewhere else: what a draft is allowed to become."""

    def setUp(self) -> None:
        super().setUp()
        table = json.loads(Path(msl.__file__).with_name("base.json").read_text(encoding="utf-8"))
        moved = table["rows"][-1]
        layer, group, iteration = moved["address"].split("-")
        moved["address"] = f"{layer}-{group}-{int(iteration) + 1}"
        self.other = msl.read_base(table)
        self.assertNotEqual(msl.version_hash(self.other), msl.version_hash(BASE))
        with mock.patch.object(msl, "load_base", return_value=self.other):
            provision.init_store(self.path, title="Home", draft_base=True, now=1000)
            self.seat = provision.enrol(open_mos_store(self.path), sandbox="climate",
                                        title="Hall", now=1001)
        self.forget()
        self.store = open_mos_store(self.path)

    def test_its_tree_is_not_read_and_the_refusal_says_why(self) -> None:
        with self.assertRaises(system_tree.AnotherBase) as refused:
            system_tree.load(self.store, BASE)
        said = str(refused.exception)
        for digest in (msl.version_hash(self.other), msl.version_hash(BASE)):
            self.assertIn(digest.split(":")[1][:8], said)
        self.assertIsInstance(refused.exception, system_tree.SystemTreeError,
                              "the doors that already say a tree cannot be read say this one")
        for door in (provision.parties, provision.held_library):
            with self.assertRaises(system_tree.AnotherBase):
                door(self.store)
        with self.assertRaises(system_tree.AnotherBase):
            provision.enrol(self.store, sandbox="climate", title="Second", now=1002)

    def test_it_reads_with_the_base_it_was_made_from(self) -> None:
        self.assertIsNotNone(system_tree.load(self.store, self.other).tree.seat(self.seat.node))

    def test_none_of_its_sandboxes_is_claimed(self) -> None:
        self.assertEqual(provision.claim_numbering(self.store), ())
        self.assertEqual(fr.claimed_namespace(HOME, "climate"), "")

    def test_a_call_to_it_is_answered_unknown_base(self) -> None:
        answer = Engine.open(self.path).call(
            Call("read", Target(self.seat.node, "cursor")), sender=Sender(self.seat.node),
            grants=lambda held, who: ())
        self.assertEqual(answer.status, UNKNOWN_BASE)

    def test_the_refusal_is_what_the_anchor_says_and_nothing_else(self) -> None:
        """Why the anchor's own record is what is asked. The field this other draft moved
        is one the tree's rows do not use, so the rows read under either table: with the
        record gone nothing says another base, and a log written under the other draft
        would have its cells named by this one. A core sandbox that was not made from a
        base at all says nothing either: it is read in the numbering the registry knows
        its pair by, and a tree written in another numbering is refused at the first row
        that does not say what that numbering's reader asks of it."""
        anchor_id = self.store.anchor_document_id(
            tenant_id=TENANT, sandbox=system_tree.CORE_SANDBOX, msn_id=HOME)
        anchor = self.store.read_authoritative_document(tenant_id=TENANT, document_id=anchor_id)
        silent = dataclasses.replace(anchor, document_metadata={"role": "sandbox_anchor"})
        self.store.replace_document_content(
            tenant_id=TENANT, document_id=anchor_id, updated_document=silent)
        # Nobody has claimed the pair, so its name answers: an older numbering, which
        # keeps the name a sandbox is stored under at another address than the base does.
        self.assertNotEqual(fr.address_in(fr.SYSTEM, "name"), fr.address_in(fr.MSL, "name"))
        with self.assertRaises(system_tree.SystemTreeError) as unread:
            system_tree.load(self.store, BASE)
        self.assertNotIsInstance(unread.exception, system_tree.AnotherBase)
        self.assertEqual(str(unread.exception),
                         "the row of 1-4-1 does not say what a sandbox names, and only that")
        fr.register_instance_namespace(HOME, system_tree.CORE_SANDBOX, fr.MSL)
        self.assertIsNotNone(system_tree.load(self.store, BASE).tree.seat(self.seat.node))


if __name__ == "__main__":
    unittest.main()
