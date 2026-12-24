"""The workbook op `MintNode` writes a new definition row in its sheet's OWN numbering, and no other.

`MintNode` is the third title writer of the 0049/0065 shape (side-2026-11-03-0076).
`compile_workbook` emits one for every definition row an edited workbook adds, and the datum
workbench's `apply_workbook` verb plans and writes it. Until 2026-11-03 it wrote
``[row, rf.3-1-1, node, rf.3-1-2, <title blob>]`` -- FARM's ``txa_id`` and ``title`` markers --
into every sheet, whatever its numbering, and the editor's own row was used for its node and title
only. In REGISTRAR and ARCHETYPE numbering ``rf.3-1-1`` is ``coordinate`` and ``rf.3-1-2`` is
``msn_id``; in SYSTEM they are ``utc`` and ``coordinate``; GLYPH defines neither. Through the verb on
a REGISTRAR lcl sheet the op answered ok/applied and stored the node address in the coordinate cell
and the title blob in the msn_id cell.

Now both markers are the numbering's of the row's own document (its canonical id): the title marker
from the rule `RenameNode` writes by (`datum_resolve.title_marker`), and the node marker from the rule
every local-domain seed writes by (`local_domain.domain_markers`). FARM and TAXONOMY mints come out
byte for byte as they did before. A document whose numbering nothing names is refused, as the retitle
refuses it, and so is one whose numbering declares no title or no node id.

SYSTEM was that last case until 2026-11-20: it named neither ``txa_id`` nor ``lcl_id``, so a mint
there was refused ``node_id_undeclared``. It now borrows ``lcl_id`` at ``3-1-13``
(`field_registry.EXTRA_FIELDS`), the address every other lcl numbering keeps it at, and mints
``[row, rf.3-1-13, node, rf.3-1-5, <title blob>]``: the borrowed node id beside its own title. The
refusal is still the rule for a numbering that numbers no node id, and is pinned below on SYSTEM
with the borrow taken away.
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
from micyte.core.datum_ops import MintNode, Workbook, compile_workbook, labels, plan_migration
from micyte.core.datum_ops import field_registry as fr
from micyte.core.datum_ops.datum_resolve import decode_label, encode_label
from micyte.core.document_naming import format_canonical_document_id
from micyte.core.instance_scope import use_instance

#: Synthetic instances (no party's msn), claimed the way the portal's boot replay claims an
#: instance's sandboxes: CLIENT's core ``system`` speaks REGISTRAR (the live shape of every client
#: instance) and HOST's speaks SYSTEM; ``books`` is a FARM-claimed instance sandbox. Every other
#: sandbox below is one whose NAME answers alone.
CLIENT = "3-2-3-99-1"
HOST = "3-2-3-99-2"
CLAIMS = {(CLIENT, "system"): fr.REGISTRAR, (HOST, "system"): fr.SYSTEM, (CLIENT, "books"): fr.FARM}
NAME = "lcl_domain"

#: ``(sandbox, msn)`` pairs per numbering. A FARM-like sheet's definition family speaks
#: :data:`FARM_PAIR` and a REGISTRAR-like one :data:`LCL_PAIR`: the ``(node marker, title marker)``
#: every live definition family of that numbering carries (the 0065 census, logs/l5).
FARMLIKE = {
    "FARM by name": ("agnet", HOST),
    "FARM by claim": ("books", CLIENT),
    "TAXONOMY": ("taxonomy", HOST),
}
REGISTRAR_LIKE = {
    "REGISTRAR by name": ("registrar", HOST),
    "REGISTRAR by claim": ("system", CLIENT),
    "ARCHETYPE": ("archetype", HOST),
    "GLYPH": ("glyph", HOST),
}
NUMBERING = {
    "FARM by name": fr.FARM, "FARM by claim": fr.FARM, "TAXONOMY": fr.TAXONOMY,
    "REGISTRAR by name": fr.REGISTRAR, "REGISTRAR by claim": fr.REGISTRAR,
    "ARCHETYPE": fr.ARCHETYPE, "GLYPH": fr.GLYPH,
}
FARM_PAIR = ("rf.3-1-1", "rf.3-1-2")
LCL_PAIR = ("rf.3-1-13", "rf.3-1-3")
#: SYSTEM defines no node id of its own: it BORROWS the lcl marker, beside SYSTEM's own title.
SYSTEM_PAIR = ("rf.3-1-13", "rf.3-1-5")


def _no_borrowed_node_id():
    """SYSTEM as a numbering that numbers no node id: the borrow taken away for one test."""
    return mock.patch.dict(fr.EXTRA_FIELDS, {fr.SYSTEM: {}})


def _sheet(sandbox: str, msn: str, rows: list, *, document_id: str = "") -> AuthoritativeDatumDocument:
    return AuthoritativeDatumDocument(
        document_id=document_id or format_canonical_document_id(
            prefix="lv", msn_id=msn, sandbox=sandbox, name=NAME, version_hash="0" * 64),
        source_kind="sandbox_source", document_name=f"{NAME}.json",
        relative_path=f"{sandbox}/{NAME}.json", canonical_name=NAME, tool_id=sandbox,
        rows=tuple(AuthoritativeDatumDocumentRow(datum_address=raw[0][0], raw=raw) for raw in rows))


def _family(pair: tuple[str, str]) -> list:
    """A definition family of two rows, in the numbering's own markers: root ``1`` and ``1-1``."""
    node, title = pair
    return [[["4-2-1", node, "1", title, encode_label("root")], ["root"]],
            [["4-2-2", node, "1-1", title, encode_label("alpha")], ["alpha"]]]


def _minted(sandbox: str, msn: str, pair: tuple[str, str], title: str = "beta", **sheet_kw) -> list:
    """The row `MintNode` appends when it mints ``1-2`` (the next child of ``1``)."""
    workbook = Workbook(sandbox=sandbox, sheets={NAME: _sheet(sandbox, msn, _family(pair), **sheet_kw)})
    delta = MintNode(NAME, "1-2", title).apply(workbook)
    rows = delta.touched_sheets[NAME].rows
    assert [r.datum_address for r in rows[:2]] == ["4-2-1", "4-2-2"], rows
    [row] = rows[2:]
    assert row.datum_address == "4-2-3", row
    return row.raw


def _minted_before(title: str = "beta") -> list:
    """`MintNode`'s row as it stood at a225c28b, kept as the FARM/TAXONOMY reference: FARM's
    ``txa_id`` and ``title`` markers, the label clipped to the babelette, the tail its title."""
    label = labels.label_for_encoding(title)
    return [["4-2-3", labels.RF_NODE_ID, "1-2", labels.RF_TITLE, labels.encode_label_bits(label)], [title]]


def _fields(numbering: str, head: list) -> dict[str, str]:
    """What each pair of ``head`` IS in ``numbering``: ``{field: magnitude}`` (``?`` for a marker the
    numbering names no field at). Asked outside any instance scope, so a namespace name is itself."""
    with use_instance(""):
        return {(fr.field_at(numbering, str(head[i])) or f"?{head[i]}"): str(head[i + 1])
                for i in range(1, len(head) - 1, 2)}


class _Claimed(unittest.TestCase):
    """The claim tiers hold exactly :data:`CLAIMS` for each test, and are restored after it."""

    def setUp(self) -> None:
        self.enterContext(fr.instance_namespaces_isolated(CLAIMS))


class FarmAndTaxonomyMintAsBefore(_Claimed):
    """In FARM and TAXONOMY numbering ``rf.3-1-1`` IS the node id and ``rf.3-1-2`` the title."""

    def test_the_minted_row_is_byte_identical_to_before(self) -> None:
        for case, (sandbox, msn) in FARMLIKE.items():
            for title in ("beta", "a_title_" + "x" * 70):
                with self.subTest(case, long=len(title) > 64):
                    self.assertEqual(_minted(sandbox, msn, FARM_PAIR, title), _minted_before(title))

    def test_the_node_rides_txa_id_and_the_blob_is_the_title(self) -> None:
        for case, (sandbox, msn) in FARMLIKE.items():
            with self.subTest(case):
                raw = _minted(sandbox, msn, FARM_PAIR)
                self.assertEqual(_fields(NUMBERING[case], raw[0]), {"txa_id": "1-2", "title": encode_label("beta")})


class OtherNumberingsMintInTheirOwnMarkers(_Claimed):
    """REGISTRAR, ARCHETYPE and GLYPH carry a node on ``lcl_id`` (``rf.3-1-13``) and its title at
    ``rf.3-1-3``; their ``rf.3-1-1`` and ``rf.3-1-2`` cells are never a minted row's."""

    def test_the_minted_row_is_the_one_the_family_already_speaks(self) -> None:
        for case, (sandbox, msn) in REGISTRAR_LIKE.items():
            with self.subTest(case):
                self.assertEqual(_minted(sandbox, msn, LCL_PAIR),
                                 [["4-2-3", "rf.3-1-13", "1-2", "rf.3-1-3", encode_label("beta")], ["beta"]])

    def test_no_cell_is_the_coordinate_or_the_msn_id(self) -> None:
        for case, (sandbox, msn) in REGISTRAR_LIKE.items():
            with self.subTest(case):
                fields = _fields(NUMBERING[case], _minted(sandbox, msn, LCL_PAIR)[0])
                self.assertNotIn("coordinate", fields, "the node address went into the coordinate cell")
                self.assertNotIn("msn_id", fields, "the title blob went into the msn_id cell")
                self.assertEqual(fields, {"lcl_id": "1-2", "title": encode_label("beta")})
                self.assertEqual(decode_label(fields["title"]), "beta")

    def test_system_mints_on_its_borrowed_lcl_id_beside_its_own_title(self) -> None:
        # SYSTEM's rf.3-1-1 is `utc` and its rf.3-1-2 `coordinate`; its node id is the `lcl_id` it
        # borrows at 3-1-13 and its title its own 3-1-5, where REGISTRAR keeps its title at 3-1-3.
        raw = _minted("system", HOST, SYSTEM_PAIR)
        self.assertEqual(raw, [["4-2-3", "rf.3-1-13", "1-2", "rf.3-1-5", encode_label("beta")], ["beta"]])
        fields = _fields(fr.SYSTEM, raw[0])
        self.assertEqual(fields, {"lcl_id": "1-2", "title": encode_label("beta")})
        self.assertNotIn("utc", fields)
        self.assertNotIn("coordinate", fields)
        self.assertNotIn("msn_id", fields, "the title blob went into SYSTEM's msn_id cell (3-1-3)")

    def test_a_numbering_that_numbers_no_node_id_is_refused(self) -> None:
        # No row minted there could say which node it defines. SYSTEM stood here until it borrowed
        # `lcl_id`; the rule is the registry's answer, so taking the borrow away brings it back.
        with _no_borrowed_node_id():
            with self.assertRaises(ValueError) as ctx:
                _minted("system", HOST, SYSTEM_PAIR)
        self.assertTrue(str(ctx.exception).startswith("node_id_undeclared:"), str(ctx.exception))
        self.assertIn("system", str(ctx.exception))

    def test_a_refusal_leaves_the_workbook_as_it_was(self) -> None:
        workbook = Workbook(sandbox="system", sheets={NAME: _sheet("system", HOST, _family(SYSTEM_PAIR))})
        before = workbook.sheet(NAME)
        with _no_borrowed_node_id():
            with self.assertRaises(ValueError):
                MintNode(NAME, "1-2", "beta").apply(workbook)
        self.assertIs(workbook.sheet(NAME), before)


class TheNumberingIsTheDocumentsOwn(_Claimed):
    """Which numbering is read off the row's DOCUMENT id: its ``(msn, sandbox)``."""

    def test_the_documents_pair_answers_inside_another_instances_scope(self) -> None:
        with use_instance(HOST):    # HOST's own `system` speaks SYSTEM; the document is CLIENT's
            self.assertEqual(_minted("system", CLIENT, LCL_PAIR)[0][1:4:2], ["rf.3-1-13", "rf.3-1-3"])
        with use_instance(CLIENT):  # CLIENT's own `system` speaks REGISTRAR; the document is HOST's
            # The same node marker in both, so the TITLE marker is what says whose numbering answered.
            self.assertEqual(_minted("system", HOST, SYSTEM_PAIR)[0][1:4:2], ["rf.3-1-13", "rf.3-1-5"])

    def test_the_workbooks_label_does_not_override_the_document(self) -> None:
        # A workbook labelled `agnet` (FARM) holding a registrar document: the row is REGISTRAR.
        sheet = _sheet("registrar", HOST, _family(LCL_PAIR))
        delta = MintNode(NAME, "1-2", "beta").apply(Workbook(sandbox="agnet", sheets={NAME: sheet}))
        self.assertEqual(delta.touched_sheets[NAME].rows[2].raw[0][1:4:2], ["rf.3-1-13", "rf.3-1-3"])

    def test_a_document_whose_numbering_nothing_names_is_refused(self) -> None:
        # `pim` and an unclaimed `system` are instance sandboxes nothing claims; the name-keyed
        # fallback would read the second as SYSTEM. A non-canonical id and a sandbox-less `stl.` id
        # name no pair at all.
        cases = {
            "pim, unclaimed": {"sandbox": "pim", "msn": CLIENT},
            "system, unclaimed": {"sandbox": "system", "msn": "3-2-3-99-3"},
            "a non-canonical id": {"sandbox": "registrar", "msn": HOST, "document_id": "lcl_domain.json"},
            "a sandbox-less id": {"sandbox": "registrar", "msn": HOST, "document_id": format_canonical_document_id(
                prefix="stl", msn_id=HOST, sandbox=None, name=NAME, version_hash="0" * 64)},
        }
        for case, kw in cases.items():
            with self.subTest(case):
                with self.assertRaises(ValueError) as ctx:
                    _minted(kw["sandbox"], kw["msn"], LCL_PAIR, document_id=kw.get("document_id", ""))
                self.assertTrue(str(ctx.exception).startswith("title_numbering_unresolved:"),
                                str(ctx.exception))

    def test_a_numbering_that_declares_no_title_is_refused(self) -> None:
        untitled = {name: addr for name, addr in fr.FIELD_ADDRESS[fr.GLYPH].items() if name != "title"}
        with mock.patch.dict(fr.FIELD_ADDRESS, {fr.GLYPH: untitled}):
            with self.assertRaises(ValueError) as ctx:
                _minted("glyph", HOST, LCL_PAIR)
        self.assertTrue(str(ctx.exception).startswith("title_undeclared:"), str(ctx.exception))

    def test_the_structural_refusals_come_first_and_are_unchanged(self) -> None:
        # A sheet whose numbering cannot be named still says what is wrong with the MINT first.
        workbook = Workbook(sandbox="pim", sheets={NAME: _sheet("pim", CLIENT, _family(LCL_PAIR))})
        for node, why in (("1-1", "node already defined"), ("1-3", "mint must be the next contiguous child"),
                          ("2-1", "mint parent not present")):
            with self.subTest(node):
                with self.assertRaisesRegex(ValueError, f"^{why}"):
                    MintNode(NAME, node, "x").apply(workbook)


class TheEditorsRowThroughTheCompiler(_Claimed):
    """The 0065 fixer's fixture (logs/l7): a REGISTRAR lcl sheet of three rows and the same sheet as
    the editor sends it back, a fourth node added in the sheet's own vocabulary; through
    `compile_workbook` and the planner the `apply_workbook` verb runs."""

    def _workbooks(self, sandbox: str, msn: str, pair: tuple[str, str]) -> tuple[Workbook, Workbook, list]:
        node, title = pair
        rows = [[[f"4-2-{i}", node, addr, title, encode_label(label)], [label]]
                for i, (addr, label) in enumerate((("1", "kinds"), ("1-1", "producer"), ("1-2", "market")), 1)]
        added = [["4-2-4", node, "1-3", title, encode_label("cooperative")], ["cooperative"]]
        baseline = Workbook(sandbox=sandbox, sheets={NAME: _sheet(sandbox, msn, rows)})
        edited = Workbook(sandbox=sandbox, sheets={NAME: _sheet(sandbox, msn, [*rows, added])})
        return baseline, edited, added

    def test_the_compiler_infers_one_mint(self) -> None:
        baseline, edited, _added = self._workbooks("registrar", HOST, LCL_PAIR)
        ops = compile_workbook(baseline, edited)
        self.assertEqual([(type(op).__name__, op.node_addr, op.title) for op in ops],
                         [("MintNode", "1-3", "cooperative")])

    def test_the_plan_writes_the_row_the_editor_sent(self) -> None:
        for case, (sandbox, msn) in {**REGISTRAR_LIKE, **FARMLIKE}.items():
            pair = FARM_PAIR if case in FARMLIKE else LCL_PAIR
            with self.subTest(case):
                baseline, edited, added = self._workbooks(sandbox, msn, pair)
                plan = plan_migration(baseline, compile_workbook(baseline, edited))
                rows = {r.datum_address: r.raw for r in plan.final_workbook.sheet(NAME).rows}
                self.assertEqual(rows["4-2-4"], added)
                self.assertEqual(sorted(plan.touched), [NAME])


#: side-2026-11-03-0072: three more synthetic instances, whose `system` is claimed ONLY in the
#: registered tier -- where the boot replay puts an instance's ``sandbox_namespaces``.
R_CLIENT, R_HOST, R_FARMER = "3-2-3-99-31", "3-2-3-99-32", "3-2-3-99-38"
REGISTERED = {(R_CLIENT, "system"): fr.REGISTRAR, (R_HOST, "system"): fr.SYSTEM, (R_FARMER, "system"): fr.FARM}


class AClaimOnlyTheRegisteredTierHolds(unittest.TestCase):
    """side-2026-11-03-0072. The boot replay registers an instance's ``sandbox_namespaces``, and on
    live most pairs are claimed in that tier alone (22 of 25 on 2026-11-03: the replay registers 22,
    the code declares 3). Every case above seeds the DECLARED tier, so a `title_marker` that read
    only that tier passed them all. Here the declared tier is EMPTY and each pair is registered, as
    the replay registers it."""

    def setUp(self) -> None:
        self.enterContext(fr.instance_namespaces_isolated({}))
        for (msn, sandbox), numbering in REGISTERED.items():
            self.assertEqual(fr.claimed_namespace(msn, sandbox), "", f"{(msn, sandbox)} claimed already")
            self.assertEqual(fr.register_instance_namespace(msn, sandbox, numbering), "registered")
        self.assertEqual(fr.declared_instance_namespaces(), {})
        registered = fr.registered_instance_namespaces()
        self.assertEqual({pair: registered.get(pair) for pair in REGISTERED}, REGISTERED)

    def test_each_registered_pair_mints_in_its_own_numbering(self) -> None:
        with self.subTest("REGISTRAR"):
            self.assertEqual(_minted("system", R_CLIENT, LCL_PAIR),
                             [["4-2-3", "rf.3-1-13", "1-2", "rf.3-1-3", encode_label("beta")], ["beta"]])
        with self.subTest("FARM"):
            self.assertEqual(_minted("system", R_FARMER, FARM_PAIR), _minted_before())
        with self.subTest("SYSTEM"):
            self.assertEqual(_minted("system", R_HOST, SYSTEM_PAIR), [["4-2-3", "rf.3-1-13", "1-2", "rf.3-1-5", encode_label("beta")], ["beta"]])

    def test_an_unregistered_pair_of_the_same_shape_is_refused(self) -> None:
        # The control: the same sandbox under an instance nothing registered.
        with self.assertRaises(ValueError) as ctx:
            _minted("system", "3-2-3-99-39", LCL_PAIR)
        self.assertTrue(str(ctx.exception).startswith("title_numbering_unresolved:"), str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
