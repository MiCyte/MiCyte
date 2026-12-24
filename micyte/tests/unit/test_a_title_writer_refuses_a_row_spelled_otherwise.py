"""A title writer refuses a row SPELLED in another numbering, so a title never lands where an
address sits (side-2026-11-03-0070).

A document is NUMBERED by its pair: the claim on ``(msn, sandbox)``, or the sandbox name where the
name answers alone (`datum_resolve.title_marker`). A ROW is SPELLED in the numbering whose markers
it was written with, and the two need not agree. On 2026-11-03 a read-only snapshot of the live
store held 783 rows of three FARM-numbered documents written in REGISTRAR's markers: ``sources`` of
a FARM-claimed client ``system`` (471 of its 474 rows), and agnet's ``member_ag_profiles`` (181 of
181) and ``member_profiles`` (131 of 139). Their ``rf.3-1-2`` is REGISTRAR's ``msn_id``, an
address, and every reader of those documents reads it so. In FARM ``rf.3-1-2`` is the title, so
the retitle (`update_primary_value`, which writes by `rewrite_title`) wrote the title blob over the
msn id. It answered 200 for all 783 through both workbench doors and changed every row
(evidence/title-spelling-2026-11-03/logs/l3_doors_base_A.log and l3_doors_base_B.log).

Now every title writer asks `datum_resolve.title_slots` which cells hold the row's title, and it
refuses ``title_spelled_otherwise`` when

* a title cell holds an ADDRESS (a dash-separated digit run) that is not the row's own statement of
  its title, its tail echo ``tail[0]``; or
* the row DEFINES a node (`refs._is_definition_head`) with its title under another marker.

The rows below are synthetic (county 99 does not exist). Their markers, and the kind of value each
cell holds, copy the live rows (logs/l1c_shapes_base.log); no value does.
"""

from __future__ import annotations

import copy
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
from micyte.core.datum_ops import MintNode, RenameNode, Workbook, compile_workbook, plan_migration
from micyte.core.datum_ops import datum_resolve as dr
from micyte.core.datum_ops import field_registry as fr
from micyte.core.datum_ops.datum_resolve import decode_label, encode_label, rewrite_title
from micyte.core.document_naming import format_canonical_document_id

#: Synthetic instances. FARMER's core ``system`` speaks FARM (the live ``sources`` pair's shape),
#: CLIENT's speaks REGISTRAR and HOST's speaks SYSTEM. ``agnet``, ``registrar`` and ``taxonomy``
#: answer by name.
FARMER, CLIENT, HOST = "3-2-3-99-41", "3-2-3-99-43", "3-2-3-99-42"
CLAIMS = {(FARMER, "system"): fr.FARM, (CLIENT, "system"): fr.REGISTRAR, (HOST, "system"): fr.SYSTEM}
#: Values a row HOLDS: an msn id (never the document's own pair), a HOPS coordinate, an lcl node
#: and a region reference.
HELD_MSN, OTHER_MSN = "3-2-3-99-77-1", "3-2-3-99-77-2"
COORDINATE = "0-0-0-507-822-0-0-0"
NODE, REGION = "1-1-4", "4-1-7"
CODE = "title_spelled_otherwise:"

#: The live shapes of the 783 (logs/l1c_shapes_base.log): ``case -> ((sandbox, msn), raw)``.
SHAPES = {
    # sources, 470 rows: msn_id, title (the tail echoes it), mss_source_binary, resource_kind.
    "sources": (("system", FARMER), [
        ["4-4-1", "rf.3-1-2", HELD_MSN, "rf.3-1-3", "Example Source", "rf.3-1-12", "source_binary_ref",
         "rf.3-1-14", "website"], ["Example Source"]]),
    # sources, 1 row: the same, its title text not echoed by the tail.
    "sources, title not echoed": (("system", FARMER), [
        ["4-4-2", "rf.3-1-2", HELD_MSN, "rf.3-1-3", "Example Source", "rf.3-1-12", "source_binary_ref",
         "rf.3-1-14", "website"], ["Another Name"]]),
    # member_profiles, 116 rows: msn_id, title, region polygon.
    "member_profiles": (("agnet", HOST), [
        ["4-4-3", "rf.3-1-2", HELD_MSN, "rf.3-1-3", "Example Farm", "rf.3-1-11", REGION], ["Example Farm"]]),
    # member_profiles, 7 rows: the same with identification numbers.
    "member_profiles, with identification": (("agnet", HOST), [
        ["4-4-4", "rf.3-1-2", HELD_MSN, "rf.3-1-3", "Example Farm", "rf.3-1-11", REGION, "rf.3-1-5", "12"],
        ["Example Farm"]]),
    # member_profiles, 8 rows: an unmarked first pair, and no title cell at all.
    "member_profiles, unmarked first pair": (("agnet", HOST), [
        ["4-4-5", "~", OTHER_MSN, "rf.3-1-5", "12", "rf.3-1-2", HELD_MSN, "rf.3-1-11", REGION],
        ["Example Member"]]),
    # member_ag_profiles, 118 rows: msn_id, lcl_id, coordinate, a title the tail does not echo, dns.
    "member_ag_profiles": (("agnet", HOST), [
        ["4-4-6", "rf.3-1-2", HELD_MSN, "rf.3-1-13", NODE, "rf.3-1-1", COORDINATE, "rf.3-1-3", "Example Ag",
         "rf.3-1-9", "example.invalid"], ["Example Ag Profile"]]),
    # member_ag_profiles, 63 rows: the same without dns.
    "member_ag_profiles, no dns": (("agnet", HOST), [
        ["4-4-7", "rf.3-1-2", HELD_MSN, "rf.3-1-13", NODE, "rf.3-1-1", COORDINATE, "rf.3-1-3", "Example Ag"],
        ["Example Ag Profile"]]),
}

#: Rows whose title cell IS their title: ``case -> ((sandbox, msn), raw, the title slot)``.
CONTROLS = {
    "FARM, its own spelling": (("agnet", HOST), [
        ["4-2-1", "rf.3-1-1", "1-1", "rf.3-1-2", encode_label("alpha"), "rf.3-1-3", COORDINATE], ["alpha"]], 4),
    "FARM by claim, its own spelling": (("system", FARMER), [
        ["4-2-1", "rf.3-1-1", "1-1", "rf.3-1-2", encode_label("alpha"), "rf.3-1-3", COORDINATE], ["alpha"]], 4),
    # The `sources` row itself, in a document numbered as it is spelled: its title is rf.3-1-3.
    "the sources row in a REGISTRAR-numbered document": (("system", CLIENT), copy.deepcopy(SHAPES["sources"][1]), 4),
    # network_sources' shape: a title that is an msn id, and the tail says so.
    "REGISTRAR, a title that is an address and is echoed": (("registrar", HOST), [
        ["4-5-1", "rf.3-1-2", HELD_MSN, "rf.3-1-3", HELD_MSN, "rf.3-1-12", "source_binary_ref", "rf.3-1-14",
         "network"], [HELD_MSN]], 4),
    "FARM, a title that is an address and is echoed": (("agnet", HOST), [["4-4-9", "rf.3-1-2", "1-2"], ["1-2"]], 2),
    "FARM, a title that is a single number": (("agnet", HOST), [["4-4-8", "rf.3-1-2", "12"], ["Example"]], 2),
    # product_profiles' shape: a title label the tail does not echo (it echoes the lcl id).
    "FARM, a label the tail does not echo": (("agnet", HOST), [
        ["4-6-1", "rf.3-1-5", "1-3", "rf.3-1-1", "2-4", "rf.3-1-2", encode_label("Example Product"),
         "rf.3-1-28", "x"], ["1-3"]], 6),
    "TAXONOMY": (("taxonomy", HOST), [
        ["4-2-1", "rf.3-1-1", "1", "rf.3-1-2", encode_label("root"), "rf.3-1-9", "common"], ["root"]], 4),
    # SYSTEM's rf.3-1-2 IS a coordinate, and it is not a title cell there.
    "SYSTEM": (("system", HOST), [
        ["4-2-1", "rf.3-1-2", COORDINATE, "rf.3-1-5", encode_label("host")], ["host"]], 4),
}


class _Claimed(unittest.TestCase):
    """The claim tiers hold exactly :data:`CLAIMS` for each test, and are restored after it."""

    def setUp(self) -> None:
        self.enterContext(fr.instance_namespaces_isolated(CLAIMS))

    def assert_refused(self, call, *args, **kwargs) -> str:
        with self.assertRaises(ValueError) as ctx:
            call(*args, **kwargs)
        message = str(ctx.exception)
        self.assertTrue(message.startswith(CODE), message)
        return message


class TheRetitleRefusesEveryLiveShape(_Claimed):
    """`rewrite_title`, the write behind both workbench doors."""

    def test_each_shape_is_refused_and_left_as_it_was(self) -> None:
        for case, ((sandbox, msn), raw) in SHAPES.items():
            with self.subTest(case):
                before = copy.deepcopy(raw)
                self.assert_refused(rewrite_title, raw, "t70_title", sandbox=sandbox, msn_id=msn)
                self.assertEqual(raw, before)

    def test_title_slots_refuses_each_shape(self) -> None:
        for case, ((sandbox, msn), raw) in SHAPES.items():
            with self.subTest(case):
                self.assert_refused(dr.title_slots, raw, sandbox=sandbox, msn_id=msn)

    def test_the_refusal_says_where_and_why_and_names_no_value(self) -> None:
        (sandbox, msn), raw = SHAPES["sources"]
        message = self.assert_refused(rewrite_title, raw, "t70_title", sandbox=sandbox, msn_id=msn)
        for part in ("'4-4-1'", "address", "farm", repr(FARMER), repr("system"), "rf.3-1-2", "msn_id",
                     "registrar", "coordinate"):
            self.assertIn(part, message)
        for value in (HELD_MSN, "Example Source", "source_binary_ref", "website", "t70_title"):
            self.assertNotIn(value, message)

    def test_every_title_cell_is_read_not_only_the_first(self) -> None:
        # A FARM row whose first title cell is a label and whose second holds an msn id.
        raw = [["4-6-2", "rf.3-1-5", "1-3", "rf.3-1-2", encode_label("Example"), "rf.3-1-2", HELD_MSN],
               ["Example"]]
        self.assert_refused(rewrite_title, raw, "t70_title", sandbox="agnet", msn_id=HOST)

    def test_a_claim_only_the_registered_tier_holds(self) -> None:
        # The live `sources` pair is claimed in the REGISTERED tier alone, where the boot replay
        # puts an instance's sandbox_namespaces.
        with fr.instance_namespaces_isolated({}):
            self.assertEqual(fr.register_instance_namespace(FARMER, "system", fr.FARM), "registered")
            (sandbox, msn), raw = SHAPES["sources"]
            self.assert_refused(rewrite_title, raw, "t70_title", sandbox=sandbox, msn_id=msn)


class TheRowsOwnTitleIsWrittenAsBefore(_Claimed):
    """Controls: a row whose title cell is its title is retitled there, and nowhere else."""

    def test_each_control_is_written_at_its_title_cell_only(self) -> None:
        for case, ((sandbox, msn), raw, slot) in CONTROLS.items():
            with self.subTest(case):
                new = rewrite_title(raw, "kale", sandbox=sandbox, msn_id=msn)
                moved = [i for i, (a, b) in enumerate(zip(raw[0], new[0], strict=True)) if a != b]
                self.assertEqual(moved, [slot])
                self.assertEqual(decode_label(new[0][slot]), "kale")
                self.assertEqual(new[1], ["kale", *raw[1][1:]])

    def test_title_slots_names_each_controls_title_cell(self) -> None:
        for case, ((sandbox, msn), raw, slot) in CONTROLS.items():
            with self.subTest(case):
                self.assertEqual(dr.title_slots(raw, sandbox=sandbox, msn_id=msn), (slot,))

    def test_title_slots_names_every_title_cell_in_head_order(self) -> None:
        raw = [["4-6-3", "rf.3-1-5", "1-3", "rf.3-1-2", encode_label("a"), "rf.3-1-7", "9",
                "rf.3-1-2", encode_label("b")], ["a"]]
        self.assertEqual(dr.title_slots(raw, sandbox="agnet", msn_id=HOST), (4, 8))
        self.assertEqual(dr.title_slots([["4-6-4", "rf.3-1-5", "1-3"], ["x"]], sandbox="agnet", msn_id=HOST), ())


class TheRefusalsBeforeItAreUnchanged(_Claimed):
    """The spelling is asked only of a row the retitle would write, after every check before it."""

    def test_a_numbering_nothing_names_is_refused_first(self) -> None:
        (_sandbox, _msn), raw = SHAPES["sources"]
        with self.assertRaisesRegex(ValueError, "^title_numbering_unresolved:"):
            rewrite_title(raw, "t70_title", sandbox="pim", msn_id=CLIENT)

    def test_a_row_without_its_numberings_title_marker_is_still_title_slot_missing(self) -> None:
        cases = {
            # The live `sources` row in a SYSTEM-numbered document: SYSTEM's title is rf.3-1-5.
            "a REGISTRAR-spelled row in SYSTEM": ((SHAPES["sources"][1]), ("system", HOST)),
            # The row test_datum_workbench_mutation_runtime pins: FARM's markers in SYSTEM.
            "a FARM-spelled definition row in SYSTEM": (
                [["4-2-2", "rf.3-1-1", "1", "rf.3-1-2", encode_label("brassica")], ["brassica"]], ("system", HOST)),
        }
        for case, (raw, (sandbox, msn)) in cases.items():
            with self.subTest(case):
                with self.assertRaisesRegex(ValueError, "^title_slot_missing$"):
                    rewrite_title(raw, "t70_title", sandbox=sandbox, msn_id=msn)

    def test_a_record_shape_tail_is_still_not_a_title_row(self) -> None:
        head = SHAPES["sources"][1][0]
        with self.assertRaisesRegex(ValueError, "^not_a_title_row$"):
            rewrite_title([head, {"title": "x"}], "t70_title", sandbox="system", msn_id=FARMER)


# --------------------------------------------------------------------------------------------- #
# The workbook writers. No live definition row is spelled otherwise (logs/l2_workbook_writers_base),
# so these are the shapes either would meet first: a family minted or seeded in the other
# numbering's markers before side-2026-11-03-0076, beside one value the other numbering keeps there.
# --------------------------------------------------------------------------------------------- #
NAME = "lcl_domain"
FARM_SPELLED = [
    [["4-2-1", "rf.3-1-1", "1", "rf.3-1-2", encode_label("root")], ["root"]],
    [["4-2-2", "rf.3-1-1", "1-1", "rf.3-1-2", encode_label("alpha"), "rf.3-1-3", COORDINATE], ["alpha"]],
]
REGISTRAR_SPELLED = [
    [["4-2-1", "rf.3-1-13", "1", "rf.3-1-3", encode_label("root")], ["root"]],
    [["4-2-2", "rf.3-1-13", "1-1", "rf.3-1-3", encode_label("alpha"), "rf.3-1-2", HELD_MSN], ["alpha"]],
]
#: ``case -> (sandbox, msn, rows)``: a family spelled in the numbering the document does not speak.
MISSPELLED = {
    "REGISTRAR's markers in FARM (by name)": ("agnet", HOST, REGISTRAR_SPELLED),
    "REGISTRAR's markers in FARM (by claim)": ("system", FARMER, REGISTRAR_SPELLED),
    "FARM's markers in REGISTRAR (by name)": ("registrar", HOST, FARM_SPELLED),
    "FARM's markers in REGISTRAR (by claim)": ("system", CLIENT, FARM_SPELLED),
}
#: The same families in the numbering they are spelled in.
OWN = {
    "FARM's markers in FARM": ("agnet", HOST, FARM_SPELLED),
    "REGISTRAR's markers in REGISTRAR": ("registrar", HOST, REGISTRAR_SPELLED),
}


def _workbook(sandbox: str, msn: str, rows: list) -> Workbook:
    doc = AuthoritativeDatumDocument(
        document_id=format_canonical_document_id(
            prefix="lv", msn_id=msn, sandbox=sandbox, name=NAME, version_hash="0" * 64),
        source_kind="sandbox_source", document_name=f"{NAME}.json", relative_path=f"{sandbox}/{NAME}.json",
        canonical_name=NAME, tool_id=sandbox,
        rows=tuple(AuthoritativeDatumDocumentRow(datum_address=raw[0][0], raw=copy.deepcopy(raw)) for raw in rows))
    return Workbook(sandbox=sandbox, sheets={NAME: doc})


class RenameNodeRefusesAFamilySpelledOtherwise(_Claimed):

    def test_a_rename_in_a_family_spelled_otherwise_is_refused_and_writes_nothing(self) -> None:
        # Before: "1-1" wrote the title blob over the msn id (or the coordinate) the other numbering
        # keeps after this one's title marker; "1" renamed the tail and left the head's title as it was.
        for case, (sandbox, msn, rows) in MISSPELLED.items():
            for node in ("1", "1-1"):
                with self.subTest(case, node=node):
                    workbook = _workbook(sandbox, msn, rows)
                    before = workbook.sheet(NAME)
                    self.assert_refused(RenameNode(NAME, node, "renamed").apply, workbook)
                    self.assertIs(workbook.sheet(NAME), before)

    def test_a_rename_in_a_family_of_its_own_spelling_is_as_before(self) -> None:
        for case, (sandbox, msn, rows) in OWN.items():
            with self.subTest(case):
                delta = RenameNode(NAME, "1-1", "renamed").apply(_workbook(sandbox, msn, rows))
                [row] = [r for r in delta.touched_sheets[NAME].rows if r.datum_address == "4-2-2"]
                expected = copy.deepcopy(rows[1])
                expected[0][4], expected[1] = encode_label("renamed"), ["renamed"]
                self.assertEqual(row.raw, expected)

    def test_a_bare_id_pair_still_renames_its_tail(self) -> None:
        delta = RenameNode(NAME, "1", "renamed").apply(
            _workbook("registrar", HOST, [[["4-2-1", "rf.3-1-13", "1"], ["root"]]]))
        self.assertEqual(delta.touched_sheets[NAME].rows[0].raw, [["4-2-1", "rf.3-1-13", "1"], ["renamed"]])


class MintNodeRefusesAFamilySpelledOtherwise(_Claimed):

    def test_a_mint_into_a_family_spelled_otherwise_is_refused_and_writes_nothing(self) -> None:
        # Before: the mint wrote its own numbering's markers beside rows that speak the other's.
        for case, (sandbox, msn, rows) in MISSPELLED.items():
            with self.subTest(case):
                workbook = _workbook(sandbox, msn, rows)
                before = workbook.sheet(NAME)
                self.assert_refused(MintNode(NAME, "1-2", "beta").apply, workbook)
                self.assertIs(workbook.sheet(NAME), before)

    def test_a_mint_into_a_family_of_its_own_spelling_is_as_before(self) -> None:
        for case, (sandbox, msn, rows) in OWN.items():
            with self.subTest(case):
                delta = MintNode(NAME, "1-2", "beta").apply(_workbook(sandbox, msn, rows))
                minted = delta.touched_sheets[NAME].rows[-1].raw
                self.assertEqual(minted, [["4-2-3", rows[0][0][1], "1-2", rows[0][0][3], encode_label("beta")],
                                          ["beta"]])

    def test_the_structural_refusals_still_come_first(self) -> None:
        sandbox, msn, rows = MISSPELLED["REGISTRAR's markers in FARM (by name)"]
        with self.assertRaisesRegex(ValueError, "^node already defined"):
            MintNode(NAME, "1-1", "x").apply(_workbook(sandbox, msn, rows))


class TheCompiledOpsOfAnEditedWorkbook(_Claimed):
    """What the `apply_workbook` verb plans: `compile_workbook`, then `plan_migration`."""

    def _edited(self, sandbox: str, msn: str, rows: list, *, add: list | None = None) -> tuple[Workbook, Workbook]:
        baseline = _workbook(sandbox, msn, rows)
        edited_rows = [[list(raw[0]), [f"new_{raw[1][0]}"]] for raw in rows] if add is None else [*rows, add]
        return baseline, _workbook(sandbox, msn, edited_rows)

    def test_a_tail_edit_compiles_to_renames_the_plan_refuses(self) -> None:
        baseline, edited = self._edited("agnet", HOST, REGISTRAR_SPELLED)
        ops = compile_workbook(baseline, edited)
        self.assertEqual(sorted(type(op).__name__ for op in ops), ["RenameNode", "RenameNode"])
        self.assert_refused(plan_migration, baseline, ops)

    def test_an_added_row_compiles_to_a_mint_the_plan_refuses(self) -> None:
        added = [["4-2-3", "rf.3-1-13", "1-2", "rf.3-1-3", encode_label("beta")], ["beta"]]
        baseline, edited = self._edited("agnet", HOST, REGISTRAR_SPELLED, add=added)
        ops = compile_workbook(baseline, edited)
        self.assertEqual([type(op).__name__ for op in ops], ["MintNode"])
        self.assert_refused(plan_migration, baseline, ops)


if __name__ == "__main__":
    unittest.main()
