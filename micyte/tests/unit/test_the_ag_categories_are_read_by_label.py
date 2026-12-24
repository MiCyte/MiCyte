"""The ag categories are read by LABEL, so the producer / hub / consumer regroup reads the same.

The local-domain migration of 2026-09-09 moved every classification root and kept the leaf
numbering, so the readers keyed their tables on leaf ordinals. The regroup of 2026-11-11 changed
exactly that numbering: ``farmers_market_host``, ``csa_operator`` and ``food_hub`` moved under a
new ``hub`` node, a ``consumer`` branch (``grocery_store``) was added after it, and the three
nodes behind them moved up one. Under the old tables ``1-3-1-2-2`` stopped meaning a farmers
market and ``1-3-1-2-4`` stopped meaning a food hub.

So a category is classified by its label path, read from the tree when the tree labels it and from
the pre-regroup shape's labels otherwise (a ``1-2-*`` reference, or a tree that labels no
category). What these pin, for both shapes of the tree:

* the same profile reads the same labels before and after, wherever its node now sits;
* a pre-2026-09-09 reference translates to the node that wears its leaf label, and a label two
  branches share translates to neither;
* the map files every type under the same class it always had, and a consumer under its own;
* Director's type list is the tree's branch, labelled by path.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from micyte.core.datum_ops import field_registry as fr
from micyte.core.datum_ops.event_vocabulary import LEGACY, EventVocabulary
from micyte.core.datum_ops.labels import encode_label_bits
from micyte.tools import network_map_viewer as nmv
from micyte.tools import registrar_portal_viewer as rpv

_PRODUCER = (
    ("1-3-1-2-1", "producer"), ("1-3-1-2-1-1", "crop"), ("1-3-1-2-1-2", "orchard"),
    ("1-3-1-2-1-3", "pasture"), ("1-3-1-2-1-4", "farmstand"), ("1-3-1-2-1-5", "apiary"),
    ("1-3-1-2-1-6", "vineyard"), ("1-3-1-2-1-7", "micro_farm"),
)
_ROOTS = (("1-3", "objects"), ("1-3-1", "mycelium_classification"), ("1-3-1-2", "ag_profile"),
          ("1-3-1-3", "event_class"), ("1-3-1-1", "entity_class"), ("1-3-1-1-1", "legal"))
BEFORE = dict((*_ROOTS, *_PRODUCER,
               ("1-3-1-2-2", "farmers_market_host"), ("1-3-1-2-3", "csa_operator"),
               ("1-3-1-2-4", "food_hub"), ("1-3-1-2-5", "seed_supplier"),
               ("1-3-1-2-6", "organization"), ("1-3-1-2-7", "administrative_sponsor")))
AFTER = dict((*_ROOTS, *_PRODUCER,
              ("1-3-1-2-2", "hub"), ("1-3-1-2-2-1", "farmers_market_host"),
              ("1-3-1-2-2-2", "csa_operator"), ("1-3-1-2-2-3", "food_hub"),
              ("1-3-1-2-3", "consumer"), ("1-3-1-2-3-1", "grocery_store"),
              ("1-3-1-2-4", "seed_supplier"), ("1-3-1-2-5", "organization"),
              ("1-3-1-2-6", "administrative_sponsor")))

#: The same eight profiles, by the node each tree gives their type.
SAME_TYPES = (
    # label path, node before, node after
    (("producer", "crop"), "1-3-1-2-1-1", "1-3-1-2-1-1"),
    (("farmers_market_host",), "1-3-1-2-2", None),
    (("hub", "farmers_market_host"), None, "1-3-1-2-2-1"),
    (("food_hub",), "1-3-1-2-4", None),
    (("hub", "food_hub"), None, "1-3-1-2-2-3"),
    (("seed_supplier",), "1-3-1-2-5", "1-3-1-2-4"),
    (("administrative_sponsor",), "1-3-1-2-7", "1-3-1-2-6"),
    (("consumer", "grocery_store"), None, "1-3-1-2-3-1"),
)


class TheLabelPathIsTheTreesOwn(unittest.TestCase):
    def test_a_profile_reads_its_labels_wherever_its_node_sits(self) -> None:
        before, after = EventVocabulary.from_labels(BEFORE), EventVocabulary.from_labels(AFTER)
        for path, node_before, node_after in SAME_TYPES:
            with self.subTest(path=path):
                if node_before:
                    self.assertEqual(before.category_path(node_before), path)
                if node_after:
                    self.assertEqual(after.category_path(node_after), path)

    def test_a_pre_migration_reference_reads_its_legacy_labels_in_both(self) -> None:
        for labels in (BEFORE, AFTER):
            vocabulary = EventVocabulary.from_labels(labels)
            self.assertEqual(vocabulary.category_path("1-2-2"), ("farmers_market_host",))
            self.assertEqual(vocabulary.category_path("1-2-1-4"), ("producer", "farmstand"))
            self.assertEqual(vocabulary.category_path("1-2-9"), ())
        self.assertEqual(LEGACY.category_path("1-2-7"), ("administrative_sponsor",))

    def test_a_tree_that_labels_no_category_reads_by_the_old_ordinals(self) -> None:
        bare = EventVocabulary.from_labels({"1-3-1-2": "ag_profile", "1-3-1-2-1": "",
                                            "1-3-1-2-4": ""})
        self.assertEqual(bare.category_labels, ())
        self.assertEqual(bare.category_path("1-3-1-2-4"), ("food_hub",))
        self.assertEqual(bare.translate("1-2-4"), "1-3-1-2-4", "the ordinal is all it has")


class ALegacyReferenceTranslatesByLabel(unittest.TestCase):
    def test_into_the_regrouped_tree(self) -> None:
        after = EventVocabulary.from_labels(AFTER)
        self.assertEqual(after.translate("1-2-2"), "1-3-1-2-2-1")
        self.assertEqual(after.translate("1-2-3"), "1-3-1-2-2-2")
        self.assertEqual(after.translate("1-2-4"), "1-3-1-2-2-3")
        self.assertEqual(after.translate("1-2-5"), "1-3-1-2-4")
        self.assertEqual(after.translate("1-2-7"), "1-3-1-2-6")
        self.assertEqual(after.translate("1-2-1-4"), "1-3-1-2-1-4")
        self.assertEqual(after.translate("1-3-1-2-3-1"), "1-3-1-2-3-1", "already the tree's")

    def test_into_the_tree_before_it(self) -> None:
        before = EventVocabulary.from_labels(BEFORE)
        self.assertEqual(before.translate("1-2-2"), "1-3-1-2-2")
        self.assertEqual(before.translate("1-2-7"), "1-3-1-2-7")

    def test_a_label_two_branches_share_names_neither(self) -> None:
        twice = EventVocabulary.from_labels({**AFTER, "1-3-1-2-3-2": "food_hub"})
        self.assertEqual(twice.category_node("food_hub"), "")
        # The reference stays as it was: its ordinal is a seed supplier's address in this
        # tree, and unchanged it still reads as what it was written as.
        self.assertEqual(twice.translate("1-2-4"), "1-2-4")
        self.assertEqual(nmv._category_for(twice.translate("1-2-4"), twice), "market")


class TheMapFilesEveryTypeUnderTheClassItHad(unittest.TestCase):
    def test_both_trees_give_the_same_classes(self) -> None:
        before, after = EventVocabulary.from_labels(BEFORE), EventVocabulary.from_labels(AFTER)
        for path, node_before, node_after in SAME_TYPES:
            if node_before and node_after:
                with self.subTest(path=path):
                    self.assertEqual(nmv._category_for(node_before, before),
                                     nmv._category_for(node_after, after))
        self.assertEqual(nmv._category_for("1-3-1-2-2", before), "farmers_market")
        self.assertEqual(nmv._category_for("1-3-1-2-2-1", after), "farmers_market")
        self.assertEqual(nmv._category_for("1-3-1-2-4", before), "market")
        self.assertEqual(nmv._category_for("1-3-1-2-2-3", after), "market")
        self.assertEqual(nmv._category_for("1-3-1-2-4", after), "seed_supplier",
                         "the address a food hub had is a seed supplier's now")
        self.assertEqual(nmv._category_for("1-3-1-2-2", after), "market", "the hub itself")

    def test_a_consumer_is_its_own_class(self) -> None:
        after = EventVocabulary.from_labels(AFTER)
        self.assertEqual(nmv._category_for("1-3-1-2-3-1", after), "consumer")
        self.assertEqual(nmv._category_for("1-3-1-2-3", after), "consumer")
        self.assertIn("consumer", nmv._CATEGORY_LABEL)

    def test_a_producer_keeps_its_subtype_glyph(self) -> None:
        after = EventVocabulary.from_labels(AFTER)
        self.assertEqual(nmv._producer_subtype_icon("1-3-1-2-1-4", after), "farm_stand")
        self.assertEqual(nmv._producer_subtype_icon("1-2-1-6"), "vineyard")
        self.assertEqual(nmv._producer_subtype_icon("1-3-1-2-2-1", after), "")


def _lcl_document(labels: dict[str, str], sandbox: str = "registrar") -> SimpleNamespace:
    """A tree in ``sandbox``'s numbering: the registrar's types at ``lcl_id``, AgNet's (farm) at
    ``txa_id``, each titled at its own namespace's ``title``."""
    namespace = fr.namespace_for_sandbox(sandbox)
    lcl = fr.marker(namespace, "lcl_id" if namespace == fr.REGISTRAR else "txa_id")
    title = fr.marker(namespace, "title")
    rows = [SimpleNamespace(datum_address=f"4-2-{i}",
                            raw=[[f"4-2-{i}", lcl, node, title, encode_label_bits(label)], [label]])
            for i, (node, label) in enumerate(labels.items(), 1)]
    return SimpleNamespace(document_id=f"lv.3-2-3-17-99-1.{sandbox}.lcl_domain." + "0" * 64,
                           rows=rows)


class DirectorsTypeListIsTheTreesBranch(unittest.TestCase):
    """The type list is AgNet's tree's branch since 2026-11-30, when the farm material left the
    registrar; the registrar's tree is not read for it, even where it still holds a branch."""

    def test_the_regrouped_branch_by_path(self) -> None:
        options = rpv._type_options([_lcl_document(AFTER, "agnet")])
        self.assertEqual([o["value"] for o in options][8:],
                         ["1-3-1-2-2", "1-3-1-2-2-1", "1-3-1-2-2-2", "1-3-1-2-2-3",
                          "1-3-1-2-3", "1-3-1-2-3-1", "1-3-1-2-4", "1-3-1-2-5", "1-3-1-2-6"])
        labels = {o["value"]: o["label"] for o in options}
        self.assertEqual(labels["1-3-1-2-2-1"], "Hub — farmers market host")
        self.assertEqual(labels["1-3-1-2-3-1"], "Consumer — grocery store")
        self.assertEqual(labels["1-3-1-2-1-7"], "Producer — micro farm")
        self.assertNotIn("1-3-1-1-1", labels, "an entity kind is not an ag type")

    def test_a_registrar_whose_tree_labels_no_category_keeps_the_old_list(self) -> None:
        self.assertEqual(rpv._type_options([]), rpv._TYPE_OPTIONS)

    def test_the_registrars_tree_is_not_the_list(self) -> None:
        self.assertEqual(rpv._type_options([_lcl_document(AFTER)]), rpv._TYPE_OPTIONS)


if __name__ == "__main__":
    unittest.main()
