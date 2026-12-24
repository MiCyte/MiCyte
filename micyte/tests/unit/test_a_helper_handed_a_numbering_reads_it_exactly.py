"""A helper handed a NUMBERING reads that numbering, whoever is in scope.

The field registry says where a numbering keeps a field. Asked BY NAME it takes "a numbering's
name or a sandbox token", and with an instance in scope the instance answers first, for its
sandbox of that name. Numberings and sandboxes share names: every instance keeps a core
sandbox called ``system``, and a sandbox may be made under any name. So a helper that is
handed a numbering and asks about it by name answers, under such an instance, for a sandbox
its caller never meant: a field grounded at another numbering's address, a record spelled in
it, a row folded by it.

The helpers below are handed a numbering by whoever settled it (a write verb, a provisioner,
a tool that named its document's instance). Each is held to one rule, in the configuration
that can tell: an instance in scope that keeps a sandbox NAMED as each numbering is, under
ANOTHER numbering, and one under a name that is no numbering's.

* the helper answers as it does with nobody in scope: the same rows, the same refusal;
* and the configuration can tell: asked by name instead, the answer would have been the other
  numbering's, which is a different answer.

No store and no host. The instance is a fixture: no party holds its msn.
"""

from __future__ import annotations

import contextlib
import unittest
from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

from micyte.channels import declared
from micyte.core import instance_baseline as baseline
from micyte.core.datum_documents import AuthoritativeDatumDocumentRow
from micyte.core.datum_ops import (
    archetype_class,
    bio_field,
    boolean_field,
    color_field,
    monogram_field,
    record_spec,
    refs,
    samras_deps,
    viewscope,
)
from micyte.core.datum_ops import archetype_shape as ash
from micyte.core.datum_ops import field_registry as fr
from micyte.core.datum_ops import local_domain as ld
from micyte.core.datum_ops.samras_deps import (
    MSN_SPACE_LABEL,
    SAMRAS_UNIT_LABEL,
    build_magnitude_bitstream,
)
from micyte.core.instance_scope import use_instance
from micyte.engine.documents import write as documents

HOME = "3-2-3-17-99-1-1-1-1-1"

#: The sandbox HOME keeps under each numbering's NAME speaks this numbering: never the one it
#: is named after, and always one that keeps a title at another address.
SPOKEN = {
    fr.ARCHETYPE: fr.FARM, fr.FARM: fr.SYSTEM, fr.GLYPH: fr.FARM, fr.MSL: fr.FARM,
    fr.REGISTRAR: fr.FARM, fr.SYSTEM: fr.FARM, fr.TAXONOMY: fr.REGISTRAR, fr.THEME: fr.FARM,
}
#: And HOME keeps one under a name that is no numbering's, numbered as the base is.
SHED = "shed"

#: What this file's tests claim in the process's field registry, undone when it is done.
_CLAIMS = contextlib.ExitStack()


def setUpModule() -> None:
    """What a test tells the field registry is told to the process. It is kept to this
    file's tests."""
    from micyte.core.datum_ops import field_registry

    _CLAIMS.enter_context(field_registry.instance_namespaces_isolated())


def tearDownModule() -> None:
    _CLAIMS.close()


def _row(address: str, ref: str, value: str, label: str) -> AuthoritativeDatumDocumentRow:
    return AuthoritativeDatumDocumentRow(datum_address=address,
                                         raw=[[address, ref, value], [label]])


def _anchor(*rows: AuthoritativeDatumDocumentRow) -> SimpleNamespace:
    return SimpleNamespace(rows=sorted(rows, key=lambda r: [
        int(part) for part in str(r.datum_address).split("-")]))


def _typed() -> SimpleNamespace:
    """An anchor that types something at every address a numbering keeps a title, a node id
    or an msn at, each by ANOTHER parent: so which numbering a helper reads is in its answer.

    ``3-1-2``, ``3-1-3`` and ``3-1-5`` are text of three widths; ``3-1-4`` and ``3-1-13`` are
    yes/no. The colour's and the monogram's radix is there, and their baciloids are not."""
    return _anchor(
        _row("1-1-2", "0-0-6", "256", color_field.NOMINAL_RADIX_LABEL),
        _row("1-1-7", "0-0-6", "2", "nominal-bacillete-2"),
        _row("2-1-1", "1-1-2", "64", "niu-baciloid-256-64"),
        _row("2-1-2", "1-1-2", "32", "niu-baciloid-256-32"),
        _row("2-1-3", "1-1-2", "16", "niu-baciloid-256-16"),
        _row("3-1-2", "2-1-1", "0", "a-babelette"),
        _row("3-1-3", "2-1-2", "0", "b-babelette"),
        _row("3-1-5", "2-1-3", "0", "c-babelette"),
        _row("3-1-4", "1-1-7", "0", "d-babelette"),
        _row("3-1-13", "1-1-7", "0", "e-babelette"),
    )


def _bare() -> SimpleNamespace:
    """An anchor with an msn structure and no local-domain chain."""
    unit = "0-0-1"
    return _anchor(
        _row(unit, "~", "0-0-0", SAMRAS_UNIT_LABEL),
        _row("1-1-1", unit, build_magnitude_bitstream({"1", "1-1"}), "msn-SAMRAS"),
        _row("2-0-1", "~", "1-1-1", MSN_SPACE_LABEL),
        _row("3-1-20", "2-0-1", "0", "SAMRAS-babelette-msn_id"),
    )


def _declared() -> SimpleNamespace:
    """A ``record_spec`` document that declares one record type of two fields."""
    spec = record_spec.spec_from_declaration(
        "visit", (record_spec.Field("title", "", required=True), record_spec.Field("note", "")),
        namespace=fr.FARM)
    return SimpleNamespace(rows=[
        AuthoritativeDatumDocumentRow(datum_address=address, raw=raw)
        for address, raw in record_spec.build_spec_rows(spec, "visit")])


def _raws(rows: Any) -> list:
    return [getattr(row, "raw", row) for row in rows]


class _Covers:
    """An archetype that covers nothing and says what it was asked to cover."""

    def covers(self, shape: Any) -> bool:
        return False


#: Every helper, as ``numbering -> answer``. The answer is plain data, so two can be compared.
HELPERS: dict[str, Callable[[str], Any]] = {
    "a bio's parent is the title's":
        lambda n: bio_field.title_parent_of(_typed(), namespace=n),
    "a bio is grounded":
        lambda n: (lambda rows, added: (_raws(rows), added))(
            *bio_field.grounded_bio_rows(_typed(), namespace=n)),
    "the yes/no fields an anchor types":
        lambda n: boolean_field.boolean_fields(_typed(), namespace=n),
    "a yes/no field is grounded":
        lambda n: (lambda rows, added: (_raws(rows), added))(
            *boolean_field.grounded_boolean_rows(_typed(), namespace=n, fields=("email",))),
    "the colours an anchor types":
        lambda n: color_field.color_fields(
            SimpleNamespace(rows=color_field.grounded_color_rows(
                _typed(), namespace=fr.THEME, fields=("colour",))[0]), namespace=n),
    "a colour is grounded":
        lambda n: (lambda rows, added: (_raws(rows), added))(
            *color_field.grounded_color_rows(_typed(), namespace=n, fields=("colour",))),
    "a monogram is grounded":
        lambda n: (lambda rows, added: (_raws(rows), added))(
            *monogram_field.grounded_monogram_rows(_typed(), namespace=n)),
    "whether a monogram is grounded":
        lambda n: monogram_field.grounded(SimpleNamespace(rows=monogram_field.grounded_monogram_rows(
            _typed(), namespace=fr.MSL)[0]), namespace=n),
    "a record type is declared":
        lambda n: record_spec.spec_from_declaration(
            "visit", (record_spec.Field("title", "", required=True),
                      record_spec.Field("note", "")), namespace=n),
    "a record_spec document is read":
        lambda n: record_spec.load_specs(_declared(), namespace=n),
    "an anchor is grounded for a tree":
        lambda n: (lambda rows, added: (_raws(rows), added))(
            *samras_deps.grounded_anchor_rows(_bare(), namespace=n)),
    "the markers that hold a node":
        lambda n: refs.node_ref_markers_for(n),
    "the markers of a tree's own rows":
        lambda n: ld.domain_markers_in(n),
    "a class is written as rows":
        lambda n: archetype_class.build_class_rows(
            archetype_class.ArchetypeClass(name="note", organizer="lcl", container="list",
                                           members=("note_line",)), namespace=n),
    "a viewscope is written as rows":
        lambda n: viewscope.build_viewscope_rows(
            viewscope.Viewscope(archetype="note_line", container="list",
                                slots=(viewscope.Slot("title", "text"),)), namespace=n),
    "a tree is seeded":
        lambda n: _raws(baseline.seeded_local_domain_rows(n)),
    "whether a baseline document can be provisioned":
        lambda n: [baseline.provisionable(requirement, namespace=n)
                   for requirement in baseline.BASELINE_DOCUMENTS],
    "a channel's profile is written as rows":
        lambda n: declared.channel_profile_rows(
            declared.ChannelSpec(channel_id="market", label="Market"), msn_id=HOME, namespace=n),
    "a row is folded":
        lambda n: ash.row_shape_in(
            [["4-1-1", "rf.3-1-2", "a", "rf.3-1-3", "b", "rf.3-1-5", "c", "rf.3-1-13", "d"]],
            numbering=n),
    "a marker is named":
        lambda n: [ash._field_name_in(f"rf.3-1-{k}", numbering=n) for k in (1, 2, 3, 4, 5, 13)],
    "a head is held to its archetype":
        lambda n: documents._covered(
            {"x": _Covers()},
            AuthoritativeDatumDocumentRow(
                datum_address="4-1-1", raw=[["4-1-1", "rf.3-1-2", "a", "rf.3-1-5", "c"]]),
            namespace=n, wanted="x"),
}

#: A helper whose answer is the same in every numbering there is: nothing but a name that is
#: no numbering's can tell how it reads. Each is still held to the rule, by that name.
THE_SAME_IN_EVERY_NUMBERING = {"a monogram is grounded", "whether a monogram is grounded"}


def _outcome(call: Callable[[], Any]) -> tuple:
    try:
        return ("answers", call())
    except (KeyError, ValueError) as refused:
        return ("refuses", type(refused).__name__, str(refused))


class _HomeKeepsASandboxOfEachNumberingsNameUnderAnother(unittest.TestCase):
    def setUp(self) -> None:
        self.enterContext(fr.instance_namespaces_isolated())
        for name, spoken in SPOKEN.items():
            fr.register_instance_namespace(HOME, name, spoken, source="this test")
        fr.register_instance_namespace(HOME, SHED, fr.MSL, source="this test")
        ash._field_name.cache_clear()
        self.addCleanup(ash._field_name.cache_clear)


class TheConfigurationCanTell(_HomeKeepsASandboxOfEachNumberingsNameUnderAnother):
    def test_there_is_a_sandbox_under_every_numberings_name(self) -> None:
        self.assertEqual(sorted(SPOKEN), sorted(fr.NAMESPACES))
        self.assertNotIn(SHED, fr.FIELD_ADDRESS)

    def test_by_name_the_scope_answers_for_its_sandbox_and_exactly_the_numbering_does(self) -> None:
        for numbering, spoken in SPOKEN.items():
            with self.subTest(numbering=numbering):
                own = fr.marker_in(numbering, "title")
                other = fr.marker_in(spoken, "title")
                self.assertNotEqual(own, other, "the two keep a title at one address")
                self.assertEqual(fr.marker(numbering, "title"), own, "nobody in scope")
                with use_instance(HOME):
                    self.assertEqual(fr.marker(numbering, "title"), other)
                    self.assertEqual(fr.marker_in(numbering, "title"), own)
        with use_instance(HOME):
            self.assertEqual(fr.marker(SHED, "title"), fr.marker_in(fr.MSL, "title"))


class AHelperHandedANumberingReadsIt(_HomeKeepsASandboxOfEachNumberingsNameUnderAnother):
    def test_it_answers_under_the_scope_as_it_does_with_nobody_in_scope(self) -> None:
        for said, helper in HELPERS.items():
            for numbering in (*sorted(SPOKEN), SHED):
                with self.subTest(helper=said, numbering=numbering):
                    alone = _outcome(lambda h=helper, n=numbering: h(n))
                    with use_instance(HOME):
                        scoped = _outcome(lambda h=helper, n=numbering: h(n))
                    self.assertEqual(scoped, alone)

    def test_and_the_other_numberings_answer_would_have_been_another(self) -> None:
        """What by-name reading gives under HOME is the answer for the numbering HOME's
        sandbox speaks. Were that the same answer, the test above would hold of a helper
        that reads by name."""
        for said, helper in HELPERS.items():
            if said in THE_SAME_IN_EVERY_NUMBERING:
                continue
            with self.subTest(helper=said):
                told = [numbering for numbering, spoken in SPOKEN.items()
                        if _outcome(lambda h=helper, n=numbering: h(n))
                        != _outcome(lambda h=helper, n=spoken: h(n))]
                self.assertTrue(told, "no numbering here tells this helper's two readings apart")
                self.assertTrue(
                    any(_outcome(lambda h=helper, n=numbering: h(n))[0] == "answers"
                        for numbering in told),
                    "every numbering that could tell is refused: nothing is compared")

    def test_some_helpers_answer_alike_in_every_numbering_and_are_told_by_a_name(self) -> None:
        for said in sorted(THE_SAME_IN_EVERY_NUMBERING):
            helper = HELPERS[said]
            with self.subTest(helper=said):
                answers = {repr(_outcome(lambda h=helper, n=numbering: h(n)))
                           for numbering in SPOKEN}
                self.assertEqual(len(answers), 1, "it no longer answers alike: move it up")
                self.assertNotEqual(_outcome(lambda h=helper: h(SHED)),
                                    _outcome(lambda h=helper: h(fr.MSL)),
                                    "a name that is no numbering's is read as the base")

    def test_a_name_that_is_no_numbering_is_never_read_as_the_sandbox_of_that_name(self) -> None:
        for said, helper in HELPERS.items():
            with self.subTest(helper=said):
                as_the_base = _outcome(lambda h=helper: h(fr.MSL))
                with use_instance(HOME):
                    by_its_name = _outcome(lambda h=helper: h(SHED))
                if as_the_base[0] == "answers":
                    self.assertNotEqual(by_its_name, as_the_base)


class TheFoldsTwoDoors(_HomeKeepsASandboxOfEachNumberingsNameUnderAnother):
    HEAD = [["4-1-1", "rf.3-1-2", "a", "rf.3-1-3", "b", "rf.3-1-5", "c", "rf.3-1-13", "d"]]

    def test_with_nobody_in_scope_the_two_doors_fold_alike_in_every_numbering(self) -> None:
        for numbering in sorted(fr.NAMESPACES):
            with self.subTest(numbering=numbering):
                self.assertEqual(ash.row_shape(self.HEAD, sandbox=numbering),
                                 ash.row_shape_in(self.HEAD, numbering=numbering))

    def test_under_the_scope_the_by_name_door_folds_for_the_sandbox(self) -> None:
        for numbering, spoken in SPOKEN.items():
            with self.subTest(numbering=numbering):
                own = ash.row_shape_in(self.HEAD, numbering=numbering)
                other = ash.row_shape_in(self.HEAD, numbering=spoken)
                self.assertNotEqual(own, other)
                with use_instance(HOME):
                    self.assertEqual(ash.row_shape(self.HEAD, sandbox=numbering), other)
                    self.assertEqual(ash.row_shape_in(self.HEAD, numbering=numbering), own)

    def test_the_exact_doors_memo_is_not_keyed_on_who_is_in_scope(self) -> None:
        ash._field_name.cache_clear()
        with use_instance(HOME):
            first = ash._field_name_in("rf.3-1-5", numbering=fr.SYSTEM)
        held = ash._field_name_in.cache_info().currsize
        self.assertEqual(ash._field_name_in("rf.3-1-5", numbering=fr.SYSTEM), first)
        self.assertEqual(first, "title")
        self.assertEqual(ash._field_name_in.cache_info().currsize, held, "one answer, held once")

    def test_clearing_the_by_name_memo_clears_the_exact_one(self) -> None:
        ash._field_name_in("rf.3-1-5", numbering=fr.SYSTEM)
        self.assertTrue(ash._field_name_in.cache_info().currsize)
        ash._field_name.cache_clear()
        self.assertEqual(ash._field_name_in.cache_info().currsize, 0)

    def test_a_blank_and_a_name_that_is_no_numbering_fold_to_the_unresolved_form(self) -> None:
        for numbering in ("", SHED):
            with self.subTest(numbering=numbering), use_instance(HOME):
                self.assertEqual(ash._field_name_in("rf.3-1-5", numbering=numbering), "<3-1-5>")
        with use_instance(HOME):
            self.assertEqual(ash._field_name("rf.3-1-5", sandbox=SHED),
                             fr.field_at_in(fr.MSL, "3-1-5") or "<3-1-5>",
                             "by name, the sandbox of that name answers")


class ATreesMarkersHaveTwoDoors(_HomeKeepsASandboxOfEachNumberingsNameUnderAnother):
    def test_by_name_for_a_sandbox_and_exactly_for_a_numbering(self) -> None:
        farm, registrar = ld.domain_markers_in(fr.FARM), ld.domain_markers_in(fr.REGISTRAR)
        self.assertNotEqual(farm, registrar)
        self.assertEqual(ld.domain_markers(fr.REGISTRAR), registrar, "nobody in scope")
        with use_instance(HOME):
            self.assertEqual(ld.domain_markers(fr.REGISTRAR), farm, "HOME's sandbox of that name")
            self.assertEqual(ld.domain_markers_in(fr.REGISTRAR), registrar)
            self.assertEqual(ld.domain_markers(SHED), ld.domain_markers_in(fr.MSL))
            with self.assertRaisesRegex(ValueError, "the shed namespace cannot express"):
                ld.domain_markers_in(SHED)


class TheMarkersThatHoldANode(unittest.TestCase):
    def test_a_field_a_numbering_does_not_define_is_no_marker(self) -> None:
        self.assertEqual(refs.node_ref_markers_for(fr.REGISTRAR),
                         frozenset({fr.marker_in(fr.REGISTRAR, "lcl_id")}))
        self.assertEqual(refs.node_ref_markers_for(fr.FARM), frozenset({
            fr.marker_in(fr.FARM, "txa_id"), fr.marker_in(fr.FARM, "lcl_id")}))

    def test_a_name_that_is_no_numbering_is_refused_not_answered_with_nothing(self) -> None:
        with self.assertRaises(KeyError) as refused:
            refs.node_ref_markers_for(SHED)
        self.assertEqual(refused.exception.args, ("'shed' is not a numbering",))


if __name__ == "__main__":
    unittest.main()
