"""Classifiers beside the tree: what is marked, what crosses, what a stored level says
(micyte/domains/taxonomy/classifiers.py, and rank.py's `stored`)."""

from __future__ import annotations

import unittest

from micyte.domains.taxonomy import classifiers as cl
from micyte.domains.taxonomy.rank import INFERRED, RANKS, STORED, infer_ranks

TXA, LCL = "rf.3-1-1", "rf.3-1-5"
LABELS = {"1-7": "taxon_classifiers", "1-7-1": "crossbreeding_group", "1-7-2": "breed_group",
          "1-6-1": "annual"}

#: animalia > carnivora > canidae > {canis > {lupus, familiaris > {asian_spitz > akita,
#: german_shepherd}, latrans}, vulpes > {vulpes, lagopus}, nyctereutes_procyonoides}
TREE = (
    ("1", "cytota"), ("1-1", "animalia"), ("1-1-1", "carnivora"), ("1-1-1-1", "canidae"),
    ("1-1-1-1-1", "canis"), ("1-1-1-1-1-1", "canis_lupus"),
    ("1-1-1-1-1-2", "canis_familiaris"), ("1-1-1-1-1-2-1", "asian_spitz"),
    ("1-1-1-1-1-2-1-1", "akita"), ("1-1-1-1-1-2-1-2", "chow_chow"),
    ("1-1-1-1-1-2-2", "german_shepherd"), ("1-1-1-1-1-3", "canis_latrans"),
    ("1-1-1-1-2", "vulpes"), ("1-1-1-1-2-1", "vulpes_vulpes"), ("1-1-1-1-2-2", "vulpes_lagopus"),
    ("1-1-1-1-3", "nyctereutes_procyonoides"),
    ("1-2", "plantae"), ("1-2-1", "Amaryllidaceae"), ("1-2-1-1", "allium"),
    ("1-2-1-1-1", "allium_sativum"), ("1-2-1-1-1-1", "music"),
)
CANIS, VULPES, DOG, SPITZ = "1-1-1-1-1", "1-1-1-1-2", "1-1-1-1-1-2", "1-1-1-1-1-2-1"
WOLF, COYOTE, AKITA, SHEPHERD = "1-1-1-1-1-1", "1-1-1-1-1-3", "1-1-1-1-1-2-1-1", "1-1-1-1-1-2-2"
RED_FOX, ARCTIC_FOX, RACCOON_DOG = "1-1-1-1-2-1", "1-1-1-1-2-2", "1-1-1-1-3"


def _nodes() -> dict[str, dict[str, str]]:
    return {addr: {"title": title, "parent": addr.rsplit("-", 1)[0] if "-" in addr else ""}
            for addr, title in TREE}


def _parents() -> dict[str, str]:
    return {addr: node["parent"] for addr, node in _nodes().items()}


def _row(taxon: str, *classes: str, label: str = "") -> list:
    head = ["4-2-1", TXA, taxon]
    for node in classes:
        head += [LCL, node]
    return [head, [label or taxon]]


class TheRowsAreRead(unittest.TestCase):
    def test_a_row_attaches_the_class_its_node_is_labelled(self) -> None:
        marks = cl.read_marks([_row(CANIS, "1-7-1"), _row(SPITZ, "1-7-2")],
                              txa_marker=TXA, lcl_marker=LCL, labels=LABELS)
        self.assertEqual(marks, {CANIS: frozenset({"crossbreeding_group"}),
                                 SPITZ: frozenset({"breed_group"})})

    def test_two_rows_for_one_taxon_add_up_and_one_row_may_carry_two(self) -> None:
        marks = cl.read_marks([_row(CANIS, "1-7-1"), _row(CANIS, "1-7-2"), _row(VULPES, "1-7-1", "1-6-1")],
                              txa_marker=TXA, lcl_marker=LCL, labels=LABELS)
        self.assertEqual(marks[CANIS], {"crossbreeding_group", "breed_group"})
        self.assertEqual(marks[VULPES], {"crossbreeding_group", "annual"})

    def test_a_row_with_no_taxon_or_an_unlabelled_node_says_nothing(self) -> None:
        rows = [[["4-1-1", LCL, "1-7-1"], ["nobody"]],                 # no taxon
                _row(CANIS, "9-9-9"),                                    # a node the tree has not
                [["4-2-2", TXA, VULPES, "rf.3-1-7", "1-7-1"], ["x"]]]    # the node in another field
        self.assertEqual(cl.read_marks(rows, txa_marker=TXA, lcl_marker=LCL, labels=LABELS), {})

    def test_the_row_label_is_never_read_as_a_mark(self) -> None:
        rows = [_row(CANIS, label="canis.crossbreeding_group")]
        self.assertEqual(cl.read_marks(rows, txa_marker=TXA, lcl_marker=LCL, labels=LABELS), {})

    def test_rows_may_be_objects_with_raw(self) -> None:
        class Row:
            raw = _row(CANIS, "1-7-1")

        marks = cl.read_marks([Row()], txa_marker=TXA, lcl_marker=LCL, labels=LABELS)
        self.assertEqual(cl.marked_as(marks, cl.CROSSBREEDING_GROUP), {CANIS})


class WhatCrosses(unittest.TestCase):
    def setUp(self) -> None:
        self.roots = cl.crossing_roots(_parents(), {CANIS, VULPES})

    def test_everything_at_or_beneath_a_mark_has_that_root(self) -> None:
        for taxon in (CANIS, WOLF, DOG, SPITZ, AKITA, SHEPHERD, COYOTE):
            with self.subTest(taxon=taxon):
                self.assertEqual(self.roots[taxon], CANIS)
        self.assertEqual(self.roots[RED_FOX], VULPES)

    def test_nothing_else_has_a_root(self) -> None:
        self.assertEqual(set(self.roots), {a for a, _t in TREE
                                           if a == CANIS or a.startswith(CANIS + "-")
                                           or a == VULPES or a.startswith(VULPES + "-")})
        self.assertNotIn(RACCOON_DOG, self.roots)
        self.assertNotIn("1-1-1-1", self.roots)          # the family above the marks

    def test_two_taxa_cross_exactly_when_one_mark_is_above_both(self) -> None:
        for a, b, crosses in ((WOLF, COYOTE, True), (WOLF, AKITA, True), (AKITA, SHEPHERD, True),
                              (RED_FOX, ARCTIC_FOX, True), (WOLF, RED_FOX, False),
                              (WOLF, RACCOON_DOG, False), (RACCOON_DOG, RACCOON_DOG, False),
                              (AKITA, "1-2-1-1-1", False)):
            with self.subTest(a=a, b=b):
                self.assertIs(cl.can_cross(a, b, self.roots), crosses)
                self.assertIs(cl.can_cross(b, a, self.roots), crosses)      # symmetric

    def test_with_the_mark_removed_the_answer_goes_with_it(self) -> None:
        roots = cl.crossing_roots(_parents(), {VULPES})
        self.assertFalse(cl.can_cross(WOLF, COYOTE, roots))
        self.assertTrue(cl.can_cross(RED_FOX, ARCTIC_FOX, roots))
        self.assertEqual(cl.crossing_roots(_parents(), ()), {})

    def test_a_mark_inside_a_mark_belongs_to_the_wider_one(self) -> None:
        roots = cl.crossing_roots(_parents(), {CANIS, DOG})
        self.assertEqual(roots[AKITA], CANIS)
        self.assertTrue(cl.can_cross(AKITA, COYOTE, roots))

    def test_a_mark_on_a_taxon_the_tree_does_not_hold_marks_nothing(self) -> None:
        self.assertEqual(cl.crossing_roots(_parents(), {"7-7-7"}), {})

    def test_a_parent_loop_ends(self) -> None:
        roots = cl.crossing_roots({"a": "b", "b": "a", "c": "a"}, {"c"})
        self.assertEqual(roots, {"c": "c"})


class HowAGroupIsWritten(unittest.TestCase):
    def test_the_group_is_its_name_and_its_familys(self) -> None:
        self.assertEqual(cl.crossing_name("canis", root_title="canis", family_title="canidae"),
                         "Canis Canidae")

    def test_a_member_is_the_group_a_stop_and_its_own_word(self) -> None:
        self.assertEqual(cl.crossing_name("canis_lupus", root_title="canis", family_title="canidae"),
                         "Canis Canidae.lupus")
        self.assertEqual(cl.crossing_name("vulpes_vulpes", root_title="vulpes", family_title="canidae"),
                         "Vulpes Canidae.vulpes")

    def test_anything_else_beneath_has_no_such_name(self) -> None:
        for title in ("akita", "asian_spitz", "canis_lupus_dingo", "canisx_lupus", ""):
            with self.subTest(title=title):
                self.assertEqual(cl.crossing_name(title, root_title="canis", family_title="canidae"), "")

    def test_with_no_family_the_group_is_its_name_alone(self) -> None:
        self.assertEqual(cl.crossing_name("canis_lupus", root_title="canis"), "Canis.lupus")


class AStoredLevel(unittest.TestCase):
    def setUp(self) -> None:
        self.nodes = _nodes()

    def _ranks(self, stored: dict[str, str] | None = None) -> dict[str, tuple[str, str]]:
        return infer_ranks(self.nodes, stored)

    def test_the_breed_words_are_levels(self) -> None:
        self.assertIn("breed_group", RANKS)
        self.assertIn("breed", RANKS)

    def test_a_stored_level_wins_and_says_stored(self) -> None:
        self.assertEqual(self._ranks()[SPITZ], ("breed", INFERRED))
        self.assertEqual(self._ranks({SPITZ: "breed_group"})[SPITZ], ("breed_group", STORED))

    def test_only_the_stored_one_says_stored(self) -> None:
        ranks = self._ranks({SPITZ: "breed_group"})
        self.assertEqual([a for a, (_r, source) in ranks.items() if source == STORED], [SPITZ])

    def test_under_a_group_of_breeds_and_under_an_animal_species_sits_a_breed(self) -> None:
        ranks = self._ranks({SPITZ: "breed_group"})
        self.assertEqual(ranks[AKITA], ("breed", INFERRED))
        self.assertEqual(ranks["1-1-1-1-1-2-1-2"], ("breed", INFERRED))      # chow_chow: two words
        self.assertEqual(ranks[SHEPHERD], ("breed", INFERRED))               # straight under the dog

    def test_a_plant_cultivar_is_still_a_variety(self) -> None:
        ranks = self._ranks({SPITZ: "breed_group"})
        self.assertEqual(ranks["1-2-1-1-1"], ("species", INFERRED))
        self.assertEqual(ranks["1-2-1-1-1-1"], ("variety", INFERRED))

    def test_the_ladder_above_the_breeds_reads_as_it_did(self) -> None:
        ranks = self._ranks({SPITZ: "breed_group"})
        for addr, level in (("1-1-1-1", "family"), (CANIS, "genus"), (WOLF, "species"),
                            (DOG, "species"), (VULPES, "genus"), (RACCOON_DOG, "species")):
            with self.subTest(addr=addr):
                self.assertEqual(ranks[addr], (level, INFERRED))

    def test_a_word_that_is_not_a_level_is_left_to_the_rule(self) -> None:
        ranks = self._ranks({SPITZ: "crossbreeding_group", "9-9": "family"})
        self.assertEqual(ranks[SPITZ], ("breed", INFERRED))
        self.assertNotIn("9-9", ranks)

    def test_every_answer_names_a_known_level(self) -> None:
        for addr, (level, _source) in self._ranks({SPITZ: "breed_group"}).items():
            with self.subTest(addr=addr):
                self.assertIn(level, RANKS)

    def test_the_marks_hand_the_rule_its_stored_levels(self) -> None:
        marks = {SPITZ: frozenset({"breed_group"}), CANIS: frozenset({"crossbreeding_group"}),
                 DOG: frozenset({"breed_group", "species"})}
        # one level word is a level; a classifier that is no level is none; two contradict
        self.assertEqual(cl.stored_levels(marks), {SPITZ: "breed_group"})


class TheViewAttachedAtAGroup(unittest.TestCase):
    """`attached_view`: the members, then each member divided into breed groups as those
    groups, then what that member holds in no group."""

    CHILDREN = {"canis": ["familiaris", "latrans", "lupus"],
                "familiaris": ["alpine", "akita", "terrier", "basenji"],
                "alpine": ["bernese", "st_bernard"], "terrier": ["cairn"],
                "lupus": ["arctic_wolf"]}
    MARKS = {"canis": frozenset({cl.CROSSBREEDING_GROUP}),
             "alpine": frozenset({cl.BREED_GROUP}), "terrier": frozenset({cl.BREED_GROUP})}

    def test_members_first_then_the_groups_of_a_divided_member_then_its_loose_taxa(self) -> None:
        self.assertEqual(cl.attached_view("canis", self.CHILDREN, self.MARKS), [
            {"of": "", "group": "", "taxa": ["familiaris", "latrans", "lupus"]},
            {"of": "familiaris", "group": "alpine", "taxa": ["bernese", "st_bernard"]},
            {"of": "familiaris", "group": "terrier", "taxa": ["cairn"]},
            {"of": "familiaris", "group": "", "taxa": ["akita", "basenji"]}])

    def test_a_member_with_children_and_no_breed_group_is_one_card(self) -> None:
        view = cl.attached_view("canis", self.CHILDREN, self.MARKS)
        self.assertFalse([part for part in view if part["of"] == "lupus"])

    def test_with_no_breed_group_marked_the_view_is_the_members(self) -> None:
        marks = {"canis": frozenset({cl.CROSSBREEDING_GROUP})}
        self.assertEqual(cl.attached_view("canis", self.CHILDREN, marks),
                         [{"of": "", "group": "", "taxa": ["familiaris", "latrans", "lupus"]}])

    def test_breed_groups_directly_beneath_the_root_are_shown_as_groups(self) -> None:
        self.assertEqual(cl.attached_view("familiaris", self.CHILDREN, self.MARKS), [
            {"of": "", "group": "", "taxa": ["akita", "basenji"]},
            {"of": "", "group": "alpine", "taxa": ["bernese", "st_bernard"]},
            {"of": "", "group": "terrier", "taxa": ["cairn"]}])

    def test_a_part_that_would_hold_nothing_is_left_out(self) -> None:
        children = {"canis": ["familiaris"], "familiaris": ["alpine", "empty"], "alpine": ["bernese"]}
        marks = {"alpine": frozenset({cl.BREED_GROUP}), "empty": frozenset({cl.BREED_GROUP})}
        self.assertEqual(cl.attached_view("canis", children, marks), [
            {"of": "", "group": "", "taxa": ["familiaris"]},
            {"of": "familiaris", "group": "alpine", "taxa": ["bernese"]}])
        self.assertEqual(cl.attached_view("nothing", children, marks), [])


if __name__ == "__main__":
    unittest.main()
