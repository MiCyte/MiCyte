"""What the CRM's Home says about the work besides its month: what is still open, and the year.

The operator, 2026-11-30: *"Jobs Open (... incase a job is created with no set date, job
profiles can keep 'open' true false Boolean fields incase the job is set but a customer never
responds)"* and *"A section below open jobs might just be like analytics for jobs. Year net
income, average price per job type and number of jobs, doors knocked, etc."*

Both are read off `_crm_jobs`' one shape, so a job booked as a log row and a job booked as a
document are counted the same way. Pure: the caller reads the store once
(`calendar_viewer.calendar_and_jobs`) and hands the jobs here.

## What is counted, and what is not said

* A job belongs to the YEAR its first day is in. A job with no date yet belongs to no year;
  it is in Jobs open instead, and the year says how many it left out.
* INCOME is the prices recorded on the jobs. Nothing here records an expense, so the figure
  is named "income from jobs" and never "net": a net figure with no costs in it would be the
  gross figure wearing the wrong word.
* An AVERAGE is over the jobs that carry a price. A job with none is counted as a job and left
  out of the average, and the count of those is given beside it, so $300 over 2 of 5 jobs is
  never read as $300 a job.
* PER JOB TYPE, a job counts once for each type it holds. Its price counts toward a type when
  the price is that type's: the service's own price, or the job's when it holds one type
  only. A job of three types with one price for the lot adds to each count and to no average,
  because splitting it would be a guess.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from micyte.core.datum_ops import archetype_shape as ash
from micyte.core.datum_ops.datum_resolve import as_text

from ._hops_dates import hops_token_to_date
from ._viewscope import _row_values

#: Why a job is in Jobs open, in the words the page shows.
WAITING, NO_DATE = "waiting", "no_date"
REASONS = {WAITING: "Waiting on the customer", NO_DATE: "No date yet"}


def first_day(job: dict[str, Any]) -> str:
    """The job's first day, ``YYYY-MM-DD``, or ``""`` for a job with no date."""
    days = sorted(as_text(e.get("day")) for e in job.get("events") or () if as_text(e.get("day")))
    return days[0] if days else ""


def price_cents(job: dict[str, Any]) -> int | None:
    """What the job is recorded as paying: its own price, else its services' summed, else
    ``None`` (not 0: an unpriced job is not a free one)."""
    own = job.get("price_cents")
    if isinstance(own, int):
        return own
    priced = [s["price_cents"] for s in job.get("services") or ()
              if isinstance(s.get("price_cents"), int)]
    return sum(priced) if priced else None


def open_jobs(jobs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The jobs still open: flagged as waiting on the customer, or with no date yet.

    Waiting first (someone owes an answer), then undated; each by title. A job both waiting
    and undated is listed once, as waiting.
    """
    out: list[dict[str, Any]] = []
    for job in jobs:
        undated = not first_day(job)
        if not (job.get("open") or undated):
            continue
        reason = WAITING if job.get("open") else NO_DATE
        out.append({
            "title": as_text(job.get("title")) or as_text(job.get("note")) or "A job",
            "who": as_text(job.get("who")), "where": as_text(job.get("where")),
            "kinds": [as_text(k) for k in job.get("kinds") or () if as_text(k)],
            "day": first_day(job),
            "price_cents": price_cents(job),
            "reason": reason, "reason_label": REASONS[reason],
            "document": as_text(job.get("document")),
            "datum_address": as_text(job.get("datum_address")),
            "source": as_text(job.get("source")),
        })
    out.sort(key=lambda j: (j["reason"] != WAITING, j["title"].casefold()))
    return out


def _average(total: int, count: int) -> int | None:
    return round(total / count) if count else None


def year_summary(jobs: list[dict[str, Any]], *, year: int,
                 knocks: int | None = None) -> dict[str, Any]:
    """The year so far: jobs, income from jobs, the average, per job type, doors knocked."""
    counted = [j for j in jobs if first_day(j)[:4] == str(year)]
    undated = sum(1 for j in jobs if not first_day(j))
    income = priced = 0
    types: dict[str, dict[str, int]] = {}
    for job in counted:
        cents = price_cents(job)
        if cents is not None:
            income += cents
            priced += 1
        services = [s for s in job.get("services") or () if as_text(s.get("kind"))]
        kinds = list(dict.fromkeys(as_text(s["kind"]) for s in services))
        for kind in kinds:
            entry = types.setdefault(kind, {"jobs": 0, "priced": 0, "income": 0})
            entry["jobs"] += 1
            own = [s["price_cents"] for s in services
                   if as_text(s["kind"]) == kind and isinstance(s.get("price_cents"), int)]
            share = sum(own) if own else (cents if len(kinds) == 1 else None)
            if share is not None:
                entry["priced"] += 1
                entry["income"] += share
    by_type = [{
        "kind": kind, "jobs": entry["jobs"], "priced_jobs": entry["priced"],
        "income_cents": entry["income"],
        "average_cents": _average(entry["income"], entry["priced"]),
    } for kind, entry in types.items()]
    by_type.sort(key=lambda t: (-t["jobs"], t["kind"].casefold()))
    return {
        "year": year,
        "jobs": len(counted),
        "priced_jobs": priced,
        "income_cents": income,
        "average_cents": _average(income, priced),
        "by_type": by_type,
        "doors_knocked": knocks,
        "undated_jobs": undated,
        # Said, so the page can name the figure honestly (see the module docstring).
        "expenses_recorded": False,
    }


def knocks_in_year(document: Any, *, sandbox: str, archetype: Any, authority: Any,
                   year: int) -> int:
    """How many doors the canvassing log records knocking on in ``year``: every knock, not
    the latest per house (`canvass_manager.latest_visits` answers that other question)."""
    if document is None or archetype is None or authority is None:
        return 0
    count = 0
    for row in getattr(document, "rows", ()) or ():
        if not archetype.covers(ash.row_shape(row.raw, sandbox=sandbox)):
            continue
        values = _row_values(ash._row_head(row.raw), namespace=sandbox)
        token = next((v for v in values.get("utc", ()) if v), "")
        day = hops_token_to_date(authority, token) if token else None
        if isinstance(day, date) and day.year == year:
            count += 1
    return count


__all__ = ["NO_DATE", "REASONS", "WAITING", "first_day", "knocks_in_year", "open_jobs",
           "price_cents", "year_summary"]
