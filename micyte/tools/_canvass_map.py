"""The canvassing map: a town's streets as outlines, and the doors of the one being walked.

The operator, 2026-11-29: *"the canvassing page is a map view by default"*, with doors
chosen on it for "mark contacted" and "export addresses". The registrar says what a place
is called and what it is in; the ``canvassing`` sandbox says where it is — one document per
town, named by the town's msn, whose rows are a street's outline (``msn_id`` + an
``outline`` run of HOPS vertices) or a house's point (``msn_id`` + one ``coordinate``). A
host provisions it from address ranges (the Census's TIGER/Line in FND's case); this module
only reads what is there, and draws nothing for a door it does not hold.

The face is the record table's ``map`` (`ui_contract`): every door drawn is a ROW of the
table, by index, so choosing it on the map ticks the row's own box and the selection bar,
the export and the review act on one selection whichever face chose it. Clicking the street
being walked takes all its doors; clicking another street walks that one instead.

Coordinates leave here as whole metres in the town's own frame (west and north edges at
zero, an equirectangular projection at the town's middle latitude): a town is a few
kilometres across, where that projection is wrong by less than a door's width, and an
integer is a fifth of the bytes of the coordinate it came from.
"""

from __future__ import annotations

import math
import threading
from collections import OrderedDict
from typing import Any

from micyte.core.datum_ops import field_registry as fr
from micyte.core.datum_ops.datum_resolve import as_text
from micyte.domains.registry.agnet_profiles import lonlat

from ._archetype import read_named_document
from ._place import humanise

SANDBOX = "canvassing"
#: The smallest view, in metres: a street of three doors is still drawn as a street.
MIN_VIEW_M = 240.0
#: The margin round a street being walked, as a share of its own extent.
MARGIN = 0.18

_LOCK = threading.Lock()
_HELD: OrderedDict[tuple[str, str], dict[str, Any]] = OrderedDict()
_HELD_MAX = 6


def _markers() -> dict[str, str]:
    return fr.markers_in(fr.REGISTRAR, ("msn_id", "coordinate", "outline"))


def town_places(document: Any) -> dict[str, Any]:
    """``{"streets": {msn: [ring, ...]}, "houses": {msn: (lon, lat)}}`` of one town document.

    A row is read by its markers, never by its position: a street's row is the msn and its
    outline vertices; a house's is the msn and one coordinate. A row that is neither, or
    whose coordinate does not decode, is skipped rather than drawn somewhere.
    """
    m = _markers()
    streets: dict[str, list[list[tuple[float, float]]]] = {}
    houses: dict[str, tuple[float, float]] = {}
    for row in getattr(document, "rows", ()) or ():
        raw = getattr(row, "raw", None) or [[]]
        head = list(raw[0]) if raw and isinstance(raw[0], list) else []
        pairs = list(zip(head[1::2], head[2::2], strict=False))
        msn = next((as_text(v) for k, v in pairs if k == m["msn_id"]), "")
        if not msn:
            continue
        ring = [p for k, v in pairs if k == m["outline"] for p in [lonlat(v)] if p]
        if len(ring) >= 3:
            streets.setdefault(msn, []).append(ring)
            continue
        point = next((p for k, v in pairs if k == m["coordinate"] for p in [lonlat(v)] if p),
                     None)
        if point:
            houses[msn] = point
    return {"streets": streets, "houses": houses}


def _held(document: Any) -> dict[str, Any]:
    """:func:`town_places`, decoded once per document version (a town is tens of
    thousands of tokens, and the pane is redrawn on every click)."""
    key = (as_text(getattr(document, "document_id", "")),
           as_text(getattr(document, "version_hash", "")))
    if not all(key):
        return town_places(document)
    with _LOCK:
        if key in _HELD:
            _HELD.move_to_end(key)
            return _HELD[key]
    places = town_places(document)
    with _LOCK:
        _HELD[key] = places
        while len(_HELD) > _HELD_MAX:
            _HELD.popitem(last=False)
    return places


class _Frame:
    """Whole metres east of the west edge and south of the north edge."""

    def __init__(self, points: list[tuple[float, float]]) -> None:
        lons = [p[0] for p in points]
        lats = [p[1] for p in points]
        self.west, self.north = min(lons), max(lats)
        middle = (min(lats) + self.north) / 2
        self.kx = 111_320.0 * math.cos(math.radians(middle))
        self.ky = 110_574.0
        self.width = (max(lons) - self.west) * self.kx
        self.height = (self.north - min(lats)) * self.ky

    def xy(self, point: tuple[float, float]) -> tuple[int, int]:
        return (round((point[0] - self.west) * self.kx), round((self.north - point[1]) * self.ky))


def _path(frame: _Frame, rings: list[list[tuple[float, float]]]) -> str:
    out = []
    for ring in rings:
        xy = [frame.xy(p) for p in ring]
        out.append("M" + " L".join(f"{x} {y}" for x, y in xy) + "Z")
    return "".join(out)


def _view(frame: _Frame, points: list[tuple[int, int]]) -> list[int]:
    """The box round ``points`` with a margin, never smaller than :data:`MIN_VIEW_M` and
    never thinner than half its length — a street running due east is still a map."""
    if not points:
        return [0, 0, max(1, round(frame.width)), max(1, round(frame.height))]
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    w2 = max((max(xs) - min(xs)) * (1 + 2 * MARGIN), MIN_VIEW_M)
    h2 = max((max(ys) - min(ys)) * (1 + 2 * MARGIN), MIN_VIEW_M)
    w2, h2 = max(w2, h2 / 2), max(h2, w2 / 2)
    cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    return [round(cx - w2 / 2), round(cy - h2 / 2), round(w2), round(h2)]


def _door_gap_radius(points: list[dict[str, int]]) -> float | None:
    """The widest a door may be drawn without covering its neighbour: under half the
    street's typical gap between doors. A dot that hides the next door makes that door
    unclickable. ``None`` with fewer than two doors."""
    if len(points) < 2:
        return None
    gaps = sorted(min(math.dist((p["x"], p["y"]), (q["x"], q["y"]))
                      for q in points if q is not p) for p in points)
    return round(0.45 * gaps[len(gaps) // 2], 1)


def _door_radius(view: list[int], points: list[dict[str, int]]) -> int:
    """A door's radius in the map's units, before the browser knows the map's size: a
    140th of the view, never wider than :func:`_door_gap_radius`."""
    radius = max(view[2], view[3]) / 140
    gap = _door_gap_radius(points)
    return max(2, round(min(radius, gap) if gap else radius))


def town_map(engine: Any, *, town: str, street: str, rows: list[dict[str, Any]],
             names: Any, params: dict[str, str], tenant_id: str = "fnd") -> dict[str, Any]:
    """The record table's ``map`` for ``town``, or one saying there is none yet.

    ``rows`` are the table's own rows (each a door of ``street`` with its ``house``); a door
    is drawn as its row's index, so the map and the list choose the same thing.
    """
    town = as_text(town)
    if not town:
        return {}
    document = read_named_document(engine, sandbox=SANDBOX, name=town, tenant_id=tenant_id)
    if document is None:
        return {"empty_text": "This town has no map yet, so its doors are listed instead."}
    places = _held(document)
    streets, houses = places["streets"], places["houses"]
    every = [p for rings in streets.values() for ring in rings for p in ring]
    every += list(houses.values())
    if not every:
        return {"empty_text": "This town's map holds no streets yet."}
    frame = _Frame(every)
    paths = [{"key": msn, "label": humanise(names.label(msn, key_field="msn_id")) or msn,
              "d": _path(frame, rings)}
             for msn, rings in sorted(streets.items())]
    points, off_map = [], 0
    for index, row in enumerate(rows):
        point = houses.get(as_text(row.get("house")))
        if point is None:
            off_map += 1
            continue
        x, y = frame.xy(point)
        points.append({"row": index, "x": x, "y": y})
    walked = [frame.xy(p) for ring in streets.get(street, ()) for p in ring]
    walked += [(p["x"], p["y"]) for p in points]
    view = _view(frame, walked) if street else _view(frame, [])
    meta = getattr(document, "document_metadata", None) or {}
    sources = meta.get("sources") if isinstance(meta, dict) else None
    vintages = sorted({str(s.get("vintage")) for s in sources or () if isinstance(s, dict)
                       and s.get("vintage")})
    unplaced = sum(int(v) for v in (meta.get("unplaced") or {}).values()) if isinstance(
        meta, dict) and isinstance(meta.get("unplaced"), dict) else 0
    notes = []
    if unplaced and not street:
        notes.append(f"{unplaced} of this town's doors could not be placed on the map.")
    if off_map:
        notes.append(f"{off_map} of this street's doors could not be placed on the map; "
                     "they are in the list.")
    if vintages:
        notes.append("Door positions are estimated from the U.S. Census Bureau's TIGER/Line "
                     f"address ranges ({', '.join(vintages)}).")
    return {
        "view": view,
        "point_r": _door_radius(view, points),
        "point_r_max": _door_gap_radius(points),
        "paths": paths,
        "chosen_path": street,
        "path_param": params.get("street", ""),
        "points": points,
        "note": " ".join(notes),
        "unplaced": unplaced,
        "label": "Map",
        "list_label": "List",
    }
