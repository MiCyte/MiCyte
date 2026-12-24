"""A node's writing is replaced whole, and only a writing is.

``micyte.engine.local_domain.notes``. A node of a local domain can hold a writing: a small
document of the sandbox, named by the address of the slot it hangs on, one row for each
line of text. ``save_note`` replaces the lines of a writing that exists.

Held here, over a store this package makes and with no host:

* the lines given are the lines held afterwards, under the id their content gives, and the
  read model reads them back as the text that was saved;
* a line too long for a cell is wrapped, and saving what was read back changes nothing;
* no text leaves the one row a document must hold;
* what a cell cannot hold is refused with the characters named, and a writing over the
  budget with the overage; neither writes;
* only a slot address names a writing, and a document at one whose rows are not a
  writing's is not replaced;
* a store with no ``text_note`` archetype can say of no document that it is a writing, and
  writes none;
* whose writing it is: the msn given, else the instance in scope; with neither, a sandbox
  name two instances hold is refused, and the refusal names neither of them.
"""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from micyte.core import archetypes as arc
from micyte.core import msl
from micyte.core.datum_documents import AuthoritativeDatumDocumentRow
from micyte.core.datum_ops import field_registry as fr
from micyte.core.datum_ops.datum_resolve import decode_label
from micyte.core.datum_ops.labels import encode_label_bits
from micyte.core.datum_semantics.engine import IDENTITY_POLICY_TOKEN
from micyte.core.document_naming import parse_canonical_document_id
from micyte.core.instance_scope import use_instance
from micyte.domains import system_tree
from micyte.engine import Engine, provision
from micyte.engine.local_domain import notes
from micyte.ports.datum_store import AuthoritativeDatumDocumentRequest
from micyte.tools import note_books

BASE = msl.load_base()
TENANT = system_tree.TENANT
HOME = provision.UNREGISTERED_MSN
#: A second instance. A fixture: no party holds it.
OTHER = "3-2-3-17-99-1-1-1-1-1"
SANDBOX = "garden"
SHED = "shed"
NO_OP = [["4-1-1"]]


def _marker(field: str = "title") -> str:
    """The base's own address for ``field``, read off its table. Not asked of the registry
    by name: a numbering's name is also read as a sandbox's, under an instance in scope."""
    return "rf." + fr.FIELD_ADDRESS[fr.MSL][field]


def _row(address: str, *cells: str, label: str = "") -> AuthoritativeDatumDocumentRow:
    raw = [[address, *cells]]
    if label:
        raw.append([label])
    return AuthoritativeDatumDocumentRow(datum_address=address, raw=raw)


def _line(index: int, text: str) -> AuthoritativeDatumDocumentRow:
    return _row(f"4-1-{index}", _marker(), encode_label_bits(text))


def _writing(msn: str, name: str, *lines: str, sandbox: str = SANDBOX):
    return provision.sandbox_document(
        msn, sandbox, name, tuple(_line(i, text) for i, text in enumerate(lines, start=1)),
        role="fixture")


def _library() -> tuple:
    """A sandbox of archetypes holding the one a writing's rows are: a title, and any
    number more of them."""
    title = _marker()
    return (
        provision.anchor_document(HOME, arc.ARCHETYPE_SANDBOX, BASE),
        provision.sandbox_document(
            HOME, arc.ARCHETYPE_SANDBOX, note_books.NOTE_ARCHETYPE,
            (_row("4-2-1", title, arc.REQUIRED_FILLER, title, arc.OPTIONAL_FILLER,
                  label=note_books.NOTE_ARCHETYPE),),
            role=arc.ROLE_VALUE),
    )


class _Garden(unittest.TestCase):
    """A store made by ``init``; a sandbox of one name that two instances each hold, each
    with a writing at ``1-7``; a sandbox only one of them holds; and the archetype a
    writing's rows are."""

    LIBRARY = True

    def setUp(self) -> None:
        env = mock.patch.dict(os.environ, {IDENTITY_POLICY_TOKEN: "mss_binary_v4"})
        env.start()
        self.addCleanup(env.stop)
        self.enterContext(fr.instance_namespaces_isolated())
        tmp = tempfile.TemporaryDirectory(prefix="micyte_writing_")
        self.addCleanup(tmp.cleanup)
        made = provision.init_store(Path(tmp.name) / "home.sqlite3", title="Home",
                                    draft_base=True, now=1000)
        self.store = Engine.open(made.path).store
        documents = [
            provision.anchor_document(HOME, SANDBOX, BASE),
            _writing(HOME, "1-7", "seven", "more"),
            provision.sandbox_document(HOME, SANDBOX, "1-8", (_row("4-1-1"),), role="fixture"),
            # At a slot address, and not a writing: its row says an instance, not a line.
            provision.sandbox_document(
                HOME, SANDBOX, "1-9", (_row("4-1-1", _marker("msn_id"), "3-2-3-17"),),
                role="fixture"),
            _writing(HOME, "beds", "carrots"),
            provision.anchor_document(OTHER, SANDBOX, BASE),
            _writing(OTHER, "1-7", "theirs"),
            # A sandbox only one instance holds.
            provision.anchor_document(HOME, SHED, BASE),
            _writing(HOME, "1-7", "tools", sandbox=SHED),
        ]
        if self.LIBRARY:
            documents.extend(_library())
        self.store.replace_documents_efficient(
            tenant_id=TENANT, replacements=[(None, document) for document in documents])
        # What a door that opens the store does: a sandbox made from the base is numbered
        # as the base is, for the instance that holds it.
        provision.claim_numbering(self.store)
        provision.claim_numbering(self.store, msn_id=OTHER)

    def id_of(self, name: str, msn: str = HOME, sandbox: str = SANDBOX) -> str:
        return self.store.document_id_for(
            tenant_id=TENANT, sandbox=sandbox, name=name, msn_id=msn)

    def held(self, name: str, msn: str = HOME, sandbox: str = SANDBOX):
        return self.store.read_authoritative_document(
            tenant_id=TENANT, document_id=self.id_of(name, msn, sandbox))

    def lines(self, name: str, msn: str = HOME) -> list[str]:
        return [decode_label(row.raw[0][2]) for row in self.held(name, msn).rows]

    def everything(self) -> list[str]:
        index = self.store.read_document_index(AuthoritativeDatumDocumentRequest(tenant_id=TENANT))
        return [d.document_id for d in index.documents]

    def save(self, text: str, *, name: str = "1-7", msn: str = HOME, sandbox: str = SANDBOX):
        return notes.save_note(self.store, sandbox_id=sandbox, msn_id=msn, name=name, text=text)

    def refused(self, sentence: str, answer: dict, before: list[str]) -> None:
        self.assertEqual(answer, {"ok": False, "error": sentence})
        self.assertEqual(self.everything(), before, "and nothing was written")


class TheLinesGivenAreTheLinesHeld(_Garden):
    def test_a_writing_is_replaced_by_the_text_saved(self) -> None:
        was, theirs, before = self.id_of("1-7"), self.id_of("1-7", OTHER), self.everything()
        text = "first line\n\nsecond paragraph"

        answer = self.save(text)

        now = self.id_of("1-7")
        self.assertEqual(answer, {"ok": True, "name": "1-7", "document_id": now, "lines": 3})
        self.assertNotEqual(now, was, "the id is the content's")
        parsed = parse_canonical_document_id(now)
        self.assertEqual((parsed.msn_id, parsed.sandbox, parsed.name), (HOME, SANDBOX, "1-7"))
        self.assertEqual(self.lines("1-7"), ["first line", "", "second paragraph"])
        self.assertEqual([row.datum_address for row in self.held("1-7").rows],
                         ["4-1-1", "4-1-2", "4-1-3"])
        # One document changed its id, in the place it had; no other was touched.
        self.assertEqual(self.everything(), [now if d == was else d for d in before])
        self.assertEqual(self.id_of("1-7", OTHER), theirs)
        # The read model reads back what was saved.
        with use_instance(HOME):
            library = self.store.read_documents_by_sandbox(
                tenant_id=TENANT, sandbox=arc.ARCHETYPE_SANDBOX)
            read = note_books.note_text(
                self.held("1-7"), sandbox=SANDBOX,
                archetype=arc.registry_for(library).get(note_books.NOTE_ARCHETYPE))
        self.assertEqual(read, text)

    def test_the_document_keeps_everything_but_its_rows(self) -> None:
        was = self.held("1-7")
        self.save("another")
        now = self.held("1-7")
        for kept in ("source_kind", "canonical_name", "tool_id", "is_anchor", "document_metadata"):
            with self.subTest(kept=kept):
                self.assertEqual(getattr(now, kept), getattr(was, kept))

    def test_it_is_one_call_to_the_stores_door_replacing_the_id_the_writing_had(self) -> None:
        was = self.id_of("1-7")
        with mock.patch.object(self.store, "replace_documents_efficient") as door:
            answer = self.save("another")
        self.assertTrue(answer["ok"])
        [call] = door.call_args_list
        self.assertEqual(call.args, ())
        self.assertEqual(sorted(call.kwargs), ["replacements", "tenant_id"])
        self.assertEqual(call.kwargs["tenant_id"], TENANT)
        [(replaced, document)] = call.kwargs["replacements"]
        self.assertEqual(replaced, was)
        self.assertEqual(document.document_id, answer["document_id"])

    def test_a_long_line_is_wrapped_and_saving_what_was_read_back_changes_nothing(self) -> None:
        long = " ".join(["word"] * 30)
        self.assertGreater(len(long), note_books.LINE_CHARS)
        answer = self.save(long)
        stored = self.lines("1-7")
        self.assertEqual(answer["lines"], len(stored))
        self.assertGreater(len(stored), 1)
        self.assertTrue(all(len(line) <= note_books.LINE_CHARS for line in stored))
        self.assertEqual(" ".join(stored), long)
        again = self.save("\n".join(stored))
        self.assertEqual(again["document_id"], answer["document_id"])

    def test_no_text_leaves_the_one_row_a_document_must_hold(self) -> None:
        answer = self.save("")
        self.assertEqual((answer["ok"], answer["lines"]), (True, 0))
        self.assertEqual([row.raw for row in self.held("1-7").rows], [NO_OP])

    def test_a_writing_that_holds_that_one_row_is_written_into(self) -> None:
        answer = self.save("eight", name="1-8")
        self.assertEqual((answer["ok"], answer["lines"]), (True, 1))
        self.assertEqual(self.lines("1-8"), ["eight"])


class WhatIsRefusedWritesNothing(_Garden):
    def test_what_a_cell_cannot_hold_is_refused_with_the_characters_named(self) -> None:
        before = self.everything()
        for text, named in (("tab\there", "'\\t'"), ("café", "'é'")):
            with self.subTest(text=text):
                answer = self.save(text)
                self.assertFalse(answer["ok"])
                self.assertTrue(answer["error"].startswith(f"the note carries {named}, which"),
                                answer["error"])
                self.assertEqual(self.everything(), before)

    def test_a_writing_over_the_budget_is_refused_with_the_overage(self) -> None:
        before = self.everything()
        budget = note_books.NOTE_CHAR_BUDGET
        answer = self.save("x" * (budget + 3))
        self.assertFalse(answer["ok"])
        self.assertTrue(answer["error"].startswith(
            f"this writing is {budget + 3} characters; a note holds at most {budget}. Trim 3,"),
            answer["error"])
        self.assertEqual(self.everything(), before)
        # ... and exactly the budget is held.
        self.assertTrue(self.save(("x" * 63 + "\n") * (budget // 64))["ok"])

    def test_no_sandbox_is_assumed(self) -> None:
        self.refused("no sandbox selected; a note has to be written in someone's shelf",
                     self.save("x", sandbox="  "), self.everything())

    def test_only_a_slot_address_names_a_writing(self) -> None:
        before = self.everything()
        for name in ("beds", "anchor", "lcl_domain", "anthology", "note_1-7", ""):
            with self.subTest(name=name):
                self.refused(
                    f"{name!r} is not a writing — this route rewrites note_* documents and "
                    "local-domain slots only", self.save("x", name=name), before)
        self.assertEqual(
            [notes.is_writing_name(name) for name in ("1-7", " 1-7 ", "2", "beds", "1-7_yes", "")],
            [True, True, True, False, False, False])

    def test_a_slot_that_holds_no_writing_is_not_given_one(self) -> None:
        self.refused(f"{SANDBOX} has no note named '9-9' — write it first",
                     self.save("x", name="9-9"), self.everything())

    def test_a_document_at_a_slot_address_whose_rows_are_not_a_writings_is_not_replaced(self) -> None:
        self.refused(
            "'1-9' holds rows that are not text_note — refusing to replace a document this "
            "surface did not write", self.save("x", name="1-9"), self.everything())

    def test_a_writing_the_index_names_and_the_store_cannot_read_is_said_so(self) -> None:
        before = self.everything()
        with mock.patch.object(self.store, "read_document_version_identity", return_value=None):
            answer = self.save("x")
        self.refused("'1-7' is in the index but could not be read", answer, before)


class AStoreWithNoArchetypeForAWriting(_Garden):
    LIBRARY = False

    def test_it_can_say_of_no_document_that_it_is_a_writing_and_writes_none(self) -> None:
        before = self.everything()
        for name in ("1-7", "1-8"):
            with self.subTest(name=name):
                answer = self.save("x", name=name)
                self.assertFalse(answer["ok"])
                self.assertIn(note_books.NOTE_ARCHETYPE, answer["error"])
                self.assertEqual(self.everything(), before)


class TheRowsOfANote(unittest.TestCase):
    """``note_rows`` and ``checked_lines``, with the archetype handed in."""

    def setUp(self) -> None:
        self.enterContext(fr.instance_namespaces_isolated())
        fr.register_instance_namespace(HOME, SANDBOX, fr.MSL, source="this test")
        self.enterContext(use_instance(HOME))

    def registry(self, covers: bool | None):
        archetype = None if covers is None else SimpleNamespace(covers=lambda shape: covers)
        return SimpleNamespace(get=lambda name: archetype if name == note_books.NOTE_ARCHETYPE else None)

    def test_each_line_is_a_row_at_the_next_address_holding_the_title_field(self) -> None:
        rows, refused = notes.note_rows(
            ["one", "", "three"], marker=_marker(), sandbox=SANDBOX, registry=self.registry(True))
        self.assertEqual(refused, "")
        self.assertEqual([(row.datum_address, row.raw) for row in rows], [
            (f"4-1-{i}", [[f"4-1-{i}", _marker(), encode_label_bits(text)]])
            for i, text in enumerate(["one", "", "three"], start=1)])

    def test_no_lines_is_the_row_that_says_nothing(self) -> None:
        rows, refused = notes.note_rows(
            [], marker=_marker(), sandbox=SANDBOX, registry=self.registry(True))
        self.assertEqual((refused, [(row.datum_address, row.raw) for row in rows]),
                         ("", [("4-1-1", NO_OP)]))

    def test_a_row_the_archetype_does_not_cover_is_refused_by_its_line(self) -> None:
        rows, refused = notes.note_rows(
            ["one", "two"], marker=_marker(), sandbox=SANDBOX, registry=self.registry(False))
        self.assertEqual(rows, [])
        self.assertRegex(refused, r"^line 1 would fold to .+, which text_note does not cover$")

    def test_a_store_with_no_such_archetype_is_told_so(self) -> None:
        for lines in (["one"], []):
            with self.subTest(lines=lines):
                self.assertEqual(
                    notes.note_rows(lines, marker=_marker(), sandbox=SANDBOX,
                                    registry=self.registry(None)),
                    ([], "this store has no text_note archetype; mint the library first"))

    def test_the_title_field_is_the_one_the_sandbox_of_that_instance_numbers(self) -> None:
        # Two instances only this test names, each keeping a sandbox of the one name,
        # numbered differently. Not HOME: that is the msn of every store `init` makes, and
        # what an earlier test claimed for it may still stand in this process.
        mine, another = "3-2-3-17-99-2-2-2-2-2", "3-2-3-17-99-3-3-3-3-3"
        fr.register_instance_namespace(mine, SANDBOX, fr.MSL, source="this test")
        fr.register_instance_namespace(another, SANDBOX, fr.SYSTEM, source="this test")
        theirs = "rf." + fr.FIELD_ADDRESS[fr.SYSTEM]["title"]
        self.assertNotEqual(theirs, _marker())
        with use_instance(mine):
            self.assertEqual(notes.title_marker(SANDBOX, msn_id=mine), _marker())
            self.assertEqual(notes.title_marker(SANDBOX), _marker(), "the instance in scope")
            self.assertEqual(notes.title_marker(SANDBOX, msn_id=another), theirs,
                             "the msn given, whoever is in scope")

    def test_the_text_is_checked_before_it_is_cut_into_lines(self) -> None:
        self.assertEqual(notes.checked_lines("a\r\nb\rc"), (["a", "b", "c"], ""))
        self.assertEqual(notes.checked_lines(""), ([], ""))
        lines, refused = notes.checked_lines("bell\x07")
        self.assertEqual(lines, [])
        self.assertIn("'\\x07'", refused)


class WhoseWritingItIs(_Garden):
    SEVERAL = (f"2 instances hold a sandbox named {SANDBOX!r}; the write needs the msn_id to "
               "land in the right books")

    def test_the_msn_given_says_whose(self) -> None:
        mine = self.id_of("1-7")
        answer = self.save("changed", msn=OTHER)
        self.assertTrue(answer["ok"], answer)
        self.assertEqual(parse_canonical_document_id(answer["document_id"]).msn_id, OTHER)
        self.assertEqual(self.lines("1-7", OTHER), ["changed"])
        self.assertEqual(self.id_of("1-7"), mine)
        self.assertEqual(self.lines("1-7"), ["seven", "more"])

    def test_with_no_msn_the_instance_in_scope_says_whose(self) -> None:
        for msn, other in ((OTHER, HOME), (HOME, OTHER)):
            with self.subTest(scope=msn):
                untouched = self.id_of("1-7", other)
                with use_instance(msn):
                    answer = self.save(f"scoped {msn[-1]}", msn="")
                self.assertTrue(answer["ok"], answer)
                self.assertEqual(parse_canonical_document_id(answer["document_id"]).msn_id, msn)
                self.assertEqual(self.lines("1-7", msn), [f"scoped {msn[-1]}"])
                self.assertEqual(self.id_of("1-7", other), untouched)

    def test_with_neither_a_name_two_instances_hold_is_refused_and_names_neither(self) -> None:
        before = self.everything()
        answer = self.save("whose", msn="")
        self.refused(self.SEVERAL, answer, before)
        for msn in (HOME, OTHER):
            self.assertNotIn(msn, answer["error"])

    def test_an_instance_that_holds_no_such_writing_is_told_there_is_none(self) -> None:
        nobody = "3-2-3-17-99-9-9-9-9-9"
        self.refused(f"{SANDBOX} has no note named '1-7' — write it first",
                     self.save("x", msn=nobody), self.everything())

    def test_the_msn_given_is_the_instance_asked_where_only_another_holds_the_name(self) -> None:
        """A sandbox name one instance holds needs no msn to be found. An msn that IS
        given is still whose writing was asked for, and that instance has none."""
        self.refused(f"{SHED} has no note named '1-7' — write it first",
                     self.save("x", msn=OTHER, sandbox=SHED), self.everything())
        answer = self.save("mine", msn=HOME, sandbox=SHED)
        self.assertTrue(answer["ok"], answer)
        self.assertEqual(
            [decode_label(row.raw[0][2]) for row in self.held("1-7", HOME, SHED).rows], ["mine"])

    def test_a_sandbox_one_instance_holds_needs_no_msn_when_its_instance_is_in_scope(self) -> None:
        with use_instance(HOME):
            answer = self.save("rakes", msn="", sandbox=SHED)
        self.assertTrue(answer["ok"], answer)
        self.assertEqual(parse_canonical_document_id(answer["document_id"]).msn_id, HOME)

    def test_the_scope_is_entered_only_for_an_msn_that_was_given(self) -> None:
        from micyte.core.instance_scope import active_instance_msn

        with notes.scoped(OTHER):
            self.assertEqual(active_instance_msn(), OTHER)
        with use_instance(HOME), notes.scoped(""):
            self.assertEqual(active_instance_msn(), HOME, "no msn leaves the scope as it was")


if __name__ == "__main__":
    unittest.main()
