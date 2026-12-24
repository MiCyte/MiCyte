"""A tax ledger's arithmetic: sums by line, and a line nobody can add is unknown.

The reader (:mod:`micyte.core.datum_ops.tax_ledger`) is pure, so what a year adds up to
is pinned here without a store:

* money adds in whole cents and miles in miles, per line, for one profile or for all;
* a line the table does not hold, and money where a count belongs, are ``None`` and never
  zero: an unknown is not a nothing;
* every line says its group, its measure and what a person calls it, once.
"""

from __future__ import annotations

import unittest

from micyte.core.datum_ops import tax_ledger as tl


class TheTotalsAreSums(unittest.TestCase):
    """The reader is pure, so the arithmetic is pinned without a store."""

    def _entry(self, line: str, *, cents=None, count=None, profile="personal"):
        return tl.TaxEntry(address="4-4-1", profile="1-2-9-1", line="1-2-8-1", cents=cents,
                           count=count, profile_name=profile, line_name=line)

    def test_money_adds_in_cents_and_miles_in_miles(self) -> None:
        ledger = tl.TaxLedger(entries=(
            self._entry("supplies", cents=1250), self._entry("supplies", cents=4999),
            self._entry("business_miles", count=12), self._entry("business_miles", count=30),
            self._entry("gross_receipts", cents=100000, profile="business")))
        self.assertEqual(ledger.totals(), {"supplies": 6249, "business_miles": 42,
                                           "gross_receipts": 100000})
        self.assertEqual(ledger.totals("business"), {"gross_receipts": 100000})

    def test_a_line_nobody_can_add_is_unknown_not_zero(self) -> None:
        ledger = tl.TaxLedger(entries=(
            self._entry("supplies", cents=500), self._entry("barter", cents=700),
            self._entry("business_miles", cents=900)))
        totals = ledger.totals()
        self.assertEqual(totals["supplies"], 500)
        self.assertIsNone(totals["barter"], "a line the table does not hold")
        self.assertIsNone(totals["business_miles"], "money where a count belongs")

    def test_every_line_has_a_group_a_measure_and_words(self) -> None:
        self.assertEqual(len(tl.LINE), len(tl.LINES), "no line is named twice")
        for line in tl.LINES:
            with self.subTest(line=line.name):
                self.assertIn(line.group, tl.GROUPS)
                self.assertIn(line.measure, (tl.MONEY, tl.COUNT))
                self.assertTrue(line.says and line.says[0].isupper())
                self.assertEqual(line.measure == tl.COUNT, line.group == tl.MILES)
        self.assertEqual(set(tl.GROUP_LABELS), set(tl.GROUPS))


if __name__ == "__main__":
    unittest.main()
