"""The msn lens writes an address from the registrar's titles alone (2026-11-29).

The operator: *"derive an address from an msn_id by using the registrar's provided titles
for msn_id's"*, so a canvasser's export of selected addresses needs no copy of them.
`_place.address_of` reads each part off the one msn; a surface keeps the registrar's title
(*Hudson City*), and only ``postal_town`` derives -- a city's or village's own name, never a
township's, whose post office its title does not say.
"""

from __future__ import annotations

import unittest

from micyte.tools._place import address_of, postal

STATE = "3-2-3-99"
COUNTY = f"{STATE}-5"
CITY = f"{COUNTY}-1-2"
STREET = f"{CITY}-4"
HOUSE = f"{STREET}-1"
TOWNSHIP = f"{COUNTY}-3-1"
TITLES = {
    STATE: "ohio", COUNTY: "east_county", CITY: "hudson_city", STREET: "example_pike",
    HOUSE: "42_example_pike", TOWNSHIP: "bath_township",
    f"{TOWNSHIP}-2": "sample_run", f"{TOWNSHIP}-2-7": "100_sample_run",
}


class _Names:
    def label(self, address: object, *, key_field: str = "") -> str:
        return TITLES.get(str(address), str(address))


class TheLensReadsEveryPartOffTheMsn(unittest.TestCase):
    def test_a_house_in_a_city(self) -> None:
        self.assertEqual(address_of(_Names(), f"{HOUSE}-2"), {
            "msn": f"{HOUSE}-2", "number": "42", "street": "Example Pike",
            "house": "42 Example Pike", "town": "Hudson City",
            "postal_town": "Hudson", "county": "East County", "state": "Ohio",
            "state_code": "OH", "line": "42 Example Pike, Hudson City, OH"})

    def test_a_township_has_no_postal_town_of_its_own(self) -> None:
        got = address_of(_Names(), f"{TOWNSHIP}-2-7")
        self.assertEqual((got["town"], got["postal_town"], got["number"]),
                         ("Bath Township", "", "100"))

    def test_a_state_it_cannot_name_has_no_code(self) -> None:
        got = address_of(_Names(), "3-2-7-1-1-1-1-1-1")
        self.assertEqual((got["state"], got["state_code"], got["postal_town"]), ("", "", ""))

    def test_a_street_alone_is_a_line_without_a_number(self) -> None:
        got = address_of(_Names(), STREET)
        self.assertEqual((got["number"], got["house"], got["line"]),
                         ("", "", "Example Pike, Hudson City, OH"))

    def test_the_tables_postal_cell_is_unchanged(self) -> None:
        self.assertEqual(postal(_Names(), HOUSE), "42 Example Pike, Hudson City")


if __name__ == "__main__":
    unittest.main()
