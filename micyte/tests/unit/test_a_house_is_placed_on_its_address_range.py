"""A house is placed on the address range of its street, in its own town (2026-11-29).

The canvassing map needs a point per door, and the registrar holds none. TIGER/Line's
address-range edges place a house the way the Census geocoder does — along the edge whose
range holds its number, to its side — and `address_ranges` does it from the county's file, so
no address is sent anywhere. These hold the parts a wrong answer would come from: the name the
registrar writes and the one TIGER writes agreeing, the parity of a side, which side is left,
the town a repeated street name belongs to, and a house that cannot be placed staying unplaced.
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from micyte.domains.registry import address_ranges as ar

A, B = "town-a", "town-b"
# Two towns ~17 km apart, on one parallel.
A_X, B_X, Y = -81.00, -81.20, 41.00


def edge(name, x0, x1, *, left=None, right=None, y=Y, zip_code="44000"):
    side = lambda r: ar.Side(r[0], r[1], r[2], zip_code) if r else None  # noqa: E731
    return ar.Edge(ar.name_key(name), ((x0, y), (x1, y)), side(left), side(right))


def county():
    """Each town has a street of its own (which anchors it) and a `Main Pike` of the same
    numbers — the case a county-wide match gets wrong."""
    return [
        edge("First Run", A_X, A_X + 0.01, left=(1, 99, "O"), right=(2, 98, "E")),
        edge("Main Pike", A_X, A_X + 0.01, left=(101, 199, "O"), right=(100, 198, "E")),
        edge("Second Run", B_X, B_X + 0.01, left=(1, 99, "O"), right=(2, 98, "E"),
             zip_code="44999"),
        edge("Main Pike", B_X, B_X + 0.01, left=(101, 199, "O"), right=(100, 198, "E"),
             zip_code="44999"),
    ]


def house(key, number, street, town):
    return ar.House(key, number, f"{town}/{street}", ar.name_key(street), town)


def anchors():
    return [house(f"{t}-{n}", str(n), s, t) for t, s in ((A, "first_run"), (B, "second_run"))
            for n in (3, 11, 24, 50, 77)]


class TheNameIsTheRegistrars(unittest.TestCase):
    def test_tiger_abbreviations_and_the_registrars_words_agree(self) -> None:
        self.assertEqual(ar.name_key("S High St"), "south_high_street")
        self.assertEqual(ar.name_key("south_high_street"), "south_high_street")
        self.assertEqual(ar.name_key("Wooster Rd N"), "wooster_road_north")
        # The registrar abbreviates sometimes too.
        self.assertEqual(ar.name_key("rock_crk"), ar.name_key("Rock Crk"))

    def test_a_direction_inside_a_name_is_a_word_of_it(self) -> None:
        self.assertEqual(ar.name_key("N St"), "north_street")
        self.assertEqual(ar.name_key("E Ave"), "east_avenue")

    def test_the_looser_keys(self) -> None:
        self.assertEqual(ar.squashed("rock_cut_road"), ar.squashed("rockcut_road"))
        self.assertEqual(ar.cored("east_robinson_avenue"), "robinson_avenue")
        self.assertEqual(ar.cored("wooster_road_north"), "wooster_road")


class ADirectionIsForgivenOnlyWhereOneSideLeavesItOut(unittest.TestCase):
    """2026-12-03 (review): both ends were stripped of their direction, so South Main and
    North Main were one street to the looser key and a house on one was drawn on the other."""

    def _named(self, key: str) -> tuple[str, list[int]]:
        line = ((0.0, 0.0), (1.0, 0.0))
        return ar._Index([ar.Edge(k, line) for k in (
            "north_main_street", "robinson_avenue", "south_street")]).named(key)

    def test_two_different_directions_are_two_streets(self) -> None:
        self.assertEqual(self._named("south_main_street"), ("", []))
        self.assertEqual(self._named("north_main_street"), ("exact", [0]))

    def test_a_direction_one_side_leaves_out_is_the_same_street(self) -> None:
        self.assertEqual(self._named("main_street"), ("cored", [0]))
        self.assertEqual(self._named("east_robinson_avenue"), ("cored", [1]))

    def test_the_same_direction_at_the_other_end_is_the_same_street(self) -> None:
        """Measured 2026-12-04: the rule above, as first written, asked that one side carry
        no direction at all, and stopped placing 240 houses of one town. 238 of them were
        the registrar's ``wooster_road_north`` against the file's ``north_wooster_road``."""
        line = ((0.0, 0.0), (1.0, 0.0))
        index = ar._Index([ar.Edge(name, line) for name in (
            "north_wooster_road", "west_wooster_road", "wooster_road_west",
            "huston_street_east", "huston_street_west", "lauter_avenue_east")])
        self.assertEqual(index.named("wooster_road_north"), ("cored", [0]))
        self.assertEqual(index.named("wooster_road_west"), ("exact", [2]))
        self.assertEqual(index.named("east_huston_street"), ("cored", [3]))
        self.assertEqual(index.named("west_huston_street"), ("cored", [4]))
        # ...and a different direction is still a different street,
        self.assertEqual(index.named("lauter_avenue_west"), ("", []))
        # ...while a name written short still finds every spelling of it.
        self.assertEqual(index.named("huston_street"), ("cored", [3, 4]))
        self.assertEqual(ar.directions("north_wooster_road"), ar.directions("wooster_road_north"))
        self.assertEqual(ar.directions("north_main_street_east"), ("east", "north"))
        self.assertEqual(ar.directions("main_street"), ())

    def test_a_direction_and_a_suffix_alone_have_no_shorter_spelling(self) -> None:
        self.assertEqual(self._named("north_street"), ("", []))
        self.assertEqual(self._named("south_street"), ("exact", [2]))


class ARange(unittest.TestCase):
    def test_parity_is_kept(self) -> None:
        odd = ar.Side(101, 199, "O")
        self.assertTrue(odd.holds(151))
        self.assertFalse(odd.holds(150))
        self.assertFalse(odd.holds(201))
        self.assertTrue(ar.Side(100, 198, "").holds(151), "no parity: either")

    def test_a_range_may_run_down(self) -> None:
        down = ar.Side(199, 101, "O")
        self.assertTrue(down.holds(151))
        self.assertAlmostEqual(down.fraction(199), 0.0)
        self.assertAlmostEqual(down.fraction(101), 1.0)

    def test_left_is_left_of_the_way_the_line_runs(self) -> None:
        east = ((A_X, Y), (A_X + 0.01, Y))
        x, y = ar.along(east, 0.5, "L")
        self.assertAlmostEqual(x, A_X + 0.005, places=6)
        self.assertGreater(y, Y, "running east, left is north")
        self.assertLess(ar.along(east, 0.5, "R")[1], Y)
        north_m = (y - Y) * 110_570
        self.assertAlmostEqual(north_m, ar.SIDE_OFFSET_M, delta=0.5)


class AHouseIsPlacedInItsOwnTown(unittest.TestCase):
    def test_a_repeated_name_is_the_one_in_the_house_town(self) -> None:
        houses = [*anchors(), house("a-main", "151", "main_pike", A), house("b-main", "151", "main_pike", B)]
        placed = ar.place_houses(houses, county())
        self.assertLess(abs(placed.points["a-main"][0] - (A_X + 0.005)), 0.002)
        self.assertLess(abs(placed.points["b-main"][0] - (B_X + 0.005)), 0.002)
        self.assertGreater(placed.points["a-main"][1], Y, "151 is odd: the left side")
        self.assertEqual(placed.how["a-main"], "in its town")
        self.assertEqual(placed.how[f"{A}-3"], "one stretch", "First Run is one stretch")

    def test_a_number_only_the_other_towns_street_holds_is_not_placed_there(self) -> None:
        """Town B's Main Pike runs on past 199; town A's does not. A house in A numbered 251
        is a house the file cannot place — never one put 17 km away in B."""
        edges = [*county(), edge("Main Pike", B_X + 0.01, B_X + 0.02, left=(201, 299, "O"),
                                 zip_code="44999")]
        placed = ar.place_houses([*anchors(), house("a-far", "251", "main_pike", A)], edges)
        self.assertNotIn("a-far", placed.points)
        self.assertEqual(placed.unplaced["a-far"], "number outside every range")

    def test_inside_the_radius_the_towns_own_zip_code_wins(self) -> None:
        """Two stretches of one name, both in reach of town A: the nearer carries a
        neighbour's ZIP code, the other A's own. Adjacent towns share street names, and
        their ZIP codes are what tells them apart."""
        edges = [edge("First Run", A_X, A_X + 0.01, left=(1, 99, "O"), right=(2, 98, "E")),
                 edge("Main Pike", A_X + 0.008, A_X + 0.018, left=(101, 199, "O"),
                      zip_code="44001"),
                 edge("Main Pike", A_X - 0.019, A_X - 0.009, left=(101, 199, "O"))]
        anchor = [house(f"{A}-{n}", str(n), "first_run", A) for n in (3, 11, 24, 50, 77)]
        placed = ar.place_houses([*anchor, house("a-main", "151", "main_pike", A)], edges)
        self.assertLess(placed.points["a-main"][0], A_X, "the stretch carrying A's ZIP code")

    def test_the_number_sets_the_place_along_the_edge(self) -> None:
        placed = ar.place_houses(anchors(), county())
        low, high = placed.points[f"{A}-3"][0], placed.points[f"{A}-77"][0]
        self.assertLess(low, high, "the range runs from the edge's first point")

    def test_the_doors_of_a_face_are_spread_in_number_order(self) -> None:
        """1, 3 and 5 of a 1-99 side are interpolated into its first tenth; ranked, they
        line it. Running down (99-1) they line it from the other end."""
        up = [edge("Lone Run", A_X, A_X + 0.01, left=(1, 99, "O"))]
        down = [edge("Lone Run", A_X, A_X + 0.01, left=(99, 1, "O"))]
        houses = [house(f"d{n}", str(n), "lone_run", A) for n in (5, 1, 3)]
        for edges, order in ((up, ["d1", "d3", "d5"]), (down, ["d5", "d3", "d1"])):
            placed = ar.place_houses(houses, edges)
            xs = {k: (placed.points[k][0] - A_X) / 0.01 for k in order}
            self.assertEqual(sorted(order, key=xs.get), order)
            for k, want in zip(order, (1 / 6, 3 / 6, 5 / 6), strict=True):
                self.assertAlmostEqual(xs[k], want, delta=0.01, msg=k)
            self.assertTrue(all(placed.points[k][1] > Y for k in order), "the left side")

    def test_a_door_alone_on_its_face_keeps_its_number(self) -> None:
        placed = ar.place_houses([house("one", "11", "lone_run", A)],
                                 [edge("Lone Run", A_X, A_X + 0.01, left=(1, 99, "O"))])
        self.assertAlmostEqual((placed.points["one"][0] - A_X) / 0.01, 10 / 98, delta=0.01)

    def test_what_cannot_be_placed_is_said_and_not_guessed(self) -> None:
        houses = [*anchors(), house("past", "999", "main_pike", A), house("nowhere", "5", "unheard_of_lane", A), house("bare", "", "main_pike", A), house("lost", "151", "main_pike", "town-c")]
        placed = ar.place_houses(houses, county())
        self.assertEqual(placed.unplaced, {
            "past": "number outside every range",
            "nowhere": "street not in the file",
            "bare": "no number",
            "lost": "town has no anchor",
        })
        for key in placed.unplaced:
            self.assertNotIn(key, placed.points)

    def test_a_looser_key_is_named_as_the_way_it_was_found(self) -> None:
        houses = [*anchors(), house("east", "151", "east_main_pike", B)]
        placed = ar.place_houses(houses, county())
        self.assertEqual(placed.how["east"], "cored")
        self.assertLess(abs(placed.points["east"][0] - (B_X + 0.005)), 0.002)


class AStreetsOutline(unittest.TestCase):
    def test_one_ring_per_piece(self) -> None:
        one = ar.street_outline([((A_X, Y), (A_X + 0.01, Y))])
        self.assertEqual(len(one), 1)
        self.assertGreaterEqual(len(one[0]), 3)
        two = ar.street_outline([((A_X, Y), (A_X + 0.01, Y)), ((B_X, Y), (B_X + 0.01, Y))])
        self.assertEqual(len(two), 2)
        self.assertEqual(ar.street_outline([]), [])


class TheFileIsRead(unittest.TestCase):
    def test_a_written_file_reads_back_as_edges(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            stem = Path(tmp) / "addrfeat"
            ar.write_polylines(stem, [
                ({"FULLNAME": "Main Pike", "LFROMHN": "101", "LTOHN": "199", "PARITYL": "O",
                  "ZIPL": "44000", "TLID": "7"}, [(A_X, Y), (A_X + 0.01, Y)]),
                ({"FULLNAME": "", "LFROMHN": "1", "LTOHN": "9"}, [(B_X, Y), (B_X + 0.01, Y)]),
            ])
            rows = ar.read_dbf(stem.with_suffix(".dbf"))
            lines = ar.read_polylines(stem.with_suffix(".shp"))
        self.assertEqual(len(rows), 2)
        self.assertEqual(lines[0], [[(A_X, Y), (A_X + 0.01, Y)]])
        edges = ar.addrfeat_edges(rows, lines)
        self.assertEqual([e.key for e in edges], ["main_pike"], "an unnamed edge places nothing")
        self.assertEqual(edges[0].left, ar.Side(101, 199, "O", "44000"))
        self.assertIsNone(edges[0].right)
        self.assertEqual(edges[0].source, "7")


if __name__ == "__main__":
    unittest.main()
