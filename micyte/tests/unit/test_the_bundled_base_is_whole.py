"""The base this package ships is one table: whole, in order, and the same on every machine.

``docs/standards/mpi/msl.md`` §2 fixes a base datum's address for good once it is
published. What these hold, of the table in ``micyte/core/msl/base.json``:

- it reads, and a table that is not whole is refused by name rather than read in part;
- its hash covers its rows and nothing else, so a cite's check is the same wherever the
  package is installed, and a store keyed by content files the library under that hash;
- **the table does not change by accident.** Its hash is written here. A change to a row
  turns this red, and the person changing it says so by changing the line below. Once the
  base is published that line may only move with a new version that adds rows;
- where the package's own theme library already fixed an address, the base agrees with it.
"""

from __future__ import annotations

import contextlib
import copy
import json
import os
import unittest
from pathlib import Path
from unittest import mock

from micyte.core import msl
from micyte.core.mpi import check_of
from micyte.core.mpi.paths import format_check

#: The table as it stands: its version and status, and the hash of its rows.
#:
#: Moved once while a draft (2026-12-09), which a draft may: the Localitor id left an address
#: the field registry had already given to another field, and the whole number and the name
#: went to the addresses the archetype library holds them at
#: (``test_the_base_is_a_numbering_the_registry_knows`` holds both rules now).
#:
#: Moved again while a draft (2026-12-11): the second tree an instance kept of itself was
#: withdrawn, and its structure, its space and its id with it. An instance's own tree is
#: its system sandbox's local domain, so an address inside it is an ``lcl_id``
#: (``docs/standards/mpi/system-tree.md``). The three addresses are listed as withdrawn
#: and are given to nothing else; a store made from the earlier draft is another base.
#:
#: Moved a third time while a draft (2026-12-25), to say what its names say. A temperature
#: rode the same quantity as a whole number; it is vibrations of hydrogen in one second, on
#: a thirteenth rudiment. The row a moment rides was labelled ``second`` and sits on the
#: time POSITION; it is ``utc-second``, and the second as a length of time is a row of its
#: own on the time UNIT. No address moved and no field's meaning changed. A store made from
#: the earlier draft is another base (``docs/standards/mpi/msl.md`` §7).
HELD = (0, "draft", "sha256:00d026c10bdf762d8849e5d575c1980437805a385e749fdcfb2551f7183149a3")
WITHDRAWN = ("1-1-11", "2-0-7", "3-1-72")

FILE = Path(msl.__file__).with_name("base.json")


#: What this file's tests claim in the process's field registry, undone when it is done.
_CLAIMS = contextlib.ExitStack()


def setUpModule() -> None:
    """What a test tells the field registry is told to the process: a store made here says
    which numbering each of its sandboxes speaks. It is kept to this file's tests."""
    from micyte.core.datum_ops import field_registry

    _CLAIMS.enter_context(field_registry.instance_namespaces_isolated())


def tearDownModule() -> None:
    _CLAIMS.close()


def _table() -> dict:
    return json.loads(FILE.read_text(encoding="utf-8"))


class TheTable(unittest.TestCase):
    def test_it_is_the_table_this_test_holds(self) -> None:
        base = msl.load_base()
        self.assertEqual((base.version, base.status, msl.version_hash(base)), HELD)
        self.assertEqual(format_check(check_of(HELD[2])), HELD[2].split(":")[1][:8])

    def test_a_field_is_asked_for_by_name_and_a_wrong_name_is_an_error(self) -> None:
        base = msl.load_base()
        for name, address in base.fields.items():
            self.assertEqual(base.field(name), address)
            self.assertEqual(base.marker(name), "rf." + address)
            self.assertEqual(base.field_at(base.marker(name)), name)
        with self.assertRaises(msl.BaseError):
            base.field("temperatur")
        self.assertEqual(base.field_at("rf.9-9-9"), "")

    def test_every_row_stands_on_a_row_of_a_lower_layer(self) -> None:
        base = msl.load_base()
        layer = {row.address: int(row.address.split("-")[0]) for row in base.rows}
        for row in base.rows:
            below = row.space or row.on
            if row.rudiment:
                self.assertEqual((layer[row.address], below), (0, ""))
            else:
                for under in (below, *(on for on, _magnitude in row.more)):
                    self.assertLess(layer[under], layer[row.address], row.address)

    def test_the_hardened_chain_is_whole_for_each_structure(self) -> None:
        """A nominal ordinal position, a structure, its space, an id in that space."""
        base = msl.load_base()
        by_address = {row.address: row for row in base.rows}
        for name, slot in base.structures.items():
            self.assertEqual(by_address[by_address[slot].on].label, "nominal-ordinal-position")
            (space,) = [row for row in base.rows if row.space == slot]
            (field,) = [row for row in base.rows if row.on == space.address]
            self.assertEqual(field.field, f"{name}_id")

    def test_its_rows_are_what_the_theme_library_already_wrote_there(self) -> None:
        """One address, one meaning, in both things the package writes."""
        from micyte.ui import themes

        base = msl.load_base()
        labels = {row.address: row.label for row in base.rows}
        rudiments = tuple(row.label for row in base.rows if row.rudiment)
        # The theme library writes the twelve it was made with. The base has since added a
        # place past them, which no theme uses and no theme's rows could mean otherwise.
        self.assertEqual(rudiments[:len(themes.RUDIS)], themes.RUDIS)
        self.assertEqual(rudiments[len(themes.RUDIS):], ("hydrogen-vibration-unit",))
        shared = {address: label for address, _ref, _mag, label in themes.ABSTRACTIONS}
        for address in ("1-1-2", "1-1-3"):
            self.assertEqual(labels[address], shared[address])
        self.assertEqual(labels["3-1-3"], shared["3-1-3"])
        self.assertEqual(base.structures["lcl"], themes.LCL_MAGNITUDE_ADDR)
        self.assertEqual(labels[themes.LCL_SPACE_ADDR], "SAMRAS-space-lcl")
        self.assertEqual(base.field("lcl_id"), themes.LCL_BABELETTE_ADDR)


class ItsHash(unittest.TestCase):
    def test_a_structure_that_holds_a_tree_is_another_document(self) -> None:
        base = msl.load_base()
        self.assertEqual(msl.version_hash(base), HELD[2])
        from micyte.core.mss.transport import encode_rows

        grown = msl.anchor_rows(base, {"lcl": {"1", "1-1"}})
        self.assertNotEqual(str(encode_rows((r.datum_address, r.raw) for r in grown).hash), HELD[2])
        # ...and it holds two structures: one for local domains, one for msns.
        self.assertEqual(sorted(base.structures), ["lcl", "msn"])
        for other in ("txa", "lcltr"):
            with self.assertRaises(msl.BaseError):
                msl.anchor_rows(base, {other: {"1"}})

    def test_a_store_keyed_by_content_files_the_library_under_it(self) -> None:
        from micyte.core.datum_semantics.engine import IDENTITY_POLICY_TOKEN
        from micyte.engine import provision

        with mock.patch.dict(os.environ, {IDENTITY_POLICY_TOKEN: "mss_binary_v4"}):
            ids = {provision.anchor_document(msn, sandbox, msl.load_base()).document_id.rsplit(".", 1)[1]
                   for msn, sandbox in (("3-2-3", "library"), ("0-0-0", "elsewhere"))}
        self.assertEqual(ids, {HELD[2].split(":")[1]})


class ATableThatIsNotWhole(unittest.TestCase):
    def _refused(self, change, said: str) -> None:
        table = copy.deepcopy(_table())
        change(table)
        with self.assertRaises(msl.BaseError) as caught:
            msl.read_base(table)
        self.assertIn(said, str(caught.exception))

    def test_the_file_itself_reads(self) -> None:
        self.assertEqual(msl.read_base(_table()), msl.load_base())

    def test_each_way_of_being_broken_is_refused_by_name(self) -> None:
        def row(table, address):
            return next(r for r in table["rows"] if r["address"] == address)

        self._refused(lambda t: t.update(schema="other"), "schema")
        self._refused(lambda t: t.update(status="final"), "'draft' or 'published'")
        self._refused(lambda t: t.update(version=1), "only the draft is version 0")
        self._refused(lambda t: t.update(status="published"), "only the draft is version 0")
        self._refused(lambda t: t["rows"].append(dict(t["rows"][-1])), "canonical order")
        def swap(table):
            rows = table["rows"]
            i = next(k for k, r in enumerate(rows) if r["address"] == "1-1-2")
            rows[i], rows[i + 1] = rows[i + 1], rows[i]

        self._refused(swap, "canonical order")
        self._refused(lambda t: row(t, "3-1-3").update(on="3-1-2"), "not a row of a lower layer")
        self._refused(lambda t: row(t, "3-1-3").update(on="2-1-99"), "not a row of a lower layer")
        self._refused(lambda t: row(t, "2-0-1").update(space="1-1-2"), "spans a structure")
        self._refused(lambda t: row(t, "3-1-73").update(field="title"), "named twice")
        self._refused(lambda t: row(t, "1-1-12").update(structure="lcl"), "named twice")
        self._refused(lambda t: row(t, "3-1-3").update(space="1-1-4"), "exactly one")
        self._refused(lambda t: row(t, "3-1-3").update(note="x"), "holds only")
        self._refused(lambda t: row(t, "1-1-2").update(address="1-1-02"), "not a datum address")
        self._refused(lambda t: t.update(rows=[]), "holds rows")

    def test_a_row_of_two_pairs_is_whole_or_refused(self) -> None:
        """A hundredth of a kelvin is so many vibrations of hydrogen AND one second: a row
        of two pairs, in value group 2, each pair on a row of a lower layer."""
        def row(table, address):
            return next(r for r in table["rows"] if r["address"] == address)

        base = msl.load_base()
        kelvin = next(r for r in base.rows if r.label == "kelvin_centi")
        self.assertEqual(kelvin.pairs, (("0-0-13", "208366191"), ("1-2-2", "1")))
        (made,) = [r for r in msl.anchor_rows(base) if r.datum_address == kelvin.address]
        self.assertEqual(made.raw, [["2-2-1", "0-0-13", "208366191", "1-2-2", "1"], ["kelvin_centi"]])
        self._refused(lambda t: row(t, "2-2-1").update({"and": [["3-1-3", "1"]]}),
                      "not a row of a lower layer")
        self._refused(lambda t: row(t, "2-2-1").update({"and": [["1-2-2", 1]]}), "both written as text")
        self._refused(lambda t: row(t, "2-2-1").update({"and": [["1-2-2"]]}), "both written as text")
        self._refused(lambda t: row(t, "2-0-1").update({"and": [["1-2-2", "1"]]}),
                      "only a row of magnitudes")
        self._refused(lambda t: row(t, "2-1-12").update({"and": [["1-2-2", "1"]]}),
                      "sits in value group 2")

    def test_a_label_a_datum_had_before_is_its_own_and_nobody_elses(self) -> None:
        def row(table, address):
            return next(r for r in table["rows"] if r["address"] == address)

        base = msl.load_base()
        self.assertEqual({r.label: r.was for r in base.rows if r.was},
                         {"utc-second": ("second",), "utc-second-baciloid": ("second-baciloid",)})
        self._refused(lambda t: row(t, "1-2-2").update(was=["second"]), "is another datum's")
        self._refused(lambda t: row(t, "1-2-2").update(label="utc-second"), "is another datum's")
        self._refused(lambda t: row(t, "1-2-2").update(was="second"), "labels this datum had before")
        without = _table()
        for each in without["rows"]:
            each.pop("was", None)
        self.assertEqual(msl.version_hash(msl.read_base(without)), msl.version_hash(base),
                         "what a datum was called before is not part of what the table is")

    def test_an_address_once_given_and_taken_back_is_given_to_nothing_else(self) -> None:
        """A document written against an earlier draft may still name one of them. Given to
        another datum, that reference would resolve, and to the wrong thing."""
        base, table = msl.load_base(), _table()
        self.assertEqual(base.withdrawn, WITHDRAWN)
        held = {row["address"] for row in table["rows"]}
        self.assertEqual(held & set(WITHDRAWN), set())
        self.assertFalse({"lcltr_id"} & set(base.fields), "the id of the withdrawn tree is no field")

        def taken_again(address: str):
            def change(t: dict) -> None:
                template = next(r for r in t["rows"] if r["address"] == "3-1-73")
                t["rows"].append({**template, "address": address, "field": "another",
                                  "label": "another-babelette"})
                t["rows"].sort(key=lambda r: [int(part) for part in r["address"].split("-")])
            return change

        self._refused(taken_again("3-1-72"), "3-1-72 was withdrawn")
        self._refused(lambda t: t.update(withdrawn="3-1-72"), "lists its withdrawn addresses")
        self._refused(lambda t: t.update(withdrawn=["3-1-72", "3-1-72"]), "each once")
        self._refused(lambda t: t.update(withdrawn=["3-1-073"]), "not a datum address")
        # The control: the same row at an address never given is a table that reads.
        table = copy.deepcopy(_table())
        taken_again("3-1-99")(table)
        self.assertEqual(len(msl.read_base(table).rows), len(base.rows) + 1)


if __name__ == "__main__":
    unittest.main()
