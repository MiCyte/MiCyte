"""An email address is checked one way, at every door (review DRT-26).

Five validators disagreed at the edges: the portal's routes, the grantee schema and the CSV
intake each had a regex, and the trade profile a rule of its own. They now share
`contact_fields.EMAIL_SHAPE`, and `checked_email` is the one check that says why.
"""

from __future__ import annotations

import unittest

from micyte.core.contact_fields import EMAIL_SHAPE, checked_email


class OneRulePerContactField(unittest.TestCase):
    def test_an_address_is_a_name_an_at_and_a_dotted_domain(self) -> None:
        for good in ("a@b.co", "first.last+tag@example.org", " pad@example.org "):
            with self.subTest(good=good):
                self.assertEqual(checked_email(good), (good.strip(), ""))
        for bad in ("a@b", "@b.co", "a@@b.co", "a b@c.co", "a@b .co", "plain"):
            with self.subTest(bad=bad):
                clean, why = checked_email(bad)
                self.assertEqual(clean, "")
                self.assertIn("not an email address", why)

    def test_nothing_given_is_none_given_and_a_length_is_refused_by_name(self) -> None:
        self.assertEqual(checked_email(""), ("", ""))
        self.assertEqual(checked_email(None), ("", ""))
        self.assertIn("at most 10", checked_email("abcdef@example.org", max_chars=10)[1])

    def test_the_csv_intake_reads_the_same_shape(self) -> None:
        from micyte.core.datum_templates import csv_intake

        self.assertIs(csv_intake._VALID_EMAIL_RE, EMAIL_SHAPE)


if __name__ == "__main__":
    unittest.main()
