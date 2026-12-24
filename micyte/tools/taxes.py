"""Taxes: a ledger you write the year into, and the year read back from it.

One document per sandbox, ``tax_ledger``, one row per entry: whose books it is in, what it
is, the day, and an amount or a count, with the receipts kept for it
(:mod:`micyte.core.datum_ops.tax_ledger`). Entries of several profiles sit in one ledger,
so yourself and a business you run as yourself are read side by side.

**Entries**: what the year holds so far for each profile, a form for one entry, and every
entry with its receipts.

**Compile**: the year added up (:mod:`micyte.domains.tax`). Each set of books to its
profit, side by side; the one return they make; what to have paid by each date; and where
every one of the law's numbers was read. Nothing it shows is stored.

**What this is not.** Advice. No rate and no limit is written in this module: they are a
year's data, each with its source, and a figure not yet final is named where it is used.

The lines an entry can be are nodes of the sandbox's own tree, minted once by the host's
write door when a ledger is set up, so this pane offers what the tree holds and nothing a
constant here says the tree should hold.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date
from typing import Any
from urllib.parse import urlencode

from micyte.core.datum_ops import tax_ledger as tl
from micyte.domains import tax
from micyte.engine import Engine, engine_handed
from micyte.ports.datum_write_policy import DeclaredWrite
from micyte.ports.tool_package import DocumentRequirement, ToolRequirement
from micyte.state_machine.portal_shell.shell_schemas import WORKBENCH_UI_TOOL_ROUTE

from ._declared_hub import AppDeclaration, Family, declared_hub
from ._registry import register
from ._shared.utilities import as_text
from .job_manager import money

TOOL_ID = "taxes"
LEDGER_TOOL_ID = "tax_ledger"
COMPILE_TOOL_ID = "tax_compile"
DEFAULT_TAB = "entries"
TAB_QUERY = "taxes_tab"
YEAR_QUERY = "tax_ledger_year"
#: Compile's choices. Neither is stored: how you file is a question to try both ways.
STATUS_QUERY = "tax_filing_status"
LINE_QUERY = "tax_line"
DEFAULT_STATUS = "single"

_SCHEMA = "mycite.v2.portal.workbench.tool.tax_ledger.v1"
_COMPILE_SCHEMA = "mycite.v2.portal.workbench.tool.tax_compile.v1"
_SAVE_ROUTE = "/portal/api/v2/ledger"
RECORD_ACTION = "record_tax_entry"
BEGIN_ACTION = "begin_tax_ledger"
RECEIPT_ROUTE = "/portal/api/v2/taxes/receipt"
_TENANT_DEFAULT = "fnd"

WORKSHEET_NOTE = ("A worksheet: it adds up what you write down. It is not tax advice, and "
                  "it files nothing.")


def said(label: str) -> str:
    """A node's label as a person reads it: ``business_miles`` is ``Business miles``."""
    text = as_text(label).replace("_", " ").strip()
    return text[:1].upper() + text[1:]


def line_said(label: str) -> str:
    """What a line is called where it is picked or listed."""
    line = tl.LINE.get(as_text(label))
    return line.says if line is not None else said(label)


def _error(message: str) -> dict[str, Any]:
    return {"schema": _SCHEMA, "container": "record_table", "title": "Entries",
            "columns": ["note"], "rows": [], "row_count": 0, "count_label": "",
            "empty_text": message}


def _words(log: Any, kind: str) -> dict[str, str]:
    """``{label: node}`` for one class vocabulary of the tree, in the tree's order."""
    if log is None or not log.class_root:
        return {}
    kind_node = next((n for n, e in log.children_of(log.class_root).items()
                      if as_text(e.label) == kind), "")
    if not kind_node:
        return {}
    return {as_text(e.label): n for n, e in log.children_of(kind_node).items()}


def _begin_form(sandbox: str, msn: str) -> dict[str, Any]:
    return {
        "schema": _SCHEMA, "container": "record_form", "title": "Set up this ledger",
        "notice": ("A ledger is written against two lists kept on this sandbox's own tree: "
                   "whose books an entry is in (you, and a business you run as yourself), "
                   "and what an entry is (sales, supplies, miles, a payment). Setting up "
                   "adds both lists. You can rename a profile or add one on the Domain tab."),
        "fields": [],
        "submit_label": "Set up the ledger",
        "submit_action": {"route": f"{_SAVE_ROUTE}/{BEGIN_ACTION}", "primary": True,
                          "fixed": {"sandbox_id": sandbox, "msn_id": msn},
                          "success_label": "Set up"},
    }


def _entry_form(sandbox: str, msn: str, profiles: dict[str, str],
                lines: dict[str, str]) -> dict[str, Any]:
    offered = [line for line in tl.LINES if line.name in lines]
    return {
        "schema": _SCHEMA, "container": "record_form", "title": "New entry",
        "fields": [
            {"key": "profile", "label": "Whose books", "type": "select",
             "value": next(iter(profiles), ""),
             "options": [{"value": name, "label": said(name)} for name in profiles]},
            {"key": "line", "label": "What it is", "type": "select", "value": "",
             "options": [{"value": line.name, "label": line.says,
                          "group": tl.GROUP_LABELS[line.group]} for line in offered]},
            {"key": "day", "label": "The day", "type": "text",
             "value": date.today().isoformat(), "placeholder": "2026-03-14"},
            {"key": "amount", "label": "Amount, in dollars", "type": "text", "value": "",
             "placeholder": "12.50"},
            {"key": "count", "label": "Miles (only for business miles)", "type": "text",
             "value": "", "placeholder": "42"},
            {"key": "note", "label": "Note: who, and what for (optional)", "type": "text",
             "value": "", "placeholder": "Hardware store, anchors for the Smith job",
             "wide": True},
            {"key": "receipt", "label": "Receipt: a photo or a PDF (optional)",
             "type": "file", "accept": "image/png,image/jpeg,application/pdf"},
            {"key": "receipt_2", "label": "A second page of it", "type": "file",
             "accept": "image/png,image/jpeg,application/pdf", "secondary": True},
        ],
        "more_label": "A second page",
        "submit_label": "Write the entry",
        "submit_action": {"route": f"{_SAVE_ROUTE}/{RECORD_ACTION}", "primary": True,
                          "fixed": {"sandbox_id": sandbox, "msn_id": msn},
                          "success_label": "Written"},
    }


def _so_far(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Each profile's year so far: one row per profile and year, newest year first."""
    sums: dict[tuple[str, str], dict[str, int]] = {}
    unknown: set[tuple[str, str]] = set()
    for row in rows:
        key = (row["year"], row["books"])
        cell = sums.setdefault(key, {tl.INCOME: 0, tl.EXPENSE: 0, tl.MILES: 0, tl.PAYMENT: 0})
        if row["_group"] not in cell or row["_value"] is None:
            unknown.add(key)
            continue
        cell[row["_group"]] += row["_value"]
    table = [{
        "year": year, "books": books,
        "money in": money(str(cell[tl.INCOME])), "money out": money(str(cell[tl.EXPENSE])),
        "miles": str(cell[tl.MILES]), "tax paid": money(str(cell[tl.PAYMENT])),
        "note": "an entry here could not be added" if (year, books) in unknown else "",
    } for (year, books), cell in sorted(sums.items(), key=lambda kv: (-_as_int(kv[0][0]), kv[0][1]))]
    return {
        "schema": _SCHEMA, "container": "record_table", "title": "The year so far",
        "notice": WORKSHEET_NOTE,
        "columns": ["year", "books", "money in", "money out", "miles", "tax paid"]
                   + (["note"] if unknown else []),
        "rows": table, "row_count": len(table), "count_label": "",
        "column_kinds": {"money in": "number", "money out": "number", "miles": "number",
                         "tax paid": "number"},
        "empty_text": "Nothing written yet. The first entry below starts the year.",
    }


def _as_int(text: str) -> int:
    return int(text) if text.isdigit() else 0


@dataclass(frozen=True)
class _Opened:
    """One sandbox's ledger, read once for whichever pane asked."""

    sandbox: str = ""
    msn: str = ""
    profiles: dict[str, str] = field(default_factory=dict)
    lines: dict[str, str] = field(default_factory=dict)
    ledger: tl.TaxLedger = field(default_factory=tl.TaxLedger)
    authority: Any = None
    #: What to answer instead, when there is no ledger to read: an error, or the form
    #: that sets one up.
    refused: dict[str, Any] | None = None


def _open(tenant_id: str, engine: Engine, sandbox_id: str) -> _Opened:
    if not engine.configured:
        return _Opened(refused=_error("authority database not configured"))
    sandbox = as_text(sandbox_id)
    if not sandbox:
        return _Opened(refused=_error("no sandbox selected"))

    from micyte.core import archetypes as arc
    from micyte.core.datum_ops import field_registry as _fr
    from micyte.core.datum_ops import local_domain as _ld
    from micyte.core.instance_scope import resolve_msn
    from micyte.engine.documents.rename import document_msn_of

    from ._hops_dates import chrono_authority
    from ._viewscope import read_document
    from .job_manager import _document_named

    store = engine.store
    msn = resolve_msn()
    doc_id = store.document_id_for(
        tenant_id=tenant_id, msn_id=msn, sandbox=sandbox, name=tl.TAX_DOCUMENT)
    if not doc_id:
        return _Opened(refused=_error(
            f"{sandbox} keeps no tax ledger. Installing the Taxes app on a sandbox gives "
            "it one."))
    tree_id = store.document_id_for(
        tenant_id=tenant_id, msn_id=msn, sandbox=sandbox, name="lcl_domain")
    log = (_ld.read_log(read_document(store, tenant_id=tenant_id, document_id=tree_id))
           if tree_id else None)
    profiles, lines = _words(log, tl.PROFILE_KIND), _words(log, tl.LINE_KIND)
    if not profiles or not lines:
        return _Opened(refused=_begin_form(sandbox, msn))
    try:
        namespace = _fr.namespace_for_sandbox(sandbox, msn_id=msn)
    except KeyError as exc:
        return _Opened(refused=_error(f"this sandbox cannot spell an entry ({exc})"))
    labels = {n: as_text(e.label) for n, e in log.entries.items()} if log else {}
    library = store.read_documents_by_sandbox(
        tenant_id=tenant_id, sandbox=arc.ARCHETYPE_SANDBOX)
    document = read_document(store, tenant_id=tenant_id, document_id=doc_id)
    # WHOSE ledger this is, for the addresses a pane writes. On a host's own root nothing
    # has scoped the request to an instance, and a receipt's address names one: the
    # document says whose it is, which is the fact and not a default.
    msn = msn or document_msn_of(document)
    ledger = tl.read_ledger(
        document, registry=arc.registry_for(library), namespace=namespace, labels=labels)
    anchor_id = _document_named(store, tenant_id=tenant_id, sandbox=sandbox, name="anchor")
    authority = (chrono_authority(read_document(
        store, tenant_id=tenant_id, document_id=anchor_id)) if anchor_id else None)
    return _Opened(sandbox=sandbox, msn=msn, profiles=profiles, lines=lines, ledger=ledger,
                   authority=authority)


def _receipt_cell(sandbox: str, msn: str, slot: str) -> Any:
    if not slot:
        return ""
    return {"text": "Open", "new_tab": True, "href": RECEIPT_ROUTE + "?" + urlencode(
        {"sandbox_id": sandbox, "msn_id": msn, "slot": slot})}


class TaxLedger:
    """A sandbox's tax ledger: the year so far, a form for one entry, every entry."""

    tool_id = LEDGER_TOOL_ID
    label = "Entries"
    summary = ("What was earned, spent, driven and paid, one row per entry, each with the "
               "receipts kept for it. A worksheet, not advice.")
    route = WORKBENCH_UI_TOOL_ROUTE
    container = "composite"
    applies_to_archetype: tuple[str, ...] = (tl.ENTRY_ARCHETYPE,)
    applies_to_source_kind: tuple[str, ...] = ()
    wants_surface_query = True
    schema = _SCHEMA
    tenant_id = _TENANT_DEFAULT
    requires = ToolRequirement(documents=(
        DocumentRequirement(
            name=tl.TAX_DOCUMENT, archetype=tl.ENTRY_ARCHETYPE,
            why="the ledger every entry is a row of, and a year is added up from"),
    ))
    writes: tuple[DeclaredWrite, ...] = (
        DeclaredWrite(document_kind=tl.TAX_DOCUMENT, action=RECORD_ACTION),
        DeclaredWrite(document_kind=tl.TAX_DOCUMENT, action=BEGIN_ACTION),
    )

    @engine_handed
    def build_panel_payload(
        self, *, engine: Engine, sandbox_id: str, document_id: str = "",
        datum_address: str = "", extra_query: dict[str, Any] | None = None,
        **_ignored: Any,
    ) -> dict[str, Any]:
        del document_id, datum_address
        opened = _open(self.tenant_id, engine, sandbox_id)
        if opened.refused is not None:
            return opened.refused
        sandbox, msn, ledger = opened.sandbox, opened.msn, opened.ledger
        profiles, lines, authority = opened.profiles, opened.lines, opened.authority

        from .job_manager import _readable

        def receipt_cell(slot: str) -> Any:
            return _receipt_cell(sandbox, msn, slot)

        rows: list[dict[str, Any]] = []
        for entry in ledger.entries:
            day = _readable(authority, entry.day) if entry.day else ""
            line = entry.known
            value = None if line is None else (
                entry.count if line.measure == tl.COUNT else entry.cents)
            rows.append({
                "datum_address": entry.address,
                "day": day, "year": day[:4],
                "books": said(entry.profile_name or entry.profile),
                "what": line_said(entry.line_name or entry.line),
                "kind": tl.GROUP_LABELS.get(line.group, "") if line else "Not a known line",
                "amount": money(str(entry.cents)) if entry.cents is not None else "",
                "miles": str(entry.count) if entry.count is not None else "",
                "note": entry.note,
                "receipt": receipt_cell(entry.receipts[0] if entry.receipts else ""),
                "second page": receipt_cell(entry.receipts[1] if len(entry.receipts) > 1 else ""),
                "_group": line.group if line else "", "_value": value,
            })
        # Newest first, as a log is read: the last thing written down is what a person
        # opening the ledger is looking for.
        rows.sort(key=lambda r: (r["day"], r["datum_address"]), reverse=True)
        so_far = _so_far(rows)
        # ONE YEAR at a time once there are two: a tax year is the unit a person thinks
        # in. Narrowed here and not in the browser, so the tally above the table and the
        # rows under it are one answer.
        years = sorted({row["year"] for row in rows if row["year"]}, reverse=True)
        asked = as_text((extra_query or {}).get(YEAR_QUERY))
        year = asked if asked in years else ""
        shown = [row for row in rows if not year or row["year"] == year]
        second = any(row["second page"] for row in shown)
        table = {
            "schema": _SCHEMA, "container": "record_table", "title": "Entries",
            "columns": ["day", "books", "what", "amount", "miles", "note", "receipt"]
                       + (["second page"] if second else []),
            "rows": [{k: v for k, v in row.items() if not k.startswith("_")} for row in shown],
            "row_count": len(shown),
            "count_label": f"{len(shown)} entr{'y' if len(shown) == 1 else 'ies'}" if shown else "",
            "column_kinds": {"amount": "number", "miles": "number", "day": "date"},
            "filter_placeholder": "Find an entry",
            "empty_text": ("No entries yet. Write the first one above: what it is, the day, "
                           "the amount, and a photo of the receipt if you have one."
                           if not rows else "No entry matches."),
        }
        if len(years) > 1:
            table["pick"] = {
                "label": "Year", "param": YEAR_QUERY, "go_label": "Show",
                "options": [{"value": "", "label": "Every year"}]
                           + [{"value": y, "label": y} for y in years]}
        if ledger.unmatched:
            left_out = len(ledger.unmatched)
            table["notice"] = (
                "1 row of this ledger is not an entry and is left out." if left_out == 1
                else f"{left_out} rows of this ledger are not entries and are left out.")
        return {"schema": _SCHEMA, "container": "composite", "direction": "column",
                "title": "Entries",
                "panes": [{"panel_payload": so_far},
                          {"panel_payload": _entry_form(sandbox, msn, profiles, lines)},
                          {"panel_payload": table}]}


#: What each group of a year's figures is called where its source is listed.
_SECTION_SAYS: dict[str, str] = {
    "standard_deduction": "Standard deduction",
    "income_tax": "Income tax rates",
    "self_employment_tax": "Self-employment tax",
    "additional_medicare_tax": "Additional Medicare tax",
    "mileage": "Business mileage rates",
    "meals": "Business meals",
    "schedule_c": "The lines of Schedule C",
    "qualified_business_income": "Business income deduction",
    "estimated_tax": "Estimated tax dates and shares",
}
_STATE_SAYS: dict[str, str] = {
    "final": "Final", "draft": "From a draft form", "read": "Read at second hand"}


def _day_said(iso: str) -> str:
    """``2026-04-15`` as ``15 Apr 2026``."""
    try:
        when = date.fromisoformat(iso)
    except ValueError:
        return iso
    return f"{when.day} {when.strftime('%b')} {when.year}"


def _marked(amount: tax.Amount, year: tax.TaxYear) -> str:
    """How a figure was reached, and whether it leans on one that is not final."""
    said_states = list(dict.fromkeys(
        tax.STATE_SAYS[year.section(key).state] for key in amount.provisional))
    how = amount.how[:1].upper() + amount.how[1:] if amount.how else ""
    if not said_states:
        return how
    mark = "Uses a figure " + " and one ".join(said_states) + "."
    return f"{how}. {mark}" if how else mark


def _compile_error(message: str) -> dict[str, Any]:
    return {**_error(message), "schema": _COMPILE_SCHEMA, "title": "Compile"}


def _books_table(made: tax.Return, year: tax.TaxYear, years: list[int]) -> dict[str, Any]:
    """Every set of books side by side: one column each, one row per ledger line."""
    names: dict[str, str] = {}
    for books in made.books:
        column = said(books.profile)
        # A profile named like one of the table's own columns still gets a column.
        names[books.profile] = f"{column} (books)" if column in ("What", "Line") else column
    shops = [b for b in made.books if b.business]
    rows: list[dict[str, Any]] = []
    for line in tl.LINES:
        found = {b.profile: b.line(line.name) for b in shops}
        if not any(a is not None and a.key == line.name for a in found.values()):
            continue
        first = next(a for a in found.values() if a is not None)
        hows = list(dict.fromkeys(a.how for a in found.values() if a is not None and a.how))
        rows.append({
            "What": line.says + (f" ({'; '.join(hows)})" if hows else ""),
            "Line": year.form_line(line.name), "line_key": line.name,
            **{names[b.profile]: (tax.usd(found[b.profile].cents)
                                  if found.get(b.profile) is not None else "")
               for b in made.books},
            "_provisional": first.provisional,
        })
    for attr in ("gross_income", "total_expenses", "net_profit"):
        if not shops:
            break
        first = getattr(shops[0], attr)
        rows.append({
            "What": first.says, "Line": first.form.rpartition("line ")[2], "line_key": "",
            **{names[b.profile]: (tax.usd(getattr(b, attr).cents) if b.business else "")
               for b in made.books},
        })
    form = as_text(year.section("schedule_c").data.get("form"))
    table: dict[str, Any] = {
        "schema": _COMPILE_SCHEMA, "container": "record_table",
        "title": f"{made.year}: each set of books",
        "notice": (f"{WORKSHEET_NOTE} A business you run as yourself is added up the way "
                   f"{form} adds it. Choose a line to see its entries."),
        "columns": ["What", "Line", *names.values()],
        "rows": [{k: v for k, v in row.items() if not k.startswith("_")} for row in rows],
        "row_count": len(rows), "count_label": "",
        "column_kinds": {"Line": "text", **{name: "number" for name in names.values()}},
        "row_open": {"param": LINE_QUERY, "key": "What", "value_key": "line_key",
                     "values": [row["line_key"] for row in rows if row["line_key"]]},
        "filter": False,
        "empty_text": (f"No business entries dated {made.year} yet. Sales, expenses and "
                       "miles written on the Entries tab are added up here."),
    }
    if len(years) > 1:
        table["pick"] = {
            "label": "Year", "param": YEAR_QUERY, "go_label": "Show",
            "options": [{"value": str(y), "label": str(y)}
                        for y in sorted(years, key=lambda y: (y != made.year, -y))]}
    return table


def _return_table(made: tax.Return, year: tax.TaxYear) -> dict[str, Any]:
    rows = [{
        "Step": step.says, "Amount": tax.usd(step.cents),
        "How it is figured": _marked(step, year), "Goes on": step.form,
        "line_key": step.line if step.entries else "",
    } for step in made.steps]
    status_says = year.statuses[made.status]
    return {
        "schema": _COMPILE_SCHEMA, "container": "record_table",
        "title": f"The return they add up to, filing as {status_says.lower()}",
        "columns": ["Step", "Amount", "How it is figured", "Goes on"],
        "rows": rows, "row_count": len(rows), "count_label": "",
        "column_kinds": {"Amount": "number", "How it is figured": "text", "Goes on": "text"},
        "row_open": {"param": LINE_QUERY, "key": "Step", "value_key": "line_key",
                     "values": [row["line_key"] for row in rows if row["line_key"]]},
        "filter": False,
        "pick": {"label": "Filing as", "param": STATUS_QUERY, "go_label": "Show",
                 "options": [{"value": key, "label": label} for key, label in sorted(
                     year.statuses.items(), key=lambda kv: kv[0] != made.status)]},
        "empty_text": made.blocked or "Nothing to add up yet.",
    }


def _dates_table(made: tax.Return, year: tax.TaxYear) -> dict[str, Any]:
    est = year.section("estimated_tax").data
    more = est["of_last_year_percent_when_income_over"]
    rows = [{
        "By": _day_said(q.due), "To have paid": tax.usd(q.to_have_paid),
        "Paid by then": tax.usd(q.paid),
        "Short by": tax.usd(q.short) if q.short else "",
    } for q in made.quarters]
    return {
        "schema": _COMPILE_SCHEMA, "container": "record_table",
        "title": "Paying through the year",
        "notice": (
            f"The IRS asks for the smaller of {est['of_this_year_percent']}% of this "
            f"year's tax or {est['of_last_year_percent']}% of last year's "
            f"({more['percent']}% when last year's income was over "
            f"{tax.whole_dollars(more['income'])}), "
            "a quarter by each of four dates. Last year's return is not in this ledger, "
            f"so the table uses {est['of_this_year_percent']}% of this year's. Tax "
            "withheld and payments sent count from the day each is dated."),
        "columns": ["By", "To have paid", "Paid by then", "Short by"],
        "rows": rows, "row_count": len(rows), "count_label": "", "filter": False,
        "column_kinds": {"By": "text", "To have paid": "number", "Paid by then": "number",
                         "Short by": "number"},
        "empty_text": "Figured once the return above is.",
    }


def _notes_table(made: tax.Return) -> dict[str, Any]:
    """What was left out, in one sentence, and anything this year's entries call for."""
    rows = [{"Worth knowing": note} for note in made.notes]
    return {
        "schema": _COMPILE_SCHEMA, "container": "record_table",
        "title": "What this worksheet does not know",
        "notice": "It does not look at: " + "; ".join(tax.LEFT_OUT) + ".",
        "columns": ["Worth knowing"], "rows": rows, "row_count": len(rows),
        "count_label": "", "filter": False, "column_kinds": {"Worth knowing": "text"},
        "empty_text": "Nothing else about this year's entries needs saying.",
    }


def _sources_table(year: tax.TaxYear) -> dict[str, Any]:
    rows = [{
        "Figure": _SECTION_SAYS.get(key, said(key)), "Read from": section.source,
        "Standing": _STATE_SAYS[section.state],
    } for key, section in year.sections.items()]
    return {
        "schema": _COMPILE_SCHEMA, "container": "record_table",
        "title": f"The {year.year} figures and where they were read",
        "notice": (f"Read on {_day_said(year.read_on)}. A figure that is not final is "
                   "named beside every step that uses it, and is read again from the "
                   "final form before a return is filed with it."),
        "columns": ["Figure", "Read from", "Standing"],
        "rows": rows, "row_count": len(rows), "count_label": "", "filter": False,
        "column_kinds": {"Figure": "text", "Read from": "text", "Standing": "text"},
        "empty_text": "",
    }


def _line_table(opened: _Opened, entries: list[tl.TaxEntry], line: tl.Line,
                year: tax.TaxYear) -> dict[str, Any]:
    """One line's entries for the year: what a figure of the worksheet was made of."""
    count = line.measure == tl.COUNT
    rows = [{
        "Day": entry.day[:10], "Books": said(entry.profile_name or entry.profile),
        ("Miles" if count else "Amount"): (
            f"{int(entry.count or 0):,}" if count else tax.usd(int(entry.cents or 0))),
        "Note": entry.note,
        "Receipt": _receipt_cell(opened.sandbox, opened.msn,
                                 entry.receipts[0] if entry.receipts else ""),
    } for entry in sorted(entries, key=lambda e: (e.day, e.address))]
    value = "Miles" if count else "Amount"
    return {
        "schema": _COMPILE_SCHEMA, "container": "record_table",
        "title": f"{line.says}: the {year.year} entries",
        "back": {"param": LINE_QUERY, "value": "", "label": "Back to the year"},
        "columns": ["Day", "Books", value, "Note", "Receipt"],
        "rows": rows, "row_count": len(rows),
        "count_label": f"{len(rows)} entr{'y' if len(rows) == 1 else 'ies'}",
        "column_kinds": {"Day": "date", value: "number", "Note": "text"},
        "empty_text": f"No entry of this line is dated {year.year}.",
    }


class TaxCompile:
    """The year added up: each set of books, the return they make, and what is due when."""

    tool_id = COMPILE_TOOL_ID
    label = "Compile"
    summary = ("Each set of books added up to its profit, side by side, and the one "
               "return they make: self-employment tax, deductions, income tax, and what "
               "to have paid by each date. Every figure names where the law's number was "
               "read. A worksheet, not advice.")
    route = WORKBENCH_UI_TOOL_ROUTE
    container = "composite"
    applies_to_archetype: tuple[str, ...] = (tl.ENTRY_ARCHETYPE,)
    applies_to_source_kind: tuple[str, ...] = ()
    wants_surface_query = True
    schema = _COMPILE_SCHEMA
    tenant_id = _TENANT_DEFAULT
    requires = ToolRequirement(documents=(
        DocumentRequirement(
            name=tl.TAX_DOCUMENT, archetype=tl.ENTRY_ARCHETYPE,
            why="the ledger the year is added up from"),
    ))
    #: It reads. Nothing a year adds up to is stored: it is figured again from the ledger
    #: and the year's data each time, so a corrected entry corrects the return.
    writes: tuple[DeclaredWrite, ...] = ()

    @engine_handed
    def build_panel_payload(
        self, *, engine: Engine, sandbox_id: str, document_id: str = "",
        datum_address: str = "", extra_query: dict[str, Any] | None = None,
        **_ignored: Any,
    ) -> dict[str, Any]:
        del document_id, datum_address
        opened = _open(self.tenant_id, engine, sandbox_id)
        if opened.refused is not None:
            return opened.refused

        from .job_manager import _readable

        query = extra_query or {}
        # The ledger keeps a day as the store spells it; a year is read by the calendar.
        entries = [replace(e, day=_readable(opened.authority, e.day) if e.day else "")
                   for e in opened.ledger.entries]
        held = tax.years()
        if not held:
            return _compile_error("This build holds no tax year's figures.")
        written = {int(e.day[:4]) for e in entries if e.day[:4].isdigit()}
        offered = [y for y in held if y in written] or [held[0]]
        asked = as_text(query.get(YEAR_QUERY))
        which = int(asked) if asked.isdigit() and int(asked) in offered else offered[0]
        try:
            year = tax.load_year(which)
        except (KeyError, tax.YearRefused) as exc:
            return _compile_error(f"The figures for {which} cannot be used: {exc}")
        status = as_text(query.get(STATUS_QUERY))
        status = status if status in year.statuses else DEFAULT_STATUS
        if status not in year.statuses:
            status = next(iter(year.statuses))

        line = tl.LINE.get(as_text(query.get(LINE_QUERY)))
        if line is not None:
            mine = [e for e in entries if e.line_name == line.name and tax.in_year(e, year)]
            return {"schema": _COMPILE_SCHEMA, "container": "composite",
                    "direction": "column", "title": "Compile",
                    "panes": [{"panel_payload": _line_table(opened, mine, line, year)}]}

        made = tax.compile_year(entries, year=year, status=status, profiles=opened.profiles)
        panes = [_books_table(made, year, offered), _return_table(made, year)]
        if made.quarters:
            panes.append(_dates_table(made, year))
        panes += [_notes_table(made), _sources_table(year)]
        unheld = sorted(written - set(held))
        if unheld:
            panes[0]["notice"] += (
                f" Entries dated {', '.join(str(y) for y in unheld)} are in the ledger "
                "and are not added up: this build holds no figures for "
                f"{'that year' if len(unheld) == 1 else 'those years'}.")
        return {"schema": _COMPILE_SCHEMA, "container": "composite", "direction": "column",
                "title": "Compile", "panes": [{"panel_payload": pane} for pane in panes]}


register(TaxLedger())
register(TaxCompile())

DECLARATION = AppDeclaration(
    tool_id=TOOL_ID,
    label="Taxes",
    summary=("Write down what you earned, spent, drove and paid, with the receipts, for "
             "yourself and for a business you run as yourself, side by side. A worksheet, "
             "not advice."),
    icon="taxes",
    families=(
        Family("entries", "Entries", tool=TaxLedger),
        Family("compile", "Compile", tool=TaxCompile),
    ),
    requires=ToolRequirement(documents=(
        DocumentRequirement(name="lcl_domain", archetype="local_domain_log",
                            why="the tree a ledger's profiles and lines are nodes of"),
    )),
    default_tab=DEFAULT_TAB,
    tab_query=TAB_QUERY,
    applies_to_archetype=(tl.ENTRY_ARCHETYPE,),
)

Taxes = declared_hub(DECLARATION)
COMPOSES = Taxes.composes

register(Taxes())

__all__ = [
    "BEGIN_ACTION",
    "COMPILE_TOOL_ID",
    "COMPOSES",
    "DECLARATION",
    "DEFAULT_TAB",
    "LEDGER_TOOL_ID",
    "LINE_QUERY",
    "RECEIPT_ROUTE",
    "RECORD_ACTION",
    "STATUS_QUERY",
    "TAB_QUERY",
    "TOOL_ID",
    "YEAR_QUERY",
    "TaxCompile",
    "TaxLedger",
    "Taxes",
    "line_said",
    "said",
]
