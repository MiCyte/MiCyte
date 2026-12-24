"""Every event is a stamp and a span, and the stamp's depth is how specific it is.

The operator, 2026-11-30: "all events are built by defining a time stamp and then either a
time span value or a value of 0 if simply a marker event like a birthday only using a time
stamp with a chronological specificity of a day and a value of chronicle ordinal value of 0;
resulting in just a day marker for that day, different than selecting a timestamp of with a
chronological specificity of a min like 00:00:00 and a value of chronicle ordinal value of
86400 sec."

So a day marker and a whole day booked by the clock are two different facts, and a reader
tells them apart from the token alone (`_hops_dates.event_bounds`), never from its clock.
"""

from __future__ import annotations

import sys
import unittest
from datetime import UTC, datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from micyte.core.datum_documents import AuthoritativeDatumDocumentRow
from micyte.tools._hops_dates import (
    STAMP_CYCLE,
    STAMP_DAY,
    STAMP_MINUTE,
    chrono_authority,
    event_bounds,
    specificity_of,
    stamp_at,
)

#: The live chronology's magnitude (the 2026-07-07 recompile; `test_hops_chronology`).
MAGNITUDE = ("00000010000110000000110011010101111000011011001100011101111001111101000111110"
             "100011111010001011011011011000111100111100")


class _Anchor:
    rows = (AuthoritativeDatumDocumentRow(
        datum_address="1-1-1", raw=[["1-1-1", "0-0-1", MAGNITUDE], ["HOPS-chronological"]]),)


ANCHOR = _Anchor()


class AStampSaysNoMoreThanItKnows(unittest.TestCase):
    def test_a_day_is_the_prefix_of_its_minutes(self) -> None:
        day = stamp_at(ANCHOR, "2026-07-04", STAMP_DAY)
        minute = stamp_at(ANCHOR, "2026-07-04T14:30", STAMP_MINUTE)
        self.assertEqual(day, "0-0-0-507-916")
        self.assertEqual(minute, "0-0-0-507-916-14-30")
        self.assertTrue(minute.startswith(day + "-"))
        self.assertEqual((specificity_of(day), specificity_of(minute)), (3, 5))

    def test_a_cycle_stamp_names_no_day(self) -> None:
        cycle = stamp_at(ANCHOR, "2026-07-04", STAMP_CYCLE)
        self.assertEqual(cycle, "0-0-0-507")
        self.assertIsNone(event_bounds(chrono_authority(ANCHOR), cycle, 0))

    def test_any_other_depth_is_refused(self) -> None:
        with self.assertRaises(ValueError):
            stamp_at(ANCHOR, "2026-07-04", 4)


class AnEventIsAStampAndASpan(unittest.TestCase):
    def setUp(self) -> None:
        self.authority = chrono_authority(ANCHOR)
        self.day = stamp_at(ANCHOR, "2026-07-04", STAMP_DAY)
        self.midnight = stamp_at(ANCHOR, "2026-07-04T00:00", STAMP_MINUTE)

    def test_a_day_with_no_span_is_a_marker_for_that_day(self) -> None:
        starts, ends, all_day = event_bounds(self.authority, self.day, 0)
        self.assertEqual((starts, ends, all_day), (
            datetime(2026, 7, 4, tzinfo=UTC), datetime(2026, 7, 5, tzinfo=UTC), True))

    def test_midnight_for_a_day_of_seconds_is_the_same_hours_timed(self) -> None:
        starts, ends, all_day = event_bounds(self.authority, self.midnight, 86400)
        self.assertEqual((starts, ends), (
            datetime(2026, 7, 4, tzinfo=UTC), datetime(2026, 7, 5, tzinfo=UTC)))
        # The two cover the same hours and are not the same event.
        self.assertFalse(all_day)

    def test_a_day_with_a_span_covers_every_day_it_reaches(self) -> None:
        _starts, ends, all_day = event_bounds(self.authority, self.day, 2 * 86400)
        self.assertEqual((ends, all_day), (datetime(2026, 7, 7, tzinfo=UTC), True))

    def test_a_minute_runs_for_its_seconds(self) -> None:
        two_pm = stamp_at(ANCHOR, "2026-07-04T14:00", STAMP_MINUTE)
        starts, ends, all_day = event_bounds(self.authority, two_pm, 5400)
        self.assertEqual((starts.hour, ends.hour, ends.minute, all_day), (14, 15, 30, False))

    def test_a_span_that_is_not_whole_non_negative_seconds_is_no_event(self) -> None:
        for span in (-1, "1.5", "soon"):
            with self.subTest(span=span):
                self.assertIsNone(event_bounds(self.authority, self.day, span))


if __name__ == "__main__":
    unittest.main()
