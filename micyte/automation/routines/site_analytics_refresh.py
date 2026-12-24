"""``site_analytics_refresh`` — fold each month's site traffic into the instance's books.

Analytics arrive as monthly leaflets in the FND service's own store. They were
consolidated into every instance's `pim/analytics` document on 2026-08-28, which made a
client's numbers theirs; this is what keeps them so, because a back-fill is a moment and
a month is recurring.

**It declares a WRITE and a CALL.** The call is `fnd_service:analytics.read` — the one
read-only operation on the site port — and the write is the analytics document in the
instance's own app sandbox. Declaring both is the request: an operator grants the call and
the write separately, and a routine holding the call alone can count but not record.

**Named for the job, not the client.** `site_analytics_refresh`, never `mln_analytics`.
Which site it reads comes from the port binding, which is a per-client fact and belongs in
per-client configuration — the `handyman_erp` lesson.

**It ships refusing.** No grant exists until somebody writes one, so every line reads
DENIED on a fresh instance. That is the resting state, not a misconfiguration: the whole
point of declaring an unattended writer is that turning it on is a reviewed act.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from micyte.ports.datum_write_policy import DeclaredWrite
from micyte.ports.external_call_policy import DeclaredCall

from .._contract import RoutineContext, RoutineDecision, RoutineEffect

#: The service token the FND Service extension is granted under. Host-side (`fnd_app`),
#: and `micyte` may not reach there — the boundary that lets MiCyte ship standalone.
#: Pinned by a test that compares the two.
_FND_SERVICE = "fnd_service"

#: Where the months land. The instance's own app sandbox, one document, one row per
#: period — the shape `site_analytics_month` declares.
ANALYTICS_SANDBOX = "pim"
ANALYTICS_DOCUMENT = "analytics"


class SiteAnalyticsRefreshRoutine:
    """Declared, refusable, and driven by hand until an operator grants it.

    `evaluate` deliberately does not read the leaflets. A routine's `evaluate` returns
    EFFECTS the runner may apply; reaching the port needs the host's adapters and the
    client's credential, and this class's contribution is the DECLARATION the runner
    authorizes and the Functions surface reads.

    Stated as a decline with a reason rather than a stub that raises, because a reason is
    what an operator finds in a log — and "nobody has turned this on" is a true one.
    """

    routine_id = "site_analytics_refresh"
    label = "Site analytics refresh"
    summary = (
        "Read this instance's monthly site traffic through the site port and record it "
        "in its own analytics document — one row per period, merged by domain."
    )
    #: The document it would write. `append` because a statement is new, never a rewrite:
    #: a month that kept filling gets a newer row, and the older one stays as history.
    writes = (
        DeclaredWrite(document_kind=ANALYTICS_DOCUMENT, action="append",
                      sandbox_id=ANALYTICS_SANDBOX),
    )
    #: The one operation it needs. Not `page.list`, not `article.publish` — a counter has
    #: no business holding a publisher's grant.
    calls = (
        DeclaredCall(service=_FND_SERVICE, operation="analytics.read"),
    )

    def evaluate(self, context: RoutineContext) -> RoutineDecision:
        """Decide which periods are missing, and return one effect that appends them.

        The port read and the datum write both arrive through ``context.resources`` — the
        host wires them, and this module never learns what a leaflet is or where the store
        lives. That is not fastidiousness: `micyte` may not import `fnd_app`, and a routine
        that reached for either directly could not ship in the published package.

        **A recorded period is restated only when it has GROWN** (2026-10-16). New periods
        are appended; a recorded period whose port counts are all at least the latest
        statement and one higher is appended AGAIN, as a newer statement, and readers take
        the newest (`latest_period_statements`). The old row is kept, so a re-run still
        cannot rewrite history, and the declared action is still `append` — a replace here
        would rewrite the 138MB catalog blob. A period the port reports LOWER than the
        books (a correction made by hand) is left alone.

        **Unless the run names it** (2026-10-18). ``context.resources["restate_periods"]`` is
        an operator's explicit list — the CLI's ``--restate <msn> <YYYY-MM>`` — and a period
        on it is appended at the port's current counts whether they rose or FELL. That is
        how a correction made in the leaflets (four preview visits struck from one client's
        October) reaches the books: the nightly rule reads the lower count as something it
        must not undo, and left to itself would have shown the old number for ever. Still an
        append, still the newest statement; the old row stays as history. A named period the
        port does not report, or one the books already hold at those counts, declines with
        a reason — the explicit path refuses as plainly as the nightly one.
        """
        source = context.resources.get("site_analytics")
        if source is None:
            return RoutineDecision(
                fired=False,
                reason=(
                    "no site analytics source in this run's resources: the host wires the "
                    "port read and the datum writer, and without them this routine has "
                    "nothing to read and nowhere to put it"
                ),
                effects=(),
            )

        periods = tuple(source.read())
        recorded = source.recorded_figures()
        restate = _requested_periods(context.resources.get("restate_periods"))
        if restate:
            return self._restate(source, periods, recorded, restate,
                                 sandbox_id=context.sandbox_id)
        fresh = tuple(
            entry for entry in periods
            if _as_period(entry) and _as_period(entry) not in recorded
        )
        grown = tuple(
            entry for entry in periods
            if _as_period(entry) in recorded and _has_grown(entry, recorded[_as_period(entry)])
        )
        if not fresh and not grown:
            return RoutineDecision(
                fired=False,
                reason=(
                    f"nothing new: the port reports {len(periods)} period(s) and all of "
                    "them are already in this instance's records at their current counts"
                ),
                effects=(),
            )

        due = tuple(sorted(fresh + grown, key=_as_period))
        names = ", ".join(sorted(_as_period(entry) for entry in due))
        parts = []
        if fresh:
            parts.append(f"{len(fresh)} new")
        if grown:
            parts.append(f"{len(grown)} grown since recorded")
        return RoutineDecision(
            fired=True,
            reason=f"{' and '.join(parts)} period(s) from the site port: {names}",
            effects=(
                RoutineEffect(
                    write=self.writes[0].bound_to(context.sandbox_id),
                    description=f"append {len(due)} period(s) to {ANALYTICS_DOCUMENT}: {names}",
                    apply=lambda: source.append(due),
                ),
            ),
        )


    def _restate(self, source: Any, periods: tuple[Mapping[str, object], ...],
                 recorded: Mapping[str, Mapping[str, str]],
                 restate: frozenset[str], *, sandbox_id: str) -> RoutineDecision:
        """Append the named periods at the port's current counts, risen or fallen.

        Only the named periods: an explicit restatement is one operator's one act, and the
        months that merely grew overnight are the nightly run's business. Declines, with
        the period named, when the port does not report it — a period the port has no
        leaflet for cannot be restated FROM the port — and when the books already hold it
        at these counts, because a row that repeats the row before it says nothing.
        """
        reported = {_as_period(entry): entry for entry in periods if _as_period(entry)}
        missing = sorted(period for period in restate if period not in reported)
        if missing:
            return RoutineDecision(
                fired=False,
                reason=(f"cannot restate {', '.join(missing)}: the site port reports no such "
                        "period for this instance, and the books can only be restated from "
                        "what the port reports"),
                effects=(),
            )
        due = tuple(reported[period] for period in sorted(restate)
                    if _counts(reported[period]) != _counts(recorded.get(period) or {}))
        if not due:
            return RoutineDecision(
                fired=False,
                reason=(f"nothing to restate: the books already hold {', '.join(sorted(restate))} "
                        "at the port's current counts"),
                effects=(),
            )
        names = ", ".join(_as_period(entry) for entry in due)
        return RoutineDecision(
            fired=True,
            reason=f"{len(due)} period(s) restated on request from the site port: {names}",
            effects=(
                RoutineEffect(
                    write=self.writes[0].bound_to(sandbox_id),
                    description=f"append {len(due)} restated period(s) to {ANALYTICS_DOCUMENT}: {names}",
                    apply=lambda: source.append(due),
                ),
            ),
        )


#: The four counts a period is recorded with, in the port's own words.
_COUNTS = ("visitors", "sessions", "views", "bots")


def _counts(entry: Mapping[str, object]) -> tuple[str, ...]:
    """The four counts as the text the books keep them in, for an exact comparison."""
    return tuple(str(entry.get(key, "")).strip() for key in _COUNTS)


def _requested_periods(value: object) -> frozenset[str]:
    """The periods a run asked to restate, or nothing. A string is one period; any other
    iterable is several. Normalised to stripped text — whether each one EXISTS is the
    port's answer, given in `_restate` with the name attached."""
    if value is None:
        return frozenset()
    if isinstance(value, str):
        items: list[object] = [value]
    else:
        try:
            items = list(value)
        except TypeError:
            return frozenset()
    return frozenset(str(item).strip() for item in items if str(item).strip())


def _has_grown(entry: Mapping[str, object], recorded: Mapping[str, str]) -> bool:
    """Whether the port now reports MORE for a period than its latest recorded statement.

    THE OPEN MONTH. A month enters the books the first morning the port reports it, and
    on that morning it holds a few hours of traffic. Leaving every recorded period alone
    froze September at 1–7 visitors in every instance on 2026-09-01 while the site went
    on to count hundreds — the strip drew a collapse that never happened.

    GROWN, not merely different. A leaflet only accumulates, so a site's count for a
    month can rise and has no honest way to fall: every count at least what is recorded
    and one of them more is a month that kept filling. Anything else — a count lower than
    the books, a value that is not a number, a key the port left out — is a statement this
    routine cannot improve on, and it is left exactly as recorded.
    """
    try:
        now = [int(str(entry.get(key)).strip()) for key in _COUNTS]
        then = [int(str(recorded.get(key)).strip()) for key in _COUNTS]
    except (TypeError, ValueError):
        return False
    return all(n >= t for n, t in zip(now, then, strict=True)) and now != then


def _as_period(entry: object) -> str:
    """The period key of one port entry, or ``""`` if it has none.

    Tolerant of a missing key rather than raising, because the port is another codebase's
    output: an entry this routine cannot place in time is one it declines to record, and
    an unattended writer that crashes on a malformed row stops recording the good ones too.
    """
    if not isinstance(entry, Mapping):
        return ""
    value = entry.get("period")
    return str(value).strip() if value is not None else ""
