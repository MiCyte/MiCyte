"""A place is named with the state it sits in, read from the gazetteer (2026-11-29).

A reader told "Summit County" is not told which Summit County; a page written for search and
for AI ("power washers near hudson ohio") has to say the state. `directory.state_names` reads
it from the registrar's gazetteer at the convention's state depth, and leaves out an msn whose
state the gazetteer does not label rather than guess one.
"""

from __future__ import annotations

import unittest
from dataclasses import dataclass, field
from typing import Any

from micyte.domains.registry.directory import community_names, state_names

MSN, TITLE = "rf.3-1-2", "rf.3-1-3"


@dataclass
class Row:
    datum_address: str
    raw: list[Any]


@dataclass
class Doc:
    document_id: str
    rows: tuple[Row, ...]
    document_metadata: dict[str, Any] = field(default_factory=dict)


def _bits(text: str) -> str:
    return "".join(format(byte, "08b") for byte in text.encode("ascii"))


def _gazetteer(*places: tuple[str, str]) -> Doc:
    return Doc("lv.3-2-3-99-2.registrar.administrative.deadbeef", tuple(
        Row(f"4-2-{i}", [[f"4-2-{i}", MSN, msn, TITLE, _bits(name)], [name]])
        for i, (msn, name) in enumerate(places, 1)))


class AStateIsReadFromTheGazetteer(unittest.TestCase):
    def test_a_county_and_a_town_are_named_with_their_state(self) -> None:
        docs = [_gazetteer(("3-2-3-99", "somewhere"), ("3-2-3-99-5", "east_county"),
                           ("3-2-3-99-5-1-2", "a_town"))]
        self.assertEqual(state_names(docs, ["3-2-3-99-5", "3-2-3-99-5-1-2"]),
                         {"3-2-3-99-5": "somewhere", "3-2-3-99-5-1-2": "somewhere"})

    def test_an_unlabelled_state_is_left_out_not_guessed(self) -> None:
        docs = [_gazetteer(("3-2-3-99-5", "east_county"))]
        self.assertEqual(state_names(docs, ["3-2-3-99-5", "", "3-2"]), {})

    def test_no_gazetteer_names_nothing(self) -> None:
        self.assertEqual(state_names([], ["3-2-3-99-5"]), {})


class ACommunityIsReadFromTheGazetteer(unittest.TestCase):
    """2026-12-03: a business with no street address sits at its town's seat, so its address
    says which town it is in. `community_names` reads that at the municipality's depth."""

    DOCS = [_gazetteer(("3-2-3-99", "somewhere"), ("3-2-3-99-5", "east_county"),
                       ("3-2-3-99-5-1-2", "a_town"))]

    def test_an_entry_under_a_town_is_in_that_town(self) -> None:
        self.assertEqual(community_names(self.DOCS, ["3-2-3-99-5-1-2-1-1-4", "3-2-3-99-5-1-2"]),
                         {"3-2-3-99-5-1-2-1-1-4": "a_town", "3-2-3-99-5-1-2": "a_town"})

    def test_a_county_and_an_unnamed_node_name_no_community(self) -> None:
        self.assertEqual(community_names(self.DOCS, ["3-2-3-99-5", "3-2-3-99-5-9-9-1-1-1", ""]), {})

    def test_no_gazetteer_names_nothing(self) -> None:
        self.assertEqual(community_names([], ["3-2-3-99-5-1-2-1-1-4"]), {})


if __name__ == "__main__":
    unittest.main()
