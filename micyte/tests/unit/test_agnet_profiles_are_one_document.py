"""AgNet's profiles are ONE document, read and written through one module.

``micyte.domains.registry.agnet_profiles`` is the reader every consumer calls and the head
builder every writer writes through. What it pins:

* the document is ``agnet/agnet_profiles`` and speaks the agnet sandbox's OWN numbering
  (msn_id 3-1-4, entity_kind 3-1-13, coordinate 3-1-3, title 3-1-2, owner_msn 3-1-47); its
  predecessor borrowed the registrar's numbering inside the same sandbox, where 3-1-2 is a
  title, and decoded as the wrong fields more than once;
* every row carries every cell, an empty one when the fact is unknown, so a fact learned later
  is an edit in place and never a move (the arity is the address);
* a profile holds a name of its OWN only when the registrar holds no such name for the subject.
  ``name_key`` decides "the same name", and it is not a fuzzy match: a market a city runs keeps
  its own name.
"""

from __future__ import annotations

import unittest
from types import SimpleNamespace

from micyte.core.datum_ops.event_vocabulary import EventVocabulary
from micyte.core.hops.geojson import encode_hops_coordinate
from micyte.domains.registry import agnet_profiles as ap

HOST = "3-2-3-17-99-1"
FARM = "3-2-3-17-99-1-1-1-1-1"
OWNER_A = "3-2-3-17-99-1-1-1-2-1"
OWNER_B = "3-2-3-17-99-1-1-1-2-2"
HASH = "a" * 64


def _doc(rows, *, sandbox="agnet", name="agnet_profiles", version=HASH):
    return SimpleNamespace(document_id=f"lv.{HOST}.{sandbox}.{name}.{version}", rows=tuple(rows))


def _row(head, label=""):
    return SimpleNamespace(datum_address=head[0], raw=[head, [label]])


class TheDocumentSpeaksItsSandboxsNumbering(unittest.TestCase):
    def test_the_markers_are_the_agnet_sandboxs_own(self) -> None:
        m = ap.markers()
        self.assertEqual((m.msn_id, m.entity_kind, m.coordinate, m.title, m.owner_msn),
                         ("rf.3-1-4", "rf.3-1-13", "rf.3-1-3", "rf.3-1-2", "rf.3-1-47"))

    def test_a_head_carries_every_cell_and_one_per_owner(self) -> None:
        bare = ap.profile_head("4-5-1", msn_id=FARM, entity_kind="1-3-1-2-1-1", coordinate="")
        self.assertEqual(bare, ["4-5-1", "rf.3-1-4", FARM, "rf.3-1-13", "1-3-1-2-1-1",
                                "rf.3-1-3", "", "rf.3-1-2", "", "rf.3-1-47", ""])
        two = ap.profile_head("4-6-1", msn_id=FARM, entity_kind="1-3-1-2-1-1", coordinate="",
                              owners=[OWNER_A, " ", OWNER_B])
        self.assertEqual(two[-4:], ["rf.3-1-47", OWNER_A, "rf.3-1-47", OWNER_B])

    def test_a_title_is_a_label_and_reads_back(self) -> None:
        head = ap.profile_head("4-5-1", msn_id=FARM, entity_kind="", coordinate="",
                               title="Riverside Farmers Market")
        self.assertEqual(len(head[8]), 64 * 8)          # the sandbox's 64-character label
        (profile,) = ap.read_profiles(_doc([_row(head)]))
        self.assertEqual(profile.title, "Riverside Farmers Market")
        # A name a label cannot hold is folded to the ASCII it can.
        self.assertEqual(ap.ascii_name("José's Farm"), "Jose's Farm")


class OneReader(unittest.TestCase):
    def test_it_reads_every_cell_and_skips_a_row_with_no_subject(self) -> None:
        point = encode_hops_coordinate(-81.5, 41.1)
        rows = [
            _row(ap.profile_head("4-6-1", msn_id=FARM, entity_kind="1-3-1-2-2-1",
                                 coordinate=point, owners=[OWNER_A, OWNER_B]), "farm.profile"),
            _row(ap.profile_head("4-5-2", msn_id="", entity_kind="1-3-1-2-2-1", coordinate="")),
        ]
        (profile,) = ap.read_profiles(_doc(rows))
        self.assertEqual((profile.msn_id, profile.entity_kind, profile.title),
                         (FARM, "1-3-1-2-2-1", ""))
        self.assertEqual(profile.owners, (OWNER_A, OWNER_B))
        self.assertEqual((profile.datum_address, profile.label), ("4-6-1", "farm.profile"))
        lon, lat = ap.lonlat(profile.coordinate)
        self.assertAlmostEqual(lon, -81.5, places=3)
        self.assertAlmostEqual(lat, 41.1, places=3)
        self.assertIsNone(ap.lonlat(""))
        self.assertEqual(list(ap.profiles_by_msn([_doc(rows)])), [FARM])

    def test_it_finds_the_document_by_sandbox_and_name_and_no_other(self) -> None:
        mine = _doc([])
        others = [_doc([], sandbox="registrar"), _doc([], name="member_ag_profiles"),
                  _doc([], name="agnet_profiles_old")]
        self.assertIs(ap.profile_document([*others, mine]), mine)
        self.assertIsNone(ap.profile_document(others))
        self.assertEqual(ap.read_profiles(None), ())

    def test_a_still_with_a_malformed_hash_is_read_by_its_positional_name(self) -> None:
        """The directory's rule: a document that arrives as a decoded still may carry a hash
        the canonical parser refuses, and is read by name rather than dropped."""
        self.assertTrue(ap.is_profile_document(_doc([], version="deadbeef")))
        self.assertFalse(ap.is_profile_document(_doc([], name="accounts", version="deadbeef")))


class WhoseNameIsIt(unittest.TestCase):
    def test_spellings_of_one_name_share_a_key(self) -> None:
        for a, b in (
            ("Szalay's Farm & Market", "szalays_farm_and_market"),
            ("Ashtabula County", "county_of_ashtabula"),
            ("Snake Hill Farm", "snake_hill_farm_lp"),
            ("Hudson", "city_of_hudson"),
            ("The Orchard Co-op", "orchard_cooperative_inc"),
            ("Green Acres Hydroponics", "green_acres_hydroponic_llc"),
        ):
            with self.subTest(a=a):
                self.assertEqual(ap.name_key(a), ap.name_key(b))
                self.assertTrue(ap.is_registrar_name(a, [b, ""]))

    def test_a_market_a_city_runs_keeps_its_own_name(self) -> None:
        self.assertFalse(ap.is_registrar_name("Mentor Farmers Market", ["city_of_mentor"]))
        self.assertFalse(ap.is_registrar_name("Glass House", ["glass_houses_llc_holdings"]))
        self.assertFalse(ap.is_registrar_name("", ["anything"]))
        # A double s is not a plural.
        self.assertNotEqual(ap.name_key("Grass Farm"), ap.name_key("Gras Farm"))

    def test_a_slug_reads_as_a_name_and_a_name_is_left_alone(self) -> None:
        self.assertEqual(ap.display_name("szalays_farm_and_market"), "Szalays Farm and Market")
        self.assertEqual(ap.display_name("corner_grocery_llc"), "Corner Grocery LLC")
        self.assertEqual(ap.display_name("Already A Name"), "Already A Name")


class TheTypeIsTheRegistrarsTree(unittest.TestCase):
    def test_a_type_reads_as_its_path_from_the_ag_profile_root(self) -> None:
        labels = {"1-3": "objects", "1-3-1": "mycelium_classification",
                  "1-3-1-2": "ag_profile", "1-3-1-2-1": "producer", "1-3-1-2-1-1": "crop",
                  "1-3-1-2-2": "hub", "1-3-1-2-2-1": "farmers_market_host"}
        vocabulary = EventVocabulary.from_labels(labels)
        self.assertEqual(ap.type_path("1-3-1-2-2-1", vocabulary), ("hub", "farmers_market_host"))
        self.assertEqual(ap.type_path("1-3-1-2-1-1", vocabulary), ("producer", "crop"))
        self.assertEqual(ap.type_path("", vocabulary), ())
        self.assertEqual(ap.type_path("1-3-1-2-1-1", None), ())


if __name__ == "__main__":
    unittest.main()
