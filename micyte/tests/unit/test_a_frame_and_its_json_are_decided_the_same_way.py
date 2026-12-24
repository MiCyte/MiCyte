"""A call is decided the same way whichever spelling it arrives in.

``docs/standards/mpi/frame.md`` §9: the two spellings are one call. The door reads a frame
in two steps (its head, then, once the sender is let in, its body against the table the
document holds) and a JSON call in one, so there are two paths to keep equal. Here one
conversation is held twice, in two stores made the same way: once as packed frames and once
as JSON. Every answer is the same answer, and the two stores end holding the same documents
under the same ids.

A frame's answer is also carried as bits. It is compared after its own round trip, so what
a module receives is what a script would have read.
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
    Answer,
    Call,
    Cite,
    Datum,
    Profile,
    Target,
    TupleEdit,
    answer_from_json,
    answer_to_json,
    call_from_json,
    call_to_json,
    check_of,
    decode_answer,
    encode_answer,
    encode_call,
    pack,
    unpack,
)
from micyte.domains import system_tree
from micyte.domains.system_tree import seats
from micyte.engine import Engine, provision
from micyte.engine.calls import Sender

BASE = msl.load_base()
MOMENT, KELVIN, NUMBER = BASE.field("instant"), BASE.field("temperature"), BASE.field("number")
BLANK = Datum(tuples=((MOMENT, ""), (KELVIN, "")))
INSTANCE, THERMOSTAT, HALL, PORCH = (1,), (1, 4, 3), (1, 4, 3, 1), (1, 4, 3, 2)
THE_BASE = (1, 4, 2, 1)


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


def conversation(cite: Cite) -> list[tuple[tuple[int, ...] | None, Call, int]]:
    """(who sends it, the call, the status the standard gives): what is done, what is
    refused, and each way of being wrong that the door answers with its own status."""
    elsewhere = Profile(Cite((), cite.node, cite.check ^ 1), 0, "x")
    return [
        (HALL, Call("read"), 4),                                     # no profile stated yet
        (HALL, Call("write", Target(), None, Profile(cite, 0, "Hall thermometer")), 0),
        (HALL, Call("write", Target(), None, elsewhere), 2),         # a library it cannot check
        (HALL, Call("read"), 0),
        (HALL, Call("edit", Target(None, "cursor"), None, TupleEdit(1, 29315)), 6),  # no log yet
        (HALL, Call("write", Target(None, "run", "4-2-1", 5), None, BLANK), 0),
        (HALL, Call("write", Target(None, "run", "4-2-1", 5), None, BLANK), 6),      # sent again
        (HALL, Call("read", Target(None, "cursor")), 0),
        (HALL, Call("edit", Target(None, "cursor"), None, Datum(refs=("4-2-1",))), 5),  # not lower
        (HALL, Call("edit", Target(None, "cursor"), None,
                    Datum(tuples=((MOMENT, 1796774400), (KELVIN, 29315)))), 0),
        (HALL, Call("edit", Target(None, "cursor"), None, TupleEdit(1, 29364)), 0),
        (HALL, Call("edit", Target(None, "one", "4-2-2"), None, TupleEdit(0, 1796775000)), 0),
        (HALL, Call("edit", Target(None, "one", "4-2-2"), None, TupleEdit(0, 1796775000)), 0),
        (HALL, Call("edit", Target(None, "one", "4-2-2"), None, TupleEdit(5, 1)), 4),  # no such tuple
        (HALL, Call("edit", Target(None, "one", "4-2-9"), None, TupleEdit(0, 1)), 4),
        # What the store holds no document to, answered and not raised: a title past 64
        # characters; two tuples outside value group 2, and one tuple left inside it, in a
        # document that keeps each datum in the group of its tuple count.
        (HALL, Call("write", Target(None, "one", "4-2-6"), None,
                    Datum(tuples=((MOMENT, 1), (KELVIN, 2)), title="t" * 65)), 5),
        (HALL, Call("write", Target(None, "one", "4-3-1"), None,
                    Datum(tuples=((MOMENT, 1), (KELVIN, 2)))), 5),
        (HALL, Call("edit", Target(None, "one", "4-2-1"), None, Datum(tuples=((KELVIN, 2),))), 5),
        (HALL, Call("write", Target(None, "one", "4-2-6"), None,
                    Datum(tuples=((MOMENT, -5), (KELVIN, True)), title="Café 日本")), 0),
        (HALL, Call("write", Target(None, "one", "4-1-1"), None,
                    Datum(tuples=((NUMBER, 2 ** 70),))), 0),
        (HALL, Call("write", Target(None, "one", "5-0-1"), None, Datum(refs=("4-2-1", "4-2-2"))), 0),
        (HALL, Call("write", Target(None, "one", "5-0-2"), None, Datum(refs=("4-9-1",))), 4),
        (HALL, Call("write", Target(None, "one", "4-3-1"), None, Datum(tuples=(("3-1-9", 1),))), 4),
        (HALL, Call("read", Target(None, "run", "4-2-1", 6)), 0),
        (HALL, Call("read", Target(None, "run", "4-2-1", 7)), 4),
        (HALL, Call("read", Target(None, "one", "5-0-1")), 0),
        (HALL, Call("delete", Target(None, "one", "4-2-2")), 6),     # not the last of its group
        (HALL, Call("delete", Target(None, "one", "4-2-6")), 0),
        (HALL, Call("read", Target(PORCH, "cursor")), 1),            # not its own
        (HALL, Call("read", Target((1, 4, 7), "cursor")), 1),        # not there, and not told so
        (HALL, Call("edit", Target(None, "cursor"), THERMOSTAT, TupleEdit(1, 1)), 1),
        (HALL, Call("delete", Target()), 1),                         # itself
        (PORCH, Call("write", Target(None, "run", "4-2-1", 2), None, BLANK), 0),
        (THERMOSTAT, Call("edit", Target(PORCH, "cursor"), None, TupleEdit(1, 28000)), 0),
        (THERMOSTAT, Call("edit", Target(None, "cursor"), PORCH, TupleEdit(1, 28100)), 0),
        (THERMOSTAT, Call("edit", Target(None, "cursor"), PORCH, TupleEdit(1, 28200)), 6),  # full
        (THERMOSTAT, Call("read", Target(PORCH, "run", "4-2-1", 2)), 0),
        (THERMOSTAT, Call("write", Target(), None, Profile(cite, 0, "Thermostat")), 0),
        (THERMOSTAT, Call("edit", Target(PORCH), None, Profile(cite, 0, "Porch, renamed")), 0),
        (THERMOSTAT, Call("read", Target(THE_BASE, "one", BASE.field("title"))), 1),   # the library's
        (INSTANCE, Call("read", Target(THE_BASE, "one", BASE.field("title"))), 0),
        (INSTANCE, Call("read", Target((*THE_BASE, 1), "one", BASE.field("title"))), 0),
        (INSTANCE, Call("read", Target((1, 4, 9))), 3),
        (INSTANCE, Call("read", Target(THERMOSTAT, "one", "4-2-1")), 4),
        (None, Call("read", Target(HALL, "cursor")), 1),             # nobody
        (THE_BASE, Call("read", Target(HALL, "cursor")), 1),         # a node that is no seat
        (THERMOSTAT, Call("delete", Target(PORCH)), 0),
        (PORCH, Call("read", Target(None, "cursor")), 1),            # retired
        (THERMOSTAT, Call("delete", Target(PORCH)), 1),              # and not retired twice
    ]


class OneConversationTwice(unittest.TestCase):
    def setUp(self) -> None:
        env = mock.patch.dict(os.environ, {IDENTITY_POLICY_TOKEN: "mss_binary_v4"})
        env.start()
        self.addCleanup(env.stop)
        tmp = tempfile.TemporaryDirectory(prefix="micyte_spellings_")
        self.addCleanup(tmp.cleanup)
        self.engines = []
        for name in ("frames", "json"):
            made = provision.init_store(Path(tmp.name) / f"{name}.sqlite3", title="Home",
                                        draft_base=True, now=1000)
            engine = Engine.open(made.path)
            provision.enrol(engine.store, sandbox="climate", title="Thermostat", manager=True, now=1001)
            provision.enrol(engine.store, sandbox="climate", title="Hall", now=1002)
            provision.enrol(engine.store, sandbox="climate", title="Porch", now=1003)
            self.engines.append(engine)
        self.cite = Cite((), made.library, check_of(made.library_hash))

    @staticmethod
    def _documents(engine) -> dict:
        store = engine.store
        held = {}
        for sandbox in store.sandbox_names(tenant_id=system_tree.TENANT):
            for document in store.read_documents_by_sandbox(tenant_id=system_tree.TENANT, sandbox=sandbox):
                held[str(document.document_id)] = [row.raw for row in document.rows]
        return held

    def test_every_answer_is_the_same_and_so_are_the_stores(self) -> None:
        by_frame, by_json = self.engines
        met = set()
        for step, (who, call, status) in enumerate(conversation(self.cite)):
            sender = None if who is None else Sender(who)
            framed = by_frame.call_frame(unpack(pack(encode_call(call))), sender=sender,
                                         grants=default_grants, now=2000 + step)
            spelled = by_json.call(call_from_json(call_to_json(call)), sender=sender,
                                   grants=default_grants, now=2000 + step)
            received = decode_answer(unpack(pack(encode_answer(framed))))
            read = answer_from_json(answer_to_json(spelled))
            self.assertEqual(answer_to_json(received), answer_to_json(read), (step, who, call))
            # The control: two paths that were wrong the same way would agree.
            self.assertEqual(framed.status, status, (step, who, call))
            met.add(status)
        self.assertEqual(self._documents(by_frame), self._documents(by_json))
        self.assertEqual(met, set(range(7)),
                         "the conversation meets every status this door gives but 'later'")

    def _with_a_log(self):
        (engine, _) = self.engines
        made = engine.call(Call("write", Target(None, "run", "4-2-1", 3), None, BLANK),
                           sender=Sender(HALL), grants=default_grants)
        self.assertEqual(made.status, 0)
        return engine

    def test_a_datum_the_store_will_not_hold_is_answered_malformed_and_nothing_is_written(self) -> None:
        """The store keeps rules of its own for every document (a title's length, the value
        group a datum of so many tuples sits in). The door answers its refusal; it does not
        raise it, and it is still there for the next call."""
        engine = self._with_a_log()
        before = self._documents(engine)
        two = ((MOMENT, 1), (KELVIN, 2))
        refused = (
            Call("write", Target(None, "one", "4-2-4"), None, Datum(tuples=two, title="t" * 65)),
            Call("write", Target(None, "one", "4-3-1"), None, Datum(tuples=two)),
            Call("write", Target(None, "run", "4-3-1", 2), None, Datum(tuples=two)),
            Call("write", Target(None, "one", "4-2-4"), None, Datum(tuples=((KELVIN, 2),))),
            Call("edit", Target(None, "one", "4-2-1"), None, Datum(tuples=((KELVIN, 2),))),
            Call("edit", Target(None, "cursor"), None, Datum(tuples=((KELVIN, 2),))),
            Call("edit", Target(None, "one", "4-2-1"), None, Datum()),
        )
        for call in refused:
            with self.subTest(call=call):
                self.assertEqual(engine.call(call, sender=Sender(HALL), grants=default_grants),
                                 Answer(5))
                self.assertEqual(engine.call_frame(encode_call(call), sender=Sender(HALL),
                                                   grants=default_grants), Answer(5))
        self.assertEqual(self._documents(engine), before, "nothing was written")
        # The controls: the same calls with what the store does hold are done.
        held = (
            Call("write", Target(None, "one", "4-2-4"), None, Datum(tuples=two, title="t" * 64)),
            Call("write", Target(None, "one", "4-1-1"), None, Datum(tuples=((KELVIN, 2),))),
            Call("edit", Target(None, "one", "4-2-1"), None, Datum(tuples=((KELVIN, 2), (MOMENT, 1)))),
        )
        for call in held:
            self.assertEqual(engine.call(call, sender=Sender(HALL), grants=default_grants).status, 0, call)

    def test_a_documents_first_datums_say_which_value_groups_it_keeps(self) -> None:
        """The rule is the store's, and it holds a document to it once the document keeps
        it: one with no layer-4 datum yet has not said."""
        (engine, _) = self.engines
        two = Datum(tuples=((MOMENT, 1), (KELVIN, 2)))
        first = engine.call(Call("write", Target(None, "one", "4-3-1"), None, two),
                            sender=Sender(PORCH), grants=default_grants)
        self.assertEqual(first.status, 0, "an empty document: its first datum sets the convention")
        again = engine.call(Call("write", Target(None, "one", "4-3-2"), None, two),
                            sender=Sender(PORCH), grants=default_grants)
        self.assertEqual(again.status, 0)

    def test_a_frame_cut_short_or_padded_is_malformed(self) -> None:
        engine = self._with_a_log()
        for sender, node in ((Sender(HALL), None), (Sender(THERMOSTAT), HALL), (Sender(INSTANCE), HALL)):
            whole = encode_call(Call("edit", Target(node, "cursor"), None, TupleEdit(1, 29315)))
            for bits in (whole[:-3], whole + "1", whole + "0" * 8):
                answer = engine.call_frame(bits, sender=sender, grants=default_grants)
                self.assertEqual(answer, Answer(5), (bits, sender))
        read = engine.call(Call("read", Target(None, "run", "4-2-1", 3)), sender=Sender(HALL),
                           grants=default_grants)
        self.assertEqual(read.datums, (BLANK, BLANK, BLANK), "and none of them wrote")

    def test_a_head_that_cannot_be_read_is_malformed_whoever_sent_it(self) -> None:
        """Nothing of the instance is said by it: no store is read to give this answer."""
        (engine, _) = self.engines
        whole = encode_call(Call("edit", Target(HALL, "cursor"), None, TupleEdit(1, 1)))
        for bits in ("", "1" * 9, whole[:12], "x", "0101"):
            for sender in (None, Sender(HALL), Sender((1, 4, 9))):
                with mock.patch.object(system_tree, "load", side_effect=AssertionError("read")):
                    self.assertEqual(engine.call_frame(bits, sender=sender, grants=default_grants),
                                     Answer(5), (bits, sender))

    def test_a_frame_from_nobody_is_refused_before_its_body_is_read(self) -> None:
        """Refused, not malformed: the body a stranger sent is not examined."""
        engine = self._with_a_log()
        whole = encode_call(Call("edit", Target(HALL, "cursor"), None, TupleEdit(1, 1)))
        body_cut = whole[:-3]
        self.assertEqual(engine.call_frame(body_cut, sender=Sender(HALL), grants=default_grants),
                         Answer(5), "the control: to its own seat this frame is malformed")
        for sender in (None, Sender(THE_BASE), Sender(PORCH), Sender((1, 4, 4)), Sender((1, 4))):
            self.assertEqual(engine.call_frame(body_cut, sender=sender, grants=default_grants),
                             Answer(1), sender)


if __name__ == "__main__":
    unittest.main()
