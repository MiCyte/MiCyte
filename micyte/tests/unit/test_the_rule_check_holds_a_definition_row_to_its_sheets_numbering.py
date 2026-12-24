"""The workbook rule check refuses a definition row whose markers are not its sheet's numbering's
(side-2026-11-03-0147).

`plan_migration` runs `check_step` on the workbook a plan would leave, and so does the executor's
verify after it writes; a HARD finding refuses the plan (and restores the backup). Until 2026-11-03
nothing there asked which numbering a definition row speaks. A definition row is recognised by the
UNION of three numberings' node-id markers (`refs._is_definition_head`: ``rf.3-1-1``,
``rf.3-1-5``, ``rf.3-1-13``), and in REGISTRAR and ARCHETYPE numbering ``rf.3-1-1`` is the
``coordinate`` and ``rf.3-1-2`` the ``msn_id``; GLYPH names neither. So a row such as
``[4-2-3, rf.3-1-1, 1-2, rf.3-1-2, <title blob>]`` -- the row the workbook mint wrote into every
sheet before side-2026-11-03-0076 -- planned clean in a REGISTRAR, ARCHETYPE or GLYPH sheet. A
read-only snapshot of the live store the same day (evidence mint-node-2026-11-03/round2, logs/l1)
holds 13,198 definition rows in 69 documents and none breaks the rule: the census found 0, and on
all 58 REGISTRAR, ARCHETYPE and GLYPH documents the row above, appended, planned clean.

Now a definition row's node id marker must be one its sheet's numbering reads as a node id
(`refs.node_ref_markers_for`: ``txa_id``, ``lcl_id``), and its title pair, when it carries one,
must sit after the marker that numbering names the title (`datum_resolve.title_marker`). The
numbering is the one the sheet's own canonical id names, as for every title writer. A sheet whose
numbering nothing names is not judged; the check says so in an advisory instead. The finding names
the sheet, the row, the markers and the numbering, never a cell's value.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from micyte.core.datum_documents import (
    AuthoritativeDatumDocument,
    AuthoritativeDatumDocumentRow,
)
from micyte.core.datum_ops import InsertRow, Workbook, check_step, plan_migration
from micyte.core.datum_ops import field_registry as fr
from micyte.core.datum_ops.datum_resolve import encode_label
from micyte.core.datum_ops.migrate import MigrationError
from micyte.core.document_naming import format_canonical_document_id

CLIENT, HOST = "3-2-3-99-1", "3-2-3-99-2"
CLAIMS = {(CLIENT, "system"): fr.REGISTRAR, (HOST, "system"): fr.SYSTEM}
NAME = "lcl_domain"
FARM_PAIR = ("rf.3-1-1", "rf.3-1-2")
LCL_PAIR = ("rf.3-1-13", "rf.3-1-3")
RULE = "definition_marker_otherwise"
#: The brief's row: FARM's txa_id and title, a node and a title blob.
FARM_SPELLED = [["4-2-3", "rf.3-1-1", "1-2", "rf.3-1-2", encode_label("beta")], ["beta"]]

#: case -> (sandbox, msn, the markers its definition family speaks)
OTHERS = {
    "REGISTRAR by name": ("registrar", HOST, LCL_PAIR),
    "REGISTRAR by claim": ("system", CLIENT, LCL_PAIR),
    "ARCHETYPE": ("archetype", HOST, LCL_PAIR),
    "GLYPH": ("glyph", HOST, LCL_PAIR),
}
FARMLIKE = {
    "FARM": ("agnet", HOST, FARM_PAIR),
    "TAXONOMY": ("taxonomy", HOST, FARM_PAIR),
}


def _family(pair: tuple[str, str]) -> list:
    node, title = pair
    return [[["4-2-1", node, "1", title, encode_label("root")], ["root"]],
            [["4-2-2", node, "1-1", title, encode_label("alpha")], ["alpha"]]]


def _sheet(sandbox: str, msn: str, rows: list, *, document_id: str = "") -> AuthoritativeDatumDocument:
    return AuthoritativeDatumDocument(
        document_id=document_id or format_canonical_document_id(
            prefix="lv", msn_id=msn, sandbox=sandbox, name=NAME, version_hash="0" * 64),
        source_kind="sandbox_source", document_name=f"{NAME}.json",
        relative_path=f"{sandbox}/{NAME}.json", canonical_name=NAME, tool_id=sandbox,
        rows=tuple(AuthoritativeDatumDocumentRow(datum_address=raw[0][0], raw=raw) for raw in rows))


def _workbook(sandbox: str, msn: str, rows: list, **kw) -> Workbook:
    return Workbook(sandbox=sandbox, sheets={NAME: _sheet(sandbox, msn, rows, **kw)})


def _findings(report, row: str = "4-2-3") -> list[str]:
    return [h for h in report.hard if h.startswith(f"{NAME}:{row} ") and RULE in h]


class _Claimed(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(fr.instance_namespaces_isolated(CLAIMS))


class ARowInAnotherNumberingsMarkersIsHard(_Claimed):
    def test_the_rule_check_reports_it_hard(self) -> None:
        for case, (sandbox, msn, pair) in OTHERS.items():
            with self.subTest(case):
                report = check_step(_workbook(sandbox, msn, [*_family(pair), FARM_SPELLED]))
                self.assertEqual(len(_findings(report)), 1, report.hard)
                self.assertFalse(report.ok)

    def test_the_plan_that_would_leave_it_is_refused(self) -> None:
        for case, (sandbox, msn, pair) in OTHERS.items():
            with self.subTest(case):
                baseline = _workbook(sandbox, msn, _family(pair))
                with self.assertRaises(MigrationError) as ctx:
                    plan_migration(baseline, [InsertRow(NAME, "4-2-3", FARM_SPELLED)])
                self.assertIn(f"{NAME}:4-2-3 {RULE}", str(ctx.exception))

    def test_a_wrong_node_id_or_a_wrong_title_alone_is_enough(self) -> None:
        sandbox, msn, pair = OTHERS["REGISTRAR by name"]
        for case, raw in {
            "the coordinate as the node id": [["4-2-3", "rf.3-1-1", "1-2", "rf.3-1-3", encode_label("beta")], ["beta"]],
            "the msn id as the title": [["4-2-3", "rf.3-1-13", "1-2", "rf.3-1-2", encode_label("beta")], ["beta"]],
            "a bare id pair on the coordinate": [["4-2-3", "rf.3-1-1", "1-2"], ["beta"]],
            "FARM's lcl_id": [["4-2-3", "rf.3-1-5", "1-2", "rf.3-1-3", encode_label("beta")], ["beta"]],
        }.items():
            with self.subTest(case):
                self.assertEqual(len(_findings(check_step(_workbook(sandbox, msn, [*_family(pair), raw])))), 1)

    def test_a_system_definition_row_is_held_to_systems_own_pair(self) -> None:
        # SYSTEM borrows lcl_id at 3-1-13 (2026-11-20) and names its own title at 3-1-5, so that
        # pair is a definition there and REGISTRAR's title marker (SYSTEM's msn_id) is not.
        rows = [[["4-2-1", "rf.3-1-13", "1", "rf.3-1-5", encode_label("root")], ["root"]]]
        self.assertEqual(_findings(check_step(_workbook("system", HOST, rows)), "4-2-1"), [])
        registrar_spelled = [[["4-2-1", "rf.3-1-13", "1", "rf.3-1-3", encode_label("root")], ["root"]]]
        self.assertEqual(len(_findings(check_step(_workbook("system", HOST, registrar_spelled)), "4-2-1")), 1)

    def test_a_numbering_that_numbers_no_node_id_holds_no_definition(self) -> None:
        # A numbering that names neither txa_id nor lcl_id: a row there that reads as a definition
        # cannot be one (MintNode refuses it node_id_undeclared). SYSTEM, with its borrow taken away.
        rows = [[["4-2-1", "rf.3-1-13", "1", "rf.3-1-5", encode_label("root")], ["root"]]]
        with mock.patch.dict(fr.EXTRA_FIELDS, {fr.SYSTEM: {}}):
            self.assertEqual(len(_findings(check_step(_workbook("system", HOST, rows)), "4-2-1")), 1)

    def test_the_finding_names_markers_and_numbering_never_a_value(self) -> None:
        sandbox, msn, pair = OTHERS["REGISTRAR by name"]
        raw = [["4-2-3", "rf.3-1-1", "1-1-1-1-9", "rf.3-1-2", encode_label("zz_distinct_title")], ["zz_distinct_title"]]
        [finding] = _findings(check_step(_workbook(sandbox, msn, [*_family(pair), raw])))
        for part in ("rf.3-1-1", "rf.3-1-2", "registrar", "rf.3-1-13", "rf.3-1-3", repr(HOST)):
            self.assertIn(part, finding)
        for value in ("1-1-1-1-9", encode_label("zz_distinct_title"), "zz_distinct_title"):
            self.assertNotIn(value, finding)


class ARowInItsOwnNumberingsMarkersIsNot(_Claimed):
    def test_every_numbering_reads_its_own_family_clean(self) -> None:
        for case, (sandbox, msn, pair) in {**OTHERS, **FARMLIKE}.items():
            with self.subTest(case):
                report = check_step(_workbook(sandbox, msn, _family(pair)))
                self.assertEqual([h for h in report.hard if RULE in h], [])

    def test_farm_and_taxonomy_read_that_row_as_their_own(self) -> None:
        for case, (sandbox, msn, pair) in FARMLIKE.items():
            with self.subTest(case):
                self.assertEqual(_findings(check_step(_workbook(sandbox, msn, [*_family(pair), FARM_SPELLED]))), [])

    def test_a_further_pair_is_not_judged_here(self) -> None:
        # The live 4-4 rows carry rf.3-1-12 (mss_source_binary) after their glyph, in either order.
        sandbox, msn, pair = OTHERS["REGISTRAR by name"]
        raw = [["4-4-1", *pair[:1], "1-2", pair[1], encode_label("beta"), "rf.3-1-12", "src", "rf.3-1-13", "1"],
               ["beta"]]
        self.assertEqual(_findings(check_step(_workbook(sandbox, msn, [*_family(pair), raw])), "4-4-1"), [])


class ASheetWhoseNumberingNothingNamesIsNotJudged(_Claimed):
    def test_it_is_said_in_an_advisory_not_refused(self) -> None:
        cases = {
            "pim, unclaimed": _workbook("pim", CLIENT, [*_family(LCL_PAIR), FARM_SPELLED]),
            "a non-canonical id": _workbook("registrar", HOST, [*_family(LCL_PAIR), FARM_SPELLED],
                                            document_id="lcl_domain.json"),
        }
        for case, workbook in cases.items():
            with self.subTest(case):
                report = check_step(workbook)
                self.assertEqual([h for h in report.hard if RULE in h], [])
                self.assertEqual(len([a for a in report.advisory if RULE in a]), 1, report.advisory)


if __name__ == "__main__":
    unittest.main()
