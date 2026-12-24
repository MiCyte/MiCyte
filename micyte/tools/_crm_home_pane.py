"""The CRM's HOME tab: the month, what is booked next, what is still open, the year so far;
and the two pages that add to it.

The operator, 2026-11-29: *"I'd like the home tab to be a dashboard of sorts that shows the
calendar, an area to add a new job, or add a new contact entry"*, and on 2026-11-30, with
mock-ups: *"CRM home dashboard should be easier to look at: 1. Calendar - Jobs up coming
subsection below ... 2. New contact button (try instead designing a dotted line box for
this.) 3. Job - New Job (another dotted line below the contact new button, each opens a new
page ...) - Jobs Open ... 4. A section below open jobs might just be like analytics for
jobs."*

So the page is ONE container, ``crm_home``, drawn from one read of the sandbox
(`calendar_viewer.calendar_and_jobs`): the calendar's own payload, the jobs still open and
the year (`_crm_home`). The two dashed tiles name a PAGE in the surface query
(:data:`PAGE_PARAM`), and the next answer is that page instead of Home:

* **New job** (``crm_job_page``) — after the phone's own New Event: a contact searched out
  of the book or a new one with an Address section, any number of days and times, the
  services as rows that wear their glyphs, a price, notes, *waiting on the customer*, and
  photographs. It posts ``job_manager``'s ``save_job_document``.
* **New contact** (``crm_contact_page``) — the person and an Address section. It posts
  ``contacts_manager``'s ``save_contact``.

No write of its own: an action has one owning tool (`_write_owners`), and this page is a
caller of two.
"""

from __future__ import annotations

from typing import Any

from micyte.core import archetypes as arc
from micyte.core.datum_ops.datum_resolve import as_text
from micyte.engine import Engine, as_engine, engine_handed

from . import _crm_home as home
from . import _node_names as nn
from .calendar_viewer import calendar_and_jobs
from .job_manager import JobManager

_SCHEMA = "mycite.v2.portal.workbench.tool.crm_home.v1"
_TENANT = "fnd"

#: No client renderer is registered under this id: `paintPanelInto` falls through to the
#: CONTAINER renderer (`crm_home`, `crm_job_page`, `crm_contact_page`).
TOOL_ID = "crm_home"

#: The surface parameter a tile sets to open its page; clearing it is the way back.
PAGE_PARAM = "crm_page"
NEW_JOB, NEW_CONTACT = "new_job", "new_contact"
#: The tiles, in the operator's order: the contact first, the job below it.
PAGES: tuple[tuple[str, str], ...] = ((NEW_CONTACT, "New contact"), (NEW_JOB, "New job"))

_JOB_ROUTE = "/portal/api/v2/jobs/save_job_document"
#: Saying a job waiting on its customer has answered: its header's `open` cell, set to 0.
_ANSWER_ROUTE = "/portal/api/v2/jobs/set_job_open"
_CONTACT_ROUTE = "/portal/api/v2/contacts/save_contact"


def _today() -> str:
    from datetime import date  # read at call time; see `HomePane._home`

    return date.today().isoformat()


def _notice(text: str) -> dict[str, Any]:
    # Still a whole `crm_home`: the page draws the notice alone, and the contract's
    # required keys are there, empty, rather than missing.
    return {"schema": _SCHEMA, "container": "crm_home", "title": "Home", "notice": text,
            "calendar": {}, "open_jobs": [], "page_param": PAGE_PARAM, "pages": []}


class HomePane:
    """The month beside the two pages that add to it, and what the work comes to."""

    tool_id = TOOL_ID
    label = "Home"
    #: A WRAPPER, not a tool: `crm_home` names nothing in the registry. The registered
    #: tools whose payloads and writes stand here are what the hub composes.
    #: Not `calendar` since 2026-11-30: the month is the calendar's own payload, built by
    #: its function (`calendar_and_jobs`) for this one sandbox, and the calendar tool keeps
    #: its own door; the two pages post `job_manager`'s and `contacts_manager`'s writes.
    composes: tuple[str, ...] = ("job_manager", "contacts_manager")

    @engine_handed
    def build_panel_payload(
        self, *, engine: Engine, sandbox_id: str, document_id: str,
        datum_address: str, extra_query: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        del document_id, datum_address
        engine = as_engine(engine)
        sandbox = as_text(sandbox_id)
        if not engine.configured:
            return _notice("authority database not configured")
        if not sandbox:
            return _notice("no sandbox selected")
        page = as_text((extra_query or {}).get(PAGE_PARAM))
        if page == NEW_JOB:
            return self._job_page(engine, sandbox, as_text((extra_query or {}).get("msn_id")))
        if page == NEW_CONTACT:
            return self._contact_page(engine, sandbox)
        return self._home(engine, sandbox)

    # ── Home ────────────────────────────────────────────────────────────────────────
    def _home(self, engine: Engine, sandbox: str) -> dict[str, Any]:
        # The clock is imported HERE, as every clock reader in this package does, so a
        # build pinned to a day (the published demos) answers that day and not the wall's.
        from datetime import date

        store = engine.store
        calendar, jobs = calendar_and_jobs(store, tenant_id=_TENANT, sandbox=sandbox)
        today = date.today()
        return {
            "schema": _SCHEMA,
            "container": "crm_home",
            "title": "Home",
            "sandbox_id": sandbox,
            "today": today.isoformat(),
            # The calendar's OWN payload: its events, its coverage, its notice when the
            # sandbox has nothing dated. The month is drawn from it, never from a copy.
            "calendar": calendar,
            "open_jobs": home.open_jobs(jobs),
            "year": home.year_summary(jobs, year=today.year,
                                      knocks=_knocks(store, sandbox, today.year)),
            "page_param": PAGE_PARAM,
            "pages": [{"id": pid, "label": label} for pid, label in PAGES],
            "answer": {"route": _ANSWER_ROUTE, "sandbox_id": sandbox, "success_label": "Answered"},
        }

    # ── New job ─────────────────────────────────────────────────────────────────────
    def _job_page(self, engine: Engine, sandbox: str, msn: str = "") -> dict[str, Any]:
        from ._services import no_services_branch, offered_services
        from .contacts_manager import contact_choices
        from .lcl_editor import icon_faces

        store = engine.store
        found = JobManager().pickers(engine=engine, sandbox_id=sandbox) or {}
        # Whose `system` sandbox: every instance keeps one, and the lookup refuses to guess.
        # A refusal is SAID where the services would be, never drawn as an empty tree.
        unread = ""
        try:
            options, log = offered_services(store, tenant_id=_TENANT, sandbox=sandbox, msn_id=msn)
        except Exception as exc:  # the reader's refusals are not one type
            options, log, unread = [], None, f"The services could not be read: {exc}"
        # THE GLYPH EACH SERVICE WEARS, decoded on the server (`icon_faces`) for the reason
        # the domain surface gives: the rows are the drawing, and a client that decoded
        # them would be a second implementation of the codec.
        slots = {as_text(o["value"]): log.icon_of(as_text(o["value"])) for o in options} \
            if log is not None else {}
        faces = icon_faces(engine, sandbox, log, only={s for s in slots.values() if s}) \
            if log is not None else {}
        # A slot whose rows did not decode has no face, and its service draws no glyph.
        worn = {value: slot for value, slot in slots.items() if slot in faces}
        services = [{
            "value": as_text(o["value"]), "label": as_text(o["label"]),
            "group": as_text(o.get("group")), "depth": int(o.get("depth") or 0),
            "glyph": worn.get(as_text(o["value"]), ""),
        } for o in options]
        return {
            "schema": _SCHEMA,
            "container": "crm_job_page",
            "title": "New job",
            "sandbox_id": sandbox,
            "today": _today(),
            "page_param": PAGE_PARAM,
            "contacts": contact_choices(_contact_rows(store, sandbox)),
            "states": list(found.get("states") or []),
            "cities": list(found.get("cities") or []),
            "services": services,
            "glyphs": faces,
            "services_notice": "" if services else (unread or no_services_branch(sandbox)),
            "submit": {"route": _JOB_ROUTE, "sandbox_id": sandbox, "success_label": "Saved"},
        }

    # ── New contact ─────────────────────────────────────────────────────────────────
    def _contact_page(self, engine: Engine, sandbox: str) -> dict[str, Any]:
        found = JobManager().pickers(engine=engine, sandbox_id=sandbox) or {}
        return {
            "schema": _SCHEMA,
            "container": "crm_contact_page",
            "title": "New contact",
            "sandbox_id": sandbox,
            "page_param": PAGE_PARAM,
            "states": list(found.get("states") or []),
            "cities": list(found.get("cities") or []),
            "submit": {"route": _CONTACT_ROUTE, "sandbox_id": sandbox,
                       "success_label": "Saved"},
        }


def _contact_rows(store: Any, sandbox: str) -> list[dict[str, Any]]:
    """The sandbox's contacts, read the way the contact book reads them."""
    from ._viewscope import read_document
    from .contacts_manager import CONTACT_ARCHETYPE, CONTACTS, contact_rows

    found = store.document_id_for(tenant_id=_TENANT, sandbox=sandbox, name=CONTACTS)
    if not found:
        return []
    registry = arc.registry_for(store.read_documents_by_sandbox(
        tenant_id=_TENANT, sandbox=arc.ARCHETYPE_SANDBOX))
    names = nn.name_index_for(store, tenant_id=_TENANT, sandbox=sandbox, registry=registry)
    return contact_rows(read_document(store, tenant_id=_TENANT, document_id=found),
                        sandbox=sandbox, archetype=registry.get(CONTACT_ARCHETYPE), names=names)


def _knocks(store: Any, sandbox: str, year: int) -> int | None:
    """Doors knocked in ``year``, or ``None`` for a sandbox that keeps no canvassing log
    (the page then draws no tile for it, rather than a zero nobody earned)."""
    from ._hops_dates import chrono_authority
    from ._viewscope import read_document
    from .canvass_manager import CANVASS_ARCHETYPE, CANVASS_LOG

    found = store.document_id_for(tenant_id=_TENANT, sandbox=sandbox, name=CANVASS_LOG)
    if not found:
        return None
    anchor = store.document_id_for(tenant_id=_TENANT, sandbox=sandbox, name="anchor")
    authority = chrono_authority(read_document(store, tenant_id=_TENANT, document_id=anchor)) \
        if anchor else None
    registry = arc.registry_for(store.read_documents_by_sandbox(
        tenant_id=_TENANT, sandbox=arc.ARCHETYPE_SANDBOX))
    return home.knocks_in_year(
        read_document(store, tenant_id=_TENANT, document_id=found), sandbox=sandbox,
        archetype=registry.get(CANVASS_ARCHETYPE), authority=authority, year=year)


__all__ = ["NEW_CONTACT", "NEW_JOB", "PAGES", "PAGE_PARAM", "TOOL_ID", "HomePane"]
