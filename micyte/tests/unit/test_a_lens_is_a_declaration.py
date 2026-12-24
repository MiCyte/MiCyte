"""A lens is a declaration, not a class edited into base.py (2026-11-25).

``micyte/state_machine/lens/lenses.json`` declares every lens as steps from the closed set in
``micyte/core/datum_ops/lens_transforms.py``. The eight classes it replaced were recorded
first: ``data/lens_golden.json`` holds what each answered for every vector (and the label
lens, ``local_domain.lens``, beside them), the registry's resolution over every binding axis,
and its catalog. The declared lenses must give the same answers, apart from the differences
named below, each with its reason.
"""

from __future__ import annotations

import ast
import copy
import json
import unittest
from pathlib import Path

from micyte.core.datum_ops.local_domain import lens as label_lens
from micyte.state_machine.lens import (
    DEFAULT_DATUM_LENS_REGISTRY,
    DatumLensRegistry,
    LensDeclarationError,
    declarations_document,
    declared_lenses,
    lenses_of,
)
from micyte.ui import lenses as lens_script
from micyte.ui.manifest import PORTAL_SHELL_MODULE_CONTRACTS

GOLDEN = json.loads((Path(__file__).with_name("data") / "lens_golden.json").read_text(encoding="utf-8"))
LENS_PACKAGE = Path(__file__).resolve().parents[2] / "state_machine" / "lens"

#: Where a declared lens deliberately answers differently from the class it replaced. Every
#: one is a digit outside ASCII. ``str.isdigit`` accepted them, so ``"²"`` reached an
#: ``int()`` that refuses it and the price lens RAISED; ``"٣"`` was stored as 300 cents. A
#: node address or a price this system stores is written in ASCII digits.
DIFFERENCES = {
    ("numeric_hyphen", "validate", "\u0661-\u0662"): ["numeric_hyphen_invalid"],
    ("numeric_hyphen", "validate", "\u00b2"): ["numeric_hyphen_invalid"],
    ("numeric_hyphen", "validate", "\u0663"): ["numeric_hyphen_invalid"],
    ("fiat_cents", "encode", "\u00b2"): "\u00b2",              # the class raised ValueError
    ("fiat_cents", "validate", "\u00b2"): ["price_invalid"],   # the class raised ValueError
    ("fiat_cents", "encode", "\u0663"): "\u0663",              # the class stored "300"
    ("fiat_cents", "validate", "\u0663"): ["price_invalid"],
}

#: Lenses declared after the recording, each with its reason. The recording is of the classes
#: the declarations replaced, so a lens added since is not in it and must be named here.
ADDED_LENSES = {
    # 2026-11-29: a colour, three base-256 digits (`color_field`), read as #rrggbb.
    "color_hex": {"families": ["color_babelette"], "value_kinds": [],
                  "overlays": ["color_babelette"]},
    # 2026-11-30: a monogram, three base-256 digits (`monogram_field`), read as characters.
    "monogram_text": {"families": ["monogram_babelette"], "value_kinds": [],
                      "overlays": ["monogram_babelette"]},
}

CORRECTED_DESCRIPTIONS = {
    "numeric_hyphen": "Checks a SAMRAS/HOPS node address is digit groups joined by hyphens: <a>-<b>-<c>.",
    "samras_title": "Collapses spaces and upper-cases a title on save; a title must be ASCII.",
}


def _answer(fn, value):
    try:
        out = fn(value)
    except Exception as exc:  # a crash is an answer; the recording holds the classes' crashes
        return {"raises": type(exc).__name__}
    return list(out) if isinstance(out, tuple) else out


class TheDeclaredLensesAnswerAsTheClassesDid(unittest.TestCase):
    def test_every_vector_through_every_lens(self) -> None:
        differing = {}
        for lens_id, entries in GOLDEN["lenses"].items():
            lens = DEFAULT_DATUM_LENS_REGISTRY.lens_by_id(lens_id)
            self.assertIsNotNone(lens, lens_id)
            ops = {"decode": lens.decode, "encode": lens.encode, "validate": lens.validate_display}
            for entry in entries:
                for op, fn in ops.items():
                    if op in entry and _answer(fn, entry["input"]) != entry[op]:
                        differing[(lens_id, op, entry["input"])] = _answer(fn, entry["input"])
        self.assertEqual(differing, DIFFERENCES)

    def test_local_domain_lens_is_the_label_lens(self) -> None:
        declared = DEFAULT_DATUM_LENS_REGISTRY.lens_by_id("label")
        for entry in GOLDEN["lenses"]["label"]:
            with self.subTest(value=entry["input"]):
                self.assertEqual(label_lens(entry["input"]), entry["decode"])
                self.assertEqual(declared.decode(entry["input"]), entry["decode"])

    def test_the_registry_resolves_as_it_did(self) -> None:
        """Identically, except that a flag may now name ``label``: a lens of that id exists."""
        for family, overlay, kind, flag, enabled, *recorded in GOLDEN["resolve"]:
            r = DEFAULT_DATUM_LENS_REGISTRY.resolve(
                recognized_family=family, overlay_kind=overlay, primary_value_kind=kind,
                flag_lens_id=flag, enabled_lens_ids=enabled)
            expected = ["label", "hyphae_flag", "label"] if flag == "label" else recorded
            with self.subTest(family=family, overlay=overlay, kind=kind, flag=flag, enabled=enabled):
                self.assertEqual([r.lens_id, r.matched_on, r.token], expected)

    def test_the_catalog_is_unchanged_but_for_two_descriptions(self) -> None:
        """The toggles an instance is offered: an always-on lens (identity, label) is not one.
        Two descriptions said what their lens does not do: ``samras_title`` decoded nothing (it
        collapses spaces and upper-cases on save) and ``numeric_hyphen`` rendered nothing (it
        checks digit groups)."""
        recorded = copy.deepcopy(GOLDEN["catalog"])
        for entry in recorded:
            entry["description"] = CORRECTED_DESCRIPTIONS.get(entry["lens_id"], entry["description"])
        catalog = DEFAULT_DATUM_LENS_REGISTRY.catalog()
        self.assertEqual([e for e in catalog if e["lens_id"] not in ADDED_LENSES], recorded)
        self.assertEqual({e["lens_id"]: e["bindings"] for e in catalog
                          if e["lens_id"] in ADDED_LENSES}, ADDED_LENSES)


class ADeclarationIsRefusedByName(unittest.TestCase):
    def _refused(self, mutate, fragment: str) -> None:
        document = copy.deepcopy(declarations_document())
        mutate(document)
        with self.assertRaises(LensDeclarationError) as caught:
            lenses_of(document)
        self.assertIn(fragment, str(caught.exception))

    def _lens(self, document, lens_id):
        return next(d for d in document["lenses"] if d["lens_id"] == lens_id)

    def test_a_step_outside_the_closed_set(self) -> None:
        self._refused(lambda d: self._lens(d, "fiat_cents")["decode"].append("eval"), "'eval'")

    def test_a_parameter_a_step_does_not_take_or_lacks(self) -> None:
        self._refused(lambda d: self._lens(d, "trimmed_string")["decode"].append(["upper", "x"]),
                      "['upper', 'x']")
        self._refused(lambda d: self._lens(d, "trimmed_string")["decode"].append("default"),
                      "'default'")

    def test_a_check_outside_the_closed_set_or_without_its_value(self) -> None:
        self._refused(lambda d: self._lens(d, "email_address")["validate"]["checks"].append(
            {"check": "regex", "issue": "x"}), "'regex'")
        self._refused(lambda d: self._lens(d, "secret_reference")["validate"]["checks"][1].pop("value"),
                      "needs a value")
        self._refused(lambda d: self._lens(d, "email_address")["validate"]["checks"][0].pop("issue"),
                      "names no issue code")

    def test_a_lens_declared_twice_or_a_binding_claimed_twice(self) -> None:
        self._refused(lambda d: d["lenses"].append(copy.deepcopy(self._lens(d, "label"))),
                      "'label' is declared twice")
        self._refused(lambda d: self._lens(d, "trimmed_string")["bindings"]["families"].append("samras"),
                      "'samras' is bound to both")

    def test_one_fallback(self) -> None:
        self._refused(lambda d: self._lens(d, "identity").pop("fallback"), "exactly one fallback")
        self._refused(lambda d: self._lens(d, "label").update(fallback=True), "exactly one fallback")

    def test_a_presentation_it_does_not_know(self) -> None:
        self._refused(lambda d: self._lens(d, "label").update(presents="date"), "'date'")

    def test_a_schema_an_id_and_a_binding_kind_it_does_not_know(self) -> None:
        self._refused(lambda d: d.update(schema="lenses.v0"), "'lenses.v0'")
        self._refused(lambda d: self._lens(d, "label").update(lens_id="Label"), "'Label'")
        self._refused(lambda d: self._lens(d, "label")["bindings"].update(columns=["x"]), "['columns']")


class ALensIsAnEntryNotAClass(unittest.TestCase):
    def test_a_new_lens_is_bound_from_its_declaration_alone(self) -> None:
        document = copy.deepcopy(declarations_document())
        document["lenses"].append({
            "lens_id": "shout", "label": "Shout", "description": "Upper case.",
            "decode": ["text", "upper"], "encode": ["text", "lower"],
            "validate": {"steps": ["text"], "checks": [{"check": "required", "issue": "shout_required"}]},
            "bindings": {"families": [], "overlays": [], "value_kinds": ["shout_text"]}})
        registry = DatumLensRegistry(lenses_of(document))
        resolution = registry.resolve(primary_value_kind="shout_text")
        self.assertEqual((resolution.lens_id, resolution.lens.decode(" hi ")), ("shout", "HI"))
        self.assertEqual(resolution.lens.validate_display("  "), ("shout_required",))
        self.assertIn("shout", [entry["lens_id"] for entry in registry.catalog()])

    def test_no_lens_class_is_left(self) -> None:
        """``base.py`` holds the contract and nothing else; the one implementation is
        ``DeclaredLens``."""
        classes = {}
        for path in LENS_PACKAGE.glob("*.py"):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.ClassDef):
                    classes[node.name] = path.name
        self.assertEqual({name for name, file in classes.items() if file == "base.py"}, {"Lens"})
        self.assertTrue({"Lens", "DeclaredLens"} <= set(classes))
        self.assertFalse([name for name in classes if name.endswith("Lens")
                          and name not in ("Lens", "DeclaredLens")])

    def test_an_always_on_lens_is_never_turned_off(self) -> None:
        r = DEFAULT_DATUM_LENS_REGISTRY.resolve(flag_lens_id="label", enabled_lens_ids=[])
        self.assertEqual((r.lens_id, r.matched_on), ("label", "hyphae_flag"))


class ANumberReadsApartFromAName(unittest.TestCase):
    """The operator (2026-11-26): a lens may show a value and a name alike, "but this
    distinction is very important". What a display reads as is declared per lens, or read
    from the value where only the value can say."""

    def _lens(self, lens_id):
        return next(lens for lens in declared_lenses() if lens.lens_id == lens_id)

    def test_a_price_and_an_address_are_numbers_and_a_title_is_a_name(self) -> None:
        self.assertEqual(self._lens("fiat_cents").reads_as("$4.50"), "number")
        self.assertEqual(self._lens("numeric_hyphen").reads_as("1-2-1"), "number")
        self.assertEqual(self._lens("binary_text").reads_as("42"), "nominal")
        self.assertEqual(self._lens("trimmed_string").reads_as("7"), "nominal")

    def test_the_label_lens_and_the_passthrough_ask_the_value(self) -> None:
        for lens_id in ("label", "identity"):
            lens = self._lens(lens_id)
            for shown in ("42", " 42 ", "-7", "3.25", "1-2-10"):
                self.assertEqual(lens.reads_as(shown), "number", (lens_id, shown))
            for shown in ("Lawn Care", "route_42", "42a", "", "\u00b2", "4.", "1--2", "-1-2"):
                self.assertEqual(lens.reads_as(shown), "nominal", (lens_id, shown))

    def test_every_lens_declares_what_it_presents(self) -> None:
        for declaration in declarations_document()["lenses"]:
            self.assertIn(declaration.get("presents"), ("number", "nominal", "as_read"),
                          declaration["lens_id"])


class TheBrowserCarriesTheSameDeclarations(unittest.TestCase):
    def test_the_scripts_block_is_the_json_file(self) -> None:
        script = lens_script.SCRIPT.read_text(encoding="utf-8")
        self.assertEqual(lens_script.rendered(script, declarations_document()), script,
                         "run python -m micyte.ui.lenses --write")
        self.assertEqual(lens_script.main(["--check"]), 0)

    def test_the_runner_loads_before_every_renderer(self) -> None:
        first = PORTAL_SHELL_MODULE_CONTRACTS[0]
        self.assertEqual((first["module_id"], first["file"], first["load_phase"]),
                         ("lens", "v2_portal_lens.js", "startup_critical"))
        self.assertEqual(first["exports"][0]["global"], "MyCiteLens")


if __name__ == "__main__":
    unittest.main()
