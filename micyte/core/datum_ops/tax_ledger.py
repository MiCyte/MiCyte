"""What was earned, spent, driven and paid: one ledger, and what a year is added up from.

One document per sandbox, one row per entry::

    tax_entry  =  lcl_id , lcl_id , utc , price? , nominal? , title? , attachment_ref*
                  ^whose books
                           ^what it is
                                    ^the day
                                          ^cents
                                                   ^a count (miles)
                                                              ^a note
                                                                       ^receipts kept

**Whose books is a node, and so is what the entry is.** The first names a child of the
tree's ``tax_profiles`` (yourself, a business you run as yourself), the second a child of
``tax_lines`` (gross receipts, supplies, business miles, an estimated payment). An instance
sees both vocabularies in its own tree and may add to the first. Entries of several
profiles sit in one ledger so they can be read side by side.

**A line says how it counts, here and once.** :data:`LINES` gives each line its *group*
(what kind of fact it is) and its *measure* (money, or a count). An entry carries the one
its line measures and never the other: twelve miles is a count, and what a mile is worth is
a year's rate, not something to fix when the trip is written down.

**Nothing here knows a tax form.** Which line of which form a ledger line lands on, and
every rate and limit, is a year's data. This module reads rows and adds them up by line.

Pure: the caller passes the document and the registry it already holds.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from . import archetype_shape as ash
from .datum_resolve import as_text, decode_label, iter_marker_pairs

#: The archetype every row is, and the document that holds them.
ENTRY_ARCHETYPE = "tax_entry"
TAX_DOCUMENT = "tax_ledger"
#: The class vocabularies an entry's two nodes are children of.
PROFILE_KIND = "tax_profiles"
LINE_KIND = "tax_lines"
#: The profiles a ledger begins with. Data: an instance renames one or adds another on its
#: own tree, and nothing here insists they exist.
PROFILE_WORDS: tuple[str, ...] = ("personal", "business")

#: What kind of fact a line is.
INCOME, EXPENSE, MILES, PAYMENT = "income", "expense", "miles", "payment"
GROUPS: tuple[str, ...] = (INCOME, EXPENSE, MILES, PAYMENT)
#: What a group is called where a person picks a line.
GROUP_LABELS: dict[str, str] = {
    INCOME: "Money in", EXPENSE: "Money out", MILES: "Driving", PAYMENT: "Tax already paid",
}
#: What an entry of a line carries.
MONEY, COUNT = "money", "count"


@dataclass(frozen=True)
class Line:
    """One thing an entry can be."""

    name: str
    group: str
    #: What a person reads where the line is picked.
    says: str
    measure: str = MONEY


#: Every line, in the order a form offers them. A line absent from this table cannot be
#: added up and is refused when written, so a ledger never holds a row nobody can total.
LINES: tuple[Line, ...] = (
    Line("gross_receipts", INCOME, "Sales and fees: what customers paid you"),
    Line("returns_and_allowances", INCOME, "Refunds you gave back to customers"),
    Line("other_business_income", INCOME, "Other business income"),
    Line("wages", INCOME, "Wages from a job (a W-2)"),
    Line("interest", INCOME, "Interest you were paid"),
    Line("other_income", INCOME, "Other income"),
    Line("advertising", EXPENSE, "Advertising"),
    Line("car_and_truck", EXPENSE, "Car and truck, actual costs (not miles)"),
    Line("commissions_and_fees", EXPENSE, "Commissions and fees"),
    Line("contract_labor", EXPENSE, "Contract labor"),
    Line("insurance", EXPENSE, "Business insurance"),
    Line("interest_paid", EXPENSE, "Interest on business debt"),
    Line("legal_and_professional", EXPENSE, "Legal and professional services"),
    Line("office_expense", EXPENSE, "Office expense"),
    Line("rent_or_lease", EXPENSE, "Rent or lease"),
    Line("repairs_and_maintenance", EXPENSE, "Repairs and maintenance"),
    Line("supplies", EXPENSE, "Supplies"),
    Line("taxes_and_licenses", EXPENSE, "Taxes and licenses"),
    Line("travel", EXPENSE, "Travel"),
    Line("meals", EXPENSE, "Business meals"),
    Line("utilities", EXPENSE, "Utilities"),
    Line("wages_paid", EXPENSE, "Wages you paid"),
    Line("software_and_services", EXPENSE, "Software, hosting and subscriptions"),
    Line("other_expense", EXPENSE, "Other business expense"),
    Line("business_miles", MILES, "Business miles driven", measure=COUNT),
    Line("tax_withheld", PAYMENT, "Income tax withheld from pay"),
    Line("estimated_payment", PAYMENT, "An estimated tax payment you sent"),
)
LINE: dict[str, Line] = {line.name: line for line in LINES}
#: The vocabulary a ledger's tree is given, in the order it is given.
LINE_WORDS: tuple[str, ...] = tuple(LINE)


@dataclass(frozen=True)
class TaxEntry:
    """One row of the ledger."""

    address: str
    profile: str
    line: str
    day: str = ""
    #: Whole cents, or ``None`` for an entry that carries a count.
    cents: int | None = None
    #: A count (miles), or ``None`` for an entry that carries money.
    count: int | None = None
    note: str = ""
    #: The tree slots of the receipts kept for it.
    receipts: tuple[str, ...] = ()
    #: The two nodes' labels off the tree when the caller supplied them.
    profile_name: str = ""
    line_name: str = ""

    @property
    def known(self) -> Line | None:
        """The line this entry is, or ``None`` when the table does not hold it."""
        return LINE.get(self.line_name)

    def to_dict(self) -> dict[str, Any]:
        return {"address": self.address, "profile": self.profile, "line": self.line,
                "profile_name": self.profile_name, "line_name": self.line_name,
                "day": self.day, "cents": self.cents, "count": self.count,
                "note": self.note, "receipts": list(self.receipts)}


@dataclass(frozen=True)
class TaxLedger:
    """Every entry the document holds, in the document's own order.

    That is the order of the rows' addresses and not of their days: an entry with a note
    has one more cell than one without and is filed after it. A reader that wants a
    calendar sorts by the day."""

    entries: tuple[TaxEntry, ...] = ()
    unmatched: list[str] = field(default_factory=list)

    def for_profile(self, profile: str) -> tuple[TaxEntry, ...]:
        """The entries of one profile, named by its node or by its label."""
        want = as_text(profile)
        return tuple(e for e in self.entries if want in (e.profile, e.profile_name))

    def totals(self, profile: str = "") -> dict[str, int | None]:
        """``{line name: sum}`` in cents, or in the count for a line that measures one.

        ``None`` for a line whose entries cannot be added: one of a line the table does not
        hold, or one carrying the wrong measure. ``None`` is not zero. A confident zero
        would understate a year as surely as a guess would overstate it.
        """
        out: dict[str, int | None] = {}
        for entry in (self.for_profile(profile) if profile else self.entries):
            key = entry.line_name or entry.line
            line = entry.known
            value = None if line is None else (
                entry.count if line.measure == COUNT else entry.cents)
            if value is None or out.get(key, 0) is None:
                out[key] = None
                continue
            out[key] = int(out.get(key) or 0) + value
        return out

    def to_dict(self) -> dict[str, Any]:
        return {"entries": [e.to_dict() for e in self.entries], "totals": self.totals(),
                "unmatched": list(self.unmatched)}


def _head(row: Any) -> list[Any]:
    raw = getattr(row, "raw", None)
    if isinstance(raw, list) and raw and isinstance(raw[0], list):
        return list(raw[0])
    return []


def _cells(head: list[Any], *, namespace: str) -> list[tuple[str, str]]:
    return [(ash._field_name_in(as_text(marker), numbering=namespace), as_text(magnitude))
            for marker, magnitude in iter_marker_pairs(head)]


def _all(cells: list[tuple[str, str]], name: str) -> list[str]:
    return [value for field_name, value in cells if field_name == name]


def _whole(text: str) -> int | None:
    return int(text) if text.isdigit() else None


def read_ledger(document: Any, *, registry: Any, namespace: str,
                labels: dict[str, str] | None = None) -> TaxLedger:
    """Fold every row and answer the ledger."""
    entries: list[TaxEntry] = []
    unmatched: list[str] = []
    names = labels or {}
    for row in getattr(document, "rows", ()) or ():
        address = as_text(getattr(row, "datum_address", ""))
        head = _head(row)
        if len(head) < 3:
            continue
        matches = tuple(registry.match_row(ash.row_shape_in(row.raw, numbering=namespace))) \
            if registry is not None else ()
        if ENTRY_ARCHETYPE not in matches:
            unmatched.append(address)
            continue
        cells = _cells(head, namespace=namespace)
        # Two lcl cells, read POSITIONALLY: whose books, then what the entry is.
        nodes = _all(cells, "lcl_id")
        profile, line = [*nodes, "", ""][:2]
        price, nominal = _all(cells, "price"), _all(cells, "nominal")
        entries.append(TaxEntry(
            address=address, profile=profile, line=line,
            day=(_all(cells, "utc") or [""])[0],
            cents=_whole(price[0]) if price else None,
            count=_whole(nominal[0]) if nominal else None,
            note=decode_label((_all(cells, "title") or [""])[0]),
            receipts=tuple(v for v in _all(cells, "attachment_ref") if v),
            profile_name=names.get(profile, ""), line_name=names.get(line, "")))
    return TaxLedger(entries=tuple(entries), unmatched=unmatched)


__all__ = [
    "COUNT",
    "ENTRY_ARCHETYPE",
    "EXPENSE",
    "GROUPS",
    "GROUP_LABELS",
    "INCOME",
    "LINE",
    "LINES",
    "LINE_KIND",
    "LINE_WORDS",
    "MILES",
    "MONEY",
    "PAYMENT",
    "PROFILE_KIND",
    "PROFILE_WORDS",
    "TAX_DOCUMENT",
    "Line",
    "TaxEntry",
    "TaxLedger",
    "read_ledger",
]
