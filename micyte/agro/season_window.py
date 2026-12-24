"""Can this crop grow in this place inside this window — the one place three facts join.

TASK-2026-11-01-001 phase 4. The operator's architecture, in their own words: *"since every
place has those stages maybe at different times, plantae profiles can also use those
lcl_id's for added fields like 'planted_after' and 'harvested_before' … the value in both
regards [is] kept relative so that a search mechanism for a farm can draw upon only
filtered crops that can grow within a given filtering time window in a place."*

Three facts, three owners, and none of them owns the answer:

* the CROP cites two stages and a number of days — `planted_after`, `harvested_before`,
  `gestation_days` — and says nothing about any county;
* the PLACE says when its ten stages fall, as quadrennial magnitudes
  (`taxonomy/stage_calendar`, 88 counties x 10, minted 2026-11-02);
* the FARMER asks about a window, which is itself two stages or two days.

This module is where they meet, and it is PURE: no store, no portal, no dates of its own.
Three surfaces read it — the Taxa filter, the plot planner, and the seasonal product view —
which is why it is a primitive rather than a query inside one of them.

## A CROP WITH NO WINDOW ANSWERS `unknown`, AND THAT IS THE IMPORTANT CASE

4,119 taxa are in the tree and only a fraction will ever carry a planting window. A filter
that read "no window" as "fits" would quietly offer a farmer bananas; one that read it as
"does not fit" would hide every crop nobody has got round to describing. So the verdict has
THREE values and the middle one is the common one — the shape a UI state wants, and the
reason `Verdict.answer` is not a bool.

## OCCUPANCY CHANGES WHICH QUESTION IS BEING ASKED

A single-season window is the wrong instrument for two of the three kinds the operator
named (D7, 2026-11-01: `annual | perennial | substrate`):

* a PERENNIAL occupies its ground across seasons — asparagus, an apple tree — so "does it
  fit between the last frost and the first" is a question that does not apply to it, and a
  window filter must not drop it;
* a SUBSTRATE crop (the cultivated fungi the operator asked to include) grows on a
  substrate, often indoors, and has no frost relationship at all. Refusing oyster mushrooms
  for want of a frost date would be the filter answering a question nobody asked.

A fourth kind turned up in the data and is not in that list of three: an OVERWINTERING
crop — garlic, winter rye, hairy vetch — is sown in autumn and harvested the following
season. Its window crosses the new year, so the frost pair cannot express it; what a farmer
actually asks about such a crop is whether it may be SOWN in the window they have, and that
is the question answered here. Naming it `annual` would have made every one of them answer
`does_not_fit`, since its recorded window would run backwards.

Only an ANNUAL is actually bounded by the frost pair, and only then is the arithmetic below
the answer.

## THE WINDOW DOES NOT WRAP, AND THAT IS CHECKED

Every magnitude in a place's calendar is in ONE year of the quadrennium — the median year,
by construction (`stage_calendar.qc_median`) — so comparing two of them is subtraction.
A window running from `late_fall` to `very_early_spring` crosses the new year and its
"length" is negative; that is refused rather than computed, because a negative span would
make every crop fit.

## A SECOND DOOR, HELD TO THIS ONE

micyte.com has no server to ask, so `v2_portal_almanac.js` carries a line-for-line port
(`seasonWindow`, and `judgeAll` for `taxonomy_browser.season_verdicts`), used only where no
server can be asked. `fnd_app/tests/e2e/test_the_browser_judges_as_the_server_does.py`
compares the two over every branch, reasons included: a change here needs the same change
there, and the gate says so when it is missing.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

from micyte.agro.stage_calendar import STAGES

__all__ = [
    "ANNUAL",
    "DOES_NOT_FIT",
    "FITS",
    "OCCUPANCIES",
    "OVERWINTERING",
    "PERENNIAL",
    "SUBSTRATE",
    "UNKNOWN",
    "Crop",
    "Place",
    "Verdict",
    "season_window",
    "stage_ordinal",
    "windows_by_node",
]

#: The three verdicts. UNKNOWN is not an error — it is the answer for most of the tree.
FITS = "fits"
DOES_NOT_FIT = "does_not_fit"
UNKNOWN = "unknown"

#: What a crop does with the ground it is given (D7, stored per taxon), plus the fourth
#: kind the seeding measured: a crop sown in autumn for next season is not an annual the
#: frost pair bounds, and calling it one makes its window run backwards.
ANNUAL = "annual"
PERENNIAL = "perennial"
SUBSTRATE = "substrate"
OVERWINTERING = "overwintering"
OCCUPANCIES: tuple[str, ...] = (ANNUAL, PERENNIAL, SUBSTRATE, OVERWINTERING)

#: The kinds a single-season window does not bound. For these the question is not "does it
#: finish in time" but "may it be SOWN in the window I have".
_SOWN_NOT_BOUNDED = (PERENNIAL, OVERWINTERING)


def stage_ordinal(stage: str) -> int:
    """1..10 for a named stage, 0 for anything else.

    The ordinal is the comparison the operator's design rests on: `warm_season` is after
    `last_hard_freeze` by position alone, in any county, with no date looked up.
    """
    try:
        return STAGES.index(str(stage or "")) + 1
    except ValueError:
        return 0


@dataclass(frozen=True)
class Place:
    """One county's ten stages as quadrennial magnitudes: ``stage -> qc day``.

    Partial is allowed and is not the same as absent: a place that knows eight of its ten
    stages can still answer about a crop citing two it knows.
    """

    node: str = ""
    label: str = ""
    stages: Mapping[str, int] = field(default_factory=dict)

    def day(self, stage: str) -> int:
        """The magnitude this place puts on ``stage``, or 0 when it does not say."""
        try:
            return int(self.stages[str(stage)])
        except (KeyError, TypeError, ValueError):
            return 0

    def span(self, early: str, late: str) -> int:
        """Days from ``early`` to ``late`` here, or 0 when either is unknown."""
        first, second = self.day(early), self.day(late)
        return (second - first) if (first and second) else 0


@dataclass(frozen=True)
class Crop:
    """What one taxon needs, in the only terms that travel between counties.

    ``planted_after`` / ``harvested_before`` are STAGE NAMES, never dates —
    `feedback_two_denotations_or_none`: a date here would be a claim about one place that
    every other place would read as its own.
    """

    taxon: str = ""
    label: str = ""
    planted_after: str = ""
    harvested_before: str = ""
    #: Days from sowing to first harvest. 0 means nobody has recorded it.
    gestation_days: int = 0
    occupancy: str = ""

    @property
    def cites_a_window(self) -> bool:
        return bool(stage_ordinal(self.planted_after)
                    and stage_ordinal(self.harvested_before))


@dataclass(frozen=True)
class Verdict:
    """The answer and the sentence that explains it.

    ``earliest`` / ``latest`` are the quadrennial magnitudes the crop may be planted after
    and harvested before IN THIS PLACE, already narrowed by whatever the farmer asked; 0
    when the question did not get that far. A surface shows those two and the days between.
    """

    answer: str
    reason: str
    earliest: int = 0
    latest: int = 0
    days: int = 0

    @property
    def fits(self) -> bool:
        """True only for FITS. UNKNOWN is not a yes, which is the whole point of three."""
        return self.answer == FITS

    def to_dict(self) -> dict[str, object]:
        return {"answer": self.answer, "reason": self.reason, "earliest": self.earliest,
                "latest": self.latest, "days": self.days}


def _asked(place: Place, window: tuple[str | int, str | int] | None) -> tuple[int, int, str]:
    """``(from, to, problem)`` for the farmer's filter, resolved against this place.

    Either end may be a stage name or a magnitude outright, because the two surfaces that
    ask differ: the Taxa filter offers the ten stages, and the plot planner already holds
    the days a contract runs between.
    """
    if not window:
        return 0, 0, ""
    ends: list[int] = []
    for end in window:
        if isinstance(end, int) and not isinstance(end, bool):
            ends.append(int(end))
            continue
        day = place.day(str(end))
        if not day:
            return 0, 0, (f"{place.label or place.node or 'this place'} has no date for "
                          f"{end!r}")
        ends.append(day)
    first, second = ends
    if second <= first:
        return 0, 0, ("the window runs backwards or crosses the new year "
                      f"({first} -> {second}); a season window is one year's")
    return first, second, ""


def season_window(taxon: Crop, place: Place,
                  window: tuple[str | int, str | int] | None = None) -> Verdict:
    """Whether ``taxon`` can grow in ``place`` inside ``window``, and why.

    ``window`` is ``(from, to)`` — stage names or magnitudes — or ``None`` for "any time
    this place allows". The three facts join here and nowhere else.
    """
    asked_from, asked_to, problem = _asked(place, window)
    if problem:
        return Verdict(UNKNOWN, problem)

    occupancy = str(taxon.occupancy or "")
    if occupancy == SUBSTRATE:
        # No frost relationship to have. Judged on how long it takes, if the farmer asked
        # for a window at all, and otherwise simply available.
        if asked_from and taxon.gestation_days:
            room = asked_to - asked_from
            if taxon.gestation_days > room:
                return Verdict(
                    DOES_NOT_FIT,
                    f"needs {taxon.gestation_days} days and the window allows {room}",
                    asked_from, asked_to, room)
        return Verdict(FITS, "grown on a substrate, so no frost date bounds it",
                       asked_from, asked_to, max(0, asked_to - asked_from))

    if occupancy in _SOWN_NOT_BOUNDED:
        told = ("a perennial holds its ground across seasons, so a single-season window "
                "does not bound it" if occupancy == PERENNIAL else
                "sown in autumn and harvested the following season, so this year's first "
                "frost does not bound it")
        sown = place.day(taxon.planted_after) if stage_ordinal(taxon.planted_after) else 0
        if sown and asked_from and not (asked_from <= sown <= asked_to):
            return Verdict(DOES_NOT_FIT,
                           f"sown after {taxon.planted_after}, which this window does not "
                           f"reach ({asked_from}-{asked_to})", asked_from, asked_to, 0)
        if sown and stage_ordinal(taxon.planted_after):
            told = f"{told}; sown after {taxon.planted_after}"
        return Verdict(FITS, told, max(sown, asked_from) or sown or asked_from,
                       asked_to or 0, max(0, asked_to - asked_from))

    if not taxon.cites_a_window:
        missing = [name for name, value in (("planted_after", taxon.planted_after),
                                            ("harvested_before", taxon.harvested_before))
                   if not stage_ordinal(value)]
        return Verdict(UNKNOWN, "no planting window is recorded for this taxon "
                                f"({' and '.join(missing)} unset)")
    if stage_ordinal(taxon.harvested_before) <= stage_ordinal(taxon.planted_after):
        return Verdict(UNKNOWN, f"{taxon.planted_after} is not before "
                                f"{taxon.harvested_before}, so the recorded window is not "
                                f"a window")

    opens, closes = place.day(taxon.planted_after), place.day(taxon.harvested_before)
    if not opens or not closes:
        unknown = taxon.planted_after if not opens else taxon.harvested_before
        return Verdict(UNKNOWN, f"{place.label or place.node or 'this place'} has no date "
                                f"for {unknown}")

    earliest = max(opens, asked_from) if asked_from else opens
    latest = min(closes, asked_to) if asked_to else closes
    room = latest - earliest
    if room <= 0:
        return Verdict(DOES_NOT_FIT,
                       f"its season here ({opens}-{closes}) does not overlap the window "
                       f"asked for ({asked_from}-{asked_to})", earliest, latest, 0)
    if taxon.gestation_days and taxon.gestation_days > room:
        return Verdict(DOES_NOT_FIT,
                       f"needs {taxon.gestation_days} days and this window allows {room}",
                       earliest, latest, room)
    told = (f"{room} days between {taxon.planted_after} and {taxon.harvested_before} here"
            if not taxon.gestation_days else
            f"needs {taxon.gestation_days} days and this window allows {room}")
    return Verdict(FITS, told, earliest, latest, room)


def windows_by_node(stored: Mapping[str, Crop],
                    parents: Mapping[str, str]) -> dict[str, tuple[Crop, str]]:
    """``node -> (crop, the node whose record answered)`` for every node that can answer.

    A WINDOW IS RECORDED AT THE SPECIES AND INHERITED DOWN. 2,731 of the tree's 4,119 nodes
    are cultivars; `Brandywine` wants the same stages as `Solanum lycopersicum` and nobody
    is going to write them out 2,731 times — and if they did, a correction would have to be
    made in 2,731 places. So a node with no record of its own takes its nearest ancestor's,
    and the second element says which node that was, so a surface can tell a recorded window
    from an inherited one exactly as `rank` tells stored from inferred.

    An own record always wins, however shallow the ancestor that would otherwise supply one:
    a cultivar bred for a shorter season is the case this exists for.
    """
    out: dict[str, tuple[Crop, str]] = {}
    for node, crop in stored.items():
        out[str(node)] = (crop, str(node))
    for node in parents:
        if str(node) in out:
            continue
        seen: set[str] = set()
        cursor = str(parents.get(node) or "")
        while cursor and cursor not in seen:
            seen.add(cursor)
            if cursor in stored:
                out[str(node)] = (stored[cursor], cursor)
                break
            cursor = str(parents.get(cursor) or "")
    return out
