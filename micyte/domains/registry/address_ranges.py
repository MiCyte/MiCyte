"""Where a house is, from the address ranges of the street it is on.

The registrar names a house by its place in the network (``<street>-<n>``) and titles it
(``<number>_south_high_street``); it holds no coordinate. A canvassing map needs one per door. The
US Census publishes every street edge with the house numbers each side of it runs through
(TIGER/Line ``ADDRFEAT``: ``FULLNAME``, ``LFROMHN``-``LTOHN``, ``RFROMHN``-``RTOHN``, the
parity of each side, its ZIP, and the edge's line). A house is placed the way the Census's own
geocoder places it — along the edge whose range holds its number, at the fraction of the range
it sits at, a few metres to its side — but HERE, from the county's file, so no list of
addresses is sent anywhere to be placed.

**Names are compared as the registrar spells them.** The registrar writes words out
(``south_high_street``); TIGER abbreviates (``S High St``). :func:`name_key` expands both into
one key. Two looser keys catch what spelling alone does not: without its underscores
(``rockcut`` / ``rock cut``) and without a leading or trailing direction the other side omits
(``east_robinson_avenue`` / ``Robinson Ave``). A looser key is only ever tried for a street
the exact key finds nothing for.

**A street's name repeats; its town does not.** Main Street is in a dozen towns of one
county. So placement is two passes (:func:`place_houses`):

1. a name that is ONE connected stretch of road in the county can only be that street —
   those houses are placed first, and they give each town a centre, a radius and the ZIP
   codes its houses' edges carry;
2. every other house is placed on an edge of its name whose range holds its number, inside
   its town's radius, preferring the town's ZIP codes, nearest the houses of its own street
   already placed.

Where a block face holds more than one door, the doors are then spread along it in number
order (:func:`_spread_faces`): a range says which numbers a side could hold, the registrar
which it does, and interpolating the few that exist over all that could crowds them into a
corner of the block.

A house whose street the file does not carry, or whose number no range holds, is not placed.
It is reported, never guessed at: a point in the wrong place on a canvassing map sends someone
to the wrong door.

The registrar's town is the POSTAL town where that is what its source said (a Bath Township
road under "Akron"); the radius is measured from the houses already placed, so it is as wide as
the town the registrar means.

Pure: takes rows and lines the caller read, touches no store and no network.
"""

from __future__ import annotations

import math
import statistics
import struct
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

#: How far to the side of the street's centreline a house is put, in metres — the Census
#: geocoder's own default offset is of this order, and it is what keeps the two sides of a
#: street apart on the map.
SIDE_OFFSET_M = 12.0
#: Added to a town's measured radius: the houses that measured it are the 95th percentile,
#: and the town's edge lies a little beyond them.
TOWN_MARGIN_KM = 1.5
#: A ZIP code is one of a town's when at least this share of its placed houses carry it.
TOWN_ZIP_SHARE = 0.02

DIRECTIONS = {"n": "north", "s": "south", "e": "east", "w": "west", "ne": "northeast",
              "nw": "northwest", "se": "southeast", "sw": "southwest"}
#: The USPS street-suffix abbreviations TIGER writes, and the word the registrar writes.
SUFFIXES = {
    "aly": "alley", "ave": "avenue", "bnd": "bend", "blvd": "boulevard", "cir": "circle",
    "cres": "crescent", "crk": "creek", "ct": "court", "cv": "cove", "dr": "drive",
    "est": "estate", "ests": "estates", "expy": "expressway", "frk": "fork", "fwy": "freeway",
    "gln": "glen", "grn": "green", "hl": "hill", "holw": "hollow", "hts": "heights",
    "hwy": "highway", "lndg": "landing", "ln": "lane", "mdw": "meadow", "mdws": "meadows",
    "mnr": "manor", "ovl": "oval", "pkwy": "parkway", "pl": "place", "plz": "plaza",
    "pt": "point", "rd": "road", "rdg": "ridge", "rte": "route", "sq": "square", "st": "street",
    "ter": "terrace", "trce": "trace", "trl": "trail", "vly": "valley", "vw": "view",
    "xing": "crossing", "xt": "ext",
}
_DIRECTION_WORDS = frozenset(DIRECTIONS.values())
_SUFFIX_WORDS = frozenset(SUFFIXES.values())


# --------------------------------------------------------------------------- #
# The file
# --------------------------------------------------------------------------- #
def read_dbf(path: str | Path) -> list[dict[str, str] | None]:
    """Every record of a dBASE table as ``{field: text}``; ``None`` for a deleted record.

    A shapefile's attributes are a dBASE III table: a 32-byte header, one 32-byte descriptor
    per field ending at ``0x0D``, then fixed-width records each led by a deletion flag."""
    with open(path, "rb") as f:
        head = f.read(32)
        count, header_len, record_len = struct.unpack("<IHH", head[4:12])
        fields: list[tuple[str, int]] = []
        while True:
            desc = f.read(32)
            if not desc or desc[0] == 0x0D:
                break
            fields.append((desc[:11].split(b"\0")[0].decode("ascii"), desc[16]))
        f.seek(header_len)
        out: list[dict[str, str] | None] = []
        for _ in range(count):
            record = f.read(record_len)
            if not record or record[:1] == b"*":
                out.append(None)
                continue
            pos, row = 1, {}
            for name, size in fields:
                row[name] = record[pos:pos + size].decode("latin-1").strip()
                pos += size
            out.append(row)
    return out


def read_polylines(path: str | Path) -> list[list[list[tuple[float, float]]]]:
    """Every record of a polyline shapefile as its parts, each a list of ``(x, y)``.

    A null shape is ``[]``, so the list stays index-aligned with :func:`read_dbf`."""
    out: list[list[list[tuple[float, float]]]] = []
    with open(path, "rb") as f:
        f.seek(100)
        while True:
            header = f.read(8)
            if len(header) < 8:
                break
            _number, words = struct.unpack(">II", header)
            body = f.read(words * 2)
            if struct.unpack("<i", body[:4])[0] == 0:
                out.append([])
                continue
            nparts, npoints = struct.unpack("<ii", body[36:44])
            starts = struct.unpack(f"<{nparts}i", body[44:44 + 4 * nparts])
            base = 44 + 4 * nparts
            points = [struct.unpack("<dd", body[base + 16 * i:base + 16 * i + 16])
                      for i in range(npoints)]
            out.append([points[starts[i]:(starts[i + 1] if i + 1 < nparts else npoints)]
                        for i in range(nparts)])
    return out


def write_polylines(stem: str | Path, records: Sequence[tuple[dict[str, str], list]]) -> None:
    """The readers' inverse, as small as the format allows: ``<stem>.dbf`` with every field a
    12-character text column, and ``<stem>.shp`` with one single-part polyline per record.

    For fixtures: a file this module reads back exactly, without a GIS library to write it.
    """
    stem = Path(stem)
    fields = sorted({k for row, _ in records for k in row})
    width = 12
    with open(stem.with_suffix(".dbf"), "wb") as f:
        f.write(struct.pack("<BBBBIHH20x", 3, 126, 11, 29, len(records),
                            32 + 32 * len(fields) + 1, 1 + width * len(fields)))
        for name in fields:
            f.write(struct.pack("<11sc4xBB14x", name.encode(), b"C", width, 0))
        f.write(b"\r")
        for row, _ in records:
            f.write(b" " + b"".join(row.get(n, "").ljust(width).encode() for n in fields))
    with open(stem.with_suffix(".shp"), "wb") as f:
        f.write(b"\0" * 100)
        for number, (_row, line) in enumerate(records, start=1):
            body = struct.pack("<i4d", 3, 0, 0, 0, 0) + struct.pack("<ii", 1, len(line))
            body += struct.pack("<i", 0) + b"".join(struct.pack("<dd", *p) for p in line)
            f.write(struct.pack(">II", number, len(body) // 2) + body)


@dataclass(frozen=True)
class Side:
    """One side of an edge: the numbers it runs from and to, their parity and ZIP code."""

    start: int
    end: int
    parity: str = ""
    zip_code: str = ""

    def holds(self, number: int) -> bool:
        low, high = min(self.start, self.end), max(self.start, self.end)
        if not low <= number <= high:
            return False
        if self.parity == "O":
            return number % 2 == 1
        if self.parity == "E":
            return number % 2 == 0
        return True

    def fraction(self, number: int) -> float:
        """Where ``number`` falls along the edge, 0 at its first point."""
        return 0.5 if self.start == self.end else (number - self.start) / (self.end - self.start)


@dataclass(frozen=True)
class Edge:
    """A street edge: its key, its line (``(lon, lat)``, first point first) and two sides."""

    key: str
    line: tuple[tuple[float, float], ...]
    left: Side | None = None
    right: Side | None = None
    source: str = ""

    def side_for(self, number: int) -> tuple[str, Side] | None:
        for name, side in (("L", self.left), ("R", self.right)):
            if side is not None and side.holds(number):
                return name, side
        return None

    @property
    def middle(self) -> tuple[float, float]:
        """Halfway along the line — not its middle vertex, which on a two-point edge (most
        of them) is its end."""
        return along(self.line, 0.5, "L", offset_m=0.0)


def _int(text: str) -> int | None:
    try:
        return int(text)
    except (TypeError, ValueError):
        return None


def _side(row: dict[str, str], prefix: str) -> Side | None:
    start, end = _int(row.get(f"{prefix}FROMHN", "")), _int(row.get(f"{prefix}TOHN", ""))
    if start is None or end is None:
        return None
    return Side(start, end, row.get(f"PARITY{prefix}", ""), row.get(f"ZIP{prefix}", ""))


def addrfeat_edges(rows: Sequence[dict[str, str] | None],
                   lines: Sequence[list[list[tuple[float, float]]]]) -> list[Edge]:
    """The edges of a TIGER ``ADDRFEAT`` file, from :func:`read_dbf` and
    :func:`read_polylines` of the same file. An edge with no line, no name or no range on
    either side places nothing and is left out. ``source`` is the edge's TIGER line id."""
    out = []
    for row, parts in zip(rows, lines, strict=True):
        if not row or not parts or not row.get("FULLNAME"):
            continue
        left, right = _side(row, "L"), _side(row, "R")
        if left is None and right is None:
            continue
        out.append(Edge(name_key(row["FULLNAME"]), tuple(parts[0]), left, right,
                        source=row.get("TLID", "")))
    return out


# --------------------------------------------------------------------------- #
# Names
# --------------------------------------------------------------------------- #
def name_key(name: str) -> str:
    """A street name as the registrar spells it: lower case, words joined by ``_``, a
    leading or trailing direction and every suffix written out. Takes TIGER's
    ``S High St`` and the registrar's own ``south_high_street`` (or ``rock_crk``) alike."""
    words = name.lower().replace(".", "").replace("_", " ").split()
    out = []
    for i, word in enumerate(words):
        if i in (0, len(words) - 1) and word in DIRECTIONS:
            out.append(DIRECTIONS[word])
        elif i >= 1 and word in SUFFIXES:
            out.append(SUFFIXES[word])
        else:
            out.append(word)
    return "_".join(out)


def squashed(key: str) -> str:
    """The key without its word breaks: ``rockcut_road`` and ``rock_cut_road`` agree."""
    return key.replace("_", "")


def cored(key: str) -> str:
    """The key without a leading or trailing direction: ``east_robinson_avenue`` and
    ``robinson_avenue`` agree."""
    words = key.split("_")
    while words and words[0] in _DIRECTION_WORDS:
        words = words[1:]
    while words and words[-1] in _DIRECTION_WORDS:
        words = words[:-1]
    return "_".join(words)


def directions(key: str) -> tuple[str, ...]:
    """The directions :func:`cored` takes off ``key``, sorted: which they are and not which
    end they were written on, so ``wooster_road_north`` and ``north_wooster_road`` agree."""
    words = key.split("_")
    taken: list[str] = []
    while words and words[0] in _DIRECTION_WORDS:
        taken.append(words.pop(0))
    while words and words[-1] in _DIRECTION_WORDS:
        taken.append(words.pop())
    return tuple(sorted(taken))


# --------------------------------------------------------------------------- #
# Geometry
# --------------------------------------------------------------------------- #
def km_between(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Distance in km between two ``(lon, lat)`` points, on a plane true at their latitude —
    exact enough inside a county, which is the only place it is asked."""
    scale = math.cos(math.radians((a[1] + b[1]) / 2))
    return math.hypot((a[0] - b[0]) * 111.32 * scale, (a[1] - b[1]) * 110.57)


def along(line: Sequence[tuple[float, float]], fraction: float, side: str,
          offset_m: float = SIDE_OFFSET_M) -> tuple[float, float]:
    """The point ``fraction`` of the way along ``line``, moved ``offset_m`` to its ``side``
    (``"L"`` or ``"R"`` of the direction the line runs)."""
    fraction = min(1.0, max(0.0, fraction))
    lengths = [math.dist(line[i], line[i + 1]) for i in range(len(line) - 1)]
    if not lengths:
        return line[0]
    target = fraction * (sum(lengths) or 1e-12)
    for i, length in enumerate(lengths):
        if target <= length or i == len(lengths) - 1:
            u = target / length if length else 0.0
            (x0, y0), (x1, y1) = line[i], line[i + 1]
            x, y = x0 + u * (x1 - x0), y0 + u * (y1 - y0)
            dx, dy = x1 - x0, y1 - y0
            norm = math.hypot(dx, dy) or 1e-12
            # Degrees per metre: latitude is ~even; longitude shrinks with cos(latitude).
            lat_m = offset_m / 110_570.0
            lon_m = offset_m / (111_320.0 * max(0.01, math.cos(math.radians(y))))
            sign = 1.0 if side == "L" else -1.0
            return x - sign * dy / norm * lon_m, y + sign * dx / norm * lat_m
        target -= length
    return line[-1]


def stretches(edges: Sequence[Edge]) -> list[list[int]]:
    """``edges`` grouped into stretches of road: indexes of edges that meet end to end."""
    parent = list(range(len(edges)))

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    ends: dict[tuple[float, float], list[int]] = defaultdict(list)
    for i, edge in enumerate(edges):
        for x, y in (edge.line[0], edge.line[-1]):
            ends[(round(x, 5), round(y, 5))].append(i)
    for meeting in ends.values():
        for j in meeting[1:]:
            parent[root(j)] = root(meeting[0])
    groups: dict[int, list[int]] = defaultdict(list)
    for i in range(len(edges)):
        groups[root(i)].append(i)
    return list(groups.values())


def street_outline(lines: Iterable[Sequence[tuple[float, float]]], *, width_m: float = 8.0,
                   simplify_m: float = 4.0) -> list[list[tuple[float, float]]]:
    """A street's outline: its edges' lines widened to ``width_m`` each side and simplified,
    as one open ring per piece (a street the file splits is several pieces)."""
    from shapely.geometry import LineString, MultiPolygon
    from shapely.ops import unary_union

    pieces = [LineString(line) for line in lines if len(line) >= 2]
    if not pieces:
        return []
    degrees = width_m / 111_000.0
    shape = unary_union([p.buffer(degrees, cap_style="flat") for p in pieces])
    shape = shape.simplify(simplify_m / 111_000.0)
    polygons = list(shape.geoms) if isinstance(shape, MultiPolygon) else [shape]
    rings = []
    for polygon in polygons:
        ring = [(round(x, 6), round(y, 6)) for x, y in polygon.exterior.coords[:-1]]
        if len(ring) >= 3:
            rings.append(ring)
    return rings


# --------------------------------------------------------------------------- #
# Placement
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class House:
    """What the registrar says of one house: its key (its msn), number, street and town."""

    key: str
    number: str
    street: str
    street_key: str
    town: str


@dataclass(frozen=True)
class Placement:
    """Where every house that could be placed is, and how; and every one that could not."""

    points: dict[str, tuple[float, float]]
    edges: dict[str, int]
    how: dict[str, str]
    unplaced: dict[str, str]

    @property
    def counts(self) -> Counter:
        return Counter(self.how.values()) + Counter(self.unplaced.values())


class _Index:
    def __init__(self, edges: Sequence[Edge]) -> None:
        self.edges = edges
        self.by: dict[str, dict[str, list[int]]] = {"exact": defaultdict(list),
                                                     "squashed": defaultdict(list),
                                                     "cored": defaultdict(list)}
        for i, edge in enumerate(edges):
            self.by["exact"][edge.key].append(i)
            self.by["squashed"][squashed(edge.key)].append(i)
            self.by["cored"][cored(edge.key)].append(i)

    def named(self, key: str) -> tuple[str, list[int]]:
        """The edges ``key`` names, by the strictest key that finds any.

        A direction is never traded for another: ``south_main_street`` is not
        ``north_main_street``, and until 2026-12-03 both cored to ``main_street`` and a house
        on one was drawn on the other. It is forgiven where it is the SAME direction
        written at the other end, and then where one side leaves it out
        (``robinson_avenue`` is ``east_robinson_avenue`` written short). A name that is
        only a direction and a suffix (``north_street``) has no shorter spelling to match
        by."""
        for how, fold in (("exact", key), ("squashed", squashed(key))):
            found = self.by[how].get(fold)
            if found:
                return how, found
        core = cored(key)
        if any(word not in _SUFFIX_WORDS for word in core.split("_") if word):
            same = self.by["cored"].get(core, ())
            # The same direction at the other end is the same street: the registrar's
            # ``wooster_road_north`` is the file's ``north_wooster_road``. The 2026-12-03
            # rule asked that one side carry NO direction and so refused these: measured
            # on the next day's store, 238 of the 240 houses it stopped placing were of
            # this kind and 2 were a different direction. Asked first, so a street the
            # file spells with this direction is never passed over for one spelled short.
            wanted = directions(key)
            found = [i for i in same if wanted and directions(self.edges[i].key) == wanted]
            found = found or [i for i in same if core in (key, self.edges[i].key)]
            if found:
                return "cored", found
        return "", []


def place_houses(houses: Iterable[House], edges: Sequence[Edge]) -> Placement:
    """Place every house it can on ``edges`` (one county's), by the two passes above."""
    index = _Index(edges)
    by_street: dict[str, list[House]] = defaultdict(list)
    for house in houses:
        by_street[house.street].append(house)
    points: dict[str, tuple[float, float]] = {}
    used: dict[str, int] = {}
    zip_of: dict[str, str] = {}
    how: dict[str, str] = {}
    side_of: dict[str, tuple[str, Side, int]] = {}

    def put(house: House, i: int, side: tuple[str, Side], kind: str) -> None:
        name, range_ = side
        points[house.key] = along(edges[i].line, range_.fraction(int(house.number)), name)
        used[house.key], zip_of[house.key], how[house.key] = i, range_.zip_code, kind
        side_of[house.key] = (name, range_, int(house.number))

    # Pass 1: a name that is one stretch in the county is that street.
    for street_houses in by_street.values():
        kind, named = index.named(street_houses[0].street_key)
        if kind != "exact" or len(stretches([edges[i] for i in named])) != 1:
            continue
        for house in street_houses:
            if not house.number.isdigit():
                continue
            hit = next(((i, s) for i in named if (s := edges[i].side_for(int(house.number)))),
                       None)
            if hit:
                put(house, hit[0], hit[1], "one stretch")

    # What pass 1 says of each town: its centre, radius and ZIP codes.
    placed_by_town: dict[str, list[str]] = defaultdict(list)
    for street_houses in by_street.values():
        placed_by_town[street_houses[0].town].extend(h.key for h in street_houses
                                                     if h.key in points)
    centre: dict[str, tuple[float, float]] = {}
    radius: dict[str, float] = {}
    zips: dict[str, set[str]] = {}
    for town, keys in placed_by_town.items():
        if not keys:
            continue
        pts = [points[k] for k in keys]
        centre[town] = (statistics.median(p[0] for p in pts),
                        statistics.median(p[1] for p in pts))
        far = sorted(km_between(p, centre[town]) for p in pts)
        radius[town] = far[int(0.95 * (len(far) - 1))] + TOWN_MARGIN_KM
        carried = Counter(zip_of[k] for k in keys)
        floor = max(3, TOWN_ZIP_SHARE * len(keys))
        zips[town] = {z for z, n in carried.items() if z and n >= floor}

    # Pass 2: everything else, inside its own town, nearest its own street's houses.
    unplaced: dict[str, str] = {}
    for street_houses in by_street.values():
        town = street_houses[0].town
        kind, named = index.named(street_houses[0].street_key)
        if named and town in centre:
            for _round in range(2):
                mine = [points[h.key] for h in street_houses if h.key in points]
                near = ((statistics.median(p[0] for p in mine),
                         statistics.median(p[1] for p in mine)) if mine else centre[town])
                for house in street_houses:
                    if house.key in points or not house.number.isdigit():
                        continue
                    hits = [(i, s) for i in named
                            if (s := edges[i].side_for(int(house.number)))
                            and km_between(edges[i].middle, centre[town]) <= radius[town]]
                    if hits:
                        hits.sort(key=lambda h: (h[1][1].zip_code not in zips[town],
                                                 km_between(edges[h[0]].middle, near)))
                        put(house, hits[0][0], hits[0][1],
                            "in its town" if kind == "exact" else kind)
        for house in street_houses:
            if house.key in points:
                continue
            unplaced[house.key] = ("no number" if not house.number.isdigit()
                                   else "street not in the file" if not named
                                   else "town has no anchor" if town not in centre
                                   else "number outside every range")
    _spread_faces(points, used, side_of, edges)
    return Placement(points=points, edges=used, how=how, unplaced=unplaced)


def _spread_faces(points: dict[str, tuple[float, float]], used: dict[str, int],
                  side_of: dict[str, tuple[str, Side, int]], edges: Sequence[Edge]) -> None:
    """The doors of one block face, in number order, evenly along it.

    A range is the numbers a side COULD hold (1600-1698); the registrar holds the ones it
    does (1601-1625). Interpolated over the range, thirteen doors crowd the first quarter of
    a block they in fact line, and a map of them cannot be clicked. Ranked along the face
    they keep their order and their side and fill the block the way houses do. A door alone
    on its face keeps its interpolated place: one number says more about where it is than
    a rank of one does.
    """
    faces: dict[tuple[int, str], list[str]] = defaultdict(list)
    for key, i in used.items():
        faces[(i, side_of[key][0])].append(key)
    for (i, name), keys in faces.items():
        if len(keys) < 2:
            continue
        keys.sort(key=lambda k: side_of[k][1].fraction(side_of[k][2]))
        for rank, key in enumerate(keys):
            points[key] = along(edges[i].line, (rank + 0.5) / len(keys), name)


__all__ = [
    "DIRECTIONS",
    "SIDE_OFFSET_M",
    "SUFFIXES",
    "Edge",
    "House",
    "Placement",
    "Side",
    "addrfeat_edges",
    "along",
    "cored",
    "directions",
    "km_between",
    "name_key",
    "place_houses",
    "read_dbf",
    "read_polylines",
    "squashed",
    "street_outline",
    "stretches",
]
