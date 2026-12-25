"""What a datum is, read from what it refers down to (``micyte.core.mss.kind``).

The rule under test is the owner's: a datum is nothing but its references and a magnitude
beside each, so its kind is the walk down to layer 0 and no name. Each test here names one
way a reader could cheat (read a label, keep an address, keep the datum's own value, guess
at a missing row) and holds that the function does not.
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from micyte.core.datum_documents import AuthoritativeDatumDocumentRow
from micyte.core.msl import anchor_rows, load_base
from micyte.core.mss import kind
from micyte.core.mss import vectors as mss_vectors

VECTORS = Path(__file__).resolve().parents[3] / "docs" / "standards" / "mss" / "vectors" / "kinds.json"


def _rows(*heads: tuple[str, ...], label: str = "") -> list[list]:
    return [[list(head), [label]] for head in heads]


#: A title as the base grounds one: 64 bytes, a byte being 256 of the nominal unit.
TEXT = (("1-1-1", "0-0-6", "256"), ("2-1-1", "1-1-1", "64"), ("3-1-1", "2-1-1", "0"))


def _anthology() -> list[list]:
    return next(case for case in mss_vectors.kind_cases() if case["name"] == "the anthology")["rows"]


class TheRudimentsAreTheStandardsLayerZero(unittest.TestCase):
    def test_the_table_says_what_the_base_calls_each(self) -> None:
        said = {"time": "time", "space": "spacial", "nominal": "nominal", "mass": "mass"}
        aspect = {kind.POSITION: "ordinal-position", kind.UNIT: "incramental-unit"}
        labels = {int(row.address.split("-")[2]): row.label for row in load_base().rows if row.rudiment}
        for ordinal, (dimension, how) in kind.RUDIMENTS.items():
            with self.subTest(rudiment=ordinal):
                self.assertEqual(labels[ordinal], f"{said[dimension]}-{aspect[how]}")

    def test_a_rudiment_past_the_eighth_is_a_unit_of_its_own(self) -> None:
        ninth = kind.kind_of("1-1-1", _rows(("1-1-1", "0-0-9", "1")))
        (found,) = kind.rudiments(ninth)
        self.assertEqual((found.ordinal, found.dimension, found.aspect), (9, "", kind.UNIT))
        self.assertEqual(kind.written(ninth), "(rudiment-9 * _)")


class TheOwnersExampleIsReadWithNoNameConsulted(unittest.TestCase):
    def setUp(self) -> None:
        self.rows = _anthology()

    def _comes_down_to(self, address: str) -> list[tuple[str, str]]:
        return [(r.dimension, r.aspect) for r in kind.rudiments(kind.kind_of(address, self.rows))]

    def test_each_layer_comes_down_to_the_rudiment_he_put_it_on(self) -> None:
        for address, what, expected in (
                ("1-1-7", "a second", [("time", "unit")]),
                ("1-1-9", "UTC", [("time", "position")]),
                ("1-1-1", "a centimetre", [("space", "unit")]),
                ("2-1-5", "four bytes", [("nominal", "unit")]),
                ("3-1-2", "the utc field", [("time", "position")]),
                ("4-2-1", "the y2k event", [("time", "position")]),
                ("4-1-1", "a domain name", [("nominal", "unit")])):
            with self.subTest(datum=what):
                self.assertEqual(self._comes_down_to(address), expected)

    def test_scrambling_every_name_changes_nothing(self) -> None:
        nameless = [[row[0], ["x" * (i + 1)]] for i, row in enumerate(self.rows)]
        for row in self.rows:
            address = row[0][0]
            with self.subTest(datum=address):
                self.assertEqual(kind.kind_of(address, nameless), kind.kind_of(address, self.rows))

    def test_two_events_are_one_kind_and_the_event_is_not_a_domain_name(self) -> None:
        y2k, century = (kind.signature(kind.kind_of(a, self.rows)) for a in ("4-2-1", "4-2-2"))
        self.assertEqual(y2k, century)
        self.assertNotEqual(y2k, kind.signature(kind.kind_of("4-1-1", self.rows)))


class AnAddressIsFollowedAndDropped(unittest.TestCase):
    def test_one_field_numbered_twice_has_one_signature(self) -> None:
        moved = (("1-1-7", "0-0-6", "256"), ("2-1-40", "1-1-7", "64"), ("3-1-9", "2-1-40", "0"))
        here, there = kind.kind_of("3-1-1", _rows(*TEXT)), kind.kind_of("3-1-9", _rows(*moved))
        self.assertEqual(kind.signature(here), kind.signature(there))
        self.assertEqual(kind.form(here), kind.form(there))
        self.assertEqual(here, there, "the walk itself holds no address")


class WhoseMagnitudeIsWhose(unittest.TestCase):
    def test_a_datums_own_magnitude_is_not_its_kind(self) -> None:
        one = kind.kind_of("2-1-1", _rows(*TEXT))
        other = kind.kind_of("2-1-1", _rows(TEXT[0], ("2-1-1", "1-1-1", "32")))
        self.assertEqual(kind.signature(one), kind.signature(other), "64 bytes and 32: both bytes")

    def test_a_magnitude_beneath_it_is(self) -> None:
        short = (TEXT[0], ("2-1-1", "1-1-1", "32"), TEXT[2])
        title, hash_ = kind.kind_of("3-1-1", _rows(*TEXT)), kind.kind_of("3-1-1", _rows(*short))
        self.assertNotEqual(kind.signature(title), kind.signature(hash_))
        self.assertEqual(kind.form(title), kind.form(hash_), "the same dimensions all the way down")

    def test_a_unit_of_bits_is_not_a_unit_of_bytes_to_what_rides_it(self) -> None:
        bits = (("1-1-1", "0-0-6", "2"), TEXT[1], TEXT[2])
        self.assertNotEqual(kind.signature(kind.kind_of("3-1-1", _rows(*TEXT))),
                            kind.signature(kind.kind_of("3-1-1", _rows(*bits))))

    def test_two_records_of_the_same_fields_are_one_kind_whatever_they_hold(self) -> None:
        records = _rows(("4-2-1", "rf.3-1-1", "spade", "rf.3-1-1", "long"),
                        ("4-2-2", "rf.3-1-1", "rake", "rf.3-1-1", ""),
                        ("4-1-1", "rf.3-1-1", "spade"))
        anchor = _rows(*TEXT)
        spade, rake, lone = (kind.signature(kind.kind_of(a, records, anchor=anchor))
                             for a in ("4-2-1", "4-2-2", "4-1-1"))
        self.assertEqual(spade, rake)
        self.assertNotEqual(spade, lone, "a record of one field is not a record of two")

    def test_a_table_is_the_kinds_it_groups_each_once(self) -> None:
        anchor = _rows(*TEXT)
        records = [("4-1-1", "rf.3-1-1", "a"), ("4-1-2", "rf.3-1-1", "b"), ("4-1-3", "rf.3-1-1", "c")]
        two = _rows(*records[:2], ("5-0-1", "~", "4-1-1", "4-1-2"))
        three = _rows(*records, ("5-0-1", "~", "4-1-1", "4-1-2", "4-1-3"))
        self.assertEqual(kind.signature(kind.kind_of("5-0-1", two, anchor=anchor)),
                         kind.signature(kind.kind_of("5-0-1", three, anchor=anchor)))
        mixed = _rows(*records[:1], ("4-2-1", "rf.3-1-1", "a", "rf.3-1-1", "b"),
                      ("5-0-1", "~", "4-1-1", "4-2-1"))
        self.assertNotEqual(kind.signature(kind.kind_of("5-0-1", two, anchor=anchor)),
                            kind.signature(kind.kind_of("5-0-1", mixed, anchor=anchor)))

    def test_an_id_in_a_tree_is_one_kind_however_far_the_tree_has_grown(self) -> None:
        def anchor(tree: str) -> list[list]:
            return _rows(("1-1-4", "0-0-5", tree), ("2-0-1", "~", "1-1-4"), ("3-1-13", "2-0-1", "0"))

        small, grown = (kind.kind_of("3-1-13", anchor(tree)) for tree in ("010100", "0110101101"))
        self.assertEqual(kind.signature(small), kind.signature(grown))
        self.assertEqual([(r.dimension, r.aspect) for r in kind.rudiments(small)],
                         [("nominal", "position")])


class WhereAReferenceIsFollowed(unittest.TestCase):
    def test_a_plain_address_is_the_documents_and_a_marked_one_the_anchors(self) -> None:
        # Both hold a row at 4-1-1. The document's own is a time; the anchor's is text.
        document = _rows(("1-1-1", "0-0-2", "9"), ("4-1-1", "1-1-1", "5"),
                         ("5-2-1", "4-1-1", "1", "rf.4-1-1", "1"))
        anchor = _rows(*TEXT, ("4-1-1", "3-1-1", "0"))
        found = kind.rudiments(kind.kind_of("5-2-1", document, anchor=anchor))
        self.assertEqual([(r.dimension, r.aspect) for r in found],
                         [("time", "unit"), ("nominal", "unit")])

    def test_rows_are_read_as_objects_as_stored_dictionaries_and_as_a_mapping(self) -> None:
        heads = _rows(*TEXT)
        objects = [AuthoritativeDatumDocumentRow(datum_address=row[0][0], raw=row) for row in heads]
        stored = [{"datum_address": row[0][0], "raw": row} for row in heads]
        mapped = {row[0][0]: row for row in heads}
        expected = kind.kind_of("3-1-1", heads)
        for shape, rows in (("objects", objects), ("stored", stored), ("mapping", mapped)):
            with self.subTest(rows=shape):
                self.assertEqual(kind.kind_of("3-1-1", rows), expected)

    def test_every_datum_of_the_base_is_read_whole(self) -> None:
        rows = anchor_rows(load_base())
        for row in rows:
            with self.subTest(datum=row.datum_address):
                found = kind.kind_of(row.datum_address, rows)
                self.assertEqual(kind.unresolved(found), ())
                self.assertTrue(isinstance(found, kind.Rudiment) or kind.rudiments(found))


class NothingIsGuessed(unittest.TestCase):
    def test_a_reference_that_leads_nowhere_is_kept_and_is_no_rudiment(self) -> None:
        rows = _rows(("2-1-1", "1-1-9", "4"), ("2-1-2", "ref.1-1-1", "4"), ("2-1-3", "2-1-3", "4"),
                     ("2-1-4", "0-1-1", "4"), ("2-1-5", "0-0-0", "4"))
        for address, token in (("2-1-1", "1-1-9"), ("2-1-2", "ref.1-1-1"), ("2-1-3", "2-1-3"),
                               ("2-1-4", "0-1-1")):
            with self.subTest(datum=address):
                found = kind.kind_of(address, rows)
                self.assertEqual([u.token for u in kind.unresolved(found)], [token])
                self.assertEqual(kind.rudiments(found), ())
                self.assertTrue(kind.unresolved(found)[0].why)
        self.assertIsInstance(kind.kind_of("9-9-9", rows), kind.Unresolved)
        self.assertEqual(kind.kind_of("2-1-5", rows), kind.Datum(()), "a reference to nothing is no strand")

    def test_an_unresolved_kind_is_not_the_kind_it_would_have_been(self) -> None:
        whole = kind.kind_of("3-1-1", _rows(*TEXT))
        broken = kind.kind_of("3-1-1", _rows(TEXT[0], TEXT[2]))
        self.assertNotEqual(kind.signature(whole), kind.signature(broken))
        self.assertNotEqual(kind.form(whole), kind.form(broken))


class TheVectorsAreWhatTheFunctionReads(unittest.TestCase):
    def test_the_committed_file_is_this_builds(self) -> None:
        self.assertEqual(VECTORS.read_text(encoding="utf-8"),
                         mss_vectors.text_of(mss_vectors.build_kinds()),
                         "run: python -m micyte.core.mss.vectors --write")

    def test_every_vector_reads_back(self) -> None:
        data = json.loads(VECTORS.read_text(encoding="utf-8"))
        self.assertEqual(data["status"], "draft")
        for case in data["cases"]:
            for said in case["read"]:
                with self.subTest(case=case["name"], datum=said["address"]):
                    found = kind.kind_of(said["address"], case["rows"], anchor=case["anchor"])
                    self.assertEqual(
                        (kind.written(found), kind.signature(found), kind.form(found),
                         [r.ordinal for r in kind.rudiments(found)],
                         [u.token for u in kind.unresolved(found)]),
                        (said["written"], said["signature"], said["form"], said["rudiments"],
                         said["unresolved"]))


if __name__ == "__main__":
    unittest.main()
