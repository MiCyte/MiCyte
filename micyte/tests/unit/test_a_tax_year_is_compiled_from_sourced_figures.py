"""A year's figures are data with their sources, and a ledger is added up against them.

Two halves, both pure:

* :mod:`micyte.domains.tax.year` loads a year and refuses one whose figure names no source;
* :mod:`micyte.domains.tax.compile` adds a ledger up. The examples below were worked BY
  HAND from the 2026 forms' own lines (Schedule C, Schedule SE, the draft Form 8995, the
  rate schedules of Publication 505), and each test's comment is that working. A test that
  recomputed the answer with the module's own arithmetic would agree with any mistake in it.
"""

from __future__ import annotations

import copy
import json
import unittest
from fractions import Fraction
from pathlib import Path

from micyte.core.datum_ops import tax_ledger as tl
from micyte.domains.tax import compile as tc
from micyte.domains.tax import year as ty

YEAR = ty.load_year(2026)
_FILE = Path(ty.__file__).with_name("years") / "2026.json"


def _raw() -> dict:
    return json.loads(_FILE.read_text(encoding="utf-8"))


_n = iter(range(1, 10_000))


def entry(line: str, day: str, *, dollars: str = "", miles: int | None = None,
          profile: str = "shop") -> tl.TaxEntry:
    cents = None
    if dollars:
        whole, _, part = dollars.partition(".")
        cents = int(whole.replace(",", "")) * 100 + int((part + "00")[:2])
    return tl.TaxEntry(address=f"4-4-{next(_n)}", profile="1-2-9-1", line="1-2-8-1", day=day,
                       cents=cents, count=miles, profile_name=profile, line_name=line)


def cents(text: str) -> int:
    whole, _, part = text.replace(",", "").partition(".")
    return int(whole) * 100 + int((part + "00")[:2])


class AYearIsDataWithItsSources(unittest.TestCase):

    def test_the_packaged_year_loads_and_says_what_is_not_final(self) -> None:
        self.assertEqual(ty.years()[0], 2026)
        self.assertEqual(YEAR.standard_deduction("single"), 16100)
        self.assertEqual(YEAR.standard_deduction("married_joint"), 32200)
        # The business income deduction was read from a draft form, and the page says so.
        self.assertEqual(YEAR.provisional("standard_deduction", "qualified_business_income",
                                          "self_employment_tax"),
                         ("qualified_business_income",))

    def test_every_section_names_where_it_was_read(self) -> None:
        for key, section in YEAR.sections.items():
            with self.subTest(section=key):
                self.assertGreater(len(section.source), 20)
                self.assertIn(section.state, ty.STATES)

    def test_a_figure_with_no_source_does_not_load(self) -> None:
        for damage in ("", "   ", None):
            raw = _raw()
            raw["mileage"]["source"] = damage
            with self.subTest(source=damage), self.assertRaisesRegex(ty.YearRefused, "mileage"):
                ty.read_year(raw)
        raw = _raw()
        del raw["meals"]["source"]
        with self.assertRaisesRegex(ty.YearRefused, "meals: no source"):
            ty.read_year(raw)

    def test_a_new_section_is_a_figure_too(self) -> None:
        """The one added later is the one that arrives without its source."""
        raw = _raw()
        raw["home_office"] = {"dollars_a_square_foot": 5}
        with self.assertRaisesRegex(ty.YearRefused, "home_office: no source"):
            ty.read_year(raw)
        raw = _raw()
        raw["a_loose_number"] = 400
        with self.assertRaisesRegex(ty.YearRefused, "a_loose_number"):
            ty.read_year(raw)

    def test_a_state_nobody_defined_is_refused(self) -> None:
        raw = _raw()
        raw["meals"]["state"] = "probably"
        with self.assertRaisesRegex(ty.YearRefused, "meals: state"):
            ty.read_year(raw)

    def test_a_missing_section_or_a_broken_figure_refuses_at_load(self) -> None:
        raw = _raw()
        del raw["estimated_tax"]
        with self.assertRaisesRegex(ty.YearRefused, "estimated_tax"):
            ty.read_year(raw)
        raw = _raw()
        raw["mileage"]["business_cents_per_mile"][1]["from"] = "2026-07-03"
        with self.assertRaisesRegex(ty.YearRefused, "gap"):
            ty.read_year(raw)
        raw = _raw()
        raw["income_tax"]["schedules"]["single"][0][0] = 100
        with self.assertRaisesRegex(ty.YearRefused, "single"):
            ty.read_year(raw)
        raw = _raw()
        del raw["standard_deduction"]["amounts"]["head_of_household"]
        with self.assertRaises(ty.YearRefused):
            ty.read_year(raw)

    def test_a_trips_day_picks_its_rate(self) -> None:
        """2026 has two: 72.5 cents to 30 June and 76 cents from 1 July."""
        self.assertEqual(YEAR.mile_rate_on("2026-06-30").cents, Fraction(145, 2))
        self.assertEqual(YEAR.mile_rate_on("2026-07-01").cents, Fraction(76))
        self.assertIsNone(YEAR.mile_rate_on("2027-01-01"))
        self.assertIsNone(YEAR.mile_rate_on("not a day"))

    def test_the_rate_schedules_reproduce_the_bases_the_irs_prints(self) -> None:
        """Publication 505 prints, for each row, the tax on everything below it. Those
        printed bases are not in the year file, so this compares the file's thresholds
        and rates against numbers it does not hold."""
        printed = {
            "single": {12400: "1,240", 50400: "5,800", 105700: "17,966", 201775: "41,024",
                       256225: "58,448", 640600: "192,979.25"},
            "married_joint": {24800: "2,480", 100800: "11,600", 211400: "35,932",
                              403550: "82,048", 512450: "116,896", 768700: "206,583.50"},
            "married_separate": {256225: "58,448", 384350: "103,291.75"},
            "head_of_household": {17700: "1,770", 67450: "7,740", 105700: "16,155",
                                  201750: "39,207", 256200: "56,631", 640600: "191,171"},
        }
        for status, rows in printed.items():
            for over, base in rows.items():
                with self.subTest(status=status, over=over):
                    self.assertEqual(tc.tax_on(over * 100, YEAR.schedule(status))[0],
                                     cents(base))

    def test_a_ledger_line_lands_on_the_forms_own_line(self) -> None:
        """Read from the 2026 Schedule C: interest is line 16 now that 16b is vehicle
        loans, and meals have a line of their own."""
        self.assertEqual(YEAR.form_line("supplies"), "22")
        self.assertEqual(YEAR.form_line("meals"), "24b")
        self.assertEqual(YEAR.form_line("business_miles"), YEAR.form_line("car_and_truck"))
        self.assertEqual(YEAR.form_line("wages"), "")
        # Every business line of the ledger lands somewhere, and nothing else does.
        business = {line.name for line in tl.LINES
                    if line.group in (tl.EXPENSE, tl.MILES)} | set(tc._BUSINESS_INCOME)
        self.assertEqual(set(YEAR.section("schedule_c").data["lines"]), business)


class OneBusinessWorkedByHand(unittest.TestCase):
    """A sole proprietor, single, who drove in both halves of the year."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.entries = [
            entry("gross_receipts", "2026-02-01", dollars="60,000"),
            entry("returns_and_allowances", "2026-02-09", dollars="500"),
            entry("supplies", "2026-03-01", dollars="4,200"),
            entry("advertising", "2026-03-02", dollars="300"),
            entry("meals", "2026-03-03", dollars="400"),
            entry("software_and_services", "2026-03-04", dollars="600"),
            entry("insurance", "2026-03-05", dollars="1,200"),
            entry("business_miles", "2026-03-10", miles=1000),
            entry("business_miles", "2026-08-02", miles=1001),
            entry("estimated_payment", "2026-04-15", dollars="2,000"),
            entry("estimated_payment", "2026-06-10", dollars="2,000"),
            # Sent in January for the year before it: the fourth payment's own date.
            entry("estimated_payment", "2027-01-12", dollars="1,500"),
            # And one sent in January 2026, which was 2025's fourth and is not this year's.
            entry("estimated_payment", "2026-01-10", dollars="900"),
            # A sale dated the next year is the next year's.
            entry("gross_receipts", "2027-01-05", dollars="7,777"),
        ]
        cls.made = tc.compile_year(cls.entries, year=YEAR, status="single",
                                   profiles=("personal", "shop"))

    def at(self, key: str) -> int:
        return self.made.step(key).cents

    def test_the_books_to_their_net_profit(self) -> None:
        personal, shop = self.made.books
        self.assertEqual((personal.profile, personal.business, personal.lines), ("personal", False, ()))
        self.assertTrue(shop.business)
        # line 7: 60,000 - 500
        self.assertEqual(shop.gross_income.cents, cents("59,500"))
        # meals at half: 200.00
        self.assertEqual(shop.line("meals").cents, cents("200"))
        self.assertEqual(shop.line("meals").how, "50% of $400.00")
        # 1,000 miles at 72.5 cents = 725.00; 1,001 at 76 cents = 760.76
        miles = shop.line("business_miles")
        self.assertEqual(miles.cents, cents("1,485.76"))
        self.assertEqual(miles.how, "1,000 miles at 72.5 cents, 1,001 miles at 76 cents")
        self.assertEqual(miles.form, "Schedule C, line 9")
        # line 28: 4,200 + 300 + 200 + 600 + 1,200 + 1,485.76
        self.assertEqual(shop.total_expenses.cents, cents("7,985.76"))
        # line 31
        self.assertEqual(shop.net_profit.cents, cents("51,514.24"))
        self.assertEqual(shop.net_profit.form, "Schedule C, line 31")

    def test_every_sum_names_the_entries_it_was_made_of(self) -> None:
        shop = self.made.books[1]
        self.assertEqual(shop.line("supplies").entries, (self.entries[2].address,))
        self.assertEqual(shop.line("business_miles").entries,
                         (self.entries[7].address, self.entries[8].address))
        self.assertEqual(self.made.step("estimated").entries,
                         tuple(e.address for e in self.entries[9:12]))

    def test_self_employment_tax_and_its_half(self) -> None:
        # Schedule SE 4a: 51,514.24 x 0.9235 = 47,573.40064
        self.assertEqual(self.at("se_net_earnings"), cents("47,573.40"))
        # line 10: x 0.124 = 5,899.1016; line 11: x 0.029 = 1,379.6286; line 12: their sum
        self.assertEqual(self.at("se_tax"), cents("7,278.73"))
        # line 13: half of 7,278.73 = 3,639.365, a half cent, rounded up
        self.assertEqual(self.at("se_deduction"), cents("3,639.37"))
        self.assertEqual(self.made.step("se_deduction").form, "Schedule 1, line 15")

    def test_the_return(self) -> None:
        self.assertEqual(self.at("total_income"), cents("51,514.24"))
        self.assertEqual(self.at("adjusted_gross_income"), cents("47,874.87"))
        self.assertEqual(self.at("standard_deduction"), cents("16,100"))
        # Form 8995: 20% of (51,514.24 - 3,639.37 = 47,874.87) is 9,574.97; 20% of
        # (47,874.87 - 16,100 = 31,774.87) is 6,354.97; the smaller.
        self.assertEqual(self.at("qbi_deduction"), cents("6,354.97"))
        self.assertEqual(self.at("taxable_income"), cents("25,419.90"))
        # Schedule X: 1,240 + 12% of (25,419.90 - 12,400 = 13,019.90) = 1,240 + 1,562.388
        self.assertEqual(self.at("income_tax"), cents("2,802.39"))
        self.assertEqual(self.made.step("income_tax").how,
                         "$1240.00 plus 12% of what is over $12400")
        self.assertEqual(self.at("total_tax"), cents("10,081.12"))
        # 2,000 + 2,000 + 1,500; the January 2026 payment was the year before's
        self.assertEqual(self.at("estimated"), cents("5,500"))
        self.assertEqual(self.made.step("balance").says, "Still to pay")
        self.assertEqual(self.at("balance"), cents("4,581.12"))
        self.assertIsNone(self.made.step("additional_medicare_tax"))
        self.assertIsNone(self.made.step("wages"))

    def test_what_should_have_been_paid_by_each_date(self) -> None:
        # 90% of 10,081.12 = 9,073.008 -> 9,073.01; a quarter of it by each date
        self.assertEqual(
            [(q.due, q.to_have_paid, q.paid, q.short) for q in self.made.quarters],
            [("2026-04-15", cents("2,268.25"), cents("2,000"), cents("268.25")),
             ("2026-06-15", cents("4,536.51"), cents("4,000"), cents("536.51")),
             ("2026-09-15", cents("6,804.76"), cents("4,000"), cents("2,804.76")),
             ("2027-01-15", cents("9,073.01"), cents("5,500"), cents("3,573.01"))])

    def test_a_draft_figure_is_marked_where_it_is_used_and_nowhere_else(self) -> None:
        self.assertEqual(self.made.step("qbi_deduction").provisional,
                         ("qualified_business_income",))
        self.assertEqual(self.made.step("income_tax").provisional, ("income_tax",))
        self.assertEqual(self.made.step("se_tax").provisional, ())
        self.assertEqual(self.made.books[1].line("business_miles").provisional, ())


class OtherCasesWorkedByHand(unittest.TestCase):

    def test_a_job_and_a_sideline_too_small_for_self_employment_tax(self) -> None:
        made = tc.compile_year([
            entry("wages", "2026-12-31", dollars="40,000", profile="personal"),
            entry("tax_withheld", "2026-12-31", dollars="4,000", profile="personal"),
            entry("interest", "2026-12-31", dollars="120", profile="personal"),
            entry("gross_receipts", "2026-05-01", dollars="900"),
            entry("supplies", "2026-05-02", dollars="500"),
        ], year=YEAR, status="single")
        at = lambda key: made.step(key).cents  # noqa: E731
        # 400 x 0.9235 = 369.40, under 400: Schedule SE stops at line 4c
        self.assertEqual(at("se_net_earnings"), cents("369.40"))
        self.assertEqual(at("se_tax"), 0)
        self.assertIn("under $400", made.step("se_tax").how)
        self.assertEqual(at("total_income"), cents("40,520"))
        # 20% of 400 = 80, and 400 of business income is under the 1,000 the minimum asks
        self.assertEqual(at("qbi_deduction"), cents("80"))
        self.assertEqual(at("taxable_income"), cents("24,340"))
        # 1,240 + 12% of 11,940 = 1,240 + 1,432.80
        self.assertEqual(at("income_tax"), cents("2,672.80"))
        self.assertEqual(made.step("balance").says, "Paid more than the tax by")
        self.assertEqual(at("balance"), cents("1,327.20"))
        self.assertEqual([b.profile for b in made.books], ["personal", "shop"])

    def test_the_least_the_business_income_deduction_can_be(self) -> None:
        made = tc.compile_year([
            entry("other_income", "2026-06-01", dollars="30,000", profile="personal"),
            entry("gross_receipts", "2026-06-01", dollars="1,500"),
        ], year=YEAR, status="single")
        at = lambda key: made.step(key).cents  # noqa: E731
        # 1,500 x 0.9235 = 1,385.25; x 0.124 = 171.771; x 0.029 = 40.17225
        self.assertEqual(at("se_tax"), cents("211.94"))
        self.assertEqual(at("se_deduction"), cents("105.97"))
        # 20% of (1,500 - 105.97 = 1,394.03) = 278.81: under the 400 the draft form's
        # line 16 gives a business that made at least 1,000
        self.assertEqual(at("qbi_deduction"), cents("400"))
        self.assertIn("the least it can be, $400", made.step("qbi_deduction").how)
        # 31,500 - 105.97 - 16,100 - 400
        self.assertEqual(at("taxable_income"), cents("14,894.03"))
        # 1,240 + 12% of 2,494.03 = 1,240 + 299.2836
        self.assertEqual(at("income_tax"), cents("1,539.28"))
        self.assertEqual(at("total_tax"), cents("1,751.22"))

    def test_high_wages_use_up_the_social_security_limit(self) -> None:
        made = tc.compile_year([
            entry("wages", "2026-12-31", dollars="150,000", profile="personal"),
            entry("gross_receipts", "2026-06-01", dollars="100,000"),
        ], year=YEAR, status="single")
        at = lambda key: made.step(key).cents  # noqa: E731
        self.assertEqual(at("se_net_earnings"), cents("92,350"))
        # Schedule SE line 9: 184,500 - 150,000 = 34,500; x 0.124 = 4,278.00
        # line 11: 92,350 x 0.029 = 2,678.15
        self.assertEqual(at("se_tax"), cents("6,956.15"))
        self.assertIn("stops at $184500", made.step("se_tax").how)
        self.assertEqual(at("se_deduction"), cents("3,478.08"))
        # 250,000 - 3,478.08 - 16,100 = 230,421.92: over 201,750, so the deduction is
        # not guessed at
        self.assertEqual(at("qbi_deduction"), 0)
        self.assertIn("not figured", made.step("qbi_deduction").how)
        self.assertIn("Form 8995-A", made.step("qbi_deduction").how)
        self.assertTrue(any("may be too high" in note for note in made.notes))
        # Schedule X: 41,024 + 32% of (230,421.92 - 201,775 = 28,646.92) = +9,167.0144
        self.assertEqual(at("income_tax"), cents("50,191.01"))
        # 0.9% of (150,000 + 92,350 - 200,000 = 42,350)
        self.assertEqual(at("additional_medicare_tax"), cents("381.15"))
        self.assertEqual(at("total_tax"), cents("57,528.31"))

    def test_two_businesses_are_one_self_employment_tax_and_a_loss_counts(self) -> None:
        made = tc.compile_year([
            entry("gross_receipts", "2026-06-01", dollars="30,000", profile="trade"),
            entry("gross_receipts", "2026-06-01", dollars="2,000", profile="hosting"),
            entry("software_and_services", "2026-06-02", dollars="5,000", profile="hosting"),
        ], year=YEAR, status="married_joint")
        at = lambda key: made.step(key).cents  # noqa: E731
        self.assertEqual([b.net_profit.cents for b in made.books],
                         [cents("30,000"), -cents("3,000")])
        self.assertEqual(at("business_profit"), cents("27,000"))
        self.assertEqual(made.step("business_profit").how,
                         "trade: $30000.00 plus hosting: -$3000.00")
        # 27,000 x 0.9235 = 24,934.50; x 0.124 = 3,091.878; x 0.029 = 723.1005
        self.assertEqual(at("se_tax"), cents("3,814.98"))
        # 27,000 - 1,907.49 = 25,092.51, under the 32,200 a joint return deducts
        self.assertEqual(at("taxable_income"), 0)
        # nothing is left to deduct from, so the minimum has nothing to stand on
        self.assertEqual(at("qbi_deduction"), 0)
        self.assertEqual(at("income_tax"), 0)
        self.assertEqual(at("total_tax"), cents("3,814.98"))
        self.assertTrue(any("one person's" in note for note in made.notes))

    def test_miles_and_actual_car_costs_together_are_called_out(self) -> None:
        made = tc.compile_year([
            entry("business_miles", "2026-02-01", miles=3),
            entry("car_and_truck", "2026-02-02", dollars="50"),
        ], year=YEAR, status="single")
        shop = made.books[0]
        # 3 miles at 72.5 cents = 217.5 cents, rounded once: 2.18
        self.assertEqual(shop.line("business_miles").cents, 218)
        self.assertEqual(shop.line("business_miles").how, "3 miles at 72.5 cents")
        self.assertTrue(any("one or the other" in note for note in shop.notes))

    def test_many_short_trips_are_rounded_once(self) -> None:
        made = tc.compile_year(
            [entry("business_miles", "2026-02-01", miles=3) for _ in range(4)],
            year=YEAR, status="single")
        # 12 miles at 72.5 cents is 8.70, not four times 2.18
        self.assertEqual(made.books[0].line("business_miles").cents, 870)

    def test_an_entry_nobody_can_add_stops_the_return_and_says_so(self) -> None:
        made = tc.compile_year([
            entry("gross_receipts", "2026-06-01", dollars="1,000"),
            entry("barter", "2026-06-02", dollars="50"),
        ], year=YEAR, status="single")
        self.assertEqual(made.steps, ())
        self.assertEqual(made.quarters, ())
        self.assertIn("1 entry of this year cannot be added", made.blocked)
        self.assertEqual(len(made.unadded), 1)
        # What could be added is still shown.
        self.assertEqual(made.books[0].gross_income.cents, cents("1,000"))

    def test_a_status_the_year_does_not_know_is_refused(self) -> None:
        with self.assertRaises(KeyError):
            tc.compile_year([], year=YEAR, status="widowed")

    def test_an_empty_year_is_all_zeros_and_owes_nothing(self) -> None:
        made = tc.compile_year([], year=YEAR, status="single", profiles=("personal", "fnd"))
        self.assertEqual([b.profile for b in made.books], ["personal", "fnd"])
        self.assertEqual(made.step("total_tax").cents, 0)
        self.assertEqual(made.step("balance").cents, 0)
        self.assertEqual([q.short for q in made.quarters], [0, 0, 0, 0])

    def test_the_year_file_is_not_changed_by_being_read(self) -> None:
        raw = _raw()
        before = copy.deepcopy(raw)
        ty.read_year(raw)
        self.assertEqual(raw, before)


if __name__ == "__main__":
    unittest.main()
