"""A hemisphere is a SAMRAS magnitude: recognition reads a one-segment msn as a root.

An msn IS its path, and a root has one segment. The registrar's msn space has eight roots,
the hemispheres ``1``..``8``. ``docs/contracts/msn_address_convention.md`` ("Positions, by
segment count") calls a one-segment msn a hemisphere, and ``levels.KIND_AT_DEPTH[0]`` is
the same rule in code. ``registrar/administrative`` holds all eight as rows.

Datum recognition's numeric-hyphen rule wanted at least two segments. So once a document's
anchor resolved, each of those rows would have read ``family_magnitude_mismatch``: a
correct cell reported as a wrong one (side-2026-11-04-0003, found while closing row 0068).
On 2026-11-03 nothing reached it, because that document has no anchor rows and the 24
anchored documents hold no one-segment msn.

The fix reads any SAMRAS root as a magnitude, a taxonomy root as much as a hemisphere,
because the rule belongs to SAMRAS and not to the msn space. What the conventions refuse is
still refused, and those refusals are pinned beside it:

* ``0`` is not a root, because SAMRAS counts ordinals from 1;
* a HOPS coordinate still needs two segments, because its own classifier refuses a token
  with no hyphen;
* a malformed shape is still a mismatch;
* a bare integer that no family claims is still read as text. It is as likely to be a count
  or a price as a root, and nothing on the row says which.
"""

from __future__ import annotations

import unittest

from micyte.core.structures.hops import classify_hops_coordinate_token
from micyte.domains.datum_recognition import recognize_authoritative_document
from micyte.domains.registry import levels
from micyte.ports.datum_store import AuthoritativeDatumDocument, AuthoritativeDatumDocumentRow

#: The registrar's eight roots and their names, as ``registrar/administrative`` holds them.
HEMISPHERES = (
    ("1", "neg"), ("2", "neh"), ("3", "nwh"), ("4", "nwg"),
    ("5", "seg"), ("6", "seh"), ("7", "swh"), ("8", "swg"),
)

MSN = "rf.3-1-2"
TITLE = "rf.3-1-3"
HOPS = "rf.3-1-9"
#: The anchor rows a registrar document resolves its markers through. Recognition reads
#: only the label, and takes the family from it.
ANCHOR = {
    "3-1-2": "SAMRAS-babelette-msn_id",
    "3-1-3": "title-babelette",
    "3-1-9": "HOPS-babelette-coordinate",
}


def _bits(name: str) -> str:
    """A title cell: the name's ASCII, eight bits a character."""
    return "".join(f"{ord(ch):08b}" for ch in name)


def _recognize(heads: list[list[str]], *, anchor: dict[str, str] | None = None):
    """Recognize one sandbox document whose rows are ``heads``, at 4-2-1, 4-2-2, ...

    The addresses are contiguous so that no row is also flagged ``address_irregularity``.
    """
    anchor = ANCHOR if anchor is None else anchor
    document = AuthoritativeDatumDocument(
        document_id="sandbox:registrar:administrative",
        source_kind="sandbox_source",
        document_name="administrative",
        relative_path="sandbox/registrar/administrative",
        anchor_rows=tuple(
            AuthoritativeDatumDocumentRow(datum_address=address, raw=[[address, "2-0-2", "0"], [label]])
            for address, label in anchor.items()
        ),
        rows=tuple(
            AuthoritativeDatumDocumentRow(datum_address=f"4-2-{n}", raw=[[f"4-2-{n}", *head], ["row"]])
            for n, head in enumerate(heads, start=1)
        ),
    )
    return recognize_authoritative_document(document).rows


class AOneSegmentMsnIsAHemisphere(unittest.TestCase):
    def test_the_eight_hemisphere_rows_read_ok_once_their_anchor_resolves(self) -> None:
        rows = _recognize([[MSN, msn, TITLE, _bits(name)] for msn, name in HEMISPHERES])
        self.assertEqual(len(rows), 8)
        for (msn, name), row in zip(HEMISPHERES, rows, strict=True):
            with self.subTest(msn=msn, name=name):
                self.assertEqual(levels.kind_of(msn), "hemisphere", "the convention's own reading")
                self.assertEqual(row.diagnostic_states, ("ok",))
                self.assertEqual(row.recognized_family, "samras_babelette")
                binding = row.reference_bindings[0]
                self.assertEqual(
                    (binding.normalized_reference_form, binding.value_token, binding.resolution_state,
                     binding.expected_value_kind),
                    (MSN, msn, "resolved", "numeric_hyphen"))

    def test_a_root_reads_the_way_every_deeper_msn_does(self) -> None:
        """Depth is what the msn MEANS (a hemisphere, a country, a county); it is never what
        makes the cell legal. Schematic addresses, as on the convention page."""
        msns = ("3", "3-2", "3-2-3", "3-2-3-17", "3-2-3-17-12", "3-2-3-17-12-1-6-34-1-3")
        rows = _recognize([[MSN, msn, TITLE, _bits("x")] for msn in msns])
        for msn, row in zip(msns, rows, strict=True):
            with self.subTest(msn=msn, kind=levels.kind_of(msn)):
                self.assertEqual(row.diagnostic_states, ("ok",))

    def test_a_root_of_any_samras_space_is_a_magnitude(self) -> None:
        """The rule is SAMRAS's: a taxonomy root is a root as much as a hemisphere is, and the
        plain ``samras`` family reads it the way the babelette does."""
        for label, family in (("SAMRAS-babelette-msn_id", "samras_babelette"),
                              ("SAMRAS-babelette-txa_id", "samras_babelette"),
                              ("msn-SAMRAS", "samras")):
            with self.subTest(label=label):
                rows = _recognize([[MSN, "4"], [MSN, "12"], [MSN, "10"]], anchor={"3-1-2": label})
                for row in rows:
                    self.assertEqual(row.recognized_family, family)
                    self.assertEqual(row.diagnostic_states, ("ok",), row.reference_bindings[0].value_token)


class WhatTheConventionsRefuseStaysRefused(unittest.TestCase):
    def test_zero_is_no_root(self) -> None:
        """SAMRAS counts every ordinal from 1, so its roots are 1..N. ``0`` is the
        no-reference sentinel, not an address."""
        for value in ("0", "00", "000"):
            with self.subTest(value=value):
                (row,) = _recognize([[MSN, value]])
                self.assertIn("family_magnitude_mismatch", row.diagnostic_states)

    def test_a_hops_coordinate_still_needs_two_segments(self) -> None:
        """HOPS shares the numeric-hyphen display kind, not SAMRAS's roots. Its classifier
        refuses a token with no hyphen, and recognition agrees with it."""
        for value in ("3", "7", "12"):
            with self.subTest(value=value):
                self.assertEqual(classify_hops_coordinate_token(value)["classification"], "invalid")
                (row,) = _recognize([[HOPS, value]])
                self.assertEqual(row.recognized_family, "hops_babelette")
                self.assertIn("family_magnitude_mismatch", row.diagnostic_states)
        (row,) = _recognize([[HOPS, "3-76"]])
        self.assertEqual(classify_hops_coordinate_token("3-76")["classification"], "hops")
        self.assertEqual(row.diagnostic_states, ("ok",), "a two-segment coordinate still reads ok")

    def test_a_malformed_magnitude_is_still_a_mismatch(self) -> None:
        for value in ("nwh", "3-", "-3", "3--2", "3-2-x", "3.2", "+3", "x3", "٣"):
            with self.subTest(value=value):
                (row,) = _recognize([[MSN, value]])
                self.assertIn("family_magnitude_mismatch", row.diagnostic_states)
        (row,) = _recognize([[MSN, "HERE"]])
        self.assertEqual(set(row.diagnostic_states), {"illegal_magnitude_literal", "family_magnitude_mismatch"})

    def test_a_bare_integer_no_family_claims_is_still_text(self) -> None:
        """The default kind of a value with no family is a guess, and a lone integer is no
        evidence of an address. Only a hyphenated one is."""
        rows = _recognize([["1-1-1", "42"], ["1-1-1", "3-2"]], anchor={})
        self.assertEqual([row.render_hints["primary_value_kind"] for row in rows],
                         ["literal_text", "numeric_hyphen"])


if __name__ == "__main__":
    unittest.main()
