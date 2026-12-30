"""A photograph somebody else took is kept with what it is owed, and shown only with it
(micyte/domains/taxonomy/credits.py; the Almanac dataset's ``credit`` and crossing keys).

What these hold:

* which licences a photograph may be kept under, by the short name its source states: the
  public domain, attribution, attribution with share-alike, and nothing else;
* a credit's row reads back as the credit; a row with no licence link still reads; a row
  naming no slot says nothing;
* a credit is complete only with a maker, a licence and a source link, and the dataset puts
  a credit on a profile only when it is;
* the crossing keys reach exactly the rows the marks reach, written the way a group is.
"""

from __future__ import annotations

import unittest

from micyte.core.datum_ops.datum_resolve import decode_label
from micyte.core.datum_ops.labels import encode_label_bits
from micyte.domains.taxonomy import credits as cr
from micyte.tools import taxonomy_browser as tb

MARKERS = {"lcl_id": "rf.3-1-5", "title": "rf.3-1-2", "nominal": "rf.3-1-7", "txa_id": "rf.3-1-1"}


def _nominal(text: str) -> str:
    return encode_label_bits(text, bits=cr.LICENCE_CHARS * 8)


def _row(credit: cr.Credit, address: str = "4-5-1") -> list:
    return [[address, *cr.credit_head(credit, markers=MARKERS, encode_title=encode_label_bits,
                                      encode_nominal=_nominal)], [f"{credit.slot}.credit"]]


def _read(rows: list) -> dict[str, cr.Credit]:
    return cr.read_credits(rows, markers=MARKERS, decode_title=decode_label,
                           decode_nominal=decode_label)


WHOLE = cr.Credit(slot="1-1-4-1-40", by="Jane Example", licence="CC BY-SA 4.0",
                  source="https://commons.wikimedia.org/?curid=123456",
                  licence_url="https://creativecommons.org/licenses/by-sa/4.0")


class WhichLicencesAreKept(unittest.TestCase):
    def test_the_ones_a_page_can_meet(self) -> None:
        for name in ("CC BY-SA 4.0", "CC BY 2.0", "CC BY-SA 3.0", "CC BY-SA 2.5", "CC0",
                     "CC0 1.0", "Public domain", "CC BY-SA 3.0 DE", "CC BY 2.5 AU",
                     "CC BY-SA 3.0 IGO", "PDM 1.0", "  CC  BY-SA   4.0 "):
            with self.subTest(name=name):
                self.assertTrue(cr.reusable(name))

    def test_everything_else_is_refused(self) -> None:
        for name in ("", None, "CC BY-NC 4.0", "CC BY-ND 2.0", "CC BY-NC-SA 3.0",
                     "CC BY-NC-ND 4.0", "GFDL", "GFDL 1.2", "FAL", "Copyrighted free use",
                     "All rights reserved", "Attribution", "Fair use", "CC BY-SA", "CC BY 9",
                     "cc by-sa 4.0 or later", "CC BY-SA 4.0; GFDL"):
            with self.subTest(name=name):
                self.assertFalse(cr.reusable(name))


class ACreditsRow(unittest.TestCase):
    def test_reads_back_as_the_credit(self) -> None:
        self.assertEqual(_read([_row(WHOLE)]), {WHOLE.slot: WHOLE})

    def test_with_no_licence_link_still_reads(self) -> None:
        bare = cr.Credit(slot="1-1-4-1-41", by="A. N. Other", licence="Public domain",
                         source="https://commons.wikimedia.org/?curid=7")
        self.assertEqual(_read([_row(bare)]), {bare.slot: bare})
        self.assertTrue(bare.complete())

    def test_the_first_row_for_a_slot_wins_and_a_row_with_no_slot_says_nothing(self) -> None:
        later = cr.Credit(slot=WHOLE.slot, by="Somebody Else", licence="CC BY 2.0",
                          source="https://example.org/x")
        noslot = [["4-2-9", MARKERS["title"], encode_label_bits("Nobody")], ["x"]]
        self.assertEqual(_read([noslot, _row(WHOLE), _row(later, "4-4-2")]), {WHOLE.slot: WHOLE})

    def test_a_link_is_told_from_a_name_by_how_it_begins(self) -> None:
        # the maker's cell written AFTER the source: the maker is still the name
        head = ["4-4-1", MARKERS["lcl_id"], "9", MARKERS["title"],
                encode_label_bits("https://example.org/source"), MARKERS["nominal"],
                _nominal("CC BY 4.0"), MARKERS["title"], encode_label_bits("Jane Example")]
        got = _read([[head, ["9.credit"]]])["9"]
        self.assertEqual((got.by, got.source), ("Jane Example", "https://example.org/source"))


class WhatMayBeWrittenAndWhatIsShown(unittest.TestCase):
    def test_a_whole_credit_has_no_problem_and_is_complete(self) -> None:
        self.assertEqual(WHOLE.problems(), [])
        self.assertTrue(WHOLE.complete())

    def test_each_missing_part_is_named_and_leaves_it_incomplete(self) -> None:
        from dataclasses import replace

        for words, broken in (
                ("names no maker", replace(WHOLE, by="")),
                ("does not let the photograph be reused", replace(WHOLE, licence="CC BY-NC 4.0")),
                ("does not let the photograph be reused", replace(WHOLE, licence="")),
                ("gives no link", replace(WHOLE, source="commons.wikimedia.org/x")),
                ("gives no link", replace(WHOLE, source="http://commons.wikimedia.org/x")),
                ("names no photograph", replace(WHOLE, slot="")),
                ("does not fit its cell", replace(WHOLE, by="x" * 65)),
                ("does not fit its cell", replace(WHOLE, by="Zoë")),
                ("licence link is not a link", replace(WHOLE, licence_url="by-sa/4.0"))):
            with self.subTest(words=words, broken=broken):
                self.assertIn(words, " ".join(broken.problems()))
        self.assertFalse(replace(WHOLE, by="").complete())
        self.assertFalse(replace(WHOLE, licence="").complete())
        self.assertFalse(replace(WHOLE, source="").complete())

    def test_a_name_is_written_plain_and_never_longer_than_its_cell(self) -> None:
        self.assertEqual(cr.plain("  Zoë   Müller\n"), "Zoe Muller")
        self.assertEqual(cr.plain("名前 Tanaka"), "Tanaka")
        self.assertEqual(len(cr.plain("x" * 200)), cr.TEXT_CHARS)
        self.assertEqual(cr.plain("CC BY-SA 4.0 International", cr.LICENCE_CHARS), "CC BY-SA 4.0 Inte")

    def test_a_letter_with_a_plain_spelling_is_spelled_and_not_dropped(self) -> None:
        """A letter that is not a plain letter with a mark does not come apart into one,
        and dropping it mis-states the name: ``Jrgen`` is nobody."""
        for written, plain in (("J\u00f8rgen S\u00f8rensen", "Jorgen Sorensen"),
                               ("\u0141ukasz Wo\u017aniak", "Lukasz Wozniak"),
                               ("Wei\u00df", "Weiss"), ("\u00c6gir", "AEgir"), ("C\u0153ur", "Coeur"),
                               ("\u0110or\u0111e", "Dorde"), ("\u00de\u00f3r", "Thor"),
                               ("Y\u0131ld\u0131z", "Yildiz"),
                               ("O\u2019Brien \u2013 \u201cthe\u201d one", "O'Brien - \"the\" one")):
            with self.subTest(written=written):
                self.assertEqual(cr.plain(written), plain)
        # and what plain() writes is what a cell holds: such a credit is not refused
        from dataclasses import replace

        self.assertEqual(replace(WHOLE, by=cr.plain("J\u00f8rgen S\u00f8rensen")).problems(), [])


class TheDatasetCarriesTheCrossing(unittest.TestCase):
    def setUp(self) -> None:
        def row(node: str, parent: str, rank: str) -> dict:
            return {"id": node, "p": parent, "d": node.count("-"), "name": node, "rank": rank,
                    "rs": "inferred", "c": 0}

        self.rows = [row("1", "", "kingdom"), row("1-1", "1", "family"), row("1-1-1", "1-1", "genus"),
                     row("1-1-1-1", "1-1-1", "species"), row("1-1-1-2", "1-1-1", "species"),
                     row("1-1-1-2-1", "1-1-1-2", "breed"), row("1-1-2", "1-1", "species"),
                     row("1-1-3", "1-1", "genus"), row("1-1-3-1", "1-1-3", "species")]
        self.titles = {"1": "animalia", "1-1": "canidae", "1-1-1": "canis",
                       "1-1-1-1": "canis_lupus", "1-1-1-2": "canis_familiaris",
                       "1-1-1-2-1": "akita", "1-1-2": "nyctereutes_procyonoides",
                       "1-1-3": "vulpes", "1-1-3-1": "vulpes_vulpes"}

    def _crossed(self, marks: dict) -> dict[str, dict]:
        self.attached = tb._crossing(self.rows, self.titles, marks)
        return {row["id"]: row for row in self.rows}

    def test_the_marked_group_and_everything_beneath_it_and_nothing_else(self) -> None:
        rows = self._crossed({"1-1-1": frozenset({"crossbreeding_group"})})
        self.assertEqual(rows["1-1-1"].get("x"), 1)
        self.assertNotIn("xr", rows["1-1-1"])
        for node in ("1-1-1-1", "1-1-1-2", "1-1-1-2-1"):
            with self.subTest(node=node):
                self.assertEqual(rows[node].get("xr"), "1-1-1")
                self.assertNotIn("x", rows[node])
        for node in ("1", "1-1", "1-1-2", "1-1-3", "1-1-3-1"):
            with self.subTest(node=node):
                self.assertFalse({"x", "xr", "xn"} & set(rows[node]))

    def test_the_group_and_its_named_members_are_written_the_way_a_group_is(self) -> None:
        rows = self._crossed({"1-1-1": frozenset({"crossbreeding_group"}),
                              "1-1-3": frozenset({"crossbreeding_group"})})
        self.assertEqual(rows["1-1-1"]["xn"], "Canis Canidae")
        self.assertEqual(rows["1-1-1-1"]["xn"], "Canis Canidae.lupus")
        self.assertEqual(rows["1-1-1-2"]["xn"], "Canis Canidae.familiaris")
        self.assertNotIn("xn", rows["1-1-1-2-1"])                     # a breed keeps its name
        self.assertEqual(rows["1-1-3-1"]["xn"], "Vulpes Canidae.vulpes")

    def test_no_mark_no_key_and_no_view(self) -> None:
        for marks in ({}, {"1-1-1": frozenset({"breed_group"})},
                      {"7-7": frozenset({"crossbreeding_group"})}):
            with self.subTest(marks=marks):
                rows = self._crossed(dict(marks))
                self.assertFalse(any({"x", "xr", "xn"} & set(row) for row in rows.values()))
                self.assertEqual(self.attached, {})

    def test_the_view_is_attached_at_the_group_and_only_there(self) -> None:
        self._crossed({"1-1-1": frozenset({"crossbreeding_group"}),
                       "1-1-3": frozenset({"crossbreeding_group"})})
        self.assertEqual(sorted(self.attached), ["1-1-1", "1-1-3"])
        # its members, by name: the rows here are named by their ids
        self.assertEqual(self.attached["1-1-1"], [{"of": "", "g": "", "ids": ["1-1-1-1", "1-1-1-2"]}])
        self.assertEqual(self.attached["1-1-3"], [{"of": "", "g": "", "ids": ["1-1-3-1"]}])

    def test_a_group_marked_inside_a_group_has_no_view_of_its_own(self) -> None:
        self._crossed({"1-1-1": frozenset({"crossbreeding_group"}),
                       "1-1-1-2": frozenset({"crossbreeding_group"})})
        self.assertEqual(sorted(self.attached), ["1-1-1"])

    def test_the_views_taxa_stand_in_name_order(self) -> None:
        by_id = {row["id"]: row for row in self.rows}
        by_id["1-1-1-1"]["name"], by_id["1-1-1-2"]["name"] = "Grey wolf", "Domestic dog"
        self._crossed({"1-1-1": frozenset({"crossbreeding_group"})})
        self.assertEqual(self.attached["1-1-1"][0]["ids"], ["1-1-1-2", "1-1-1-1"])


class AProfileIsNamedForItsKingdom(unittest.TestCase):
    def test_a_crop_is_plantae_a_breed_is_animalia_and_a_stray_is_a_taxon(self) -> None:
        parents = {"1": "", "1-1": "1", "1-1-1": "1-1", "2": "", "2-1": "2", "3": "", "3-1": "3"}
        ranks = {"1": ("kingdom", "inferred"), "1-1": ("family", "inferred"),
                 "1-1-1": ("species", "inferred"), "2": ("kingdom", "inferred"),
                 "2-1": ("species", "inferred"), "3": ("unranked", "inferred"),
                 "3-1": ("group", "inferred")}
        titles = {"1": "Animalia", "2": "plantae", "3": "goods"}
        self.assertEqual(tb._profile_kind("1-1-1", parents, ranks, titles), "animalia")
        self.assertEqual(tb._profile_kind("2-1", parents, ranks, titles), "plantae")
        self.assertEqual(tb._profile_kind("3-1", parents, ranks, titles), "taxon")
        self.assertEqual(tb._profile_kind("9-9", parents, ranks, titles), "taxon")


if __name__ == "__main__":
    unittest.main()
