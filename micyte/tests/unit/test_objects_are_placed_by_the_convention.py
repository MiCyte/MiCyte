"""A local domain SHOWS its objects, by the convention, and every node wears a glyph that says
what it is.

The operator (2026-11-22), of a sandbox's local domain drawn as a graph: "useless due to a lack
of glyph completion in nodes and actual representation of objects in a convention." Their
sketch of 2026-11-19 draws the objects branch as a cube with its kinds of object beneath, and
says a local domain organizes a sandbox's documents "by type or however a user might change a
default convention of organization".

What these pin, on seeded fixture trees (no instance is read, no party's msn is named):

* PLACEMENT is the default organization, by archetype: every document no node reaches stands
  under its kind; the anchor, the tree itself, a document named for its node, and a document
  a slot files are reached already and are not placed twice; a document with no archetype is
  placed under `documents`; a tree with no objects branch places nothing;
* each kind wears the glyph its class node wears, so `system_profile` documents are drawn as
  the contact card their class wears;
* a tree seeded with the drawings at hand is BORN dressed: the objects branch wears the cube,
  a unit the ruler, an event the clock, each vocabulary its own mark and its words with it;
* `class_dress` re-dresses only a GENERIC mark -- a glyph somebody chose stays on its node;
* a class the library's tree does not carry still takes the code's glyph for it, and what a
  tree states wins over the code's;
* the agreement test leaves out a glyph the store cannot draw (`drawable`), and names it as
  `undrawable` instead, so a store without the drawings is not "behind" for ever.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from micyte.core import instance_baseline as baseline
from micyte.core.datum_documents import AuthoritativeDatumDocumentRow
from micyte.core.datum_ops import local_domain as ld
from micyte.core.datum_ops import local_domain_convention as ldc
from micyte.core.datum_ops.local_domain import node_order

#: Every glyph the convention names, as a store whose glyph library holds them all.
EVERY_GLYPH = frozenset({*ld.CANONICAL_GLYPHS, *ld.STRUCTURAL_GLYPHS.values(),
                         *ld.MEMBER_GLYPHS.values(), *ldc.CLASS_GLYPHS.values(),
                         *ldc.TYPE_GLYPHS.values(), ld.SANDBOX_GLYPH,
                         *ld.SANDBOX_GLYPHS.values()})
ARCHETYPES = ("system_profile", "event", "temporal_point")


def _log(rows):
    return ld.read_log(SimpleNamespace(rows=tuple(rows)))


def _tree(*, wear_from=EVERY_GLYPH):
    return _log(baseline.seeded_local_domain_rows(
        "farm", classes={"archetypes": ARCHETYPES}, wear_from=wear_from))


def _worn(log, node: str) -> str:
    return str(log.entries[log.icon_of(node)].label) if log.icon_of(node) else ""


def _node(log, label: str) -> str:
    return next(n for n in sorted(log.entries, key=node_order)
                if str(log.label_of(n)) == label and n.startswith(log.class_root + "-"))


def _wearing(rows, node: str, glyph_slot: str):
    """``rows`` with ``node``'s definition row wearing ``glyph_slot`` -- a person's choice."""
    out = []
    for row in rows:
        head = list(row.raw[0])
        if str(head[2]) == node:
            head[-1] = glyph_slot
            row = AuthoritativeDatumDocumentRow(datum_address=row.datum_address,
                                                raw=[head, *row.raw[1:]])
        out.append(row)
    return tuple(out)


class ObjectsArePlacedByKind(unittest.TestCase):
    def setUp(self) -> None:
        self.log = _tree()
        self.documents = [
            ("msn_profile", "system_profile", "Profile"),
            ("calendar", "event", "Calendar"),
            ("quadrennium_cycle", "temporal_point", ""),
            ("system_log", "", "System log"),
            ("anchor", "", ""),
            ("lcl_domain", "local_domain_log", ""),
            (self.log.glyph_slot("cube"), "", "cube"),     # a glyph, named for its node
        ]

    def _placed(self):
        return ldc.placed_objects(self.log, self.documents, ldc.from_log(self.log),
                                  anchor_name="anchor")

    def test_every_document_no_node_reaches_stands_under_its_kind(self) -> None:
        placed = {g["kind"]: [d["name"] for d in g["documents"]] for g in self._placed()}
        self.assertEqual(placed, {
            "system_profile": ["msn_profile"], "event": ["calendar"],
            "temporal_point": ["quadrennium_cycle"], ldc.UNKINDED_OBJECTS: ["system_log"]})

    def test_a_kind_wears_the_glyph_its_class_wears(self) -> None:
        by_kind = {g["kind"]: g for g in self._placed()}
        self.assertEqual(by_kind["system_profile"]["class_node"], _node(self.log, "system_profile"))
        self.assertEqual(by_kind["system_profile"]["glyph"], self.log.glyph_slot("contact card"))
        self.assertEqual(by_kind["event"]["glyph"], self.log.glyph_slot("clock"))
        self.assertEqual(by_kind["temporal_point"]["glyph"], self.log.glyph_slot("calendar"))
        self.assertEqual(by_kind[ldc.UNKINDED_OBJECTS]["glyph"], self.log.glyph_slot("document"))

    def test_a_title_is_the_documents_or_its_name(self) -> None:
        titles = {d["name"]: d["title"] for g in self._placed() for d in g["documents"]}
        self.assertEqual(titles["msn_profile"], "Profile")
        self.assertEqual(titles["quadrennium_cycle"], "quadrennium_cycle")

    def test_a_tree_with_no_objects_branch_places_nothing(self) -> None:
        bare = SimpleNamespace(object_root="")
        self.assertEqual(ldc.placed_objects(bare, self.documents, ldc.from_constants()), [])


class ATreeIsBornDressed(unittest.TestCase):
    def test_the_branches_and_the_classes_wear_what_they_are(self) -> None:
        log = _tree()
        self.assertEqual(_worn(log, log.object_root), "cube")
        self.assertEqual(_worn(log, _node(log, "datum_types")), "ruler")
        self.assertEqual(_worn(log, _node(log, "events")), "clock")
        self.assertEqual(_worn(log, _node(log, "system_profile")), "contact card")
        for kind, mark in (("project_roles", "tag"), ("project_facts", "hash"),
                           ("project_status", "flag"), ("stock_events", "box"),
                           ("contact_status", "envelope")):
            node = _node(log, kind)
            self.assertEqual(_worn(log, node), mark, kind)
            for word in log.children_of(node):
                self.assertEqual(_worn(log, word), mark, (kind, log.label_of(word)))
        self.assertEqual(ldc.class_dress(log, ldc.from_constants()), {})

    def test_a_glyph_nobody_can_draw_is_not_seeded(self) -> None:
        log = _tree(wear_from=None)
        titles = {str(e.label) for e in log.icons().values()}
        self.assertEqual(titles, set(ld.CANONICAL_GLYPHS))
        # Each structural node wears its canonical stand-in, as it did before the convention
        # had glyphs of its own to give — never the blank default.
        self.assertEqual((_worn(log, log.object_root), _worn(log, _node(log, "datum_types")),
                          _worn(log, _node(log, "events"))), ("disc", "code brackets", "log"))

    def test_the_library_is_asked_as_glyph_titles_are_compared(self) -> None:
        """A library spelling its titles in another case holds the same drawings (review
        CORE-7). The seed asked by exact spelling, so a library holding "Cube" was wearable
        to the convention's standing and dressed nothing here."""
        plain = [str(e.label) for e in _tree().icons().values()]
        shouted = [str(e.label) for e in _tree(
            wear_from=frozenset(title.upper() for title in EVERY_GLYPH)).icons().values()]
        self.assertGreater(len(plain), len(ld.CANONICAL_GLYPHS))
        self.assertEqual(shouted, plain)


class OnlyAGenericMarkIsReDressed(unittest.TestCase):
    def test_classes_in_their_kinds_mark_are_dressed_and_a_chosen_glyph_stays(self) -> None:
        # A tree from before the classes had glyphs of their own: each wears its kind's.
        rows = baseline.seeded_local_domain_rows("farm", classes={"archetypes": ARCHETYPES})
        log = _log(rows)
        roles = _node(log, "project_roles")
        self.assertEqual(_worn(log, roles), "circle")
        chosen = _node(log, "system_profile")
        rows = _wearing(rows, chosen, log.glyph_slot("disc"))
        log = _log(rows)
        dress = ldc.class_dress(log, ldc.from_constants())
        self.assertEqual(dress[roles], "tag")
        self.assertEqual(dress[next(iter(log.children_of(roles)))], "tag")
        self.assertNotIn(chosen, dress, "a glyph somebody chose is left on the node")
        self.assertEqual(dress[_node(log, "event")], "clock")


class AClassTheTreeDoesNotCarryTakesTheBootstrap(unittest.TestCase):
    def test_an_archetype_the_library_never_declared_is_still_named(self) -> None:
        library = ldc.from_log(_tree())                    # declares three archetypes only
        self.assertEqual(library.class_glyphs["job_service"], ldc.CLASS_GLYPHS["job_service"])
        rows = baseline.seeded_local_domain_rows(
            "farm", classes={"archetypes": (*ARCHETYPES, "job_service")})
        log = _log(rows)
        self.assertEqual(ldc.class_dress(log, library)[_node(log, "job_service")], "toolbox")

    def test_what_the_tree_states_wins(self) -> None:
        rows = baseline.seeded_local_domain_rows(
            "farm", classes={"archetypes": ARCHETYPES}, wear_from=EVERY_GLYPH)
        log = _log(rows)
        chosen = _node(log, "system_profile")
        stated = ldc.from_log(_log(_wearing(rows, chosen, log.glyph_slot("disc"))))
        self.assertEqual(stated.class_glyphs["system_profile"], "disc")


class AGlyphChosenForAVocabularyIsKept(unittest.TestCase):
    """A vocabulary's kind node is its own kind: the glyph it wears is not 'what its kind wears'."""

    def _rows(self):
        return baseline.seeded_local_domain_rows(
            "farm", classes={"archetypes": ARCHETYPES, "project_roles": ("owner", "crew")},
            wear_from=EVERY_GLYPH)

    def test_a_kind_node_wearing_a_chosen_glyph_is_not_redressed(self) -> None:
        rows = self._rows()
        log = _log(rows)
        roles = _node(log, "project_roles")
        chosen = _log(_wearing(rows, roles, log.glyph_slot("disc")))
        self.assertNotIn(roles, ldc.class_dress(chosen, ldc.from_constants()))

    def test_a_kind_node_wearing_the_default_is_still_dressed(self) -> None:
        rows = self._rows()
        log = _log(rows)
        roles = _node(log, "project_roles")
        plain = _log(_wearing(rows, roles, log.glyph_slot(ldc.from_constants().default_glyph)))
        self.assertEqual(ldc.class_dress(plain, ldc.from_constants())[roles],
                         ldc.CLASS_GLYPHS["project_roles"])


class TheAgreementTestLeavesOutWhatCannotBeDrawn(unittest.TestCase):
    def test_a_store_without_the_drawings_is_not_behind_but_says_what_it_lacks(self) -> None:
        stated = ldc.from_log(_tree(wear_from=None))
        expected = ldc.from_constants()
        self.assertIn("objects: wears 'disc' vs 'cube'", ldc.disagreements(stated, expected))
        self.assertEqual(ldc.disagreements(stated, expected, drawable=ld.CANONICAL_GLYPHS), [])
        lacking = ldc.undrawable(expected, ld.CANONICAL_GLYPHS)
        self.assertIn("cube", lacking)
        self.assertIn("contact card", lacking)
        self.assertNotIn("link", lacking)
        self.assertEqual(ldc.undrawable(expected, EVERY_GLYPH), [])

    def test_a_store_with_them_is_measured_on_them(self) -> None:
        stated = ldc.from_log(_tree(wear_from=None))
        self.assertIn("objects: wears 'disc' vs 'cube'", ldc.disagreements(
            stated, ldc.from_constants(), drawable=EVERY_GLYPH))


if __name__ == "__main__":
    unittest.main()
