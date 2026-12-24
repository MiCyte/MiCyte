"""Every action this package performs is one row of one table, and is performed one way.

``micyte.engine.actions`` says, for each action a page asks for by name, which verb
performs it and how a posted body becomes that verb's arguments. Held here:

* a row fits its verb: every argument it names is one the verb takes, every argument the
  verb requires is named, and what the table leaves to a verb's default is listed below, so
  a verb that gains an argument is a decision somebody makes about the table;
* the table and the tools' own declarations name the same actions: a gate judges a caller
  against the declaration, and an action with a row and no declaration could be judged
  against nothing;
* a body cannot hand a verb anything the row does not name. The sandbox, the instance and
  the owner of the glyph library are the caller's to pass, never the body's;
* each reading of a key, and the sentence a body that cannot be read is answered with.
"""

from __future__ import annotations

import base64
import inspect
import unittest
from unittest import mock

from micyte.core.mpi import VERBS
from micyte.engine import actions
from micyte.engine.actions import ACTIONS, Action, Argument, BodyError, UnknownAction
from micyte.tools import declaring_tool

#: What ``perform`` passes for itself, whatever the row names.
PASSED = ("sandbox_id", "msn_id")

#: A verb's arguments that no row names, and so are always the verb's default. Listed, so
#: that a verb which gains an argument does not gain a caller without anybody deciding it.
LEFT_TO_THE_VERB = {
    "define_type": {"unique"},
    "create_document": {"names"},
    "save_note": {"tenant_id"},
    "save_node_note": {"tenant_id"},
}

#: The tool whose page asks for these actions.
EDITOR = "lcl_editor"


def _parameters(action: Action) -> list[inspect.Parameter]:
    return list(inspect.signature(action.function()).parameters.values())


class TheTable(unittest.TestCase):
    def test_every_row_fits_the_verb_it_names(self) -> None:
        self.assertTrue(ACTIONS)
        for name, action in ACTIONS.items():
            with self.subTest(action=name):
                self.assertEqual(action.name, name)
                self.assertIn(action.verb, VERBS)
                first, *rest = _parameters(action)
                # The verb takes the store first and everything else by name: a row cannot
                # put an argument in the wrong place.
                self.assertEqual(first.name, "store")
                self.assertEqual({p.kind for p in rest}, {inspect.Parameter.KEYWORD_ONLY})
                taken = {p.name for p in rest}
                named = {argument.name for argument in action.arguments}
                self.assertLessEqual(named, taken, "the row names an argument the verb lacks")
                self.assertLessEqual(set(PASSED), taken)
                required = {p.name for p in rest if p.default is inspect.Parameter.empty}
                self.assertLessEqual(required - set(PASSED), named,
                                     "the verb requires an argument the row does not name")
                self.assertEqual(action.names_the_library, "glyph_owner" in taken)
                left = taken - named - set(PASSED) - {"glyph_owner"}
                self.assertEqual(left, LEFT_TO_THE_VERB.get(name, set()))

    def test_the_table_and_the_declarations_name_the_same_actions(self) -> None:
        from micyte.tools import get as tool

        declared = {write.action for write in tool(EDITOR).writes}
        self.assertEqual(set(ACTIONS), declared)
        for name in ACTIONS:
            with self.subTest(action=name):
                owner, write = declaring_tool(name)
                self.assertEqual(owner, EDITOR)
                self.assertTrue(str(write.document_kind))

    def test_a_row_is_refused_when_it_could_not_be_performed_as_written(self) -> None:
        verb = "micyte.engine.local_domain.write:rename_node"
        with self.assertRaises(ValueError):
            Action("x", "rename", verb)                      # not one of the four verbs
        with self.assertRaises(ValueError):
            Action("x", "edit", verb, (Argument("node"), Argument("node")))
        for reserved in ("sandbox_id", "msn_id", "glyph_owner"):
            with self.subTest(reserved=reserved), self.assertRaises(ValueError):
                # These are the caller's to pass. A row that read one from a body would let
                # a page choose the sandbox after the gate judged another.
                Action("x", "edit", verb, (Argument(reserved),))

    def test_an_action_is_looked_up_by_its_name(self) -> None:
        self.assertIs(actions.get("rename_node"), ACTIONS["rename_node"])
        self.assertIs(actions.get("  rename_node "), ACTIONS["rename_node"])
        for nothing in ("", None, "apply", "RENAME_NODE", "rename_node/..", "__class__"):
            with self.subTest(name=nothing):
                self.assertIsNone(actions.get(nothing))


class ABodyBecomesArguments(unittest.TestCase):
    def test_an_empty_body_reads_as_every_argument_the_verb_accepts(self) -> None:
        for name, action in ACTIONS.items():
            if name == "file_artifact":
                continue                # a file that is not there is refused: see below
            with self.subTest(action=name):
                named = actions.arguments(action, {})
                self.assertEqual(set(named), {argument.name for argument in action.arguments})
                inspect.signature(action.function()).bind(
                    object(), sandbox_id="s", msn_id="", **named)

    def test_a_key_the_row_does_not_name_is_not_read(self) -> None:
        body = {"node": "1-2", "label": "Rooms", "sandbox_id": "another", "msn_id": "another",
                "glyph_owner": "another", "tenant_id": "another", "unique": True, "store": 1}
        self.assertEqual(actions.arguments(ACTIONS["rename_node"], body),
                         {"node": "1-2", "label": "Rooms"})

    def test_text_is_read_as_it_stands_and_nothing_reads_as_empty(self) -> None:
        row = ACTIONS["rename_node"]
        self.assertEqual(actions.arguments(row, {"node": " 1-2 ", "label": 7}),
                         {"node": " 1-2 ", "label": "7"})
        for body in ({}, {"node": None, "label": None}, None, [], "node"):
            with self.subTest(body=body):
                self.assertEqual(actions.arguments(row, body), {"node": "", "label": ""})

    def test_a_default_is_given_where_the_row_says_one(self) -> None:
        made = actions.arguments(ACTIONS["create_document"], {"title": "T", "subject": " s "})
        self.assertEqual(made, {"title": "T", "kind": "text", "node": "", "under": "",
                                "subject": "s"})
        self.assertEqual(actions.arguments(ACTIONS["create_document"], {"kind": "contacts"})
                         ["kind"], "contacts")
        self.assertEqual(actions.arguments(ACTIONS["save_node_note"],
                                           {"node": " 1-2 ", "option": " a "}),
                         {"node": "1-2", "text": "", "option": "a"})

    def test_fields_are_a_mapping_or_nothing(self) -> None:
        row = ACTIONS["save_instance"]
        self.assertEqual(actions.arguments(row, {"node": "1", "fields": {"name": "A"}})["fields"],
                         {"name": "A"})
        for nothing in (None, {}, "", [], 0):
            with self.subTest(fields=nothing):
                self.assertEqual(actions.arguments(row, {"fields": nothing})["fields"], {})
        for wrong in ([["name", "A"]], "name=A", 3):
            with self.subTest(fields=wrong), self.assertRaises(BodyError) as refused:
                actions.arguments(row, {"fields": wrong})
            self.assertEqual(str(refused.exception),
                             "fields is a mapping of field names to values")

    def test_a_record_types_fields_are_passed_on_as_they_were_given(self) -> None:
        # The verb reads the lines a person typed, or a list of them: it is the verb's to say
        # which it takes, so this row hands the value on and reads nothing into it.
        row = ACTIONS["define_record_type"]
        for given in ("name* | Name\nemail | Email", [{"name": "name"}]):
            with self.subTest(fields=given):
                self.assertEqual(actions.arguments(row, {"fields": given})["fields"], given)
        self.assertEqual(actions.arguments(row, {})["fields"], "")

    def test_a_file_is_its_bytes_and_one_that_cannot_be_read_says_why(self) -> None:
        row = ACTIONS["file_artifact"]
        packed = base64.b64encode(b"\x89PNG....").decode()
        for given in (packed, f"data:image/png;base64,{packed}",
                      f"DATA:image/png;BASE64,{packed[:6]}\n  {packed[6:]}\n"):
            with self.subTest(data=given[:24]):
                read = actions.arguments(row, {"name": "a.png", "data": given})
                self.assertEqual(read, {"name": "a.png", "blob": b"\x89PNG....",
                                        "kind": "image", "node": ""})
        for given, starts in ((None, "an upload needs a file"), ("  ", "an upload needs a file"),
                              ("not base64 at all!", "the file could not be read as base64"),
                              ("data:image/png;base64,", "the file decoded to no bytes")):
            with self.subTest(data=given), self.assertRaises(BodyError) as refused:
                actions.arguments(row, {"name": "a.png", "data": given})
            self.assertTrue(str(refused.exception).startswith(starts), str(refused.exception))
        # The body's key is `data`; a key named as the verb's argument is not the file.
        with self.assertRaises(BodyError):
            actions.arguments(row, {"name": "a.png", "blob": packed})


class Performing(unittest.TestCase):
    def _performed(self, name: str, body: object, **passed: str) -> tuple[object, dict]:
        """``perform`` with the verb replaced by a recorder: its answer, and what the verb
        was called with."""
        seen: dict = {}

        def verb(store: object, **named: object) -> dict:
            seen.update(named, store=store)
            return {"ok": True, "answered": name}

        store = object()
        with mock.patch.object(Action, "function", lambda self: verb):
            answer = actions.perform(store, name, body, **passed)
        self.assertIs(seen.pop("store"), store)
        return answer, seen

    def test_the_verb_is_called_with_the_store_and_what_the_caller_judged(self) -> None:
        answer, seen = self._performed(
            "rename_node", {"node": "1-2", "label": "Rooms", "sandbox_id": "elsewhere",
                            "msn_id": "another", "glyph_owner": "another"},
            sandbox_id="climate", msn_id="0-0-0-0-0-0-0-0-0-0", glyph_owner="the-hosts")
        self.assertEqual(answer, {"ok": True, "answered": "rename_node"})
        self.assertEqual(seen, {"sandbox_id": "climate", "msn_id": "0-0-0-0-0-0-0-0-0-0",
                                "node": "1-2", "label": "Rooms"})

    def test_the_glyph_librarys_owner_is_the_callers_word_and_reaches_only_its_verbs(self) -> None:
        body = {"node": "1-2", "icon": "1-1-3", "library": "", "glyph_owner": "the-bodys"}
        _, seen = self._performed("set_node_icon", body, sandbox_id="climate",
                                  glyph_owner="the-hosts")
        self.assertEqual(seen["glyph_owner"], "the-hosts")
        _, seen = self._performed("set_node_icon", body, sandbox_id="climate")
        self.assertEqual(seen["glyph_owner"], "")
        for name in ACTIONS:
            if not ACTIONS[name].names_the_library and name != "file_artifact":
                with self.subTest(action=name):
                    _, seen = self._performed(name, body, sandbox_id="climate",
                                              glyph_owner="the-hosts")
                    self.assertNotIn("glyph_owner", seen)

    def test_a_name_that_is_not_in_the_table_is_not_performed(self) -> None:
        for name in ("apply", "", None, "__init__"):
            with self.subTest(name=name), self.assertRaises(UnknownAction):
                actions.perform(object(), name, {}, sandbox_id="climate")

    def test_a_body_that_cannot_be_read_reaches_no_verb(self) -> None:
        called = []
        with mock.patch.object(Action, "function", lambda self: called.append), \
                self.assertRaises(BodyError):
            actions.perform(object(), "save_instance", {"node": "1", "fields": [1]},
                            sandbox_id="climate")
        self.assertEqual(called, [])

    def test_the_verb_is_found_when_it_is_asked_for(self) -> None:
        # So whatever stands in for a verb in its module stands in for it here.
        from micyte.engine.local_domain import write

        stand_in = mock.Mock(return_value={"ok": True})
        with mock.patch.object(write, "rename_node", stand_in):
            actions.perform("the store", "rename_node", {"node": "1"}, sandbox_id="climate")
        stand_in.assert_called_once_with("the store", sandbox_id="climate", msn_id="",
                                         node="1", label="")


if __name__ == "__main__":
    unittest.main()
