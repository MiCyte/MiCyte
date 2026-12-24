"""An instance's public address and an open channel's are minted from the title and looked up.

Operator, 2026-11-17: `micyte.com/<TITLE>-<MSN_id>` for an instance and
`micyte.com/<TITLE>-<MSN_id>/open-<CHANNEL_TITLE>` for a channel, "even from a regular
browser". An msn is digit groups and a title may end in digits, so an address is never split:
these tests hold that a path finds its entry by the address the entry mints, that a stale
spelling finds it by the msn it ends in (the longer msn when one is a suffix of another), and
that nothing else is found. The addresses here are made up.
"""

from __future__ import annotations

import unittest

from micyte.domains.registry.public_address import (
    SLUG_MOST,
    address_for,
    channel_address_for,
    resolve,
    slug,
)

LONG = "9-9-9-4-2-1"
SHORT = "9-4-2-1"     # LONG ends in it
OTHER = "9-9-9-4-2-2"
ENTRIES = [(LONG, "Studio 54"), (SHORT, "Hollow Creek Orchard"), (OTHER, "Café Été")]


class ASlugIsTheTitleSpelledForAnAddress(unittest.TestCase):
    def test_the_rule(self) -> None:
        for title, expected in (("Fruitful Network Development", "fruitful-network-development"),
                                ("Studio 54", "studio-54"), ("Café Été!", "cafe-ete"),
                                ("  A  &  B  ", "a-b"), ("AgNet", "agnet"), ("", "instance"),
                                ("———", "instance"), ("O'Neil's Farm", "o-neil-s-farm")):
            with self.subTest(title=title):
                self.assertEqual(slug(title), expected)

    def test_a_long_title_is_cut_at_a_dash(self) -> None:
        cut = slug("word " * 30)
        self.assertLessEqual(len(cut), SLUG_MOST)
        self.assertFalse(cut.endswith("-"))
        self.assertTrue(all(part == "word" for part in cut.split("-")))

    def test_the_addresses(self) -> None:
        self.assertEqual(address_for("Studio 54", LONG), f"studio-54-{LONG}")
        self.assertEqual(channel_address_for("Studio 54", LONG, "AgNet"),
                         f"studio-54-{LONG}/open-agnet")


class APathIsLookedUp(unittest.TestCase):
    def test_a_current_address_finds_its_entry(self) -> None:
        found = resolve(f"studio-54-{LONG}", ENTRIES)
        self.assertEqual((found.msn, found.current, found.channel_slug), (LONG, True, ""))
        # Slashes either side, as a route hands it over.
        self.assertEqual(resolve(f"/cafe-ete-{OTHER}/", ENTRIES).msn, OTHER)

    def test_a_title_ending_in_digits_is_not_split(self) -> None:
        # "studio-54-3-2-..." would split as title "studio" and msn "54-3-2-...": no such msn.
        self.assertEqual(resolve(f"studio-54-{LONG}", ENTRIES).title, "Studio 54")

    def test_a_channel_part(self) -> None:
        found = resolve(f"studio-54-{LONG}/open-agnet", ENTRIES)
        self.assertEqual((found.msn, found.channel_slug, found.canonical),
                         (LONG, "agnet", f"studio-54-{LONG}/open-agnet"))

    def test_a_stale_spelling_is_found_by_its_msn_and_given_the_current_one(self) -> None:
        found = resolve(f"studio-fifty-four-{LONG}/open-agnet", ENTRIES)
        self.assertEqual((found.msn, found.current), (LONG, False))
        self.assertEqual(found.canonical, f"studio-54-{LONG}/open-agnet")
        # The msn alone is that msn, not the shorter one it ends in.
        self.assertEqual(resolve(LONG, ENTRIES).msn, LONG)

    def test_where_one_msn_ends_another_the_longer_is_meant(self) -> None:
        self.assertEqual(resolve(f"anything-{LONG}", ENTRIES).msn, LONG)
        self.assertEqual(resolve(f"anything-{SHORT}", ENTRIES).msn, SHORT)
        self.assertEqual(resolve(f"hollow-creek-orchard-{SHORT}", ENTRIES).current, True)

    def test_nothing_else_is_found(self) -> None:
        for path in ("", "/", "network", f"studio-54-{LONG}/agnet", f"studio-54-{LONG}/open-",
                     f"studio-54-{LONG}/open-Ag Net", f"studio-54-{LONG}/open-agnet/more",
                     "studio-54-9-9-9-4-2-9", f"../studio-54-{LONG}x", "-" + LONG + "x",
                     f"Studio 54-{LONG}"):
            with self.subTest(path=path):
                self.assertIsNone(resolve(path, ENTRIES))


if __name__ == "__main__":
    unittest.main()
