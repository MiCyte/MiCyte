"""Every job a CRM sandbox holds, read as one shape: the log's rows and the job documents.

A job is booked one of two ways (`job_manager`): a ROW in the sandbox's job log
(`job_event`, one trade), or a DOCUMENT of its own (a `job` header, a `job_service` row per
trade, and since 2026-11-30 a `dated_event` row per day or time it is booked for). The CRM's
Home and its calendar ask the same questions of both — when, for whom, what it paid,
whether it still waits on the customer — so they are answered here once, and no surface
reads either shape for itself.

## When a job is

A job document's days and times are its `dated_event` rows: a stamp, whose depth is how
specific it is, and a span in seconds (:func:`._hops_dates.event_bounds`). A document
written before them has none, and its header says it the old way: the first stamp is when,
a second the last day. A header stamp that names no day (a cycle stamp) is a job with no
date yet. A log row is dated by its `utc`, as the calendar has always read it.

## Which document is a job

The one holding a row the `job` archetype covers that carries no `lcl_id`. `covers` is
subsequence containment, so a log row (`msn_id, site_msn, lcl_id, utc, ...`) is covered by
`job` too; the trade is the whole difference between the two shapes, and it is what tells
a header from a log row.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from typing import Any

from micyte.core.datum_ops import archetype_shape as ash
from micyte.core.datum_ops.datum_resolve import as_text, decode_label, iter_marker_pairs

from ._hops_dates import event_bounds, hops_token_to_datetime, specificity_of
from ._viewscope import _row_values, read_document

#: The archetypes a job is written in.
HEADER, SERVICE, EVENT, LOG_ROW = "job", "job_service", "dated_event", "job_event"


def _head(row: Any) -> list[Any]:
    return ash._row_head(getattr(row, "raw", None))


def _cents(text: Any) -> int | None:
    token = as_text(text).strip()
    return int(token) if token.lstrip("-").isdigit() else None


def _names_a_node(shape: Any) -> bool:
    """Whether ``shape`` (a ``RowShape``, or its ``str`` form ``L4:msn_id,...``) has an
    ``lcl_id`` field: a service row does, and neither a header nor a day or time does."""
    fields = getattr(shape, "fields", None)
    if fields is None:
        fields = str(shape).split(":", 1)[-1].split(",")
    return "lcl_id" in fields


def is_header(registry: Any, shape: Any) -> bool:
    """Whether a row of ``shape`` is a job document's header (see the module docstring)."""
    archetype = registry.get(HEADER) if registry is not None else None
    return bool(archetype is not None and shape and not _names_a_node(shape)
                and archetype.covers(shape))


def job_document_names(registry: Any, shapes: dict[str, Iterable[str]]) -> list[str]:
    """The documents among ``shapes`` (``name -> its row shapes``) that are jobs."""
    return sorted(name for name, held in shapes.items()
                  if any(is_header(registry, shape) for shape in held))


def _event(authority: Any, token: str, span: Any) -> dict[str, Any] | None:
    bounds = event_bounds(authority, token, span)
    if bounds is None:
        return None
    starts, ends, all_day = bounds
    seconds = _cents(span) or 0
    return {"starts": starts.isoformat(), "ends": ends.isoformat(),
            "day": starts.date().isoformat(), "all_day": all_day,
            "marker": all_day and seconds == 0, "stamp": token, "span": seconds}


def _legacy_events(authority: Any, stamps: list[str]) -> list[dict[str, Any]]:
    """A header written before `dated_event`: the first stamp is when, a second the last day."""
    starts = hops_token_to_datetime(authority, stamps[0]) if stamps else None
    if starts is None:
        return []
    last = hops_token_to_datetime(authority, stamps[1]) if len(stamps) > 1 else None
    days = max(0, (last.date() - starts.date()).days) if last is not None else 0
    token = "-".join(stamps[0].split("-")[:5])
    return [e for e in (_event(authority, token, days * 86400),) if e]


def read_job_document(document: Any, *, namespace: str, registry: Any, authority: Any,
                      names: Any) -> dict[str, Any] | None:
    """One job document as the CRM reads a job. ``None`` when it holds no header."""
    header = None
    services: list[dict[str, Any]] = []
    events: list[dict[str, Any]] = []
    event_archetype = registry.get(EVENT)
    service_archetype = registry.get(SERVICE)
    for row in getattr(document, "rows", ()) or ():
        shape = ash.row_shape(getattr(row, "raw", None), sandbox=namespace)
        if header is None and is_header(registry, shape):
            header = row
            continue
        if event_archetype is not None and event_archetype.covers(shape) \
                and not _names_a_node(shape):
            # THE RAW CELLS, not `_row_values`: a span of 10000000 seconds is eight binary
            # digits, which `decode_label` would read as a letter.
            pairs = [(as_text(m), as_text(v)) for m, v in iter_marker_pairs(_head(row))]
            fields = [(ash._field_name(m, sandbox=namespace), v) for m, v in pairs]
            token = next((v for f, v in fields if f == "utc"), "")
            span = next((v for f, v in fields if f == "time_span"), "0")
            found = _event(authority, token, span)
            if found:
                events.append({**found, "datum_address": as_text(row.datum_address)})
            continue
        if service_archetype is not None and service_archetype.covers(shape):
            values = _row_values(_head(row), namespace=namespace)
            node = next((v for v in values.get("lcl_id", ()) if v), "")
            services.append({
                "kind_node": node, "kind": names.label(node, key_field="lcl_id"),
                "quantities": [v for v in values.get("nominal", ()) if v],
                "price_cents": _cents(next(iter(values.get("price", ())), "")),
            })
    if header is None:
        return None
    values = _row_values(_head(header), namespace=namespace)
    stamps = [v for v in values.get("utc", ()) if v]
    if not events:
        events = _legacy_events(authority, stamps)
    events.sort(key=lambda e: e["starts"])
    who = next((v for v in values.get("msn_id", ()) if v), "")
    where = next((v for v in values.get("site_msn", ()) if v), "")
    name = as_text(getattr(document, "canonical_name", "")) or as_text(
        getattr(document, "document_name", "")).removesuffix(".json")
    open_cell = next((v for v in values.get("open", ()) if v), "")
    return {
        "source": "document", "document": name,
        "document_id": as_text(getattr(document, "document_id", "")),
        "datum_address": as_text(header.datum_address),
        "title": names.label(name, key_field="lcl_id") if name else "",
        "note": next((v for v in values.get("title", ()) if v), ""),
        "who_msn": who, "who": names.label(who, key_field="msn_id") if who else "",
        "where_msn": where, "where": names.label(where, key_field="msn_id") if where else "",
        "kinds": [s["kind"] for s in services if s["kind"]],
        "services": services,
        "price_cents": _cents(next(iter(values.get("price", ())), "")),
        "events": events,
        "open": open_cell == "1",
        "undated": not events,
        "stamp_specificity": specificity_of(stamps[0]) if stamps else 0,
    }


def read_log_row(row: Any, *, namespace: str, authority: Any, names: Any,
                 document: str) -> dict[str, Any]:
    """One `job_event` row as the CRM reads a job: one trade, dated by its `utc`."""
    values = _row_values(_head(row), namespace=namespace)
    stamps = [v for v in values.get("utc", ()) if v]
    events = _legacy_events(authority, stamps)
    kind = next((v for v in values.get("lcl_id", ()) if v), "")
    who = next((v for v in values.get("msn_id", ()) if v), "")
    where = next((v for v in values.get("site_msn", ()) if v), "")
    label = names.label(kind, key_field="lcl_id") if kind else ""
    price = _cents(next(iter(values.get("price", ())), ""))
    return {
        "source": "log", "document": document, "document_id": "",
        "datum_address": as_text(row.datum_address),
        "title": decode_label(next((v for v in values.get("title", ()) if v), "")) or label,
        "note": "",
        "who_msn": who, "who": names.label(who, key_field="msn_id") if who else "",
        "where_msn": where, "where": names.label(where, key_field="msn_id") if where else "",
        "kinds": [label] if label else [],
        "services": [{"kind_node": kind, "kind": label, "quantities": [],
                      "price_cents": price}] if kind else [],
        "price_cents": price,
        "events": events,
        "open": False,
        "undated": not events,
        "stamp_specificity": specificity_of(stamps[0]) if stamps else 0,
    }


def iter_jobs(store: Any, *, tenant_id: str, sandbox: str, namespace: str, registry: Any,
              authority: Any, names: Any, shapes: dict[str, Iterable[str]],
              logs: dict[str, str]) -> Iterator[dict[str, Any]]:
    """Every job in ``sandbox``: each job document, then each row of each job log.

    ``shapes`` and ``logs`` are the caller's one fold of the sandbox (the calendar's
    `log_documents` makes both), so the sandbox is not folded twice."""
    for name in job_document_names(registry, shapes):
        found = store.document_id_for(tenant_id=tenant_id, sandbox=sandbox, name=name)
        document = read_document(store, tenant_id=tenant_id, document_id=found) if found else None
        if document is None:
            continue
        job = read_job_document(document, namespace=namespace, registry=registry,
                                authority=authority, names=names)
        if job is not None:
            yield job
    log_row = registry.get(LOG_ROW)
    for name, archetype in sorted(logs.items()):
        if archetype != LOG_ROW or log_row is None:
            continue
        found = store.document_id_for(tenant_id=tenant_id, sandbox=sandbox, name=name)
        document = read_document(store, tenant_id=tenant_id, document_id=found) if found else None
        for row in getattr(document, "rows", ()) or ():
            if log_row.covers(ash.row_shape(row.raw, sandbox=namespace)):
                yield read_log_row(row, namespace=namespace, authority=authority,
                                   names=names, document=name)


__all__ = ["EVENT", "HEADER", "LOG_ROW", "SERVICE", "is_header", "iter_jobs",
           "job_document_names", "read_job_document", "read_log_row"]
