"""A straight line is a point row cited after the move; a close cites the move again.

The operator, 2026-12-02: a line needs no new datum, because a glyph is already a repeatable
structure of rows a path cites in order. These tests hold the three things that makes true:
a line round-trips exactly, closing writes no coordinate twice, and a glyph drawn before
lines existed encodes to the very rows it always did.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from micyte.core.datum_ops.glyph import (
    CLOSE,
    Arc,
    GlyphError,
    Line,
    glyph_from_path_data,
    glyph_of,
    parse_path_data,
    rows_of,
)

TRIANGLE = "M256 40 L470 440 L42 440 Z"
#: A socket: an arc for the face, lines for the base — both in one path.
SOCKET = "M96 320 A160 160 0 0 1 416 320 L416 420 L96 420 Z"
#: Drawn before lines existed: one M and arcs only.
CIRCLE = "M0 256 A256 256 0 1 1 511 256 A256 256 0 1 1 0 256"


def _heads(rows):
    return [row[0] for row in rows]


class ALineRoundTrips(unittest.TestCase):
    def _round_trip(self, *paths: str) -> list:
        glyph = glyph_from_path_data(list(paths))
        rows = rows_of(glyph)
        self.assertEqual(rows_of(glyph_of(rows)), rows)
        self.assertEqual(glyph_of(rows).to_path_data(), tuple(paths))
        return rows

    def test_a_triangle(self) -> None:
        self._round_trip(TRIANGLE)

    def test_arcs_and_lines_in_one_path(self) -> None:
        self._round_trip(SOCKET)

    def test_two_paths_number_their_points_in_one_family(self) -> None:
        rows = self._round_trip(TRIANGLE, SOCKET)
        points = [h[0] for h in _heads(rows) if h[0].startswith("5-1-")]
        self.assertEqual(points, [f"5-1-{n}" for n in range(1, len(points) + 1)])

    def test_the_parsed_segments_say_what_they_are(self) -> None:
        path = parse_path_data(SOCKET)
        self.assertIsInstance(path.segments[0], Arc)
        self.assertEqual(path.segments[1:], (Line(416, 420), Line(96, 420), CLOSE))
        self.assertEqual(len(path.arcs), 1)


class ClosingWritesNoCoordinateTwice(unittest.TestCase):
    def test_the_path_cites_its_move_again_last(self) -> None:
        rows = rows_of(glyph_from_path_data([TRIANGLE]))
        heads = {h[0]: h for h in _heads(rows)}
        path = heads["6-0-1"]
        self.assertEqual(path[1], "~")
        self.assertEqual(path[2], path[-1], "the last member is the move, cited again")
        self.assertEqual(sum(1 for a in heads if a.startswith("5-1-")), 3,
                         "M and two L's: the start is a row once")

    def test_an_explicit_line_home_is_not_a_close(self) -> None:
        drawn = "M10 10 L100 10 L10 10"
        self.assertEqual(glyph_of(rows_of(glyph_from_path_data([drawn]))).to_path_data(),
                         (drawn,))

    def test_rows_that_cite_the_move_mid_path_are_refused(self) -> None:
        rows = [list(r) for r in rows_of(glyph_from_path_data([TRIANGLE]))]
        for row in rows:
            if row[0][0] == "6-0-1":
                head = row[0]
                row[0] = [head[0], head[1], head[2], head[2], *head[3:-1]]
        with self.assertRaises(GlyphError) as caught:
            glyph_of(rows)
        self.assertIn("closes once", str(caught.exception))


class AGlyphFromBeforeLinesIsUnchanged(unittest.TestCase):
    def test_an_arc_only_glyph_has_the_rows_it_always_had(self) -> None:
        rows = rows_of(glyph_from_path_data([CIRCLE], fills=[True]))
        self.assertEqual([h[0] for h in _heads(rows)],
                         ["5-1-1", "5-5-1", "5-5-2", "6-0-1", "7-1-1", "8-0-1", "9-1-1"])
        self.assertEqual([r[1] for r in rows][:3],
                         [["path-1-move"], ["path-1-arc-1"], ["path-1-arc-2"]])


class WhatStaysRefused(unittest.TestCase):
    def test_relative_commands(self) -> None:
        for text in ("M0 0 l5 5", "M0 0 a1 1 0 0 0 1 1", "M0 0 L5 5 z"):
            with self.subTest(text=text), self.assertRaises(GlyphError):
                parse_path_data(text)

    def test_curves_and_axis_lines(self) -> None:
        for text in ("M0 0 C1 1 2 2 3 3", "M0 0 Q1 1 2 2", "M0 0 H5", "M0 0 V5"):
            with self.subTest(text=text), self.assertRaises(GlyphError):
                parse_path_data(text)

    def test_a_line_with_the_wrong_count_or_off_the_canvas(self) -> None:
        for text in ("M0 0 L5", "M0 0 L5 5 5", "M0 0 L512 0", "M0 0 Z 1"):
            with self.subTest(text=text), self.assertRaises(GlyphError):
                parse_path_data(text)


if __name__ == "__main__":
    unittest.main()
