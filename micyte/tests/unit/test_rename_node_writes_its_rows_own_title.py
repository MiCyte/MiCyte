"""The workbook op `RenameNode` writes the title cell its row's OWN numbering names, and no other.

`RenameNode` is the second retitle writer (side-2026-11-03-0065; the first was
`datum_resolve.rewrite_title`, side-2026-11-03-0049). `compile_workbook` emits one for every
definition row whose tail title changed, and the datum workbench's `apply_workbook` verb plans
and writes it. Until 2026-11-03 it rewrote the cell after EVERY `rf.3-1-2` token in the head, at
any slot, whatever the sheet's numbering. `rf.3-1-2` is the title only in FARM and TAXONOMY
numbering: it is `msn_id` in REGISTRAR and ARCHETYPE, `coordinate` in SYSTEM, and no field at
all in GLYPH. So a tail edit of two registrar lcl rows compiled to two renames that left one
row's head title as it was under the new tail and wrote the other row's `msn_id` with the title.

Now the marker comes from :func:`datum_resolve.title_marker` for the ``(msn, sandbox)`` of the
row's own document (its canonical id), and only odd, marker slots are read as markers. FARM and
TAXONOMY rows come out byte for byte as they did before. A document whose numbering nothing names
is refused, as the retitle refuses it.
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
from micyte.core.datum_ops import RenameNode, Workbook, compile_workbook, labels, plan_migration
from micyte.core.datum_ops import field_registry as fr
from micyte.core.datum_ops.datum_resolve import decode_label, encode_label
from micyte.core.document_naming import format_canonical_document_id
from micyte.core.instance_scope import use_instance

#: Two synthetic instances (no party's msn), claimed the way the portal's boot replay claims an
#: instance's sandboxes: CLIENT's core ``system`` speaks REGISTRAR (the live shape of every
#: client instance) and HOST's speaks SYSTEM; ``books`` is a FARM-claimed instance sandbox. Every
#: other sandbox below is one whose NAME answers alone.
CLIENT = "3-2-3-99-1"
HOST = "3-2-3-99-2"
CLAIMS = {(CLIENT, "system"): fr.REGISTRAR, (HOST, "system"): fr.SYSTEM, (CLIENT, "books"): fr.FARM}
#: What a REGISTRAR/ARCHETYPE row keeps after rf.3-1-2 (msn_id), and a HOPS-shaped token: what
#: SYSTEM keeps after rf.3-1-2 and REGISTRAR after rf.3-1-1 (coordinate).
MSN_CELL = "3-2-3-17"
COORDINATE = "0-0-0-507-822-0-0-0"
OLD, NEW = "old_name", "new_name"


def _sheet(sandbox: str, msn: str, name: str, rows: list, *, document_id: str = "") -> AuthoritativeDatumDocument:
    return AuthoritativeDatumDocument(
        document_id=document_id or format_canonical_document_id(
            prefix="lv", msn_id=msn, sandbox=sandbox, name=name, version_hash="0" * 64),
        source_kind="sandbox_source", document_name=f"{name}.json",
        relative_path=f"{sandbox}/{name}.json", canonical_name=name, tool_id=sandbox,
        rows=tuple(AuthoritativeDatumDocumentRow(datum_address=raw[0][0], raw=raw) for raw in rows))


def _renamed(sandbox: str, msn: str, raw: list, new_title: str = NEW, **sheet_kw) -> list:
    """The row as `RenameNode` leaves it, renaming the node ``raw`` defines."""
    name = "lcl_domain"
    workbook = Workbook(sandbox=sandbox, sheets={name: _sheet(sandbox, msn, name, [raw], **sheet_kw)})
    delta = RenameNode(name, str(raw[0][2]), new_title).apply(workbook)
    [row] = delta.touched_sheets[name].rows
    return row.raw


def _renamed_before(raw: list, new_title: str = NEW) -> list:
    """`RenameNode`'s row rewrite as it stood at ab4126bd, kept as the FARM/TAXONOMY reference:
    the cell after every ``rf.3-1-2`` token at ANY slot, and the tail replaced by the title."""
    head = list(raw[0])
    for i in range(1, len(head) - 1):
        if str(head[i]) == "rf.3-1-2":
            head[i + 1] = labels.encode_label_bits(labels.label_for_encoding(new_title))
    return [head, [new_title]]


def _changed(before: list, after: list) -> list[int]:
    """The head slots a rename rewrote (a rename never changes the head's length)."""
    assert len(before) == len(after), (before, after)
    return [i for i, (a, b) in enumerate(zip(before, after, strict=True)) if a != b]


class _Claimed(unittest.TestCase):
    """The claim tiers hold exactly :data:`CLAIMS` for each test, and are restored after it."""

    def setUp(self) -> None:
        self.enterContext(fr.instance_namespaces_isolated(CLAIMS))


class FarmAndTaxonomyAreByteIdenticalToBefore(_Claimed):
    """In FARM and TAXONOMY numbering ``rf.3-1-2`` IS the title, so nothing may change there."""

    PAIRS = (("agnet", HOST), ("books", CLIENT), ("taxonomy", HOST))  # FARM by name, by claim; TAXONOMY

    def _rows(self) -> dict[str, list]:
        nid, title = labels.RF_NODE_ID, labels.RF_TITLE
        return {
            "a txa definition": [["4-2-1", nid, "1-1", title, encode_label(OLD)], [OLD]],
            "with a common name and an icon": [
                ["4-2-1", nid, "1-1", title, encode_label(OLD), "rf.3-1-9", encode_label("kale"),
                 "rf.3-1-10", "0-0-11"], [OLD]],
            "an lcl definition": [["4-3-1", labels.RF_LCL_ID, "1-1", title, encode_label(OLD)], [OLD]],
            "a bare id pair": [["4-2-1", nid, "1-1"], [OLD]],
            "two title pairs": [["4-2-1", nid, "1-1", title, encode_label(OLD), title, encode_label(OLD)], [OLD]],
        }

    def test_every_shape_comes_out_as_it_did_before(self) -> None:
        for sandbox, msn in self.PAIRS:
            for shape, raw in self._rows().items():
                for new_title in (NEW, "a_title_" + "x" * 70):
                    with self.subTest(sandbox=sandbox, msn=msn, shape=shape, long=len(new_title) > 64):
                        self.assertEqual(_renamed(sandbox, msn, raw, new_title),
                                         _renamed_before(raw, new_title))

    def test_the_title_cell_is_rewritten_and_the_tail_synced(self) -> None:
        raw = self._rows()["a txa definition"]
        for sandbox, msn in self.PAIRS:
            with self.subTest(sandbox=sandbox, msn=msn):
                new_raw = _renamed(sandbox, msn, raw)
                self.assertEqual(_changed(raw[0], new_raw[0]), [4])
                self.assertEqual(decode_label(new_raw[0][4]), NEW)
                self.assertEqual(new_raw[1], [NEW])


class OtherNumberingsWriteTheirOwnTitle(_Claimed):
    """REGISTRAR, ARCHETYPE, SYSTEM and GLYPH name their title elsewhere, and their rf.3-1-2 (and
    coordinate) cells are never the title's."""

    def test_registrar_and_archetype_never_touch_msn_id_or_coordinate(self) -> None:
        # The registrar's lcl row shape (rf.3-1-13 id pair, rf.3-1-3 title) carrying an msn_id
        # and a coordinate pair too. ARCHETYPE numbers all three alike below 3-1-28.
        raw = [["4-2-2", "rf.3-1-13", "1-2", "rf.3-1-3", encode_label(OLD),
                "rf.3-1-2", MSN_CELL, "rf.3-1-1", COORDINATE], [OLD]]
        for sandbox, msn in (("registrar", HOST), ("system", CLIENT), ("archetype", HOST)):
            with self.subTest(sandbox=sandbox, msn=msn):
                new_raw = _renamed(sandbox, msn, raw)
                self.assertEqual(new_raw[0][6], MSN_CELL, "the msn_id cell was written")
                self.assertEqual(new_raw[0][8], COORDINATE, "the coordinate cell was written")
                self.assertEqual(_changed(raw[0], new_raw[0]), [4])
                self.assertEqual(decode_label(new_raw[0][4]), NEW)
                self.assertEqual(new_raw[1], [NEW])

    def test_a_row_with_only_its_own_title_gets_a_head_that_agrees_with_its_tail(self) -> None:
        # The first n1 row: nothing at rf.3-1-2, so the old walk rewrote no head cell at all and
        # left the head title saying OLD under a tail saying NEW.
        raw = [["4-2-1", "rf.3-1-13", "1-1", "rf.3-1-3", encode_label(OLD)], [OLD]]
        for sandbox, msn in (("registrar", HOST), ("system", CLIENT), ("archetype", HOST), ("glyph", HOST)):
            with self.subTest(sandbox=sandbox, msn=msn):
                new_raw = _renamed(sandbox, msn, raw)
                self.assertEqual(decode_label(new_raw[0][4]), NEW, "the head title went stale")
                self.assertEqual(new_raw[1], [NEW])

    def test_system_never_touches_coordinate_or_msn_id(self) -> None:
        # SYSTEM: rf.3-1-2 coordinate, rf.3-1-3 msn_id, rf.3-1-5 title.
        raw = [["4-3-1", "rf.3-1-13", "1-1", "rf.3-1-5", encode_label(OLD),
                "rf.3-1-2", COORDINATE, "rf.3-1-3", HOST], [OLD]]
        new_raw = _renamed("system", HOST, raw)
        self.assertEqual(new_raw[0][6], COORDINATE, "the coordinate cell was written")
        self.assertEqual(new_raw[0][8], HOST, "the msn_id cell was written")
        self.assertEqual(_changed(raw[0], new_raw[0]), [4])
        self.assertEqual(decode_label(new_raw[0][4]), NEW)

    def test_glyph_rewrites_its_title_and_nothing_else(self) -> None:
        # GLYPH declares no field at rf.3-1-2: a cell there is not the title's either.
        raw = [["4-1-1", "rf.3-1-13", "1-1", "rf.3-1-3", encode_label(OLD), "rf.3-1-2", MSN_CELL], [OLD]]
        new_raw = _renamed("glyph", HOST, raw)
        self.assertEqual(_changed(raw[0], new_raw[0]), [4])
        self.assertEqual(new_raw[0][6], MSN_CELL)

    def test_a_marker_token_in_a_magnitude_slot_is_not_the_marker(self) -> None:
        # Markers sit at odd slots. A magnitude that happens to equal the title marker (here the
        # value of an rf.3-1-9 pair) is data, so the slot after it -- the rf.3-1-8 MARKER -- must
        # not be overwritten with a title blob.
        for sandbox, msn, title in (("registrar", HOST, "rf.3-1-3"), ("agnet", HOST, "rf.3-1-2")):
            raw = [["4-2-1", "rf.3-1-13", "1-1", title, encode_label(OLD),
                    "rf.3-1-9", title, "rf.3-1-8", "x@example.org"], [OLD]]
            with self.subTest(sandbox=sandbox):
                new_raw = _renamed(sandbox, msn, raw)
                self.assertEqual(_changed(raw[0], new_raw[0]), [4])
                self.assertEqual(new_raw[0][7], "rf.3-1-8")


class TheNumberingIsTheDocumentsOwn(_Claimed):
    """Which numbering is read off the row's DOCUMENT id: its ``(msn, sandbox)``."""

    def test_the_documents_pair_answers_inside_another_instances_scope(self) -> None:
        raw = [["4-3-1", "rf.3-1-13", "1-1", "rf.3-1-5", encode_label(OLD),
                "rf.3-1-3", encode_label(OLD)], [OLD]]
        with use_instance(CLIENT):  # CLIENT's own `system` speaks REGISTRAR (title rf.3-1-3)
            self.assertEqual(_changed(raw[0], _renamed("system", HOST, raw)[0]), [4])
        with use_instance(HOST):    # HOST's own `system` speaks SYSTEM (title rf.3-1-5)
            self.assertEqual(_changed(raw[0], _renamed("system", CLIENT, raw)[0]), [6])

    def test_the_workbooks_label_does_not_override_the_document(self) -> None:
        # A workbook labelled `agnet` (FARM) holding a registrar document: the row is REGISTRAR.
        raw = [["4-2-2", "rf.3-1-13", "1-2", "rf.3-1-3", encode_label(OLD), "rf.3-1-2", MSN_CELL], [OLD]]
        sheet = _sheet("registrar", HOST, "lcl_domain", [raw])
        delta = RenameNode("lcl_domain", "1-2", NEW).apply(Workbook(sandbox="agnet", sheets={"lcl_domain": sheet}))
        [row] = delta.touched_sheets["lcl_domain"].rows
        self.assertEqual(_changed(raw[0], row.raw[0]), [4])
        self.assertEqual(row.raw[0][6], MSN_CELL)

    def test_a_document_whose_numbering_nothing_names_is_refused(self) -> None:
        # `pim` and an unclaimed `system` are instance sandboxes nothing claims; the name-keyed
        # fallback would read the second as SYSTEM and write rf.3-1-5's cell. A non-canonical id
        # and a sandbox-less `stl.` id name no pair at all.
        raw = [["4-2-1", "rf.3-1-13", "1-1", "rf.3-1-3", encode_label(OLD), "rf.3-1-2", MSN_CELL], [OLD]]
        cases = {
            "pim, unclaimed": {"sandbox": "pim", "msn": CLIENT},
            "system, unclaimed": {"sandbox": "system", "msn": "3-2-3-99-3"},
            "a non-canonical id": {"sandbox": "registrar", "msn": HOST, "document_id": "lcl_domain.json"},
            "a sandbox-less id": {"sandbox": "registrar", "msn": HOST, "document_id": format_canonical_document_id(
                prefix="stl", msn_id=HOST, sandbox=None, name="lcl_domain", version_hash="0" * 64)},
        }
        for case, kw in cases.items():
            with self.subTest(case):
                with self.assertRaises(ValueError) as ctx:
                    _renamed(kw["sandbox"], kw["msn"], raw, document_id=kw.get("document_id", ""))
                self.assertTrue(str(ctx.exception).startswith("title_numbering_unresolved:"),
                                str(ctx.exception))

    def test_a_numbering_that_declares_no_title_is_refused(self) -> None:
        untitled = {name: addr for name, addr in fr.FIELD_ADDRESS[fr.GLYPH].items() if name != "title"}
        raw = [["4-1-1", "rf.3-1-13", "1-1", "rf.3-1-3", encode_label(OLD)], [OLD]]
        with mock.patch.dict(fr.FIELD_ADDRESS, {fr.GLYPH: untitled}):
            with self.assertRaises(ValueError) as ctx:
                _renamed("glyph", HOST, raw)
        self.assertTrue(str(ctx.exception).startswith("title_undeclared:"), str(ctx.exception))


class TheN1ShapeThroughTheCompiler(_Claimed):
    """The rows the 0049 fix found (logs/n1): two REGISTRAR lcl rows, a tail-title edit of each,
    through `compile_workbook` and the planner the `apply_workbook` verb runs."""

    ROWS = [
        [["4-2-1", "rf.3-1-13", "1-1", "rf.3-1-3", encode_label("old_name")], ["old_name"]],
        [["4-2-2", "rf.3-1-13", "1-2", "rf.3-1-3", encode_label("place"), "rf.3-1-2", MSN_CELL], ["place"]],
    ]

    def _workbooks(self) -> tuple[Workbook, Workbook]:
        edited_rows = [[list(raw[0]), [f"new_{raw[1][0]}"]] for raw in self.ROWS]
        baseline = Workbook(sandbox="registrar", sheets={
            "lcl_domain": _sheet("registrar", HOST, "lcl_domain", self.ROWS)})
        edited = Workbook(sandbox="registrar", sheets={
            "lcl_domain": _sheet("registrar", HOST, "lcl_domain", edited_rows)})
        return baseline, edited

    def test_the_compiler_infers_one_rename_per_row(self) -> None:
        ops = compile_workbook(*self._workbooks())
        self.assertEqual([(type(op).__name__, op.node_addr, op.new_title) for op in ops],
                         [("RenameNode", "1-1", "new_old_name"), ("RenameNode", "1-2", "new_place")])

    def test_the_plan_writes_each_rows_title_and_never_its_msn_id(self) -> None:
        baseline, edited = self._workbooks()
        plan = plan_migration(baseline, compile_workbook(baseline, edited))
        rows = {r.datum_address: r.raw for r in plan.final_workbook.sheet("lcl_domain").rows}
        self.assertEqual(rows["4-2-1"], [["4-2-1", "rf.3-1-13", "1-1", "rf.3-1-3",
                                          encode_label("new_old_name")], ["new_old_name"]])
        self.assertEqual(rows["4-2-2"], [["4-2-2", "rf.3-1-13", "1-2", "rf.3-1-3", encode_label("new_place"),
                                          "rf.3-1-2", MSN_CELL], ["new_place"]])
        self.assertEqual(sorted(plan.touched), ["lcl_domain"])


#: side-2026-11-03-0072: synthetic instances whose `system` is claimed ONLY in the registered tier,
#: where the portal's boot replay puts an instance's ``sandbox_namespaces``.
R_CLIENT, R_HOST, R_FARMER = "3-2-3-99-31", "3-2-3-99-32", "3-2-3-99-38"
REGISTERED = {(R_CLIENT, "system"): fr.REGISTRAR, (R_HOST, "system"): fr.SYSTEM, (R_FARMER, "system"): fr.FARM}


class AClaimOnlyTheRegisteredTierHolds(unittest.TestCase):
    """side-2026-11-03-0072. On live most pairs are claimed in the REGISTERED tier alone (22 of 25
    on 2026-11-03: the boot replay registers 22, the code declares 3), and every case above seeds
    the DECLARED tier, so a `title_marker` that read only that tier passed them all and only
    `title_marker`'s own tests caught it. Here the declared tier is EMPTY and each pair is
    registered, as the replay registers it."""

    def setUp(self) -> None:
        self.enterContext(fr.instance_namespaces_isolated({}))
        for (msn, sandbox), numbering in REGISTERED.items():
            self.assertEqual(fr.claimed_namespace(msn, sandbox), "", f"{(msn, sandbox)} claimed already")
            self.assertEqual(fr.register_instance_namespace(msn, sandbox, numbering), "registered")
        self.assertEqual(fr.declared_instance_namespaces(), {})
        registered = fr.registered_instance_namespaces()
        self.assertEqual({pair: registered.get(pair) for pair in REGISTERED}, REGISTERED)

    def test_each_registered_pair_renames_its_own_title_cell(self) -> None:
        # One head carrying all three numberings' title markers, each pair at its own slot:
        # rf.3-1-3 (REGISTRAR's title) at 4, rf.3-1-5 (SYSTEM's) at 6, rf.3-1-2 (FARM's) at 8.
        raw = [["4-3-1", "rf.3-1-13", "1-1", "rf.3-1-3", encode_label(OLD), "rf.3-1-5", encode_label(OLD),
                "rf.3-1-2", encode_label(OLD)], [OLD]]
        for msn, slot in ((R_CLIENT, 4), (R_HOST, 6), (R_FARMER, 8)):
            with self.subTest(numbering=REGISTERED[(msn, "system")]):
                new_raw = _renamed("system", msn, raw)
                self.assertEqual(_changed(raw[0], new_raw[0]), [slot])
                self.assertEqual(decode_label(new_raw[0][slot]), NEW)
                self.assertEqual(new_raw[1], [NEW])

    def test_an_unregistered_pair_of_the_same_shape_is_refused(self) -> None:
        # The control: the same sandbox under an instance nothing registered.
        raw = [["4-2-1", "rf.3-1-13", "1-1", "rf.3-1-3", encode_label(OLD)], [OLD]]
        with self.assertRaises(ValueError) as ctx:
            _renamed("system", "3-2-3-99-39", raw)
        self.assertTrue(str(ctx.exception).startswith("title_numbering_unresolved:"), str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
