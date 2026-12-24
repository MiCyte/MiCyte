"""A monogram is up to three ASCII characters: three digits of the nominal radix, 24 bits.

The operator, 2026-11-30: "a new datum type of an existing datum type family, that being a
Monogram datum type which is 3 ASCII fields". So the anchor holds ``niu-baciloid-256-3``
(three characters of the nominal radix), the monogram field is a babelette on it, and a value
is its characters' 24 bits, padded on the right. A colour reads three digits of the same radix
as one magnitude (`test_a_colour_is_three_nominal_digits`); the baciloid's label says which.
"""

from __future__ import annotations

import unittest

from micyte.core.datum_documents import AuthoritativeDatumDocument, AuthoritativeDatumDocumentRow
from micyte.core.datum_ops import color_field as cf
from micyte.core.datum_ops import field_registry as fr
from micyte.core.datum_ops import monogram_field as mf
from micyte.domains.datum_recognition.service import recognize_authoritative_document
from micyte.state_machine.lens import DEFAULT_DATUM_LENS_REGISTRY


def _row(address: str, head: list[str], label: str) -> AuthoritativeDatumDocumentRow:
    return AuthoritativeDatumDocumentRow(datum_address=address, raw=[[address, *head], [label]])


class _Anchor:
    def __init__(self, rows) -> None:
        self.rows = list(rows)


RADIX = _row("1-1-2", ["0-0-6", "256"], cf.NOMINAL_RADIX_LABEL)
#: Where the namespace keeps ``monogram``: reserved, so read through ``markers_for``.
ADDRESS = fr.markers_for(fr.ARCHETYPE, [mf.FIELD])[mf.FIELD].split(".", 1)[1]


class AValueIsItsCharactersBits(unittest.TestCase):
    def test_three_characters_are_24_bits(self) -> None:
        self.assertEqual((mf.WIDTH, mf.BITS), (3, 24))
        self.assertEqual(mf.bits_of("FND"), ("010001100100111001000100", ""))
        self.assertEqual(mf.text_of("010001100100111001000100"), "FND")

    def test_fewer_are_padded_on_the_right_and_read_back_whole(self) -> None:
        bits = mf.bits_of("Q")[0]
        self.assertEqual(bits, "01010001" + "0" * 16)
        self.assertEqual(mf.text_of(bits), "Q")
        self.assertEqual(mf.text_of(mf.bits_of("a1")[0]), "a1")

    def test_case_and_marks_are_kept_as_typed(self) -> None:
        for typed in ("AcM", "a&b", "7up", " FND "):
            with self.subTest(typed=typed):
                self.assertEqual(mf.text_of(mf.bits_of(typed)[0]), typed.strip())

    def test_what_is_not_a_monogram_is_refused(self) -> None:
        for typed in ("ACME", "A M", "É", "A\tB", "☺"):
            with self.subTest(typed=typed):
                bits, refusal = mf.bits_of(typed)
                self.assertEqual(bits, "")
                self.assertTrue(refusal)
        self.assertEqual(mf.bits_of(""), ("", ""))
        self.assertEqual(mf.bits_of("   "), ("", ""))

    def test_a_cell_that_holds_no_monogram_reads_as_none(self) -> None:
        for held in ("", None, "0" * 24, "0" * 23, "2" * 24, "legacy", "00011111" + "0" * 16):
            with self.subTest(held=held):
                self.assertEqual(mf.text_of(held), "")


class ANameWithoutOneIsDrawnByItsInitials(unittest.TestCase):
    def test_the_first_letters_of_the_first_three_words(self) -> None:
        self.assertEqual(mf.initials("Example Garden Supply Company"), "EGS")
        self.assertEqual(mf.initials("brook's gutter-cleaning"), "BGC")
        self.assertEqual(mf.initials("Orchard"), "O")

    def test_an_address_for_a_name_has_none(self) -> None:
        self.assertEqual(mf.initials("3-2-3-99-9-1"), "")
        self.assertEqual(mf.initials(""), "")


class TheAnchorTypesTheField(unittest.TestCase):
    def test_grounding_adds_the_baciloid_and_the_babelette(self) -> None:
        anchor = _Anchor([RADIX, _row("2-1-1", ["1-1-2", "3"], "nominal-256-3")])
        self.assertFalse(mf.grounded(anchor, namespace=fr.ARCHETYPE))
        rows, added = mf.grounded_monogram_rows(anchor, namespace=fr.ARCHETYPE)
        by_address = {r.datum_address: r.raw for r in rows}
        # Its own baciloid beside the colour's: the label is what says "characters".
        self.assertEqual(by_address["2-1-2"], [["2-1-2", "1-1-2", "3"], [mf.PARENT_LABEL]])
        self.assertEqual(by_address[ADDRESS], [[ADDRESS, "2-1-2", "0"], [mf.LABEL]])
        self.assertEqual(added, (f"2-1-2 {mf.PARENT_LABEL}", f"{ADDRESS} {mf.LABEL}"))
        self.assertTrue(mf.grounded(_Anchor(rows), namespace=fr.ARCHETYPE))

    def test_a_second_grounding_adds_nothing(self) -> None:
        rows, _added = mf.grounded_monogram_rows(_Anchor([RADIX]), namespace=fr.ARCHETYPE)
        again, added = mf.grounded_monogram_rows(_Anchor(rows), namespace=fr.ARCHETYPE)
        self.assertEqual(added, ())
        self.assertEqual([r.raw for r in again], [r.raw for r in rows])

    def test_an_anchor_without_the_radix_is_refused(self) -> None:
        with self.assertRaises(ValueError):
            mf.grounded_monogram_rows(_Anchor([]), namespace=fr.ARCHETYPE)

    def test_an_address_held_by_another_row_is_refused_never_relabelled(self) -> None:
        anchor = _Anchor([RADIX, _row(ADDRESS, ["1-1-2", "0"], "something-else")])
        with self.assertRaises(ValueError):
            mf.grounded_monogram_rows(anchor, namespace=fr.ARCHETYPE)


class TheMonogramLensReadsIt(unittest.TestCase):
    """A row's monogram cell is shown as its characters wherever a lens draws a cell, as a
    colour cell is shown as #rrggbb: recognised by the baciloid its babelette is backed by,
    never by the field's own label."""

    def _recognized(self, value: str):
        anchor = [RADIX, _row("2-1-2", ["1-1-2", "3"], "nominal-256-3"),
                  _row("2-1-3", ["1-1-2", "3"], mf.PARENT_LABEL),
                  _row("3-1-5", ["2-1-2", "0"], "paint-babelette"),
                  _row("3-1-7", ["2-1-3", "0"], "letters-babelette")]
        document = AuthoritativeDatumDocument(
            document_id="sandbox:example:letters", source_kind="sandbox_source",
            document_name="letters", relative_path="sandbox/example/letters",
            anchor_rows=tuple(anchor),
            rows=(_row("4-1-1", ["rf.3-1-7", value], "one"),
                  _row("4-1-2", ["rf.3-1-5", value], "two")))
        return recognize_authoritative_document(document).rows

    def test_a_babelette_on_its_baciloid_is_a_monogram_and_the_colours_stay_colours(self) -> None:
        letters, paint = self._recognized(mf.bits_of("FND")[0])
        self.assertEqual(letters.recognized_family, "monogram_babelette")
        self.assertEqual(paint.recognized_family, "color_babelette")

    def test_the_recogniser_spells_the_baciloid_as_the_field_does(self) -> None:
        from micyte.domains.datum_recognition import service

        self.assertEqual(service._MONOGRAM_PARENT_LABEL, mf.PARENT_LABEL)

    def test_the_family_resolves_the_monogram_lens(self) -> None:
        r = DEFAULT_DATUM_LENS_REGISTRY.resolve(recognized_family="monogram_babelette")
        self.assertEqual((r.lens_id, r.matched_on), ("monogram_text", "family"))

    def test_it_shows_and_stores_and_checks(self) -> None:
        lens = DEFAULT_DATUM_LENS_REGISTRY.lens_by_id("monogram_text")
        bits = mf.bits_of("FnD")[0]
        self.assertEqual(lens.decode(bits), "FnD")
        self.assertEqual(lens.encode("FnD"), bits)
        self.assertEqual(lens.encode("M"), mf.bits_of("M")[0])
        self.assertEqual(list(lens.validate_display("FND")), [])
        self.assertEqual(list(lens.validate_display("ABCD")), ["monogram_invalid"])
        self.assertEqual(list(lens.validate_display("A B")), ["monogram_invalid"])
        self.assertEqual(list(lens.validate_display("")), ["monogram_required"])
        self.assertEqual(lens.decode("0" * 24), "0" * 24, "all zero is no monogram, shown raw")


if __name__ == "__main__":
    unittest.main()
