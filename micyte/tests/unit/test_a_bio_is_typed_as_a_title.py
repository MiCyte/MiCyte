"""A bio is lines typed as a title is (`micyte.core.datum_ops.bio_field`).

* grounding adds one babelette at the namespace's ``bio`` address, typed by what the title's
  babelette is typed by, and a second grounding adds nothing;
* an anchor that types no title, or holds another row at the address, is refused, never
  relabelled;
* a stored bio reads back as its text, a blank line kept between paragraphs and trailing ones
  dropped; a cell that is not a title's worth of binary digits reads as an empty line.
"""

from __future__ import annotations

import unittest
from types import SimpleNamespace

from micyte.core.datum_documents import AuthoritativeDatumDocumentRow
from micyte.core.datum_ops import bio_field
from micyte.core.datum_ops import field_registry as fr
from micyte.core.datum_ops.labels import encode_label_bits

NAMESPACE = fr.REGISTRAR


def _at(field: str) -> str:
    return fr.markers_for(NAMESPACE, [field])[field].split(".", 1)[1]


def _anchor(*extra: AuthoritativeDatumDocumentRow) -> SimpleNamespace:
    title = _at("title")
    return SimpleNamespace(rows=[
        AuthoritativeDatumDocumentRow(datum_address="2-1-1",
                                      raw=[["2-1-1", "1-1-1", "64"], ["niu-baciloid-256-64"]]),
        AuthoritativeDatumDocumentRow(datum_address=title,
                                      raw=[[title, "2-1-1", "0"], ["title-babelette"]]),
        *extra])


class GroundingABio(unittest.TestCase):
    def test_it_is_typed_as_the_title_and_added_once(self) -> None:
        anchor = _anchor()
        self.assertFalse(bio_field.grounded(anchor, namespace=NAMESPACE))
        rows, added = bio_field.grounded_bio_rows(anchor, namespace=NAMESPACE)
        self.assertEqual(added, (f"{_at('bio')} bio-babelette",))
        grounded = SimpleNamespace(rows=rows)
        self.assertTrue(bio_field.grounded(grounded, namespace=NAMESPACE))
        row = next(r for r in rows if r.datum_address == _at("bio"))
        self.assertEqual(row.raw, [[_at("bio"), "2-1-1", "0"], ["bio-babelette"]])
        self.assertEqual(bio_field.grounded_bio_rows(grounded, namespace=NAMESPACE)[1], ())

    def test_an_anchor_with_no_title_or_a_held_address_is_refused(self) -> None:
        with self.assertRaisesRegex(ValueError, "types no title"):
            bio_field.grounded_bio_rows(SimpleNamespace(rows=[]), namespace=NAMESPACE)
        held = AuthoritativeDatumDocumentRow(datum_address=_at("bio"),
                                             raw=[[_at("bio"), "2-1-1", "0"], ["other-babelette"]])
        with self.assertRaisesRegex(ValueError, "other-babelette"):
            bio_field.grounded_bio_rows(_anchor(held), namespace=NAMESPACE)


class ReadingABio(unittest.TestCase):
    def test_its_lines_read_back_as_its_text(self) -> None:
        lines = ["Fences built to last.", "", "Family run since 1994.", "", ""]
        self.assertEqual(bio_field.text_of([encode_label_bits(line) for line in lines]),
                         "Fences built to last.\n\nFamily run since 1994.")

    def test_a_cell_that_is_not_a_line_reads_as_empty(self) -> None:
        self.assertEqual(bio_field.text_of(["0101", None, encode_label_bits("kept")]), "\n\nkept")


if __name__ == "__main__":
    unittest.main()
