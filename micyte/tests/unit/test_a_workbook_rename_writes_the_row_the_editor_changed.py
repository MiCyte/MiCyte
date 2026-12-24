"""A workbook rename writes the definition row the editor changed, or is refused; never another row.

`compile_workbook` turns an edited workbook into ops by diffing each node's title, and `RenameNode`
writes the rename. Until 2026-11-03 (side-2026-11-03-0077) the two named different rows:

* the compiler read a node's LAST definition row of a sheet, while `RenameNode` wrote the FIRST
  definition `build_reference_index` holds. Where a sheet defines a node twice, a tail edit of the
  second row renamed the first and left the edited row as it was, and an edit of the first row
  compiled to no op;
* `build_reference_index` keeps the first definition across the whole WORKBOOK, so where an
  earlier sheet defines the same address (`txa` and `lcl_domain` both define `1`), `RenameNode`
  refused the sheet's own row: ``node not defined in lcl_domain``.

The rule both sides now read is the one every title reader already keeps (`NameIndex`,
`local_domain.read_log`, `LclBuilder.row_by_node`): a node's title is its FIRST definition row
in its own document (`refs.definition_rows`). An edit that rule cannot place, any change to a
node's second definition row, or a node the edit would mint twice, is refused
``node_defined_twice`` rather than written to another row or dropped.

The twice-defined node below is the live shape (agnet's `lcl_domain` defines two nodes twice): a
first row that carries its title in its head only, with no tail, and a second row with a tail.
Synthetic msns; `agnet`'s name answers for FARM numbering alone.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from micyte.core.datum_documents import (
    AuthoritativeDatumDocument,
    AuthoritativeDatumDocumentRow,
)
from micyte.core.datum_ops import (
    DropNode,
    RelocateNode,
    RenameNode,
    Workbook,
    apply_sequence,
    compile_workbook,
    labels,
    plan_migration,
)
from micyte.core.datum_ops import field_registry as fr
from micyte.core.datum_ops.datum_resolve import decode_label, encode_label
from micyte.core.document_naming import format_canonical_document_id

SANDBOX, MSN, SHEET = "agnet", "3-2-3-99-2", "lcl_domain"
NID, TITLE = labels.RF_NODE_ID, labels.RF_TITLE
NEW = "renamed_by_the_editor"


def _head(addr: str, node: str, title: str) -> list:
    return [addr, NID, node, TITLE, encode_label(title)]


#: ``1-2`` is defined twice and is the last child, so a relocate of it renumbers no sibling.
#: 4-2-3 carries its title in its head only, as the live first rows do; 4-2-4 has a tail.
ROWS = {
    "4-2-1": [_head("4-2-1", "1", "root"), ["root"]],
    "4-2-2": [_head("4-2-2", "1-1", "other"), ["other"]],
    "4-2-3": [_head("4-2-3", "1-2", "unengaged")],
    "4-2-4": [_head("4-2-4", "1-2", "product_classification"), ["product_classification"]],
}
TWICE = "1-2"


def _sheet(rows: dict, *, name: str = SHEET) -> AuthoritativeDatumDocument:
    return AuthoritativeDatumDocument(
        document_id=format_canonical_document_id(
            prefix="lv", msn_id=MSN, sandbox=SANDBOX, name=name, version_hash="0" * 64),
        source_kind="sandbox_source", document_name=f"{name}.json",
        relative_path=f"{SANDBOX}/{name}.json", canonical_name=name, tool_id=SANDBOX,
        rows=tuple(AuthoritativeDatumDocumentRow(datum_address=a, raw=r) for a, r in rows.items()))


def _workbook(rows: dict) -> Workbook:
    return Workbook(sandbox=SANDBOX, sheets={SHEET: _sheet(rows)})


def _with(**tails: list | None) -> dict:
    """``ROWS`` with each named row's tail replaced (``None`` deletes the row): the editor's edit
    of the row's tail, its head untouched (the head blob is the store's to re-encode)."""
    rows = {a: [list(r[0]), *r[1:]] for a, r in ROWS.items()}
    for key, tail in tails.items():
        addr = key.replace("_", "-").removeprefix("r")
        if tail is None:
            del rows[addr]
        else:
            rows[addr] = [rows[addr][0], tail]
    return rows


def _final(baseline: Workbook, ops: list) -> dict:
    return {r.datum_address: r.raw for r in plan_migration(baseline, ops).final_workbook.sheet(SHEET).rows}


class _Isolated(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(fr.instance_namespaces_isolated({}))


class ANodeDefinedTwiceInOneSheet(_Isolated):
    def test_an_edit_of_the_first_row_renames_that_row(self) -> None:
        for shape, first in {"no tail, as live": ROWS["4-2-3"],
                             "a tail of its own": [ROWS["4-2-3"][0], ["unengaged"]]}.items():
            with self.subTest(shape):
                baseline = _workbook({**ROWS, "4-2-3": first})
                ops = compile_workbook(baseline, _workbook(_with(r4_2_3=[NEW])))
                self.assertEqual(ops, [RenameNode(SHEET, TWICE, NEW)], "the first row's edit compiled to "
                                 "no rename: the compiler read another row of the node")
                final = _final(baseline, ops)
                self.assertEqual(decode_label(final["4-2-3"][0][4]), NEW)
                self.assertEqual(final["4-2-3"][1:], [[NEW]])
                self.assertEqual(final["4-2-4"], ROWS["4-2-4"], "the second row was written")
                self.assertEqual({a: final[a] for a in ("4-2-1", "4-2-2")},
                                 {a: ROWS[a] for a in ("4-2-1", "4-2-2")})

    def test_an_edit_of_the_second_row_is_refused_and_writes_no_row(self) -> None:
        # The second row's title is not the node's: every title reader shows the first row's.
        # So no op writes it, and the rename it compiled to wrote the FIRST row instead.
        with self.assertRaises(ValueError) as ctx:
            compile_workbook(_workbook(ROWS), _workbook(_with(r4_2_4=[NEW])))
        message = str(ctx.exception)
        self.assertTrue(message.startswith("node_defined_twice:"), message)
        for named in (SHEET, TWICE, "4-2-3", "4-2-4"):
            self.assertIn(named, message)
        self.assertNotIn("product_classification", message, "a refusal names rows, not cell values")

    def test_every_other_change_to_the_nodes_definition_rows_is_refused(self) -> None:
        cases = {
            "both rows retitled": _with(r4_2_3=[NEW], r4_2_4=[NEW]),
            "the second row deleted": _with(r4_2_4=None),
            "the first row deleted": _with(r4_2_3=None),
            "a third definition row added": {
                **ROWS, "4-2-5": [_head("4-2-5", TWICE, "third"), ["third"]]},
            "a node defined once given a second row": {
                **ROWS, "4-2-5": [_head("4-2-5", "1-1", "another"), ["another"]]},
            "a new node minted twice": {
                **ROWS, "4-2-5": [_head("4-2-5", "1-3", "new"), ["new"]],
                "4-2-6": [_head("4-2-6", "1-3", "new_again"), ["new_again"]]},
        }
        for case, rows in cases.items():
            with self.subTest(case):
                with self.assertRaises(ValueError) as ctx:
                    compile_workbook(_workbook(ROWS), _workbook(rows))
                self.assertTrue(str(ctx.exception).startswith("node_defined_twice:"), str(ctx.exception))

    def test_a_move_that_changes_the_nodes_other_rows_is_refused(self) -> None:
        # A move re-addresses every row of the node: one that also edits, adds or leaves behind a
        # row of a node defined twice would be written without that edit.
        def moved(rows: dict, to: str, *addrs: str) -> dict:
            out = {a: [list(r[0]), *r[1:]] for a, r in rows.items()}
            for addr in addrs:
                out[addr][0][2] = to
            return out

        cases = {
            "the node moved, its second row retitled": moved(_with(r4_2_4=[NEW]), "1-1-1", "4-2-3", "4-2-4"),
            "the node moved, its second row left behind": moved(ROWS, "1-1-1", "4-2-3"),
            "a node moved and given a second row": {
                **moved(ROWS, "1-3", "4-2-2"), "4-2-5": [_head("4-2-5", "1-3", "extra"), ["extra"]]},
        }
        for case, rows in cases.items():
            with self.subTest(case):
                with self.assertRaises(ValueError) as ctx:
                    compile_workbook(_workbook(ROWS), _workbook(rows))
                self.assertTrue(str(ctx.exception).startswith("node_defined_twice:"), str(ctx.exception))

    def test_an_edit_of_another_node_in_the_same_sheet_compiles_as_before(self) -> None:
        baseline = _workbook(ROWS)
        ops = compile_workbook(baseline, _workbook(_with(r4_2_2=[NEW])))
        self.assertEqual(ops, [RenameNode(SHEET, "1-1", NEW)])
        final = _final(baseline, ops)
        self.assertEqual(final["4-2-2"], [_head("4-2-2", "1-1", NEW), [NEW]])
        self.assertEqual({a: final[a] for a in ("4-2-1", "4-2-3", "4-2-4")},
                         {a: ROWS[a] for a in ("4-2-1", "4-2-3", "4-2-4")})

    def test_an_unchanged_sheet_compiles_to_nothing(self) -> None:
        self.assertEqual(compile_workbook(_workbook(ROWS), _workbook(ROWS)), [])

    def test_the_whole_node_dropped_or_moved_is_not_refused(self) -> None:
        # Every row of the node goes, or every row moves: the ops that do it touch every row.
        baseline = _workbook(ROWS)
        dropped = compile_workbook(baseline, _workbook(_with(r4_2_3=None, r4_2_4=None)))
        self.assertEqual(dropped, [DropNode(SHEET, TWICE)])
        self.assertEqual(sorted(_final(baseline, dropped)), ["4-2-1", "4-2-2"])
        moved, _ = apply_sequence(baseline, [RelocateNode(SHEET, TWICE, "1-1")])
        ops = compile_workbook(baseline, moved)
        self.assertEqual(ops, [RelocateNode(SHEET, TWICE, "1-1")])
        self.assertEqual([r.raw for r in apply_sequence(baseline, ops)[0].sheet(SHEET).rows],
                         [r.raw for r in moved.sheet(SHEET).rows])


class RenameNodeWritesItsOwnSheetsRow(_Isolated):
    """An earlier sheet of the workbook defining the same address is not the node renamed."""

    TXA = {"4-2-1": [_head("4-2-1", "1", "kingdom"), ["kingdom"]],
           "4-2-2": [_head("4-2-2", "1-1", "taxon"), ["taxon"]],
           "4-2-3": [_head("4-2-3", "1-2", "only_in_txa"), ["only_in_txa"]]}
    LCL = {"4-2-1": [_head("4-2-1", "1", "root"), ["root"]],
           "4-2-2": [_head("4-2-2", "1-1", "other"), ["other"]]}

    def _workbook(self, lcl: dict) -> Workbook:
        # `txa` first, as the catalog orders it: the workbook's first definition of 1-1 is txa's.
        return Workbook(sandbox=SANDBOX, sheets={"txa": _sheet(self.TXA, name="txa"),
                                                 SHEET: _sheet(lcl)})

    def test_the_op_writes_its_sheets_row_and_no_other_sheet(self) -> None:
        baseline = self._workbook(self.LCL)
        delta = RenameNode(SHEET, "1-1", NEW).apply(baseline)
        self.assertEqual(sorted(delta.touched_sheets), [SHEET])
        rows = {r.datum_address: r.raw for r in delta.touched_sheets[SHEET].rows}
        self.assertEqual(rows["4-2-2"], [_head("4-2-2", "1-1", NEW), [NEW]])
        self.assertEqual(rows["4-2-1"], self.LCL["4-2-1"])

    def test_the_compiled_edit_is_planned_and_writes_that_row(self) -> None:
        baseline = self._workbook(self.LCL)
        edited = self._workbook({**self.LCL, "4-2-2": [self.LCL["4-2-2"][0], [NEW]]})
        ops = compile_workbook(baseline, edited)
        self.assertEqual(ops, [RenameNode(SHEET, "1-1", NEW)])
        plan = plan_migration(baseline, ops)
        self.assertEqual(sorted(plan.touched), [SHEET])
        self.assertEqual({r.datum_address: r.raw for r in plan.final_workbook.sheet("txa").rows}, self.TXA)

    def test_a_node_its_sheet_does_not_define_is_still_refused(self) -> None:
        for node in ("1-2", "1-9"):  # defined by txa only; defined nowhere
            with self.subTest(node=node):
                with self.assertRaisesRegex(ValueError, f"^node not defined in {SHEET}: {node}$"):
                    RenameNode(SHEET, node, NEW).apply(self._workbook(self.LCL))
        with self.assertRaisesRegex(ValueError, "^node not defined in absent: 1-1$"):
            RenameNode("absent", "1-1", NEW).apply(self._workbook(self.LCL))


if __name__ == "__main__":
    unittest.main()
