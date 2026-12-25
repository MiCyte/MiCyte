"""The tree editor says what it does, and offers what would be done.

``micyte.tools.lcl_editor`` builds the page a person edits a sandbox's tree at, and
``micyte.engine.local_domain.write`` holds the verbs its controls post. Held here, over a
store this package makes and with no host:

* a name longer than a node's name can be is refused with the overage named, by every verb
  that names a node, and nothing is written; 64 characters are kept whole;
* the page is told where a branch named at the top of the tree is filed, and that is where
  the verb files it;
* the slots the page marks reserved are exactly the ones the verb will not attach;
* a document's bin is on its card exactly where the verb would delete the document: not
  while a node holds it;
* the Unassigned button's count is the number of nodes its filter keeps;
* a record type's table counts records, whatever number the type's name is in;
* a record's row is titled by its node, and a rename of the node retitles the row;
* what a person is told when the tree will not do a thing is said in the page's words;
* the door View asks is named in the page's routes, and a host that does not serve it
  (the local one) hands the page every route but that one, each of which it serves.
"""

from __future__ import annotations

import unittest
from typing import Any

from micyte.core.datum_ops import local_domain as ld
from micyte.core.datum_ops.record_spec import record_rows, specs_for
from micyte.core.instance_scope import use_instance
from micyte.engine.documents import write as documents
from micyte.engine.local_domain import write
from micyte.tests.unit import test_a_tree_is_edited_where_its_store_is as tree_tests
from micyte.tests.unit.test_a_tree_is_edited_where_its_store_is import (
    HOME,
    OBJECTS,
    SANDBOX,
    TREE,
    _Home,
)
from micyte.tools import lcl_editor
from micyte.ui import local_host

try:
    import flask
except ImportError:  # the local host is the package's `ui` extra
    flask = None


class _Page(_Home):
    """The store ``init`` makes, and the editor's page over its ``system`` sandbox."""

    def page(self, node: str = "") -> dict[str, Any]:
        """What the editor hands the browser, with ``node``'s card open when one is named."""
        with use_instance(HOME):
            payload = lcl_editor.LclEditorViewer().build_panel_payload(
                engine=self.engine, sandbox_id=SANDBOX, document_id="", datum_address="",
                extra_query={"lcl_node": node} if node else {})
        self.assertNotIn("error", payload)
        return payload


class ANameTooLongIsRefused(_Home):
    """A node's name is kept in one title cell, 64 characters. A longer one was cut to 64
    and the verb answered that it had made the node, under a name nobody typed."""

    LONG = "a" * 70

    def test_every_verb_that_names_a_node_refuses_it_and_writes_nothing(self) -> None:
        self.define("tools")
        held = self.held()
        for verb, said in (
                (write.define_type, {"parent_node": OBJECTS, "label": self.LONG}),
                (write.define_root_type, {"label": self.LONG}),
                (write.insert_node, {"node": "1-3-1", "label": self.LONG}),
                (write.rename_node, {"node": "1-3-1", "label": self.LONG}),
                (write.define_record_type, {"parent_node": OBJECTS, "label": self.LONG,
                                            "fields": "name"})):
            with self.subTest(verb=verb.__name__):
                answer = self.call(verb, **said)
                self.assertEqual(answer, {"ok": False, "error": (
                    "this name is 70 characters; a name holds at most 64. Trim 6.")})
                self.assertEqual(self.held(), held, "a refused name writes nothing")

    def test_what_is_measured_is_the_name_as_it_would_be_kept(self) -> None:
        """Spaces at the ends go and a run of punctuation is one underscore, so 64 kept
        characters typed with more around them are a name."""
        typed = "  " + "b" * 30 + " -- " + "c" * 33 + "  "
        made = self.call(write.define_type, parent_node=OBJECTS, label=typed)
        self.assertEqual((made["ok"], made["label"]), (True, "b" * 30 + "_" + "c" * 33))
        self.assertEqual(len(made["label"]), 64)
        self.assertEqual(self.nodes()[made["node"]], made["label"], "kept whole")
        self.assert_the_anchor_denotes_the_tree()


class ATopLevelBranchIsFiledWhereThePageSays(_Page):
    """The dialog that names a top-level branch said "a new root beside the others" on
    every tree, and on a tree that keeps one root the branch was filed under ``objects``."""

    def test_the_page_names_the_node_the_verb_files_it_under(self) -> None:
        self.assertEqual(self.page()["top_level"], {"node": OBJECTS, "label": "objects"})
        made = self.call(write.define_root_type, label="Garden tools")
        self.assertEqual((made["ok"], made["under"], made["node"]), (True, OBJECTS, "1-3-1"))

    def test_a_tree_with_no_base_structure_takes_a_root_and_the_page_says_neither(self) -> None:
        bare = ld.LocalDomainLog(entries={}, meta_root="")
        self.assertFalse(bare.canonical)
        self.assertEqual(lcl_editor._top_level(bare), {"node": "", "label": ""})


class TheReservedSlotsAreTheOnesNotAttached(_Page):
    """The Attach picker reads ``reserved`` to leave a slot out. It is the verb's refusal,
    said ahead of the press: a slot is marked exactly where attaching it would be refused."""

    def test_a_slot_is_marked_reserved_exactly_where_attaching_it_is_refused(self) -> None:
        made = self.slot("Tool inventory")
        slots = {slot["slot"]: slot for slot in self.page()["log"]["slots"]}
        self.assertEqual({slot: entry["reserved"] for slot, entry in slots.items()},
                         {"1-1-2-1": True, "1-1-2-2": True, made: False})
        for slot, entry in slots.items():
            with self.subTest(slot=slot, title=entry["title"]):
                node = self.define(f"holder {slot}")
                answer = self.call(documents.attach_document, node=node, slot=slot)
                self.assertEqual(bool(answer["ok"]), not entry["reserved"], answer)
                if entry["reserved"]:
                    self.assertIn("is a RESERVED slot", answer["error"])


class TheBinIsOfferedWhereTheDocumentWouldBeDeleted(_Page):
    """The bin by a document's title deletes its slot. A slot a node still denotes is not
    deleted, and the card of the node holding a document drew the bin all the same: every
    press there was answered "... still denote document(s) or file(s) here"."""

    def gate(self, card: str) -> Any:
        note = self.page(card)["card"]["note"]
        self.assertTrue(note["exists"], card)
        return note["delete"]

    def test_the_bin_goes_while_a_node_holds_the_document_and_is_back_when_none_does(self) -> None:
        made = self.call(documents.create_document, title="Tool inventory", kind="text",
                         node="", under="", subject="")
        self.assertTrue(made["ok"], made)
        slot = made["slot"]
        offered = {"route": lcl_editor.ROUTES["delete_node"], "expect": "Tool inventory",
                   "fixed": {"node": slot, "descendants": "delete"}}
        self.assertEqual(self.gate(slot), offered)

        holder = self.define("hoses")
        self.assertTrue(self.call(documents.attach_document, node=holder, slot=slot)["ok"])
        for card in (holder, slot):
            with self.subTest(card=card):
                self.assertIsNone(self.gate(card))
        refused = self.call(write.delete_node, confirm=offered["expect"], **offered["fixed"])
        self.assertIn("still denote", refused["error"], "which is what the bin would be answered")

        self.assertTrue(self.call(documents.detach_document, node=holder)["ok"])
        self.assertIsNone(self.page(holder)["card"]["note"]["delete"], "it holds nothing now")
        self.assertEqual(self.gate(slot), offered)
        gone = self.call(write.delete_node, confirm=offered["expect"], **offered["fixed"])
        self.assertTrue(gone["ok"], gone)
        self.assertEqual(gone["destroyed_writings"], [slot])


class TheUnassignedCountIsWhatItsFilterKeeps(_Page):
    """The button's count came from the log and the filter was worked out on the page, as
    any slot nothing denotes: every glyph and both reserved slots. One document hung on no
    node, the button said 1, and pressing it found 14."""

    def counted_and_kept(self) -> tuple[int, list[str]]:
        page = self.page()
        return page["log"]["unassigned"], [
            node["full_slug"] for node in page["nodes"] if node.get("unassigned")]

    def test_the_count_is_the_number_of_nodes_marked(self) -> None:
        self.assertEqual(self.counted_and_kept(), (0, []))
        first = self.slot("Tool inventory")
        second = self.slot("Seed list")
        self.assertEqual(self.counted_and_kept(), (2, [first, second]))
        holder = self.define("hoses")
        self.assertTrue(self.call(documents.attach_document, node=holder, slot=first)["ok"])
        self.assertEqual(self.counted_and_kept(), (1, [second]))

    def test_a_glyph_and_a_reserved_slot_are_slots_nothing_denotes_and_are_not_counted(self) -> None:
        self.slot("Tool inventory")
        nodes = {node["full_slug"]: node for node in self.page()["nodes"]}
        undenoted = [slug for slug, node in nodes.items()
                     if node["is_slot"] and not node["denoted_by"]]
        self.assertGreater(len(undenoted), 10, "the glyphs, the anchor, the log and the document")
        self.assertEqual([slug for slug in undenoted if nodes[slug]["unassigned"]], ["1-1-2-3"])


class ARecordTableCountsRecords(_Page):
    """The tally under a record type's table was the type's name with an ``s`` put on it:
    a type named ``tools`` read "4 toolss", and empty, "No toolss."."""

    def table(self, node: str) -> dict[str, Any]:
        tables = [pane["panel_payload"] for pane in self.page(node)["panes"]
                  if pane["panel_payload"].get("container") == "record_table"]
        self.assertEqual(len(tables), 1, tables)
        return tables[0]

    def test_the_tally_and_the_empty_line_say_records(self) -> None:
        for typed, title in (("tools", "Tools"), ("supplier", "Supplier")):
            with self.subTest(named=typed):
                made = self.call(write.define_record_type, parent_node=OBJECTS, label=typed,
                                 fields="name")
                self.assertTrue(made["ok"], made)
                empty = self.table(made["node"])
                self.assertEqual((empty["title"], empty["count_label"], empty["empty_text"]),
                                 (title, "0 records", "No records."))
                for count, name in ((1, "one"), (2, "two")):
                    kept = self.call(write.create_instance, type_node=made["node"],
                                     fields={"name": name})
                    self.assertTrue(kept["ok"], kept)
                    self.assertEqual(self.table(made["node"])["count_label"],
                                     f"{count} record" + ("" if count == 1 else "s"))


class ARecordsRowIsTitledByItsNode(_Home):
    """``create_instance`` writes the node's name as the row's own title, and the page that
    draws a record document lists each row under it. Renamed on the tree, the record kept
    its old name in its type's document."""

    # A record type and what it holds, as the tests of the record verbs make and read them.
    suppliers = tree_tests.Records.suppliers
    records = tree_tests.Records.records

    def written(self) -> dict[str, list]:
        """The rows of every document of the sandbox, by the document's own name."""
        return {document.canonical_name: [row.raw for row in document.rows]
                for document in self.live("record_spec", "suppliers").values()}

    def titles(self) -> dict[str, str]:
        """``{node: the title of its row}`` in the suppliers document."""
        live = self.live("record_spec", "suppliers")
        with use_instance(HOME):
            spec = specs_for(live, sandbox_id=SANDBOX, msn_id=HOME)["suppliers"]
            at = {address: node for address, node, _values in record_rows(live["suppliers"], spec)}
        return {at[str(row.datum_address)]: row.raw[1][0]
                for row in live["suppliers"].rows if str(row.datum_address) in at}

    def enter(self, container: str, name: str) -> str:
        made = self.call(write.create_instance, type_node=container, fields={"name": name})
        self.assertTrue(made["ok"], made)
        return made["node"]

    def test_a_rename_of_the_node_retitles_its_row_and_no_other(self) -> None:
        container = self.suppliers()
        first, second = self.enter(container, "Long one"), self.enter(container, "Acme Seeds")
        self.assertEqual(self.titles(), {first: "long_one", second: "acme_seeds"})
        before = self.records()

        renamed = self.call(write.rename_node, node=first, label="Long spade")
        self.assertEqual(renamed, {"ok": True, "node": first, "label": "long_spade",
                                   "was": "long_one", "renamed": True, "document": "suppliers"})
        self.assertEqual(self.nodes()[first], "long_spade")
        self.assertEqual(self.titles(), {first: "long_spade", second: "acme_seeds"})
        self.assertEqual(self.records(), before, "the fields are the record's, and are as they were")
        self.assert_the_anchor_denotes_the_tree()

    def test_a_refused_rename_leaves_the_row(self) -> None:
        container = self.suppliers()
        first, _second = self.enter(container, "Long one"), self.enter(container, "Acme Seeds")
        held = self.held()
        refused = self.call(write.rename_node, node=first, label="Acme Seeds")
        self.assertFalse(refused["ok"])
        self.assertEqual(self.held(), held)

    def test_a_node_that_is_no_record_is_renamed_as_before(self) -> None:
        container = self.suppliers()
        self.enter(container, "Long one")
        plain = self.define("sheds")
        before = self.written()
        renamed = self.call(write.rename_node, node=plain, label="barns")
        self.assertEqual(renamed, {"ok": True, "node": plain, "label": "barns", "was": "sheds",
                                   "renamed": True})
        after = self.written()
        self.assertEqual({name for name in after if after[name] != before[name]}, {TREE},
                         "only the tree is written")


class ARefusalIsSaidInThePagesWords(_Page):
    """Four sentences a person at the page is shown named what only the code has names
    for: a rename refused "... makes a later define_type return the wrong node", and three
    about a node that is not the last under its parent gave "the lcl-SAMRAS magnitude" as
    the reason. Each says the rule in the tree's terms, and what to do."""

    #: Names a person at the page has no way to know: the verbs', and the anchor's.
    INSIDE = ("define_type", "delete_type", "delete_instance", "delete_node", "SAMRAS",
              "magnitude", "ordinal", "contiguous")

    suppliers = tree_tests.Records.suppliers

    def said(self, sentence: str) -> str:
        self.assertEqual([word for word in self.INSIDE if word in sentence], [], sentence)
        return sentence

    def test_a_name_a_sibling_has(self) -> None:
        self.define("saws")
        hammers = self.define("hammers")
        refused = self.call(write.rename_node, node=hammers, label="Saws")
        self.assertEqual(self.said(refused["error"]), (
            "1-3-1 is already called 'saws' under 1-3. Two nodes under one parent cannot "
            "share a name; choose another."))

    def test_a_record_that_is_not_the_last_under_its_type(self) -> None:
        container = self.suppliers()
        first, _second = (
            self.call(write.create_instance, type_node=container, fields={"name": name})["node"]
            for name in ("Acme Seeds", "Border Tools"))
        gone = self.call(write.delete_instance, node=first, confirm="Acme Seeds")
        self.assertEqual((gone["ok"], gone["node_removed"]), (True, False), gone)
        self.assertEqual(self.said(gone["note"]), (
            "1-3-1-1 is not the last child of 1-3-1, so the node was kept: taking it out "
            "would leave a gap in the numbering under 1-3-1. The record is gone and the node "
            "is empty. Entering a record of this name again takes the node back."))

    def test_a_record_type_that_is_not_the_last_under_its_parent(self) -> None:
        container = self.suppliers()
        self.define("sheds")
        refused = self.call(write.delete_type, node=container, confirm="suppliers")
        self.assertEqual(self.said(refused["error"]), (
            "1-3-1 is not the last child of 1-3 (1 after it: 1-3-2), so taking it out would "
            "leave a gap in the numbering under 1-3. Delete those first, or leave this one "
            "in place."))
        # The card says the same before anybody presses: a notice in place of the button.
        notices = [pane["panel_payload"] for pane in self.page(container)["panes"]
                   if pane["panel_payload"].get("title") == "Delete suppliers"]
        self.assertEqual([self.said(notice["empty_text"]) for notice in notices], [(
            "1-3-1 is not the last child of 1-3: 1-3-2 comes after it, so taking it out "
            "would leave a gap in the numbering under 1-3. It can be deleted once that is "
            "gone.")])

    def test_a_record_type_deleted_as_a_plain_node(self) -> None:
        container = self.suppliers()
        refused = self.call(write.delete_node, node=container, descendants="delete",
                            confirm="suppliers")
        self.assertEqual(self.said(refused["error"]), (
            "1-3-1 is a record type (suppliers), and its declaration goes when it does, so "
            "it is not deleted as a plain node. Delete it as a type, with Delete type on its "
            "card."))


def _surfaces(found: Any) -> list[dict[str, Any]]:
    """Every tree editor payload in what a host answered, wherever it is nested."""
    if isinstance(found, dict):
        here = [found] if found.get("container") == "domain_surface" else []
        return here + [inner for value in found.values() for inner in _surfaces(value)]
    if isinstance(found, list):
        return [inner for value in found for inner in _surfaces(value)]
    return []


class ViewIsOfferedWhereItsDoorIsServed(_Page):
    """View on a node's card fetches the document drawn as a panel from one door. Its
    address was written in the page's script, and the local host serves no such door: the
    button was drawn there and every press answered "Could not view this document: HTTP
    404"."""

    def test_the_page_is_told_the_door(self) -> None:
        self.assertEqual(self.page()["routes"]["view_document"], "/portal/api/tool-panels")

    @unittest.skipIf(flask is None, "the local host needs Flask (micyte[ui])")
    def test_the_local_host_hands_the_page_the_doors_it_serves_and_no_other(self) -> None:
        app = local_host.create_local_app(self.engine)
        answered = app.test_client().post("/portal/api/v2/shell", json={
            "schema": "mycite.v2.portal.shell.request.v1",
            "surface_query": {"tool": "lcl_editor", "sandbox_filter": SANDBOX}})
        self.assertEqual(answered.status_code, 200)
        (surface,) = _surfaces(answered.get_json())
        handed = surface["routes"]
        self.assertEqual(set(lcl_editor.ROUTES) - set(handed), {"view_document"},
                         "and the tool's own table is whole for the next host")
        served = app.url_map.bind("localhost")
        for name, route in handed.items():
            with self.subTest(route=name):
                self.assertTrue(served.test(route, method="POST"), route)
        self.assertFalse(served.test(lcl_editor.ROUTES["view_document"], method="GET"),
                         "this host serves no such door, which is why it hands none")
