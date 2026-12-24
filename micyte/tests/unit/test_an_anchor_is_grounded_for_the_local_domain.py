"""An anchor is GIVEN the rows a local domain needs of it, and nothing else about it moves.

A local domain needs four things of the anchor beside it: a magnitude that denotes the tree
(``lcl-SAMRAS``), the space that magnitude spans, the field a node id is written in, and the
field a pin's hash is written in. Every anchor that holds a local domain carries them in one
shape. An anchor that does not was, until 2026-11-20, a sandbox that "could not hold a local
domain": the provisioning door found no magnitude to recompile and said so, and the SYSTEM
numbering named no ``lcl_id`` for a node to be written in. Both were a missing row described
as a property of the sandbox.

`samras_deps.grounded_anchor_rows` is the write that was missing, and these are its rules:

* a row is found BY ITS LABEL and a new one takes a DISCOVERED address -- the next free one in
  its family, never a fixed number, because the magnitude sits at different addresses in
  different numberings and a fixed address once overwrote a chronological magnitude;
* the two FIELD rows are the exception, because a field's address is its marker: they go where
  the registry says the numbering keeps them, and an address held by another row is refused;
* it is idempotent, it keeps address order, and it leaves every row it found as it was;
* an anchor it cannot ground is refused by name, before anything is written.

Fixture rows only: no instance's anchor is read and no party's msn is named.
"""

from __future__ import annotations

import string
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from micyte.core.datum_documents import AuthoritativeDatumDocumentRow
from micyte.core.datum_ops import field_registry as fr
from micyte.core.datum_ops import refs
from micyte.core.datum_ops.datum_resolve import encode_label
from micyte.core.datum_ops.samras_deps import (
    HASH_BABELETTE_LABEL,
    LCL_BABELETTE_LABEL,
    LCL_SPACE_LABEL,
    MSN_SPACE_LABEL,
    SAMRAS_UNIT_LABEL,
    build_magnitude_bitstream,
    discover_samras_structures,
    grounded_anchor_rows,
    recompiled_anchor_rows,
)
from micyte.core.structures.samras.codec import decode_canonical_bitstream
from micyte.core.structures.samras.validation import InvalidSamrasStructure

UNIT = "0-0-5"
MSN_BITS = build_magnitude_bitstream({"1", "1-1"})


def _row(address: str, ref: str, value: str, label: str) -> AuthoritativeDatumDocumentRow:
    return AuthoritativeDatumDocumentRow(
        datum_address=address, raw=[[address, ref, value], [label]])


def _anchor(*rows: AuthoritativeDatumDocumentRow) -> SimpleNamespace:
    return SimpleNamespace(rows=tuple(rows))


def _bare(*extra: AuthoritativeDatumDocumentRow, unit: bool = True,
          msn_space: bool = True) -> SimpleNamespace:
    """An anchor with an msn structure and NO local-domain chain: the shape that was refused.

    The msn magnitude is at ``1-1-1`` beside another magnitude at ``1-1-4`` (so the next free
    address is after a gap), its space at ``2-0-1`` and its own field at ``3-1-3``.
    """
    rows = [
        _row("1-1-1", UNIT, MSN_BITS, "msn-SAMRAS"),
        _row("1-1-4", "0-0-1", "0101", "HOPS-chronological"),
        _row("3-1-3", "2-0-1", "0", "SAMRAS-babelette-msn_id"),
        *extra,
    ]
    if unit:
        rows.insert(0, _row(UNIT, "~", "0-0-0", SAMRAS_UNIT_LABEL))
    if msn_space:
        rows.append(_row("2-0-1", "~", "1-1-1", MSN_SPACE_LABEL))
    rows.sort(key=lambda r: tuple(int(seg) for seg in r.datum_address.split("-")))
    return _anchor(*rows)


def _by_label(rows: list) -> dict[str, list]:
    return {row.raw[1][0]: row.raw[0] for row in rows}


class TheChainIsAddedByLabelAtDiscoveredAddresses(unittest.TestCase):
    def test_a_bare_anchor_gains_the_four_rows(self) -> None:
        rows, added = grounded_anchor_rows(_bare(), namespace=fr.SYSTEM)
        self.assertEqual(added, (
            "1-1-5 lcl-SAMRAS",
            f"2-0-2 {LCL_SPACE_LABEL}",
            f"3-1-13 {LCL_BABELETTE_LABEL}",
            f"3-1-12 {HASH_BABELETTE_LABEL}",
        ))
        heads = _by_label(rows)
        # The magnitude counts in the anchor's own unit, wherever that unit sits.
        self.assertEqual(heads["lcl-SAMRAS"][:2], ["1-1-5", UNIT])
        # The space spans the magnitude; the node field is typed by the space; the hash field
        # by the msn space the anchor already had.
        self.assertEqual(heads[LCL_SPACE_LABEL], ["2-0-2", "~", "1-1-5"])
        self.assertEqual(heads[LCL_BABELETTE_LABEL], ["3-1-13", "2-0-2", "0"])
        self.assertEqual(heads[HASH_BABELETTE_LABEL], ["3-1-12", "2-0-1", "0"])

    def test_the_new_magnitude_takes_the_address_after_the_last_never_a_gap(self) -> None:
        """``1-1-2`` and ``1-1-3`` are free in the fixture. A row minted into a gap takes an
        address something else once held, and a citation of the old row would follow it."""
        rows, _ = grounded_anchor_rows(_bare(), namespace=fr.SYSTEM)
        self.assertEqual(_by_label(rows)["lcl-SAMRAS"][0], "1-1-5")
        crowded = _bare(*[_row(f"1-1-{n}", "0-0-1", "0101", f"filler-{n}") for n in (5, 6, 9)])
        rows, added = grounded_anchor_rows(crowded, namespace=fr.SYSTEM)
        self.assertEqual(added[0], "1-1-10 lcl-SAMRAS")

    def test_the_unit_is_found_by_its_label_not_at_a_fixed_address(self) -> None:
        moved = _anchor(
            _row("0-0-2", "~", "0-0-0", SAMRAS_UNIT_LABEL),
            _row("1-1-1", "0-0-2", MSN_BITS, "msn-SAMRAS"),
        )
        rows, _ = grounded_anchor_rows(moved, namespace=fr.SYSTEM)
        self.assertEqual(_by_label(rows)["lcl-SAMRAS"][1], "0-0-2")

    def test_the_field_rows_go_where_the_numbering_keeps_them(self) -> None:
        """A field's address IS its marker, so these two are not discovered: a node written
        under ``rf.<address>`` must find its field at that address."""
        for namespace in (fr.SYSTEM, fr.REGISTRAR, fr.FARM):
            with self.subTest(namespace=namespace):
                # Clear of every numbering's field addresses, so only placement is in question.
                bare = _anchor(
                    _row(UNIT, "~", "0-0-0", SAMRAS_UNIT_LABEL),
                    _row("1-1-1", UNIT, MSN_BITS, "msn-SAMRAS"),
                    _row("2-0-1", "~", "1-1-1", MSN_SPACE_LABEL),
                )
                heads = _by_label(grounded_anchor_rows(bare, namespace=namespace)[0])
                self.assertEqual(heads[LCL_BABELETTE_LABEL][0], fr.address(namespace, "lcl_id"))
                self.assertEqual("rf." + heads[LCL_BABELETTE_LABEL][0],
                                 fr.marker(namespace, "lcl_id"))
                self.assertEqual(heads[HASH_BABELETTE_LABEL][0],
                                 fr.address(namespace, "mss_source_binary"))


class NothingElseAboutTheAnchorMoves(unittest.TestCase):
    def test_every_row_the_anchor_had_is_the_row_it_still_has(self) -> None:
        anchor = _bare()
        rows, added = grounded_anchor_rows(anchor, namespace=fr.SYSTEM)
        self.assertEqual(len(rows), len(anchor.rows) + len(added))
        for original in anchor.rows:
            self.assertTrue(any(row is original for row in rows), original.datum_address)

    def test_the_rows_stay_in_address_order(self) -> None:
        rows, _ = grounded_anchor_rows(_bare(), namespace=fr.SYSTEM)
        keys = [tuple(int(seg) for seg in row.datum_address.split("-")) for row in rows]
        self.assertEqual(keys, sorted(keys))
        self.assertEqual(len(set(keys)), len(keys))

    def test_a_second_pass_adds_nothing(self) -> None:
        rows, added = grounded_anchor_rows(_bare(), namespace=fr.SYSTEM)
        self.assertTrue(added)
        again, added_again = grounded_anchor_rows(_anchor(*rows), namespace=fr.SYSTEM)
        self.assertEqual(added_again, ())
        self.assertEqual([row.raw for row in again], [row.raw for row in rows])

    def test_an_anchor_that_carries_the_chain_elsewhere_is_left_alone(self) -> None:
        """The shape every other numbering already has: the magnitude at an address of its
        own, found by label. Nothing is added beside it and its bitstream is not reset."""
        bits = build_magnitude_bitstream({"1", "1-1", "1-2"})
        lcl_id = fr.address(fr.FARM, "lcl_id")
        carried = _anchor(
            _row(UNIT, "~", "0-0-0", SAMRAS_UNIT_LABEL),
            _row("1-1-7", UNIT, bits, "lcl-SAMRAS"),
            _row("2-0-3", "~", "1-1-7", LCL_SPACE_LABEL),
            _row(lcl_id, "2-0-3", "0", LCL_BABELETTE_LABEL),
        )
        rows, added = grounded_anchor_rows(carried, namespace=fr.FARM)
        self.assertEqual(added, ())
        self.assertEqual(_by_label(rows)["lcl-SAMRAS"], ["1-1-7", UNIT, bits])

    def test_the_hash_field_waits_for_the_space_that_types_it(self) -> None:
        """No msn space, no hash field row: the pin's hash stays a borrow and ``added`` says
        so by leaving it out. A row typed by a space the anchor lacks would cite nothing."""
        rows, added = grounded_anchor_rows(_bare(msn_space=False), namespace=fr.SYSTEM)
        self.assertEqual(len(added), 3)
        self.assertNotIn(HASH_BABELETTE_LABEL, _by_label(rows))


class TheGroundedAnchorCanDenoteATree(unittest.TestCase):
    def test_the_new_magnitude_denotes_nothing_until_it_is_recompiled(self) -> None:
        rows, _ = grounded_anchor_rows(_bare(), namespace=fr.SYSTEM)
        structure = next(ref for ref in discover_samras_structures(_anchor(*rows))
                         if ref.name == "lcl")
        self.assertEqual(set(decode_canonical_bitstream(structure.bitstream).addresses), set())

    def test_the_recompile_that_was_refused_now_has_a_row_to_write(self) -> None:
        nodes = {"1", "1-1", "1-2", "2"}
        with self.assertRaises(InvalidSamrasStructure):
            recompiled_anchor_rows(_bare(), nodes)
        rows, _ = grounded_anchor_rows(_bare(), namespace=fr.SYSTEM)
        recompiled = recompiled_anchor_rows(_anchor(*rows), nodes)
        structure = next(ref for ref in discover_samras_structures(_anchor(*recompiled))
                         if ref.name == "lcl")
        self.assertEqual(set(decode_canonical_bitstream(structure.bitstream).addresses), nodes)
        # The msn structure beside it is the one it was.
        self.assertEqual(_by_label(recompiled)["msn-SAMRAS"][2], MSN_BITS)


class AnAnchorThatCannotBeGroundedIsRefusedByName(unittest.TestCase):
    def assert_refused(self, anchor: SimpleNamespace, *wanted: str,
                       namespace: str = fr.SYSTEM) -> None:
        with self.assertRaises(InvalidSamrasStructure) as caught:
            grounded_anchor_rows(anchor, namespace=namespace)
        for word in wanted:
            self.assertIn(word, str(caught.exception))

    def test_no_unit_to_count_a_magnitude_in(self) -> None:
        self.assert_refused(_bare(unit=False), SAMRAS_UNIT_LABEL)

    def test_the_node_field_address_is_held_by_another_row(self) -> None:
        taken = _bare(_row("3-1-13", "2-0-1", "0", "something-else-babelette"))
        self.assert_refused(taken, "3-1-13", LCL_BABELETTE_LABEL, "something-else-babelette")

    def test_the_hash_field_address_is_held_by_another_row(self) -> None:
        taken = _bare(_row("3-1-12", "2-0-1", "0", "something-else-babelette"))
        self.assert_refused(taken, "3-1-12", HASH_BABELETTE_LABEL)

    def test_a_space_that_spans_some_other_magnitude(self) -> None:
        crossed = _bare(
            _row("1-1-5", UNIT, build_magnitude_bitstream(set()), "lcl-SAMRAS"),
            _row("2-0-2", "~", "1-1-1", LCL_SPACE_LABEL),
        )
        self.assert_refused(crossed, LCL_SPACE_LABEL, "1-1-5")

    def test_a_numbering_that_names_no_lcl_id(self) -> None:
        """SYSTEM with its borrow taken away is the numbering that was refused. The rule is
        kept: a node id nothing names is a row nothing can read."""
        with mock.patch.dict(fr.EXTRA_FIELDS, {fr.SYSTEM: {}}):
            self.assert_refused(_bare(), "names no lcl_id", fr.SYSTEM)
        self.assertTrue(grounded_anchor_rows(_bare(), namespace=fr.SYSTEM)[1])

    def test_a_refusal_changes_nothing(self) -> None:
        anchor = _bare(_row("3-1-13", "2-0-1", "0", "something-else-babelette"))
        before = [row.raw for row in anchor.rows]
        with self.assertRaises(InvalidSamrasStructure):
            grounded_anchor_rows(anchor, namespace=fr.SYSTEM)
        self.assertEqual([row.raw for row in anchor.rows], before)


class ATitleBesideTheBorrowedNodeIdIsNeverReadAsANode(unittest.TestCase):
    """SYSTEM's title is written under ``rf.3-1-5`` -- the marker another numbering uses for a
    node id. A reader holding the union of every numbering's node markers therefore looks at a
    SYSTEM title cell and asks whether its value is a node address. It never is: a title is
    stored as a fixed-width blob, far wider than any address reads."""

    def test_the_markers_do_collide_which_is_why_this_is_pinned(self) -> None:
        self.assertEqual(fr.marker(fr.SYSTEM, "title"), fr.marker(fr.FARM, "lcl_id"))
        self.assertIn(fr.marker(fr.SYSTEM, "title"), refs.NODE_REF_MARKERS)

    def test_no_printable_title_reads_as_a_node_address(self) -> None:
        for title in (*string.printable.strip(), "1", "12", "999", "1-2", "a"):
            with self.subTest(title=title):
                self.assertFalse(refs.is_node_addr_reference(encode_label(title)))

    def test_the_numberings_own_node_marker_is_the_borrowed_one(self) -> None:
        self.assertEqual(refs.node_ref_markers_for(fr.SYSTEM), frozenset({"rf.3-1-13"}))


if __name__ == "__main__":
    unittest.main()
