"""PIM's Analytics tab draws its figures, and the Authoring tab is two things.

The operator's assessment on 2026-08-29: the tabs are "very under developed as far as
frontend design", Analytics "does not show any pie charts or graphics", the tables lack
"the backfilled logs like the legacy dashboard", and Authoring "should only be the gallery
and the draft sub tabs".

All three were true. Analytics was three tables of figures against a legacy dashboard that
drew five charts, top pages, top referrers and a per-visitor log — and every one of those
numbers was already computed and simply unreachable from a tool.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from micyte.tools.pim_overview import (
    ANALYTICS_PERIOD,
    ANALYTICS_QUERY,
    PimOverview,
    _month_label,
    _pretty,
    _seconds,
)

MONTHS = [
    {"period": "2026-07", "visitors": "56", "sessions": "89", "views": "171", "bots": "8"},
    {"period": "2026-08", "visitors": "58", "sessions": "77", "views": "153", "bots": "7"},
]
LIVE = {
    "summary": {"unique_visitors": 72},
    # The window the rollup actually summed. `build_analytics_summary` writes this block
    # from its own start/end dates, and it is the ONE reader of what the figures cover.
    "period": {"start": "2026-06-01", "end": "2026-08-29"},
    "top_pages": [{"key": "/", "count": 135}, {"key": "/media.html", "count": 118}],
    "top_referrers": [{"key": "l.instagram.com", "count": 25}],
    "widgets": {
        "origin_distribution": [{"key": "direct", "count": 59}, {"key": "social", "count": 22}],
        "device_split": [{"key": "mobile", "count": 206}, {"key": "desktop", "count": 191}],
        "human_vs_bot": [{"key": "human", "count": 397}, {"key": "bot", "count": 7}],
    },
    "interest_profile_categories": [{"category": "home", "hits": 148}],
    "dead_end_pages": [{"page_path": "/index.html", "entry_count": 6,
                        "single_page_session_rate": 0.667,
                        "average_active_time_ms": 5775}],
}


class _RecordingRecords:
    """An `analytics_records` reader that REMEMBERS which month it was asked for.

    The assertion the original defect needed and nobody wrote. `_visitor_log` called
    `reader("")` — always the latest — so every payload check passed while the period
    control moved nothing: the rows were right for a month the reader had not chosen. A
    test that only reads the returned payload cannot tell those two apart.
    """

    def __init__(self, data: dict | None = None) -> None:
        self.asked: list[str] = []
        self._data = data or {}

    def __call__(self, period: str = "") -> dict:
        self.asked.append(period)
        return self._data


def _context(**over):
    ctx = {"analytics": {"months": MONTHS}, "analytics_summary": lambda days=90: LIVE,
           "analytics_records": lambda period="": {}, "campaigns": {}}
    ctx.update(over)
    return ctx


def _analytics(context=None, query=None):
    return PimOverview()._analytics_pane(
        {"permitted": "yes"}, context or _context(), query=query)


def _panes(pane):
    """Every CHART and table under a pane, flattened, in the order they are drawn.

    The headline tiles (2026-12-04) are left out: they are figures, not charts, and every
    test below is about what is drawn after them. `TheTabIsReadInSections` reads the tiles.
    """
    out = []
    for entry in pane.get("panes", []):
        payload = entry.get("panel_payload") or entry
        if payload.get("container") == "composite":
            out.extend(_panes(payload))
        elif payload.get("container") != "stat_tiles":
            out.append(payload)
    return out


class TheOverviewIsDrawnNotTabulated(unittest.TestCase):
    def setUp(self) -> None:
        self.tab = _analytics()
        self.overview = next(t["panel_payload"] for t in self.tab["tabs"]
                             if t["id"] == "overview")
        self.leaves = _panes(self.overview)
        self.charts = [p for p in self.leaves if p.get("container") == "chart"]

    def test_the_month_strip_leads(self) -> None:
        """THE SIGNATURE, and it is the first chart for a reason: "how am I doing" is the
        question somebody opens an analytics tab holding, and a lone big number cannot
        answer it. (The tiles above it, since 2026-12-04, each say what they are up from.)"""
        first = self.leaves[0]
        self.assertEqual(first["container"], "chart")
        self.assertEqual(first["mode"], "series")
        self.assertEqual([s["key"] for s in first["series"]], ["2026-07", "2026-08"])

    def test_the_strip_is_also_the_period_control(self) -> None:
        # A chart and a navigator as one object, rather than a chart plus a dropdown.
        #
        # `param` is what makes it one: the chart renderer's `series` branch emits
        # `data-chart-pick` and binds the click ONLY for a payload that names a param, and
        # this payload named none for the first day of its life. Every column drew as a
        # button and nothing happened when it was pressed.
        strip = self.leaves[0]
        self.assertEqual(strip["param"], ANALYTICS_PERIOD)
        self.assertEqual(strip["active"], "2026-08")

    def test_the_strip_says_what_it_spans_and_which_month_is_not_finished(self) -> None:
        """It said which way it moved ("up 2 on Jul 2026"), and four days into a month it
        said "down 502 on Nov 2026": a part of one month against the whole of the last
        (the owner's design review, 2026-12-05). The header says what the columns span,
        the columns compare themselves on one scale, and the note names the month that is
        still running, by the rollup's own last day."""
        strip = self.leaves[0]
        self.assertEqual(strip["title"], "Visitors by month")
        self.assertEqual(strip["count_label"], "Jul to Aug 2026")
        self.assertEqual(strip["note"],
                         "Grey foot is automated traffic. August is month to date.")

        def strip_for(live):
            tab = _analytics(_context(analytics_summary=lambda days=90: live))
            return _panes(next(t["panel_payload"] for t in tab["tabs"]
                               if t["id"] == "overview"))[0]

        # The month's last day: the month is whole, and nothing says otherwise.
        whole = strip_for({**LIVE, "period": {"start": "2026-06-03", "end": "2026-08-31"}})
        self.assertEqual(whole["note"], "Grey foot is automated traffic.")
        # A rollup that reached into the next month, which has no record yet.
        later = strip_for({**LIVE, "period": {"start": "2026-06-05", "end": "2026-09-02"}})
        self.assertEqual(later["note"], "Grey foot is automated traffic.")
        # No rollup, no day, no claim.
        self.assertEqual(strip_for({})["note"], "Grey foot is automated traffic.")

    def test_the_strip_draws_a_year_of_months_and_keeps_the_chosen_one(self) -> None:
        """Every column is on screen: the strip scrolled inside itself past nine, and the
        owner's tenth month, the one the tab opens on, was a sliver at the screen's edge."""
        months = [{"period": f"{2025 + (m - 1) // 12}-{(m - 1) % 12 + 1:02d}",
                   "visitors": str(m)} for m in range(1, 19)]   # Jan 2025 .. Jun 2026

        def strip_for(query=None):
            tab = _analytics(_context(analytics={"months": months}), query=query)
            return _panes(next(t["panel_payload"] for t in tab["tabs"]
                               if t["id"] == "overview"))[0]

        latest = strip_for()
        self.assertEqual([s["key"] for s in latest["series"]][::11], ["2025-07", "2026-06"])
        self.assertEqual(len(latest["series"]), 12)
        self.assertEqual(latest["count_label"], "Jul 2025 to Jun 2026")
        older = strip_for({ANALYTICS_PERIOD: "2025-02"})
        self.assertEqual((older["active"], older["series"][0]["key"], len(older["series"])),
                         ("2025-02", "2025-02", 12))
        self.assertEqual(older["count_label"], "Feb 2025 to Jan 2026")

    def test_the_bot_share_rides_inside_the_column(self) -> None:
        """Not beside it. A second column would read as twice the month."""
        self.assertEqual([s["secondary"] for s in self.leaves[0]["series"]], [8, 7])

    def test_there_are_charts_of_more_than_one_kind(self) -> None:
        """The operator asked for graphics; a wall of one chart type is a different kind
        of monotony. Each mode answers a different shape of question."""
        modes = {c["mode"] for c in self.charts}
        self.assertIn("series", modes)   # change over time
        self.assertIn("split", modes)    # parts of one whole
        self.assertIn("rank", modes)     # an ordered list
        self.assertIn("donut", modes)    # the pie that was asked for

    def test_ranked_lists_are_bars_and_not_rings(self) -> None:
        """A ranked list read as a ring makes the reader compare arc lengths. Bars share
        a baseline and the eye does it for free."""
        by_title = {c["title"]: c for c in self.charts}
        self.assertEqual(by_title["Most read pages"]["mode"], "rank")
        self.assertEqual(by_title["Where they came from"]["mode"], "rank")

    def test_the_keys_are_said_the_way_a_person_says_them(self) -> None:
        arrived = next(c for c in self.charts if c["title"] == "How people arrived")
        self.assertEqual([s["key"] for s in arrived["series"]],
                         ["Typed or bookmarked", "Social"])

    def test_it_reports_what_it_can_act_on(self) -> None:
        titles = {p.get("title") for p in self.leaves}
        self.assertIn("What interests them", titles)
        self.assertIn("Pages people leave from", titles)


class TheBackfilledLogIsThere(unittest.TestCase):
    """The legacy dashboard's "Visitor records". PIM had no equivalent at all."""

    def test_visitors_is_a_subtab(self) -> None:
        tab = _analytics()
        self.assertEqual([t["id"] for t in tab["tabs"]],
                         ["overview", "months", "visitors", "campaigns"])

    def test_it_reads_one_row_per_person(self) -> None:
        records = {"period": "2026-08", "leaflet": {"visitors": [
            {"label": "Visitor 1", "first_seen_at": "2026-08-01T12:09:50Z",
             "last_seen_at": "2026-08-02T09:00:00Z", "returning_from_prior_month": True,
             "sessions": [{"arrival": {"kind": "direct", "label": "Direct"}}, {}]},
        ]}}
        tab = _analytics(_context(analytics_records=lambda period="": records))
        log = next(t["panel_payload"] for t in tab["tabs"] if t["id"] == "visitors")
        self.assertEqual(log["row_count"], 1)
        row = log["rows"][0]
        self.assertEqual(row["who"], "Visitor 1")
        self.assertEqual(row["visits"], "2")
        self.assertEqual(row["arrived by"], "Direct")
        self.assertEqual(row["first seen"], "2026-08-01")
        self.assertEqual(row["returning"], "yes")
        self.assertIn("1 people", log["count_label"])

    def test_an_absent_reader_leaves_the_tab_standing(self) -> None:
        """A month with no leaflet must not take the client's application down."""
        tab = _analytics(_context(analytics_records=None))
        log = next(t["panel_payload"] for t in tab["tabs"] if t["id"] == "visitors")
        self.assertEqual(log["rows"], [])
        self.assertTrue(log["empty_text"])

    def test_a_reader_that_throws_is_survived(self) -> None:
        def boom(period=""):
            raise RuntimeError("no leaflet")

        tab = _analytics(_context(analytics_records=boom))
        self.assertTrue(tab["tabs"])


class ItStillWorksWithoutTheLiveRollup(unittest.TestCase):
    """The months come from the datum; everything drawn from the rollup is additive.

    A summary reader that fails must cost the charts it feeds and NOT the tab — the same
    posture every other seam here takes.
    """

    def test_the_months_alone_still_render_a_tab(self) -> None:
        tab = _analytics(_context(analytics_summary=lambda days=90: {}))
        self.assertEqual(tab["container"], "tabbed")
        months = next(t["panel_payload"] for t in tab["tabs"] if t["id"] == "months")
        self.assertEqual(months["row_count"], 2)

    def test_a_throwing_reader_is_survived(self) -> None:
        def boom(days=90):
            raise RuntimeError("leaflets unreadable")

        tab = _analytics(_context(analytics_summary=boom))
        self.assertTrue(tab["tabs"])

    def test_no_months_and_no_rollup_reports_the_seam(self) -> None:
        tab = _analytics(_context(analytics=None, analytics_summary=lambda days=90: {}))
        self.assertEqual(tab["container"], "record_table")


class TheStripIsTheNavigatorItWasDescribedAs(unittest.TestCase):
    """It shipped described as "the growth chart and the period navigator in one object"
    and was a picture: no `param`, so the columns called nothing; and `_visitor_log` asked
    for the latest month whatever was pressed. These are the checks that tell a control
    from a drawing of one."""

    def _strip(self, tab):
        overview = next(t["panel_payload"] for t in tab["tabs"] if t["id"] == "overview")
        return _panes(overview)[0]

    def _log(self, tab):
        return next(t["panel_payload"] for t in tab["tabs"] if t["id"] == "visitors")

    def test_a_chosen_period_is_the_month_the_log_asks_for(self) -> None:
        """THE assertion the original bug needed. The payload was right either way; what
        was wrong was the argument the reader was called with."""
        reader = _RecordingRecords()
        _analytics(_context(analytics_records=reader),
                   query={ANALYTICS_PERIOD: "2026-07"})
        self.assertEqual(reader.asked, ["2026-07"])

    def test_with_nothing_chosen_it_asks_for_the_latest_month(self) -> None:
        """The month the strip lights, not `""`. The store resolves `""` to its own newest
        leaflet, which is a second opinion about "latest" — and the two disagree the day a
        leaflet is written for a month the datum has not folded in yet, leaving the strip
        lighting one column while the log below reads another."""
        reader = _RecordingRecords()
        _analytics(_context(analytics_records=reader))
        self.assertEqual(reader.asked, ["2026-08"])

    def test_choosing_a_period_lights_that_column(self) -> None:
        strip = self._strip(_analytics(query={ANALYTICS_PERIOD: "2026-07"}))
        self.assertEqual(strip["active"], "2026-07")

    def test_the_months_table_flags_the_selection(self) -> None:
        """A control that changes nothing a reader can see on the next tab is
        indistinguishable from one that did not fire."""
        tab = _analytics(query={ANALYTICS_PERIOD: "2026-07"})
        months = next(t["panel_payload"] for t in tab["tabs"] if t["id"] == "months")
        self.assertEqual(months["row_class_key"], "selected")
        flagged = [r["period"] for r in months["rows"] if r["selected"]]
        self.assertEqual(flagged, ["2026-07"])
        # `selected` marks the row without becoming a cell; the highlight says it.
        self.assertNotIn("selected", months["columns"])

    def test_the_sub_tab_and_the_period_are_different_keys(self) -> None:
        """A nested control must not move its parent. Sharing `ANALYTICS_QUERY` would
        throw the reader back to Overview the moment they picked a month on Visitors."""
        from micyte.tools.pim_overview import TAB_QUERY

        self.assertNotIn(ANALYTICS_PERIOD, {ANALYTICS_QUERY, TAB_QUERY})



class AVanishedMonthSaysSoRatherThanLookingBroken(unittest.TestCase):
    """A saved link naming a month that is no longer kept. `_posts_pane`'s stale slug is
    the established shape: give them the nearest thing that exists AND say why."""

    def setUp(self) -> None:
        self.reader = _RecordingRecords()
        self.tab = _analytics(_context(analytics_records=self.reader),
                              query={ANALYTICS_PERIOD: "2026-01"})
        self.strip = _panes(next(t["panel_payload"] for t in self.tab["tabs"]
                                 if t["id"] == "overview"))[0]
        self.log = next(t["panel_payload"] for t in self.tab["tabs"]
                        if t["id"] == "visitors")

    def test_it_falls_back_to_the_latest(self) -> None:
        self.assertEqual(self.strip["active"], "2026-08")
        self.assertEqual(self.reader.asked, ["2026-08"])

    def test_it_names_the_month_it_could_not_give_them(self) -> None:
        self.assertIn("Jan 2026", self.strip["note"])
        self.assertIn("Aug 2026", self.strip["note"])

    def test_the_visitor_log_carries_the_same_explanation(self) -> None:
        """Where a link naming that month lands. An unexplained August under a request for
        January reads as a control that ignored them."""
        self.assertIn("Jan 2026", self.log["notice"])

    def test_the_bot_note_is_kept_beside_it(self) -> None:
        """The strip draws one `note`; the stale line joins it rather than replacing the
        sentence that explains the shaded foot of every column."""
        self.assertIn("automated traffic", self.strip["note"])

    def test_a_month_that_exists_says_nothing_extra(self) -> None:
        tab = _analytics(query={ANALYTICS_PERIOD: "2026-07"})
        log = next(t["panel_payload"] for t in tab["tabs"] if t["id"] == "visitors")
        self.assertEqual(log["notice"], "")


class TheWindowLabelIsReadOffTheRollup(unittest.TestCase):
    """"last 90 days" was a hardcoded string, true only because nothing in the tab could
    ask for another window. A label restating a constant is a claim the code does not
    own."""

    def _arrivals(self, live):
        tab = _analytics(_context(analytics_summary=lambda days=90: live))
        overview = next(t["panel_payload"] for t in tab["tabs"] if t["id"] == "overview")
        return next(p for p in _panes(overview)
                    if p.get("title") == "How people arrived")

    def test_it_names_the_span_the_rollup_reports(self) -> None:
        self.assertEqual(self._arrivals(LIVE)["count_label"], "1 Jun to 29 Aug 2026")

    def test_the_year_is_said_once_when_both_ends_share_it(self) -> None:
        live = dict(LIVE, period={"start": "2025-12-15", "end": "2026-03-15"})
        self.assertEqual(self._arrivals(live)["count_label"],
                         "15 Dec 2025 to 15 Mar 2026")

    def test_a_rollup_that_names_no_window_makes_no_claim(self) -> None:
        live = {k: v for k, v in LIVE.items() if k != "period"}
        arrivals = self._arrivals(live)
        self.assertEqual(arrivals["count_label"], "")
        self.assertNotIn("90", arrivals["empty_text"])


class TheSubTabHasItsOwnParameter(unittest.TestCase):
    def test_it_selects_and_falls_back(self) -> None:
        self.assertEqual(_analytics(query={ANALYTICS_QUERY: "visitors"})["active_tab"],
                         "visitors")
        self.assertEqual(_analytics(query={ANALYTICS_QUERY: "nonsense"})["active_tab"],
                         "overview")

    def test_it_is_not_the_parents(self) -> None:
        from micyte.tools.pim_overview import TAB_QUERY
        self.assertNotEqual(ANALYTICS_QUERY, TAB_QUERY)


class FiguresAreSaidInWords(unittest.TestCase):
    def test_a_period_reads_as_a_month(self) -> None:
        """A chart axis reading "7/26" makes the reader do arithmetic to find last month."""
        self.assertEqual(_month_label("2026-07"), "Jul")
        self.assertEqual(_month_label("2026-07", long=True), "Jul 2026")
        self.assertEqual(_month_label("garbage"), "garbage")

    def test_a_duration_reads_as_a_duration(self) -> None:
        self.assertEqual(_seconds(5775), "6s")
        self.assertEqual(_seconds(125000), "2m 5s")
        self.assertEqual(_seconds(0), "—")

    def test_machine_keys_are_translated(self) -> None:
        self.assertEqual(_pretty("human"), "People")
        self.assertEqual(_pretty("bot"), "Machines")
        self.assertEqual(_pretty("direct"), "Typed or bookmarked")


SEARCH = {
    "engine": "Findr", "connected": True, "why_not": "", "domains": ["example.com"],
    "through": "2026-08-27", "window_days": 28, "stale": False, "empty": False,
    "totals": {"clicks": 37, "impressions": 1240, "position": 14.2, "click_rate": 0.0298},
    "previous": {"clicks": 22, "impressions": 910, "position": 17.9, "click_rate": 0.0242},
    "weeks": [{"key": "2026-08-14", "through": "2026-08-20", "clicks": 8, "impressions": 318},
              {"key": "2026-08-21", "through": "2026-08-27", "clicks": 13, "impressions": 369}],
    "queries": [{"key": "gutter cleaning", "clicks": 9, "impressions": 412, "position": 11.3},
                {"key": "deck staining", "clicks": 0, "impressions": 61, "position": 31.0}],
    "pages": [{"key": "https://example.com/services.html?x=1", "clicks": 14,
               "impressions": 402, "position": 12.0}],
}


def _overview(live):
    tab = _analytics(_context(analytics_summary=lambda days=90: live))
    return next(t["panel_payload"] for t in tab["tabs"] if t["id"] == "overview")


class TheTabIsReadInSections(unittest.TestCase):
    """Operator, 2026-12-04: the tab "may need revampped to offer select user friendly
    information viual GUI sections", and the host's search figures join it."""

    def test_the_sections_are_named_in_the_order_a_reader_asks(self) -> None:
        """Each chart's own title is its section's heading (2026-12-06, the owner's design
        handoff, screen 06). A group wore a second heading over its first chart's ("At a
        glance", "Visitors", "What people read", "Who they are"), which said one thing
        twice at one size. The order is the grouping; only the search engine's figures
        keep a heading of their own, and it says their span once."""
        overview = _overview({**LIVE, "search": SEARCH})
        self.assertEqual([p.get("label") for p in overview["panes"] if p.get("label")],
                         ["Found on Findr: 28 days to 27 Aug"])
        self.assertEqual(overview["panes"][0]["panel_payload"]["container"], "stat_tiles")
        titles = [p["title"] for p in _panes(overview)]
        self.assertEqual(titles[:2], ["Visitors by month", "How people arrived"])
        self.assertEqual(titles[2:5], ["Times shown in results, week by week",
                                       "What people searched for", "Pages shown in results"])
        self.assertEqual(titles[5:9], ["Most read pages", "Where they came from",
                                       "Devices", "People and machines"])

    def test_the_tiles_say_what_each_figure_is_up_from(self) -> None:
        # A whole month is set beside the one before it.
        whole = {**LIVE, "period": {"start": "2026-06-03", "end": "2026-08-31"}}
        tiles = _overview({**whole, "search": SEARCH})["panes"][0]["panel_payload"]
        self.assertEqual(tiles["container"], "stat_tiles")
        said = [(t["value"], t["label"]) for t in tiles["tiles"]]
        # "Visitors", the word the section under it already wears and the one drawn for
        # Home's tile (the design handoff, 2026-12-06); the tile said "people".
        self.assertEqual(said[0], ("58", "visitors in Aug 2026 · 56 in Jul"))
        self.assertEqual(said[1], ("153", "pages read in Aug 2026"))
        # A month still running is said to be, and is set beside nothing: the whole of
        # July next to part of August read as a fall (the fixture's rollup ends 29 Aug).
        running = _overview({**LIVE, "search": SEARCH})["panes"][0]["panel_payload"]
        self.assertEqual([t["label"] for t in running["tiles"]][:2],
                         ["visitors in Aug 2026 so far", "pages read in Aug 2026 so far"])
        self.assertEqual(said[2], ("1,240", "times shown on Findr · last 28 days"))
        self.assertEqual(said[3], ("37", "visits from Findr · last 28 days"))
        # A tile opens nothing here, so it names no tab: the renderer draws it as a figure.
        self.assertFalse([t for t in tiles["tiles"] if t.get("tab")])

    def test_search_is_drawn_one_measure_to_a_chart_and_says_whose_figures_they_are(self) -> None:
        section = next(p["panel_payload"] for p in _overview({**LIVE, "search": SEARCH})["panes"]
                       if str(p.get("label") or "").startswith("Found on Findr"))
        tiles = section["panes"][0]["panel_payload"]
        # The span is the section's heading; the figures wear no second one under it.
        self.assertEqual(tiles["title"], "")
        self.assertEqual([t["value"] for t in tiles["tiles"]], ["1,240", "37", "3%", "14.2"])
        self.assertIn("910 the 28 days before", tiles["tiles"][0]["label"])
        weeks, searched, shown = _panes(section)
        self.assertEqual((weeks["mode"], [s["count"] for s in weeks["series"]]),
                         ("series", [318, 369]))
        # No `param`: nothing can be picked from it, and the renderer draws no button.
        self.assertNotIn("param", weeks)
        self.assertIn("Findr's own, through 27 Aug", weeks["note"])
        self.assertEqual([(s["key"], s["count"]) for s in searched["series"]],
                         [("gutter cleaning", 412), ("deck staining", 61)])
        self.assertEqual(searched["note"], "1 of these 2 searches brought 9 visits.")
        # A page is named by its path; its host is kept only when two sites are covered.
        self.assertEqual(shown["series"], [{"key": "/services.html?x=1", "count": 402}])
        self.assertTrue(searched["one_hue"] and shown["one_hue"])

    def test_a_host_with_no_search_source_draws_no_section_about_one(self) -> None:
        for search in ({}, {"connected": False, "why_not": "not_set_up"},
                       {"connected": False, "why_not": "no_site"}):
            panes = _overview({**LIVE, "search": search} if search else LIVE)["panes"]
            self.assertFalse([p for p in panes if str(p.get("label") or "").startswith("Found")],
                             search)

    def test_a_site_not_connected_or_not_yet_reported_says_which(self) -> None:
        def said(search):
            section = next(p["panel_payload"]
                           for p in _overview({**LIVE, "search": search})["panes"]
                           if str(p.get("label") or "").startswith("Found"))
            return section["empty_text"]

        self.assertIn("not connected for this site yet",
                      said({"connected": False, "why_not": "not_shared", "engine": "Findr"}))
        self.assertIn("Findr has no figures for this site yet",
                      said({"connected": True, "empty": True, "engine": "Findr"}))

    def test_a_ranking_is_one_colour(self) -> None:
        ranked = [p for p in _panes(_overview({**LIVE, "search": SEARCH}))
                  if p.get("container") == "chart" and p.get("mode") == "rank"]
        self.assertGreaterEqual(len(ranked), 5)
        self.assertTrue(all(p.get("one_hue") for p in ranked), [p["title"] for p in ranked])


if __name__ == "__main__":
    unittest.main()
