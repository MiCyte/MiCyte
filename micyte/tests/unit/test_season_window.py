"""A crop cites stages, a place supplies dates, and the filter has three answers.

The two counties here are the live extremes of the minted calendar: Fulton has 156 frost-free
days and Cuyahoga 218, measured over all 88. They are in the test because "the same taxon
answers differently in two counties" is the claim the whole relative design exists to make,
and a fixture of invented dates could not make it.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from micyte.agro import season_window as sw
from micyte.agro.stage_calendar import STAGES

#: taxonomy/stage_calendar, read 2026-11-02. Quadrennial magnitudes, median year.
FULTON = sw.Place(node="3-2-3-17-26", label="fulton_county", stages={
    "very_early_spring": 460, "last_hard_freeze": 481, "early_spring": 485,
    "cool_spring": 490, "late_spring": 500, "warm_season": 514, "early_fall": 604,
    "first_frost": 646, "late_fall": 652, "first_hard_freeze": 659})
CUYAHOGA = sw.Place(node="3-2-3-17-18", label="cuyahoga_county", stages={
    "very_early_spring": 436, "last_hard_freeze": 457, "early_spring": 460,
    "cool_spring": 464, "late_spring": 474, "warm_season": 488, "early_fall": 640,
    "first_frost": 682, "late_fall": 687, "first_hard_freeze": 692})

TOMATO = sw.Crop(taxon="1-1-3-3-5-8-25", label="solanum_lycopersicum",
                 planted_after="late_spring", harvested_before="first_frost",
                 gestation_days=75, occupancy=sw.ANNUAL)
#: A long-season annual: fits Cuyahoga's 208 days between those two stages, not Fulton's 146.
LONG_SEASON = sw.Crop(label="citrullus_lanatus", planted_after="late_spring",
                      harvested_before="first_frost", gestation_days=170,
                      occupancy=sw.ANNUAL)


class TheOrdinalIsTheComparison(unittest.TestCase):
    def test_a_stage_knows_its_position_with_no_date(self) -> None:
        self.assertEqual(sw.stage_ordinal("very_early_spring"), 1)
        self.assertEqual(sw.stage_ordinal("warm_season"), 6)
        self.assertEqual(sw.stage_ordinal("first_hard_freeze"), len(STAGES))

    def test_a_name_that_is_not_a_stage_has_no_position(self) -> None:
        for absent in ("", "midsummer", None, "WARM_SEASON", 6):
            with self.subTest(value=absent):
                self.assertEqual(sw.stage_ordinal(absent), 0)


class TheSameCropAnswersDifferentlyInTwoPlaces(unittest.TestCase):
    def test_a_long_season_crop_fits_the_long_county_and_not_the_short_one(self) -> None:
        north = sw.season_window(LONG_SEASON, CUYAHOGA)
        west = sw.season_window(LONG_SEASON, FULTON)
        self.assertEqual(north.answer, sw.FITS)
        self.assertEqual(west.answer, sw.DOES_NOT_FIT)
        self.assertEqual(north.days, 208)
        self.assertEqual(west.days, 146)
        self.assertIn("170 days", west.reason)

    def test_a_short_season_crop_fits_both(self) -> None:
        for place in (FULTON, CUYAHOGA):
            with self.subTest(place=place.label):
                self.assertEqual(sw.season_window(TOMATO, place).answer, sw.FITS)

    def test_the_verdict_carries_the_two_magnitudes_a_surface_shows(self) -> None:
        verdict = sw.season_window(TOMATO, FULTON)
        self.assertEqual((verdict.earliest, verdict.latest), (500, 646))
        self.assertEqual(verdict.days, 146)


class ACropWithNoWindowAnswersUnknown(unittest.TestCase):
    def test_a_taxon_nobody_has_described_is_neither_offered_nor_hidden(self) -> None:
        verdict = sw.season_window(sw.Crop(label="musa_acuminata"), FULTON)
        self.assertEqual(verdict.answer, sw.UNKNOWN)
        self.assertFalse(verdict.fits)
        self.assertIn("planted_after and harvested_before unset", verdict.reason)

    def test_unknown_is_not_a_yes(self) -> None:
        # The reason `answer` is not a bool: 4,119 taxa and most carry no window.
        self.assertFalse(sw.Verdict(sw.UNKNOWN, "").fits)
        self.assertFalse(sw.Verdict(sw.DOES_NOT_FIT, "").fits)
        self.assertTrue(sw.Verdict(sw.FITS, "").fits)

    def test_half_a_window_is_still_no_window_and_says_which_half(self) -> None:
        verdict = sw.season_window(sw.Crop(planted_after="late_spring"), FULTON)
        self.assertEqual(verdict.answer, sw.UNKNOWN)
        self.assertIn("harvested_before", verdict.reason)
        self.assertNotIn("planted_after and", verdict.reason)

    def test_a_window_recorded_backwards_is_refused_not_computed(self) -> None:
        backwards = sw.Crop(planted_after="first_frost", harvested_before="late_spring",
                            occupancy=sw.ANNUAL)
        self.assertEqual(sw.season_window(backwards, FULTON).answer, sw.UNKNOWN)

    def test_a_place_that_does_not_know_the_stage_answers_unknown(self) -> None:
        partial = sw.Place(label="somewhere", stages={"late_spring": 500})
        verdict = sw.season_window(TOMATO, partial)
        self.assertEqual(verdict.answer, sw.UNKNOWN)
        self.assertIn("first_frost", verdict.reason)


class OccupancyChangesWhichQuestionIsAsked(unittest.TestCase):
    def test_a_perennial_is_not_filtered_out_by_a_single_season_window(self) -> None:
        # Asparagus cites no annual window because it does not have one.
        asparagus = sw.Crop(label="asparagus_officinalis", occupancy=sw.PERENNIAL)
        verdict = sw.season_window(asparagus, FULTON, ("late_spring", "first_frost"))
        self.assertEqual(verdict.answer, sw.FITS)
        self.assertIn("across seasons", verdict.reason)

    def test_a_fungus_is_not_refused_for_want_of_a_frost_date(self) -> None:
        oyster = sw.Crop(label="pleurotus_ostreatus", occupancy=sw.SUBSTRATE,
                         gestation_days=30)
        verdict = sw.season_window(oyster, FULTON)
        self.assertEqual(verdict.answer, sw.FITS)
        self.assertIn("substrate", verdict.reason)

    def test_a_fungus_is_still_judged_on_how_long_it_takes(self) -> None:
        # Not exempt from arithmetic — exempt from FROST.
        oyster = sw.Crop(label="pleurotus_ostreatus", occupancy=sw.SUBSTRATE,
                         gestation_days=30)
        verdict = sw.season_window(oyster, FULTON, ("late_spring", "warm_season"))
        self.assertEqual(verdict.answer, sw.DOES_NOT_FIT)
        self.assertEqual(verdict.days, 14)

    def test_an_annual_is_the_only_kind_the_frost_pair_bounds(self) -> None:
        unstated = sw.Crop(label="x", planted_after="late_spring",
                           harvested_before="first_frost", gestation_days=170)
        self.assertEqual(sw.season_window(unstated, FULTON).answer, sw.DOES_NOT_FIT)
        perennial = sw.Crop(label="x", planted_after="late_spring",
                            harvested_before="first_frost", gestation_days=170,
                            occupancy=sw.PERENNIAL)
        self.assertEqual(sw.season_window(perennial, FULTON).answer, sw.FITS)


class TheFarmersWindowNarrowsTheAnswer(unittest.TestCase):
    def test_a_window_given_as_stages_is_resolved_against_the_place(self) -> None:
        verdict = sw.season_window(TOMATO, CUYAHOGA, ("warm_season", "early_fall"))
        self.assertEqual((verdict.earliest, verdict.latest), (488, 640))
        self.assertEqual(verdict.answer, sw.FITS)

    def test_a_window_given_as_magnitudes_is_taken_as_it_stands(self) -> None:
        verdict = sw.season_window(TOMATO, CUYAHOGA, (500, 600))
        self.assertEqual((verdict.earliest, verdict.latest), (500, 600))

    def test_a_window_that_misses_the_crops_season_does_not_fit(self) -> None:
        verdict = sw.season_window(TOMATO, CUYAHOGA, ("very_early_spring", "early_spring"))
        self.assertEqual(verdict.answer, sw.DOES_NOT_FIT)
        self.assertIn("does not overlap", verdict.reason)

    def test_a_window_that_crosses_the_new_year_is_refused_not_computed(self) -> None:
        # Its length would be negative, and a negative span makes every crop fit.
        verdict = sw.season_window(TOMATO, CUYAHOGA, ("late_fall", "very_early_spring"))
        self.assertEqual(verdict.answer, sw.UNKNOWN)
        self.assertIn("crosses the new year", verdict.reason)

    def test_a_window_naming_a_stage_the_place_has_no_date_for_says_so(self) -> None:
        verdict = sw.season_window(TOMATO, sw.Place(label="somewhere"),
                                   ("late_spring", "first_frost"))
        self.assertEqual(verdict.answer, sw.UNKNOWN)
        self.assertIn("late_spring", verdict.reason)

    def test_no_window_asked_means_everything_the_place_allows(self) -> None:
        self.assertEqual(sw.season_window(TOMATO, CUYAHOGA, None).days, 208)


if __name__ == "__main__":
    unittest.main()


class AnOverwinteringCropIsAskedWhetherItMayBeSown(unittest.TestCase):
    """The fourth kind, which the seeding measured and D7 did not name.

    Garlic goes in in October and comes out the next July. Its window crosses the new year,
    so recording it as an annual would make `harvested_before` earlier than `planted_after`
    and every county would answer `unknown`. What a farmer asks about garlic is whether they
    can SOW it in the window they have.
    """

    GARLIC = sw.Crop(label="allium_sativum", planted_after="early_fall",
                     gestation_days=270, occupancy=sw.OVERWINTERING)

    def test_it_is_not_refused_for_crossing_the_year(self) -> None:
        verdict = sw.season_window(self.GARLIC, FULTON)
        self.assertEqual(verdict.answer, sw.FITS)
        self.assertIn("harvested the following season", verdict.reason)

    def test_an_autumn_window_admits_it(self) -> None:
        verdict = sw.season_window(self.GARLIC, FULTON, ("early_fall", "first_hard_freeze"))
        self.assertEqual(verdict.answer, sw.FITS)
        self.assertIn("sown after early_fall", verdict.reason)

    def test_a_spring_window_does_not(self) -> None:
        verdict = sw.season_window(self.GARLIC, FULTON, ("early_spring", "late_spring"))
        self.assertEqual(verdict.answer, sw.DOES_NOT_FIT)
        self.assertIn("does not reach", verdict.reason)

    def test_recording_it_as_an_annual_would_have_hidden_it_everywhere(self) -> None:
        # The measurement behind the fourth kind: the same facts, called `annual`.
        as_annual = sw.Crop(label="allium_sativum", planted_after="early_fall",
                            harvested_before="late_spring", gestation_days=270,
                            occupancy=sw.ANNUAL)
        self.assertEqual(sw.season_window(as_annual, FULTON).answer, sw.UNKNOWN)

    def test_the_four_kinds_are_the_vocabulary(self) -> None:
        self.assertEqual(sw.OCCUPANCIES,
                         ("annual", "perennial", "substrate", "overwintering"))


class AWindowIsRecordedOnceAndInheritedDown(unittest.TestCase):
    """2,731 of the 4,119 live nodes are cultivars. The window is the species'."""

    PARENTS = {"1-1": "", "1-1-1": "1-1", "1-1-1-1": "1-1-1", "1-1-1-2": "1-1-1",
               "1-1-2": "1-1", "9-9": ""}

    def test_a_cultivar_answers_through_its_species(self) -> None:
        answers = sw.windows_by_node({"1-1-1": TOMATO}, self.PARENTS)
        crop, source = answers["1-1-1-1"]
        self.assertEqual(crop, TOMATO)
        self.assertEqual(source, "1-1-1")

    def test_a_node_with_its_own_record_keeps_it(self) -> None:
        early = sw.Crop(label="stupice", planted_after="late_spring",
                        harvested_before="first_frost", gestation_days=55,
                        occupancy=sw.ANNUAL)
        answers = sw.windows_by_node({"1-1-1": TOMATO, "1-1-1-2": early}, self.PARENTS)
        self.assertEqual(answers["1-1-1-2"], (early, "1-1-1-2"))
        self.assertEqual(answers["1-1-1-1"], (TOMATO, "1-1-1"))

    def test_a_branch_with_no_record_above_it_answers_nothing(self) -> None:
        answers = sw.windows_by_node({"1-1-1": TOMATO}, self.PARENTS)
        self.assertNotIn("1-1-2", answers)
        self.assertNotIn("9-9", answers)

    def test_the_source_is_what_tells_recorded_from_inherited(self) -> None:
        answers = sw.windows_by_node({"1-1": TOMATO}, self.PARENTS)
        self.assertEqual(answers["1-1"][1], "1-1")
        self.assertEqual(answers["1-1-1-1"][1], "1-1")

    def test_a_parent_map_that_cycles_does_not_hang(self) -> None:
        answers = sw.windows_by_node({"z": TOMATO}, {"a": "b", "b": "a"})
        self.assertNotIn("a", answers)
