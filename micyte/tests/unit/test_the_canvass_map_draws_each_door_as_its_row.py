"""The canvassing map draws each door as its row, and nothing it does not hold (2026-11-29).

`_canvass_map` reads a town's document in the ``canvassing`` sandbox — a street's outline
(``msn_id`` + an ``outline`` run) or a house's point (``msn_id`` + one ``coordinate``) —
and hands the record table a ``map`` whose points are the table's own rows by index. These
hold the parts a wrong map would come from: a row read by its markers, a door with no point
left off (and counted), the frame's north and east, the view round the street being walked.
"""

from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest import mock

from micyte.core.datum_ops import field_registry as fr
from micyte.core.hops.geojson import encode_hops_coordinate
from micyte.ports.datum_store import AuthoritativeDatumDocumentRow
from micyte.tools import _canvass_map as cm

M = fr.markers_for(fr.REGISTRAR, ("msn_id", "coordinate", "outline", "title"))
TOWN = "3-2-3-99-2-1-6"
STREET, OTHER = "3-2-3-99-2-1-6-34", "3-2-3-99-2-1-6-35"
H1, H2, H3 = (f"{STREET}-{n}" for n in (1, 2, 3))
WEST, NORTH = -81.000, 41.010


def _row(address, cells):
    return AuthoritativeDatumDocumentRow(datum_address=address, raw=[[address, *cells], [address]])


def _ring(x0, x1, y0, y1):
    return [encode_hops_coordinate(x, y) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]


def _town(metadata=None):
    rows = [
        _row("4-2-1", [M["msn_id"], STREET, *[c for t in _ring(WEST, -80.990, 41.0049, 41.0051)
                                              for c in (M["outline"], t)]]),
        _row("4-2-2", [M["msn_id"], OTHER, *[c for t in _ring(-80.996, -80.9958, 41.000, NORTH)
                                             for c in (M["outline"], t)]]),
        _row("4-1-1", [M["msn_id"], H1, M["coordinate"], encode_hops_coordinate(-80.998, 41.0051)]),
        _row("4-1-2", [M["msn_id"], H2, M["coordinate"], encode_hops_coordinate(-80.992, 41.0049)]),
        # Neither a street nor a house: a title alone, and a coordinate that is not one.
        _row("4-1-3", [M["msn_id"], "3-2-3-99-2-1-6-36-1", M["title"], "x"]),
        _row("4-1-4", [M["msn_id"], "3-2-3-99-2-1-6-36-2", M["coordinate"], "not-hops"]),
    ]
    return SimpleNamespace(document_id="d1", version_hash="v1", rows=rows,
                           document_metadata=metadata or {})


class _Names:
    def label(self, msn, key_field="msn_id"):
        return {STREET: "parmalee_drive", OTHER: "elm_way"}.get(msn, "")


def _map(document, *, street, rows):
    with mock.patch.object(cm, "read_named_document", return_value=document):
        return cm.town_map(object(), town=TOWN, street=street, rows=rows, names=_Names(),
                           params={"street": "canvass_f_street"})


class ARowIsReadByItsMarkers(unittest.TestCase):
    def test_streets_and_houses(self) -> None:
        places = cm.town_places(_town())
        self.assertEqual(sorted(places["streets"]), [STREET, OTHER])
        self.assertEqual(len(places["streets"][STREET][0]), 4)
        self.assertEqual(sorted(places["houses"]), [H1, H2], "a title or a bad token is no point")
        lon, lat = places["houses"][H1]
        self.assertAlmostEqual(lon, -80.998, places=5)
        self.assertAlmostEqual(lat, 41.0051, places=5)


class EachDoorIsItsRow(unittest.TestCase):
    rows = [{"house": H1}, {"house": H3}, {"house": H2}]

    def test_a_point_names_its_row_and_a_door_with_none_is_counted(self) -> None:
        drawn = _map(_town(), street=STREET, rows=self.rows)
        self.assertEqual([p["row"] for p in drawn["points"]], [0, 2])
        self.assertIn("1 of this street's doors could not be placed", drawn["note"])
        self.assertEqual(drawn["chosen_path"], STREET)
        self.assertEqual(drawn["path_param"], "canvass_f_street")
        self.assertEqual([(p["key"], p["label"]) for p in drawn["paths"]],
                         [(STREET, "Parmalee Drive"), (OTHER, "Elm Way")])
        self.assertTrue(drawn["paths"][0]["d"].startswith("M") and drawn["paths"][0]["d"].endswith("Z"))

    def test_north_is_up_and_east_is_right(self) -> None:
        drawn = _map(_town(), street=STREET, rows=self.rows)
        first, last = drawn["points"]
        self.assertGreater(last["x"], first["x"], "H2 is east of H1")
        self.assertGreater(last["y"], first["y"], "H2 is south of H1")

    def test_the_view_holds_the_walked_street_and_the_town_without_one(self) -> None:
        walked = _map(_town(), street=STREET, rows=self.rows)
        x, y, w, h = walked["view"]
        for p in walked["points"]:
            self.assertTrue(x <= p["x"] <= x + w and y <= p["y"] <= y + h, (p, walked["view"]))
        self.assertGreaterEqual(h, w / 2 - 1, "never thinner than half its length")
        town = _map(_town(), street="", rows=[])
        self.assertEqual(town["view"][:2], [0, 0])
        # 0.010° of longitude at 41°N, the town's whole width: no margin, no street's box.
        self.assertAlmostEqual(town["view"][2], 840, delta=5)
        self.assertEqual(town["points"], [])

    def test_the_source_and_the_unplaced_are_said(self) -> None:
        meta = {"sources": [{"url": "u", "sha256": "s", "vintage": 2025}],
                "unplaced": {"street not in the file": 4, "no number": 1}}
        town = _map(_town(meta), street="", rows=[])
        self.assertIn("5 of this town's doors could not be placed", town["note"])
        self.assertIn("TIGER/Line address ranges (2025)", town["note"])


class WithoutADocument(unittest.TestCase):
    def test_a_town_with_no_map_says_so(self) -> None:
        self.assertIn("no map yet", _map(None, street=STREET, rows=[{"house": H1}])["empty_text"])

    def test_no_town_is_no_map(self) -> None:
        self.assertEqual(cm.town_map(object(), town="", street="", rows=[], names=_Names(),
                                     params={}), {})


if __name__ == "__main__":
    unittest.main()
