"""Every datum document TYPE has a glyph, and an ARCHETYPE wears its type's (2026-11-29).

The operator: "I want each datum doc type to have a glyph defined, and when it's the archetype
of that type of datum doc it can simply be depicted as the same glyph but inside the corner
borders". And: "a sandbox defines its glyph under meta, so for system we can keep it a default
glyph."

What these pin:

* a type's glyph is read off the convention first, then the code's table, then the glyph the
  `archetypes` kind wears — and a `kind_`/`viewscope_`/`_txa` name wears its archetype's;
* a pin to the ARCHETYPE LIBRARY wears the type it names, not a plain pin's silcrow —
  unless the tree cannot wear that glyph yet, when it wears the silcrow as before;
* a plain pin keeps the silcrow while its branch wears the books (2026-11-30, "a new icon
  for sources overall"), and follows the member mark, not the branch's;
* a mark somebody CHOSE stays on a pin, and on the sandbox's own node;
* the sandbox's own node wears its own mark where it has one (the registrar's scroll, the
  glyph library's glyph mark, AgNet's barn), else the sandbox mark, until somebody gives it
  one;
* a pin says where its document lives, so the surface can say "source from Archetype"
  rather than "unassigned".
"""

from __future__ import annotations

import unittest
from types import SimpleNamespace

from micyte.core import instance_baseline as baseline
from micyte.core.datum_ops import convention_standing as cs
from micyte.core.datum_ops import local_domain as ld
from micyte.core.datum_ops import local_domain_convention as ldc

OWNER = "3-2-3-99-2"
HASH = "a" * 64
PINS = ((f"{OWNER}.archetype_anchor", HASH),
        (f"{OWNER}.archetype_local_domain_log", HASH),
        (f"{OWNER}.archetype_lcl_domain", HASH),
        (f"{OWNER}.registrar_boundary_index", HASH))
EVERY_GLYPH = frozenset({*ld.CANONICAL_GLYPHS, *ld.STRUCTURAL_GLYPHS.values(),
                         *ld.MEMBER_GLYPHS.values(), *ldc.CLASS_GLYPHS.values(),
                         *ldc.TYPE_GLYPHS.values(), ld.SANDBOX_GLYPH,
                         *ld.SANDBOX_GLYPHS.values()})
#: A tree from before the type glyphs: it holds the canonical eleven and the silcrow only.
BEFORE = frozenset({*ld.CANONICAL_GLYPHS, "silcrow"})


def _log(*, wear_from=EVERY_GLYPH, **named):
    return ld.read_log(SimpleNamespace(rows=tuple(baseline.seeded_local_domain_rows(
        "farm", wear_from=wear_from, **named))))


def _pin(log, name: str) -> str:
    return next(n for n in log.sources() if str(log.label_of(n)).endswith("." + name))


def _worn(log, node: str) -> str:
    return str(log.entries[log.icon_of(node)].label) if log.icon_of(node) else ""


class ATypeHasAGlyph(unittest.TestCase):
    def test_the_table_names_the_types_the_operator_drew(self) -> None:
        self.assertEqual(ldc.type_glyph("anchor"), "anchor mark")
        self.assertEqual(ldc.type_glyph("lcl_domain"), "node tree filled")
        # The tree DOCUMENT's type is the hollow mark; the convention is the filled one.
        self.assertEqual(ldc.type_glyph("local_domain_log"), "node tree")
        self.assertNotEqual(ldc.type_glyph("local_domain_log"), ldc.type_glyph("lcl_domain"))

    def test_a_derived_name_wears_its_archetypes_glyph(self) -> None:
        for name in ("kind_job", "viewscope_job", "job_txa"):
            with self.subTest(name=name):
                self.assertEqual(ldc.archetype_of(name), "job")
                self.assertEqual(ldc.type_glyph(name), ldc.type_glyph("job"))
        self.assertEqual(ldc.archetype_of("job"), "job")

    def test_an_unknown_type_wears_what_the_archetypes_kind_wears(self) -> None:
        self.assertEqual(ldc.type_glyph("no_such_type_anywhere"),
                         ld.STRUCTURAL_GLYPHS["archetypes"])
        self.assertEqual(ldc.own_type_glyph("no_such_type_anywhere", None), "")

    def test_the_convention_outranks_the_code(self) -> None:
        stated = ldc.from_constants()
        stated = stated.__class__(**{**stated.__dict__,
                                     "class_glyphs": {**stated.class_glyphs, "anchor": "pin"}})
        self.assertEqual(ldc.type_glyph("anchor", stated), "pin")
        self.assertEqual(ldc.type_glyph("anchor"), "anchor mark")

    def test_a_pin_names_an_archetype_only_in_the_archetype_library(self) -> None:
        self.assertEqual(ldc.pinned_archetype(f"{OWNER}.archetype_anchor"), "anchor")
        self.assertEqual(ldc.pinned_archetype(f"{OWNER}.archetype_lcl_domain"), "lcl_domain")
        self.assertEqual(ldc.pinned_archetype(f"{OWNER}.registrar_boundary_index"), "")
        # A manifest declares a name without its owner; the name alone still says which.
        self.assertEqual(ldc.pinned_archetype("archetype_anchor"), "anchor")
        self.assertEqual(ldc.pinned_archetype(f"{OWNER}.archetypes_index"), "",
                         "a sandbox whose name merely begins the same is not the library")

    def test_every_kind_the_tree_draws_has_a_glyph_of_its_own(self) -> None:
        # "I want each datum doc type to have a glyph defined": every kind family the class
        # tree already gives a sprite icon has a glyph of its own, not the generic fallback.
        from micyte.state_machine.portal_shell.icon_sprite import SYMBOLS

        kinds = sorted(k for k in SYMBOLS if k.startswith("kind_"))
        self.assertGreater(len(kinds), 20)
        self.assertEqual([k for k in kinds if not ldc.own_type_glyph(k)], [])

    def test_every_type_glyph_is_counted_as_one_the_store_must_hold(self) -> None:
        lacking = ldc.undrawable(ldc.from_constants(), ld.CANONICAL_GLYPHS)
        for title in ("node tree filled", ld.SANDBOX_GLYPH):
            self.assertIn(title, lacking)
        self.assertEqual(ldc.undrawable(ldc.from_constants(), EVERY_GLYPH), [])


class AnArchetypePinWearsItsType(unittest.TestCase):
    def setUp(self) -> None:
        self.convention = ldc.from_constants()
        # A plain pin's mark: the silcrow, which is not what its branch wears (the books).
        self.mark = self.convention.member_glyphs["sources"]
        self.assertNotEqual(self.mark, self.convention.structural_glyphs["sources"])

    def test_a_new_tree_is_born_with_each_archetype_pin_in_its_type(self) -> None:
        log = _log(sources=PINS)
        self.assertEqual(_worn(log, _pin(log, "archetype_anchor")), "anchor mark")
        self.assertEqual(_worn(log, _pin(log, "archetype_local_domain_log")), "node tree")
        self.assertEqual(_worn(log, _pin(log, "archetype_lcl_domain")), "node tree filled")
        self.assertEqual(_worn(log, _pin(log, "registrar_boundary_index")), self.mark)
        self.assertEqual(cs.member_dress(log, self.convention, EVERY_GLYPH), {},
                         "born converged: nothing for the next apply to re-dress")

    def test_an_older_tree_has_each_archetype_pin_dressed_in_its_type(self) -> None:
        log = _log(sources=PINS, wear_from=BEFORE)
        self.assertEqual(_worn(log, _pin(log, "archetype_lcl_domain")), self.mark)
        dressed = cs.member_dress(log, self.convention, EVERY_GLYPH)
        # The anchor's mark is one of the canonical eleven, so even this tree was born in it.
        self.assertEqual(_worn(log, _pin(log, "archetype_anchor")), "anchor mark")
        self.assertNotIn(_pin(log, "archetype_anchor"), dressed)
        self.assertEqual(dressed.get(_pin(log, "archetype_local_domain_log")), "node tree")
        self.assertEqual(dressed.get(_pin(log, "archetype_lcl_domain")), "node tree filled")
        self.assertNotIn(_pin(log, "registrar_boundary_index"), dressed,
                         "a plain pin keeps the branch's mark")

    def test_a_tree_that_cannot_wear_the_type_follows_the_branch(self) -> None:
        log = _log(sources=PINS, wear_from=BEFORE)
        bare = cs.member_dress(log, self.convention, frozenset())
        pin = _pin(log, "archetype_lcl_domain")
        self.assertIn(bare.get(pin, _worn(log, pin)), {self.mark})

    def test_a_plain_pin_follows_the_member_mark_and_an_archetype_pin_keeps_its_type(self) -> None:
        import dataclasses

        # Pins born in the writers' old `link` (`MEMBER_GENERIC`): the member mark reaches them.
        log = _log(sources=PINS, convention=dataclasses.replace(
            self.convention, member_glyphs={"sources": "link"}))
        self.assertEqual(_worn(log, log.source_root), "books")
        moved = dataclasses.replace(
            self.convention, member_glyphs={**self.convention.member_glyphs, "sources": "square"})
        dressed = cs.member_dress(log, moved, EVERY_GLYPH)
        self.assertEqual(dressed.get(_pin(log, "registrar_boundary_index")), "square",
                         "a pin in a generic mark takes the member mark")
        self.assertNotIn(_pin(log, "archetype_lcl_domain"), dressed, "it wears its type")

    def test_the_branch_moving_leaves_its_pins_alone(self) -> None:
        import dataclasses

        log = _log(sources=PINS)
        moved = dataclasses.replace(
            self.convention, structural_glyphs={**self.convention.structural_glyphs,
                                                "sources": "square"})
        self.assertEqual(cs.member_dress(log, moved, EVERY_GLYPH), {})
        self.assertEqual(cs.dress(log, moved, EVERY_GLYPH), {log.source_root: "square"})

    def test_a_pin_born_in_the_branch_mark_is_dressed_in_the_silcrow(self) -> None:
        import dataclasses

        # A tree whose pins were dressed while `sources` lent them its own mark: each wears the
        # books its branch now wears, which is the branch's word, so the silcrow replaces it.
        born = dataclasses.replace(self.convention, member_glyphs={})
        log = _log(sources=PINS, convention=born)
        pin = _pin(log, "registrar_boundary_index")
        self.assertEqual(_worn(log, pin), "books")
        self.assertEqual(cs.member_dress(log, self.convention, EVERY_GLYPH).get(pin), "silcrow")

    def test_dress_carries_the_pins_and_the_dry_run_names_them(self) -> None:
        log = _log(sources=PINS, wear_from=BEFORE)
        wanted = cs.dress(log, self.convention, EVERY_GLYPH)
        self.assertEqual(wanted.get(_pin(log, "archetype_lcl_domain")), "node tree filled")
        said = cs._wants(log, self.convention, library=EVERY_GLYPH)
        self.assertTrue(any("filed node" in s and "'node tree filled'" in s for s in said), said)


class TheSandboxsOwnFace(unittest.TestCase):
    def test_the_default_gives_way_to_the_sandbox_mark(self) -> None:
        log = _log(identity=("Farm", ld.DEFAULT_GLYPH))
        self.assertEqual(cs.identity_dress(log, ldc.from_constants()),
                         {log.sandbox_node: ld.SANDBOX_GLYPH})

    def test_a_chosen_face_stays(self) -> None:
        log = _log(identity=("Farm", "sprout"))
        self.assertEqual(cs.identity_dress(log, ldc.from_constants()), {})
        self.assertNotIn(log.sandbox_node, cs.dress(log, ldc.from_constants(), EVERY_GLYPH))

    def test_a_tree_already_wearing_it_wants_nothing(self) -> None:
        log = _log(identity=("Farm", ld.SANDBOX_GLYPH))
        self.assertEqual(cs.identity_dress(log, ldc.from_constants()), {})

    def test_no_identity_node_no_dress(self) -> None:
        self.assertEqual(cs.identity_dress(_log(), ldc.from_constants()), {})

    def test_a_sandbox_with_a_mark_of_its_own_wears_it(self) -> None:
        for face in (ld.DEFAULT_GLYPH, ld.SANDBOX_GLYPH):
            log = _log(identity=("Registrar", face))
            self.assertEqual(
                cs.identity_dress(log, ldc.from_constants(), sandbox="registrar",
                                  library=EVERY_GLYPH),
                {log.sandbox_node: "scroll"}, face)
        log = _log(identity=("Registrar", ld.DEFAULT_GLYPH))
        self.assertEqual(cs.dress(log, ldc.from_constants(), EVERY_GLYPH,
                                  sandbox="registrar").get(log.sandbox_node), "scroll")
        self.assertTrue(any("own node wears 'circle', convention says 'scroll'" in s
                            for s in cs._wants(log, ldc.from_constants(), library=EVERY_GLYPH,
                                               sandbox="registrar")))

    def test_a_mark_nothing_draws_gives_way_to_the_sandbox_mark(self) -> None:
        log = _log(identity=("Registrar", ld.DEFAULT_GLYPH))
        self.assertEqual(cs.identity_dress(log, ldc.from_constants(), sandbox="registrar"),
                         {log.sandbox_node: ld.SANDBOX_GLYPH})

    def test_a_chosen_face_stays_on_a_sandbox_with_a_mark(self) -> None:
        log = _log(identity=("Registrar", "sprout"))
        self.assertEqual(cs.identity_dress(log, ldc.from_constants(), sandbox="registrar",
                                           library=EVERY_GLYPH), {})

    def test_a_sandbox_is_born_in_its_face(self) -> None:
        self.assertEqual(ld.sandbox_glyph("glyph", EVERY_GLYPH), "glyph mark")
        self.assertEqual(ld.sandbox_glyph("agnet", EVERY_GLYPH), "barn")
        self.assertEqual(ld.sandbox_glyph("farm", EVERY_GLYPH), ld.SANDBOX_GLYPH)
        self.assertEqual(ld.sandbox_glyph("agnet", ld.CANONICAL_GLYPHS), ld.DEFAULT_GLYPH)


class AnArchetypeWordIsFramed(unittest.TestCase):
    def test_a_word_under_archetypes_is_one_and_the_kind_is_not(self) -> None:
        log = _log(classes={"archetypes": ("job",), "datum_types": ("measure",)})
        kinds = {str(log.label_of(n)): n for n in log.children_of(log.class_root)}
        job = next(iter(log.children_of(kinds["archetypes"])))
        measure = next(iter(log.children_of(kinds["datum_types"])))
        self.assertTrue(ldc.is_archetype_word(log, job))
        self.assertFalse(ldc.is_archetype_word(log, kinds["archetypes"]))
        self.assertFalse(ldc.is_archetype_word(log, measure))

    def test_an_archetype_word_wears_its_types_glyph(self) -> None:
        log = _log(classes={"archetypes": ("job",)})
        kinds = {str(log.label_of(n)): n for n in log.children_of(log.class_root)}
        job = next(iter(log.children_of(kinds["archetypes"])))
        self.assertEqual(ldc.class_glyph(log, job, ldc.from_constants()), "wrench")
        self.assertEqual(_worn(log, job), "wrench", "and a new tree is born wearing it")
        self.assertNotIn(job, cs.dress(log, ldc.from_constants(), EVERY_GLYPH))


class APinSaysWhereItsDocumentLives(unittest.TestCase):
    def test_the_owner_the_sandbox_and_the_archetype(self) -> None:
        from micyte.tools.lcl_editor import _pin_source

        log = _log(sources=PINS)
        known = {"archetype", "registrar"}
        self.assertEqual(_pin_source(log, _pin(log, "archetype_anchor"), known),
                         {"msn": OWNER, "sandbox": "archetype", "archetype": "anchor",
                          "label": "Archetype"})
        other = _pin_source(log, _pin(log, "registrar_boundary_index"), known)
        self.assertEqual((other["sandbox"], other["archetype"]), ("registrar", ""))
        self.assertEqual(_pin_source(log, log.source_root, known), {}, "the branch is no pin")

    def test_an_archetype_pin_names_the_library_when_the_store_lists_no_sandboxes(self) -> None:
        from micyte.tools.lcl_editor import _pin_source

        log = _log(sources=PINS)
        self.assertEqual(_pin_source(log, _pin(log, "archetype_lcl_domain"), set())["sandbox"],
                         ldc.ARCHETYPE_LIBRARY_SANDBOX)


if __name__ == "__main__":
    unittest.main()
