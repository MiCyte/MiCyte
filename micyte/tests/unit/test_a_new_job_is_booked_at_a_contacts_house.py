"""The contacts the New job page searches (`contacts_manager.contact_choices`).

A job document is booked against a person and a HOUSE. A contact whose address stops at the
street or the town has no house, so it carries neither and the page asks where the job is.
"""

from __future__ import annotations

import unittest

from micyte.tools.contacts_manager import contact_choices

HOUSE = "3-2-3-99-2-1-4-1-6"


def row(address, name, node="", where="", local=""):
    return {"datum_address": address, "name": name, "node": node, "address": where,
            "local": local}


class TheChoicesTests(unittest.TestCase):
    def test_a_person_at_a_house_is_booked_there(self) -> None:
        [c] = contact_choices([row("4-1-1", "Rowan Hale", HOUSE + "-1", "12 Elm Way")])
        self.assertEqual((c["person"], c["site"], c["where"]), (HOUSE + "-1", HOUSE, "12 Elm Way"))

    def test_a_contact_kept_at_the_house_itself_is_its_own_site(self) -> None:
        [c] = contact_choices([row("4-1-2", "Dana Reyes", HOUSE)])
        self.assertEqual((c["person"], c["site"]), (HOUSE, HOUSE))

    def test_a_town_is_not_a_place_a_job_is_booked_at(self) -> None:
        [c] = contact_choices([row("4-1-3", "Rowan Hale", "3-2-3-99-2")])
        self.assertEqual((c["person"], c["site"]), ("", ""))

    def test_two_people_at_one_house_are_two_choices_sorted_by_name(self) -> None:
        got = contact_choices([row("4-1-5", "rowan hale", HOUSE + "-2"),
                               row("4-1-4", "Dana Reyes", HOUSE + "-1")])
        self.assertEqual([c["value"] for c in got], ["4-1-4", "4-1-5"])

    def test_a_row_with_no_name_falls_back_to_its_local_name_or_is_left_out(self) -> None:
        got = contact_choices([row("4-1-6", "", local="The corner shop"), row("4-1-7", "")])
        self.assertEqual([c["name"] for c in got], ["The corner shop"])


if __name__ == "__main__":
    unittest.main()
