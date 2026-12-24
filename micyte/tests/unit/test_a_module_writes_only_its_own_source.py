"""A module's grant is its own source and nothing else; a manager's is its sandbox.

``docs/standards/mpi/system-tree.md`` §7, through the door with the standard's default
grants. A thermostat (a manager, at ``1-4-3``) runs the climate sandbox; two thermometers
(modules, at ``1-4-3-1`` and ``1-4-3-2``) each own one document of it; a rain gauge sits in
another sandbox.

A sandbox's anchor and its tree have no node until the instance gives them an address
(§4). The tests that hold what no call changes give them one first (``_Home.address``).

Also held: an answer does not say what exists. To a party that is not the instance, a node
that is not there and a node it may not touch are both *refused*.
"""

from __future__ import annotations

import contextlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from micyte.core import instance_baseline as baseline
from micyte.core import msl
from micyte.core.datum_semantics.engine import IDENTITY_POLICY_TOKEN
from micyte.core.mpi import (
    DONE,
    MALFORMED,
    NO_SUCH_DATUM,
    REFUSED,
    UNKNOWN_BASE,
    UNKNOWN_NODE,
    Call,
    Cite,
    Datum,
    Profile,
    Target,
    TupleEdit,
    check_of,
)
from micyte.domains import system_tree
from micyte.domains.system_tree import minting, seats
from micyte.domains.system_tree.rows import SEATS_DOCUMENT
from micyte.engine import Engine, provision
from micyte.engine.calls import Sender
from micyte.engine.local_domain import system_tree as tree_writes
from micyte.ports.datum_write_policy.contracts import DatumWriteGrant

BASE = msl.load_base()
MOMENT, KELVIN = BASE.field("instant"), BASE.field("temperature")
BLANK = Datum(tuples=((MOMENT, ""), (KELVIN, "")))
INSTANCE, THERMOSTAT, HALL, PORCH = (1,), (1, 4, 3), (1, 4, 3, 1), (1, 4, 3, 2)
SYSTEM, LIBRARY, GARDEN, GAUGE = (1, 4, 1), (1, 4, 2), (1, 4, 4), (1, 4, 4, 1)
THE_BASE, ITS_VERSION = (1, 4, 2, 1), (1, 4, 2, 1, 1)


#: What this file's tests claim in the process's field registry, undone when it is done.
_CLAIMS = contextlib.ExitStack()


def setUpModule() -> None:
    """What a test tells the field registry is told to the process: a store made here says
    which numbering each of its sandboxes speaks. It is kept to this file's tests."""
    from micyte.core.datum_ops import field_registry

    _CLAIMS.enter_context(field_registry.instance_namespaces_isolated())


def tearDownModule() -> None:
    _CLAIMS.close()


def default_grants(held, who):
    return seats.default_grants(held.tree, who, msn_id=held.msn_id)


class _Home(unittest.TestCase):
    def setUp(self) -> None:
        env = mock.patch.dict(os.environ, {IDENTITY_POLICY_TOKEN: "mss_binary_v4"})
        env.start()
        self.addCleanup(env.stop)
        tmp = tempfile.TemporaryDirectory(prefix="micyte_grants_")
        self.addCleanup(tmp.cleanup)
        made = provision.init_store(Path(tmp.name) / "home.sqlite3", title="Home",
                                    draft_base=True, now=1000)
        self.engine = Engine.open(made.path)
        store = self.engine.store
        provision.enrol(store, sandbox="climate", title="Thermostat", manager=True)
        self.assertEqual(provision.enrol(store, sandbox="climate", title="Hall").node, HALL)
        self.assertEqual(provision.enrol(store, sandbox="climate", title="Porch").node, PORCH)
        self.assertEqual(provision.enrol(store, sandbox="garden", title="Rain gauge").node, GAUGE)
        self.cite = Cite((), made.library, check_of(made.library_hash))
        for module in (HALL, PORCH, GAUGE):
            self.assertEqual(self.say(module, Call("write", Target(None, "run", "4-2-1", 3),
                                                   None, BLANK)), DONE)

    def ask(self, sender, call: Call):
        return self.engine.call(call, sender=Sender(sender), grants=default_grants, now=7000)

    def say(self, sender, call: Call) -> int:
        return self.ask(sender, call).status

    def tree(self):
        return system_tree.load(self.engine.store, BASE).tree

    def address(self, sandbox: tuple[int, ...], name: str) -> tuple[int, ...]:
        """Give the document ``name`` of the sandbox at ``sandbox`` an address, as the
        instance does when something outside the sandbox is to name it."""
        store = self.engine.store
        held = system_tree.load(store, BASE)
        tree, source = minting.mint(held.tree, sandbox, title=name, name=name)
        store.replace_documents_efficient(
            tenant_id=system_tree.TENANT, replacements=tree_writes.replacements(held, tree))
        return source.path


class AModule(_Home):
    def test_it_reads_writes_edits_and_deletes_in_its_own_document(self) -> None:
        self.assertEqual(self.say(HALL, Call("edit", Target(None, "cursor"), None,
                                             Datum(tuples=((MOMENT, 5), (KELVIN, 29315))))), DONE)
        read = self.ask(HALL, Call("read", Target(None, "one", "4-2-1")))
        self.assertEqual((read.status, read.datums[0].tuples), (DONE, ((MOMENT, 5), (KELVIN, 29315))))
        self.assertEqual(self.say(HALL, Call("delete", Target(None, "one", "4-2-3"))), DONE)
        self.assertEqual(self.say(HALL, Call("read", Target(None, "one", "4-2-3"))), NO_SUCH_DATUM)

    def test_it_touches_no_other_document(self) -> None:
        elsewhere = (PORCH, GAUGE, THE_BASE, ITS_VERSION,
                     self.address(THERMOSTAT, "anchor"),
                     self.address(THERMOSTAT, baseline.LCL_DOCUMENT),
                     self.address(SYSTEM, baseline.LCL_DOCUMENT),
                     self.address(SYSTEM, SEATS_DOCUMENT))
        for where in elsewhere:
            for call in (Call("read", Target(where, "one", "4-2-1")),
                         Call("read", Target(where, "cursor")),
                         Call("write", Target(where, "one", "4-2-4"), None, BLANK),
                         Call("edit", Target(where, "one", "4-2-1"), None, TupleEdit(1, 1)),
                         Call("delete", Target(where, "one", "4-2-3"))):
                self.assertEqual(self.say(HALL, call), REFUSED, (where, call.verb))
        porch = self.ask(PORCH, Call("read", Target(None, "run", "4-2-1", 3)))
        self.assertEqual(porch.datums, (BLANK, BLANK, BLANK), "and nothing of it was changed")

    def test_it_is_not_told_what_exists(self) -> None:
        there_but_closed = self.say(HALL, Call("read", Target(PORCH, "cursor")))
        not_there = self.say(HALL, Call("read", Target((1, 4, 3, 9), "cursor")))
        self.assertEqual((there_but_closed, not_there), (REFUSED, REFUSED))
        self.assertEqual(self.say(INSTANCE, Call("read", Target((1, 4, 3, 9), "cursor"))),
                         UNKNOWN_NODE, "the instance is told")

    def test_it_states_its_own_profile_and_nobody_elses(self) -> None:
        mine = Profile(self.cite, 0, "Hall thermometer")
        self.assertEqual(self.say(HALL, Call("write", Target(), None, mine)), DONE)
        self.assertEqual(self.ask(HALL, Call("read")).profile, mine)
        again = Profile(self.cite, 1, "Hall, restated")
        self.assertEqual(self.say(HALL, Call("write", Target(), None, again)), DONE)
        self.assertEqual(self.ask(HALL, Call("read")).profile, again)
        for where in (THERMOSTAT, PORCH, INSTANCE, GAUGE):
            self.assertEqual(self.say(HALL, Call("write", Target(where), None, mine)), REFUSED, where)
            self.assertEqual(self.say(HALL, Call("read", Target(where))), REFUSED, where)

    def test_it_does_not_retire_itself_or_anything_else(self) -> None:
        for where in (None, PORCH, THERMOSTAT):
            self.assertEqual(self.say(HALL, Call("delete", Target(where))), REFUSED, where)
        self.assertTrue(self.tree().live(HALL))


class AManager(_Home):
    def test_it_acts_on_every_source_of_its_sandbox_and_on_no_other(self) -> None:
        self.assertEqual(self.say(THERMOSTAT, Call("edit", Target(PORCH, "cursor"), None,
                                                   TupleEdit(1, 28000))), DONE)
        self.assertEqual(self.ask(THERMOSTAT, Call("read", Target(PORCH, "one", "4-2-1")))
                         .datums[0].tuples[1], (KELVIN, 28000))
        self.assertEqual(self.say(THERMOSTAT, Call("read", Target(GAUGE, "cursor"))), REFUSED)
        self.assertEqual(self.say(THERMOSTAT, Call("read", Target(THE_BASE, "one", KELVIN))),
                         REFUSED, "the library is not its sandbox")
        tree = self.address(SYSTEM, baseline.LCL_DOCUMENT)
        self.assertEqual(self.say(THERMOSTAT, Call("read", Target(tree, "one", "4-1-1"))),
                         REFUSED, "nor is the instance's own")

    def test_it_relays_for_a_module_below_it_and_the_call_is_the_modules(self) -> None:
        relayed = Call("edit", Target(None, "cursor"), HALL, TupleEdit(1, 29400))
        self.assertEqual(self.say(THERMOSTAT, relayed), DONE)
        self.assertEqual(self.ask(HALL, Call("read", Target(None, "one", "4-2-1")))
                         .datums[0].tuples[1], (KELVIN, 29400))
        self.assertEqual(self.say(THERMOSTAT, Call("read", Target(PORCH, "cursor"), HALL)),
                         REFUSED, "relayed, it has the module's grants and not the manager's")
        self.assertEqual(self.say(THERMOSTAT, Call("read", Target(None, "cursor"), GAUGE)), REFUSED)

    def test_it_changes_a_modules_profile_and_retires_it(self) -> None:
        moved = Profile(self.cite, 0, "Hall (moved upstairs)")
        self.assertEqual(self.say(THERMOSTAT, Call("edit", Target(HALL), None, moved)), DONE)
        self.assertEqual(self.ask(HALL, Call("read")).profile, moved)
        self.assertEqual(self.say(THERMOSTAT, Call("delete", Target(HALL))), DONE)
        tree = self.tree()
        self.assertEqual((tree.node(HALL).retired, tree.live(HALL)), (7000, False))
        self.assertEqual(self.say(HALL, Call("read", Target(None, "cursor"))), REFUSED)
        self.assertEqual(self.say(THERMOSTAT, Call("read", Target(HALL, "cursor"))), REFUSED,
                         "a retired node is not acted on, by anyone but the instance")
        self.assertEqual(self.say(THERMOSTAT, Call("delete", Target())), REFUSED,
                         "it does not retire itself")

    def test_retiring_keeps_the_row_the_ordinal_and_the_document(self) -> None:
        self.assertEqual(self.say(THERMOSTAT, Call("delete", Target(HALL))), DONE)
        store = self.engine.store
        self.assertTrue(store.document_id_for(tenant_id=system_tree.TENANT, sandbox="climate",
                                              name="hall"))
        seat = provision.enrol(store, sandbox="climate", title="Hall")
        self.assertEqual(seat.node, (*THERMOSTAT, 3), "one past the highest ordinal ever used")


class TheInstance(_Home):
    def test_it_is_told_what_is_not_there_and_what_holds_no_datum(self) -> None:
        self.assertEqual(self.say(INSTANCE, Call("read", Target((1, 4, 9)))), UNKNOWN_NODE)
        self.assertEqual(self.say(INSTANCE, Call("read", Target(THERMOSTAT, "one", "4-2-1"))),
                         NO_SUCH_DATUM, "a sandbox is not a document")
        # ...and the store is not asked for a document with no name to find that out.
        store = type(self.engine.store)
        real, asked = store.document_id_for, []

        def named(adapter, **how):
            asked.append(how.get("name"))
            return real(adapter, **how)

        with mock.patch.object(store, "document_id_for", autospec=True, side_effect=named):
            for where in (THERMOSTAT, INSTANCE, LIBRARY):
                self.assertEqual(self.say(INSTANCE, Call("read", Target(where, "cursor"))),
                                 NO_SUCH_DATUM, where)
        self.assertTrue(asked, "the control: the door does ask the store for documents by name")
        self.assertLessEqual(set(asked), {*baseline.LOCAL_DOMAIN_NAMES, SEATS_DOCUMENT},
                             "only the documents the instance's tree is kept in were looked up")
        self.assertEqual(self.say(INSTANCE, Call("read", Target(LIBRARY))), NO_SUCH_DATUM,
                         "no party is seated at the library")
        self.assertEqual(self.say(INSTANCE, Call("delete", Target())), REFUSED)

    def test_it_reads_a_version_while_the_document_still_is_that_version(self) -> None:
        version = Target(ITS_VERSION, "one", BASE.field("title"))
        read = self.ask(INSTANCE, Call("read", version))
        self.assertEqual((read.status, read.datums[0].title), (DONE, "title-babelette"))
        self.assertEqual(self.say(INSTANCE, Call("delete", version)), REFUSED,
                         "a version is only read")


class WhatNoGrantReaches(_Home):
    """The same for every caller, the instance included."""

    WRITES = (("write", "one", "4-9-1", Datum(tuples=((MOMENT, 1),))),
              ("write", "one", "3-1-76", Datum(tuples=(("2-1-13", "0"),), title="another field")),
              ("edit", "one", "3-1-75", TupleEdit(0, "1")),
              ("edit", "one", "1-1-4", TupleEdit(0, "0")),
              ("delete", "one", "3-1-75", None))

    def _documents(self) -> dict:
        store = self.engine.store
        return {str(d.document_id): [row.raw for row in d.rows]
                for sandbox in store.sandbox_names(tenant_id=system_tree.TENANT)
                for d in store.read_documents_by_sandbox(tenant_id=system_tree.TENANT, sandbox=sandbox)}

    def test_an_anchor_is_only_read(self) -> None:
        climate, system = self.address(THERMOSTAT, "anchor"), self.address(SYSTEM, "anchor")
        before = self._documents()
        for who, anchor in ((INSTANCE, climate), (THERMOSTAT, climate), (INSTANCE, system),
                            (INSTANCE, THE_BASE)):
            for verb, select, address, body in self.WRITES:
                said = self.say(who, Call(verb, Target(anchor, select, address), None, body))
                self.assertEqual(said, REFUSED, (who, anchor, verb, address))
        self.assertEqual(self._documents(), before)
        field = self.ask(THERMOSTAT, Call("read", Target(climate, "one", KELVIN)))
        self.assertEqual((field.status, field.datums[0].title), (DONE, "kelvin_centi-babelette"))
        self.assertEqual(self.say(HALL, Call("read", Target(climate, "one", KELVIN))), REFUSED,
                         "a module is granted its own source, and the anchor is not that")

    def test_a_sandboxes_tree_is_only_read(self) -> None:
        """A sandbox's anchor denotes exactly the nodes its local domain holds, so a row a
        call wrote into the tree would be a node the anchor does not denote. A tree changes
        through its own verbs, which write the two together."""
        store = self.engine.store

        def first_row(sandbox: str) -> str:
            document = store.read_authoritative_document(
                tenant_id=system_tree.TENANT,
                document_id=store.document_id_for(tenant_id=system_tree.TENANT, sandbox=sandbox,
                                                  name=baseline.LCL_DOCUMENT))
            return str(document.rows[0].datum_address)

        climate, system, garden = (self.address(where, baseline.LCL_DOCUMENT)
                                   for where in (THERMOSTAT, SYSTEM, GARDEN))
        before = self._documents()
        for who, tree, sandbox in ((INSTANCE, climate, "climate"), (THERMOSTAT, climate, "climate"),
                                   (INSTANCE, system, "system"), (INSTANCE, garden, "garden")):
            self.assertEqual(self.tree().node(tree).name, baseline.LCL_DOCUMENT, tree)
            held = first_row(sandbox)
            node = Datum(tuples=((BASE.field("lcl_id"), "1-9"), (BASE.field("title"), "0" * 512),
                                 (BASE.field("lcl_id"), "1-1-1-1")))
            for verb, select, address, body in (
                    *self.WRITES, ("write", "one", "4-3-999", node), ("write", "run", "4-3-999", node),
                    ("edit", "one", held, TupleEdit(0, "1-9")), ("edit", "cursor", "", TupleEdit(0, "1-9")),
                    ("delete", "one", held, None), ("delete", "run", held, None)):
                target = Target(tree, select, address or None, 2 if select == "run" else 1)
                said = self.say(who, Call(verb, target, None, body))
                self.assertEqual(said, REFUSED, (who, tree, verb, select, address))
            root = self.ask(who, Call("read", Target(tree, "one", held)))
            self.assertEqual((root.status, root.datums[0].tuples[0]),
                             (DONE, (BASE.field("lcl_id"), "1")), (who, tree))
        self.assertEqual(self._documents(), before)
        for tree in (climate, system):
            self.assertEqual(self.say(HALL, Call("read", Target(tree, "one", "4-3-1"))), REFUSED,
                             "a module is granted its own source, and the tree is not that")
        self.assertEqual(self.say(THERMOSTAT, Call("read", Target(system, "one", "4-3-1"))), REFUSED,
                         "a manager is granted its own sandbox")

    def test_what_no_call_changes_no_call_retires(self) -> None:
        """Retired, a sandbox's anchor or its tree would still be in the store, read by every
        tool, with the instance's tree saying it is not in use. The same for the document
        that keeps the seats, the library's base, and the version every party cites; and
        for the system sandbox's own node, whose tree the instance's is."""
        given = [self.address(THERMOSTAT, "anchor"), self.address(THERMOSTAT, baseline.LCL_DOCUMENT),
                 self.address(SYSTEM, "anchor"), self.address(SYSTEM, baseline.LCL_DOCUMENT),
                 self.address(SYSTEM, SEATS_DOCUMENT), self.address(GARDEN, baseline.LCL_DOCUMENT)]
        tree = self.tree()
        kept = [n.path for n in tree.nodes if len(n.path) > 3 and (
            tree.node(n.path[:4]).name in ("anchor", baseline.LCL_DOCUMENT, SEATS_DOCUMENT))]
        self.assertEqual(sorted(kept), sorted([*given, THE_BASE, ITS_VERSION]))
        kept.append(SYSTEM)
        before = self._documents()

        def everything(held, who):
            return (DatumWriteGrant(actor_id=seats.actor_id(who, msn_id=held.msn_id)),)

        for where in kept:
            self.assertEqual(self.say(INSTANCE, Call("delete", Target(where))), REFUSED, where)
            granted = self.engine.call(Call("delete", Target(where)), sender=Sender(INSTANCE),
                                       grants=everything)
            self.assertEqual(granted.status, REFUSED, f"{where}: whatever a grant says")
        for where in given[:2]:
            self.assertEqual(self.say(THERMOSTAT, Call("delete", Target(where))), REFUSED, where)
        self.assertEqual((self.tree(), self._documents()), (tree, before))
        # The control: the same two senders do retire what is a party's.
        self.assertEqual(self.say(THERMOSTAT, Call("delete", Target(PORCH))), DONE)
        self.assertEqual(self.say(INSTANCE, Call("delete", Target(GAUGE))), DONE)
        after = self.tree()
        self.assertEqual([n.path for n in after.nodes if n.retired is not None], [PORCH, GAUGE])

    def test_the_document_that_keeps_the_seats_is_only_read(self) -> None:
        """A row written into it by a call would be a party nobody seated."""
        kept = self.address(SYSTEM, SEATS_DOCUMENT)
        before, tree = self._documents(), self.tree()
        seat = Datum(tuples=((BASE.field("lcl_id"), "1-4-9"), (BASE.field("instant"), 1)))
        for verb, select, address, body in (
                ("write", "one", "4-7-11", seat), ("write", "one", "4-2-1", seat),
                ("write", "one", "4-9-1", Datum(tuples=((MOMENT, 1),))),
                ("edit", "one", "4-7-1", TupleEdit(0, "1-4-9")),
                ("edit", "one", "4-7-2", TupleEdit(0, "1")),
                ("delete", "one", "4-7-3", None), ("delete", "run", "4-7-1", None)):
            target = Target(kept, select, address, 2 if select == "run" else 1)
            self.assertEqual(self.say(INSTANCE, Call(verb, target, None, body)), REFUSED, (verb, address))
        self.assertEqual((self._documents(), self.tree()), (before, tree))
        root = self.ask(INSTANCE, Call("read", Target(kept, "one", "4-7-1")))
        self.assertEqual((root.status, root.datums[0].tuples[0]), (DONE, (BASE.field("lcl_id"), "1")))
        self.assertEqual(self.say(THERMOSTAT, Call("read", Target(kept, "one", "4-7-1"))), REFUSED,
                         "and by the instance alone")

    def test_a_version_is_only_read(self) -> None:
        for verb, select, address, body in self.WRITES:
            said = self.say(INSTANCE, Call(verb, Target(ITS_VERSION, select, address), None, body))
            self.assertEqual(said, REFUSED, (verb, address))

    def test_a_version_of_a_log_is_read_while_the_log_still_is_that_version(self) -> None:
        """The instance keeps a source's document as it stands, so a version answers for as
        long as it is the current one (``frame.md`` §14)."""
        from micyte.core.mss.transport import encode_rows

        store = self.engine.store
        held = system_tree.load(store, BASE)
        log = store.read_authoritative_document(
            tenant_id=system_tree.TENANT,
            document_id=store.document_id_for(tenant_id=system_tree.TENANT, sandbox="climate", name="hall"))
        fixed = str(encode_rows((str(row.datum_address), row.raw) for row in log.rows).hash)
        tree, version = minting.mint(held.tree, HALL, title="as first defined", hash=fixed)
        store.replace_documents_efficient(
            tenant_id=system_tree.TENANT, replacements=tree_writes.replacements(held, tree))
        self.assertEqual(version.path, (*HALL, 1))

        at_version = Target(version.path, "one", "4-2-1")
        self.assertEqual(self.ask(HALL, Call("read", at_version)).datums, (BLANK,))
        self.assertEqual(self.say(PORCH, Call("read", at_version)), REFUSED, "it is the hall's")
        for call in (Call("edit", at_version, None, TupleEdit(1, 5)), Call("delete", at_version),
                     Call("write", Target(version.path, "one", "4-2-4"), None, BLANK),
                     Call("edit", Target(version.path, "cursor"), None, TupleEdit(1, 5))):
            self.assertEqual(self.say(HALL, call), REFUSED, call)
            self.assertEqual(self.say(INSTANCE, call), REFUSED, call)
        self.assertEqual(self.say(HALL, Call("edit", Target(None, "cursor"), None, TupleEdit(1, 5))), DONE)
        self.assertEqual(self.say(HALL, Call("read", at_version)), NO_SUCH_DATUM,
                         "the log has moved on, and the version is not what is kept")
        self.assertEqual(self.ask(HALL, Call("read", Target(None, "one", "4-2-1"))).datums[0].tuples[1],
                         (KELVIN, 5))

    def test_the_instance_is_not_retired_and_nobody_retires_itself(self) -> None:
        for who in (INSTANCE, THERMOSTAT, HALL):
            self.assertEqual(self.say(who, Call("delete", Target())), REFUSED, who)
        self.assertEqual(self.say(THERMOSTAT, Call("delete", Target(INSTANCE))), REFUSED)

        def everything(held, who):
            return (DatumWriteGrant(actor_id=seats.actor_id(who, msn_id=held.msn_id)),)

        self.assertEqual(self.engine.call(Call("read", Target(PORCH, "cursor")), sender=Sender(HALL),
                                          grants=everything).status, DONE,
                         "the control: this grant does open what the default closes")
        granted = self.engine.call(Call("delete", Target()), sender=Sender(HALL), grants=everything)
        self.assertEqual(granted.status, REFUSED, "whatever a grant says")
        self.assertTrue(all(self.tree().live(n) for n in (INSTANCE, THERMOSTAT, HALL)))


class AProfile(_Home):
    def test_a_library_the_instance_cannot_check_is_an_unknown_base(self) -> None:
        for cite, kind in ((Cite((), self.cite.node, self.cite.check ^ 1), 0),
                           (Cite((3, 2, 3), self.cite.node, self.cite.check), 0),
                           (Cite((), (*THE_BASE, 2), self.cite.check), 0),
                           (self.cite, 9)):
            said = self.say(HALL, Call("write", Target(), None, Profile(cite, kind, "x")))
            self.assertEqual(said, UNKNOWN_BASE, (cite, kind))
        self.assertEqual(self.say(HALL, Call("read")), NO_SUCH_DATUM, "nothing was stated")

    def test_a_cite_that_names_no_version_is_not_a_call(self) -> None:
        stops_short = Profile(Cite((), THE_BASE, self.cite.check), 0, "x")
        self.assertEqual(self.say(HALL, Call("write", Target(), None, stops_short)), MALFORMED)


if __name__ == "__main__":
    unittest.main()
