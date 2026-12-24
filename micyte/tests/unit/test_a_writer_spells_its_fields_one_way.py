"""A writer turns field names into markers one way (review DRT-9).

Four writers spelled ``"rf." + field_registry.address(namespace, field)`` with a loop of their
own, and they disagreed about a field the namespace does not define: one refused, one fell
back to the reservation, one dropped it. `field_registry.markers_for` is the one spelling: a
reserved field falls back only when the writer asks, and anything else is refused by name.
"""

from __future__ import annotations

import unittest

from micyte.core.datum_ops import field_registry as fr


class AWriterSpellsItsFieldsOneWay(unittest.TestCase):
    def test_a_defined_field_is_its_namespaces_marker(self) -> None:
        self.assertEqual(fr.markers_for("farm", ["title", "lcl_id"]),
                         {"title": fr.marker("farm", "title"),
                          "lcl_id": fr.marker("farm", "lcl_id")})

    def test_a_reserved_field_is_spelled_by_its_reservation_only_when_asked(self) -> None:
        held = fr.RESERVED_NEW_FIELDS["farm"]["active"]
        self.assertEqual(fr.markers_for("farm", ["active"]), {"active": f"rf.{held}"})
        with self.assertRaises(KeyError) as caught:
            fr.markers_for("farm", ["active"], reserved=False)
        self.assertEqual(caught.exception.args, ("active",))

    def test_a_field_nobody_defines_is_refused_by_name(self) -> None:
        with self.assertRaises(KeyError) as caught:
            fr.markers_for("farm", ["title", "no_such_field"])
        self.assertEqual(caught.exception.args, ("no_such_field",))


if __name__ == "__main__":
    unittest.main()
