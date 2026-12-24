"""A place NESTS: a community is in its county by address, and a channel says so.

The operator (2026-11-26): "the channel should handle this understanding that Hudson is still
in Summit county, so even though most profiles contain counties, they could also potentially
have communities." An msn's prefix IS its containment (``levels``), so:

* ``communities_of`` lists a county's named communities, under whichever municipal class
  the registry files each (cities, villages, townships), and nothing deeper or unnamed;
* a declared channel labels a community a member names, as it labels a county;
* the map counts a member placed in a community in that community's county, once;
* the one search's index holds every county of the channel's states, and the communities
  of each county a member works.

Synthetic places only: state 99 is a fixture.
"""

from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest import mock

from micyte.channels import declared
from micyte.tools._place import communities_of

STATE = "3-2-3-99"
ALDER = f"{STATE}-1"           # a county
BIRCH = f"{STATE}-2"           # another
CITIES, VILLAGES = f"{ALDER}-1", f"{ALDER}-2"
MAPLE = f"{CITIES}-4"           # a city in Alder County
OAK = f"{VILLAGES}-1"           # a village in Alder County
NAMES = {STATE: "fixture_state", ALDER: "alder_county", BIRCH: "birch_county",
         CITIES: "cities", VILLAGES: "villages", MAPLE: "maple_city", OAK: "oak_village",
         f"{CITIES}-5": "",                      # filed but unnamed
         f"{MAPLE}-1": "a_street_in_maple"}      # below a community: not one


class _Space:
    """The address space's ``level`` over a table of names, as the registry answers it."""

    def level(self, root: str) -> dict:
        depth = len(root.split("-"))
        return {"nodes": [{"address": a, "label": n, "named": bool(n)} for a, n in sorted(NAMES.items())
                          if a.startswith(root + "-") and len(a.split("-")) == depth + 1]}


def _world() -> SimpleNamespace:
    return SimpleNamespace(_counties={}, _communities={}, space=_Space,
                           channel=SimpleNamespace(host_msn=f"{BIRCH}-9-9"), store=None)


def _card(*places: str) -> dict:
    return {"places": [{"msn": p, "label": ""} for p in places]}


class ACountyListsItsCommunities(unittest.TestCase):
    def test_every_named_community_under_every_municipal_class(self) -> None:
        self.assertEqual(communities_of(_Space(), ALDER), [
            {"msn": MAPLE, "label": "Maple City"}, {"msn": OAK, "label": "Oak Village"}])

    def test_only_a_county_has_communities(self) -> None:
        for address in (STATE, CITIES, MAPLE, ""):
            self.assertEqual(communities_of(_Space(), address), [], address)
        self.assertEqual(communities_of(_Space(), BIRCH), [])


class AChannelReadsACommunityAsInItsCounty(unittest.TestCase):
    def test_a_community_is_labelled_as_a_county_is(self) -> None:
        self.assertEqual(declared._place_labels(_world(), {ALDER, MAPLE, f"{CITIES}-5"}),
                         {ALDER: "Alder County", MAPLE: "Maple City"})

    def test_the_map_counts_a_member_once_in_each_county_it_works(self) -> None:
        members = [_card(MAPLE), _card(ALDER, OAK), _card(BIRCH, MAPLE)]
        with mock.patch("micyte.tools._row_map.region_map") as drawn:
            declared._places(_world(), members)
        rows = drawn.call_args.args[0]
        self.assertEqual(sorted(r["county_msn"] for r in rows), [ALDER, ALDER, ALDER, BIRCH])
        self.assertEqual({r["county"] for r in rows}, {"Alder County", "Birch County"})

    def test_the_search_finds_every_county_and_the_communities_of_each_worked_one(self) -> None:
        self.assertEqual(declared._place_index(_world(), [_card(OAK)]), [
            [ALDER, "Alder County"], [BIRCH, "Birch County"],
            [MAPLE, "Maple City"], [OAK, "Oak Village"]])
        # A county nobody works: its communities would find nobody, so none is offered.
        self.assertEqual(declared._place_index(_world(), [_card(BIRCH)]), [
            [ALDER, "Alder County"], [BIRCH, "Birch County"]])


if __name__ == "__main__":
    unittest.main()
