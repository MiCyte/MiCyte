"""A call from a sender with no seat is refused and changes nothing.

``docs/standards/mpi/system-tree.md`` §7: nothing writes until it is seated. The door
(``micyte.engine.calls``) is handed who the transport proved the sender to be and never
reads it from the call, so the cases here are every way of not being a seat: nobody, a node
that holds no seat, a node that is not there, a seat that was retired, a seat under a
sandbox that was. Each is answered *refused*, and the store is byte for byte what it was.

And the host's grants are the only grants: handed none, the door refuses the instance too.
"""

from __future__ import annotations

import contextlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from micyte.core import msl
from micyte.core.datum_semantics.engine import IDENTITY_POLICY_TOKEN
from micyte.core.mpi import (
    DONE,
    REFUSED,
    Call,
    Cite,
    Datum,
    Profile,
    Target,
    TupleEdit,
    check_of,
    encode_call,
)
from micyte.domains import system_tree
from micyte.domains.system_tree import seats
from micyte.engine import Engine, provision
from micyte.engine.calls import Sender
from micyte.ports.datum_write_policy.contracts import DatumWriteGrant

BASE = msl.load_base()
MOMENT, KELVIN = BASE.field("instant"), BASE.field("temperature")
BLANK = Datum(tuples=((MOMENT, ""), (KELVIN, "")))
THERMOSTAT, HALL, GAUGE = (1, 4, 3), (1, 4, 3, 1), (1, 4, 4, 1)
LIBRARY, THE_BASE = (1, 4, 2), (1, 4, 2, 1)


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


class Unseated(unittest.TestCase):
    def setUp(self) -> None:
        env = mock.patch.dict(os.environ, {IDENTITY_POLICY_TOKEN: "mss_binary_v4"})
        env.start()
        self.addCleanup(env.stop)
        tmp = tempfile.TemporaryDirectory(prefix="micyte_unseated_")
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "home.sqlite3"
        made = provision.init_store(self.db, title="Home", draft_base=True, now=1000)
        self.engine = Engine.open(self.db)
        provision.enrol(self.engine.store, sandbox="climate", title="Thermostat", manager=True)
        self.assertEqual(provision.enrol(self.engine.store, sandbox="climate", title="Hall").node, HALL)
        provision.enrol(self.engine.store, sandbox="garden", title="Rain gauge")
        self.cite = Cite((), made.library, check_of(made.library_hash))
        self.calls = (
            Call("write", Target(HALL, "run", "4-2-1", 3), None, BLANK),
            Call("write", Target(HALL), None, Profile(self.cite, 0, "Mine now")),
            Call("edit", Target(HALL, "cursor"), None, TupleEdit(1, 29315)),
            Call("delete", Target(HALL)),
            Call("read", Target(HALL, "cursor")),
        )

    def _state(self) -> tuple:
        store = self.engine.store
        held = system_tree.load(store, BASE)
        document = store.document_id_for(tenant_id=system_tree.TENANT, sandbox="climate", name="hall")
        return (self.db.read_bytes(), held.tree, document)

    def _refused(self, sender: Sender | None, grants=default_grants) -> None:
        before = self._state()
        for call in self.calls:
            for answer in (self.engine.call(call, sender=sender, grants=grants),
                           self.engine.call_frame(encode_call(call), sender=sender, grants=grants)):
                self.assertEqual((answer.status, answer.target), (REFUSED, None), call)
        self.assertEqual(self._state(), before, "a refused call changed the store")

    def test_nobody(self) -> None:
        self._refused(None)

    def test_a_node_that_holds_no_seat(self) -> None:
        self._refused(Sender(THE_BASE))           # the library's base: a source, not a party
        self._refused(Sender((*THE_BASE, 1)))     # the version of it: never a seat
        self._refused(Sender(LIBRARY))            # the library sandbox
        self._refused(Sender((1, 4, 1)))          # the system sandbox: the instance sits at 1

    def test_a_node_of_the_tree_that_is_nobodys_address(self) -> None:
        self._refused(Sender((1, 4)))             # the branch that holds the sandboxes
        self._refused(Sender((1, 3)))             # the system sandbox's own objects
        self._refused(Sender((1, 1, 5)))          # its name
        self._refused(Sender(()))

    def test_a_node_that_is_not_there(self) -> None:
        self._refused(Sender((1, 4, 9)))
        self._refused(Sender((*THERMOSTAT, 9)))
        self._refused(Sender((2,)))

    def test_a_seat_that_was_retired(self) -> None:
        said = self.engine.call(Call("delete", Target(HALL)), sender=Sender(THERMOSTAT),
                                grants=default_grants, now=5000)
        self.assertEqual(said.status, DONE)
        self.assertEqual(system_tree.load(self.engine.store, BASE).tree.node(HALL).retired, 5000)
        self._refused(Sender(HALL))

    def test_a_seat_under_a_sandbox_that_was_retired(self) -> None:
        said = self.engine.call(Call("delete", Target(THERMOSTAT)), sender=Sender((1,)),
                                grants=default_grants)
        self.assertEqual(said.status, DONE)
        self._refused(Sender(HALL))
        self._refused(Sender(THERMOSTAT))

    def test_a_seat_in_another_sandbox(self) -> None:
        self._refused(Sender(GAUGE))

    def test_the_actor_a_call_names_is_believed_only_below_its_sender(self) -> None:
        """A module that says it is its manager, and a gauge that says it is the hall."""
        before = self._state()
        for sender, actor in ((Sender(HALL), THERMOSTAT), (Sender(GAUGE), HALL),
                              (Sender(THERMOSTAT), GAUGE),
                              (Sender(THERMOSTAT), (*THERMOSTAT, 9)),   # below it, and not there
                              (Sender((1,)), THE_BASE)):                # below it, and no seat
            call = Call("write", Target(HALL, "run", "4-2-1", 3), actor, BLANK)
            said = self.engine.call(call, sender=sender, grants=default_grants)
            self.assertEqual(said.status, REFUSED, (sender, actor))
        self.assertEqual(self._state(), before)

    def test_with_no_grant_from_the_host_even_the_instance_is_refused(self) -> None:
        self._refused(Sender((1,)), grants=lambda held, who: ())
        self._refused(Sender(HALL), grants=lambda held, who: ())

    def test_a_grant_does_not_make_a_seat(self) -> None:
        """A host that grants anything to anyone still seats nobody: steps 1 and 2 are the
        door's, and are decided before the host's grants are asked for."""
        def everything(held, who):
            return (DatumWriteGrant(actor_id=seats.actor_id(who, msn_id=held.msn_id)),)

        other = self.engine.call(Call("read", Target(GAUGE, "one", "4-2-1")), sender=Sender(HALL),
                                 grants=everything)
        self.assertEqual(other.status, 4, "the control: this grant opens another sandbox "
                                          "(the gauge's document is there, and empty)")
        for sender in (None, Sender(THE_BASE), Sender(LIBRARY), Sender((1, 4, 9)),
                       Sender((*THERMOSTAT, 9)), Sender((1, 4))):
            self._refused(sender, grants=everything)
        # relayed for a node below the sender that holds no seat, or is not there
        before = self._state()
        for sender, actor in ((THERMOSTAT, (*THERMOSTAT, 9)), ((1,), THE_BASE), ((1,), LIBRARY)):
            call = Call("write", Target(HALL, "run", "4-2-1", 3), actor, BLANK)
            self.assertEqual(self.engine.call(call, sender=Sender(sender), grants=everything).status,
                             REFUSED, actor)
        self.assertEqual(self._state(), before)
        retired = self.engine.call(Call("delete", Target(HALL)), sender=Sender(THERMOSTAT),
                                   grants=default_grants)
        self.assertEqual(retired.status, DONE)
        self._refused(Sender(HALL), grants=everything)
        # ...and a retired seat does not send to a node that is still there, either.
        elsewhere = Call("read", Target(GAUGE, "one", "4-2-1"))
        self.assertEqual(self.engine.call(elsewhere, sender=Sender(HALL), grants=everything).status,
                         REFUSED)
        self.assertEqual(self.engine.call(elsewhere, sender=Sender(THERMOSTAT), grants=everything).status,
                         4, "the control: its manager, still seated, is let through by this grant")

    def test_the_same_calls_from_the_seat_itself_are_done(self) -> None:
        """The control: these calls are refused above for who sent them, not for what
        they are."""
        mine = [Call(c.verb, Target(None, c.target.select, c.target.address, c.target.count),
                     None, c.body) for c in self.calls if c.verb != "delete"]
        statuses = [self.engine.call(call, sender=Sender(HALL), grants=default_grants).status
                    for call in mine]
        self.assertEqual(statuses, [DONE] * len(mine))


if __name__ == "__main__":
    unittest.main()
