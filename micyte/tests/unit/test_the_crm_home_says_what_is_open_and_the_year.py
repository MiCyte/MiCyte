"""The CRM's Home: what is still open, and the year so far (`micyte/tools/_crm_home.py`).

The operator, 2026-11-30: *"Jobs Open (... incase a job is created with no set date, job
profiles can keep 'open' true false Boolean fields incase the job is set but a customer never
responds)"* and *"analytics for jobs. Year net income, average price per job type and number
of jobs, doors knocked"*. Pure functions over `_crm_jobs`' one job shape, so these tests build
that shape by hand and need no store.
"""

from __future__ import annotations

import unittest

from micyte.tools._crm_home import (
    NO_DATE,
    WAITING,
    first_day,
    open_jobs,
    price_cents,
    year_summary,
)


def job(title, *days, open_=False, price=None, services=(), who="Rowan Hale"):
    return {
        "title": title, "who": who, "where": "Maple Street", "note": "",
        "events": [{"day": d} for d in days], "open": open_, "price_cents": price,
        "services": [dict(s) for s in services],
        "kinds": [s["kind"] for s in services],
        "document": "", "datum_address": "", "source": "document",
    }


def service(kind, price=None):
    return {"kind": kind, "price_cents": price}


class WhatIsStillOpenTests(unittest.TestCase):
    def test_a_job_waiting_on_the_customer_is_open_though_it_has_a_day(self) -> None:
        listed = open_jobs([job("Gutters", "2026-12-04", open_=True)])
        self.assertEqual([(j["title"], j["reason"]) for j in listed], [("Gutters", WAITING)])
        self.assertEqual(listed[0]["day"], "2026-12-04")

    def test_a_job_with_no_date_is_open_and_a_booked_answered_one_is_not(self) -> None:
        listed = open_jobs([job("Windows"), job("Lawn", "2026-12-01")])
        self.assertEqual([(j["title"], j["reason"]) for j in listed], [("Windows", NO_DATE)])
        self.assertEqual(listed[0]["reason_label"], "No date yet")

    def test_waiting_comes_first_and_a_job_both_waiting_and_undated_is_listed_once(self) -> None:
        listed = open_jobs([job("Attic"), job("Basement", open_=True), job("Zinc roof", "2026-12-09", open_=True)])
        self.assertEqual([j["title"] for j in listed], ["Basement", "Zinc roof", "Attic"])
        self.assertEqual([j["reason"] for j in listed], [WAITING, WAITING, NO_DATE])


class WhatAJobIsWorthTests(unittest.TestCase):
    def test_its_own_price_wins_and_its_services_sum_otherwise(self) -> None:
        self.assertEqual(price_cents(job("a", price=9000, services=[service("Lawn", 100)])), 9000)
        self.assertEqual(price_cents(job("b", services=[service("Lawn", 2500), service("Edge", 1500)])), 4000)

    def test_an_unpriced_job_is_none_not_free(self) -> None:
        self.assertIsNone(price_cents(job("c", services=[service("Lawn")])))

    def test_the_first_day_is_the_earliest_of_its_days(self) -> None:
        self.assertEqual(first_day(job("d", "2026-12-09", "2026-12-02")), "2026-12-02")
        self.assertEqual(first_day(job("e")), "")


class TheYearSoFarTests(unittest.TestCase):
    def setUp(self) -> None:
        self.jobs = [
            job("Spring lawn", "2026-04-02", price=12000, services=[service("Lawn")]),
            job("Summer lawn", "2026-07-10", price=8000, services=[service("Lawn")]),
            job("Gutters", "2026-10-01", services=[service("Gutters")]),
            job("Last year", "2025-11-01", price=99900, services=[service("Lawn")]),
            job("Someday"),
        ]

    def test_the_year_counts_its_own_jobs_and_says_what_it_left_out(self) -> None:
        y = year_summary(self.jobs, year=2026)
        self.assertEqual((y["jobs"], y["priced_jobs"], y["undated_jobs"]), (3, 2, 1))
        self.assertEqual(y["income_cents"], 20000)
        # Over the PRICED jobs: $200 over 2, never $200 over 3.
        self.assertEqual(y["average_cents"], 10000)

    def test_income_is_never_called_profit(self) -> None:
        self.assertIs(year_summary(self.jobs, year=2026)["expenses_recorded"], False)

    def test_per_type_counts_and_averages(self) -> None:
        by = {t["kind"]: t for t in year_summary(self.jobs, year=2026)["by_type"]}
        self.assertEqual((by["Lawn"]["jobs"], by["Lawn"]["average_cents"]), (2, 10000))
        self.assertEqual((by["Gutters"]["jobs"], by["Gutters"]["priced_jobs"]), (1, 0))
        self.assertIsNone(by["Gutters"]["average_cents"])

    def test_one_price_for_several_types_adds_to_no_types_average(self) -> None:
        both = job("Both", "2026-05-05", price=30000, services=[service("Lawn"), service("Edge")])
        by = {t["kind"]: t for t in year_summary([both], year=2026)["by_type"]}
        self.assertEqual((by["Lawn"]["jobs"], by["Lawn"]["priced_jobs"]), (1, 0))
        self.assertEqual((by["Edge"]["jobs"], by["Edge"]["priced_jobs"]), (1, 0))

    def test_a_services_own_price_is_its_types(self) -> None:
        mixed = job("Mixed", "2026-05-05", services=[service("Lawn", 4000), service("Edge", 1000)])
        by = {t["kind"]: t for t in year_summary([mixed], year=2026)["by_type"]}
        self.assertEqual((by["Lawn"]["average_cents"], by["Edge"]["average_cents"]), (4000, 1000))

    def test_doors_knocked_is_passed_through_and_none_says_there_is_no_log(self) -> None:
        self.assertEqual(year_summary([], year=2026, knocks=41)["doors_knocked"], 41)
        self.assertIsNone(year_summary([], year=2026)["doors_knocked"])


if __name__ == "__main__":
    unittest.main()
