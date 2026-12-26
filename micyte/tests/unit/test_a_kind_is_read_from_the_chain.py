"""What a datum is, read from what it refers down to (``micyte.core.mss.kind``).

The rule under test is the owner's: a datum is nothing but its references and a magnitude
beside each, so its kind is the walk down to layer 0 and no name. Each test here names one
way a reader could cheat (read a label, keep an address, keep the datum's own value, guess
at a missing row) and holds that the function does not.
"""

from __future__ import annotations

import inspect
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
        self.assertEqual(kind.written(ninth), "(gold * _)")
        far = kind.kind_of("1-1-1", _rows(("1-1-1", "0-0-14", "1")))
        self.assertEqual(kind.written(far), "(rudiment-14 * _)", "a place nobody has named yet")

    def test_a_carrier_is_named_as_the_base_names_it_and_its_name_is_never_hashed(self) -> None:
        labels = {int(row.address.split("-")[2]): row.label for row in load_base().rows if row.rudiment}
        self.assertEqual(set(kind.CARRIERS), set(labels) - set(kind.RUDIMENTS),
                         "every rudiment of the base past the eighth has a name here")
        for ordinal, name in kind.CARRIERS.items():
            # The ninth is the owner's `gold`; the base still labels it for what rides it.
            said = "fiat" if ordinal == 9 else name
            with self.subTest(rudiment=ordinal):
                self.assertTrue(labels[ordinal].startswith(said), labels[ordinal])
        source = inspect.getsource(kind._said)
        self.assertNotIn("carrier", source)
        self.assertNotIn("CARRIERS", source)


class TheBaseSaysWhatItsNamesSay(unittest.TestCase):
    """Draft 0 as first shipped typed a temperature by the same quantity as a whole number
    and put the second on the time POSITION. Read by reference alone the two fields were one
    thing, and a length of time could not be said at all."""

    def setUp(self) -> None:
        base = load_base()
        self.base = base
        self.rows = [list(row.raw) for row in anchor_rows(base)]

    def kind_of(self, field: str) -> kind.Kind:
        return kind.kind_of(self.base.field(field), self.rows)

    def test_a_temperature_is_not_a_whole_number(self) -> None:
        temperature, number = self.kind_of("temperature"), self.kind_of("number")
        self.assertNotEqual(kind.signature(temperature), kind.signature(number))
        self.assertNotEqual(kind.form(temperature), kind.form(number))

    def test_a_temperature_is_vibrations_of_hydrogen_in_one_second(self) -> None:
        found = self.kind_of("temperature")
        self.assertEqual([(r.carrier or r.dimension, r.aspect) for r in kind.rudiments(found)],
                         [("hydrogen", kind.UNIT), ("time", kind.UNIT)])
        # k/h, both exact since 2019: 20,836,619,123.3 vibrations a second for each kelvin.
        self.assertIn("hydrogen * 208366191,", kind.written(found))
        self.assertEqual(round(1.380649e-23 / 6.62607015e-34 / 100), 208366191)

    def test_a_moment_is_a_place_in_time_and_the_second_is_a_length_of_it(self) -> None:
        (where,) = kind.rudiments(self.kind_of("instant"))
        self.assertEqual((where.dimension, where.aspect), ("time", kind.POSITION))
        second = next(row for row in self.base.rows if row.label == "tiu-babel-second")
        (what,) = kind.rudiments(kind.kind_of(second.address, self.rows))
        self.assertEqual((what.dimension, what.aspect), ("time", kind.UNIT))
        self.assertFalse([row.label for row in self.base.rows
                          if row.label.startswith("second") and row.on == "0-0-1"],
                         "nothing named for a length of time rides the place in time")

    def test_the_same_form_on_two_carriers_is_a_colour_and_a_temperature(self) -> None:
        case = next(c for c in mss_vectors.kind_cases() if c["name"] == "things grounded by reasoning")
        named = {row[1][0]: row[0][0] for row in case["rows"]}

        def strands(name: str) -> list[str]:
            found = kind.kind_of(named[name], case["rows"])
            return [r.carrier or f"{r.dimension}-{r.aspect}" for r in kind.rudiments(found)]

        self.assertEqual(strands("colour, as how fast its light vibrates"), ["photon", "time-unit"])
        self.assertEqual(strands("temperature, as how fast matter vibrates"), ["hydrogen", "time-unit"])
        self.assertEqual(strands("speed"), ["space-unit", "time-unit"])
        self.assertEqual(strands("moment"), ["time-position"])
        self.assertEqual(strands("duration"), ["time-unit"])

    def test_what_the_second_thing_is_says_a_rate_from_a_substance(self) -> None:
        """``docs/standards/mpi/grounding.md`` §2: a row of two pairs has no sign for "per"
        and needs none. The counted thing is first; the second thing is a dimension's unit
        (so much IN a second) or a carrier (so much OF gold), and which is read from its
        place in layer 0. A cent is written here as the package writes it: 4600 increments
        of mass, of gold."""
        case = next(c for c in mss_vectors.kind_cases() if c["name"] == "things grounded by reasoning")
        named = {row[1][0]: row[0][0] for row in case["rows"]}
        rows = [*case["rows"], [["2-2-9", "1-1-3", "4600", "0-0-9", "1"], ["a cent"]]]

        def second(address: str) -> tuple[str, str]:
            last = kind.rudiments(kind.kind_of(address, rows))[-1]
            return last.dimension, last.carrier

        rates = ["speed", "colour, as how fast its light vibrates",
                 "temperature, as how fast matter vibrates"]
        self.assertEqual([second(named[name]) for name in rates], [("time", "")] * 3)
        self.assertEqual(second("2-2-9"), ("", "gold"))
        # Written the other way round it is another kind, and reads as time of a metre.
        turned = [*case["rows"], [["2-2-8", "1-1-1", "1", "1-1-2", "1"], ["a second in a metre"]]]
        self.assertNotEqual(kind.signature(kind.kind_of("2-2-8", turned)),
                            kind.signature(kind.kind_of("2-2-1", turned)))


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
