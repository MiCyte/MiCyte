"""A colour is three base-256 digits: one field of 16,777,216 values, written in 24 bits.

The operator, 2026-11-29: a field for brand colours, typed by "a nominal ordinal value
abstraction to create a 3 valued hexcode field (nominal-256-3) ... understood as a color
denotation datum", where "any single value requires 24 bits to represent". So the anchor holds
``nominal-256-3`` (three digits of the nominal radix), each colour field is a babelette on it,
and the colour lens reads its 24 bits as ``#rrggbb``. Python and the browser's runner give the
same answers (`fnd_app/tests/e2e/test_the_script_runs_the_same_lenses.py`).
"""

from __future__ import annotations

import unittest

from micyte.core.datum_documents import AuthoritativeDatumDocument, AuthoritativeDatumDocumentRow
from micyte.core.datum_ops import color_field as cf
from micyte.core.datum_ops import field_registry as fr
from micyte.domains.datum_recognition.service import recognize_authoritative_document
from micyte.state_machine.lens import DEFAULT_DATUM_LENS_REGISTRY


def _row(address: str, head: list[str], label: str) -> AuthoritativeDatumDocumentRow:
    return AuthoritativeDatumDocumentRow(datum_address=address, raw=[[address, *head], [label]])


class _Anchor:
    def __init__(self, rows) -> None:
        self.rows = list(rows)


RADIX = _row("1-1-2", ["0-0-6", "256"], cf.NOMINAL_RADIX_LABEL)
#: Where the namespace keeps ``brand_color``: reserved, so read through ``markers_for``.
ADDRESS = fr.markers_for(fr.ARCHETYPE, ["brand_color"])["brand_color"].split(".", 1)[1]


class AValueIsItsTwentyFourBits(unittest.TestCase):
    def test_the_field_has_256_cubed_values_in_24_bits(self) -> None:
        self.assertEqual((cf.DIGITS, cf.BITS, cf.VALUES), (3, 24, 16_777_216))
        self.assertEqual(cf.bits_of("#000000"), ("0" * 24, ""))
        self.assertEqual(cf.bits_of("#ffffff"), ("1" * 24, ""))

    def test_red_is_the_first_digit(self) -> None:
        self.assertEqual(cf.bits_of("#ff0000")[0], "1" * 8 + "0" * 16)
        self.assertEqual(cf.bits_of("#0000ff")[0], "0" * 16 + "1" * 8)

    def test_every_typed_form_of_one_colour_is_one_value(self) -> None:
        bits = cf.bits_of("#1f6f43")[0]
        for typed in ("1f6f43", "#1F6F43", "  #1f6f43 "):
            with self.subTest(typed=typed):
                self.assertEqual(cf.bits_of(typed), (bits, ""))
        self.assertEqual(cf.bits_of("#abc"), cf.bits_of("#aabbcc"))
        self.assertEqual(cf.hex_of(bits), "#1f6f43")

    def test_a_round_trip_over_the_corners_and_a_stride(self) -> None:
        for n in (0, 1, 255, 256, 65_535, 65_536, cf.VALUES - 1, *range(0, cf.VALUES, 524_287)):
            hex_ = f"#{n:06x}"
            with self.subTest(hex=hex_):
                self.assertEqual(cf.hex_of(cf.bits_of(hex_)[0]), hex_)

    def test_what_is_not_a_colour_is_refused_or_read_as_none(self) -> None:
        for typed in ("red", "#ggg", "#1234", "#1f6f43a", "rgb(1,2,3)", "#١٢٣"):
            with self.subTest(typed=typed):
                bits, error = cf.bits_of(typed)
                self.assertEqual(bits, "")
                self.assertIn("not a colour", error)
        self.assertEqual(cf.bits_of(""), ("", ""))
        for held in ("", "0" * 23, "0" * 25, "2" * 24, "legacy", None):
            with self.subTest(held=held):
                self.assertEqual(cf.hex_of(held), "")


class TheAnchorTypesTheField(unittest.TestCase):
    def test_grounding_adds_the_baciloid_and_the_babelette(self) -> None:
        anchor = _Anchor([RADIX, _row("2-1-1", ["1-1-2", "17"], "nominal-256-17")])
        rows, added = cf.grounded_color_rows(anchor, namespace=fr.ARCHETYPE, fields=["brand_color"])
        by_address = {r.datum_address: r.raw for r in rows}
        self.assertEqual(by_address["2-1-2"], [["2-1-2", "1-1-2", "3"], ["nominal-256-3"]])
        self.assertEqual(by_address[ADDRESS], [[ADDRESS, "2-1-2", "0"], ["brand_color-babelette"]])
        self.assertEqual(added, ("2-1-2 nominal-256-3", f"{ADDRESS} brand_color-babelette"))
        self.assertEqual(cf.color_fields(_Anchor(rows), namespace=fr.ARCHETYPE), ("brand_color",))

    def test_a_second_grounding_adds_nothing(self) -> None:
        rows, _ = cf.grounded_color_rows(_Anchor([RADIX]), namespace=fr.ARCHETYPE,
                                         fields=["brand_color"])
        again, added = cf.grounded_color_rows(_Anchor(rows), namespace=fr.ARCHETYPE,
                                              fields=["brand_color"])
        self.assertEqual(added, ())
        self.assertEqual([r.raw for r in again], [r.raw for r in rows])

    def test_the_baciloid_is_found_by_its_label_wherever_it_is(self) -> None:
        held = _row("2-1-9", ["1-1-2", "3"], "nominal-256-3")
        rows, added = cf.grounded_color_rows(_Anchor([RADIX, held]), namespace=fr.ARCHETYPE,
                                             fields=["brand_color"])
        self.assertEqual(added, (f"{ADDRESS} brand_color-babelette",))
        self.assertIn([ADDRESS, "2-1-9", "0"], [r.raw[0] for r in rows])

    def test_an_address_held_by_another_row_is_refused_not_relabelled(self) -> None:
        other = _row(ADDRESS, ["2-1-1", "0"], "somebody-babelette")
        with self.assertRaisesRegex(ValueError, "somebody-babelette"):
            cf.grounded_color_rows(_Anchor([RADIX, other]), namespace=fr.ARCHETYPE,
                                   fields=["brand_color"])

    def test_no_nominal_radix_is_refused(self) -> None:
        with self.assertRaisesRegex(ValueError, "nominal radix"):
            cf.grounded_color_rows(_Anchor([]), namespace=fr.ARCHETYPE, fields=["brand_color"])


class TheColourLensReadsIt(unittest.TestCase):
    def _recognized(self, value: str):
        anchor = [RADIX, _row("2-1-2", ["1-1-2", "3"], "nominal-256-3"),
                  _row("3-1-5", ["2-1-2", "0"], "paint-babelette"),
                  _row("3-1-6", ["2-1-1", "0"], "title-babelette")]
        document = AuthoritativeDatumDocument(
            document_id="sandbox:example:swatches", source_kind="sandbox_source",
            document_name="swatches", relative_path="sandbox/example/swatches",
            anchor_rows=tuple(anchor),
            rows=(_row("4-1-1", ["rf.3-1-5", value], "one"),))
        return recognize_authoritative_document(document).rows[0]

    def test_a_babelette_on_the_baciloid_is_a_colour_whatever_it_is_called(self) -> None:
        self.assertEqual(self._recognized(cf.bits_of("#1f6f43")[0]).recognized_family,
                         "color_babelette")

    def test_the_recogniser_spells_the_baciloid_as_the_field_does(self) -> None:
        """The recogniser may not import the field's module (its domain reaches nothing
        outside itself), so it spells the label it looks for; the two must agree, or no
        colour field is recognised and every one reads as raw bits."""
        from micyte.domains.datum_recognition import service

        self.assertEqual(service._COLOR_PARENT_LABEL, cf.COLOR_PARENT_LABEL)

    def test_the_family_resolves_the_colour_lens(self) -> None:
        r = DEFAULT_DATUM_LENS_REGISTRY.resolve(recognized_family="color_babelette")
        self.assertEqual((r.lens_id, r.matched_on), ("color_hex", "family"))

    def test_it_shows_and_stores_and_checks(self) -> None:
        lens = DEFAULT_DATUM_LENS_REGISTRY.lens_by_id("color_hex")
        bits = cf.bits_of("#1f6f43")[0]
        self.assertEqual(lens.decode(bits), "#1f6f43")
        self.assertEqual(lens.encode("#1F6F43"), bits)
        self.assertEqual(lens.encode("#abc"), cf.bits_of("#aabbcc")[0])
        self.assertEqual(list(lens.validate_display("#1f6f43")), [])
        self.assertEqual(list(lens.validate_display("#12")), ["color_invalid"])
        self.assertEqual(list(lens.validate_display("")), ["color_required"])
        self.assertEqual(lens.decode("legacy"), "legacy")


if __name__ == "__main__":
    unittest.main()


class AViewscopeDrawsItAsASwatch(unittest.TestCase):
    def test_a_colour_field_is_a_swatch_by_default_and_read_only_with_a_reason(self) -> None:
        from micyte.core.datum_ops import viewscope as vs

        self.assertEqual(vs.DEFAULT_PRIMITIVE["brand_color"], "swatch")
        slot = vs.Slot(field="brand_color", primitive="swatch")
        self.assertFalse(slot.editable)
        self.assertIn("#rrggbb", slot.not_editable_because)

    def test_the_payload_carries_each_cell_as_the_colour_it_denotes(self) -> None:
        from micyte.core.datum_ops import viewscope as vs
        from micyte.tools._viewscope import _slot_payload

        cells = [cf.bits_of("#1f6f43")[0], "legacy", cf.bits_of("#fff")[0]]
        payload = _slot_payload(vs.Slot(field="brand_color", primitive="swatch"),
                                {"brand_color": cells})
        self.assertEqual(payload["colors"], ["#1f6f43", "", "#ffffff"])
        self.assertEqual(payload["values"], cells)
