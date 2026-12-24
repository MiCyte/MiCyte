"""`MintNode` writes every pair of the row the editor sent, at the next address of that row's own
family (side-2026-11-03-0145, side-2026-11-03-0146).

`compile_workbook` emits a `MintNode` for every definition row an edited workbook adds, and the
datum workbench's `apply_workbook` verb plans and writes it. Until 2026-11-03 the op was handed the
node and the title of the editor's row and nothing else. It wrote ``[row, <node id>, node, <title>,
<title blob>]``, two pairs, one past the highest iteration of the sheet's ONE definition family,
and it refused a sheet that holds more than one.

A read-only snapshot of the live store the same day (evidence mint-node-2026-11-03/round2, logs/l1
and l1b) holds 69 documents with definition rows, and that two-pair row fits few of them:

* 0145: every definition row of glyph's and taxonomy's ``lcl_domain`` (98 and 164 rows) and of
  taxonomy's ``1-1-2-3`` (18) carries a third pair: a glyph or icon node on the numbering's node
  id, or an ``lcl_id``. The mint dropped it, and filed the two-pair row in the three-pair family
  ``4-3``, which the store's replace door refuses (I7). It did the same on 35 slot documents whose
  rows are a bare id pair (``4-1``): 38 of the 42 one-family documents it reached.
* 0146: 27 documents hold two or three definition families, ``4-3`` and ``4-4`` in 26
  ``lcl_domain`` documents and ``4-2``, ``4-3`` and ``4-4`` in taxonomy's ``txa``, and the mint
  refused each one ("sheet has multiple definition families"). `mutate_txa`'s mint op could not
  mint in the live taxonomy at all.

Now the op is handed the row and writes it: the node id pair and the title pair first, the way
every definition row of every numbering carries them, each marker the one the sheet's numbering
names (a row spelled in another numbering is refused); then every further pair, in the order the
row holds it; then the row's tail. Its family is its pair count, as the store's I7 rule and
`row_address.next_row_address` say, and it lands one past that family's highest iteration (I8).
A row is refused only when its family cannot be told: when its own address names another family
than its pair count, or when the sheet files definition rows of that pair count in another family.
No live document does either.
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
from micyte.core.datum_ops import MintNode, Workbook, compile_workbook, plan_migration
from micyte.core.datum_ops import field_registry as fr
from micyte.core.datum_ops.datum_resolve import encode_label
from micyte.core.document_naming import format_canonical_document_id
from micyte.core.instance_scope import use_instance
from micyte.core.mss.invariants import check_replaced_rows

#: Synthetic instances (no party's msn). CLIENT's core ``system`` speaks REGISTRAR, claimed the way
#: the portal's boot replay claims a client instance's; every other sandbox below is one whose NAME
#: answers alone.
CLIENT, HOST = "3-2-3-99-1", "3-2-3-99-2"
CLAIMS = {(CLIENT, "system"): fr.REGISTRAR, (HOST, "system"): fr.SYSTEM}
FARM_PAIR = ("rf.3-1-1", "rf.3-1-2")
LCL_PAIR = ("rf.3-1-13", "rf.3-1-3")
#: An ``mss_source_binary`` cell (``rf.3-1-12``) and an ``icon_ref`` cell (``rf.3-1-10``): values
#: no node reference reads. A common name (``rf.3-1-9``) is a label blob, as live.
SOURCE, ICON = "src_0110", "icon_7"
COMMON = ("rf.3-1-9", encode_label("cabbage"))


def _definition(addr: str, pair: tuple[str, str], node: str, title: str, more: tuple = ()) -> list:
    """A definition row: the numbering's node id and title pairs, then ``more``, then the tail."""
    node_marker, title_marker = pair
    return [[addr, node_marker, node, title_marker, encode_label(title), *more], [title]]


def _sheet(sandbox: str, msn: str, rows: list, *, name: str = "lcl_domain") -> AuthoritativeDatumDocument:
    return AuthoritativeDatumDocument(
        document_id=format_canonical_document_id(
            prefix="lv", msn_id=msn, sandbox=sandbox, name=name, version_hash="0" * 64),
        source_kind="sandbox_source", document_name=f"{name}.json",
        relative_path=f"{sandbox}/{name}.json", canonical_name=name, tool_id=sandbox,
        rows=tuple(AuthoritativeDatumDocumentRow(datum_address=raw[0][0], raw=raw) for raw in rows))


def _one_family(pair: tuple[str, str], third: tuple[str, str]) -> list:
    """One ``4-3`` family, every row carrying ``third`` after its title: glyph's and taxonomy's
    ``lcl_domain``, taxonomy's ``1-1-2-3``. The third pair names the root, a node the sheet defines."""
    return [_definition("4-3-1", pair, "1", "kinds", third),
            _definition("4-3-2", pair, "1-1", "producer", third),
            _definition("4-3-3", pair, "1-2", "market", third)]


def _two_families(pair: tuple[str, str], glyph_marker: str) -> list:
    """``4-3`` (a glyph) and ``4-4`` (a glyph and a source binary, in either order, as live): every
    REGISTRAR, ARCHETYPE and FARM ``lcl_domain`` of the snapshot, 26 documents."""
    glyph = (glyph_marker, "1")
    return [_definition("4-3-1", pair, "1", "kinds", glyph),
            _definition("4-3-2", pair, "1-1", "producer", glyph),
            _definition("4-3-3", pair, "1-2", "market", glyph),
            _definition("4-4-1", pair, "1-3", "source", (*glyph, "rf.3-1-12", SOURCE)),
            _definition("4-4-2", pair, "1-4", "archive", ("rf.3-1-12", SOURCE, *glyph))]


def _txa() -> list:
    """taxonomy's ``txa``: ``4-2`` (id and title), ``4-3`` (a common name, or an icon) and ``4-4``
    (both, in either order), as live."""
    return [_definition("4-2-1", FARM_PAIR, "1", "plantae"),
            _definition("4-2-2", FARM_PAIR, "1-1", "brassica"),
            _definition("4-3-1", FARM_PAIR, "1-2", "allium", COMMON),
            _definition("4-3-2", FARM_PAIR, "1-3", "daucus", ("rf.3-1-10", ICON)),
            _definition("4-4-1", FARM_PAIR, "1-4", "solanum", (*COMMON, "rf.3-1-10", ICON)),
            _definition("4-4-2", FARM_PAIR, "1-5", "capsicum", ("rf.3-1-10", ICON, *COMMON))]


#: case -> (sandbox, msn, document name, its rows, the node the editor adds, the row it sends):
#: one family whose every row carries a third pair (0145).
ONE_FAMILY = {
    "glyph lcl_domain": ("glyph", HOST, "lcl_domain", _one_family(LCL_PAIR, ("rf.3-1-13", "1")), "1-3",
                         _definition("4-3-4", LCL_PAIR, "1-3", "cooperative", ("rf.3-1-13", "1"))),
    "taxonomy lcl_domain": ("taxonomy", HOST, "lcl_domain", _one_family(FARM_PAIR, ("rf.3-1-1", "1")), "1-3",
                            _definition("4-3-4", FARM_PAIR, "1-3", "cooperative", ("rf.3-1-1", "1"))),
    "taxonomy 1-1-2-3": ("taxonomy", HOST, "1-1-2-3", _one_family(FARM_PAIR, ("rf.3-1-5", "1")), "1-3",
                         _definition("4-3-4", FARM_PAIR, "1-3", "cooperative", ("rf.3-1-5", "1"))),
}

#: case -> (sandbox, msn, document name, its rows, the node the editor adds, {family: the row it
#: sends in that family's shape}): two or three families (0146).
MANY_FAMILIES = {
    "registrar lcl_domain": ("registrar", HOST, "lcl_domain", _two_families(LCL_PAIR, "rf.3-1-13"), "1-5", {
        "4-3": _definition("4-3-4", LCL_PAIR, "1-5", "cooperative", ("rf.3-1-13", "1")),
        "4-4": _definition("4-4-3", LCL_PAIR, "1-5", "cooperative", ("rf.3-1-13", "1", "rf.3-1-12", SOURCE))}),
    "a client's system lcl_domain (REGISTRAR by claim)": (
        "system", CLIENT, "lcl_domain", _two_families(LCL_PAIR, "rf.3-1-13"), "1-5", {
            "4-3": _definition("4-3-4", LCL_PAIR, "1-5", "cooperative", ("rf.3-1-13", "1")),
            "4-4": _definition("4-4-3", LCL_PAIR, "1-5", "cooperative", ("rf.3-1-12", SOURCE, "rf.3-1-13", "1"))}),
    "archetype lcl_domain": ("archetype", HOST, "lcl_domain", _two_families(LCL_PAIR, "rf.3-1-13"), "1-5", {
        "4-3": _definition("4-3-4", LCL_PAIR, "1-5", "cooperative", ("rf.3-1-13", "1")),
        "4-4": _definition("4-4-3", LCL_PAIR, "1-5", "cooperative", ("rf.3-1-13", "1", "rf.3-1-12", SOURCE))}),
    "agnet lcl_domain (FARM)": ("agnet", HOST, "lcl_domain", _two_families(FARM_PAIR, "rf.3-1-1"), "1-5", {
        "4-3": _definition("4-3-4", FARM_PAIR, "1-5", "cooperative", ("rf.3-1-1", "1")),
        "4-4": _definition("4-4-3", FARM_PAIR, "1-5", "cooperative", ("rf.3-1-12", SOURCE, "rf.3-1-1", "1"))}),
    "taxonomy txa": ("taxonomy", HOST, "txa", _txa(), "1-6", {
        "4-2": _definition("4-2-3", FARM_PAIR, "1-6", "cooperative"),
        "4-3": _definition("4-3-3", FARM_PAIR, "1-6", "cooperative", COMMON),
        "4-4": _definition("4-4-3", FARM_PAIR, "1-6", "cooperative", ("rf.3-1-10", ICON, *COMMON))}),
}


def _numbering(sandbox: str, msn: str) -> str:
    with use_instance(msn):
        return fr.claimed_namespace(msn, sandbox) or fr.namespace_for_sandbox(sandbox, msn_id=msn)


def _fields(numbering: str, head: list) -> list[str]:
    """What each pair of ``head`` IS in ``numbering``, in head order (``?`` for a marker it names no
    field at). Asked outside any instance scope, so a namespace name is itself."""
    with use_instance(""):
        return [fr.field_at(numbering, str(head[i])) or f"?{head[i]}" for i in range(1, len(head) - 1, 2)]


class _Claimed(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(fr.instance_namespaces_isolated(CLAIMS))

    def planned(self, sandbox: str, msn: str, name: str, rows: list, added: list) -> dict[str, list]:
        """The editor's edit through `compile_workbook` and the planner the verb runs: the sheet as
        stored plus one added row. Returns the planned sheet, ``{address: raw}``."""
        baseline = Workbook(sandbox=sandbox, sheets={name: _sheet(sandbox, msn, rows, name=name)})
        edited = Workbook(sandbox=sandbox, sheets={name: _sheet(sandbox, msn, [*rows, added], name=name)})
        ops = compile_workbook(baseline, edited)
        self.assertEqual([(type(op).__name__, op.node_addr, op.title) for op in ops],
                         [("MintNode", added[0][2], added[1][0])])
        plan = plan_migration(baseline, ops)
        self.assertEqual(sorted(plan.touched), [name])
        return {r.datum_address: r.raw for r in plan.final_workbook.sheet(name).rows}

    def minted(self, sandbox: str, msn: str, name: str, rows: list, node: str, title: str, **kw):
        """`MintNode` applied to the sheet: (the sheet before, the sheet after)."""
        before = _sheet(sandbox, msn, rows, name=name)
        delta = MintNode(name, node, title, **kw).apply(Workbook(sandbox=sandbox, sheets={name: before}))
        return before, delta.touched_sheets[name]


class TheEditorsRowIsWrittenWhole(_Claimed):
    """0145: a third pair is the row's, and it is stored."""

    def test_the_plan_stores_the_row_the_editor_sent(self) -> None:
        for case, (sandbox, msn, name, rows, _node, added) in ONE_FAMILY.items():
            with self.subTest(case):
                planned = self.planned(sandbox, msn, name, rows, added)
                self.assertEqual(planned[added[0][0]], added, "the store would hold a row the editor did not send")
                self.assertEqual(planned, {**{raw[0][0]: raw for raw in rows}, added[0][0]: added})

    def test_the_op_given_the_row_writes_every_pair_of_it(self) -> None:
        for case, (sandbox, msn, name, rows, node, added) in ONE_FAMILY.items():
            with self.subTest(case):
                _before, after = self.minted(sandbox, msn, name, rows, node, added[1][0], row=copy.deepcopy(added))
                [new] = [r for r in after.rows if r.datum_address not in {raw[0][0] for raw in rows}]
                self.assertEqual((new.datum_address, new.raw), (added[0][0], added))
                self.assertEqual(len(new.raw[0]), 7, "three pairs")

    def test_the_row_says_what_the_op_mints(self) -> None:
        # The title cell is the blob of the op's title and the tail's first cell is that title,
        # whatever the row was sent with: the stored row may not say two names.
        for case, (sandbox, msn, name, rows, node, added) in ONE_FAMILY.items():
            with self.subTest(case):
                sent = copy.deepcopy(added)
                sent[0][4], sent[1][0] = encode_label("a stale title"), "a stale title"
                _before, after = self.minted(sandbox, msn, name, rows, node, added[1][0], row=sent)
                self.assertEqual(after.rows[-1].raw, added)

    def test_the_id_and_title_pairs_come_first_in_the_numberings_markers(self) -> None:
        # "In the order its sheet's numbering names": the node id, then the title, then the rest
        # as the row holds them.
        for case, (sandbox, msn, name, rows, node, added) in ONE_FAMILY.items():
            with self.subTest(case):
                _before, after = self.minted(sandbox, msn, name, rows, node, added[1][0], row=copy.deepcopy(added))
                head = after.rows[-1].raw[0]
                fields = _fields(_numbering(sandbox, msn), head)
                self.assertIn(fields[0], ("txa_id", "lcl_id"))
                self.assertEqual(fields[1], "title")
                self.assertEqual(head[5:], added[0][5:])

    def test_every_order_of_further_pairs_a_live_row_holds_is_kept(self) -> None:
        for case, (sandbox, msn, name, rows, node, sent) in MANY_FAMILIES.items():
            for family, added in sent.items():
                with self.subTest(case, family=family):
                    _before, after = self.minted(sandbox, msn, name, rows, node, "cooperative",
                                                 row=copy.deepcopy(added))
                    stored = {r.datum_address: r.raw for r in after.rows}
                    self.assertEqual(stored[added[0][0]][0][5:], added[0][5:])

    def test_a_bare_id_pair_is_minted_bare_in_its_family(self) -> None:
        # 35 slot documents of a client's registrar-numbered `system` define their nodes by a bare
        # id pair at 4-1, the node's title in the tail alone.
        rows = [[["4-1-1", "rf.3-1-13", "1"], ["root"]], [["4-1-2", "rf.3-1-13", "1-1"], ["leaf"]]]
        added = [["4-1-3", "rf.3-1-13", "1-2"], ["branch"]]
        planned = self.planned("system", CLIENT, "1-1-2-5", rows, added)
        self.assertEqual(planned["4-1-3"], added)

    def test_the_tail_and_what_follows_it_are_kept(self) -> None:
        added = _definition("4-3-4", LCL_PAIR, "1-3", "cooperative", ("rf.3-1-13", "1"))
        added[1].append("a second tail cell")
        added.append({"note": "a sidecar"})
        sandbox, msn, name, rows, _node, _sent = ONE_FAMILY["glyph lcl_domain"]
        self.assertEqual(self.planned(sandbox, msn, name, rows, added)["4-3-4"], added)


class AMintLandsInItsRowsOwnFamily(_Claimed):
    """0146: a sheet of two or three families takes each new row in the family of its pair count."""

    def test_each_family_takes_a_row_of_its_own_shape(self) -> None:
        for case, (sandbox, msn, name, rows, _node, sent) in MANY_FAMILIES.items():
            for family, added in sent.items():
                with self.subTest(case, family=family):
                    planned = self.planned(sandbox, msn, name, rows, added)
                    self.assertEqual(planned[added[0][0]], added)
                    self.assertEqual(planned, {**{raw[0][0]: raw for raw in rows}, added[0][0]: added},
                                     "a row moved")

    def test_a_mint_without_a_row_is_two_pairs_in_the_family_of_two(self) -> None:
        # mutate_txa's mint op: the node and title alone. In txa that family exists (4-2); in an
        # lcl_domain of 4-3 and 4-4 it starts at 4-2-1, where the store's I7 files a two-pair row.
        for case, (sandbox, msn, name, rows, node, _sent) in MANY_FAMILIES.items():
            with self.subTest(case):
                _before, after = self.minted(sandbox, msn, name, rows, node, "cooperative")
                new = after.rows[[r.datum_address for r in after.rows].index(
                    "4-2-3" if name == "txa" else "4-2-1")]
                pair = FARM_PAIR if sandbox in ("agnet", "taxonomy") else LCL_PAIR
                self.assertEqual(new.raw, _definition(new.datum_address, pair, node, "cooperative"))

    def test_the_store_door_takes_every_minted_sheet(self) -> None:
        # The replace door `execute_migration` writes through judges I7 (a row's family is its pair
        # count) and I8 (no new hole) on what changed; at base it refused 38 documents' mint (I7).
        cases = [(sandbox, msn, name, rows, node, added)
                 for sandbox, msn, name, rows, node, added in ONE_FAMILY.values()]
        cases += [(sandbox, msn, name, rows, node, added)
                  for sandbox, msn, name, rows, node, sent in MANY_FAMILIES.values() for added in sent.values()]
        for sandbox, msn, name, rows, node, added in cases:
            for row in (copy.deepcopy(added), None):
                with self.subTest(f"{sandbox}/{name}", family=added[0][0], row=row is not None):
                    kw = {"row": row} if row is not None else {}
                    before, after = self.minted(sandbox, msn, name, rows, node, added[1][0], **kw)
                    self.assertEqual(check_replaced_rows(before.rows, after.rows), ())

    def test_a_hole_an_earlier_writer_left_is_neither_filled_nor_in_the_way(self) -> None:
        # Live, txa's 4-2 holds 4240 rows up to 4-2-4241 and txa_registry's 4685 up to 4-2-4686.
        # The mint lands one past the highest, and the door, which judges only a NEW hole, takes it.
        rows = copy.deepcopy(_txa())
        rows[1][0][0] = "4-2-3"  # 4-2-1 and 4-2-3: a hole at 4-2-2
        before, after = self.minted("taxonomy", HOST, "txa", rows, "1-6", "cooperative")
        self.assertEqual([r.datum_address for r in after.rows if r.datum_address not in
                          {raw[0][0] for raw in rows}], ["4-2-4"])
        self.assertEqual(check_replaced_rows(before.rows, after.rows), ())

    def test_a_family_the_sheet_files_two_ways_is_refused(self) -> None:
        # Three-pair definitions at 4-3 AND at 4-2: which family a new three-pair row joins cannot
        # be told, so nothing is written. (No live document files a pair count two ways.)
        rows = [*_one_family(LCL_PAIR, ("rf.3-1-13", "1")),
                _definition("4-2-1", LCL_PAIR, "1-3", "filed_positionally", ("rf.3-1-13", "1"))]
        added = _definition("4-3-4", LCL_PAIR, "1-4", "cooperative", ("rf.3-1-13", "1"))
        workbook = Workbook(sandbox="registrar", sheets={"lcl_domain": _sheet("registrar", HOST, rows)})
        before = workbook.sheet("lcl_domain")
        with self.assertRaisesRegex(ValueError, "^definition_family_untold:"):
            MintNode("lcl_domain", "1-4", "cooperative", row=added).apply(workbook)
        self.assertIs(workbook.sheet("lcl_domain"), before)

    def test_a_row_whose_address_names_another_family_is_refused(self) -> None:
        # Three pairs sent at 4-4: the address says one family and the pair count another.
        sandbox, msn, name, rows, node, sent = MANY_FAMILIES["registrar lcl_domain"]
        added = copy.deepcopy(sent["4-3"])
        added[0][0] = "4-4-3"
        with self.assertRaisesRegex(ValueError, "^definition_family_untold:"):
            self.minted(sandbox, msn, name, rows, node, "cooperative", row=added)
        baseline = Workbook(sandbox=sandbox, sheets={name: _sheet(sandbox, msn, rows)})
        edited = Workbook(sandbox=sandbox, sheets={name: _sheet(sandbox, msn, [*rows, added])})
        with self.assertRaisesRegex(Exception, "definition_family_untold:"):
            plan_migration(baseline, compile_workbook(baseline, edited))

    def test_a_sheet_that_defines_no_node_is_still_refused(self) -> None:
        sheet = _sheet("registrar", HOST, [[["4-2-1", "rf.3-1-1", "0-0-0-507-822-0-0-0", "rf.3-1-3",
                                             encode_label("a place")], ["a place"]]])
        with self.assertRaisesRegex(ValueError, "^sheet has no definition family$"):
            MintNode("lcl_domain", "1", "root").apply(Workbook(sandbox="registrar", sheets={"lcl_domain": sheet}))

    def test_a_row_spelled_in_another_numbering_is_refused(self) -> None:
        # FARM's txa_id and title in a REGISTRAR sheet, where they are the coordinate and the msn id;
        # and its further pair rides rf.3-1-1, REGISTRAR's coordinate.
        sandbox, msn, name, rows, node, _sent = MANY_FAMILIES["registrar lcl_domain"]
        added = _definition("4-3-4", FARM_PAIR, node, "cooperative", ("rf.3-1-1", "1"))
        with self.assertRaisesRegex(ValueError, "^definition_marker_otherwise:"):
            self.minted(sandbox, msn, name, rows, node, "cooperative", row=copy.deepcopy(added))
        baseline = Workbook(sandbox=sandbox, sheets={name: _sheet(sandbox, msn, rows)})
        edited = Workbook(sandbox=sandbox, sheets={name: _sheet(sandbox, msn, [*rows, added])})
        with self.assertRaisesRegex(ValueError, "^definition_marker_otherwise:"):
            plan_migration(baseline, compile_workbook(baseline, edited))

    def test_a_row_that_defines_another_node_is_refused(self) -> None:
        sandbox, msn, name, rows, node, _sent = MANY_FAMILIES["registrar lcl_domain"]
        with self.assertRaisesRegex(ValueError, "^mint_row_defines_another_node:"):
            self.minted(sandbox, msn, name, rows, node, "cooperative", row=_definition(
                "4-3-4", LCL_PAIR, "1-1", "cooperative", ("rf.3-1-13", "1")))


if __name__ == "__main__":
    unittest.main()
