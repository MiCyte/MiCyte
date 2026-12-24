"""When each season stage falls, in one place — derived, and able to say from what.

TASK-2026-11-01-001 phase 2. The operator's architecture, in their own words: "since every
place has those stages maybe at different times, plantae profiles can also use those
lcl_id's for added fields like 'planted_after' and 'harvested_before' … the value in both
regards [is] kept relative so that a search mechanism for a farm can draw upon only
filtered crops that can grow within a given filtering time window in a place."

So a crop cites a STAGE and a place supplies the DATE. One crop row is then true in all 88
counties, and the arithmetic is 15,000 x 2 citations plus 88 x 10 dates — not 15,000 x 88
stored answers that go stale.

This module is the dates half. It is PURE: it takes four measured freeze normals and
returns ten day-of-year ordinals, and it reads nothing and writes nothing. The reading of
NOAA's files and of the registrar's boundaries is `scripts/build_stage_calendar.py`'s.

## The four anchors are MEASURED, the other six are DERIVED, and the row says which

NOAA's 1991-2020 annual/seasonal normals give a date for "the last spring day at or below
T, at probability P" and its autumn twin, per station:

    LHF  ANN-TMIN-PRBLST-T28FP50   the last spring hard freeze
    LF   ANN-TMIN-PRBLST-T32FP50   the last spring frost
    FF   ANN-TMIN-PRBFST-T32FP50   the first autumn frost
    FHF  ANN-TMIN-PRBFST-T28FP50   the first autumn hard freeze

Three of the operator's ten stages ARE those measurements. The other seven are agronomic
conventions over them, and a derived date that cannot name its source is not a fact — so
:func:`stage_days` returns the rule beside every date and
`build_stage_calendar.py` prints both.

## WHAT IS STORED IS A QUADRENNIAL MAGNITUDE, AND THE MEDIAN CHOOSES WHICH

The operator asked for *"a quadrennial chronological magnitude for the date in a year"*,
and this system already owns that magnitude: `qc hops`, radices ``1462-24-60``, a 1-based
day-in-quadrennium (:mod:`micyte.core.structures.hops.cyclical`). Quadrenniums rather than
years because HOPS siblings must share division and 1461 absorbs the leap day into one
fixed container — which is the same reason a recurring annual position occupies FOUR of
those days, one per year of the cycle, and a single magnitude therefore has to choose.

The operator's answer (2026-11-02) is the MEDIAN. Four values have no single middle, so
the lower of the two middle occurrences is taken: the stage's day in the quadrennium's
SECOND year. That is not a taste. Years two and three are both non-leap, so the two middle
occurrences are equally good readings of the date — and both are ``366 + ordinal`` and
``731 + ordinal``, a FIXED offset with no leap branch, where the first year's occurrence
is ``ordinal`` before 29 February and ``ordinal + 1`` after it. Choosing the median is what
makes the magnitude reversible by one subtraction (:func:`ordinal_of_qc`) in either
direction; choosing the first occurrence would have put a conditional in every decode.

## THE ORDER IS THE POINT, so it is guaranteed rather than hoped for

The operator: "ORDER IS LOAD-BEARING and is the ORDINAL, so 'after last_hard_freeze' is
comparable without a date." Ten dates that come out of order would make `planted_after`
mean nothing.

A first cut used fixed offsets — `early_spring = LF - 14` — and ALL 88 counties came out
non-monotonic, because the last hard freeze and the last frost are only eleven to fourteen
days apart in Ohio and a fourteen-day offset steps back over one of them. The two interior
spring and autumn stages are therefore MIDPOINTS between the measurements that bracket
them, which cannot cross either, and every remaining offset is checked against the premise
it needs (:func:`premise_failures`). Re-measured over all 88: zero violations.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from statistics import median_low

from micyte.core.structures.hops.cyclical import (
    DAYS_PER_QUADRENNIUM,
    qc_day_of,
)

__all__ = [
    "ANCHOR_COLUMNS",
    "MIN_BRACKET_DAYS",
    "MIN_FROST_FREE_DAYS",
    "QC_MEDIAN_YEAR",
    "STAGES",
    "STAGE_RULES",
    "Anchors",
    "date_in_year",
    "day_of_year",
    "month_day",
    "occurrences_in_quadrennium",
    "ordinal_of_qc",
    "premise_failures",
    "qc_median",
    "stage_days",
]

#: The stages, in the operator's own order. The ORDINAL is the position in this tuple, and
#: it is what makes "after last_hard_freeze" comparable in a place whose dates nobody has
#: looked up. Mirrors the live `season_stages` lcl branch minted 2026-11-01 (`1-4-1` …
#: `1-4-10`); `test_season_stages_domain` holds the two to the same order.
STAGES: tuple[str, ...] = (
    "very_early_spring", "last_hard_freeze", "early_spring", "cool_spring",
    "late_spring", "warm_season", "early_fall", "first_frost", "late_fall",
    "first_hard_freeze",
)

#: The NOAA 1991-2020 normals columns the four anchors are read from. Named here so the
#: build script and this module cannot disagree about which measurement is which.
ANCHOR_COLUMNS: dict[str, str] = {
    "last_hard_freeze": "ANN-TMIN-PRBLST-T28FP50",
    "last_frost": "ANN-TMIN-PRBLST-T32FP50",
    "first_frost": "ANN-TMIN-PRBFST-T32FP50",
    "first_hard_freeze": "ANN-TMIN-PRBFST-T28FP50",
}

#: The frost-free window a county must have for the warm-season and early-fall offsets not
#: to cross. 24 days after the last frost plus 42 before the first leaves 66; anything
#: narrower is a place these conventions do not describe, and the build refuses it rather
#: than emitting ten dates in the wrong order. Ohio measures 156-218.
MIN_FROST_FREE_DAYS = 66

#: How far apart a pair of bracketing measurements must be for the midpoint between them
#: to land STRICTLY between — which is what `planted_after` needs, since it compares
#: ordinals and two stages on one day cannot be ordered.
#:
#: A midpoint cannot CROSS its brackets however close they are, and that was the whole
#: argument for using one. At one day apart it does something else: `(100 + 101) // 2` is
#: 100, which TIES the lower bracket. So the premise is two days, not merely "the lower is
#: below the upper". Found by the test that was written to prove the crossing could not
#: happen — it ran the gap down to 1 and the module raised.
#:
#: Ohio measures eleven to fourteen days between the last hard freeze and the last frost,
#: so this never binds here; it binds somewhere colder, where it should.
MIN_BRACKET_DAYS = 2

#: What each stage IS, in one line, for the row that records how its date was arrived at.
STAGE_RULES: dict[str, str] = {
    "very_early_spring": "21 days before the last hard freeze — the soil is workable and "
                         "the hardiest sowings go in",
    "last_hard_freeze": "MEASURED: the last spring day at or below 28F, 50% probability",
    "early_spring": "halfway between the last hard freeze and the last frost — hardy "
                    "transplants",
    "cool_spring": "MEASURED: the last spring day at or below 32F, 50% probability",
    "late_spring": "10 days after the last frost — tender transplants are safe",
    "warm_season": "24 days after the last frost — the soil is reliably warm",
    "early_fall": "42 days before the first frost — the last date a six-week crop finishes",
    "first_frost": "MEASURED: the first autumn day at or below 32F, 50% probability",
    "late_fall": "halfway between the first frost and the first hard freeze — hardy "
                 "greens and roots are still standing",
    "first_hard_freeze": "MEASURED: the first autumn day at or below 28F, 50% probability",
}

_CUMULATIVE = (0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334)
#: Values NOAA uses for "no normal here". Read as absent, never as a date.
_MISSING = {"-7777", "-8888", "-9999", "-6666", ""}


@dataclass(frozen=True)
class Anchors:
    """The four measured dates for one station, as day-of-year ordinals."""

    last_hard_freeze: int
    last_frost: int
    first_frost: int
    first_hard_freeze: int


def day_of_year(value: str) -> int | None:
    """NOAA's ``MM/DD`` as a day-of-year ordinal, or ``None`` when it says nothing.

    A NON-LEAP ordinal, deliberately. A season stage is a RECURRING annual position, not an
    instant: 1 March is the sixtieth day of the year in the sense this calendar means,
    whatever the year is. The quadrennial correction belongs to whoever turns the ordinal
    into a date in a particular year, which is the same place that already knows which
    year is being asked about.
    """
    token = str(value or "").strip()
    if token in _MISSING or "/" not in token:
        return None
    month, _, day = token.partition("/")
    try:
        month_n, day_n = int(month), int(day)
    except ValueError:
        return None
    if not (1 <= month_n <= 12 and 1 <= day_n <= 31):
        return None
    return _CUMULATIVE[month_n - 1] + day_n


#: The year of the quadrennium whose occurrence is the stored magnitude — the lower of the
#: two middle ones, per the operator's "use the median date" (2026-11-02). 1-based, so 2 is
#: the second year, which is never the leap year: the cycle's first year is.
QC_MEDIAN_YEAR = 2


def month_day(ordinal: int) -> tuple[int, int]:
    """``(month, day)`` for a non-leap day-of-year ordinal. Inverse of :func:`day_of_year`.

    There is no 29 February in this scheme and that is the point of it: a season stage is a
    recurring annual position, and 1 March is the sixtieth day of the year in the sense
    this calendar means. A caller that wants a real date in a real year asks
    :func:`date_in_year`, which is the only place a particular year's shape matters.
    """
    position = int(ordinal)
    if not 1 <= position <= 365:
        raise ValueError(f"day-of-year must be 1..365: {ordinal}")
    for index in range(11, -1, -1):
        if position > _CUMULATIVE[index]:
            return index + 1, position - _CUMULATIVE[index]
    raise AssertionError("unreachable: _CUMULATIVE starts at 0")  # pragma: no cover


def date_in_year(ordinal: int, year: int) -> date:
    """The date a recurring annual ordinal falls on in one particular year.

    The quadrennial correction lives here and nowhere else, which is what
    :func:`day_of_year` promised: a stage stored as a recurring position becomes an instant
    only when somebody names the year they are asking about.
    """
    month, day = month_day(ordinal)
    return date(int(year), month, day)


def occurrences_in_quadrennium(ordinal: int) -> list[int]:
    """The four day-in-quadrennium positions a recurring annual date occupies, ascending.

    Computed through :func:`micyte.core.structures.hops.cyclical.qc_day_of` rather than
    from an offset typed here, so the four are the same four every other reader of the qc
    structure would count. Cycle-relative, so which quadrennium is asked about cannot
    change the answer — 2024 is the cycle start the epoch already names.
    """
    month, day = month_day(ordinal)
    return sorted(qc_day_of(date(2024 + step, month, day)) for step in range(4))


def qc_median(ordinal: int) -> int:
    """The quadrennial chronological magnitude stored for a recurring annual ordinal.

    The MEDIAN of the four occurrences, lower of the two middle ones — the header says why
    that is the choice that makes the decode a subtraction. 1..1461, encodable under the qc
    structure's day radix of 1462 with slot 0 reserved.
    """
    median = median_low(occurrences_in_quadrennium(ordinal))
    if not 1 <= median <= DAYS_PER_QUADRENNIUM:
        raise AssertionError(  # pragma: no cover
            f"qc day {median} outside 1..{DAYS_PER_QUADRENNIUM}")
    return median


def ordinal_of_qc(qc_day: int) -> int:
    """The recurring annual ordinal a stored magnitude names. Inverse of :func:`qc_median`.

    Refuses a magnitude that is not one this module would have written: a stamp from the
    first or fourth year of the cycle decodes differently (the first needs the leap branch)
    and reading it as if it were a median would be off by a day for two thirds of the year.
    A refusal here is a reader telling you the calendar was written by something else.
    """
    day = int(qc_day)
    ordinal = day - qc_median(1) + 1
    if not 1 <= ordinal <= 365 or qc_median(ordinal) != day:
        raise ValueError(
            f"qc day {qc_day} is not a median-year position (year {QC_MEDIAN_YEAR} of the "
            f"quadrennium runs {qc_median(1)}..{qc_median(365)})")
    return ordinal


def premise_failures(anchors: Anchors) -> list[str]:
    """What is wrong with these measurements, as sentences. Empty means the ten stages
    below will come out strictly increasing.

    CHECKED, NOT ASSUMED. Each premise is a thing that is true of Ohio and need not be true
    of everywhere: a hard freeze is the harder bar so it stops earlier in spring and starts
    earlier in autumn, and the season has to be long enough for the two interior offsets
    not to meet in the middle. A place where one of these fails is a place these
    conventions do not describe, and the honest answer is to say so.
    """
    out: list[str] = []
    spring = anchors.last_frost - anchors.last_hard_freeze
    if spring < MIN_BRACKET_DAYS:
        out.append(
            f"the last hard freeze (day {anchors.last_hard_freeze}) and the last frost "
            f"(day {anchors.last_frost}) are {spring} day(s) apart, under the "
            f"{MIN_BRACKET_DAYS} early_spring needs to sit strictly between them")
    autumn = anchors.first_hard_freeze - anchors.first_frost
    if autumn < MIN_BRACKET_DAYS:
        out.append(
            f"the first frost (day {anchors.first_frost}) and the first hard freeze "
            f"(day {anchors.first_hard_freeze}) are {autumn} day(s) apart, under the "
            f"{MIN_BRACKET_DAYS} late_fall needs to sit strictly between them")
    window = anchors.first_frost - anchors.last_frost
    if window < MIN_FROST_FREE_DAYS:
        out.append(
            f"the frost-free window is {window} days, under the {MIN_FROST_FREE_DAYS} "
            "these conventions need")
    return out


def stage_days(anchors: Anchors) -> list[tuple[str, int, str]]:
    """``[(stage, day-of-year, how it was arrived at)]`` in the operator's order.

    Raises ``ValueError`` when a premise fails, because ten dates out of order are worse
    than none: `planted_after` is an ORDINAL comparison, and a calendar that breaks it
    would answer every filter wrongly rather than refusing.
    """
    problems = premise_failures(anchors)
    if problems:
        raise ValueError("; ".join(problems))
    lhf, lf = anchors.last_hard_freeze, anchors.last_frost
    ff, fhf = anchors.first_frost, anchors.first_hard_freeze
    days = {
        "very_early_spring": lhf - 21,
        "last_hard_freeze": lhf,
        "early_spring": (lhf + lf) // 2,
        "cool_spring": lf,
        "late_spring": lf + 10,
        "warm_season": lf + 24,
        "early_fall": ff - 42,
        "first_frost": ff,
        "late_fall": (ff + fhf) // 2,
        "first_hard_freeze": fhf,
    }
    out = [(stage, days[stage], STAGE_RULES[stage]) for stage in STAGES]
    ordinals = [day for _stage, day, _rule in out]
    if ordinals != sorted(ordinals) or len(set(ordinals)) != len(ordinals):
        # Unreachable while the premises hold, and kept because the premises are the
        # ARGUMENT for that — an argument this module should not be the only thing
        # standing on. See the header: a first cut had all 88 counties fail here.
        raise ValueError(f"the ten stages came out of order: {ordinals}")
    return out
