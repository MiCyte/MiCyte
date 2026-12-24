"""A named action is decided at the door a call is decided at, and only then performed.

``micyte.engine.calls.act`` takes an action a page asks for by name (``rename_node``),
decides it as a call is decided (the sender holds a seat; the sandbox is this instance's;
the gate every writer asks grants it, judged against the tool that declares the action),
and hands it to the table that performs it (``micyte.engine.actions``). Held here, over a
store made as ``python -m micyte.ui init`` and ``enrol`` make one:

* the instance edits the tree of its sandbox, and the tree it reads back holds the edit;
* a manager, a module, a node that holds no seat, a retired seat and nobody at all are each
  refused, and a refused action changes no byte of the store;
* what a sender may do is the HOST's word (its grants), never the door's own opinion of a
  rank: with no grant the instance itself is refused, and a seat the host grants acts;
* the gate is asked about the tool that declares the action and its kind of document;
* the store is one instance's: a body that names another is refused;
* what a body cannot say: which sandbox was judged, whose glyph library is read;
* each way an action is not performed has its own answer, and a sentence where the door
  has one to give.
"""

from __future__ import annotations

import contextlib
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from micyte.core import msl
from micyte.core.datum_semantics.engine import IDENTITY_POLICY_TOKEN
from micyte.core.mpi import DONE, LATER, MALFORMED, REFUSED, UNKNOWN_NODE, Call, Target
from micyte.domains import system_tree
from micyte.domains.system_tree import seats
from micyte.engine import Engine, actions, calls, provision
from micyte.engine.calls import UNWRITABLE, Acted, Sender
from micyte.ports.datum_write_policy.contracts import DatumWriteGrant

BASE = msl.load_base()
INSTANCE, THERMOSTAT, HALL = (1,), (1, 4, 3), (1, 4, 3, 1)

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


def nothing_granted(held, who):
    return ()


class _Home(unittest.TestCase):
    def setUp(self) -> None:
        env = mock.patch.dict(os.environ, {IDENTITY_POLICY_TOKEN: "mss_binary_v4"})
        env.start()
        self.addCleanup(env.stop)
        tmp = tempfile.TemporaryDirectory(prefix="micyte_acts_")
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "home.sqlite3"
        provision.init_store(self.db, title="Home", draft_base=True, now=1000)
        self.engine = Engine.open(self.db)
        provision.enrol(self.engine.store, sandbox="climate", title="Thermostat", manager=True)
        self.assertEqual(
            provision.enrol(self.engine.store, sandbox="climate", title="Hall").node, HALL)
        provision.enrol(self.engine.store, sandbox="garden", title="Rain gauge")
        self.msn = system_tree.load(self.engine.store, BASE).msn_id

    def act(self, name: str, body: dict | None = None, *, sender: Sender | None = Sender(INSTANCE),
            grants=default_grants, **more: str) -> Acted:
        return self.engine.act(name, {"sandbox_id": "climate", **(body or {})},
                               sender=sender, grants=grants, **more)

    def branches(self, sandbox: str = "climate") -> dict[str, str]:
        """The sandbox's tree as the store holds it now: each node's label by its address."""
        from micyte.agro.doc_lib import LclBuilder
        from micyte.core.instance_baseline import LCL_DOCUMENT

        store = self.engine.store
        document_id = store.document_id_for(tenant_id=system_tree.TENANT, sandbox=sandbox,
                                            name=LCL_DOCUMENT)
        document = store.read_authoritative_document(tenant_id=system_tree.TENANT,
                                                     document_id=document_id)
        builder = LclBuilder(list(document.rows))
        return {node: label for (_, label), node in builder.child_label_to_node.items()}


class TheInstanceActs(_Home):
    def test_it_adds_a_branch_and_the_tree_holds_it(self) -> None:
        self.assertNotIn("rooms", self.branches().values())
        said = self.act("define_root_type", {"label": "Rooms"})
        self.assertEqual(said.status, DONE, said.said)
        self.assertTrue(said.answer["ok"] and said.answer["created"], said.answer)
        self.assertEqual(self.branches()[said.answer["node"]], "rooms")
        # ...in the sandbox it named, and in no other.
        self.assertNotIn("rooms", self.branches("garden").values())

    def test_it_names_renames_and_deletes_a_node(self) -> None:
        branch = self.act("define_root_type", {"label": "Rooms"}).answer["node"]
        child = self.act("define_type", {"parent_node": branch, "label": "Bedroom"})
        self.assertEqual(child.status, DONE, child.said)
        renamed = self.act("rename_node", {"node": branch, "label": "Upstairs"})
        self.assertEqual((renamed.status, renamed.answer["label"]), (DONE, "upstairs"))
        self.assertEqual(self.branches()[branch], "upstairs")
        gone = self.act("delete_node", {"node": branch, "descendants": "delete",
                                        "confirm": "upstairs"})
        self.assertEqual((gone.status, gone.answer["ok"]), (DONE, True), gone.answer)
        self.assertNotIn(branch, self.branches())
        self.assertNotIn("bedroom", self.branches().values())

    def test_a_verb_that_refuses_is_answered_in_the_verbs_own_words(self) -> None:
        # The door performed it: what the verb then says of a node that is not there is
        # the verb's answer, not the door's.
        before = self.db.read_bytes()
        said = self.act("rename_node", {"node": "9-9", "label": "x"})
        self.assertEqual(said.status, DONE)
        self.assertEqual(said.answer, {"ok": False, "error": "9-9 is not a defined lcl node"})
        self.assertEqual(self.db.read_bytes(), before)

    def test_a_body_that_names_this_instance_is_its_own(self) -> None:
        said = self.act("define_root_type", {"label": "Rooms", "msn_id": self.msn})
        self.assertEqual(said.status, DONE, said.said)


class WhoIsRefused(_Home):
    def _refused(self, sender: Sender | None, grants=default_grants, *,
                 status: int = REFUSED) -> None:
        before = self.db.read_bytes()
        for name, body in (("define_root_type", {"label": "Rooms"}),
                           ("rename_node", {"node": "1-3", "label": "Things"}),
                           ("delete_node", {"node": "1-3", "descendants": "delete",
                                            "confirm": "objects"}),
                           ("create_document", {"title": "Notes", "kind": "text"})):
            said = self.act(name, body, sender=sender, grants=grants)
            self.assertEqual((said.status, said.answer), (status, None), name)
        self.assertEqual(self.db.read_bytes(), before, "a refused action changed the store")

    def test_nobody(self) -> None:
        self._refused(None)

    def test_a_manager_and_a_module_by_what_a_seat_is_granted(self) -> None:
        # A seat is granted the documents of its own node, through MPI. A tree is the
        # instance's to arrange.
        self._refused(Sender(THERMOSTAT))
        self._refused(Sender(HALL))

    def test_a_node_that_holds_no_seat_or_is_not_there(self) -> None:
        # The library, its base and the version of it (seated nowhere); two that are not
        # there; the branch itself; a node of the tree that is no sandbox's; nobody.
        for node in ((1, 4, 2), (1, 4, 2, 1), (1, 4, 2, 1, 1), (1, 4, 9), (1, 4, 3, 9),
                     (1, 4), (1, 3), ()):
            with self.subTest(node=node):
                self._refused(Sender(node))

    def test_a_seat_that_was_retired(self) -> None:
        retired = self.engine.call(Call("delete", Target(HALL)), sender=Sender(THERMOSTAT),
                                   grants=default_grants)
        self.assertEqual(retired.status, DONE)
        everything = lambda held, who: (DatumWriteGrant(  # noqa: E731
            actor_id=seats.actor_id(who, msn_id=held.msn_id)),)
        self._refused(Sender(HALL), grants=everything)

    def test_with_no_grant_from_the_host_even_the_instance_is_refused(self) -> None:
        self._refused(Sender(INSTANCE), grants=nothing_granted)

    def test_a_grant_for_another_tool_another_sandbox_or_another_action_is_not_this_one(self) -> None:
        def only(**narrowed):
            return lambda held, who: (DatumWriteGrant(
                actor_id=seats.actor_id(who, msn_id=held.msn_id),
                **{key: frozenset({value}) for key, value in narrowed.items()}),)

        for narrowed in ({"tool_ids": "mpi"}, {"sandbox_ids": "garden"},
                         {"document_kinds": "note"}, {"actions": "save_note"}):
            with self.subTest(granted=narrowed):
                self._refused(Sender(INSTANCE), grants=only(**narrowed))

    def test_a_seat_the_host_grants_acts(self) -> None:
        # The door has no opinion of a rank: it asks the gate, and the gate reads the
        # host's grants.
        def granted(held, who):
            return (DatumWriteGrant(actor_id=seats.actor_id(who, msn_id=held.msn_id),
                                    tool_ids=frozenset({"lcl_editor"}),
                                    sandbox_ids=frozenset({"climate"})),)

        said = self.act("define_root_type", {"label": "Rooms"}, sender=Sender(THERMOSTAT),
                        grants=granted)
        self.assertEqual(said.status, DONE, said.said)
        self.assertIn("rooms", self.branches().values())
        # ...in the sandbox it was granted, and not in its neighbour.
        elsewhere = self.engine.act("define_root_type", {"sandbox_id": "garden", "label": "Orchard"},
                                    sender=Sender(THERMOSTAT), grants=granted)
        self.assertEqual(elsewhere.status, REFUSED)
        self.assertNotIn("orchard", self.branches("garden").values())


class WhatTheGateIsAsked(_Home):
    def test_the_tool_that_declares_the_action_and_its_kind_of_document(self) -> None:
        asked = []
        real = calls.require_datum_write

        def recording(request, *, grants):
            asked.append((request, tuple(grants)))
            return real(request, grants=grants)

        with mock.patch.object(calls, "require_datum_write", recording):
            self.act("define_root_type", {"label": "Rooms"})
            self.act("save_note", {"name": "x", "text": "y"})
        (first, grants), (second, _) = asked
        self.assertEqual((first.actor_id, first.tool_id, first.sandbox_id, first.document_kind,
                          first.action),
                         (f"operator:{self.msn}", "lcl_editor", "climate", "lcl_type",
                          "define_root_type"))
        self.assertEqual((second.document_kind, second.action), ("note", "save_note"))
        self.assertEqual(grants, default_grants(system_tree.load(self.engine.store, BASE), INSTANCE))

    def test_an_action_no_tool_declares_is_refused(self) -> None:
        before = self.db.read_bytes()
        with mock.patch.object(calls, "_declared", lambda name: None):
            said = self.act("define_root_type", {"label": "Rooms"})
        self.assertEqual(said.status, REFUSED)
        self.assertIn("no tool declares define_root_type", said.said)
        self.assertEqual(self.db.read_bytes(), before)


class WhatABodyCannotSay(_Home):
    def test_another_instance(self) -> None:
        before = self.db.read_bytes()
        for other in ("3-2-3-17-99-1", "0-0-0-0-0-0-0-0-0-1", "local"):
            with self.subTest(msn_id=other):
                said = self.act("define_root_type", {"label": "Rooms", "msn_id": other})
                self.assertEqual((said.status, said.answer), (REFUSED, None))
                self.assertEqual(said.said,
                                 "this store is one instance's, and the action names another")
        self.assertEqual(self.db.read_bytes(), before)

    def test_a_sandbox_other_than_the_one_that_was_judged(self) -> None:
        # The verb is handed the sandbox the door judged, and the instance the store is.
        seen = {}

        def performing(store, name, body, **passed):
            seen.update(passed, name=name, body=dict(body))
            return {"ok": True}

        # Whatever else the body names, under the names a page might use for a sandbox.
        elsewhere = {"sandbox": "garden", "sandbox_filter": "garden", "sandbox_name": "garden"}
        with mock.patch.object(actions, "perform", performing):
            said = self.act("rename_node", {"node": "1-3", "label": "x", **elsewhere},
                            glyph_owner="the-hosts")
        self.assertEqual(said.status, DONE)
        self.assertEqual({key: seen[key] for key in ("sandbox_id", "msn_id", "glyph_owner", "name")},
                         {"sandbox_id": "climate", "msn_id": self.msn, "glyph_owner": "the-hosts",
                          "name": "rename_node"})

    def test_a_sandbox_this_instance_does_not_keep(self) -> None:
        before = self.db.read_bytes()
        for sandbox, sentence in (("nowhere", "this instance has no sandbox named 'nowhere'"),
                                  ("", "the action names no sandbox"),
                                  ("Climate", "this instance has no sandbox named 'Climate'")):
            with self.subTest(sandbox=sandbox):
                said = self.engine.act("define_root_type", {"sandbox_id": sandbox, "label": "x"},
                                       sender=Sender(INSTANCE), grants=default_grants)
                self.assertEqual((said.status, said.said), (UNKNOWN_NODE, sentence))
        # A seat is not told which sandboxes there are.
        said = self.engine.act("define_root_type", {"sandbox_id": "nowhere", "label": "x"},
                               sender=Sender(THERMOSTAT), grants=default_grants)
        self.assertEqual((said.status, said.said), (REFUSED, ""))
        self.assertEqual(self.db.read_bytes(), before)


class HowAnActionIsNotPerformed(_Home):
    def test_a_name_this_package_does_not_perform(self) -> None:
        for name in ("apply", "", None, "save_ag_profile"):
            with self.subTest(name=name):
                said = self.act(name, {"label": "x"})
                self.assertEqual(said.status, MALFORMED)
                self.assertIn("is performed here", said.said)

    def test_a_body_that_is_not_one(self) -> None:
        for body in (None, [], "sandbox_id=climate", 7):
            with self.subTest(body=body):
                said = self.engine.act("define_root_type", body, sender=Sender(INSTANCE),
                                       grants=default_grants)
                self.assertEqual((said.status, said.said),
                                 (UNKNOWN_NODE, "the action names no sandbox"))

    def test_a_body_the_table_cannot_read(self) -> None:
        before = self.db.read_bytes()
        said = self.act("save_instance", {"node": "1", "fields": ["name", "A"]})
        self.assertEqual((said.status, said.said),
                         (MALFORMED, "fields is a mapping of field names to values"))
        said = self.act("file_artifact", {"name": "a.png", "data": "!!"})
        self.assertEqual(said.status, MALFORMED)
        self.assertIn("could not be read as base64", said.said)
        self.assertEqual(self.db.read_bytes(), before)

    def test_a_store_that_keeps_no_system_tree_has_nobody_to_act(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="micyte_acts_bare_")
        self.addCleanup(tmp.cleanup)
        bare = Path(tmp.name) / "bare.sqlite3"
        sqlite3.connect(bare).close()
        everything = lambda held, who: (DatumWriteGrant(actor_id="operator:x"),)  # noqa: E731
        said = Engine.open(bare).act("define_root_type", {"sandbox_id": "climate", "label": "x"},
                                     sender=Sender(INSTANCE), grants=everything)
        self.assertEqual((said.status, said.said), (
            UNKNOWN_NODE, "this store keeps no system tree, so nobody is seated in it to act"))

    def test_an_instance_the_host_names_that_keeps_none_here(self) -> None:
        # The host says whose store this is; the door does not go looking for another.
        before = self.db.read_bytes()
        said = self.act("define_root_type", {"label": "Rooms"}, msn_id="0-0-0-0-0-0-0-0-0-9")
        self.assertEqual((said.status, said.said), (
            UNKNOWN_NODE, "0-0-0-0-0-0-0-0-0-9 keeps no system tree in this store"))
        self.assertEqual(self.db.read_bytes(), before)

    def test_a_store_that_changed_underneath_says_send_it_again(self) -> None:
        from micyte.adapters.sql.datum_store import UnknownPriorDocumentIdError

        def raising(*_, **__):
            raise UnknownPriorDocumentIdError("gone")

        with mock.patch.object(actions, "perform", raising):
            said = self.act("define_root_type", {"label": "Rooms"})
        self.assertEqual(said.status, LATER)
        self.assertIn("may be sent again", said.said)

    def test_a_tree_that_cannot_be_compiled_is_named_and_nothing_is_promised(self) -> None:
        from micyte.core.structures.samras.validation import InvalidSamrasStructure

        def raising(*_, **__):
            raise InvalidSamrasStructure("child ordinals are not contiguous under 1-3")

        with mock.patch.object(actions, "perform", raising):
            said = self.act("define_root_type", {"label": "Rooms"})
        self.assertEqual(said.status, UNWRITABLE)
        self.assertNotIn(said.status, range(0, 8), "not a status of the wire")
        self.assertEqual(said.said, "climate's tree cannot be written as it stands (child "
                                    "ordinals are not contiguous under 1-3); nothing was written")

    def test_one_action_at_a_time_and_the_door_is_free_afterwards(self) -> None:
        held = []

        def performing(*_, **__):
            held.append(calls._DOOR.locked())
            return {"ok": True}

        with mock.patch.object(actions, "perform", performing):
            self.act("define_root_type", {"label": "Rooms"})
        self.assertEqual(held, [True])
        self.assertFalse(calls._DOOR.locked())
        # ...and after a verb that raised something the door does not answer for.
        with mock.patch.object(actions, "perform", mock.Mock(side_effect=RuntimeError("x"))), \
                self.assertRaises(RuntimeError):
            self.act("define_root_type", {"label": "Rooms"})
        self.assertFalse(calls._DOOR.locked())


if __name__ == "__main__":
    unittest.main()
