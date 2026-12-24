"""A year added up: each set of books to its net profit, and the one return they make.

Entries come from the ledger (:mod:`micyte.core.datum_ops.tax_ledger`), figures from a
year's data (:mod:`.year`). This module holds the ORDER of the arithmetic and none of its
numbers: which line feeds which, what is subtracted from what.

**What is figured.** For each set of books, a sole proprietor's profit as Schedule C adds
it: what came in, less what went out, meals at the share the year allows, miles at the
rate of the day each was driven. Then, for the one person all the books belong to:
self-employment tax on the profits together, half of it as a deduction, the standard
deduction, the qualified business income deduction in its simple case, income tax from the
year's rate schedule, less what was withheld and sent ahead; and what should have been
paid by each of the year's four dates.

**What is not.** :data:`LEFT_OUT` is on the page beside the result. Above the simple case
the business income deduction is not guessed at: the step says so and the tax is figured
without it, which can only overstate.

**Every figure shows its work.** An :class:`Amount` carries the entries it was summed
from, the words for how it was figured, and the year's sections it used that are not yet
final.

Money is whole cents. A product is rounded to the cent, half up, at each line, as a form
filled in cents would be. Pure: no store, no clock.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from fractions import Fraction
from typing import Any

from micyte.core.datum_ops import tax_ledger as tl
from micyte.core.datum_ops.fiat_datum import format_cents

from .year import TaxYear

#: What the worksheet does not look at. Said on the page, so a missing deduction reads as
#: left out and not as zero.
LEFT_OUT: tuple[str, ...] = (
    "goods bought to resell, and inventory",
    "equipment written off over several years (depreciation)",
    "a home office",
    "health insurance and retirement savings you pay for yourself",
    "credits (children, education, energy, health coverage)",
    "itemized deductions in place of the standard one",
    "gains on things sold, dividends, rent you collect, retirement and Social Security income",
    "a spouse's income and payments, unless you entered them",
    "state, city and school district tax",
)

#: The ledger lines that are a business's own, and so make a set of books a Schedule C.
_BUSINESS_INCOME = ("gross_receipts", "returns_and_allowances", "other_business_income")
#: The ledger lines that belong to the person whichever books they were written in.
_PERSONAL_INCOME = ("wages", "interest", "other_income")
_WITHHELD, _ESTIMATED = "tax_withheld", "estimated_payment"


def usd(cents: int) -> str:
    """Whole cents as money, by the one formatter that spells money (``$1234.56``)."""
    return format_cents(int(cents))


def whole_dollars(amount: int) -> str:
    """A figure a form prints in whole dollars (a limit, a threshold): ``$12400``."""
    return format_cents(int(amount) * 100).removesuffix(".00")


_dollars = whole_dollars


def _percent(value: Fraction) -> str:
    return f"{float(value):g}%"


def _round(value: Fraction) -> int:
    """To a whole cent, half up (half away from zero for a loss)."""
    if value < 0:
        return -_round(-value)
    return int((value * 2 + 1) // 2)


def _share(cents: int, percent: Fraction) -> int:
    return _round(Fraction(cents) * percent / 100)


@dataclass(frozen=True)
class Amount:
    """One figure of the worksheet, with how it was reached."""

    key: str
    says: str
    cents: int
    #: Where it goes on a form, when the year's data says: ``Schedule C, line 22``.
    form: str = ""
    how: str = ""
    #: The ledger rows it was summed from, when it is a sum of entries.
    entries: tuple[str, ...] = ()
    #: The ledger line those entries are of, so a page can open them.
    line: str = ""
    #: The year's sections it used whose figures are not final.
    provisional: tuple[str, ...] = ()


@dataclass(frozen=True)
class Books:
    """One profile's year."""

    profile: str
    #: True when the books hold a business's own lines, and so a Schedule C.
    business: bool
    #: One per ledger line that has entries, in the form's order.
    lines: tuple[Amount, ...]
    gross_income: Amount
    total_expenses: Amount
    net_profit: Amount
    #: Wages, interest, other income, tax withheld and sent ahead, written in these books.
    personal: tuple[Amount, ...]
    notes: tuple[str, ...] = ()

    def line(self, key: str) -> Amount | None:
        return next((a for a in (*self.lines, *self.personal) if a.key == key), None)


@dataclass(frozen=True)
class Quarter:
    """One of the year's due dates, and where the payments stood on it."""

    due: str
    #: This much of the year's tax should have been paid by then.
    to_have_paid: int
    paid: int

    @property
    def short(self) -> int:
        return max(0, self.to_have_paid - self.paid)


@dataclass(frozen=True)
class Return:
    """The year, compiled."""

    year: int
    status: str
    books: tuple[Books, ...]
    #: The person's return, in the order it is figured. Empty when :attr:`blocked`.
    steps: tuple[Amount, ...]
    quarters: tuple[Quarter, ...]
    notes: tuple[str, ...]
    #: Why the return was not figured, when it was not.
    blocked: str = ""
    #: Rows of the ledger in this year that could not be added.
    unadded: tuple[str, ...] = ()

    def step(self, key: str) -> Amount | None:
        return next((a for a in self.steps if a.key == key), None)


def _day(entry: Any) -> date | None:
    try:
        return date.fromisoformat(str(getattr(entry, "day", ""))[:10])
    except ValueError:
        return None


def in_year(entry: Any, year: TaxYear) -> bool:
    """Is this entry part of ``year``?

    By its day, except a payment sent ahead: the last of a year's four payments is due in
    the January after it, so an estimated payment belongs to the year whose run of due
    dates it falls in, from the day after the January date before to the January date.
    """
    when = _day(entry)
    if when is None:
        return False
    if (getattr(entry, "line_name", "") or "") == _ESTIMATED:
        last = year.due_dates()[-1]
        return last.replace(year=last.year - 1) < when <= last
    return when.year == year.year


def _form(year: TaxYear, number: str) -> str:
    return f"{year.section('schedule_c').data['form']}, line {number}" if number else ""


def _books(profile: str, entries: list[Any], year: TaxYear) -> tuple[Books, list[str]]:
    by_line: dict[str, list[Any]] = {}
    unadded: list[str] = []
    for entry in entries:
        line = tl.LINE.get(getattr(entry, "line_name", "") or "")
        value = None if line is None else (
            entry.count if line.measure == tl.COUNT else entry.cents)
        if line is None or value is None:
            unadded.append(entry.address)
            continue
        by_line.setdefault(line.name, []).append(entry)

    def total(name: str) -> int:
        return sum(int(e.cents) for e in by_line.get(name, ()))

    def addresses(name: str) -> tuple[str, ...]:
        return tuple(e.address for e in by_line.get(name, ()))

    notes: list[str] = []
    lines: list[Amount] = []
    expenses = 0
    for line in tl.LINES:
        if line.name not in by_line or line.group not in (tl.EXPENSE, tl.MILES):
            continue
        how, provisional = "", year.provisional("schedule_c")
        if line.group == tl.MILES:
            cents, how, uncovered = _miles(by_line[line.name], year)
            provisional = year.provisional("schedule_c", "mileage")
            if uncovered:
                notes.append(f"{uncovered} mile{'s' if uncovered != 1 else ''} driven on a "
                             f"day {year.year} has no rate for: left out.")
        elif line.name == "meals":
            share = year.percent("meals", "deductible_percent")
            cents = _share(total(line.name), share)
            how = f"{_percent(share)} of {usd(total(line.name))}"
            provisional = year.provisional("schedule_c", "meals")
        else:
            cents = total(line.name)
        expenses += cents
        lines.append(Amount(key=line.name, says=line.says, cents=cents,
                            form=_form(year, year.form_line(line.name)), how=how,
                            entries=addresses(line.name), line=line.name,
                            provisional=provisional))
    if "business_miles" in by_line and "car_and_truck" in by_line:
        notes.append("These books count both miles and actual car costs. For one vehicle "
                     "it is one or the other: the mileage rate already stands for gas, "
                     "repairs and wear.")

    income_lines = [
        Amount(key=name, says=tl.LINE[name].says, cents=total(name),
               form=_form(year, year.form_line(name)), entries=addresses(name), line=name,
               provisional=year.provisional("schedule_c"))
        for name in _BUSINESS_INCOME if name in by_line]
    gross = (total("gross_receipts") - total("returns_and_allowances")
             + total("other_business_income"))
    data = year.section("schedule_c").data
    business = bool(income_lines or lines)
    personal = [
        Amount(key=name, says=tl.LINE[name].says, cents=total(name),
               entries=addresses(name), line=name)
        for name in (*_PERSONAL_INCOME, _WITHHELD, _ESTIMATED) if name in by_line]
    return Books(
        profile=profile, business=business, lines=(*income_lines, *lines),
        gross_income=Amount(
            key="gross_income", says="Gross income", cents=gross,
            form=_form(year, data["gross_income"]),
            how="sales and fees, less refunds, plus other business income"),
        total_expenses=Amount(
            key="total_expenses", says="Total expenses", cents=expenses,
            form=_form(year, data["total_expenses"])),
        net_profit=Amount(
            key="net_profit", says="Net profit or loss", cents=gross - expenses,
            form=_form(year, data["net_profit"]), how="gross income less total expenses"),
        personal=tuple(personal), notes=tuple(notes),
    ), unadded


def _miles(entries: list[Any], year: TaxYear) -> tuple[int, str, int]:
    """What the miles are worth: each trip at the rate of the day it was driven.

    Miles are summed within a rate's dates and the product rounded once, so a year of
    three-mile trips at 72.5 cents is not a year of half-cents rounded up.
    """
    per_rate: dict[Any, int] = {}
    uncovered = 0
    for entry in entries:
        rate = year.mile_rate_on(getattr(entry, "day", ""))
        if rate is None:
            uncovered += int(entry.count)
            continue
        per_rate[rate] = per_rate.get(rate, 0) + int(entry.count)
    cents, parts = 0, []
    for rate in sorted(per_rate, key=lambda r: r.first):
        cents += _round(per_rate[rate] * rate.cents)
        parts.append(f"{per_rate[rate]:,} mile{'s' if per_rate[rate] != 1 else ''} at "
                     f"{float(rate.cents):g} cents")
    return cents, ", ".join(parts), uncovered


def tax_on(taxable: int, schedule: tuple[tuple[int, Fraction], ...]) -> tuple[int, str]:
    """Income tax on ``taxable`` cents by a rate schedule, and the words for how."""
    if taxable <= 0:
        return 0, "nothing is taxable"
    total, base, top = Fraction(0), Fraction(0), schedule[0]
    for index, (over, percent) in enumerate(schedule):
        floor = over * 100
        if taxable <= floor:
            break
        ceiling = schedule[index + 1][0] * 100 if index + 1 < len(schedule) else None
        span = (min(taxable, ceiling) if ceiling is not None else taxable) - floor
        base, top = total, (over, percent)
        total += Fraction(span) * percent / 100
    over, percent = top
    how = (f"{_percent(percent)} of it" if over == 0 else
           f"{usd(_round(base))} plus {_percent(percent)} of what is over {_dollars(over)}")
    return _round(total), how


def compile_year(entries: Iterable[Any], *, year: TaxYear, status: str,
                 profiles: Iterable[str] = ()) -> Return:
    """Add the year up.

    ``entries`` are ledger entries with their labels resolved (``profile_name``,
    ``line_name``) and their day as ``YYYY-MM-DD``. ``profiles`` names every set of books
    in the order to show them, so one with nothing written still has its column.
    """
    year.status(status)
    mine = [e for e in entries if in_year(e, year)]
    order = list(dict.fromkeys([*profiles, *(e.profile_name or e.profile for e in mine)]))
    books: list[Books] = []
    unadded: list[str] = []
    for profile in order:
        made, left = _books(
            profile, [e for e in mine if (e.profile_name or e.profile) == profile], year)
        books.append(made)
        unadded.extend(left)
    notes = [note for b in books for note in b.notes]
    if unadded:
        count = len(unadded)
        return Return(
            year=year.year, status=status, books=tuple(books), steps=(), quarters=(),
            notes=tuple(notes), unadded=tuple(unadded),
            blocked=("1 entry of this year cannot be added: its line is not one the "
                     "ledger knows. The return is not figured until it is put right."
                     if count == 1 else
                     f"{count} entries of this year cannot be added: their lines are not "
                     "ones the ledger knows. The return is not figured until they are put "
                     "right."))

    def person(key: str) -> tuple[int, tuple[str, ...]]:
        found = [a for b in books for a in b.personal if a.key == key]
        return sum(a.cents for a in found), tuple(x for a in found for x in a.entries)

    steps: list[Amount] = []

    def step(key: str, says: str, cents: int, *, how: str = "", form: str = "",
             uses: tuple[str, ...] = (), entries: tuple[str, ...] = (), line: str = "") -> int:
        steps.append(Amount(key=key, says=says, cents=cents, form=form, how=how,
                            entries=entries, line=line, provisional=year.provisional(*uses)))
        return cents

    wages, wage_rows = person("wages")
    interest, interest_rows = person("interest")
    other, other_rows = person("other_income")
    if wage_rows:
        step("wages", "Wages", wages, entries=wage_rows, line="wages")
    if interest_rows:
        step("interest", "Interest", interest, entries=interest_rows, line="interest")
    if other_rows:
        step("other_income", "Other income", other, entries=other_rows, line="other_income")

    shops = [b for b in books if b.business]
    profit = sum(b.net_profit.cents for b in shops)
    step("business_profit", "Profit from your businesses", profit,
         form=str(year.section("schedule_c").data.get("net_profit_goes_to") or ""),
         how=(" plus ".join(f"{b.profile}: {usd(b.net_profit.cents)}" for b in shops)
              if len(shops) > 1 else "net profit or loss of the books above"),
         uses=("schedule_c",))
    if profit < 0:
        notes.append("The businesses lost money this year. The loss is taken in full "
                     "here; the limits a large loss can meet are not applied.")
    income = step("total_income", "Total income", wages + interest + other + profit,
                  how="everything above, added")

    # ---- self-employment tax: on the profits of every business together --------------
    se = year.section("self_employment_tax").data
    se_forms = se.get("forms") or {}
    floor = int(se["owed_from_net_earnings"]) * 100
    factor = year.percent("self_employment_tax", "net_earnings_percent")
    earnings = _share(profit, factor) if profit > 0 else profit
    step("se_net_earnings", "Net earnings from self-employment", max(earnings, 0),
         form=str(se_forms.get("net_earnings") or ""),
         how=(f"{_percent(factor)} of the profit" if profit > 0 else "no profit, so none"),
         uses=("self_employment_tax",))
    se_tax = half = 0
    if earnings >= floor:
        base = int(se["social_security_base"]) * 100
        room = max(0, base - wages)
        ss_rate = year.percent("self_employment_tax", "social_security_percent")
        med_rate = year.percent("self_employment_tax", "medicare_percent")
        covered = min(earnings, room)
        se_tax = _share(covered, ss_rate) + _share(earnings, med_rate)
        how = (f"{_percent(ss_rate)} of {usd(covered)} for Social Security, plus "
               f"{_percent(med_rate)} of {usd(earnings)} for Medicare")
        if covered < earnings:
            how += (f". Social Security stops at {_dollars(int(se['social_security_base']))} "
                    "of wages and earnings together")
            if wages:
                notes.append("Your wages are counted toward the Social Security limit as "
                             "entered. A W-2 states Social Security wages in its own box, "
                             "which can differ.")
        step("se_tax", "Self-employment tax", se_tax, form=str(se_forms.get("tax") or ""),
             how=how, uses=("self_employment_tax",))
        share = year.percent("self_employment_tax", "deductible_percent")
        half = _share(se_tax, share)
    else:
        step("se_tax", "Self-employment tax", 0, form=str(se_forms.get("tax") or ""),
             how=(f"none: net earnings are under {_dollars(int(se['owed_from_net_earnings']))}"),
             uses=("self_employment_tax",))
    step("se_deduction", "Less half of the self-employment tax", half,
         form=str(se_forms.get("deduction") or ""), how="a deduction, whatever else you deduct",
         uses=("self_employment_tax",))
    agi = step("adjusted_gross_income", "Adjusted gross income", income - half,
               how="total income less that half")

    standard = year.standard_deduction(status) * 100
    step("standard_deduction", "Less the standard deduction", standard,
         how=f"for {year.statuses[status].lower()}", uses=("standard_deduction",))
    before = max(0, agi - standard)

    # ---- the business income deduction, in its simple case and no further ------------
    qbi_data = year.section("qualified_business_income").data
    qbi_forms = qbi_data.get("forms") or {}
    limit = int(qbi_data["simple_up_to_taxable_income"][status]) * 100
    rate = year.percent("qualified_business_income", "percent")
    qbi = max(0, profit - half)
    if qbi == 0:
        deduction, how = 0, "no business profit to take it on"
    elif before > limit:
        deduction = 0
        how = (f"not figured. Over {_dollars(limit // 100)} of taxable income it depends "
               "on the kind of trade, the wages it pays and what it owns"
               + (f" ({qbi_forms['beyond_the_simple_case']})"
                  if qbi_forms.get("beyond_the_simple_case") else ""))
        notes.append("The business income deduction is left at zero because your income "
                     "is above its simple case. The tax shown is therefore not too low; "
                     "it may be too high.")
    else:
        deduction = min(_share(qbi, rate), _share(before, rate))
        how = (f"{_percent(rate)} of the smaller of business profit less that half "
               f"({usd(qbi)}) and income after the standard deduction ({usd(before)})")
        least = qbi_data.get("minimum") or {}
        if least and qbi >= int(least["when_income_at_least"]) * 100:
            floor_cents = min(int(least["deduction"]) * 100, before)
            if floor_cents > deduction:
                deduction = floor_cents
                how = (f"the least it can be, {_dollars(int(least['deduction']))}, when "
                       f"a business you work in made at least "
                       f"{_dollars(int(least['when_income_at_least']))}")
    step("qbi_deduction", "Less the business income deduction", deduction,
         form=str(qbi_forms.get("deduction") or ""), how=how, uses=("qualified_business_income",))
    taxable = step("taxable_income", "Taxable income", max(0, before - deduction),
                   how="what is left, and never less than zero")

    tax, how = tax_on(taxable, year.schedule(status))
    step("income_tax", "Income tax", tax, how=how, uses=("income_tax",))
    extra_rate = year.percent("additional_medicare_tax", "percent")
    over = int(year.section("additional_medicare_tax").data["over"][status]) * 100
    extra = _share(max(0, wages + max(earnings, 0) - over), extra_rate)
    if extra:
        step("additional_medicare_tax", "Additional Medicare tax", extra,
             how=(f"{_percent(extra_rate)} of wages and self-employment earnings over "
                  f"{_dollars(over // 100)}"),
             uses=("additional_medicare_tax",))
    total = step("total_tax", "Tax for the year", tax + se_tax + extra,
                 how="income tax plus self-employment tax"
                     + (" plus additional Medicare tax" if extra else ""))

    withheld, withheld_rows = person(_WITHHELD)
    sent, sent_rows = person(_ESTIMATED)
    step("withheld", "Less tax withheld from pay", withheld, entries=withheld_rows,
         line=_WITHHELD)
    step("estimated", "Less estimated payments sent", sent, entries=sent_rows,
         line=_ESTIMATED)
    owed = total - withheld - sent
    step("balance", "Still to pay" if owed >= 0 else "Paid more than the tax by", abs(owed),
         how="the tax less what was already paid")

    if status.startswith("married"):
        notes.append("This ledger is read as one person's. A spouse's income and payments "
                     "count only if they were entered here, and a spouse with a business "
                     "has a self-employment tax of their own.")

    # ---- the four dates ---------------------------------------------------------------
    paid_rows = [e for e in mine
                 if (e.line_name or "") in (_WITHHELD, _ESTIMATED) and e.cents is not None]
    required = _share(total, year.percent("estimated_tax", "of_this_year_percent"))
    quarters = tuple(
        Quarter(due=due.isoformat(), to_have_paid=_round(Fraction(required * (n + 1), 4)),
                paid=sum(int(e.cents) for e in paid_rows if (_day(e) or due) <= due))
        for n, due in enumerate(year.due_dates()))

    return Return(year=year.year, status=status, books=tuple(books), steps=tuple(steps),
                  quarters=quarters, notes=tuple(notes))


__all__ = [
    "LEFT_OUT",
    "Amount",
    "Books",
    "Quarter",
    "Return",
    "compile_year",
    "in_year",
    "tax_on",
    "usd",
    "whole_dollars",
]
