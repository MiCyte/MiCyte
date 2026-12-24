"""An edit at the cursor sent twice fills two entries; an edit at an address says one thing
however often it is sent.

``docs/standards/mpi/frame.md`` §6 ("a party that does not listen") and §7. The cursor is
read from the document as it stands: nobody keeps a counter. That is what makes a module's
reading five bytes, and it is also why only a party that reads its answers may use it.

The first class holds the verbs on the pure half (``micyte.core.mpi.apply``): what is
blank, where the cursor is, what a write, an edit and a delete may name. The second holds
the same through the door, on a store, where "changes nothing" means the store was not
written. The third holds that a stored row and a call's datum are one datum.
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
    FULL_OR_OCCUPIED,
    MALFORMED,
    NO_SUCH_DATUM,
    Call,
    Datum,
    Target,
    TupleEdit,
    check_call,
    encode_call,
)
from micyte.core.mpi.apply import active_set, apply, blank, cursor, same
from micyte.core.mpi.rows import NotSayable, datum_of, raw_of
from micyte.domains import system_tree
from micyte.domains.system_tree import seats
from micyte.engine import Engine, provision
from micyte.engine.calls import DOCUMENT_MAX, Sender

BASE = msl.load_base()
MOMENT, KELVIN, NUMBER = BASE.field("instant"), BASE.field("temperature"), BASE.field("number")
BLANK = Datum(tuples=((MOMENT, ""), (KELVIN, "")))
HALL = (1, 4, 3, 1)


#: The lower datums the log's document may reference, wherever the base keeps them.
_HELD = {tuple(int(part) for part in field.split("-")) for field in (MOMENT, KELVIN, NUMBER)}


#: What this file's tests claim in the process's field registry, undone when it is done.
_CLAIMS = contextlib.ExitStack()


def setUpModule() -> None:
    """What a test tells the field registry is told to the process: a store made here says
    which numbering each of its sandboxes speaks. It is kept to this file's tests."""
    from micyte.core.datum_ops import field_registry

    _CLAIMS.enter_context(field_registry.instance_namespaces_isolated())


def tearDownModule() -> None:
    _CLAIMS.close()


def _held(address) -> bool:
    return address in _HELD


def _do(datums, verb, select="one", address=None, count=1, body=None):
    return apply(datums, check_call(Call(verb, Target(None, select, address, count), None, body)),
                 held=_held)


def _log(entries: int = 4) -> dict:
    return _do({}, "write", "run", "4-2-1", entries, BLANK).datums


class TheVerbs(unittest.TestCase):
    def test_blank_is_tuple_bearing_with_every_value_the_empty_text(self) -> None:
        self.assertTrue(blank(BLANK))
        for not_blank in (Datum(tuples=((MOMENT, ""), (KELVIN, 0))),
                          Datum(tuples=((MOMENT, False),)), Datum(tuples=((MOMENT, " "),)),
                          Datum(refs=(MOMENT,)), Datum()):
            self.assertFalse(blank(not_blank), not_blank)

    def test_the_cursor_is_the_first_blank_datum_in_canonical_order(self) -> None:
        datums = {(5, 1, 1): BLANK, (4, 2, 2): BLANK, (4, 2, 1): Datum(tuples=((MOMENT, 1),)),
                  (4, 10, 1): BLANK}
        self.assertEqual(cursor(datums), (4, 2, 2))
        self.assertIsNone(cursor({(4, 2, 1): Datum(tuples=((MOMENT, 1),))}))

    def test_an_edit_at_the_cursor_twice_fills_two_entries(self) -> None:
        datums = _log()
        for _ in range(2):
            datums = _do(datums, "edit", "cursor", body=TupleEdit(1, 29315)).datums
        self.assertEqual([d.tuples[1][1] for _, d in sorted(datums.items())], [29315, 29315, "", ""])
        self.assertEqual(cursor(datums), (4, 2, 3))

    def test_an_edit_at_an_address_twice_is_one_edit(self) -> None:
        once = _do(_log(), "edit", "one", "4-2-3", body=TupleEdit(1, 29315))
        twice = _do(once.datums, "edit", "one", "4-2-3", body=TupleEdit(1, 29315))
        self.assertEqual((twice.answer.status, twice.datums), (DONE, None), "nothing to write")

    def test_true_is_not_one(self) -> None:
        datums = _do(_log(), "edit", "one", "4-2-1", body=TupleEdit(1, 1)).datums
        changed = _do(datums, "edit", "one", "4-2-1", body=TupleEdit(1, True))
        self.assertIsNotNone(changed.datums)
        self.assertIs(changed.datums[(4, 2, 1)].tuples[1][1], True)
        self.assertFalse(same(Datum(tuples=((MOMENT, 1),)), Datum(tuples=((MOMENT, True),))))

    def test_a_write_names_the_next_free_iteration_and_no_other(self) -> None:
        datums = _log()
        for address, count in (("4-2-1", 1), ("4-2-4", 1), ("4-2-6", 1), ("4-2-3", 4)):
            out = _do(datums, "write", "run" if count > 1 else "one", address, count, BLANK)
            self.assertEqual((out.answer.status, out.datums), (FULL_OR_OCCUPIED, None), address)
        self.assertEqual(len(_do(datums, "write", "run", "4-2-5", 2, BLANK).datums), 6)
        self.assertEqual(len(_do(datums, "write", "one", "4-7-1", body=BLANK).datums), 5)

    def test_a_write_past_the_room_is_refused_before_anything_is_built(self) -> None:
        huge = check_call(Call("write", Target(None, "run", "4-2-5", 2 ** 32 - 10), None, BLANK))
        out = apply(_log(), huge, held=_held, room=100)
        self.assertEqual((out.answer.status, out.datums), (FULL_OR_OCCUPIED, None))

    def test_a_reference_names_a_datum_that_is_there_in_a_lower_layer(self) -> None:
        nowhere = Datum(tuples=(("3-1-9", 1),))
        self.assertEqual(_do(_log(), "write", "one", "4-2-5", body=nowhere).answer.status,
                         NO_SUCH_DATUM)
        upward = Datum(refs=("4-2-1",))
        datums = {**_log(), (3, 9, 1): BLANK}
        at_cursor = apply(datums, check_call(Call("edit", Target(None, "cursor"), None, upward)),
                          held=_held)
        self.assertEqual(at_cursor.answer.status, MALFORMED, "the cursor is at layer 3 here")
        own = _do(_log(), "write", "one", "5-0-1", body=Datum(refs=("4-2-1", "4-2-2")))
        self.assertEqual(own.answer.status, DONE, "a document's own lower datums count")

    def test_an_edit_or_a_read_of_what_is_not_there_is_no_such_datum(self) -> None:
        datums = _log()
        for verb, select, address, count, body in (
                ("edit", "one", "4-2-9", 1, TupleEdit(0, 1)), ("edit", "one", "4-2-1", 1, TupleEdit(2, 1)),
                ("read", "one", "4-2-5", 1, None), ("read", "run", "4-2-3", 3, None),
                ("delete", "one", "4-2-5", 1, None), ("read", "one", "9-9-1", 1, None)):
            out = _do(datums, verb, select, address, count, body)
            self.assertEqual((out.answer.status, out.datums), (NO_SUCH_DATUM, None), (verb, address))

    def test_a_delete_names_the_last_of_its_group_and_nothing_still_referenced(self) -> None:
        datums = _log()
        self.assertEqual(_do(datums, "delete", "one", "4-2-2").answer.status, FULL_OR_OCCUPIED)
        self.assertEqual(_do(datums, "delete", "run", "4-2-1", 3).answer.status, FULL_OR_OCCUPIED)
        self.assertEqual(sorted(_do(datums, "delete", "run", "4-2-3", 2).datums),
                         [(4, 2, 1), (4, 2, 2)])
        self.assertEqual(_do(datums, "delete", "run", "4-2-1", 4).datums, {})
        held_up = {**datums, (5, 0, 1): Datum(refs=("4-2-4",))}
        self.assertEqual(_do(held_up, "delete", "one", "4-2-4").answer.status, FULL_OR_OCCUPIED)

    def test_a_full_document_has_no_cursor(self) -> None:
        datums = _log(2)
        for _ in range(2):
            datums = _do(datums, "edit", "cursor", body=TupleEdit(0, 1)).datums
        for verb, body in (("edit", TupleEdit(0, 2)), ("read", None)):
            out = _do(datums, verb, "cursor", body=body)
            self.assertEqual((out.answer.status, out.datums), (FULL_OR_OCCUPIED, None))

    def test_a_read_of_the_cursor_answers_under_its_address(self) -> None:
        answer = _do(_log(), "read", "cursor").answer
        self.assertEqual((answer.target.select, answer.target.address, answer.datums),
                         ("one", "4-2-1", (BLANK,)))

    def test_the_active_set_is_what_a_layer_references_as_it_stands(self) -> None:
        datums = _log()
        self.assertEqual(active_set(datums, 4), [MOMENT, KELVIN])
        self.assertEqual(active_set(datums, 5), [])
        wider = _do(datums, "edit", "one", "4-2-1",
                    body=Datum(tuples=((NUMBER, 3), (KELVIN, 1)))).datums
        self.assertEqual(active_set(wider, 4), [NUMBER, MOMENT, KELVIN])


class ThroughTheDoor(unittest.TestCase):
    def setUp(self) -> None:
        env = mock.patch.dict(os.environ, {IDENTITY_POLICY_TOKEN: "mss_binary_v4"})
        env.start()
        self.addCleanup(env.stop)
        tmp = tempfile.TemporaryDirectory(prefix="micyte_cursor_")
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "home.sqlite3"
        provision.init_store(self.db, title="Home", draft_base=True, now=1000)
        self.engine = Engine.open(self.db)
        provision.enrol(self.engine.store, sandbox="climate", title="Thermostat", manager=True)
        self.assertEqual(provision.enrol(self.engine.store, sandbox="climate", title="Hall").node, HALL)
        self.assertEqual(self.say(Call("write", Target(None, "run", "4-2-1", 4), None, BLANK)), DONE)

    def ask(self, call: Call, *, frame: bool = False, table=None):
        grants = lambda held, who: seats.default_grants(held.tree, who, msn_id=held.msn_id)  # noqa: E731
        if frame:
            return self.engine.call_frame(encode_call(call, active_set=table), sender=Sender(HALL),
                                          grants=grants)
        return self.engine.call(call, sender=Sender(HALL), grants=grants)

    def say(self, call: Call, **how) -> int:
        return self.ask(call, **how).status

    def temperatures(self) -> list:
        return [d.tuples[1][1] for d in self.ask(Call("read", Target(None, "run", "4-2-1", 4))).datums]

    def test_twice_at_the_cursor_is_two_entries_and_twice_at_an_address_is_one(self) -> None:
        for _ in range(2):
            self.assertEqual(self.say(Call("edit", Target(None, "cursor"), None,
                                           TupleEdit(1, 29315)), frame=True), DONE)
        self.assertEqual(self.temperatures(), [29315, 29315, "", ""])
        at_address = Call("edit", Target(None, "one", "4-2-4"), None, TupleEdit(1, 30000))
        self.assertEqual(self.say(at_address, frame=True), DONE)
        written = self.db.read_bytes()
        self.assertEqual(self.say(at_address, frame=True), DONE)
        self.assertEqual(self.db.read_bytes(), written, "the second one wrote nothing")
        self.assertEqual(self.temperatures(), [29315, 29315, "", 30000])

    def test_a_write_sent_again_is_full_or_occupied_and_writes_nothing(self) -> None:
        written = self.db.read_bytes()
        again = Call("write", Target(None, "run", "4-2-1", 4), None, BLANK)
        self.assertEqual(self.say(again, frame=True), FULL_OR_OCCUPIED)
        self.assertEqual(self.say(again), FULL_OR_OCCUPIED)
        self.assertEqual(self.db.read_bytes(), written)

    def test_a_frame_that_writes_no_table_is_read_against_the_stored_one(self) -> None:
        reading = Datum(tuples=((MOMENT, 1796774400), (KELVIN, 29315)))
        indexed = Call("edit", Target(None, "cursor"), None, reading)
        self.assertLess(len(encode_call(indexed, active_set=[MOMENT, KELVIN])),
                        len(encode_call(indexed)), "the table is what the frame saves")
        self.assertEqual(self.say(indexed, frame=True, table=[MOMENT, KELVIN]), DONE)
        self.assertEqual(self.ask(Call("read", Target(None, "one", "4-2-1"))).datums, (reading,))

    def test_at_the_cursor_of_a_full_document_the_answer_is_full_not_malformed(self) -> None:
        for _ in range(4):
            self.assertEqual(self.say(Call("edit", Target(None, "cursor"), None, TupleEdit(0, 1))), DONE)
        reading = Call("edit", Target(None, "cursor"), None,
                       Datum(tuples=((MOMENT, 2), (KELVIN, 3))))
        self.assertEqual(self.say(reading, frame=True, table=[MOMENT, KELVIN]), FULL_OR_OCCUPIED)
        self.assertEqual(self.say(Call("edit", Target(None, "cursor"), None, TupleEdit(0, 9)),
                                  frame=True), FULL_OR_OCCUPIED)

    def test_one_call_cannot_make_more_than_the_document_holds(self) -> None:
        too_many = Call("write", Target(None, "run", "4-2-5", DOCUMENT_MAX), None, BLANK)
        self.assertEqual(self.say(too_many, frame=True), FULL_OR_OCCUPIED)
        self.assertEqual(self.temperatures(), ["", "", "", ""])

    def test_a_row_no_call_can_say_is_never_touched(self) -> None:
        """A document that holds a row MPI cannot carry keeps it, byte for byte, and the
        door does not guess at its value group's numbering."""
        import dataclasses

        from micyte.core.datum_documents import AuthoritativeDatumDocumentRow as Row

        store = self.engine.store
        document_id = store.document_id_for(tenant_id=system_tree.TENANT, sandbox="climate", name="hall")
        document = store.read_authoritative_document(tenant_id=system_tree.TENANT, document_id=document_id)
        odd = Row(datum_address="4-2-5", raw=[["4-2-5", f"rf.{MOMENT}", 1.5, f"rf.{KELVIN}", None], ["odd"]])
        store.replace_document_content(
            tenant_id=system_tree.TENANT, document_id=document_id,
            updated_document=dataclasses.replace(document, rows=(*document.rows, odd)))
        self.assertEqual(self.say(Call("read", Target(None, "one", "4-2-5"))), NO_SUCH_DATUM)
        self.assertEqual(self.say(Call("write", Target(None, "one", "4-2-5"), None, BLANK)),
                         FULL_OR_OCCUPIED)
        self.assertEqual(self.say(Call("delete", Target(None, "one", "4-2-4"))), FULL_OR_OCCUPIED)
        self.assertEqual(self.say(Call("edit", Target(None, "cursor"), None, TupleEdit(1, 7))), DONE)
        after = store.read_authoritative_document(
            tenant_id=system_tree.TENANT,
            document_id=store.document_id_for(tenant_id=system_tree.TENANT, sandbox="climate", name="hall"))
        self.assertEqual([r.raw for r in after.rows if r.datum_address == "4-2-5"], [odd.raw])


class ARowIsADatum(unittest.TestCase):
    DATUMS = (
        BLANK,
        Datum(tuples=((MOMENT, -1), (KELVIN, 0), (NUMBER, True), (NUMBER, False),
                      (NUMBER, 2 ** 70), (NUMBER, -(2 ** 64)), (KELVIN, "Café 日本 🌱"))),
        Datum(tuples=((MOMENT, "007"),), title=""), Datum(tuples=((MOMENT, 1),), title="a title"),
        Datum(refs=("4-2-1", "4-2-1"), title="a pair"), Datum(refs=(MOMENT,)), Datum(),
        Datum(title="titled, and nothing else"),
    )

    def test_a_datum_written_as_a_row_reads_back_as_itself(self) -> None:
        for datum in self.DATUMS:
            back = datum_of("5-9-1", raw_of("5-9-1", datum))
            self.assertTrue(same(back, datum), datum)
            self.assertEqual(back.title, datum.title)

    def test_it_survives_the_store(self) -> None:
        with mock.patch.dict(os.environ, {IDENTITY_POLICY_TOKEN: "mss_binary_v4"}), \
                tempfile.TemporaryDirectory(prefix="micyte_rows_") as tmp:
            from micyte.core.datum_documents import AuthoritativeDatumDocumentRow as Row

            made = provision.init_store(Path(tmp) / "s.sqlite3", title="x", draft_base=True)
            store = Engine.open(made.path).store
            rows = tuple(Row(datum_address=f"5-9-{k}", raw=raw_of(f"5-9-{k}", datum))
                         for k, datum in enumerate(self.DATUMS, start=1))
            written = provision.sandbox_document(made.msn_id, "library", "kinds", rows, role="test")
            store.replace_documents_efficient(tenant_id=system_tree.TENANT,
                                              replacements=[(None, written)])
            read = store.read_authoritative_document(tenant_id=system_tree.TENANT,
                                                     document_id=str(written.document_id))
            for row, datum in zip(read.rows, self.DATUMS, strict=True):
                self.assertTrue(same(datum_of(str(row.datum_address), row.raw), datum), datum)

    def test_a_row_a_call_cannot_carry_is_refused_not_read_as_something_near_it(self) -> None:
        for raw in ([["4-2-1", f"rf.{MOMENT}", 1, f"rf.{KELVIN}"]],              # a reference with no value
                    [["4-2-1", f"rf.{MOMENT}", 1.5]],                         # a fraction
                    [["4-2-1", f"rf.{MOMENT}", None]],
                    [["4-2-1", "rf.4-2-9", 1]],                            # not a lower layer
                    [["4-2-1", "title", 1]], [[]], "text", [["4-2-1", f"rf.{MOMENT}", [1]]]):
            with self.assertRaises(NotSayable, msg=raw):
                datum_of("4-2-1", raw)

    def test_a_rudiments_row_reads_as_mss_reads_it(self) -> None:
        datum = datum_of("0-0-1", [["0-0-1", "~", "0-0-0"], ["time-ordinal-position"]])
        self.assertEqual((datum.refs, datum.tuples, datum.title), ((), (), "time-ordinal-position"))


if __name__ == "__main__":
    unittest.main()
