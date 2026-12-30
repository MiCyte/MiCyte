"""A node's title stands beside its name only where it says something else.

The tree's title is a name spelled the way a title can be: lower case, an underscore for
every gap, no mark it cannot hold. Beside ``tomato`` the title ``solanum_lycopersicum`` is a
second name, and the dataset carries it as ``sci``. Beside ``Cirneco dell'Etna`` the title
``cirneco_dell_etna`` is the same name over again, and a page that printed it would show
every such taxon named twice: once as it is written, once with its marks rubbed off.

So the builder compares the LETTERS, and sends the title only when they differ.
"""

from __future__ import annotations

import unittest

from micyte.tools import taxonomy_browser as tb


def row(title: str, label: str) -> dict:
    return tb._node_row({"full_slug": "1-1", "parent_slug": "1", "depth": 1,
                         "scientific_name": title, "label": label}, ("species", "inferred"), 0)


class ATitleThatRespellsANameIsNotASecondName(unittest.TestCase):
    def test_a_title_that_says_something_else_is_carried(self) -> None:
        for title, label in (("solanum_lycopersicum", "tomato"),
                             ("canis_lupus", "Grey wolf"),
                             ("alpine_group", "Alpine"),            # one word more is more
                             ("brassica_oleracea", "Brassica")):
            with self.subTest(title=title):
                said = row(title, label)
                self.assertEqual((said["name"], said["sci"]), (label, title))

    def test_a_title_that_spells_the_same_name_is_not(self) -> None:
        for title, label in (("cirneco_dell_etna", "Cirneco dell'Etna"),
                             ("curly_coated_retriever", "Curly-coated Retriever"),
                             ("atlas_mountain_dog_aidi", "Atlas Mountain Dog (Aidi)"),
                             ("md_2", "MD-2"),
                             ("j_h_hale", "J.H. Hale"),
                             ("summer_squash,_patty_pan_", "Summer squash, patty pan"),
                             ("frisee_chicory", "Fris\u00e9e (chicory)"),
                             ("bernese_mountain_dog", "Bernese Mountain Dog"),
                             ("canis_lupus", "CANIS LUPUS")):
            with self.subTest(title=title):
                said = row(title, label)
                self.assertEqual(said["name"], label)
                self.assertNotIn("sci", said)

    def test_a_node_with_no_name_of_its_own_is_shown_by_its_title(self) -> None:
        said = row("lycaon_pictus", "")
        self.assertEqual(said["name"], "lycaon_pictus")
        self.assertNotIn("sci", said)

    def test_what_is_compared_is_letters_and_digits(self) -> None:
        self.assertEqual(tb._letters("  Cirneco   dell\u2019Etna "), "cirneco dell etna")
        self.assertEqual(tb._letters("MD-2"), "md 2")
        self.assertEqual(tb._letters(""), "")
        # two names that differ by a digit are two names
        self.assertNotEqual(tb._letters("line_1"), tb._letters("line_2"))


if __name__ == "__main__":
    unittest.main()
