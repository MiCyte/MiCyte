"""A numbering NAMED is read exactly (``field_registry.address_in`` and the lookups beside it).

The field registry says where a numbering keeps a field. Its by-name lookups (``address``,
``marker``, ``markers_for``, ``writable_fields``, ``field_at``, ``fields``, ``has_field``,
``field_state_at``) take "a numbering's name or a sandbox
token", and with an instance in scope the instance answers first, for a sandbox of that name.
That is what a caller holding a sandbox wants. It is wrong for a caller that has already
settled which numbering it means, because numberings and sandboxes share names: an instance
may keep a sandbox called ``glyph`` that is numbered as the base is, and then the glyph
numbering, asked for by name under that instance, was answered with the base's.

Held here, with no store and no host:

* by name, the instance in scope answers for its sandbox of that name; named exactly, the
  numbering answers whoever is in scope;
* a name that is no numbering is refused by the exact lookups, though the instance in scope
  keeps a sandbox called it;
* wherever a name has one reading the two agree: every field of every numbering, a field a
  numbering only reserves, and a field it neither defines nor reserves; and each of the eight
  by-name lookups has an exact twin, of which that is true;
* a drawing and a palette are spelled in the glyph and the theme numbering wherever they are
  kept: their codecs name the numbering they mean, and read a drawing back as a drawing under
  an instance whose ``glyph`` and ``theme`` sandboxes are numbered as the base is.

The instance is a fixture: no party holds its msn.
"""

from __future__ import annotations

import contextlib
import unittest

from micyte.core.datum_documents import AuthoritativeDatumDocumentRow
from micyte.core.datum_ops import field_registry as fr
from micyte.core.datum_ops import glyph as gl
from micyte.core.datum_ops import theme as palette
from micyte.core.instance_scope import use_instance

HOME = "3-2-3-17-99-1-1-1-1-1"


#: What this file's tests claim in the process's field registry, undone when it is done.
_CLAIMS = contextlib.ExitStack()


def setUpModule() -> None:
    """What a test tells the field registry is told to the process: a store made here says
    which numbering each of its sandboxes speaks. It is kept to this file's tests."""
    from micyte.core.datum_ops import field_registry

    _CLAIMS.enter_context(field_registry.instance_namespaces_isolated())


def tearDownModule() -> None:
    _CLAIMS.close()


def _defined(numbering: str) -> list[str]:
    return sorted({*fr.FIELD_ADDRESS[numbering], *fr.EXTRA_FIELDS.get(numbering, {})})


def _only_reserved(numbering: str) -> list[str]:
    return sorted(set(fr.RESERVED_NEW_FIELDS.get(numbering, {})) - set(_defined(numbering)))


class _AnInstanceWhoseSandboxesAreNumberedAsTheBaseIs(unittest.TestCase):
    """It keeps a ``glyph``, a ``theme`` and a ``shed``, each numbered as the base is."""

    def setUp(self) -> None:
        self.enterContext(fr.instance_namespaces_isolated())
        for sandbox in ("glyph", "theme", "shed"):
            fr.register_instance_namespace(HOME, sandbox, fr.MSL, source="this test")


class ByNameAndExactly(_AnInstanceWhoseSandboxesAreNumberedAsTheBaseIs):
    def test_by_name_the_instance_in_scope_answers_for_its_sandbox(self) -> None:
        drawn, based = (fr.FIELD_ADDRESS[n]["nominal"] for n in (fr.GLYPH, fr.MSL))
        self.assertNotEqual(drawn, based, "the two numberings keep it at different addresses")
        self.assertEqual(fr.address("glyph", "nominal"), drawn, "nobody in scope: the numbering")
        with use_instance(HOME):
            self.assertEqual(fr.address("glyph", "nominal"), based)
            self.assertEqual(fr.marker("glyph", "nominal"), "rf." + based)
            with self.assertRaises(KeyError):
                fr.address("glyph", "grid_point")   # the base keeps no grid point

    def test_named_exactly_the_numbering_answers_whoever_is_in_scope(self) -> None:
        table = fr.FIELD_ADDRESS[fr.GLYPH]
        wanted = ("grid_point", "length", "nominal")

        def asked() -> tuple:
            return (fr.address_in(fr.GLYPH, "grid_point"), fr.marker_in(fr.GLYPH, "nominal"),
                    fr.markers_in(fr.GLYPH, wanted), fr.writable_fields_in(fr.GLYPH))

        exact = (table["grid_point"], "rf." + table["nominal"],
                 {field: "rf." + table[field] for field in wanted},
                 frozenset(_defined(fr.GLYPH)))
        self.assertEqual(asked(), exact)
        with use_instance(HOME):
            self.assertEqual(asked(), exact)

    def test_a_name_that_is_no_numbering_is_refused_though_a_sandbox_is_called_it(self) -> None:
        with use_instance(HOME):
            self.assertEqual(fr.address("shed", "title"), fr.FIELD_ADDRESS[fr.MSL]["title"],
                             "by name, the sandbox answers")
            for lookup in (lambda: fr.address_in("shed", "title"),
                           lambda: fr.marker_in("shed", "title"),
                           lambda: fr.markers_in("shed", ("title",)),
                           lambda: fr.markers_in("shed", ()),
                           lambda: fr.writable_fields_in("shed")):
                with self.assertRaises(KeyError) as refused:
                    lookup()
                self.assertEqual(refused.exception.args, ("'shed' is not a numbering",))
        for blank in ("", None):
            with self.subTest(numbering=blank), self.assertRaises(KeyError):
                fr.address_in(blank, "title")

    def test_what_an_address_names_is_read_both_ways_too(self) -> None:
        """The other four lookups: which field an address is, which fields there are, whether
        one is defined, and what state a reserved one is in."""
        drawn, based = fr.FIELD_ADDRESS[fr.GLYPH], fr.FIELD_ADDRESS[fr.MSL]
        point = drawn["grid_point"]
        self.assertNotIn("grid_point", based, "the base keeps no grid point")
        only_based = sorted(set(based) - set(drawn))[0]

        def exactly() -> tuple:
            return (fr.field_at_in(fr.GLYPH, point), fr.field_at_in(fr.GLYPH, "rf." + point),
                    fr.fields_in(fr.GLYPH), fr.has_field_in(fr.GLYPH, "grid_point"),
                    fr.has_field_in(fr.GLYPH, only_based))

        named = ("grid_point", "grid_point", frozenset(drawn), True, False)
        self.assertEqual(exactly(), named)
        with use_instance(HOME):
            self.assertEqual(exactly(), named, "the numbering, whoever is in scope")
            self.assertEqual(fr.field_at("glyph", point), fr.field_at_in(fr.MSL, point),
                             "by name, HOME's sandbox of that name")
            self.assertEqual(fr.fields("glyph"), frozenset(based))
            self.assertFalse(fr.has_field("glyph", "grid_point"))
            self.assertTrue(fr.has_field("glyph", only_based))

    def test_the_other_four_refuse_a_name_that_is_no_numbering(self) -> None:
        with use_instance(HOME):
            self.assertEqual(fr.fields("shed"), fr.fields_in(fr.MSL), "by name, the sandbox answers")
            for lookup in (lambda: fr.field_at_in("shed", "3-1-3"),
                           lambda: fr.fields_in("shed"),
                           lambda: fr.has_field_in("shed", "title"),
                           lambda: fr.field_state_in("shed", "price", grounded=())):
                with self.assertRaises(KeyError) as refused:
                    lookup()
                self.assertEqual(refused.exception.args, ("'shed' is not a numbering",))


class WhereANameHasOneReadingTheTwoAgree(unittest.TestCase):
    def test_every_field_of_every_numbering(self) -> None:
        self.assertEqual(sorted(fr.FIELD_ADDRESS), sorted(fr.NAMESPACES))
        for numbering in sorted(fr.NAMESPACES):
            fields = _defined(numbering)
            with self.subTest(numbering=numbering):
                self.assertTrue(fields)
                for field in fields:
                    self.assertEqual(fr.address_in(numbering, field), fr.address(numbering, field))
                    self.assertEqual(fr.marker_in(numbering, field),
                                     "rf." + fr.address_in(numbering, field))
                    self.assertEqual(fr.marker(numbering, field), fr.marker_in(numbering, field))
                self.assertEqual(fr.markers_in(numbering, fields),
                                 {field: fr.marker_in(numbering, field) for field in fields})
                self.assertEqual(fr.markers_for(numbering, fields),
                                 fr.markers_in(numbering, fields))
                self.assertEqual(fr.writable_fields_in(numbering), frozenset(fields))
                self.assertEqual(fr.writable_fields(numbering), frozenset(fields))
                self.assertEqual(fr.fields_in(numbering), frozenset(fr.FIELD_ADDRESS[numbering]))
                self.assertEqual(fr.fields(numbering), fr.fields_in(numbering))
                for field in (*fields, *_only_reserved(numbering)[:3], "no_such_field"):
                    self.assertEqual(fr.has_field_in(numbering, field), fr.has_field(numbering, field))
                    self.assertEqual(fr.has_field_in(numbering, field), field in fields)

    def test_every_address_of_every_numbering_names_the_same_field_both_ways(self) -> None:
        for numbering in sorted(fr.NAMESPACES):
            tables = (fr.FIELD_ADDRESS[numbering], fr.EXTRA_FIELDS.get(numbering, {}),
                      fr.RESERVED_NEW_FIELDS.get(numbering, {}))
            addresses = sorted({address for table in tables for address in table.values()})
            with self.subTest(numbering=numbering):
                self.assertTrue(addresses)
                for address in (*addresses, "9-9-9"):
                    for spelled in (address, "rf." + address, "ref." + address):
                        named = fr.field_at_in(numbering, spelled)
                        self.assertEqual(fr.field_at(numbering, spelled), named)
                        self.assertEqual(named is None, address == "9-9-9")
                    if address != "9-9-9":
                        self.assertIn(address, [table[named] for table in tables if named in table])

    def test_the_state_of_a_reserved_field_is_the_same_both_ways(self) -> None:
        seen = set()
        for numbering in sorted(fr.NAMESPACES):
            for field, address in sorted(fr.RESERVED_NEW_FIELDS.get(numbering, {}).items())[:6]:
                for grounded in ((), (address,), ("rf." + address,)):
                    for referenced in ((), (address,)):
                        with self.subTest(numbering=numbering, field=field, grounded=grounded,
                                          referenced=referenced):
                            state = fr.field_state_in(numbering, field, grounded=grounded,
                                                      referenced=referenced)
                            self.assertEqual(fr.field_state_at(
                                numbering, field, grounded=grounded, referenced=referenced), state)
                            seen.add(state[0])
            with self.subTest(numbering=numbering):
                self.assertEqual(fr.field_state_in(numbering, "no_such_field", grounded=()),
                                 fr.field_state_at(numbering, "no_such_field", grounded=()))
        self.assertGreaterEqual(len(seen), 3, f"only {sorted(seen)}: the states are not told apart")

    def test_a_field_a_numbering_only_reserves_is_spelled_by_its_reservation(self) -> None:
        for numbering in sorted(fr.NAMESPACES):
            for field in _only_reserved(numbering)[:3]:
                with self.subTest(numbering=numbering, field=field):
                    held = "rf." + fr.RESERVED_NEW_FIELDS[numbering][field]
                    self.assertEqual(fr.markers_in(numbering, (field,)), {field: held})
                    self.assertEqual(fr.markers_for(numbering, (field,)), {field: held})
                    for lookup in (fr.markers_in, fr.markers_for):
                        with self.assertRaises(KeyError) as refused:
                            lookup(numbering, (field,), reserved=False)
                        self.assertEqual(refused.exception.args, (field,),
                                         "the field is named, for the caller to refuse by")
                    with self.assertRaises(KeyError):
                        fr.address_in(numbering, field)

    def test_a_field_neither_defined_nor_reserved_is_refused_by_name(self) -> None:
        for lookup in (fr.markers_in, fr.markers_for):
            with self.subTest(lookup=lookup.__name__), self.assertRaises(KeyError) as refused:
                lookup(fr.MSL, ("title", "no_such_field"))
            self.assertEqual(refused.exception.args, ("no_such_field",))
        with self.assertRaises(KeyError) as refused:
            fr.address_in(fr.MSL, "no_such_field")
        self.assertEqual(refused.exception.args,
                         ("field 'no_such_field' is not defined for namespace 'msl'",))


class TheCodecsNameTheNumberingTheyMean(_AnInstanceWhoseSandboxesAreNumberedAsTheBaseIs):
    def test_a_drawing_is_spelled_in_the_glyph_numbering_wherever_it_is_kept(self) -> None:
        table = fr.FIELD_ADDRESS[fr.GLYPH]
        spelled = {"point": "rf." + table["grid_point"], "length": "rf." + table["length"],
                   "flag": "rf." + table["nominal"]}
        glyph = gl.glyph_from_path_data(["M 10 10 L 200 200 L 10 200 Z"], fills=[True])
        rows = gl.rows_of(glyph)
        self.assertEqual(gl.markers(), spelled)
        with use_instance(HOME):
            self.assertEqual(gl.markers(), spelled)
            self.assertEqual(gl.rows_of(glyph), rows)
            self.assertEqual(gl.glyph_of([
                AuthoritativeDatumDocumentRow(datum_address=str(raw[0][0]), raw=raw)
                for raw in rows]), glyph)

    def test_a_palette_is_spelled_in_the_theme_numbering_wherever_it_is_kept(self) -> None:
        spelled = "rf." + fr.FIELD_ADDRESS[fr.THEME]["colour"]
        theme = palette.Theme((("paper", "#f0eedc"), ("ink", "#464646")))
        rows = palette.rows_of(theme)
        self.assertEqual(palette.marker(), spelled)
        with use_instance(HOME):
            self.assertEqual(palette.marker(), spelled)
            self.assertEqual(palette.rows_of(theme), rows)
            self.assertEqual(palette.theme_of(rows), theme)

    def test_a_codec_handed_a_name_that_is_no_numbering_is_refused(self) -> None:
        with use_instance(HOME):
            for codec in (gl.markers, palette.marker):
                with self.subTest(codec=codec.__module__), self.assertRaises(KeyError):
                    codec("shed")


if __name__ == "__main__":
    unittest.main()
