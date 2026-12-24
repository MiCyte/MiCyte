"""PIM's Resources tab shows the arrangement, not just the contents.

The operator's ask: the tab should be "a partial LCL domain graph surface esque ui" where a
client can "create groupings like inserting nodes or changing parent nodes … to control
semantic organization of information", with the default being nodes like `icons`, `images`,
`memos`, `logos`, and under them entries carrying a node address, a title, an icon
reference and the resource artifact being denoted.

Read against the live host on 2026-08-31, FND's `pim` domain is:

    1     documents        (meta root)      rows at layer-4: 4-2-1 .. 4-2-9
    1-1   icons            1-2  documents   (1-3 artifacts does not exist on any tree)
    2     domain
    2-1   resource_type -> 2-1-1 images, 2-1-2 logos

so the branch a client arranges is `resource_type`, and the type nodes already there ARE
the default groupings the ask describes.

RE-AIMED 2026-09-01, WHEN THE DOOR LANDED. This file used to say "it draws the tree; it
does not yet write it … drawing buttons before that exists would put controls in front of
a client that answer 404", and every assertion below was written against a pane whose
`panel_payload` WAS the table. The door now exists — and answers on `/__fnd/pim/
resources/<action>`, the path a client vhost proxies, NOT on the `/portal/api/` spelling
it was first registered under: verified 2026-09-03, that one answers 404 from a client
domain. Both routes reach the same handler; only one reaches a client. So the
pane is a composite — the table, then the three forms that post to it — and the reading
tests are re-pointed at the table INSIDE that composite rather than deleted. The premise
that changed is which container the pane is; what each of those tests measures did not
change at all.

The door's own scoping is pinned by `fnd_app/tests/integration/test_pim_resources_writes_
are_scoped.py`. What is pinned HERE is the half a payload owns: that the forms name the
actions the gate can measure, that they never offer an instance field, and that the two
actions the door would let default to the branch root are drawn with no default.

IN A CLIENT'S WORDS, 2026-12-08 (the owner's design review: "Arrangement, grouping: coined
words for folders"). The tab is Folders, a grouping is a folder, and the add form waits
behind the table's New folder button (``resource_node=new``) instead of standing open under
every visit. The door's actions keep their own names.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from micyte.tools.pim_overview import NEW_FOLDER, RESOURCE_NODE_QUERY, PimOverview


def _pane(graph, types=None, *, opened="", held=None):
    facts = {"types": types if types is not None else [
        {"label": "images", "full_type": "image", "rows": [], "why_not": ""}],
        "why_not": "", "graph": graph}
    return PimOverview()._resource_graph_pane(
        facts, query={RESOURCE_NODE_QUERY: opened} if opened else None, held=held)


def _panes(pane):
    """Every pane of the Folders composite. Since 2026-10-16 there are no tabs of forms:
    the table, then the one act that is open — New folder when its button was pressed, or
    Rename and Move in sequence for the row that is open."""
    out = [p["panel_payload"] for p in pane["panel_payload"]["panes"]]
    assert not any(p.get("container") == "tabbed" for p in out), "forms are tabbed again"
    return out


def _table(pane):
    """The arrangement TABLE, found by container rather than by position.

    By container, because the forms below it are conditional — an unwritable branch draws
    none and an empty one draws only the add form — and an index that happened to be right
    for one of those three shapes would silently read a form as a table in the others.
    """
    tables = [p for p in _panes(pane) if p["container"] == "record_table"]
    assert len(tables) == 1, f"expected exactly one table pane, got {len(tables)}"
    return tables[0]


def _forms(pane):
    """The write forms, keyed by the ACTION their route ends in."""
    return {p["submit_action"]["route"].rsplit("/", 1)[-1]: p
            for p in _panes(pane) if p["container"] == "record_form"}


def _fields(form):
    return {f["key"]: f for f in form["fields"]}


#: FND's own branch, as read from the live store.
LIVE_GRAPH = {
    "root": "2-1", "branch": "resource_type", "why_not": "",
    "nodes": [
        {"node": "2-1-1", "label": "images", "parent": "2-1", "icon": "", "slot": "",
         "artifact": "", "grouping": True, "address": "4-2-8"},
        {"node": "2-1-2", "label": "logos", "parent": "2-1", "icon": "", "slot": "",
         "artifact": "", "grouping": True, "address": "4-2-9"},
    ],
}


class TheArrangementIsDrawn(unittest.TestCase):
    def test_every_node_becomes_a_row(self) -> None:
        rows = _table(_pane(LIVE_GRAPH))["rows"]
        self.assertEqual([r["node"] for r in rows], ["2-1-1", "2-1-2"])
        self.assertEqual([r["name"].strip() for r in rows], ["images", "logos"])

    def test_a_grouping_says_it_is_a_folder(self) -> None:
        """The 'empty parent node with title' from the ask. A grouping denoting nothing must
        not read as a resource that failed to load; on screen it is a folder."""
        rows = _table(_pane(LIVE_GRAPH))["rows"]
        self.assertTrue(all(r["holds"] == "folder" for r in rows))

    def test_a_folder_named_for_a_kind_of_file_says_how_many_it_holds(self) -> None:
        """The design review: "images" and "logos" were two bare rows beside the Images (30)
        and Logos (4) tabs. A folder whose name is a kind of file says its count; one that
        is not keeps the word."""
        rows = {r["node"]: r["holds"] for r in
                _table(_pane(LIVE_GRAPH, held={"images": 30, "logos": 1}))["rows"]}
        self.assertEqual(rows, {"2-1-1": "30 files", "2-1-2": "1 file"})
        rows = {r["node"]: r["holds"] for r in _table(_pane(LIVE_GRAPH, held={"images": 0}))["rows"]}
        self.assertEqual(rows, {"2-1-1": "0 files", "2-1-2": "folder"})

    def test_an_entry_says_what_it_is_and_no_address_is_drawn(self) -> None:
        """A resource entry carries three lcl ids — its own address, its icon, the thing it
        stands for — and NONE is a fact a client can use. FND's own tab drew `1-3-1-1-1`
        and an icon `1-1-1-1` as text (2026-10-16). The row says what the entry IS; the
        icon is drawn as itself or not at all, and this table has no picture to draw."""
        import re

        graph = {**LIVE_GRAPH, "nodes": LIVE_GRAPH["nodes"] + [
            {"node": "2-1-1-1", "label": "porch.jpg", "parent": "2-1-1",
             "icon": "1-1-4", "slot": "", "artifact": "1-3-2",
             "grouping": False, "address": "4-4-1"},
        ]}
        table = _table(_pane(graph))
        self.assertEqual(table["columns"], ["name", "holds"])
        row = next(r for r in table["rows"] if r["node"] == "2-1-1-1")
        self.assertEqual(row["holds"], "file")
        lcl = re.compile(r"^\d+(-\d+)+$")
        for r in table["rows"]:
            for column in table["columns"]:
                self.assertFalse(lcl.match(str(r[column]).strip()),
                                 f"{column!r} draws an address: {r[column]!r}")
        self.assertNotIn("node", table["count_label"])

    def test_a_document_denotation_reads_the_same_way(self) -> None:
        """`slot` and `artifact` are two readings of ONE denotation, told apart by branch.
        The pane says which, in a word."""
        graph = {**LIVE_GRAPH, "nodes": [
            {"node": "2-1-1-1", "label": "memo", "parent": "2-1-1", "icon": "",
             "slot": "1-2-7", "artifact": "", "grouping": False, "address": "4-3-1"}]}
        self.assertEqual(_table(_pane(graph))["rows"][0]["holds"], "document")

    def test_a_row_opens_its_node_without_drawing_it(self) -> None:
        """The way in is the row: its name is the button, and the value it posts is the
        node — a field that is not a column, so it is never drawn as text."""
        table = _table(_pane(LIVE_GRAPH))
        self.assertEqual(table["row_open"], {"param": RESOURCE_NODE_QUERY, "key": "name",
                                             "value_key": "node", "label": "Open"})
        self.assertNotIn("node", table["columns"])

    def test_depth_is_drawn_from_parent(self) -> None:
        """The indent IS the arrangement. A child must read as under its parent, and the
        depth comes from `parent` rather than from a nested payload — nesting would let the
        order and the structure disagree."""
        graph = {**LIVE_GRAPH, "nodes": LIVE_GRAPH["nodes"] + [
            {"node": "2-1-1-1", "label": "porch.jpg", "parent": "2-1-1", "icon": "",
             "slot": "", "artifact": "1-3-2", "grouping": False, "address": "4-3-1"},
        ]}
        rows = {r["node"]: r["name"] for r in _table(_pane(graph))["rows"]}
        self.assertTrue(rows["2-1-1"].startswith("images"))
        self.assertTrue(rows["2-1-1-1"].startswith("  "),
                        f"child not indented under its parent: {rows['2-1-1-1']!r}")


class ItSaysWhyWhenItCanShowNothing(unittest.TestCase):
    def test_an_empty_branch_invites_rather_than_faults(self) -> None:
        empty = {"root": "2-1", "branch": "resource_type", "why_not": "", "nodes": []}
        text = _table(_pane(empty))["empty_text"]
        self.assertIn("No folders yet", text)

    def test_a_stated_reason_wins_over_the_invitation(self) -> None:
        """ABSENT is not UNREADABLE. A domain that could not be read must not be reported
        with the same sentence as one that is simply empty."""
        broken = {"root": "", "branch": "resource_type", "nodes": [],
                  "why_not": "this instance's domain could not be read: boom"}
        self.assertIn("could not be read", _table(_pane(broken))["empty_text"])

    def test_a_client_is_never_told_to_run_a_script(self) -> None:
        """The rule the sibling pane learned on Mason Lenehan's instance: a tab a CLIENT
        opens must not name an operator script or an operator-only page."""
        for graph in (LIVE_GRAPH, {"root": "", "nodes": [], "why_not": ""}):
            text = _table(_pane(graph))["empty_text"].lower()
            for forbidden in (".py", "ports", "operator", "script"):
                self.assertNotIn(forbidden, text)


class ItRidesTheTabbedContainer(unittest.TestCase):
    def test_the_pane_is_shaped_like_its_siblings(self) -> None:
        """A COMPOSITE now, not a bare table — the table first, then what acts on it.

        Until the door landed this asserted `container == "record_table"` on the pane
        itself. The sibling shape it is checked against moved with it: `_payment_pane`
        stacks a form over its table in exactly this container.
        """
        pane = _pane(LIVE_GRAPH)
        self.assertEqual(pane["id"], "arrangement")
        self.assertIn("tool_id", pane)
        self.assertEqual(pane["panel_payload"]["container"], "composite")
        self.assertEqual(pane["panel_payload"]["direction"], "column")
        self.assertEqual(_panes(pane)[0]["container"], "record_table")

    def test_the_label_carries_the_count(self) -> None:
        """A row of subtabs with no numbers makes somebody open each to find out which has
        anything in it — the sibling panes' stated rule."""
        self.assertEqual(_pane(LIVE_GRAPH)["label"], "Folders (2)")
        self.assertEqual(_pane({"root": "", "nodes": [], "why_not": ""})["label"],
                         "Folders")


class TheFormsAreTheDoorsOwnThreeActions(unittest.TestCase):
    """A client arranges the branch, and every control here is one the door will take."""

    def _all_forms(self, graph=LIVE_GRAPH, opened="2-1-1"):
        return {**_forms(_pane(graph, opened=NEW_FOLDER)), **_forms(_pane(graph, opened=opened))}

    def test_the_three_actions_are_offered_under_the_operations_own_names(self) -> None:
        """`add_grouping` would have been DENIED at the gate on every request:
        `authorize_datum_write` judges the tool that DECLARES an action, and an undeclared
        one has no document kind to be measured against. So the form words and the route
        words are the writer's own."""
        forms = self._all_forms()
        self.assertEqual(set(forms), {"define_type", "rename_node", "move_node"})
        for action, form in forms.items():
            self.assertEqual(form["submit_action"]["route"],
                             f"/__fnd/pim/resources/{action}")

    def test_one_act_at_a_time_and_no_tabs_of_forms(self) -> None:
        """Nothing open: no form, and the table's New folder button. New folder pressed: the
        one act that needs no subject, with a Cancel. A row open: the two acts on it, in
        sequence. Never three forms, and never a strip of tabs around forms — that was a
        third level of tabs under Resources > Arrangement (TASK-2026-10-16-002)."""
        resting = _pane(LIVE_GRAPH)
        self.assertEqual(_forms(resting), {})
        self.assertEqual(_table(resting)["new_button"],
                         {"label": "New folder", "param": RESOURCE_NODE_QUERY, "value": NEW_FOLDER})
        adding = _pane(LIVE_GRAPH, opened=NEW_FOLDER)
        self.assertEqual(list(_forms(adding)), ["define_type"])
        self.assertNotIn("new_button", _table(adding))
        self.assertEqual(_table(adding)["back"], {"label": "Cancel", "param": RESOURCE_NODE_QUERY,
                                                  "value": ""})
        opened = _pane(LIVE_GRAPH, opened="2-1-2")
        self.assertEqual(list(_forms(opened)), ["rename_node", "move_node"])
        self.assertNotIn("new_button", _table(opened))

    def test_no_form_offers_an_instance_field(self) -> None:
        """THE INSTANCE IS NOT A FIELD. It is resolved from the sign-in header
        server-side; a client who could name it could name somebody else's. Checked by
        FIELD KEY rather than by searching the payload for a substring, because a matcher
        that cannot tell a control from a caption is not checking what it claims to."""
        for form in self._all_forms().values():
            for key in [*_fields(form), *form["submit_action"].get("fixed", {})]:
                self.assertNotIn(key, ("msn", "msn_id", "instance", "instance_msn",
                                       "sandbox_id", "tenant_id"),
                                 f"{form['title']!r} grew an instance field: {key!r}")

    def test_add_opens_on_the_root_because_the_door_lets_that_default(self) -> None:
        """`define_type` names its PARENT and may omit it — a grouping at the top of the
        branch is the common case, so the select opens there."""
        add = _forms(_pane(LIVE_GRAPH, opened=NEW_FOLDER))["define_type"]
        self.assertEqual(_fields(add)["node"]["value"], LIVE_GRAPH["root"])

    def test_rename_and_move_act_on_the_opened_row_and_never_on_a_default(self) -> None:
        """The door reads `node or root` for `define_type` only. If a rename arrived with
        no node it would rename the branch ROOT — which is found by its label, so the
        branch would be orphaned from this very tab, permanently and with a 200. The
        payload's half of that guard: neither form exists until a row is open, and then
        the node is the row's, fixed — there is no "Which one" select to leave blank."""
        forms = _forms(_pane(LIVE_GRAPH, opened="2-1-2"))
        for action in ("rename_node", "move_node"):
            self.assertEqual(forms[action]["submit_action"]["fixed"], {"node": "2-1-2"})
            self.assertNotIn("node", _fields(forms[action]))
        self.assertEqual(_fields(forms["rename_node"])["label"]["value"], "logos")
        self.assertIn("logos", forms["rename_node"]["title"])

    def test_a_node_the_branch_does_not_hold_opens_nothing(self) -> None:
        """A stale link, or a node of somebody else's branch, is not a subject."""
        for asked in ("2-9-9", LIVE_GRAPH["root"], "1-1-1-1"):
            pane = _pane(LIVE_GRAPH, opened=asked)
            self.assertEqual(_forms(pane), {}, asked)
            self.assertIn("new_button", _table(pane), asked)

    def test_move_offers_the_top_level_as_a_value_not_as_the_blank_option(self) -> None:
        """The renderer prepends a blank `—` to every select, and an empty `new_parent` is
        refused as out of scope. So "top level" has to be the root's own id, or the one
        destination a client most wants is the one they cannot choose."""
        move = _forms(_pane(LIVE_GRAPH, opened="2-1-1"))["move_node"]
        options = _fields(move)["new_parent"]["options"]
        self.assertEqual(options[0]["value"], LIVE_GRAPH["root"])
        self.assertIn("Top level", options[0]["label"])
        self.assertEqual(_fields(move)["new_parent"]["value"], LIVE_GRAPH["root"])

    def test_move_asks_what_happens_to_the_branch_beneath(self) -> None:
        """`move_node` refuses an unknown `descendants` and says why: 'follow' takes the
        branch, 'promote' lifts the children into the slot it vacated, and the two produce
        different trees. The form draws the choice — in the client's words, and opened on
        the ordinary meaning of 'move' — rather than sending a value they never saw."""
        move = _forms(_pane(LIVE_GRAPH, opened="2-1-1"))["move_node"]
        field = _fields(move)["descendants"]
        self.assertEqual(field["value"], "follow")
        self.assertEqual({o["value"] for o in field["options"]}, {"follow", "promote"})

    def test_only_a_node_that_can_take_a_child_is_offered_as_a_parent(self) -> None:
        """`move_node` refuses a parent that holds a writing, and `define_type` the same.
        A filed resource in the destination list would be a refusal offered as a control.
        Nor is the moved node itself, or anything under it, a destination."""
        graph = {**LIVE_GRAPH, "nodes": LIVE_GRAPH["nodes"] + [
            {"node": "2-1-1-1", "label": "porch.jpg", "parent": "2-1-1", "icon": "",
             "slot": "", "artifact": "1-3-2", "grouping": False, "address": "4-3-1"},
            {"node": "2-1-1-2", "label": "old", "parent": "2-1-1", "icon": "",
             "slot": "", "artifact": "", "grouping": True, "address": "4-3-2"},
        ]}
        parents = {o["value"] for o in
                   _fields(_forms(_pane(graph, opened=NEW_FOLDER))["define_type"])["node"]["options"]}
        self.assertEqual(parents, {"2-1", "2-1-1", "2-1-2", "2-1-1-2"})
        into = {o["value"] for o in _fields(
            _forms(_pane(graph, opened="2-1-1"))["move_node"])["new_parent"]["options"]}
        self.assertEqual(into, {"2-1", "2-1-2"})
        # A FILED resource opens too: renaming one is as much this tab's business as
        # renaming a folder, and the door permits it.
        self.assertIn("rename_node", _forms(_pane(graph, opened="2-1-1-1")))

    def test_an_option_says_its_path_so_two_same_named_rows_can_be_told_apart(self) -> None:
        """A browser collapses leading spaces inside an <option>, so the table's indent
        cannot be borrowed. Two groupings each named `old` would otherwise offer the
        client the same word twice and ask them to guess."""
        graph = {**LIVE_GRAPH, "nodes": LIVE_GRAPH["nodes"] + [
            {"node": "2-1-1-1", "label": "old", "parent": "2-1-1", "icon": "",
             "slot": "", "artifact": "", "grouping": True, "address": "4-3-1"},
            {"node": "2-1-2-1", "label": "old", "parent": "2-1-2", "icon": "",
             "slot": "", "artifact": "", "grouping": True, "address": "4-3-2"},
        ]}
        labels = {o["value"]: o["label"] for o in
                  _fields(_forms(_pane(graph, opened=NEW_FOLDER))["define_type"])["node"]["options"]}
        self.assertEqual(labels["2-1-1-1"], "images / old")
        self.assertEqual(labels["2-1-2-1"], "logos / old")
        self.assertIn("images / old", _forms(_pane(graph, opened="2-1-1-1"))["move_node"]["title"])


class AFormIsDrawnOnlyWhereItCanLand(unittest.TestCase):
    """Built-and-unreachable is the shape this repo keeps paying for. The door refuses
    what it cannot scope, so the pane does not draw what the door would refuse."""

    def test_a_branchless_domain_draws_the_table_and_no_forms(self) -> None:
        """No root means `_resource_branch_scope` returns `no_branch` and every action is
        answered 409. The table still says why, which is the whole content of the tab."""
        for graph in ({"root": "", "nodes": [], "why_not": ""},
                      {"root": "", "nodes": [], "why_not": "domain could not be read"}):
            for asked in ("", NEW_FOLDER):
                pane = _pane(graph, opened=asked)
                self.assertEqual(_forms(pane), {})
                self.assertEqual(len(_panes(pane)), 1)
                self.assertNotIn("new_button", _table(pane))

    def test_an_empty_branch_offers_the_one_action_that_works_on_it(self) -> None:
        """There is nothing to rename or to move yet — a picker with no options is a
        control that teaches nothing — but a folder can be added to the root."""
        empty = {"root": "2-1", "branch": "resource_type", "why_not": "", "nodes": []}
        self.assertIn("new_button", _table(_pane(empty)))
        forms = _forms(_pane(empty, opened=NEW_FOLDER))
        self.assertEqual(set(forms), {"define_type"})
        self.assertNotIn("row_open", _table(_pane({"root": "2-1", "nodes": [], "why_not": ""})))

    def test_no_form_names_an_operator_surface_or_a_script(self) -> None:
        """The rule the sibling pane learned on Mason Lenehan's instance, applied to the
        controls as well as to the empty state: a client cannot run a script, and
        `/portal/utilities` is a 404 on every client vhost."""
        for form in {**_forms(_pane(LIVE_GRAPH, opened=NEW_FOLDER)),
                     **_forms(_pane(LIVE_GRAPH, opened="2-1-1"))}.values():
            words = " ".join(
                [form["title"], form["submit_label"]]
                + [f.get("label", "") for f in form["fields"]]
                + [o["label"] for f in form["fields"] for o in f.get("options", [])]
            ).lower()
            for forbidden in (".py", "operator", "script", "utilities", "sandbox", "lcl"):
                self.assertNotIn(forbidden, words,
                                 f"{form['title']!r} says {forbidden!r} to a client")


if __name__ == "__main__":
    unittest.main()
