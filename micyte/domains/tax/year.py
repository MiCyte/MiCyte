"""What the law says for one tax year, as data, and where each figure was read.

``years/<year>.json`` beside this file is a year: its rates, its limits, the dates money is
due, and which line of a form each ledger line lands on. Nothing in the package names one
of those numbers in code. A new year is a new file.

**A figure without a source does not load.** Every section says where it was read and how
far to trust it:

``final``
    read from the published form, instruction or notice itself.
``draft``
    read from a draft the publisher marked as one. It may change.
``read``
    read at second hand (a summary of the page) and checked by arithmetic.

Anything not ``final`` is *provisional*, and a worksheet that uses it says so beside the
number. A rate remembered from another year is the error this file exists to prevent:
2026 has two mileage rates, so a rate is a list of dated ranges and a trip's day picks one.

Pure: no store, no clock.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from fractions import Fraction
from itertools import pairwise
from pathlib import Path
from typing import Any

SCHEMA = "micyte.tax.year.v1"
STATES: tuple[str, ...] = ("final", "draft", "read")
#: What a state is called beside a number that used it.
STATE_SAYS: dict[str, str] = {
    "final": "",
    "draft": "from a draft form",
    "read": "read at second hand",
}
#: The sections a year must hold for a return to be figured from it.
SECTIONS: tuple[str, ...] = (
    "standard_deduction", "income_tax", "self_employment_tax", "additional_medicare_tax",
    "mileage", "meals", "schedule_c", "qualified_business_income", "estimated_tax",
)
#: Top-level keys that describe the file and are not figures.
_ABOUT = frozenset({"schema", "year", "jurisdiction", "read_on", "note", "filing_statuses"})

_DIR = Path(__file__).with_name("years")


class YearRefused(ValueError):
    """The year's data cannot be used, and why."""


def _fraction(value: Any) -> Fraction:
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        raise YearRefused(f"{value!r} is not a number")
    # A float is read by what it PRINTS as: 72.5 and 0.9, not their binary neighbours.
    return Fraction(Decimal(repr(value))) if isinstance(value, float) else Fraction(value)


def _day(text: Any, *, what: str) -> date:
    try:
        return date.fromisoformat(str(text))
    except ValueError:
        raise YearRefused(f"{what}: {text!r} is not a day") from None


@dataclass(frozen=True)
class Section:
    """One group of figures, with where it was read."""

    key: str
    state: str
    source: str
    data: dict[str, Any] = field(default_factory=dict)

    @property
    def provisional(self) -> bool:
        return self.state != "final"


@dataclass(frozen=True)
class MileRate:
    first: date
    last: date
    #: Cents a mile, exactly: 72.5 is a fraction and not a float.
    cents: Fraction


@dataclass(frozen=True)
class TaxYear:
    """One year's figures. Money is whole dollars as the forms print it; a rate is exact."""

    year: int
    jurisdiction: str
    read_on: str
    statuses: dict[str, str]
    sections: dict[str, Section]

    def section(self, key: str) -> Section:
        return self.sections[key]

    def provisional(self, *keys: str) -> tuple[str, ...]:
        """Those of ``keys`` whose figures are not final, in the order asked."""
        return tuple(k for k in keys if self.sections[k].provisional)

    def status(self, status: str) -> str:
        if status not in self.statuses:
            raise KeyError(f"{status!r} is not a filing status of {self.year}")
        return status

    # ---- the figures, each read through the one place that knows its shape ------------

    def standard_deduction(self, status: str) -> int:
        return int(self.sections["standard_deduction"].data["amounts"][self.status(status)])

    def schedule(self, status: str) -> tuple[tuple[int, Fraction], ...]:
        """``((over, percent), ...)``: each rate applies to income over its first figure."""
        rows = self.sections["income_tax"].data["schedules"][self.status(status)]
        return tuple((int(over), _fraction(percent)) for over, percent in rows)

    def mile_rates(self) -> tuple[MileRate, ...]:
        return tuple(
            MileRate(_day(r["from"], what="mileage"), _day(r["to"], what="mileage"),
                     _fraction(r["cents"]))
            for r in self.sections["mileage"].data["business_cents_per_mile"])

    def mile_rate_on(self, day: str) -> MileRate | None:
        """The rate a trip on ``day`` is worth, or ``None`` for a day no rate covers."""
        try:
            when = date.fromisoformat(str(day)[:10])
        except ValueError:
            return None
        return next((r for r in self.mile_rates() if r.first <= when <= r.last), None)

    def form_line(self, line: str) -> str:
        """Which Schedule C line a ledger line lands on, or ``""`` when it lands on none."""
        return str(self.sections["schedule_c"].data["lines"].get(line, ""))

    def due_dates(self) -> tuple[date, ...]:
        return tuple(_day(d, what="estimated tax")
                     for d in self.sections["estimated_tax"].data["due"])

    def percent(self, section: str, key: str) -> Fraction:
        return _fraction(self.sections[section].data[key])

    def dollars(self, section: str, key: str) -> int:
        return int(self.sections[section].data[key])


def read_year(payload: Any) -> TaxYear:
    """Check a year's data and answer it, or refuse and say which figure is the matter."""
    if not isinstance(payload, dict) or payload.get("schema") != SCHEMA:
        raise YearRefused(f"not a {SCHEMA} document")
    year = payload.get("year")
    if isinstance(year, bool) or not isinstance(year, int):
        raise YearRefused("the year is not a whole number")
    statuses = payload.get("filing_statuses")
    if not isinstance(statuses, dict) or not statuses:
        raise YearRefused("no filing statuses")
    sections: dict[str, Section] = {}
    for key, value in payload.items():
        if key in _ABOUT:
            continue
        # EVERY group of figures, and not only the ones this module knows by name: a
        # section added to a year's file is a figure too, and it is the new one that
        # arrives without its source.
        if not isinstance(value, dict):
            raise YearRefused(f"{key}: a figure stands outside any sourced section")
        source = str(value.get("source") or "").strip()
        state = value.get("state")
        if not source:
            raise YearRefused(f"{key}: no source. A figure that names no source is not used")
        if state not in STATES:
            raise YearRefused(f"{key}: state {state!r} is not one of {', '.join(STATES)}")
        sections[key] = Section(key=key, state=state, source=source, data={
            k: v for k, v in value.items() if k not in ("state", "source")})
    missing = [key for key in SECTIONS if key not in sections]
    if missing:
        raise YearRefused(f"{year}: no {', '.join(missing)}")
    out = TaxYear(year=year, jurisdiction=str(payload.get("jurisdiction") or ""),
                  read_on=str(payload.get("read_on") or ""),
                  statuses={str(k): str(v) for k, v in statuses.items()}, sections=sections)
    _check(out)
    return out


def _check(year: TaxYear) -> None:
    """Read every figure once, so a malformed one refuses here and not mid-sum."""
    try:
        for status in year.statuses:
            year.standard_deduction(status)
            rows = year.schedule(status)
            if not rows or rows[0][0] != 0 or [r[0] for r in rows] != sorted({r[0] for r in rows}):
                raise YearRefused(f"income_tax: the {status} schedule does not start at 0 "
                                  "and rise")
            int(year.sections["additional_medicare_tax"].data["over"][status])
            int(year.sections["qualified_business_income"].data[
                "simple_up_to_taxable_income"][status])
        rates = year.mile_rates()
        if not rates:
            raise YearRefused("mileage: no rate")
        for earlier, later in pairwise(rates):
            if (later.first - earlier.last).days != 1:
                raise YearRefused("mileage: the dated ranges leave a gap or overlap")
        if any(r.first > r.last for r in rates):
            raise YearRefused("mileage: a range ends before it starts")
        due = year.due_dates()
        if len(due) != 4 or list(due) != sorted(due):
            raise YearRefused("estimated_tax: four due dates, in order")
        for section, key in (
            ("self_employment_tax", "net_earnings_percent"),
            ("self_employment_tax", "social_security_percent"),
            ("self_employment_tax", "medicare_percent"),
            ("self_employment_tax", "deductible_percent"),
            ("additional_medicare_tax", "percent"), ("meals", "deductible_percent"),
            ("qualified_business_income", "percent"),
            ("estimated_tax", "of_this_year_percent"),
            ("estimated_tax", "of_last_year_percent"),
        ):
            year.percent(section, key)
        year.dollars("self_employment_tax", "owed_from_net_earnings")
        year.dollars("self_employment_tax", "social_security_base")
        for key in ("gross_income", "total_expenses", "net_profit", "form", "lines"):
            if not year.sections["schedule_c"].data.get(key):
                raise YearRefused(f"schedule_c: no {key}")
    except (KeyError, TypeError, ValueError) as exc:
        if isinstance(exc, YearRefused):
            raise
        raise YearRefused(f"{year.year}: a figure is missing or malformed ({exc})") from exc


def years() -> tuple[int, ...]:
    """The years this package holds figures for, newest first."""
    found = [int(p.stem) for p in _DIR.glob("*.json") if p.stem.isdigit()]
    return tuple(sorted(found, reverse=True))


def load_year(year: int) -> TaxYear:
    """The packaged figures for ``year``. ``KeyError`` when the package holds none."""
    path = _DIR / f"{int(year)}.json"
    if not path.is_file():
        raise KeyError(f"no figures for {year}")
    out = read_year(json.loads(path.read_text(encoding="utf-8"), parse_float=Decimal))
    if out.year != int(year):
        raise YearRefused(f"{path.name} holds the figures of {out.year}")
    return out


__all__ = [
    "SCHEMA",
    "SECTIONS",
    "STATES",
    "STATE_SAYS",
    "MileRate",
    "Section",
    "TaxYear",
    "YearRefused",
    "load_year",
    "read_year",
    "years",
]
