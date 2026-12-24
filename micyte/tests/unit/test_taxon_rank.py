"""The rank rule, stated once and said to be inferred (micyte/domains/taxonomy/rank.py)."""

from __future__ import annotations

import unittest

from micyte.domains.taxonomy.rank import INFERRED, RANKS, infer_ranks, rank_of_title


def _tree(*rows: tuple[str, str]) -> dict[str, dict[str, str]]:
    nodes: dict[str, dict[str, str]] = {}
    for addr, title in rows:
        parent = addr.rsplit("-", 1)[0] if "-" in addr else ""
        nodes[addr] = {"title": title, "parent": parent}
    return nodes


class TheNameAlone(unittest.TestCase):
    def test_suffixes_name_their_rank(self) -> None:
        for title, rank in (("Asparagales", "order"), ("Amaryllidaceae", "family"),
                            ("Canidae", "family"), ("Magnoliopsida", "class"),
                            ("Chlorophyta", "phylum"), ("Basidiomycota", "phylum"),
                            ("Riboviria", "realm"), ("Faboideae", "subfamily")):
            with self.subTest(title=title):
                self.assertEqual(rank_of_title(title), rank)

    def test_a_binomial_is_a_species_and_a_kingdom_is_a_kingdom(self) -> None:
        self.assertEqual(rank_of_title("allium_sativum"), "species")
        self.assertEqual(rank_of_title("plantae"), "kingdom")
        self.assertEqual(rank_of_title("Eukaryotes"), "kingdom")

    def test_a_bare_latin_word_is_a_clade_and_a_slug_says_nothing(self) -> None:
        self.assertEqual(rank_of_title("Amborella"), "clade")
        self.assertEqual(rank_of_title("Euryarchaeota"), "phylum")  # -ota, the bacterial/archaeal phylum suffix
        self.assertEqual(rank_of_title("garlic"), "")
        self.assertEqual(rank_of_title(""), "")


class TheNeighbours(unittest.TestCase):
    def setUp(self) -> None:
        self.nodes = _tree(
            ("1", "cytota"), ("1-1", "Eukaryotes"), ("1-1-3", "plantae"),
            ("1-1-3-6", "Asparagales"), ("1-1-3-6-7", "Amaryllidaceae"),
            ("1-1-3-6-7-1", "allium"), ("1-1-3-6-7-1-2", "allium_sativum"),
            ("1-1-3-6-7-1-2-3", "music"), ("1-1-3-6-7-1-2-3-1", "music_2"),
            ("1-1-3-6-7-2", "garlic"), ("1-1-3-6-7-2-1", "german_red"),
            ("1-1-3-6-9", "Magnoliids"),
        )
        self.ranks = {a: r for a, (r, _s) in infer_ranks(self.nodes).items()}

    def test_the_ladder_reads_down_from_the_root(self) -> None:
        self.assertEqual(self.ranks["1"], "domain")
        self.assertEqual(self.ranks["1-1"], "kingdom")
        self.assertEqual(self.ranks["1-1-3-6"], "order")
        self.assertEqual(self.ranks["1-1-3-6-7"], "family")

    def test_a_genus_is_known_by_its_children(self) -> None:
        self.assertEqual(self.ranks["1-1-3-6-7-1"], "genus")
        self.assertEqual(self.ranks["1-1-3-6-7-1-2"], "species")

    def test_under_a_species_sits_a_variety_then_a_selection(self) -> None:
        self.assertEqual(self.ranks["1-1-3-6-7-1-2-3"], "variety")
        self.assertEqual(self.ranks["1-1-3-6-7-1-2-3-1"], "selection")

    def test_a_crop_group_under_a_family_is_a_group_and_so_are_its_members(self) -> None:
        self.assertEqual(self.ranks["1-1-3-6-7-2"], "group")
        self.assertEqual(self.ranks["1-1-3-6-7-2-1"], "group")

    def test_a_latin_word_nothing_matched_is_a_clade(self) -> None:
        self.assertEqual(self.ranks["1-1-3-6-9"], "clade")

    def test_every_answer_says_it_is_inferred_and_names_a_known_rank(self) -> None:
        for addr, (rank, source) in infer_ranks(self.nodes).items():
            with self.subTest(addr=addr):
                self.assertEqual(source, INFERRED)
                self.assertIn(rank, RANKS)


if __name__ == "__main__":
    unittest.main()
