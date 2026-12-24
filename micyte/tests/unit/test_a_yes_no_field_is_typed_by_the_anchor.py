"""A yes/no field is a babelette on the anchor's two-symbol radix (2026-11-25).

`micyte.core.datum_ops.boolean_field`. What these hold:

* which fields are Booleans is read off the anchor: a babelette backed by the Boolean parent
  names one, wherever that parent sits; a babelette backed by anything else does not;
* grounding adds each field at the address its namespace keeps it, in address order, once;
* it refuses — and changes nothing — an anchor with no Boolean parent, a field the
  namespace gives no address, and an address held under another label;
* only ``1`` is on.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from micyte.core.datum_documents import AuthoritativeDatumDocumentRow
from micyte.core.datum_ops import field_registry as fr
from micyte.core.datum_ops.boolean_field import boolean_fields, grounded_boolean_rows, is_on

NS = fr.REGISTRAR
FIELDS = ("residential", "commercial", "insured")


def _row(address: str, ref: str, value: str, label: str) -> AuthoritativeDatumDocumentRow:
    return AuthoritativeDatumDocumentRow(datum_address=address, raw=[[address, ref, value], [label]])


def anchor(*rows: AuthoritativeDatumDocumentRow, parent: str = "1-1-7") -> SimpleNamespace:
    """A registrar-numbered anchor: a 256 nominal radix, the Boolean parent at ``parent``
    (none when empty), and an email babelette that is NOT a Boolean."""
    base = [_row("1-1-3", "0-0-6", "256", "nominal-bacillete-256"),
            _row("2-1-1", "1-1-3", "64", "niu-baciloid-256-64"),
            _row("3-1-8", "2-1-1", "0", "email-babelette")]
    if parent:
        base.insert(1, _row(parent, "0-0-6", "2", "nominal-bacillete-2"))
    return SimpleNamespace(rows=sorted([*base, *rows], key=lambda r: [
        int(p) for p in str(r.datum_address).split("-")]))


class WhichFieldsAreBooleansIsReadOffTheAnchor(unittest.TestCase):
    def test_grounded_once_in_address_order_and_read_back(self) -> None:
        held = anchor()
        self.assertEqual(boolean_fields(held, namespace=NS), ())
        rows, added = grounded_boolean_rows(held, namespace=NS, fields=("insured", *FIELDS[:2]))
        self.assertEqual(added, ("3-1-50 insured-babelette", "3-1-48 residential-babelette",
                                 "3-1-49 commercial-babelette"))
        grounded = SimpleNamespace(rows=rows)
        addresses = [str(r.datum_address) for r in rows]
        self.assertEqual(addresses, sorted(addresses, key=lambda a: [int(p) for p in a.split("-")]))
        self.assertEqual(next(r for r in rows if r.datum_address == "3-1-49").raw,
                         [["3-1-49", "1-1-7", "0"], ["commercial-babelette"]])
        # In address order, whatever order they were asked for; email is no Boolean.
        self.assertEqual(boolean_fields(grounded, namespace=NS), FIELDS)
        again, more = grounded_boolean_rows(grounded, namespace=NS, fields=FIELDS)
        self.assertEqual((more, len(again)), ((), len(rows)))

    def test_the_parent_is_found_by_its_label_wherever_it_sits(self) -> None:
        rows, _added = grounded_boolean_rows(anchor(parent="1-1-41"), namespace=NS,
                                             fields=("insured",))
        self.assertEqual(next(r for r in rows if r.datum_address == "3-1-50").raw[0][1], "1-1-41")
        # A babelette at a field's address backed by something else is not a Boolean.
        other = anchor(_row("3-1-50", "2-1-1", "0", "insured-babelette"))
        self.assertEqual(boolean_fields(other, namespace=NS), ())


class GroundingRefusesAndChangesNothing(unittest.TestCase):
    def test_each_refusal_names_its_reason(self) -> None:
        cases = ((anchor(parent=""), FIELDS, "no Boolean parent"),
                 (anchor(), ("not_a_field",), "gives 'not_a_field' no address"),
                 (anchor(_row("3-1-48", "1-1-7", "0", "porch-babelette")), FIELDS,
                  "holds porch-babelette there"),
                 (anchor(_row("3-1-48", "2-1-1", "0", "residential-babelette")), FIELDS,
                  "3-1-48 is where"))
        for held, fields, why in cases:
            before = list(held.rows)
            with self.assertRaises(ValueError) as caught:
                grounded_boolean_rows(held, namespace=NS, fields=fields)
            self.assertIn(why, str(caught.exception))
            self.assertEqual(held.rows, before)


class OnlyOneIsOn(unittest.TestCase):
    def test_on_and_off(self) -> None:
        self.assertTrue(is_on("1"))
        self.assertTrue(is_on(" 1 "))
        for value in ("0", "", None, "yes", "true", "11", 1.5):
            self.assertFalse(is_on(value), value)


if __name__ == "__main__":
    unittest.main()
