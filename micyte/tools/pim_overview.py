"""PIM's home — what this instance's PIM sandbox holds, and whether its seam is connected.

PIM is the CLIENT's application, on the client's own instance: the channel is where an
alias manages the services they pay for and collects API keys, the Use button binds a key
to one of their ports, and thereafter the relationship with those provider services is
facilitated here. The sandbox keeps datum record documents — analytics, contacts signed up
from the website, newsletter drafts — fed through the ports the client's own key permits.

## Why the home tab is the FIRST tool and not a placeholder

An app's hub must be one of its own tools; the contract refuses a hub that points at
somebody else's. PIM's first draft borrowed `contacts_manager` from quiar, which is wrong
twice: a tool belongs to exactly ONE lineage (`packages_by_tool` raises on a shared
claim), and quiar's contacts are a CRM's, while PIM's are *people who signed up on a
website*. Same word, different record.

So this is what PIM can honestly serve on day one, and it answers the question a client
actually has first: **is anything connected yet?** A tab showing an empty analytics table
cannot distinguish "no visitors" from "no key bound", and those want opposite actions.

## It reads, and does not reach

No network call and no port invocation. The seam's STATE is read from this instance's own
configuration — is a binding present, is a grant written — never by trying the seam and
seeing what happens. Probing to render a page would make a status row depend on somebody
else's uptime, and the answer "unavailable" would be indistinguishable from "not
configured", which is the distinction this whole panel exists to draw.
"""

from __future__ import annotations

import calendar
import json
import re
from datetime import date
from pathlib import Path
from typing import Any

from micyte.engine import Engine, engine_handed
from micyte.state_machine.portal_shell.shell_schemas import WORKBENCH_UI_TOOL_ROUTE

from ._registry import register
from .pim_design import PimDesign, _pretty_date, build_site_payload

_SCHEMA = "mycite.v2.portal.workbench.tool.pim_overview.v1"

#: The hub's own query parameter. Every nesting level owns one, so selecting a Design
#: sub-tab cannot move the tab the hub is on.
TAB_QUERY = "pim_tab"

#: The Analytics tab's OWN sub-tab parameter. Every nested hub in this
#: codebase gets one; sharing the parent's moves the parent when a sub-tab
#: is picked.
ANALYTICS_QUERY = "analytics_section"
#: The Email tab's OWN sub-tab parameter (Addresses | Spam | Held), for the same reason.
EMAIL_QUERY = "email_section"
#: The Held sub-tab's OPEN message (2026-10-18): the S3 key of one of THIS instance's held
#: messages, checked against the host's own list before anything is drawn for it. Its own
#: parameter so opening a message does not move the sub-tab.
HELD_QUERY = "held_message"

#: The Payment tab's own sub-tab key (2026-10-26). EVERY NESTING LEVEL OWNS ITS OWN
#: PARAM, or opening a processor moves the parent tab instead — the rule this file states
#: for `email_section` and `resource_tab`. Payment sits at level 2, inside the "at most
#: two tab levels" convention.
PAYMENT_QUERY = "payment_section"

#: The service that must be on the account before a client is offered a processor form.
#: Gating on it is NOT the chicken-and-egg the tab itself was fixed for: that deadlock
#: existed because the gate asked whether the CLIENT had already connected, and only the
#: client could change it. This asks whether the OPERATOR has put payment processing on
#: the account, which the operator can do without the client touching anything.
PAYMENT_SERVICE = "payment_processing"
#: Resources' subtab, and the arrangement row that is OPEN. Each nesting level owns its own
#: parameter, so a refetch re-opens both where the reader left them.
RESOURCE_TAB_QUERY = "resource_tab"
#: The arrangement node open for renaming or moving (2026-10-16). Its value is a node of
#: THIS instance's own branch, checked against the branch before anything is drawn for it.
#: `resource_act` — the tab strip of forms it replaces — is retired with them.
RESOURCE_NODE_QUERY = "resource_node"
#: ``resource_node=new``: the Folders tab opens its add form (2026-12-08, the design review:
#: "The add form is always open and takes half the screen. Put it behind a 'New folder'
#: button"). A node is an lcl id (digits and dashes), so the word cannot name one.
NEW_FOLDER = "new"

#: WHICH MONTH the strip has selected. Its own key for the same reason the sub-tab has
#: one: a period is picked from inside a sub-tab, and spending `ANALYTICS_QUERY` on it
#: would throw the reader back to Overview the moment they chose a month to look at.
ANALYTICS_PERIOD = "analytics_period"

#: The trailing window the rollup reader is ASKED for. Nothing offers another yet, which
#: is exactly why the label under "How people arrived" is NOT written from this number —
#: it is read back off the rollup's own `period` block. See `_window_label`.
SUMMARY_WINDOW_DAYS = 90

DEFAULT_TAB = "home"

#: The sentence under Home's account section (2026-10-26), the operator's words kept as
#: written: where services are configured now that the Tabs list has left this page, and
#: where to change them. Said once, on the storage meter that closes the section.
#: Two readings, one per door, because the sentence names a page: the operator reaches
#: Utilities from the shell that draws this, and a CLIENT does not — their vhost answers
#: 404 for /portal/utilities (measured 2026-10-26), so on their door the same two facts
#: are said in their terms: who configures the services, and where THEY change them.
#: The client's words are the default: true for anybody, and what the tool-panels
#: export draws. `_reader` picks, from the door fact the host hands in.
HOME_NOTE = ("Your host configures this app's services from its Utilities page. To change "
             "or add services, or payment information, visit your profile page.")
HOME_NOTE_OPERATOR = ("Services are configured from this app's page on Utilities. The client "
                      "changes or adds services, or payment information, from their "
                      "profile page.")
#: Said before it on a FREE account, whose plan includes the records and no website
#: files — the sentence the Storage tab's table carried for that tier, kept because the
#: refusal it warns of is real (a write past the allowance is refused, and says so).
FREE_NOTE = ("A free account includes the records shown and no website files. Past the "
             "allowance a write is refused with a sentence that says so; upgrading to a "
             "base account raises it.")
#: The one sentence under a free plan's website files on Home's meter (2026-12-06). The
#: owner's design handoff: a plan that names no website files drawn beside 344.99 MB of
#: them "reads as an exceeded quota ... State which is true." Both halves are true of
#: every free plan: it includes none (a site write is refused and says so), and what a
#: site holds is never taken from the records allowance, which is measured alone.
FREE_SITE_NOTE = "Not part of a free plan, and not counted against your records."

#: Where the Resources tab's arrangement forms post — the door as it is registered, and the
#: same address `_payment_pane`'s form already uses. The `/pim/` segment says which of the
#: two doors it is: this one resolves the instance from the sign-in header, while the
#: operator's `/portal/api/v2/<thing>` reads it from the body. The action is appended by the
#: form that uses it, under the OPERATION's own name, because the write gate judges a
#: request by that word and an undeclared one has no document kind to be measured against.
#:
#: NOT YET REACHABLE FROM A CLIENT'S OWN DOMAIN, and that is a fact about the HOST rather
#: than about this line. Read from `fnd_app/deploy/nginx-*.conf` on 2026-09-01: a client
#: vhost proxies `/dashboard/api/` to `/__fnd/` and, under `/portal/`, only
#: `/portal/static/` — so this address answers through the operator's compendium and
#: reaches the static site on `brockspressurewashing.com`. Closing that is the door's own
#: half of the work: an `/__fnd/pim/resources/<action>` registration beside
#: `/__fnd/pim/site/<action>`, or a `_repoint_client_forms` rule, either of which moves
#: with this constant rather than against it.
# `/__fnd/pim/...`, not `/portal/api/...`. A client vhost proxies `/dashboard/api/`
# to `/__fnd/` and proxies `/portal/api/` nowhere — verified 2026-09-03, a POST to
# /portal/api/v2/pim/resources/define_type on brockspressurewashing.com answers 404.
# The operator spelling still answers; the handler carries both routes.
_RESOURCES_ROUTE = "/__fnd/pim/resources"


def _host_route(context: Any, key: str, default: str) -> str:
    """The door the HOST names for ``key`` in ``context["routes"]``.

    ``default`` only when the host named none: an EMPTY route is the host saying this
    render has no door for that act (the operator's shell, for an act that is the
    client's alone), and the form is not drawn.
    """
    routes = (context or {}).get("routes") if isinstance(context, dict) else None
    if isinstance(routes, dict) and key in routes:
        return _as_text(routes.get(key))
    return default


def _reader(context: Any) -> str:
    """``"operator"`` or ``"client"``: whose shell drew this render, as the HOST says.

    The host puts the word in ``context["reader"]`` (the operator's own shell drawing a
    client's app, or the client's door). Anything else — a render with no host, the
    tool-panels export — reads as the client, whose words are true for anybody.
    """
    word = (context or {}).get("reader") if isinstance(context, dict) else None
    return "operator" if _as_text(word) == "operator" else "client"


def _home_note(context: Any) -> str:
    """The Home note in the reader's own terms: Utilities for the operator, who can
    open it; "your host configures" for the client, who cannot."""
    return HOME_NOTE_OPERATOR if _reader(context) == "operator" else HOME_NOTE


# THE READINESS TABLE IS RETIRED (2026-08-28).
#
# `RECORD_KINDS` listed PIM's four record kinds against their archetype and the tool that
# opens each, and the home tab drew it. It answered a real question — "is anything
# connected yet?" — and it answered it in three ways, not one: a kind with no archetype
# has no surface however the seam is configured, which is a different fact from a seam
# nobody has bound, and they want opposite actions from opposite people.
#
# It was the wrong page for it. Operator, 2026-08-28: the home tab "should be a general
# page about services provided and storage used, perhaps also a small analytics overview
# on a single dashboard surface" — and what stood there was a developer's view of the
# app's own readiness, on the first screen a client sees.
#
# The distinction is NOT lost with it. It moved to where a client can act on it: each
# seam-fed tab says, in its own empty state, whether it holds nothing because nothing has
# arrived or because the port is not connected — and names the next step when it is the
# second. `_seam_pane` is the one builder for that, so Analytics and Email cannot come to
# describe an unconnected seam two different ways.


def _last_send_sentence(last: dict[str, Any]) -> str:
    """"last send 7 Oct: 1,191 of 1,191 sent" — from the ledger's counts, nothing per reader."""
    if not isinstance(last, dict) or not _as_text(last.get("dispatch_id")):
        return ""
    when = _as_text(last.get("requested_at"))[:10]
    try:
        import datetime as _dt
        when = _dt.date.fromisoformat(when).strftime("%-d %b")
    except ValueError:
        pass
    sent, target = int(last.get("sent_count") or 0), int(last.get("target_count") or 0)
    tail = " · still sending" if _as_text(last.get("status")) == "queued" else ""
    return f"last send {when}: {sent:,} of {target:,} sent{tail}"


def _last_send_notice(last: dict[str, Any]) -> str:
    """What the last send did NOT do, said plainly, or nothing when it reached everyone."""
    if not isinstance(last, dict) or not _as_text(last.get("dispatch_id")):
        return ""
    parts = []
    for key, word in (("failed_count", "failed"), ("uncertain_count", "uncertain"),
                      ("bounced_count", "bounced"), ("complained_count", "marked it as spam")):
        n = int(last.get(key) or 0)
        if n:
            parts.append(f"{n:,} {word}")
    if not parts:
        return ""
    sentence = f"The last send, \"{_as_text(last.get('subject'))[:60]}\": {', '.join(parts)}."
    if int(last.get("uncertain_count") or 0):
        sentence += (" Uncertain means a send was claimed and never confirmed; nobody is sent twice by a "
                     "guess, and those readers can be re-queued deliberately.")
    if int(last.get("bounced_count") or 0) or int(last.get("complained_count") or 0):
        sentence += " Bounced and complaining readers have come off the list."
    names = [_as_text(r.get("email")) for r in (last.get("not_sent") or [])][:8]
    if names:
        sentence += " Not reached: " + ", ".join(names) + ("…" if len(last.get("not_sent") or []) > 8 else "") + "."
    return sentence


def _as_text(value: object) -> str:
    return "" if value is None else str(value).strip()


def _config(private_dir: Any) -> dict[str, Any]:
    if not private_dir:
        return {}
    path = Path(private_dir) / "config.json"
    if not path.is_file():
        return {}
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return loaded if isinstance(loaded, dict) else {}


def seam_state(
    config: dict[str, Any], *, port_id: str = "email_provider", sandbox: str = "",
    msn_id: str = "", bindings: list[dict[str, Any]] | None = None,
) -> dict[str, str]:
    """Declared / bound / permitted, as three separate answers, FOR THIS SANDBOX.

    They are three because they fail differently and are fixed by different people. A
    single "connected" would collapse "nobody has chosen an extension" into "nobody has
    written the grant", and an operator would go looking in the wrong file.

    ``sandbox`` is not optional in spirit, and leaving it out is how this reported
    another client's binding. `port_bindings` is PORTAL-WIDE — one list in one
    `config.json` for every instance the portal serves — so "the first binding for
    `email_provider`" is the first one anybody has, not this instance's. Rendered live
    on 2026-08-26, a freshly installed app sandbox's home tab named ANOTHER TENANT'S
    binding id as its own: not a crash and not an empty state, but a confident wrong
    answer that puts one client's configuration on another client's surface.

    A binding names the sandboxes it acts for. One that does not name yours is not
    yours, and that is the question asked here.

    ``sandbox_ids`` holds NAMES, and a name is not an address — `oveure` is a sandbox two
    instances hold. The pair `(msn, sandbox)` is the address everywhere else in this
    stack, and since 2026-08-27 every binding carries its `msn_id`; since 2026-10-01 this
    reader asks by the pair (TASK-2026-09-30-001): a binding is ours when its `msn_id`
    is ours AND it names our sandbox. A sandbox named with no instance binds NOTHING —
    that lookup is the name-only read this function existed to narrow, and answering it
    "yes" would be the other client's binding on our tab again.

    ``next_step`` IS THE CLIENT'S SENTENCE, and only the client's. PIM has exactly one
    reader for this dict: `_seam_pane`, which feeds the Analytics and Email tabs a CLIENT
    opens. Until 2026-08-29 this field read "select an extension for this port on
    Ports" — which sounded like an operator's field because the file was first written
    for an imagined operator surface that reads `seam_state` — but a grep of every
    production caller found none: `utilities_surfaces.py`, the actual Ports tab, builds
    its own table from bindings and grants directly and never calls this function, and
    neither does anything else. An "operator wording" field with no operator reader is
    exactly the reader-with-no-writer this whole task exists to remove, so there is no
    second field here — ONE fact, ONE reader, ONE sentence, in the terms the reader who
    actually opens this tab can act on. (`masonlenehan.com` has zero nginx locations for
    `/portal/utilities`, confirming that reader is not the operator's Ports page.)
    """
    # The HOST's answer when it gave one. `port_bindings` is portal-wide and
    # `sandbox_ids` holds NAMES — every client's PIM sandbox is called `pim`, so a name
    # match is every instance at once. Only the host can narrow to the PAIR, because the
    # fence is the credential's `instance_msn_id`, and reading a credential is its job.
    # The config fallback is for a caller with no host context (a test, a script); it
    # narrows by name, which is better than not narrowing and is still not the address.
    prenarrowed = bindings is not None
    if prenarrowed:
        bindings = [b for b in bindings if isinstance(b, dict)]
    else:
        bindings = config.get("port_bindings")
        bindings = bindings if isinstance(bindings, list) else []
    wanted = _as_text(sandbox)
    owner = _as_text(msn_id)

    def _acts_for(binding: dict[str, Any]) -> bool:
        if prenarrowed:
            # The host narrowed these by the pair already (`_bindings_for_instance`).
            return True
        if not wanted and not owner:
            return True
        if not owner:
            return False
        if _as_text(binding.get("msn_id")) != owner:
            return False
        if not wanted:
            return True
        ids = binding.get("sandbox_ids")
        return wanted in {_as_text(x) for x in (ids if isinstance(ids, list) else [])}

    bound = next(
        (b for b in bindings
         if isinstance(b, dict) and _as_text(b.get("port_id")) == port_id
         and _acts_for(b)), None)
    binding_id = _as_text(bound.get("binding_id")) if bound else ""

    # `external_call_grants` is a LIST of grant objects in every config that has ever
    # shipped — `{actor_id, binding_ids, operations, services}`. Reading it as a dict
    # keyed `port:<binding_id>` returned {} every time, so `permitted` answered "no" for
    # every port on every instance, including bindings that were granted and working.
    # The mapping form is still accepted because a test fixture writes one.
    grants = config.get("external_call_grants")
    if isinstance(grants, dict):
        permitted = bool(binding_id) and bool(grants.get(f"port:{binding_id}"))
    else:
        permitted = bool(binding_id) and any(
            binding_id in (g.get("binding_ids") or [])
            for g in (grants if isinstance(grants, list) else [])
            if isinstance(g, dict)
        )

    return {
        "port": port_id,
        "declared": "yes",
        "bound": binding_id or "no",
        "permitted": "yes" if permitted else "no",
        "next_step": (
            "not connected yet — your operator hasn't turned this on" if not binding_id
            else "not connected yet — your operator is finishing the setup"
            if not permitted
            else "connected"
        ),
    }


# --- The client's own account -----------------------------------------------------
#
# WHAT THIS FILE MUST NOT DO. These panes need three facts PIM cannot reach for itself:
# which grantee address this instance's client authenticates as, what that account holds
# in the operator's books, and what the instance's records occupy. The first draft read
# them here — importing `fnd_app.instances...port_bindings` and naming the operator's msn
# as a constant — and broke two boundaries at once:
#
#   * `micyte/` is the package the repo split PUBLISHES. It must not import the FND
#     application (`test_micyte_fnd_boundary`), and it must not carry a live msn
#     (`test_public_package_has_no_live_instances`) — a customer address in a clone that
#     can never be recalled.
#   * and it is the same shape the `port` resolver already solved: a fact only the host
#     holds arrives through `host_context`, declared by `wants_host_context`.
#
# So the host computes them and hands them over. PIM renders what it is given and says
# what it was not.

#: PIM'S FEATURES — one entry per tab that can be turned off per instance.
#:
#: ONE SOURCE, MANY INSTANCES. Every instance renders PIM from this file; there is no
#: per-instance copy to drift. What differs between clients is CONFIGURATION, and this is
#: where the vocabulary of that configuration lives: which tabs an instance is entitled
#: to, and what each needs in order to work.
#:
#: `requires` names the port a tab reads through. UNTIL 2026-09-10 a tab whose port was
#: unbound or unpermitted still appeared when switched on and said which factor was
#: lacking ("a tab that vanishes teaches nothing"). The operator then asked for the
#: opposite — "Omit tabs that are not configured; e.g. authoring, payment, and/or
#: newsletter" — so a pane that reports `configured: False` is NOT drawn, and what the old
#: rule protected is kept in one place: Home carries a "Not shown" note naming each
#: omitted tab and the seam's next step, so the work order is still stated on the one
#: tab every instance has. The PANE still decides (one vocabulary): a seam pane is
#: configured when its port answered, Newsletter when the instance has one, Authoring and
#: Design when the site seam answers.
#:
#: PAYMENT IS THE ONE EXCEPTION, and it is an exception to the 2026-09-10 rule rather than
#: a drift from it (2026-10-26). Every other tab in that rule names a seam FND configures,
#: so omitting it withholds a door the client could not open anyway and Home names the next
#: step. The Payment tab is configured BY THE CLIENT, on itself: it carries the only form
#: in the client-facing stack that connects a processor. Gating it on `connected` made the
#: act impossible — the tab appeared once a processor was connected, and connecting one
#: required the tab. It reports `configured: True` on every path, and whether a processor
#: is connected is said INSIDE the pane, where it is actionable.
#:
#: `default_on` is what an install gets when nobody has configured it. Every tab defaults
#: on: an instance that holds a service and is shown nothing has been silently downgraded.
#:
#: `held` names the services in the grantor's books that UNLOCK the tab; `()` means the
#: tab is PIM's own and stands for every client. The two are different sentences about
#: absence and both are honest: "you do not pay for this" (held, and the tab never
#: appears) and "you pay for this and it is not connected yet" (requires, and the pane
#: says so). A tab is drawn only when it is switched on AND, if it names services, the
#: account holds one of them.
#:
#: ## WHY THE FOUR SERVICE TABS ARE IN THIS TABLE (2026-08-29)
#:
#: `domain`, `newsletter`, `storage` and `payment` used to live in a second map,
#: `SERVICE_TABS`, appended by a second loop AFTER this table had been filtered by the
#: instance's toggles. That second loop consulted the account and never the toggles, and
#: it cost two things:
#:
#:   1. A BUG. A feature skipped here for being OFF was not recorded as placed, so the
#:      service loop re-added it. `email` was in both tables, so `features={"email":
#:      False}` on an account holding `user_email` still rendered an Email tab —
#:      "OFF IS ABSENT" was false for the one id that appeared twice. The reason review
#:      missed it: the only toggle test used `design`, whose service (`site_hosting`) is
#:      deliberately not a service tab, so the one combination that could break was the
#:      one combination never exercised.
#:   2. A SECOND, QUIETER GAP in the same promise. The four service tabs could not be
#:      switched off at all — "features are configuration" held for six tabs and not for
#:      the other four, with nothing in the code saying which kind a tab was.
#:
#: So there is ONE table and one loop. Every tab PIM can draw is configurable, defaults
#: on, and a service-derived tab still appears only when the service is held — the toggle
#: narrows what a client is shown, it never grants them a surface they do not pay for.
#:
#: `base_service` and `site_hosting` name no tab, and that is deliberate rather than
#: missing: `base_service` IS the account, whose surface is Home, and `site_hosting`
#: already has THREE surfaces — Analytics, Authoring, and the Site tab that took Pages and
#: Images on 2026-08-29 — so a fourth door saying "your site" would just be a fourth door
#: to the same three.
#:
#: `email` names no service either, though `user_email` and `operational_email` are sold.
#: It is a port-backed tab like Analytics: PIM declares `email_provider`, and the pane
#: states the seam. Giving it a `held` set would ALSO have fixed the resurrection bug, by
#: hiding the tab from every client who buys no mailbox — which is a change to what eight
#: live instances show, not a bug fix, so it is left as a question for the operator rather
#: than smuggled in with one.
FEATURES: tuple[dict[str, Any], ...] = (
    # ORDER (2026-09-16): what a client DOES, then what they CHECK, then what they
    # MANAGE. Analytics sat second because it was built second — a developer's
    # order, not a client's. A client opens PIM to write or change their site, then
    # to see how it went, then to manage the connections behind it. The ids are
    # PERSISTED and untouched; only the strip's order moves.
    #
    # FOUR HEADS (2026-12-06). The owner: "Design, Files, and Analytics are all tabs
    # under Website, then the order will be; Home, Website, Email, Payment. These should
    # all fit on one line without the 'more' drop down." So a row may name a `group`
    # (`GROUPS`, below) and the strip draws one head per group, in the order of the
    # group's first row here. Authoring and Domain are the site's too, so they join
    # Website; Donations is money taken through the site, so it joins Payment. A group
    # is presentation only: the ids, the switches keyed by them, the tab param and
    # every deep link still name the member, never the group.
{"id": "home", "label": "Home", "requires": "", "held": (), "default_on": True,
     "why": "what this account holds and what its records occupy"},
    # WEBSITE OPENS ON ANALYTICS (2026-12-07). The owner: "Have the website tab open up
    # on Analytics first." A group opens on its first drawn member, so Analytics leads
    # the Website row. A client without a site has no Analytics; Website then opens on
    # the next member it does draw.
{"id": "analytics", "group": "website", "label": "Analytics", "requires": "site_hosting", "held": (),
     "default_on": True, "why": "visits to this instance's own site"},
    # LABELLED "Design", ID STAYS `site`. The operator, 2026-09-07: *"The site tab
    # existing instead of the 'design' tab."* They are right about the word — every
    # instruction they have written for this surface calls it the design tab, including
    # TASK-2026-09-01-010, which was written on 2026-09-01, AFTER `design` was relabelled
    # "Authoring" (9b2b83ea) and this tab split off Pages/Images (d6d59d12). The rename
    # happened to the vocabulary and never to the operator.
    #
    # The ID CANNOT FOLLOW THE LABEL, for two reasons and both are load-bearing:
    #   1. `design` is already taken, by the Authoring tab, whose id is likewise the name
    #      it used to wear.
    #   2. Ids are PERSISTED, not presentational: `features_for_instance` reads
    #      `installed_packages.pim.installs[*].features` out of each instance's own
    #      config.json, keyed by these ids. Renaming one silently un-configures every
    #      instance that had switched it off — the switch reads as "absent", and absent
    #      means default_on. A relabel is free; a re-key is a migration.
    # So id and label deliberately disagree here, and this comment is the reason they do.
{"id": "site", "group": "website", "label": "Design", "requires": "site_hosting", "held": (),
     "default_on": True,
     "why": "the pages this site serves and the images it draws from"},
{"id": "design", "group": "website", "label": "Authoring", "requires": "site_hosting", "held": (),
     "default_on": True, "why": "the writing this client publishes to their site"},
{"id": "resources", "group": "website", "label": "Files", "requires": "", "held": (),
     "default_on": True,
     "why": "the images, documents and profiles kept alongside the site"},
{"id": "domain", "group": "website", "label": "Domain", "requires": "", "held": ("domain_kept",),
     "default_on": True,
     "why": "the domain this instance keeps and what is standing at it"},
{"id": "email", "label": "Email", "requires": "email_provider", "held": (),
     "default_on": True,
     "why": "this instance's own addresses and where each forwards"},
    # `held` was `("payment_processing",)` until 2026-09-02, and that became a
    # chicken-and-egg the day this tab stopped being a pointer at the Grantor card and
    # became the place a client CONNECTS their PayPal: the tab appeared only for clients
    # already holding the paid service, and holding it starts with connecting an account
    # on the tab they could not see. Measured on BPW — eight tabs rendered, `payment` not
    # among them. Off is still expressible per instance, through `features`, which is
    # where a decision about one client belongs; a service they have not bought yet is
    # not that decision.
{"id": "payment", "group": "payments", "label": "Payment", "requires": "", "held": (),
     "default_on": True, "why": "what this site has taken, and the PayPal it takes it with"},    # GIFTS GIVEN THROUGH THE SITE (2026-10-31). `requires` is empty and `held` is ()
    # on purpose: a gift needs no paid service and no bound seam -- it needs the BOOK,
    # and the pane reports `configured: False` with its reason when the instance keeps
    # none, which is what omits the tab. Gated on the book EXISTING and never on the
    # book having rows: a surface gated on the state it exists to show is a surface
    # nobody reaches, which is the fault the Payment tab carried for five weeks.
{"id": "donations", "group": "payments", "label": "Donations", "requires": "", "held": (),
     "default_on": True, "why": "gifts given to this instance through its own site"},
    # NEWSLETTER AND STORAGE ARE INCLUDED, so neither is gated on a subscription any more
    # (2026-09-01 repricing). Both were `held`-gated, and `storage_gb` had ZERO
    # subscriptions across all seven clients — so the Storage tab has never rendered for
    # anybody. A tab gated on a line nobody buys is a tab that does not exist; now that
    # storage is part of the plan rather than an add-on, what it shows is usage against
    # the included amount, which every account has.
    # `newsletter` RETIRED as a PIM tab on 2026-09-14. Its two jobs — "what has gone out"
    # and "send one" — are now the Authoring tab's Newsletter view, where they sit beside
    # the writing they are about and against a list of what has already been sent. Two
    # surfaces for one act is how the two drift, and this one could only ever list.
    #
    # The ID IS NOT REUSED. `features_for_instance` keys a client's switches by these ids,
    # so handing `newsletter` to a different tab would silently turn the new one off for
    # anybody who had turned the old one off. An unknown id is ignored, which is exactly
    # the right behaviour for a retired one.
    # `contacts` RETIRED as a PIM tab on 2026-09-15, one day after it arrived here. The
    # operator: *"Contacts should be an added sub tab on the authoring tab of the PIM
    # application."* Its job — who filled in the form, who left — belongs beside the
    # writing that is addressed to those people, so it is now the Authoring tab's fourth
    # view (`pim_design.TABS`). The subscriber count on the send form and the table that
    # count comes from are on one screen instead of two tabs apart.
    #
    # THE ID IS NOT REUSED, the same rule that retired `newsletter`. `features_for_instance`
    # keys a client's switches by these ids, so handing `contacts` to a different tab would
    # silently turn the new one off for anybody who had turned the old one off. An unknown
    # id is ignored, which is exactly the right behaviour for a retired one.
    # `storage` RETIRED as a PIM tab on 2026-10-26. The operator: *"The home page should
    # host a graphic of the storage used (similar to the nature of the analytics page) and
    # this can be kept on the landing tab, no need for a separate tab. In fact the storage
    # can be kept under the same section that shows their instance's account information
    # like the plan and charges and services."* What the tab drew — what the site and the
    # records use, against what the plan includes — is Home's storage meter
    # (`_storage_meter`), after Services in the account section, and the three storage
    # tiles in the glance open nothing, because there is nothing left to open.
    #
    # THE ID IS NOT REUSED, the rule `newsletter` and `contacts` set. `features_for_instance`
    # and the `pim_features` document key a client's switches by these ids, so handing
    # `storage` to a different tab would silently turn the new one off for anybody who had
    # turned the old one off. An unknown id is ignored, so a stored `storage: 0` is inert,
    # and `pim_features.validate` refuses it by name on the next save.

)

#: THE HEADS THAT HOLD MORE THAN ONE TAB (2026-12-06; see the note at the top of
#: `FEATURES`). The label is the head's word in the strip. A group whose drawn members come
#: to one is drawn as that member under the group's word; two or more draw the members in a
#: row under the strip. The ids are the browser's only and are never stored: nothing keys a
#: switch, a URL or a stored row by them, and they may not be a tab's id
#: (`test_pim_tabs_are_four_heads`).
GROUPS: tuple[dict[str, str], ...] = (
    {"id": "website", "label": "Website"},
    {"id": "payments", "label": "Payment"},
)


#: The features an instance may switch off. Derived, so adding a tab above adds it here —
#: and `set_pim_features.py` refuses any id that is not in it, so the writer cannot drift
#: from the table it writes for.
FEATURE_IDS: frozenset[str] = frozenset(f["id"] for f in FEATURES)


def _enabled_features(context: dict[str, Any], private_dir: Any) -> dict[str, bool]:
    """``feature id -> on`` for this render: the HOST's answer when it gave one.

    Since TASK-2026-10-16-002 the answer is the instance's `pim/pim_features` datum
    document, which only the host can read (`host_context["pim_features"]["enabled"]`);
    with no document the host answers exactly what :func:`features_for_instance` does. A
    caller that hands no such fact (the export, a direct caller) reads config.json as
    before. An id the host leaves out keeps its default.
    """
    facts = context.get("pim_features") if isinstance(context, dict) else None
    given = facts.get("enabled") if isinstance(facts, dict) else None
    if not isinstance(given, dict):
        return features_for_instance(private_dir, _as_text((context or {}).get("msn_id")))
    out = {f["id"]: bool(f["default_on"]) for f in FEATURES}
    for key, value in given.items():
        if key in out:
            out[key] = bool(value)
    return out


def features_for_instance(private_dir: Any, msn_id: str) -> dict[str, bool]:
    """``feature id -> on``, for one instance. Absent configuration means every tab.

    Read from this app's OWN install record for this instance
    (`installed_packages.pim.installs[*].features`), which is the grain the setting
    belongs at: a feature is on for a client, not for a build.

    Every unknown id is ignored and every unlisted feature keeps its default, so a
    configuration written against an older build cannot turn off a tab that did not exist
    then, nor silently hide one added since.

    RETIRING (TASK-2026-10-16-002). This is now TODAY'S answer, not the answer: the host
    reads the instance's `pim/pim_features` document first and falls back to this only
    where none exists (`fnd_app/instances/_shared/runtime/pim_features.py`).
    `migrate_pim_features_to_datum.py --apply` copies this answer into every instance's
    document. The config key is retired — removed, with this reader's config half — once
    that migration is verified on the live store (`--verify` reports every instance as
    `document`); until then it stays, because it is the fallback.
    """
    defaults = {f["id"]: bool(f["default_on"]) for f in FEATURES}
    if private_dir is None or not _as_text(msn_id):
        return defaults
    try:
        import json as _json
        from pathlib import Path as _Path

        raw = _json.loads((_Path(private_dir) / "config.json").read_text(encoding="utf-8"))
        installs = ((raw.get("installed_packages") or {}).get("pim") or {}).get("installs")
        for entry in installs or []:
            if not isinstance(entry, dict):
                continue
            if _as_text(entry.get("msn_id")) != _as_text(msn_id):
                continue
            configured = entry.get("features")
            if isinstance(configured, dict):
                for key, value in configured.items():
                    if key in defaults:
                        defaults[key] = bool(value)
            break
    except (OSError, ValueError, TypeError):
        # An unreadable config must not silently strip a client's tabs. Defaults stand.
        return {f["id"]: bool(f["default_on"]) for f in FEATURES}
    return defaults


def plan_of(context: dict[str, Any]) -> dict[str, Any]:
    """``{plan, balance, trial, instrument}`` from the host's ``account`` fact.

    The four things a client asks about their own account after "what do I hold":
    which plan, what do I owe, when does the trial end, what card is on file. All four
    ride on the one fact the host already hands over, so Home cannot say something
    about a client that the Grantor card says differently.
    """
    account = context.get("account")
    if not isinstance(account, dict):
        return {"plan": {}, "balance": "", "trial": {}, "instrument": {}}
    return {
        "plan": account.get("plan") if isinstance(account.get("plan"), dict) else {},
        "balance": _as_text(account.get("balance")),
        "trial": account.get("trial") if isinstance(account.get("trial"), dict) else {},
        "instrument": (account.get("instrument")
                       if isinstance(account.get("instrument"), dict) else {}),
        # The tier and the upgrade line are two more facts off the same account; the
        # four-key shape above is what every older caller reads and it is unchanged.
        "tier": _as_text(account.get("tier")),
        "upgrade": account.get("upgrade") if isinstance(account.get("upgrade"), dict) else {},
    }


def account_of(context: dict[str, Any]) -> tuple[list[dict[str, str]], str, str]:
    """``(services, monthly total, why not)`` from the host's ``account`` fact.

    The refusal is CARRIED. "You hold no services" and "this instance is not paired to a
    grantee account" are opposite situations, and an empty table states the first.
    """
    account = context.get("account")
    if not isinstance(account, dict):
        return [], "", "this portal did not tell this render what the account holds"
    lines = [line for line in (account.get("services") or []) if isinstance(line, dict)]
    return lines, _as_text(account.get("total")), _as_text(account.get("why_not"))


_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun",
           "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def _month_label(period: object, *, long: bool = False) -> str:
    """`2026-07` as a person says it. A chart axis reading "7/26" makes the reader do
    arithmetic to find last month."""
    token = _as_text(period)
    if len(token) < 7 or "-" not in token:
        return token
    year, _, month = token.partition("-")
    try:
        name = _MONTHS[int(month) - 1]
    except (ValueError, IndexError):
        return token
    return f"{name} {year}" if long else name


def _window_label(live: dict[str, Any]) -> str:
    """The span the rollup ACTUALLY covered, said as dates, read off the rollup.

    "How people arrived" carried the fixed string "last 90 days", which was true only
    because nothing in the tab could change the window — a label restating a constant is
    a claim the code does not own, and it would have gone on reading "last 90 days" the
    day the host asked for a different span.

    `build_analytics_summary` writes `period.start`/`period.end` from the dates it summed,
    so that block is the one reader of what was covered. Returns "" when the rollup names
    no period, because saying nothing is the only honest thing left to say then.
    """
    period = live.get("period") if isinstance(live.get("period"), dict) else {}
    start, end = _as_text(period.get("start")), _as_text(period.get("end"))
    if not (start and end):
        return ""
    try:
        first, last = date.fromisoformat(start), date.fromisoformat(end)
    except ValueError:
        # A period the builder wrote in some other shape. Shown AS ITSELF rather than
        # dropped: a reader can still check it against the figures.
        return f"{start} to {end}"
    # The year is said once when both ends share it: "1 Jun to 29 Aug 2026" is the same
    # fact as repeating 2026, with one less thing to read.
    head = (f"{first.day} {_MONTHS[first.month - 1]}" if first.year == last.year
            else f"{first.day} {_MONTHS[first.month - 1]} {first.year}")
    return f"{head} to {last.day} {_MONTHS[last.month - 1]} {last.year}"


def _seconds(ms: object) -> str:
    """Milliseconds as a person reads a duration. `5775` is not a length of time."""
    n = _int(ms)
    if not n:
        return "—"
    secs = round(n / 1000)
    return f"{secs}s" if secs < 60 else f"{secs // 60}m {secs % 60}s"


def _int(value: object) -> int:
    """A figure from a payload, as a number. Charts need arithmetic, tables needed text."""
    try:
        return int(str(value).strip() or 0)
    except (TypeError, ValueError):
        return 0


def _thousands(value: object) -> str:
    """A count as it is said: ``1,240``."""
    return f"{_int(value):,}"


def _count(n: object, noun: str, many: str = "") -> str:
    """``1 page``, ``2 pages``, ``1,240 pages``: a count with its noun as it is said (the
    owner's design handoff, 2026-12-06: "real plurals, thousands separators"; these read
    "page(s)" until then). ``many`` is the plural where it is not the noun and an s."""
    number = _int(n)
    return f"{number:,} {noun if number == 1 else (many or noun + 's')}"


#: A decimal figure standing alone in a sentence: not part of a version or a longer number.
_DECIMAL = re.compile(r"(?<![\d.])(\d+)\.(\d+)(?![\d.])")


def _figure(value: object) -> str:
    """A size as it is said: ``118.30 MB`` is ``118.3 MB`` and ``200.00 MB`` is ``200 MB``
    (the owner's design handoff, 2026-12-06, screen 04). Only zeros that END a decimal
    part go, so ``344.99 MB`` and ``10 GB`` are themselves, and so is what holds no
    decimal ("none", a dash). Every figure of a line is said so ("1.00 GB of records,
    5.00 GB of website files")."""
    def said(found: re.Match[str]) -> str:
        part = found.group(2).rstrip("0")
        return found.group(1) + (f".{part}" if part else "")

    return _DECIMAL.sub(said, _as_text(value))


def _setup_ask(row: dict[str, Any], route: str) -> dict[str, Any]:
    """The form a "Set up" button opens under its row: one button that files the ask for
    the tab ``row`` names, through the host's ``route``. Nothing to type: who asks is the
    sign-in, and what is asked for is the row."""
    return {
        "schema": _SCHEMA, "container": "record_form",
        "title": f"Set up {row['tab']}",
        "fields": [],
        "submit_label": "Ask your operator",
        # The consequence, under the verb: a form with nothing to type is drawn as its
        # button alone, so this is the one sentence it carries.
        "submit_note": "to set it up with you",
        "submit_action": {"route": route, "fixed": {"tab": row["id"]},
                          "success_label": "Asked", "primary": True},
    }


def _asked_on(context: Any, tab: str) -> str:
    """"Asked 8 Dec" for a tab the host says was already asked for, or nothing. The host
    answers ``asked_for`` with ``{tab id: the day it was first asked}``: the ask is a
    record of the host's, and a pane that only drew the button would read, the moment after
    it was pressed, exactly as it did before."""
    held = (context or {}).get("asked_for") if isinstance(context, dict) else None
    when = _as_text(held.get(tab))[:10] if isinstance(held, dict) else ""
    if not when:
        return ""
    try:
        import datetime as _dt
        return "Asked " + _dt.date.fromisoformat(when).strftime("%-d %b")
    except ValueError:
        return "Asked"


def _sentence(value: object) -> str:
    """A reason as a line of its own: a capital to start it and a stop to end it. The
    reasons are written to follow a name in a table cell ("not connected yet — your
    operator hasn't turned this on"); under a name, on a line, they are sentences."""
    text = _as_text(value).strip()
    if not text:
        return ""
    return text[0].upper() + text[1:] + ("" if text[-1] in ".!?" else ".")


def _share_used(used: int, included: int) -> str:
    """The share of an allowance in use, in words: ``59% used``. From the two byte
    figures, never from a string somebody else rounded. Something kept that rounds to
    nothing is "under 1% used" and not "0% used", which would say nothing is kept. No
    allowance, no share."""
    if included <= 0:
        return ""
    if used <= 0:
        return "0% used"
    share = used / included * 100
    return "under 1% used" if share < 1 else f"{round(share)}% used"


#: The months in full, for a line that names one alone ("35 visitors in December").
_MONTH_NAMES = ("January", "February", "March", "April", "May", "June", "July", "August",
                "September", "October", "November", "December")


def _month_name(period: object) -> str:
    """`2026-12` as ``December``: the month a tile is about, said the way it is said aloud.
    The year is left to the tab the tile opens, which has every month beside its year."""
    token = _as_text(period)
    year, _, month = token.partition("-")
    try:
        return _MONTH_NAMES[int(month[:2]) - 1] if year and int(month[:2]) >= 1 else token
    except (ValueError, IndexError):
        return token


_NUMBER_WORDS = ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
                 "ten", "eleven", "twelve")


def _stage_badge(stage: object, code: object) -> dict[str, str]:
    """A mailbox's stage as one badge: "Verified" in the accent; anything still to do as the
    qualifier, in the words up to its first dash ("Setup email sent — awaiting the user"
    is "Setup email sent"), and a bare code said as words ("not_started", "Not started")."""
    if _as_text(code) == "verified":
        return {"label": "Verified"}
    word = _as_text(stage).split(" — ")[0].strip() or "not_started"
    if word == word.lower():
        word = word.replace("_", " ").capitalize()
    return {"label": word, "tone": "neutral"}


def _addresses_lede(n: int, done: int, inbox: str) -> str:
    """What every address shares, said once: where they forward and whether they can send.

    "All four forward to owner@inbox.test and can send as themselves." A table said the
    one inbox and the one stage on every row. Where the inboxes differ the sentence says
    so and each row names its own; where sending is not set up for all it gives the count.
    """
    one = n == 1
    if inbox:
        who = "It forwards" if one else "Both forward" if n == 2 else f"All {_number_word(n)} forward"
        said = f"{who} to {inbox}"
    else:
        said = "" if one else "Each forwards to the inbox named under it"
    if done == n:
        can = "can send as itself" if one else "can send as themselves"
        return f"{said} and {can}." if said else f"It {can}." if one else f"All {can}."
    rest = ("Sending as it is not set up yet." if one
            else "Sending as the address is not set up for any yet." if not done
            else f"Sending as the address is set up for {done:,} of {n:,}.")
    return f"{said}. {rest}" if said else rest


def _number_word(n: int) -> str:
    """"All four forward to…": a small count in a sentence is a word; a large one a figure."""
    return _NUMBER_WORDS[n] if 0 <= n < len(_NUMBER_WORDS) else f"{n:,}"


def _month_to_date(period: object, through: object) -> bool:
    """Whether the month ``period`` (``2026-12``) is still running on the day the figures
    were read (``through``, the rollup's own last day).

    FOUR DAYS OF DECEMBER ARE NOT DECEMBER. The strip said "down 502 on Nov 2026" on the
    fourth of the month, and a proprietor read a collapse (the owner's design review,
    2026-12-05: "Compare like with like, or label it month to date"). The day is the
    rollup's, read off what the host summed, so nothing here asks a clock; with no rollup
    there is no day and no claim.
    """
    try:
        day = date.fromisoformat(_as_text(through))
    except ValueError:
        return False
    return (_as_text(period) == day.isoformat()[:7]
            and day.day < calendar.monthrange(day.year, day.month)[1])


def _months_span(first: object, last: object) -> str:
    """"Mar to Dec 2026"; "Nov 2025 to Feb 2026" across a year's end; one month alone."""
    a, b = _as_text(first), _as_text(last)
    if not (a and b):
        return ""
    if a == b:
        return _month_label(b, long=True)
    same_year = a.partition("-")[0] == b.partition("-")[0]
    return f"{_month_label(a, long=not same_year)} to {_month_label(b, long=True)}"


#: How many months the strip draws: a year, which a phone's width holds a column each for.
#: Every month is in the Months view beside it.
STRIP_MONTHS = 12


def _day_label(value: object) -> str:
    """``2026-11-02`` as ``2 Nov``; anything else as itself."""
    text = _as_text(value)
    try:
        day = date.fromisoformat(text)
    except ValueError:
        return text
    return f"{day.day} {_MONTHS[day.month - 1]}"


def _page_of(address: object, domains: object = None) -> str:
    """A page's address as its path, with the host kept only when the figures cover more
    than one site (a path alone would then name two pages)."""
    from urllib.parse import urlsplit

    text = _as_text(address)
    parts = urlsplit(text)
    if not parts.netloc:
        return text or "/"
    path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
    several = isinstance(domains, (list, tuple)) and len(domains) > 1
    return f"{parts.netloc}{path}" if several else path


def _pretty(value: object) -> str:
    """A machine key as a person would say it: `human_vs_bot` keys, origin names."""
    token = _as_text(value).replace("_", " ").strip()
    return {"human": "People", "bot": "Machines",
            "direct": "Typed or bookmarked", "search": "Search",
            "social": "Social", "referral": "Another site",
            "internal": "Your own pages"}.get(_as_text(value), token.capitalize() or "—")


class PimOverview:
    """PIM's home: what the sandbox holds, and whether the seam that fills it is live."""

    tool_id = "pim_overview"
    label = "Client Portal"
    summary = (
        "This instance's own record of its provider-service relationship: what the Client Portal "
        "sandbox keeps, and whether the FND seam that feeds it is bound and permitted."
    )
    route = WORKBENCH_UI_TOOL_ROUTE
    #: Launched by ADDRESS as a hub, not offered for a document in focus.
    applies_to_archetype: tuple[str, ...] = ()
    applies_to_source_kind: tuple[str, ...] = ()
    container = "tabbed"
    wants_surface_query = True
    #: `private_dir` and the port the Design tab is a view of — see build_panel_payload.
    wants_host_context = True
    #: The one registered tool this hub composes: the Authoring/Design tabs are
    #: `pim_design`'s payload. Every other tab in `_TABS` is a pane this module builds
    #: itself, and a hub does not compose itself. Typed rather than derived because
    #: `_TABS` is a table of tab DECLARATIONS gated by what the sandbox holds, not of
    #: tool factories — `test_tool_registry_shape` proves the entry by finding the class
    #: instantiated here.
    composes: tuple[str, ...] = ("pim_design",)
    #: NO WRITES, AND THE GIFT BOOK DOES NOT CHANGE THAT (2026-10-31). PIM declares the
    #: `donations` book because the client's website is PIM's door, but this hub only
    #: READS it: a gift is recorded where the money is taken, and a form here that could
    #: type one would be a second way for the same fact to arrive.
    #:
    #: A `DeclaredWrite(donation, add_donation)` was written here first and removed by
    #: the architecture suite, correctly: `pim_overview` is in `DERIVES`, and a writer is
    #: never listed as a derivation — "a writer is accounted for by its declared writes,
    #: and listing it here would hide the day those writes disappeared". The declaration
    #: was decoration, since nothing in this tool performs it.
    #:
    #: WHEN A GIFT CAN BE RECORDED FROM THIS SURFACE, that is the day this changes — and
    #: the change is not a line here: an act's action must be declared by the SAME tool
    #: that offers it, so either this hub leaves `DERIVES` or the act belongs to a tool
    #: of its own. Deciding that before there is a button would be deciding it blind.

    # ---- the panes -------------------------------------------------------------
    #
    # Every pane answers ONE question and says why when it cannot. The pattern the
    # whole app follows: a table that renders empty cannot be told from a seam that is
    # not connected, and those want opposite actions from opposite people.

    def _plan_pane(self, context: dict[str, Any]) -> dict[str, Any]:
        """Plan: what you are on, said in a sentence, and each fact that rides on it.

        THE PANE A BASE ACCOUNT NEVER HAD. Measured 2026-09-16: a client holding only
        `base_service` — no site, no mailbox, the exact account self-serve onboarding
        produces — was shown Home, Resources, Storage and Payment, and the Payment tab is
        about THEIR merchant account. Nowhere on their own app could they see what they
        pay FND, whether their trial was running, or which card would be charged.

        A SENTENCE, NOT A TABLE (2026-12-06, the owner's design handoff, screen 04). It
        was a two-column table headed "item | detail" under "Your plan", with a notice
        over it and, on a free account, an upgrade form under it: three panes to say
        "Free plan: 200 MB of records, no card needed." It is `fact_rows` now: that
        sentence, and one row for each further fact an account has (the trial, the card
        on file, the balance). What a free account may DO about its plan is one button on
        the sentence's own row, "See plans", which opens the plans and the request under
        it (`_plans_pane`).

        Every fact and act the table carried is still here. The card row carries the
        recogniser and the state's sentence, never anything a charge could be made with —
        the vault reference is not in this store and does not reach this render.
        """
        _lines, _total, why_not = account_of(context)
        facts = plan_of(context)
        plan, balance, trial, instrument = (
            facts["plan"], facts["balance"], facts["trial"], facts["instrument"])
        free = facts.get("tier") == "free"
        upgrade = facts.get("upgrade") or {}
        # AN UPGRADE IS OFFERED WHERE IT CAN BE ASKED FOR. The host names the door; a render
        # it names none for (the operator's, or a phone app that may not sell outside its
        # store) says what the account is and does not pitch the next one.
        routes = context.get("routes") if isinstance(context.get("routes"), dict) else {}
        can_ask = bool(_as_text(routes.get("account_upgrade")))
        rows: list[dict[str, Any]] = []
        revealed = False
        card = self._card_row(instrument, routes, free=free)
        on_file = bool(_as_text(instrument.get("recogniser")))
        # A FREE PLAN NEEDS NO CARD, and its sentence says so. "No card has been recorded
        # for this account" under it, with "Add a card" beside, read as a demand (seen
        # 2026-12-06 in the published demo). A card is asked for when a free account
        # upgrades, so its card-less row stands with the plans that button opens, where
        # there are plans to open, and nowhere else. A card that IS on file is a fact
        # about the account and stays a row on any plan.
        card_with_plans = (card if free and not on_file and card and card.get("action")
                           and upgrade and can_ask else None)
        if free:
            # THE FREE ACCOUNT (operator, 2026-10-09): an instance with the free allowance
            # and no card. What it includes is said here; what the next plan is, and what
            # it costs, is behind the button, priced from the offering — a number this
            # pane did not type.
            included = _figure(plan.get("included"))
            row: dict[str, Any] = {
                "text": (f"Free plan: {included} of records, no card needed."
                         if included else "Free plan: no card needed.")}
            if upgrade and can_ask:
                row["action"] = {"label": "See plans", "reveals": self._plans_pane(
                    context, card=card_with_plans)}
                revealed = True
            rows.append(row)
        elif plan:
            monthly = _as_text(plan.get("monthly"))
            rows.append({"text": (f"Base account: {monthly} a month." if monthly
                                  else "Base account.")})
        elif not why_not:
            rows.append({"text": "No plan is recorded against this account yet."})
        if trial:
            ends = _pretty_date(trial.get("ends"))
            left = trial.get("days_left")
            if trial.get("active"):
                rows.append({
                    "text": f"Trial: free until {ends}, {_count(left, 'day')} left.",
                    # What follows the trial is said where the host said what it is
                    # charged to. A render handed no card is told only what is true of
                    # the trial.
                    "detail": ("Nothing is charged while a trial is running."
                               + (" After it ends, each month is charged to the card on "
                                  "file." if instrument else ""))})
            else:
                rows.append({"text": f"Trial: ended {ends}."})
        if card and (on_file or not free):
            rows.append(card)
        if balance:
            rows.append({"text": f"Balance: {balance}."})
        return {
            "schema": _SCHEMA,
            "container": "fact_rows",
            "title": "Plan",
            "rows": rows,
            "empty_text": why_not or "Nothing is recorded against this account yet.",
            # WHERE SERVICES AND PAYMENT ARE CHANGED: the operator's sentence (2026-10-26),
            # which closed the storage meter until the drawing took the paragraph off it.
            # Under the plans where a free account opens them; under the plan otherwise.
            "note": "" if revealed else _home_note(context),
        }

    @staticmethod
    def _card_row(instrument: dict[str, Any], routes: dict[str, Any], *,
                  free: bool) -> dict[str, Any] | None:
        """The card on file as one row of facts, or ``None`` when the host handed none.

        The card by what a person recognises it by, with its state's sentence under it;
        with no card, the state's sentence is the whole row. It carries the recogniser
        and the sentence, never anything a charge could be made with — the vault
        reference is not in this store and does not reach this render.
        """
        if not instrument:
            return None
        sentence = _as_text(instrument.get("sentence"))
        recogniser = _as_text(instrument.get("recogniser"))
        card: dict[str, Any] = ({"text": f"Card on file: {recogniser}.", "detail": sentence}
                                if recogniser else {"text": _sentence(sentence)})
        # AND WHERE TO PUT ONE (2026-10-22). This row said "no card has been recorded
        # for this account" to seven clients who had no way to record one: the only
        # door that took a card was bound to a signup reservation and none of them
        # had one. There is a page now, and a row that reports a lack without naming
        # the remedy is half an answer.
        #
        # THE ADDRESS IS THE HOST'S, as every door on this pane is: a published
        # package that typed a path would be right on exactly one deployment, and
        # the two kinds of base account do not even share a spelling of this one.
        card_page = _as_text(routes.get("account_card"))
        if card_page and not recogniser:
            # THE ROW'S ONE ACT (2026-12-06). It was a second row, "add a card", whose
            # cell was a link in a sentence (2026-10-26: the address had been prose
            # the reader retyped). The lack and its remedy are one row now.
            card["detail"] = ("A base account is charged to the card on file each month."
                              if free else "Your hosting is charged to the card each month.")
            card["action"] = {"label": "Add a card", "href": card_page}
        return card

    def _plans_pane(self, context: dict[str, Any], *,
                    card: dict[str, Any] | None = None) -> dict[str, Any]:
        """What "See plans" opens on a free account: the two plans, then the request.

        Only built where the host names the upgrade door (`_plan_pane`), so a render that
        may not sell (the operator's shell, the phone app) is never handed a pitch. The
        base plan's line is priced from the offering, a number this pane did not type.
        """
        facts = plan_of(context)
        plan, upgrade = facts["plan"], facts.get("upgrade") or {}
        included = _figure(plan.get("included"))
        price = " ".join(p for p in (_as_text(upgrade.get("price")),
                                     _as_text(upgrade.get("unit"))) if p)
        more = _figure(upgrade.get("included"))
        return {
            "schema": _SCHEMA,
            "container": "composite",
            "direction": "column",
            "panes": [
                {"panel_payload": {
                    "schema": _SCHEMA,
                    "container": "record_table",
                    "title": "Plans",
                    "columns": ["plan", "price", "includes"],
                    "rows": [
                        {"plan": "Free (yours)", "price": "no charge",
                         "includes": (f"{included} of records" if included
                                      else "the free allowance of records")},
                        {"plan": "Base", "price": price or "—",
                         "includes": ", ".join(part for part in (
                             more, "a website", "mail and the other services") if part)},
                    ],
                    "row_count": 2,
                    "notice": ("Nothing is charged on a free account. Upgrade when you want "
                               "more storage or a website; the request goes to FND and "
                               "your plan changes when a card is on file."),
                    "note": _home_note(context),
                }},
                # The card a base account is charged to, beside the request that asks for
                # one: where a free account without a card is told of it.
                *([{"panel_payload": {"schema": _SCHEMA, "container": "fact_rows",
                                      "title": "Card", "rows": [card]}}] if card else []),
                {"panel_payload": self._upgrade_pane(context)},
            ],
        }

    def _upgrade_pane(self, context: dict[str, Any]) -> dict[str, Any]:
        """The one action a free account has on Home: ask for the base account.

        A form with no fields, because there is nothing to type — the account is known
        from the sign-in, and the price is the offering's. It FILES a request; the operator
        applies it (the books are the operator's), and the sentence says so.
        """
        upgrade = plan_of(context).get("upgrade") or {}
        price = " ".join(p for p in (_as_text(upgrade.get("price")),
                                     _as_text(upgrade.get("unit"))) if p)
        # THE ROUTE IS THE HOST'S TO NAME. A published app posting to one deployment's
        # prefix works on exactly one deployment (the boundary ratchet's own words), so the
        # host hands the door in through `host_context["routes"]` — `instance_account`'s
        # precedent — and this pane types no prefix of its own.
        routes = context.get("routes") if isinstance(context.get("routes"), dict) else {}
        return {
            "schema": _SCHEMA,
            "container": "record_form",
            "title": "Upgrade to a base account",
            "count_label": price,
            "fields": [],
            "submit_label": "Request the upgrade",
            # THE consequential act on Home: it files a request that ends in a card being
            # charged. So it is the pane's one PRIMARY button — the shared icon button,
            # filled — and no longer a full-width banner (TASK-2026-10-16-002).
            "submit_note": f"to a base account, {price}" if price else "",
            "submit_action": {
                "route": _as_text(routes.get("account_upgrade")),
                "success_label": "Requested", "icon": "up", "primary": True,
            },
            "notice": ("We confirm the upgrade by email and ask for a card; your plan "
                       "changes when the first month is recorded. Nothing is charged "
                       "before that."),
        }

    def _services_pane(self, context: dict[str, Any]) -> dict[str, Any]:
        lines, total, why_not = account_of(context)
        # A FIGURE IS SHOWN WHERE THE HOST HANDED ONE. A host may hand the services without
        # what they cost (a render that may not show prices); the column and the total then
        # go together, instead of a column of blanks under "monthly" and "· /month".
        priced = any(_as_text(line.get("monthly")) for line in lines)
        count = _count(len(lines), "service") if lines else ""
        return {
            "schema": _SCHEMA,
            "container": "record_table",
            "title": "Services",
            "count_label": f"{count} · {total}/month" if count and total else count,
            "columns": ["service", "quantity", "monthly"] if priced else ["service", "quantity"],
            "rows": lines,
            "row_count": len(lines),
            "empty_text": why_not or "No services are recorded against this account.",
        }

    def _storage_meter(self, context: dict[str, Any]) -> dict[str, Any]:
        """What this instance uses, against what the plan includes — as a meter, on Home.

        A Storage TAB drew this as a four-row table until 2026-10-26, and Home said it
        once more as tiles that opened the tab. The operator: *"The home page should host
        a graphic of the storage used (similar to the nature of the analytics page) and
        this can be kept on the landing tab, no need for a separate tab. In fact the
        storage can be kept under the same section that shows their instance's account
        information like the plan and charges and services."* So the tab is retired
        (`FEATURES`) and this is the graphic: a `chart` in its `meter` mode — one row per
        half, website files and records, each a track whose fill is the share of what the
        plan includes. The document and sandbox counts stay in the glance; a count is not a
        share of anything.

        The figures are the host's (`storage_facts`): the human strings exactly as the
        tiles say them, and the BYTE figures — used and included — so the renderer draws
        the share from two numbers rather than parsing "4.6%". A half the host could not
        count (no store to sum, no site to walk) is a row with no figure, and a row with
        no figure is not drawn; with neither, the chart says the render was told nothing.

        AS DRAWN (2026-12-06, the owner's design handoff, screen 04). Figures are said
        the short way ("118.3 MB of 200 MB", `_figure`) and the share in words ("59%
        used", `_share_used`), from the byte figures and not from the host's "59.2%". The
        paragraph that closed the meter left it: the review called it internals ("a write
        being refused"), and where services and payment are changed is said with the plan
        (`_plan_pane`). The count of documents is a tile, and no longer the meter's tally:
        a count is not a share of anything.
        """
        used = context.get("storage")
        used = used if isinstance(used, dict) else {}
        free = _as_text(used.get("tier")) == "free"

        def row(label: str, half: str, *, unmetered: str = "") -> dict[str, Any] | None:
            amount = _as_text(used.get(f"{half}_used"))
            if not amount:
                return None
            spent, cap = _int(used.get(f"{half}_bytes")), _int(used.get(f"{half}_included_bytes"))
            out: dict[str, Any] = {
                "label": label,
                "used": _figure(amount),
                "included": _figure(used.get(f"{half}_included")) or "—",
                "pct": _share_used(spent, cap),
                "used_bytes": spent,
                "included_bytes": cap,
            }
            if not cap and unmetered:
                out["note"] = unmetered
            return out

        # RECORDS FIRST (2026-12-06, the drawing): the half every plan measures, then the
        # half a free plan does not include. A half with no ceiling is drawn as its figure
        # and one sentence, with no track (the renderer): "344.99 MB of none" over a full
        # bar read as a full disk.
        rows = [r for r in (
            row("Records", "datum"),
            row("Website files", "site", unmetered=FREE_SITE_NOTE if free else ""),
        ) if r]
        return {
            "schema": _SCHEMA,
            "container": "chart",
            "mode": "meter",
            "title": "Storage",
            "rows": rows,
            "empty_text": "This render was not told what the account uses.",
        }

    def _seam_pane(self, title: str, state: dict[str, str], *,
                   what: str, rows: list[dict[str, str]] | None = None,
                   columns: list[str] | None = None) -> dict[str, Any]:
        """A record table fed through a PORT, or the reason it holds nothing.

        One builder for every seam-fed tab, so Analytics and Email cannot come to
        describe an unconnected seam two different ways.

        The empty text reads ``state['next_step']`` — `seam_state`'s only field for this
        fact, worded for the one reader who opens this pane: the client. See
        `seam_state`'s docstring for why there is no separate operator wording to choose
        between here.
        """
        connected = state.get("permitted") == "yes"
        rows = rows or []
        return {
            "schema": _SCHEMA,
            "container": "record_table",
            "title": title,
            "count_label": _count(len(rows), "row") if connected else "not connected",
            "columns": columns or ["record"],
            "rows": rows,
            "row_count": len(rows),
            "empty_text": (
                f"Nothing yet — {what}." if connected
                else f"{what.capitalize()}. This is {state['next_step']}."
            ),
            "seam": state,
            # WHETHER THE TAB IS DRAWN AT ALL (2026-09-10): the hub omits a pane that
            # says it is not configured, and Home names it. The pane still decides —
            # one vocabulary — so a caller that reached the adapter overrides this.
            "configured": connected,
            "why_not": "" if connected else _as_text(state.get("next_step")),
        }

    def _analytics_pane(self, state: dict[str, str],
                        context: dict[str, Any] | None = None,
                        *, query: dict[str, Any] | None = None) -> dict[str, Any]:
        """A month of a small site's life, drawn.

        REBUILT 2026-08-29. This was three tables of figures — the tab answered "what were
        August's numbers" and nothing else, while the legacy dashboard it replaces drew
        five charts, top pages, top referrers and a per-visitor log. A client comparing the
        two saw the old one as the real dashboard and this as a stub, and they were right.

        THE MONTH STRIP LEADS, and that is the argument of this tab. A single 72 set large
        is the template answer and says nothing; 72 drawn beside July's 56 says the only
        thing a proprietor actually wants to know. It is also the period control, so the
        chart and the navigator are one object rather than a chart plus a dropdown.

        THE PERIOD IS RESOLVED HERE, once, and handed down. It was described as a control
        from the day it shipped and was not one: the strip carried no `param`, so the
        renderer drew the columns as buttons that called nothing, and `_visitor_log` asked
        for `""` — the latest month — however the reader clicked. A picture of a navigator.
        Resolving it in this one place is what keeps the strip's lit column, the flagged
        row in Months and the month the log reads from being three separate answers.

        Then, in order of how often the question is asked: where they came from, what they
        read, and who they were. The donuts the operator asked for are kept and DEMOTED to
        the last row — a part-to-whole with three slices reads fine as a ring, and five
        rings for ninety-five sessions is decoration.

        Everything below comes from `analytics_summary`, which is the same builder the
        legacy dashboard's own route calls, so the two cannot disagree about a month.

        IN SECTIONS since 2026-12-04 (the operator: "select user friendly information
        visual GUI sections"). A row of tiles now sits above the strip: the latest month's
        people and pages and, where the host keeps a search source, how often the site was
        shown and visited from search. Each tile says what it is up from, which is what
        the paragraph above asks of a number; the strip is still the first chart. The
        rollup's `search` block (how the site was found in a search engine) is drawn as
        its own section, between who came and what they read, and not at all on a host
        that keeps no such source.
        """
        facts = (context or {}).get("analytics")
        facts = facts if isinstance(facts, dict) else {}
        months = [m for m in (facts.get("months") or []) if isinstance(m, dict)]
        why_not = _as_text(facts.get("why_not"))

        reader = (context or {}).get("analytics_summary")
        live: dict[str, Any] = {}
        if callable(reader):
            try:
                got = reader(SUMMARY_WINDOW_DAYS)
                live = got if isinstance(got, dict) else {}
            except Exception:
                live = {}

        if not months and not live:
            pane = self._seam_pane(
                "Analytics", state,
                what=why_not or "visits to this instance's own site, month by month",
                columns=["period", "visitors", "sessions", "views", "bots"])
            # CONFIGURED is whether the site seam ANSWERS, not what the config says of
            # it: the two disagreed on 2026-08-29 and tabs went dark over a working port.
            port = (context or {}).get("port")
            if callable(port):
                try:
                    if port("site_hosting") is not None:
                        pane["configured"], pane["why_not"] = True, ""
                except Exception:
                    pass
            return pane

        # WHICH MONTH, resolved once. The months the strip draws are the months a reader
        # can click, so they are also the only periods a link may name: anything else is a
        # month that has gone, and falling back silently would show the latest under a
        # heading the reader did not ask for. Same shape as `_posts_pane`'s stale slug —
        # give them the nearest thing that exists AND say why.
        periods = sorted({_as_text(m.get("period")) for m in months
                          if _as_text(m.get("period"))})
        asked = _as_text((query or {}).get(ANALYTICS_PERIOD))
        selected = asked if asked in periods else (periods[-1] if periods else "")
        stale = ""
        if asked and asked not in periods:
            stale = f"No figures are kept for {_month_label(asked, long=True)}."
            if selected:
                stale += (" It may be older than this site's records, or its month has "
                          f"since been folded away. Showing "
                          f"{_month_label(selected, long=True)} instead.")

        campaigns = (context or {}).get("campaigns")
        campaigns = campaigns if isinstance(campaigns, dict) else {}
        campaign_rows = [c for c in (campaigns.get("campaigns") or [])
                         if isinstance(c, dict)]

        # IN SECTIONS (2026-12-04): the tab was nine boxes in the order they were built,
        # and a reader looking for one thing read all nine. First the handful of numbers
        # most asked for; then who came; then how the site was found in search (drawn only
        # when the host keeps a search source); then what was read, and by whom.
        #
        # EACH CHART'S OWN TITLE IS ITS SECTION'S HEADING (2026-12-06, the owner's design
        # handoff, screen 06). A group wore a second heading over the first chart's, and
        # "Visitors" over "People, month by month" or "What people read" over "What they
        # read" said one thing twice at one size. The order is the grouping; only the
        # search engine's figures keep a heading of their own, because they are a second
        # source and say whose they are.
        search = live.get("search") if isinstance(live.get("search"), dict) else {}
        through = _as_text((live.get("period") or {}).get("end")
                           if isinstance(live.get("period"), dict) else "")
        panes: list[dict[str, Any]] = []
        glance = self._glance_at_traffic(months, search, through=through)
        if glance:
            panes.append({"panel_payload": glance})
        panes += [
            {"panel_payload": self._month_strip(
                months, selected=selected, stale_note=stale, through=through)},
            {"panel_payload": self._arrivals_chart(live)},
        ]
        found = self._search_section(search)
        if found:
            panes.append({"label": self._search_heading(search), "panel_payload": found})
        panes.append({"panel_payload": self._reading_chart(live)})
        rings = self._audience_rings(live)
        if rings:
            panes.append({"panel_payload": rings})
        reading = self._interest_pane(live)
        if reading:
            panes.append({"panel_payload": reading})
        journeys = self._journeys_pane(live)
        if journeys:
            panes.append({"panel_payload": journeys})

        subtabs = [
            {"id": "overview", "label": "Overview", "tool_id": "pim_analytics_overview",
             "panel_payload": {"schema": _SCHEMA, "container": "composite",
                               "direction": "column", "panes": panes}},
            {"id": "months", "label": "Months", "tool_id": "pim_analytics_months",
             "panel_payload": self._months_table(months, selected=selected)},
            {"id": "visitors", "label": "Visitors", "tool_id": "pim_analytics_visitors",
             "panel_payload": self._visitor_log(context, period=selected,
                                                stale_note=stale)},
            {"id": "campaigns", "label": "Campaigns", "tool_id": "pim_analytics_campaigns",
             "panel_payload": self._campaigns_table(campaign_rows)},
        ]
        return {
            "schema": _SCHEMA, "container": "tabbed", "title": "Analytics",
            "configured": True, "why_not": "",
            "active_tab": (_as_text((query or {}).get(ANALYTICS_QUERY))
                           if _as_text((query or {}).get(ANALYTICS_QUERY))
                           in {"overview", "months", "visitors", "campaigns"}
                           else "overview"),
            "tab_query_param": ANALYTICS_QUERY,
            "tabs": subtabs,
        }

    def _month_strip(self, months: list[dict[str, Any]], *, selected: str = "",
                     stale_note: str = "", through: str = "") -> dict[str, Any]:
        """THE SIGNATURE. Every month this site has, as columns on one scale — and the
        control that picks one.

        One scale across all of them, deliberately: normalising each column to its own
        height would draw a forty-visitor month exactly like a four-hundred-visitor one
        and answer nothing. The bot share is drawn INSIDE each column rather than beside
        it, because it is part of the same traffic and a second column would read as twice
        the month.

        `param` IS THE CONTROL. The chart renderer's `series` branch emits
        `data-chart-pick`/`data-chart-value` and binds a `setSurfaceQuery` click — but
        only for a payload that names a param, and this one named none. Every column drew
        as a `<button>` with an `aria-current` on the active one and did nothing at all
        when pressed: a picture of a navigator, and the most convincing kind, because it
        looks pressable.

        `selected` is resolved by `_analytics_pane` and taken as given here. Re-checking it
        against `series` would make this a second reader of "which months exist", and the
        two would disagree the first time either changed; an empty `selected` falls to the
        latest, which is what a tab opened with no period in the address is showing.
        """
        ordered = sorted(months, key=lambda m: _as_text(m.get("period")))
        series = [{
            "key": _as_text(m.get("period")),
            "label": _month_label(m.get("period")),
            "count": _int(m.get("visitors")),
            "secondary": _int(m.get("bots")),
        } for m in ordered if _as_text(m.get("period"))]
        latest = series[-1] if series else {}
        active = selected or latest.get("key", "")
        # A YEAR OF COLUMNS, each whole (2026-12-06). The strip drew every month the site
        # has, and past nine it scrolled inside itself: the owner's tenth column, the month
        # the tab opens on, was a sliver at the screen's edge. It draws the latest twelve,
        # or the twelve that begin with the chosen month when that one is older; every
        # month is a row of the Months view.
        if len(series) > STRIP_MONTHS:
            keys = [s["key"] for s in series]
            start = len(series) - STRIP_MONTHS
            if active in keys and keys.index(active) < start:
                start = keys.index(active)
            series = series[start:start + STRIP_MONTHS]
        # WHAT THE COLUMNS SPAN, where a comparison stood. The header read "down 502 on Nov
        # 2026" four days into December: a part of one month against the whole of the
        # last. The columns make the comparison themselves, on one scale, and the note says
        # which of them is not finished.
        span = _months_span(series[0]["key"], series[-1]["key"]) if series else ""
        # The bot-share sentence explains a mark the reader can see; a stale-period notice
        # explains why the tab is not showing what their link asked for, and that is the
        # more urgent of the two. Joined rather than replaced — the chart draws one `note`.
        note = "Grey foot is automated traffic."
        if latest and series and series[-1]["key"] == latest["key"] and _month_to_date(
                latest["key"], through):
            note += f" {_month_name(latest['key'])} is month to date."
        return {
            "schema": _SCHEMA, "container": "chart", "mode": "series",
            "title": "Visitors by month",
            "count_label": span,
            "series": series,
            "param": ANALYTICS_PERIOD,
            "active": active,
            "note": f"{stale_note} {note}" if stale_note else note,
            "empty_text": "No months recorded yet.",
        }

    def _glance_at_traffic(self, months: list[dict[str, Any]],
                           search: dict[str, Any], *, through: str = "") -> dict[str, Any] | None:
        """The numbers asked for first, as tiles: the latest month's people and pages, and
        (where the host keeps a search source) how often the site was shown and clicked.

        Tiles, not a chart: each is one number a proprietor repeats to somebody, and a
        number set large reads faster than a mark. The comparison is in the label because
        a figure with nothing beside it cannot be judged.
        """
        tiles: list[dict[str, Any]] = []
        ordered = sorted((m for m in months if _as_text(m.get("period"))),
                         key=lambda m: _as_text(m.get("period")))
        if ordered:
            latest = ordered[-1]
            month = _month_label(latest.get("period"), long=True)
            # A month still running is said to be, and is set beside nothing: the whole of
            # last month next to four days of this one reads as a fall (`_month_to_date`).
            running = _month_to_date(latest.get("period"), through)
            so_far = " so far" if running else ""
            before = (f" · {_thousands(ordered[-2].get('visitors'))} in "
                      f"{_month_label(ordered[-2].get('period'))}"
                      if len(ordered) > 1 and not running else "")
            tiles.append({"value": _thousands(latest.get("visitors")),
                          "label": f"visitors in {month}{so_far}{before}"})
            tiles.append({"value": _thousands(latest.get("views")),
                          "label": f"pages read in {month}{so_far}"})
        totals = search.get("totals") if isinstance(search.get("totals"), dict) else {}
        if search.get("connected") and totals and not search.get("empty"):
            engine = _as_text(search.get("engine")) or "search"
            span = f"last {_int(search.get('window_days')) or 28} days"
            tiles.append({"value": _thousands(totals.get("impressions")),
                          "label": f"times shown on {engine} · {span}"})
            tiles.append({"value": _thousands(totals.get("clicks")),
                          "label": f"visits from {engine} · {span}"})
        if not tiles:
            return None
        # No title: each tile's label says what its number is, and the renderer draws no
        # header for an empty one. The key is the kind's, so it is said.
        return {"schema": _SCHEMA, "container": "stat_tiles", "wide": True, "title": "",
                "tiles": tiles}

    @staticmethod
    def _search_heading(search: dict[str, Any]) -> str:
        """"Found on Google: 28 days to 1 Dec". The span is said once, in the section's
        heading; it was a second heading under the first, over the figures."""
        engine = _as_text(search.get("engine"))
        heading = f"Found on {engine}" if engine else "Found in search"
        if (search.get("connected") and not search.get("empty")
                and isinstance(search.get("totals"), dict) and _as_text(search.get("through"))):
            window = _int(search.get("window_days")) or 28
            heading += f": {window} days to {_day_label(search.get('through'))}"
        return heading

    def _search_section(self, search: dict[str, Any]) -> dict[str, Any] | None:
        """How the site was found in a search engine: how often it was shown, what was
        typed, and which pages were offered. ``None`` when the host keeps no search source,
        so a host without one draws no empty section about a thing it does not do.

        A SECOND SOURCE, and said to be one. Everything else on this tab is counted by the
        host as people arrive. These figures are the engine's own, of people who SAW the
        site in results whether or not they came, and they settle about two days late: the
        section says whose they are and through which day, so nobody adds them to the
        visitor counts above.

        ONE MEASURE PER CHART. "Shown" runs to hundreds where "clicked" runs to a handful;
        on one scale the clicks are a hairline and on two the chart lies about both. The
        columns and the bars draw showings, and visits are said in words beside them.
        """
        if not search or _as_text(search.get("why_not")) in {"not_set_up", "no_site"}:
            return None
        engine = _as_text(search.get("engine")) or "the search engine"
        if not search.get("connected"):
            return {
                "schema": _SCHEMA, "container": "chart", "mode": "rank", "series": [],
                "title": "Search figures",
                "empty_text": "Search figures are not connected for this site yet.",
                "note": ("They are kept by the search engine for sites its owner has "
                         "confirmed with it. Your host connects them."),
            }
        if search.get("empty") or not isinstance(search.get("totals"), dict):
            return {
                "schema": _SCHEMA, "container": "chart", "mode": "rank", "series": [],
                "title": "Search figures",
                "empty_text": (f"{engine} has no figures for this site yet. A site newly "
                               "connected shows its first numbers after a few days."),
            }
        totals = search["totals"]
        previous = search.get("previous") if isinstance(search.get("previous"), dict) else {}
        window = _int(search.get("window_days")) or 28
        through = _day_label(search.get("through"))

        def earlier(key: str) -> str:
            return (f" · {_thousands(previous.get(key))} the {window} days before"
                    if previous else "")

        tiles = [
            {"value": _thousands(totals.get("impressions")),
             "label": f"times shown in results{earlier('impressions')}"},
            {"value": _thousands(totals.get("clicks")),
             "label": f"visits from results{earlier('clicks')}"},
        ]
        shown = _int(totals.get("impressions"))
        if shown:
            rate = 100.0 * _int(totals.get("clicks")) / shown
            tiles.append({"value": f"{rate:.1f}%".replace(".0%", "%"),
                          "label": "of showings were clicked"})
            place = float(totals.get("position") or 0)
            if place:
                tiles.append({"value": f"{place:.1f}".removesuffix(".0"),
                              "label": "average place in results · 1 is the top"})
        weeks = [{"key": _as_text(w.get("key")), "label": _day_label(w.get("key")),
                  "count": _int(w.get("impressions"))}
                 for w in (search.get("weeks") or []) if isinstance(w, dict)]
        queries = [q for q in (search.get("queries") or []) if isinstance(q, dict)][:8]
        pages = [q for q in (search.get("pages") or []) if isinstance(q, dict)][:8]

        def brought(rows: list[dict[str, Any]], noun: str) -> str:
            with_visit = sum(1 for r in rows if _int(r.get("clicks")))
            visits = sum(_int(r.get("clicks")) for r in rows)
            if not rows:
                return ""
            if not visits:
                return f"None of these {noun} has brought a visit yet."
            return (f"{with_visit} of these {len(rows)} {noun} brought "
                    f"{visits} visit{'s' if visits != 1 else ''}.")

        late = (f"Figures are {engine}'s own, through {through}. They settle about two "
                "days late, and count people who saw the site in results whether or not "
                "they came.")
        if search.get("stale"):
            late += " These have not been refreshed for several days."
        return {
            "schema": _SCHEMA, "container": "composite", "direction": "column",
            "widgets": True,
            "panes": [
                {"panel_payload": {"schema": _SCHEMA, "container": "stat_tiles", "wide": True,
                                   "title": "", "tiles": tiles}},
                {"panel_payload": {
                    "schema": _SCHEMA, "container": "chart", "mode": "series",
                    "title": "Times shown in results, week by week", "series": weeks,
                    "count_label": (f"{len(weeks)} weeks to {through}, each under the "
                                    "day it began") if through else "",
                    "note": late,
                    "empty_text": "No showings recorded in these weeks."}},
                {"panel_payload": {
                    "schema": _SCHEMA, "container": "composite", "direction": "row",
                    "panes": [
                        {"panel_payload": {
                            "schema": _SCHEMA, "container": "chart", "mode": "rank",
                            "one_hue": True, "title": "What people searched for",
                            "count_label": "times shown",
                            "series": [{"key": _as_text(q.get("key")),
                                        "count": _int(q.get("impressions"))} for q in queries],
                            "note": brought(queries, "searches"),
                            "empty_text": ("No searches reported yet. The engine leaves "
                                           "out searches too rare to report.")}},
                        {"panel_payload": {
                            "schema": _SCHEMA, "container": "chart", "mode": "rank",
                            "one_hue": True, "title": "Pages shown in results",
                            "count_label": "times shown",
                            "series": [{"key": _page_of(q.get("key"),
                                                        search.get("domains")),
                                        "count": _int(q.get("impressions"))} for q in pages],
                            "note": brought(pages, "pages"),
                            "empty_text": "No pages reported yet."}},
                    ]}},
            ],
        }

    def _arrivals_chart(self, live: dict[str, Any]) -> dict[str, Any]:
        """Where a window of sessions came from, as one proportion bar.

        One bar rather than a ring: these are parts of a single whole and the reader wants
        the SHARES, which a common baseline gives away for free.

        THE WINDOW IS NAMED BY THE ROLLUP, not by this file. Both strings here read "the
        last 90 days", and that was true only because nothing could ask for anything else
        — a sentence that is accidentally true is a sentence that will be wrong later. The
        header now carries whatever `_window_label` reads off the rollup, and the empty
        state claims no window at all, so neither can outlive the number it describes.
        """
        widgets = live.get("widgets") if isinstance(live.get("widgets"), dict) else {}
        series = [{"key": _pretty(s.get("key")), "count": _int(s.get("count"))}
                  for s in (widgets.get("origin_distribution") or [])
                  if isinstance(s, dict)]
        return {
            "schema": _SCHEMA, "container": "chart", "mode": "split",
            "title": "How people arrived", "count_label": _window_label(live),
            "series": series,
            "empty_text": "No arrivals recorded in this window.",
        }

    def _reading_chart(self, live: dict[str, Any]) -> dict[str, Any]:
        """The pages and the referrers, as ranked bars off a shared baseline."""
        pages = [{"key": _as_text(s.get("key")) or "/", "count": _int(s.get("count"))}
                 for s in (live.get("top_pages") or []) if isinstance(s, dict)][:8]
        refs = [{"key": _as_text(s.get("key")), "count": _int(s.get("count"))}
                for s in (live.get("top_referrers") or []) if isinstance(s, dict)][:8]
        return {
            "schema": _SCHEMA, "container": "composite", "direction": "row",
            "panes": [
                {"panel_payload": {
                    "schema": _SCHEMA, "container": "chart", "mode": "rank",
                    "one_hue": True, "title": "Most read pages", "series": pages,
                    "count_label": _count(len(pages), "page"),
                    "empty_text": "No page views recorded yet."}},
                {"panel_payload": {
                    "schema": _SCHEMA, "container": "chart", "mode": "rank",
                    "one_hue": True, "title": "Where they came from", "series": refs,
                    "count_label": _count(len(refs), "source"),
                    "note": "Your own domain appears here when someone moves between "
                            "your pages.",
                    "empty_text": "No referrers recorded yet."}},
            ],
        }

    def _audience_rings(self, live: dict[str, Any]) -> dict[str, Any] | None:
        """Devices and human-vs-bot, as rings. Two, not five.

        A ring is a good shape for a part-to-whole with two or three slices and a poor one
        for a ranked list, which is why the referrers above are bars. Returns `None` when
        neither has anything, so an empty row is never drawn.
        """
        widgets = live.get("widgets") if isinstance(live.get("widgets"), dict) else {}
        devices = [{"key": _pretty(s.get("key")), "count": _int(s.get("count"))}
                   for s in (widgets.get("device_split") or []) if isinstance(s, dict)]
        split = [{"key": _pretty(s.get("key")), "count": _int(s.get("count"))}
                 for s in (widgets.get("human_vs_bot") or []) if isinstance(s, dict)]
        if not devices and not split:
            return None
        return {
            "schema": _SCHEMA, "container": "composite", "direction": "row",
            "panes": [
                {"panel_payload": {
                    "schema": _SCHEMA, "container": "chart", "mode": "donut",
                    "title": "Devices", "series": devices,
                    "empty_text": "No devices recorded yet."}},
                {"panel_payload": {
                    "schema": _SCHEMA, "container": "chart", "mode": "donut",
                    "title": "People and machines", "series": split,
                    "note": "Machines are search crawlers and scrapers. They are excluded "
                            "from every other figure on this tab.",
                    "empty_text": "Nothing recorded yet."}},
            ],
        }

    def _interest_pane(self, live: dict[str, Any]) -> dict[str, Any] | None:
        """What people were interested in, and which pages lose them.

        Both were on the legacy dashboard and both are already derived — they arrive in
        the same payload as everything above. They are the two figures that suggest an
        ACTION rather than reporting a state: a subject people keep returning to is worth
        writing more of, and a page most people leave from is worth a second look.

        Returns `None` when neither has anything, so a client whose site is too new for
        either is not shown two empty boxes.
        """
        interests = [{"key": _as_text(c.get("category")).replace("_", " ").capitalize(),
                      "count": _int(c.get("hits"))}
                     for c in (live.get("interest_profile_categories") or [])
                     if isinstance(c, dict)][:6]
        dead = [d for d in (live.get("dead_end_pages") or []) if isinstance(d, dict)][:6]
        if not interests and not dead:
            return None
        rows = [{
            "page": _as_text(d.get("page_path")) or "/",
            "arrivals": _as_text(d.get("entry_count")),
            "left straight away": (
                f"{round(float(d.get('single_page_session_rate') or 0) * 100)}%"),
            "time on page": _seconds(d.get("average_active_time_ms")),
        } for d in dead]
        return {
            "schema": _SCHEMA, "container": "composite", "direction": "row",
            "panes": [
                {"panel_payload": {
                    "schema": _SCHEMA, "container": "chart", "mode": "rank", "one_hue": True,
                    "title": "What interests them", "series": interests,
                    "count_label": "by page views",
                    "note": "Grouped from the pages people opened.",
                    "empty_text": "Not enough reading yet to group."}},
                {"panel_payload": {
                    "schema": _SCHEMA, "container": "record_table",
                    "title": "Pages people leave from",
                    "columns": ["page", "arrivals", "left straight away", "time on page"],
                    "rows": rows, "row_count": len(rows),
                    "count_label": _count(len(rows), "page"),
                    "note": ("Where a visit both started and ended. A high share is worth "
                             "a look — it can mean the page answered everything, or that "
                             "it offered nowhere to go next."),
                    "empty_text": "No single-page visits recorded yet."}},
            ],
        }

    def _journeys_pane(self, live: dict[str, Any]) -> dict[str, Any] | None:
        """The last two figures the legacy dashboard carried, and the hardest to read.

        ABANDONED INTENT is a visit that reached a page meaning "I want to get in touch"
        and left without doing it — the nearest thing this stack has to a lost customer.
        CONVERSION-ASSISTING PAGES are the pages such visits passed through on their way
        to actually doing it.

        Both derive from the same rollup as everything else. Kept LAST and returning
        `None` when neither has anything, because at a small site's traffic they are
        usually empty, and two empty boxes above the fold would make a working tab look
        like a broken one.
        """
        abandoned = live.get("abandoned_intent_sessions")
        abandoned = abandoned if isinstance(abandoned, dict) else {}
        lost = _int(abandoned.get("count"))
        assists = [a for a in (live.get("conversion_assisting_pages") or [])
                   if isinstance(a, dict)][:6]
        if not lost and not assists:
            return None
        sample = [s for s in (abandoned.get("sample") or []) if isinstance(s, dict)][:6]
        lost_rows = [{
            "started at": _as_text(s.get("entry_page")) or _as_text(s.get("page_path")) or "—",
            "pages seen": _as_text(s.get("page_count")) or "—",
            "arrived by": _as_text((s.get("arrival") or {}).get("label")
                                   if isinstance(s.get("arrival"), dict)
                                   else s.get("origin_type")) or "—",
            "when": _as_text(s.get("started_at"))[:10] or "—",
        } for s in sample]
        assist_rows = [{
            "page": _as_text(a.get("page_path")) or "/",
            "assisted": _as_text(a.get("assist_count")) or _as_text(a.get("count")) or "—",
        } for a in assists]
        return {
            "schema": _SCHEMA, "container": "composite", "direction": "row",
            "panes": [
                {"panel_payload": {
                    "schema": _SCHEMA, "container": "record_table",
                    "title": "Visits that stopped short",
                    "columns": ["started at", "pages seen", "arrived by", "when"],
                    "rows": lost_rows, "row_count": len(lost_rows),
                    "count_label": _count(lost, "visit"),
                    "note": ("Someone reached a page about getting in touch and left "
                             "without doing it. A few is normal; a pattern is worth a "
                             "look at that page."),
                    "empty_text": "Nobody stopped short in this window."}},
                {"panel_payload": {
                    "schema": _SCHEMA, "container": "record_table",
                    "title": "Pages that helped",
                    "columns": ["page", "assisted"],
                    "rows": assist_rows, "row_count": len(assist_rows),
                    "count_label": _count(len(assist_rows), "page"),
                    "note": "Pages people passed through before getting in touch.",
                    "empty_text": "No assisted visits recorded yet."}},
            ],
        }

    def _months_table(self, months: list[dict[str, Any]], *,
                      selected: str = "") -> dict[str, Any]:
        """The figures behind the strip. A chart that cannot be checked is a claim.

        The selected month is FLAGGED here so the strip's lit column and this table say
        the same thing — a period control that changes nothing a reader can see on the
        next tab is indistinguishable from one that did not fire.
        """
        rows = [{
            "period": _as_text(m.get("period")),
            "people": _as_text(m.get("visitors")),
            "visits": _as_text(m.get("sessions")),
            "page views": _as_text(m.get("views")),
            "automated": _as_text(m.get("bots")),
            # NOT a column, deliberately: `record_table` draws only the keys `columns`
            # names and flags a row on `row_class_key` being truthy, so this marks the row
            # without adding a cell reading "yes" that says nothing the highlight does not.
            "selected": "yes" if selected and _as_text(m.get("period")) == selected else "",
        } for m in sorted(months, key=lambda m: _as_text(m.get("period")), reverse=True)]
        return {
            "schema": _SCHEMA, "container": "record_table", "title": "Months",
            "columns": ["period", "people", "visits", "page views", "automated"],
            "rows": rows, "row_count": len(rows),
            "row_class_key": "selected",
            "count_label": _count(len(rows), "month"),
            "note": ("The numbers the chart is drawn from"
                     + (f" — {_month_label(selected, long=True)} is the month the strip "
                        "has selected." if selected else ".")),
            "empty_text": "No months recorded yet.",
        }

    def _visitor_log(self, context: dict[str, Any] | None, *, period: str = "",
                     stale_note: str = "") -> dict[str, Any]:
        """WHO CAME, for the month the strip has selected.

        One row per person for a month, with when they first and last appeared, how many
        visits they made and how they arrived. It is the thing a proprietor reads when a
        number surprises them, and PIM had no equivalent at all.

        THE PERIOD IS AN ARGUMENT. This asked the reader for `""` — always the latest
        month — which is why the strip could be fixed to fire and this tab would still
        have shown August whichever column was pressed. The reader keeps `""` meaning
        "the latest", so a pane built with no period behaves as it always did.
        """
        reader = (context or {}).get("analytics_records")
        data: dict[str, Any] = {}
        if callable(reader):
            try:
                got = reader(period)
                data = got if isinstance(got, dict) else {}
            except Exception:
                data = {}
        leaflet = data.get("leaflet") if isinstance(data.get("leaflet"), dict) else {}
        visitors = [v for v in (leaflet.get("visitors") or []) if isinstance(v, dict)]
        rows = []
        for v in visitors:
            sessions = [s for s in (v.get("sessions") or []) if isinstance(s, dict)]
            first = next((s for s in sessions if isinstance(s.get("arrival"), dict)), {})
            arrival = (first.get("arrival") or {}) if isinstance(first, dict) else {}
            rows.append({
                "who": _as_text(v.get("label")) or "—",
                "visits": str(len(sessions)),
                "arrived by": _as_text(arrival.get("label")) or "—",
                "first seen": _as_text(v.get("first_seen_at"))[:10],
                "last seen": _as_text(v.get("last_seen_at"))[:10],
                "returning": "yes" if v.get("returning_from_prior_month") else "",
            })
        # The month the STORE answered with, not the one asked for. The reader resolves
        # `""` to its own latest leaflet, so the heading is only true if it comes back
        # from the answer — writing `period` here would name a month nobody read.
        answered = _as_text(data.get("period"))
        returning = sum(1 for r in rows if r["returning"])
        return {
            "schema": _SCHEMA, "container": "record_table",
            "title": f"Visitors · {answered}" if answered else "Visitors",
            "columns": ["who", "visits", "arrived by", "first seen", "last seen",
                        "returning"],
            "rows": rows, "row_count": len(rows),
            "notice": stale_note,
            "count_label": (f"{len(rows)} people"
                            + (f" · {returning} returning" if returning else "")),
            "note": ("One row per person for this month. Names are labels this site "
                     "assigns; nobody is identified by anything they did not give you."),
            "empty_text": ("No visitor records for this month yet. They are written as "
                           "the month goes on."),
        }

    def _donations_pane(self, context: dict[str, Any],
                        query: dict[str, str] | None = None) -> dict[str, Any]:
        """GIFTS GIVEN THROUGH THIS SITE — the client's own book, with its total.

        The operator, 2026-10-31: "PIM is mostly where I'd like any website information
        to be handled from and to the website. So newsletter signups, donations, these
        all can add to a contact list." A gift arrives through the client's site, so the
        book is PIM's and so is this pane.

        READ ONLY, deliberately. A gift is recorded where it HAPPENS — the capture path
        that takes the money writes the row through `add_donation` — and a form here
        that could type one would be a second way for the same fact to enter, which is
        how two denotations start. What this pane owes the client is the book, totalled.

        ABSENT IS STATED, never drawn as empty. `book_kept` separates "no gift has been
        taken yet" from "this instance keeps no gift book", and only the second omits
        the tab: a pane that hid itself until a gift arrived would hide the page a
        client checks to find out whether one did.
        """
        del query
        reader = (context or {}).get("donation_records")
        data: dict[str, Any] = {}
        if callable(reader):
            try:
                got = reader()
                data = got if isinstance(got, dict) else {}
            except Exception as exc:
                data = {"book_kept": False,
                        "why": f"the donations book could not be read ({type(exc).__name__})"}
        else:
            data = {"book_kept": False,
                    "why": "this host did not supply a donations reader"}

        if not data.get("book_kept"):
            return {
                "schema": _SCHEMA, "container": "record_table",
                "configured": False,
                # TWO READERS, TWO SENTENCES (2026-12-06). Home says this under the tab's
                # name, and a client read "it is provisioned by the PIM app from version
                # 0.5.0" there: the operator's work order. A host may hand both; the
                # operator's own shell reads the work order, everybody else the reason.
                "why_not": ((_as_text(data.get("work_order"))
                             if _reader(context) == "operator" else "")
                            or _as_text(data.get("why"))
                            or "this instance keeps no donations book"),
                "title": "Donations", "columns": [], "rows": [], "row_count": 0,
            }

        given = [r for r in (data.get("rows") or []) if isinstance(r, dict)]
        totals = data.get("totals") if isinstance(data.get("totals"), dict) else {}
        rows = [{
            # The DISPLAY twin, falling back to the stored node — `entry_rows` keeps
            # both, and a bare address is still better than an empty cell.
            "from": (_as_text(r.get("party_label")) or _as_text(r.get("party")) or "—"),
            "when": _as_text(r.get("when")),
            "amount": _as_text(r.get("amount")),
            "note": _as_text(r.get("note")),
        } for r in given]
        total = _as_text(totals.get("total"))
        return {
            "schema": _SCHEMA, "container": "record_table",
            "configured": True,
            "title": "Donations",
            "columns": ["from", "when", "amount", "note"],
            "rows": rows, "row_count": len(rows),
            "count_label": (_count(len(rows), "gift") + (f" · {total} in all" if total else "")),
            "note": ("Every gift given to this instance through its own site. Recorded "
                     "where the money is taken, and read here — this page does not "
                     "write one."),
            "empty_text": ("No gift has been taken yet. The book is here and ready; a "
                           "gift made through this site is written into it."),
        }

    def _campaigns_table(self, campaign_rows: list[dict[str, Any]]) -> dict[str, Any]:
        rows = [{
            "campaign": _as_text(c.get("label")) or _as_text(c.get("campaign")),
            "source": _as_text(c.get("source")),
            "medium": _as_text(c.get("medium")),
            "lands on": _as_text(c.get("target")) or _as_text(c.get("lands_on")),
            "token": _as_text(c.get("token")),
            "created": _as_text(c.get("created"))[:10],
        } for c in campaign_rows]
        return {
            "schema": _SCHEMA, "container": "record_table", "title": "Campaigns",
            "columns": ["campaign", "source", "medium", "lands on", "token", "created"],
            "rows": rows, "row_count": len(rows),
            "count_label": _count(len(rows), "link"),
            "empty_text": ("No tracked links yet. A campaign is a token on a QR code or "
                           "a flyer that says which piece of print a visit came from."),
        }

    def _email_pane(self, state: dict[str, str],
                    context: dict[str, Any] | None = None,
                    query: dict[str, Any] | None = None) -> dict[str, Any]:
        """Email: the instance's addresses, and what happens to the spam sent to them.

        Three sub-tabs under `EMAIL_QUERY` — at most two tab levels, so none has tabs of
        its own. ADDRESSES is the tab as it was; SPAM (TASK-2026-10-16-002) is the first
        `settings_list`: the instance's mail policy, one row per setting, each saying what
        it stops and what it risks, saved by one icon action; HELD (2026-10-18) is what
        those settings kept back, each message deliverable to the inbox its address
        forwards to.

        Whether the tab is drawn at all stays the ADDRESSES pane's answer: an instance whose
        mail seam is not connected has no addresses for a policy to protect, so the
        unconfigured seam pane is returned as itself and the hub omits the tab as before.
        """
        addresses = self._addresses_pane(state, context, query=query)
        if addresses.get("configured") is False:
            return addresses
        asked = _as_text((query or {}).get(EMAIL_QUERY))
        active = asked if asked in {"addresses", "spam", "held"} else "addresses"
        # THE SUB-TAB ON SCREEN IS BUILT; THE OTHERS ARE STUBS (2026-10-18), the rule the
        # hub and Authoring already follow (`defer_inactive_tabs`, set only by the shell
        # door; the strip re-posts with `EMAIL_QUERY` set). Spam costs a LIST per mail
        # domain for its tally and Held a LIST plus a head per held message — paid, until
        # this, on every open of Addresses. Addresses itself is always built: it decides
        # whether the tab is drawn at all. Without the flag every sub-tab is built.
        defer = bool((context or {}).get("defer_inactive_tabs"))

        def sub_tab(tab_id: str, label: str, build: Any) -> dict[str, Any]:
            entry = {"id": tab_id, "label": label, "tool_id": f"pim_email_{tab_id}"}
            if defer and tab_id not in (active, "addresses"):
                return {**entry, "deferred": True,
                        "panel_payload": {"schema": _SCHEMA, "container": "deferred",
                                          "deferred": True, "tab": tab_id, "title": label}}
            return {**entry, "panel_payload": build()}

        return {
            "schema": _SCHEMA, "container": "tabbed", "title": "Email",
            "configured": True, "why_not": "",
            # The seam's state is the TAB's, not only its first sub-tab's: which binding
            # the Email tab speaks for is asked of the tab (`ABindingBelongsToTheSANDBOX…`).
            "seam": addresses.get("seam", state),
            "active_tab": active,
            "tab_query_param": EMAIL_QUERY,
            "tabs": [
                sub_tab("addresses", "Addresses", lambda: addresses),
                sub_tab("spam", "Spam", lambda: self._spam_pane(context)),
                # "Held for review" (2026-12-06, the owner's screen 07): "Held" alone did
                # not say by whom or for what. The tab's id is unchanged.
                sub_tab("held", "Held for review", lambda: self._held_pane(context, query=query)),
            ],
        }

    def _held_pane(self, context: dict[str, Any] | None = None, *,
                   query: dict[str, Any] | None = None) -> dict[str, Any]:
        """The messages this instance's spam settings HELD, each deliverable to its inbox.

        Every fact is the host's (`host_context["held_mail"]`, from
        `fnd_app/instances/_shared/runtime/held_mail.py`): the rows, where each would be
        delivered, the door, and who is reading. This lays them out as a `record_table`
        whose first cell opens a message (`row_open` — the Addresses pattern: the list IS
        the way in), and under an open message the ONE act, a fieldless `record_form`:
        "Deliver to my inbox". Nothing here deletes; the host cannot either.

        A list that could not be taken says so and draws no rows — a partial list drawn as
        the whole would hide held mail, which is the one thing this tab exists to show.
        """
        facts = (context or {}).get("held_mail")
        facts = facts if isinstance(facts, dict) else {}
        rows = [r for r in (facts.get("messages") or []) if isinstance(r, dict)]
        route = _as_text(facts.get("route"))
        operator = _as_text(facts.get("reader")) == "operator"
        error = _as_text(facts.get("error"))
        not_readable = _int(facts.get("not_readable"))
        inbox = "the client's inbox" if operator else "your inbox"
        whose = "this account's" if operator else "your"
        drawn = [{
            "subject": _as_text(r.get("subject")) or "(no subject)",
            "from": _as_text(r.get("from")) or "(unknown sender)",
            "received": _as_text(r.get("received")),
            "verdict": _as_text(r.get("verdict_label")) or _as_text(r.get("verdict")),
            "size": _as_text(r.get("size_label")),
            # NOT a column: the key the row opens with (`row_open.value_key`). A client
            # is shown a subject, not an S3 key, and the row still opens the message.
            "key": _as_text(r.get("key")),
        } for r in rows]
        count = _count(len(drawn), "held message")
        if not_readable:
            count += f" · {not_readable} addressed to a mailbox {whose} connection does not hold"
        table: dict[str, Any] = {
            "schema": _SCHEMA, "container": "record_table", "title": "Held",
            "columns": ["subject", "from", "received", "verdict", "size"],
            "rows": drawn, "row_count": len(drawn), "count_label": count,
            "empty_text": error or ("Nothing is held." if not not_readable else
                                    f"Nothing {whose} connection can read is held."),
            "notice": (
                f"Mail {whose} spam settings held: kept, never deleted. Open a message to "
                f"deliver it to {inbox} — as text, without attachments; the held copy "
                "stays here."
                + ("" if route else " Delivering is done from your own site.")),
            "configured": True, "why_not": "",
        }
        if drawn:
            table["row_open"] = {
                "param": HELD_QUERY, "key": "subject", "value_key": "key", "label": "Open",
                "values": [r["key"] for r in drawn],
            }
        open_key = _as_text((query or {}).get(HELD_QUERY))
        chosen = next((r for r in rows if _as_text(r.get("key")) == open_key), None)
        if chosen is None or not route:
            return table
        table["back"] = {"label": "All held mail", "param": HELD_QUERY, "value": ""}
        delivers_to = _as_text(chosen.get("delivers_to"))
        form = {
            "schema": _SCHEMA, "container": "record_form",
            "title": _as_text(chosen.get("subject")) or "(no subject)",
            "fields": [],
            "submit_label": "Deliver to the client's inbox" if operator else "Deliver to my inbox",
            # THE CONSEQUENCE under the verb: where it goes, what is left out, what stays.
            "submit_note": (
                (f"Sends it to {delivers_to}" if delivers_to
                 else "Sends it to the address this mailbox forwards to")
                + ", as text and without attachments. The held copy is kept."),
            "submit_action": {
                "route": f"{route}/deliver", "icon": "mail", "success_label": "Delivered",
                "primary": True, "fixed": {"message_key": open_key},
            },
            "configured": True, "why_not": "",
        }
        return {
            "schema": _SCHEMA, "container": "composite", "direction": "column",
            "title": "Held", "configured": True, "why_not": "",
            "panes": [{"panel_payload": table}, {"panel_payload": form}],
        }

    def _spam_pane(self, context: dict[str, Any] | None = None) -> dict[str, Any]:
        """The instance's mail policy as a `settings_list`. Every word is the host's.

        The vocabulary — each setting's label, what it stops, what it risks, its control
        and its allowed values — arrives in `host_context["mail_policy"]` from the host's
        `mail_policy` module, which also enforces it; this pane only lays it out. The save
        door is the host's too (`routes.mail_policy`): a published tool that typed a host
        path would work on one deployment. With no door the list is drawn and says it
        cannot be changed here, rather than offering a button that posts nowhere.
        """
        facts = (context or {}).get("mail_policy")
        facts = facts if isinstance(facts, dict) else {}
        settings = [s for s in (facts.get("settings") or []) if isinstance(s, dict)]
        routes = (context or {}).get("routes")
        route = _as_text(routes.get("mail_policy")) if isinstance(routes, dict) else ""
        pane: dict[str, Any] = {
            "schema": _SCHEMA, "container": "settings_list", "title": "Spam",
            "settings": settings,
            "stops_label": "Stops", "risks_label": "Risks",
            # WHERE HELD MAIL GOES is the host's to say, per reader: both have the Held
            # tab (2026-10-18), and whose inbox it delivers to depends on who is reading.
            # With no word from the host, the sentence that is true for anybody.
            "notice": ("What happens to mail that looks like spam, and to contact-form "
                       "posts that look like bots. "
                       + (_as_text(facts.get("held_note"))
                          or "Held mail is kept, never deleted. The Held tab lists it "
                             "and delivers any message to your inbox.")),
            "empty_text": "These settings could not be read for this account.",
            "configured": True, "why_not": "",
        }
        if route and settings:
            pane["submit_action"] = {"route": route, "icon": "complete",
                                     "fields_key": "settings"}
            pane["submit_label"] = "Save"
        elif settings:
            pane["read_only_note"] = "These settings can only be changed from your own site."
        return pane

    def _addresses_pane(self, state: dict[str, str],
                        context: dict[str, Any] | None = None,
                        query: dict[str, Any] | None = None) -> dict[str, Any]:
        """This instance's own addresses: where each forwards, its send-as stage — and,
        since 2026-09-10, the three acts a client may take on one of them.

        Operator, 2026-09-10: "the email tab should be properly configured for a user to
        edit emails or re run the verifications to be sent for authorization / adding an
        email to their Gmail". So an address opens (the `pick` control, the same one the
        operator's Mailboxes surface uses) onto the SAME forms that surface builds —
        `mailbox_admin.client_address_forms`: change where it forwards, send the setup
        email, send a reminder. Not a second copy: the confirmation texts and the "SENDS
        AN EMAIL" labels are the operator's, and the routes name the operator's door,
        which the host repoints to the client's (`_repoint_client_forms`). Adding and
        deleting an address stay the operator's and are never offered here.

        PIM employs `forwarding.set`, `identity.verify_request` and `identity.remind`
        for these (and still none of `message.send`, `message.forward`, `alias.create`,
        `alias.remove`), each a separate grant the seam judges when the button is
        pressed — a refusal comes back in the gate's words on the form's status line.

        The seam's own refusal to LIST is shown as itself — "may not 'alias.list'" is a
        permission answer, and flattening it to an empty table would report no mail.
        """
        from micyte.tools.mailbox_admin import (
            ADDRESS_QUERY,
            _address_of,
            _domain_of,
            client_address_forms,
        )

        port = (context or {}).get("port")
        adapter = None
        if callable(port):
            try:
                adapter = port("email_provider")
            except Exception:
                adapter = None
        columns = ["address", "forwards to", "stage"]
        what = "this instance's own addresses and where each forwards"
        if adapter is None or not hasattr(adapter, "list_aliases"):
            return self._seam_pane("Email", state, what=what, columns=columns)
        try:
            listed = [dict(row) for row in adapter.list_aliases()]
        except Exception as exc:
            pane = self._seam_pane("Email", state, what=str(exc), columns=columns)
            # The adapter ANSWERED — with a refusal. That is a configured seam whose
            # grant is missing, which the pane says; the tab stays so it can be read.
            pane["configured"] = True
            pane["why_not"] = ""
            return pane
        sandbox = _as_text((context or {}).get("sandbox_id"))
        # THE STAGE A MAILBOX'S OWNER CARRIES (D5, 2026-10-26): `host_context["contact_stages"]`
        # is `{profile_id: {stage, title, ...}}` for every mailbox joined to ONE contact row
        # that holds a `contact_status` word — the same join the sync routine writes by.
        # Read only when there are addresses to draw (a profile read and a streamed read
        # of the instance's books); a mailbox nobody is joined to draws the stage the
        # profile itself derives, which is every mailbox until an owner is named.
        stages: dict[str, Any] = {}
        if listed:
            held = (context or {}).get("contact_stages")
            stages = held if isinstance(held, dict) else {}
        rows = []
        for row in listed:
            domain = _domain_of(row)
            address = _address_of(row, domain=domain) if domain else (
                _as_text(row.get("send_as")) or _as_text(row.get("local_part")))
            joined = stages.get(_as_text(row.get("profile_id"))) if stages else None
            joined = joined if isinstance(joined, dict) else None
            word = _as_text((joined or {}).get("stage"))
            rows.append({
                "address": address,
                "forwards to": _as_text(row.get("forward_to")) or "—",
                # The contact's WORD where the mailbox is joined to a person — "Verified"
                # is what the books say of them; else the LABEL beside the derived code —
                # "Verified — can send as this address" is what a client can act on,
                # `verified` is what the code calls it.
                "stage": (_as_text((joined or {}).get("title")) or word
                          or _as_text(row.get("send_as_label"))
                          or _as_text(row.get("send_as_stage")) or "not_started"),
                "_code": word or _as_text(row.get("send_as_stage")) or "not_started",
                "_word": word, "_domain": domain, "_row": row,
            })
        # A COUNT that answers the question the tab is opened with. "4 row(s)" says how
        # many addresses; what somebody wants to know is how many are finished — the
        # stage is the only thing on this tab that has a pending state. Counted off the
        # CODE, never the drawn text: "Verification Sent" also starts with "verif".
        done = sum(1 for r in rows if r["_code"] == "verified")
        # THE NEWSLETTER'S ADDRESS, on the same list (2026-10-07). A client looked for
        # `news@` among "the verified addresses" and did not find it — it is not a mailbox
        # anyone signs in to, so no profile lists it, but it IS one of this instance's
        # addresses: issues are mailed TO it and the newsletter goes out AS it. Shown as a
        # row of its own, below the mailboxes, outside their count and their picker (there
        # is no forwarding to change and no setup email to send; who may mail an issue to
        # it is the profile's allowed_submitters, named in the row).
        subscribers = (context or {}).get("subscribers")
        list_address = _as_text((subscribers or {}).get("list_address")) if isinstance(subscribers, dict) else ""
        newsletter_row = None
        if list_address:
            submitters = [_as_text(a) for a in ((subscribers or {}).get("allowed_submitters") or []) if _as_text(a)]
            count = int((subscribers or {}).get("count") or 0)
            last = (subscribers or {}).get("last_dispatch") or {}
            last_sentence = _last_send_sentence(last)
            newsletter_row = {
                "address": list_address,
                "forwards to": (f"the newsletter — {_count(count, 'reader')}" if count
                                else "the newsletter — nobody has subscribed yet")
                               + (f" · {last_sentence}" if last_sentence else ""),
                "stage": ("the newsletter's sender · accepts issues from "
                          + ", ".join(submitters) if submitters
                          else "the newsletter's sender · no submitter is allowed yet"),
            }
        open_address = _as_text((query or {}).get(ADDRESS_QUERY))
        chosen = next((r for r in rows if r["address"] == open_address), None)
        if not rows:
            # No mailbox to open: the seam's own table says so (and the newsletter's row,
            # where there is one, is all it holds).
            table = self._seam_pane("Email", state, rows=[newsletter_row] if newsletter_row else [],
                                    what=what, columns=columns)
            table["configured"] = True
            table["why_not"] = ""
            return table
        if chosen is not None:
            # AN ADDRESS'S OWN PAGE: its facts, the three acts, and the way back to the
            # list. The list is not repeated above it; it is one press away.
            forms = client_address_forms(chosen["_row"], domain=chosen["_domain"], sandbox=sandbox)
            facts = dict(forms[0])
            facts["back"] = {"label": "All addresses", "param": ADDRESS_QUERY, "value": ""}
            if chosen["_word"]:
                # The books' word beside the profile's stage, so the two readings are both on
                # the card when they differ — which is what the sync routine exists to close.
                facts["rows"] = [*facts.get("rows", []),
                                 {"fact": "contact stage", "value": chosen["stage"]}]
                facts["row_count"] = len(facts["rows"])
            forms[0] = facts
            return {
                "schema": _SCHEMA, "container": "composite", "direction": "column",
                "title": "Email", "configured": True, "why_not": "",
                "panes": [{"panel_payload": f} for f in forms],
            }

        # THE LIST, AS THE OWNER'S DESIGN HANDOFF DRAWS IT (2026-12-06, screen 07, and its
        # review: "The opening paragraph runs to about 100 words and explains buttons that
        # are not on screen yet. All four addresses repeat the same forwarding inbox and the
        # same status. State the shared facts once and show only exceptions per row. Give
        # the newsletter address its own labelled row"). A table of three columns said one
        # inbox and one stage four times under a paragraph about buttons further down.
        #
        # THE TAB IS STILL A CONTROL (D5, 2026-10-26: "the tab's first paint was a table
        # and a sentence about buttons that were not on it"). Each row is the control: the
        # whole of it opens its address, where the three acts are. What D5 added, the
        # first address opened under the table, is not drawn: on a phone it stood below
        # the fold, and it made one address look chosen when none had been.
        shared = {r["forwards to"] for r in rows}
        inbox = next(iter(shared)) if len(shared) == 1 and "—" not in shared else ""
        n = len(rows)
        lede = _addresses_lede(n, done, inbox)
        listed_rows = []
        for r in rows:
            local, _, host = r["address"].partition("@")
            # One inbox for all: it is in the sentence above, and a row is its name over
            # its domain, as drawn. Several inboxes: a row is the whole address over the
            # one thing that differs, where its mail goes.
            name, detail = (f"{local}@", host) if host else (r["address"], "")
            if not inbox:
                name = r["address"]
                detail = ("forwards nowhere yet" if r["forwards to"] == "—"
                          else f"forwards to {r['forwards to']}")
            listed_rows.append({
                "text": name, "strong": True, "detail": detail,
                "badge": _stage_badge(r["stage"], r["_code"]),
                "open": {"param": ADDRESS_QUERY, "value": r["address"]},
            })
        panes: list[dict[str, Any]] = [{"panel_payload": {
            "schema": _SCHEMA, "container": "fact_rows", "title": "Addresses",
            "count_label": (f"{len(rows):,}, all verified" if done == len(rows)
                            else f"{len(rows):,}, {done:,} verified"),
            "lede": lede, "rows": listed_rows,
        }}]
        if newsletter_row:
            # ITS OWN LABELLED BLOCK. It was a row of the mailboxes' table and a sentence
            # inside their paragraph; it is not a mailbox, and now it does not look like one.
            news = [{"text": list_address, "detail": (
                "Not a mailbox. Mail an issue to this address and it goes to every reader.")}]
            news.append({"text": (f"{_count(count, 'reader')}" if count else "Nobody has subscribed yet"),
                         "detail": _sentence(last_sentence) if last_sentence else ""})
            news.append({"text": ("Accepts issues from " + ", ".join(submitters) + "." if submitters
                                  else "No submitter is allowed yet.")})
            if _last_send_notice(last):
                news.append({"text": _last_send_notice(last)})
            panes.append({"panel_payload": {
                "schema": _SCHEMA, "container": "fact_rows", "title": "Newsletter",
                "surface": "panel", "rows": news}})
        return {
            "schema": _SCHEMA, "container": "composite", "direction": "column",
            "title": "Email", "configured": True, "why_not": "",
            "panes": panes,
        }

    def _domain_pane(self, context: dict[str, Any]) -> dict[str, Any]:
        """The domain this instance keeps, and what is actually standing at it.

        It was ONE row — "domain kept: masonlenehan.com" — which is a fact a client can
        read off their own address bar. A tab that says something they already know is a
        tab that teaches them the app has nothing to say.

        Everything here comes from host facts the other tabs already carry: the site the
        credential fences on, how many pages that site serves, how many assets it draws
        from, and whether its text can be edited in place. Nothing new is read; what was
        missing was putting them where the question is asked.
        """
        account = context.get("account")
        domain = _as_text((account or {}).get("domain")) if isinstance(account, dict) else ""
        if not domain:
            return {
                "schema": _SCHEMA, "container": "record_table", "title": "Domain",
                "count_label": "", "columns": ["fact", "value"], "rows": [], "row_count": 0,
                # NAMED NO PAGE. Until 2026-08-29 this read "...configures on Ports" —
                # an operator-only screen `masonlenehan.com` has zero nginx locations
                # for, so a client reading it was told to visit a page they structurally
                # cannot open. Said in the client's own terms instead: what is missing,
                # and who is setting it up.
                "empty_text": (
                    "No domain is recorded for this instance yet. Your operator sets "
                    "this up as part of connecting your site."),
            }

        rows = [{"fact": "domain kept", "value": domain},
                {"fact": "site answers at", "value": f"https://{domain}/"}]

        site = context.get("site")
        if isinstance(site, dict):
            pages = [p for p in (site.get("pages") or []) if isinstance(p, dict)]
            if pages:
                rows.append({"fact": "pages served", "value": str(len(pages))})
            if site.get("enabled") is not None:
                rows.append({
                    "fact": "text editable in place",
                    "value": "yes" if site.get("enabled") else "not set up",
                })

        resources = context.get("resources")
        types = [t for t in ((resources or {}).get("types") or [])
                 if isinstance(t, dict)] if isinstance(resources, dict) else []
        filed = sum(len(t.get("rows") or []) for t in types)
        if filed:
            rows.append({"fact": "files it draws from", "value": str(filed)})

        return {
            "schema": _SCHEMA,
            "container": "record_table",
            "title": "Domain",
            "count_label": domain,
            "columns": ["fact", "value"],
            "rows": rows,
            "row_count": len(rows),
            "notice": (
                "The domain itself is kept by FND on your behalf. Changing where it "
                "points is an operator action, not one this app performs."),
            "empty_text": "",
        }

    def _resources_pane(self, context: dict[str, Any] | None = None, *,
                        query: dict[str, Any] | None = None) -> dict[str, Any]:
        """This instance's resources, in SUBTABS its own local domain names.

        The operator's instruction: "use subtabs that are derived from artifact typing
        defined in their lcl samras PIM sandbox documents". So the tabs are read from the
        `resource_type` branch of the instance's OWN `pim` local domain — not from the
        shared type tree, which offers twelve types at depth 1 and several of those are
        the operator's. An instance shows the types it owns something of, and adding a
        node in the Domain editor adds a subtab with no code here.

        A NESTED `tabbed` container, the same shape Design uses for Writing and Pages. The
        rows arrive as host facts because both halves are the host's to read: the branch
        lives in the store and the files under `/srv/webapps`, and a tool in the published
        package may reach neither.
        """
        facts = (context or {}).get("resources")
        facts = facts if isinstance(facts, dict) else {}
        types = [t for t in (facts.get("types") or []) if isinstance(t, dict)]
        why_not = _as_text(facts.get("why_not"))
        if not types:
            return {
                "schema": _SCHEMA,
                "container": "record_table",
                "title": "Files",
                "columns": ["name", "kind", "size"],
                "rows": [],
                "row_count": 0,
                "empty_text": why_not or (
                    "This instance's Client Portal domain names no kinds of file yet."),
            }
        panes = []
        for entry in types:
            label = _as_text(entry.get("label")) or "resources"
            rows = [r for r in (entry.get("rows") or []) if isinstance(r, dict)]
            reason = _as_text(entry.get("why_not"))
            panes.append({
                "id": label.lower().replace(" ", "_"),
                # The COUNT in the label. A row of subtabs with no numbers makes
                # somebody open each to find out which has anything in it.
                "label": (f"{label.replace('_', ' ').title()} ({len(rows)})"
                          if rows else label.replace("_", " ").title()),
                "tool_id": f"{self.tool_id}_resources_{label.lower()}",
                "panel_payload": {
                    "schema": _SCHEMA,
                    "container": "record_table",
                    "title": label.replace("_", " ").title(),
                    "count_label": _count(len(rows), "item"),
                    "columns": ["name", "kind", "size", "file"],
                    "rows": rows,
                    "row_count": len(rows),
                    # A type the instance named and holds nothing of still gets its tab.
                    # Dropping it would answer "why is there no Documents tab?" with
                    # silence, when the answer is "you have no documents".
                    "empty_text": reason or f"No {label} are filed for this instance yet.",
                },
            })
        # THE FOLDERS PANE, after the kinds of file (2026-12-08). The types above say what an
        # instance HOLDS; this one is where its folders are made, renamed and moved. It was
        # first, as "Arrangement", and listed "images" and "logos" as two bare rows beside
        # the Images (30) and Logos (4) tabs that already showed them (the design review);
        # Files opens on the files now, and a folder's row says how many it holds.
        held = {_as_text(t.get("label")).lower(): len([r for r in (t.get("rows") or []) if isinstance(r, dict)])
                for t in types}
        panes.append(self._resource_graph_pane(
            facts, query=query, route=_host_route(context, "resources", _RESOURCES_ROUTE), held=held))
        # The tab the reader was on, when the refetch says so (2026-10-11). The pane
        # declared `resource_tab` and answered with its first tab whatever was asked, so
        # every form that posted and refreshed dropped the reader back on the first tab.
        # A folder opened, or New folder pressed, is on the Folders tab whatever else is asked.
        asked = _as_text((query or {}).get(RESOURCE_TAB_QUERY))
        if _as_text((query or {}).get(RESOURCE_NODE_QUERY)):
            asked = panes[-1]["id"]
        return {
            "schema": _SCHEMA,
            "container": "tabbed",
            "title": "Files",
            "active_tab": asked if any(p.get("id") == asked for p in panes) else panes[0]["id"],
            "tab_query_param": RESOURCE_TAB_QUERY,
            # `tabs`, which is what `renderTabbed` reads. Named `panes` first, and the
            # container drew "No tabs to display" over five real subtabs — a payload that
            # is correct in every value and wrong in one key.
            "tabs": panes,
        }

    def _resource_graph_pane(self, facts: dict[str, Any], *,
                             query: dict[str, Any] | None = None,
                             route: str = _RESOURCES_ROUTE,
                             held: dict[str, int] | None = None) -> dict[str, Any]:
        """The instance's resource branch as a tree it can rearrange — and the forms that do it.

        IN A CLIENT'S WORDS (2026-12-08, the owner's design review: "Arrangement, grouping:
        coined words for folders. 'Folders', 'folder', 'New folder'"). A grouping is a
        FOLDER on screen; the door's actions keep the operation's own names below. A folder
        whose name is a kind of file (``held``) says how many files it holds, so the row is
        not a bare repeat of the tab beside it.

        WHAT A ROW IS. A resource entry reads as three lcl ids — its own node address, the
        icon it wears, and the thing it stands for — and a GROUPING is the same row
        denoting nothing: the empty parent with a title that the arrangement is made of.
        `grouping` arrives already derived, so this pane does not carry a second copy of
        that rule.

        The indent is drawn from `parent`, not from a nested payload: `record_table` takes
        flat rows, and nesting the tree here would mean the order and the structure could
        disagree.

        THE DOOR WAS BUILT, 2026-09-01, and the three forms below are the other half of
        it. This paragraph used to read "READ-ONLY UNTIL THE DOOR IS BUILT … drawing them
        before that exists would put buttons in front of a client that answer 404", and
        the reason is kept rather than deleted because it is still the rule these forms
        obey. `/portal/api/v2/pim/resources/<action>` now takes `define_type`,
        `rename_node` and `move_node` behind three checks — the datum-write gate, the
        sign-in, and the branch scope read fresh from the store — and what is drawn here is
        exactly those three actions and nothing that door would answer 404 or 409 to. When
        the graph names no root the branch is unwritable, so the table ships alone: a form
        whose every submission is refused is the same mistake in a newer coat.

        TWO THINGS THE DOOR ENFORCES THAT THESE FORMS RESTATE. The actions keep the
        OPERATION's own names — `add_grouping` was written on the door first and would have
        been DENIED on every request, because `authorize_datum_write` judges the tool that
        DECLARES an action and an undeclared one has no document kind to be measured
        against. And the instance is NOT a field: it is resolved from the sign-in header
        server-side, so there is no msn input here and there must never be one.

        WHICH FIELD MAY DEFAULT. `define_type` names its PARENT and may omit it, so its
        parent select opens on the branch root — a new grouping at the top of the branch is
        the common case. The other two act ON a node, and the node is the row the client
        OPENED (2026-10-16): the door's `node or root` fallback would make an unnamed
        rename rename the branch ROOT, and the root is found by its label — that orphans
        the whole branch from this very tab, permanently and with a 200. So neither form
        exists until a row is open, and then it carries that row's node, fixed.
        """
        graph = (facts or {}).get("graph")
        graph = graph if isinstance(graph, dict) else {}
        nodes = [n for n in (graph.get("nodes") or []) if isinstance(n, dict)]
        why_not = _as_text(graph.get("why_not"))
        root = _as_text(graph.get("root"))

        depth: dict[str, int] = {root: 0}
        # An option label says the PATH, not the bare name. Two groupings may each hold a
        # `logo.svg`, and a picker offering `logo.svg` twice asks the client to guess which
        # row they meant. The table's indent cannot be borrowed for it: a browser collapses
        # leading spaces inside an <option>, so the nesting has to be spelled out.
        trail: dict[str, str] = {}
        parent_of: dict[str, str] = {}
        labels: dict[str, str] = {}
        rows = []
        # Nodes that may TAKE a child. `move_node` refuses a parent that is not a type node
        # or that holds a writing, so offering a filed entry as a destination would be
        # offering a refusal.
        parents: list[dict[str, str]] = []
        for entry in nodes:
            node = _as_text(entry.get("node"))
            parent = _as_text(entry.get("parent"))
            level = depth.get(parent, 0) + 1
            depth[node] = level
            label = _as_text(entry.get("label")) or node
            labels[node] = label
            parent_of[node] = parent
            above = trail.get(parent)
            trail[node] = f"{above} / {label}" if above else label
            rows.append({
                # The indent IS the arrangement, and a client reads it before they read a
                # column. Two spaces per level, in the label itself, because record_table
                # draws text and not a tree.
                "name": ("  " * (level - 1)) + label,
                # WHAT IT IS, in a client's word — never the lcl id it points at
                # (2026-10-16). `1-3-1-1-1` and an icon id `1-1-1-1` were drawn as text on
                # FND's own tab; an address is the software's way of finding a thing, not a
                # fact a client can use. The icon column went with them: an icon is shown
                # as itself or not at all, and this table has no picture of it to show.
                "holds": ((_count(held[label.lower()], "file") if label.lower() in (held or {}) else "folder")
                          if entry.get("grouping")
                          else "document" if _as_text(entry.get("slot"))
                          else "file" if _as_text(entry.get("artifact")) else "—"),
                # The row's way in. Not a column, so never drawn: `row_open.value_key`
                # posts it when the row's name is pressed.
                "node": node,
            })
            if entry.get("grouping"):
                parents.append({"value": node, "label": trail[node]})
        # THE OPEN ROW, if the query names one of THIS branch's nodes. Anything else — a
        # stale link, a node of another branch — opens nothing.
        asked = _as_text((query or {}).get(RESOURCE_NODE_QUERY))
        opened = asked if asked in labels else ""
        adding = asked == NEW_FOLDER and bool(root)
        folders = len(parents)
        loose = len(rows) - folders
        table: dict[str, Any] = {
            "schema": _SCHEMA,
            "container": "record_table",
            "title": "Folders",
            "count_label": (_count(folders, "folder") + (f" and {_count(loose, 'file')}" if loose else "")
                            if folders else _count(loose, "file") if loose else ""),
            "columns": ["name", "holds"],
            "rows": rows,
            "row_count": len(rows),
            "empty_text": why_not or (
                "No folders yet. A folder is one you name (images, logos, memos) and it "
                "holds the files it stands for."),
        }
        forms = self._arrangement_forms(
            root, parents, opened=opened, label=labels.get(opened, ""),
            beneath=self._beneath(opened, parent_of), path=trail.get(opened, ""),
            route=route, adding=adding)
        if root and not opened and not adding:
            # The add form is behind this button; pressing it sets the node param to the
            # word that opens it, and the refetch draws the form.
            table["new_button"] = {"label": "New folder", "param": RESOURCE_NODE_QUERY,
                                   "value": NEW_FOLDER}
        if adding:
            table["back"] = {"label": "Cancel", "param": RESOURCE_NODE_QUERY, "value": ""}
        if rows and root:
            # A ROW OPENS ITS NODE (record_table `row_open`) — the subject of a rename or a
            # move is chosen by pressing it in the list it is read from, not by finding it
            # again in a "Which one" select of the same names.
            table["row_open"] = {"param": RESOURCE_NODE_QUERY, "key": "name",
                                 "value_key": "node", "label": "Open"}
            table["notice"] = "Open a folder or a file to rename it or move it."
        if opened:
            table["back"] = {"label": "Close " + labels[opened], "param": RESOURCE_NODE_QUERY,
                             "value": ""}
        return {
            "id": "arrangement",
            "label": f"Folders ({folders})" if folders else "Folders",
            "tool_id": f"{self.tool_id}_resources_arrangement",
            # A COMPOSITE, not a bare table. The arrangement and the acts on it are one
            # pane, so a client who has just read where a thing sits does not go looking
            # elsewhere for the control that moves it.
            "panel_payload": {
                "schema": _SCHEMA,
                "container": "composite",
                "direction": "column",
                "panes": [{"panel_payload": table}, *forms],
            },
        }

    @staticmethod
    def _beneath(node: str, parent_of: dict[str, str]) -> set[str]:
        """``node`` and everything under it — the destinations a move of it cannot take."""
        if not node:
            return set()
        out = {node}
        grew = True
        while grew:
            grew = False
            for child, parent in parent_of.items():
                if parent in out and child not in out:
                    out.add(child)
                    grew = True
        return out

    def _arrangement_forms(self, root: str, parents: list[dict[str, str]], *,
                           opened: str = "", label: str = "", beneath: set[str] | None = None,
                           path: str = "", route: str = _RESOURCES_ROUTE,
                           adding: bool = False) -> list[dict[str, Any]]:
        """The writes this tab offers — ONE act at a time, chosen by what is open.

        Nothing open: no form (2026-12-08); the table's New folder button opens the one
        form that needs no subject (``adding``), New folder. A row open: the
        two acts ON it, in sequence — Rename, then Move — each naming the node it was
        opened from. Tabs of forms (2026-10-07) were a third level of tabs under Resources
        > Arrangement, and two of the three began by asking "Which one" from a select of
        the same rows the table above it had just drawn (TASK-2026-10-16-002).

        Each posts to `<route>/<action>` under the ACTION's own name, which is the word the
        datum-write gate measures the request against. ``route`` is the host's
        (`routes.resources`): the client door, or in the operator's shell the operator's
        door naming the instance drawn.

        DRAWN ONLY WHERE THEY CAN LAND. No root means the domain names no resource branch
        and the door answers every action 409, so nothing is offered.

        THE SUBJECT IS NEVER A DEFAULT. The door falls back to the branch root when a
        rename or move names no node, and the root is found by its label — so a rename
        that defaulted would rename the branch out from under the tab that reads it. The
        subject is `fixed` from the opened row, and with no row open neither form exists.
        """
        if not root:
            return []
        # The branch root offered by NAME, rather than through the blank "—" option every
        # select carries. `move_node` reads its destination literally and an empty one is
        # refused as out of scope, so "top level" has to be a value a client can pick.
        top = {"value": root, "label": "Top level, not inside a folder"}
        if not opened:
            if not adding:
                return []
            return [{"panel_payload": {
                "schema": _SCHEMA,
                "container": "record_form",
                "title": "New folder",
                "fields": [
                    {"key": "label", "label": "Name",
                     "placeholder": "Images, logos, memos…"},
                    # `node` is the PARENT for this action — the door's own field name for
                    # it, kept so the form and the route cannot drift on what the word means.
                    {"key": "node", "label": "Put it inside", "type": "select",
                     "value": root, "options": [top, *parents]},
                ],
                "submit_label": "Add folder",
                "submit_action": {
                    "route": f"{route}/define_type", "icon": "add",
                    "success_label": "Added",
                },
            }}]
        beneath = beneath or {opened}
        rename = {
            "schema": _SCHEMA,
            "container": "record_form",
            "title": f"Rename {label}",
            "fields": [{"key": "label", "label": "New name", "value": label}],
            "submit_label": "Rename",
            "submit_action": {
                "route": f"{route}/rename_node", "icon": "edit",
                "success_label": "Renamed", "fixed": {"node": opened},
            },
        }
        move = {
            "schema": _SCHEMA,
            "container": "record_form",
            # The PATH, so a node nested two deep says where it is moving FROM.
            "title": f"Move {path or label}",
            "fields": [
                # Not into itself, nor into anything under it: the writer refuses both, so
                # offering them would be offering a refusal.
                {"key": "new_parent", "label": "Into", "type": "select",
                 "value": root, "options": [top, *(p for p in parents
                                                    if p["value"] not in beneath)]},
                # `descendants` has no default at the WRITER, deliberately: "follow" and
                # "promote" produce different trees and it refuses to guess which was
                # meant. Drawing the choice satisfies that rather than dodging it — what
                # the writer refuses is a caller deciding silently, and a labelled select
                # opened on the ordinary meaning of "move" is not silent.
                # Asked second (2026-10-07): the default — the branch moves together — is the
                # answer nearly every time, so this waits behind "More".
                {"key": "descendants", "label": "What goes with it", "type": "select", "secondary": True,
                 "value": "follow", "options": [
                     {"value": "follow",
                      "label": "Everything inside it comes along"},
                     {"value": "promote",
                      "label": "Move it alone — leave what was inside it where it is"},
                 ]},
            ],
            "submit_label": "Move",
            "submit_action": {
                "route": f"{route}/move_node", "icon": "right",
                "success_label": "Moved", "fixed": {"node": opened},
            },
        }
        return [{"panel_payload": rename}, {"panel_payload": move}]

    def _payment_pane(self, context: dict[str, Any], *,
                      query: dict[str, str] | None = None) -> dict[str, Any]:
        """The client's own PayPal: what it has taken, and the form that connects it.

        Operator, 2026-09-01: "make sure the payment tab allows for a user to see
        activity … Configuration of PayPal happens in the utilities port page tab. Each
        client can do this themselves." So this is THEIR money coming in — what FND
        charges them stays on the Grantor card, which is all the old pane could say; it
        returned `rows: []` under every condition.

        THE FORM IS HERE AND NOT ON UTILITIES, and that is a correction rather than a
        preference. Measured 2026-09-02: `/portal/utilities` answers **404 on every
        client vhost** — bpw, tff, cvcc, masonlenehan — because a client vhost proxies
        `/dashboard/`, `/dashboard/profile` and `/portal/static/` and nothing else. A
        form placed there is a form no client can open, and an empty state naming it is
        the "never send a client to a page they cannot reach" defect this file has
        already been fixed for once. PIM is the client's app; the connection lives where
        the person making it is.

        FOUR EMPTY STATES, NOT ONE, and the same empty table under all of them:

        * "we could not read it" (``why_not``);
        * "payment processing is not on your account yet" — nothing to connect, because
          the service has not been turned on;
        * "no processor is connected yet" — and a tab above to do it in;
        * "connected, nothing taken yet".

        ONLY ONE OF THEM NAMES AN ACT THE READER CAN PERFORM, and which one depends on
        facts this method learns LATER — whether the service is on the account, and
        whether this render has a door to post to. So the unconnected text is written
        after `offer_forms`, not before it. It was written before, and the live
        consequence was measured on 2026-10-27 by session srv-c7 on BPW's own dashboard:
        the pane said "Payment processing is not on your account yet. Ask us to add it…"
        and, underneath, "Your PayPal account is not connected yet. Enter your PayPal
        credentials below…" with no form anywhere on the pane. The second sentence
        promised a form the first said could not exist, pointed BELOW at a form that is
        now a sub-tab ABOVE, and named PayPal to a client who might be offered Stripe.
        One pane, two answers, and the wrong one was the one that told them to act.
        """
        fact = context.get("payment")
        fact = fact if isinstance(fact, dict) else {}
        why_not = _as_text(fact.get("why_not"))
        connected = bool(fact.get("connected"))
        environment = _as_text(fact.get("environment"))

        rows = [
            {
                "when": _as_text(line.get("when")) or "—",
                "what": _as_text(line.get("what")) or "—",
                "who": _as_text(line.get("who")) or "—",
                "amount": _as_text(line.get("amount")) or "—",
                "status": _as_text(line.get("status")) or "—",
            }
            for line in (fact.get("payments") or []) if isinstance(line, dict)
        ]
        total = _as_text(fact.get("total"))
        # Only the two answers that depend on nothing else are decided here. The
        # unconnected one is decided below, once `on_the_account` and `offer_forms` are
        # known — see this method's docstring for what it cost to decide it early.
        empty_text = why_not or ("" if not connected
                                 else "Your site has not taken any payments yet.")

        takings = {
            "schema": _SCHEMA,
            "container": "record_table",
            "title": "Payments received",
            "count_label": (f"{_count(len(rows), 'payment')} · {total}"
                            if rows and total else ""),
            "columns": ["when", "what", "who", "amount", "status"],
            "rows": rows,
            "row_count": len(rows),
            "empty_text": empty_text,
            # NOT "your PayPal connection": a client offered Stripe reads that as a
            # service they do not have. The processors a client may connect are declared
            # per processor and drawn as the tabs beside this one, so this line names the
            # relationship and lets the tabs name the vendors.
            "notice": (
                "These are the payments your website has taken through your own payment "
                "connection. What FND charges you is on your Grantor card, on your "
                "Profile page."
            ),
        }

        # WHICH DOOR, the host's to say. The client's own; in the operator's shell, none
        # (2026-10-17): the credential is the client's, and the operator does not enter it
        # for them, so the operator reads what was taken and is offered no form.
        connect_route = _host_route(context, "payment_connect", "/__fnd/pim/payment/connect")
        # The buttons door, alongside the credential door and empty in the operator's render
        # for the same reason: which wallets a client's own checkout offers is the client's
        # decision about their own merchant account.
        #
        # NO DEFAULT, deliberately, and unlike the line above it. `/__fnd/...` is the HOST's
        # prefix and this is the published package — `micyte` may not carry one host's
        # paths, which is what `test_micyte_carries_no_hosting_business` holds it to, and
        # the sibling literal is pre-existing debt that only shrinks. The host names this
        # door (`app._pim_routes`); with no name the methods pane draws READ-ONLY, which is
        # the same fail-closed answer it gives the operator's own render.
        methods_route = _host_route(context, "payment_methods", "")

        processors = [row for row in (fact.get("processors") or [])
                      if isinstance(row, dict)]
        if not processors:
            # A host that supplies no processor list still gets PayPal, which is what this
            # pane drew before 2026-10-26. A pane that went blank because a fact was
            # missing would be a worse answer than the old one.
            processors = [{"processor": "paypal", "label": "PayPal",
                           "connected": connected, "environment": environment,
                           "public_field": "client_id",
                           "public_value": _as_text(fact.get("client_id")),
                           "where": "Find them in PayPal under Developer > Apps and "
                                    "Credentials.",
                           "fields": [
                               {"key": "client_id", "label": "PayPal client ID",
                                "secret": False},
                               {"key": "client_secret", "label": "PayPal secret",
                                "secret": True}],
                           "environments": [
                               {"value": "sandbox",
                                "label": "Sandbox — test payments, no real money"},
                               {"value": "live", "label": "Live — real payments"}]}]

        held_services = {_as_text(line.get("service"))
                         for line in (account_of(context)[0] or [])}
        on_the_account = PAYMENT_SERVICE in held_services

        # NO DOOR, NO FORM. The host names `payment_connect` for the CLIENT's own render
        # and leaves it empty in the operator's, by the operator's 2026-10-17 decision:
        # "the credential is the client's, and the operator does not enter it for them".
        # So a processor tab is offered only where there is somewhere to post it — a form
        # whose submit goes nowhere is the "never send a client to a page they cannot
        # reach" defect wearing a button.
        offer_forms = bool(connect_route) and on_the_account

        asked = _as_text((query or {}).get(PAYMENT_QUERY))
        tab_ids = ["activity"] + ([row["processor"] for row in processors]
                                  if offer_forms else [])
        active = asked if asked in tab_ids else "activity"

        tabs: list[dict[str, Any]] = [{
            "id": "activity", "label": "Activity", "tool_id": "pim_payment_activity",
            "panel_payload": takings,
        }]
        for row in processors if offer_forms else ():
            tabs.append({
                "id": row["processor"],
                "label": _as_text(row.get("label")) or row["processor"],
                "tool_id": f"pim_payment_{row['processor']}",
                # TWO PANES, ONE TAB (2026-10-27). The credential and the buttons it offers
                # are two WRITES — `/payment/connect` and `/payment/methods` — and a
                # `record_form` carries one submit, so putting both in one form would have
                # made switching Venmo on demand the secret again. Stacked in a composite:
                # the connection first, then what it may present.
                "panel_payload": {
                    "schema": _SCHEMA, "container": "composite", "direction": "column",
                    "panes": [
                        {"panel_payload": self._processor_form(row, connect_route)},
                        {"panel_payload": self._processor_methods(row, methods_route)},
                    ],
                },
            })

        if not takings["empty_text"]:
            # THE UNCONNECTED ANSWER, decided here because it depends on both facts above.
            # Each branch names exactly one act, and only an act its reader can perform.
            if not on_the_account:
                # Nothing to connect: the service is not on the account. The next step is
                # the operator's toggle, so asking for it is naming a reachable act — and
                # it is the ONLY thing this state may say. Inviting credentials here is
                # what put two contradicting answers on one pane.
                takings["empty_text"] = (
                    "Payment processing is not on your account yet. Ask us to add it and a "
                    "tab appears here for each processor you can connect — your own PayPal "
                    "or Stripe account, with the money going straight to you."
                )
            elif offer_forms:
                # There IS a form, and it is a sub-tab ABOVE this table rather than
                # something below it. Named by label, so a client offered only Stripe is
                # never pointed at PayPal.
                names = " or ".join(_as_text(row.get("label")) or row["processor"]
                                    for row in processors) or "a processor"
                takings["empty_text"] = (
                    f"No payment processor is connected yet. Open {names} above and enter "
                    "your credentials; the payments your site takes will be listed here."
                )
            else:
                # On the account, and this render has no door — the operator's own view
                # (2026-10-17: "the credential is the client's, and the operator does not
                # enter it for them"). Reporting the state without offering an act is the
                # honest answer, and offering one here would be offering it to the wrong
                # person.
                takings["empty_text"] = (
                    "No payment processor is connected yet. The credentials are the "
                    "client's own, entered from their own dashboard."
                )

        return {"schema": _SCHEMA, "container": "tabbed", "title": "Payment",
                "active_tab": active, "tab_query_param": PAYMENT_QUERY, "tabs": tabs,
                # ALWAYS CONFIGURED, and this is the one tab for which that is true
                # (2026-10-26). The 2026-09-10 rule — "Omit tabs that are not configured;
                # e.g. authoring, payment, and/or newsletter" — stands for every OTHER
                # tab, because a seam FND has not configured is one the client can do
                # nothing about and Home's "Not shown" note names the next step.
                #
                # Payment is the exception because the configurer is the CLIENT. Reporting
                # `configured: connected` omitted the tab until a processor was connected,
                # and the only form that connects one is ON THIS TAB. Home said "Payment —
                # your PayPal account is not connected yet", which states the condition and
                # names no act the reader can perform; the comment this replaces said a
                # client connects "from the operator's onboarding", and there is no such
                # path: the operator's render supplies an empty `payment_connect` route
                # and the operator's own door answers 403 `client_only` by a 2026-09-01
                # decision ("each client can do this themselves").
                #
                # Measured on main 2026-10-26: six of the eight live grantees had no
                # Payment tab at all, and `connect_paypal` had never written a record. This
                # is the same chicken-and-egg the `held` set was emptied for on 2026-09-02,
                # arriving a second time through a different field.
                "configured": True,
                "why_not": ""}

    @staticmethod
    def _processor_form(row: dict[str, Any], connect_route: str) -> dict[str, Any]:
        """One processor's connect form, drawn from what that processor DECLARES.

        The surface does not know what a PayPal credential is or what a Stripe one is —
        it draws the fields the processor named and posts them to one door. A third
        processor is a row in `grantee_payment_runtime.PROCESSORS` and no change here,
        which is `capability_before_surface` applied to a form.

        THE SECRET IS NEVER PRE-FILLED — a secret field carries no value at all, not a
        redacted one. A blank password box on a connected account is the honest control:
        you may replace the key, and you cannot read it back.
        """
        label = _as_text(row.get("label")) or _as_text(row.get("processor"))
        connected = bool(row.get("connected"))
        environment = _as_text(row.get("environment"))
        environments = [e for e in (row.get("environments") or []) if isinstance(e, dict)]
        default_env = environment or (_as_text(environments[0].get("value"))
                                      if environments else "")
        fields: list[dict[str, Any]] = []
        for field in (row.get("fields") or []):
            if not isinstance(field, dict):
                continue
            key, text = _as_text(field.get("key")), _as_text(field.get("label"))
            if field.get("secret"):
                fields.append({
                    "key": key,
                    "label": f"{text} (enter it again to replace it)" if connected else text,
                    "type": "password", "value": ""})
            else:
                fields.append({"key": key, "label": text,
                               "value": _as_text(row.get("public_value"))
                               if key == _as_text(row.get("public_field")) else ""})
        if environments:
            fields.append({
                "key": "environment", "label": f"Which {label} account", "type": "select",
                "value": default_env,
                "options": [{"value": _as_text(e.get("value")),
                             "label": _as_text(e.get("label"))} for e in environments]})
        why_not = _as_text(row.get("why_not"))
        return {
            "schema": _SCHEMA,
            "container": "record_form",
            "title": (f"Your {label} connection" if connected
                      else f"Connect your {label} account"),
            "count_label": (f"Connected · {default_env}" if connected else "Not connected"),
            "fields": fields,
            "submit_label": "Save connection",
            "submit_action": {
                # `/__fnd/pim/...`, the path a client vhost actually proxies, with the
                # PROCESSOR in the body. `/portal/api/` is the operator's and reaches the
                # static site from a client domain.
                "route": connect_route,
                "success_label": "Connected",
                "icon": "link",
                "fixed": {"processor": _as_text(row.get("processor"))},
            },
            "empty_text": why_not,
            "notice": (
                f"These are YOUR {label} credentials, from your own {label} account. FND "
                "does not hold a key on your behalf — your website's checkout is simply "
                f"routed to the account you connect here. {_as_text(row.get('where'))}"
            ).strip(),
        }

    @staticmethod
    def _processor_methods(row: dict[str, Any], methods_route: str) -> dict[str, Any]:
        """Which buttons this processor may offer, and whether they can be switched yet.

        Operator, 2026-10-27: *"I want to enable plugins for users to use Apple Pay, PayPal,
        maybe Venmo or Cash App if they so choose."* They are not processors — Venmo is
        PayPal's own product, Cash App Pay is reached through Stripe, Apple Pay through
        either — so each is a METHOD declared against the processor that carries it
        (`grantee_payment_runtime.METHODS`), and the host hands the carried set down with
        the connection it belongs to. A fifth method is a row in that table and no change
        here.

        TWO STATES, AND THE UNCONNECTED ONE IS STILL DRAWN. A switch that cannot be thrown
        is the fault this tab has had three times, so an unconnected processor shows the
        same list as a TABLE with the reason above it — what you would get, and the one act
        that gets you there — rather than a form whose submit can only be refused. The
        refusal in `set_methods` is the same sentence, so the surface and the writer cannot
        disagree about why.

        THE BASELINE IS NOT A SWITCH. Cards are what connecting a processor does; offering
        to turn them off would describe the UI rather than the checkout.
        """
        label = _as_text(row.get("label")) or _as_text(row.get("processor"))
        rows = [line for line in (row.get("methods") or []) if isinstance(line, dict)]
        offered = [line for line in rows if not line.get("baseline")]
        baseline = [line for line in rows if line.get("baseline")]
        why_not = _as_text(row.get("methods_why_not"))
        base_note = (
            f"{', '.join(_as_text(line.get('label')) for line in baseline)} is always "
            f"offered wherever {label} is connected." if baseline else "")

        def described(line: dict[str, Any]) -> str:
            note = _as_text(line.get("note"))
            needs = _as_text(line.get("needs"))
            tail = " · ".join(part for part in (note, f"Needs {needs}" if needs else "") if part)
            return f"{_as_text(line.get('label'))} — {tail}" if tail else _as_text(line.get("label"))

        if why_not or not methods_route:
            # READ-ONLY, and the reason is the only act named. `why_not` is the host's
            # sentence for an unconnected processor; an empty route is the operator's
            # render, where the decision is not theirs to take.
            return {
                "schema": _SCHEMA,
                "container": "record_table",
                "title": f"What {label} can offer",
                "columns": ["button", "what it is", "what it needs"],
                "rows": [{"button": _as_text(line.get("label")),
                          "what it is": _as_text(line.get("note")) or "—",
                          "what it needs": _as_text(line.get("needs")) or "—"}
                         for line in rows],
                "row_count": len(rows),
                "empty_text": f"{label} offers no extra buttons.",
                "notice": (why_not or (
                    "These are the buttons this connection can offer. The decision is the "
                    "client's own, taken from their own dashboard.")) + (
                    f" {base_note}" if base_note else ""),
            }
        return {
            "schema": _SCHEMA,
            "container": "record_form",
            "title": f"Buttons your {label} checkout offers",
            "count_label": (f"{sum(1 for line in offered if line.get('on'))} of "
                            f"{len(offered)} on" if offered else ""),
            "fields": [{
                "key": "methods",
                "label": "Offer these as well as a card",
                "type": "checkboxes",
                "value": [_as_text(line.get("method")) for line in offered if line.get("on")],
                "options": [{"value": _as_text(line.get("method")),
                             "label": described(line),
                             "group": "Wallets"} for line in offered],
            }] if offered else [],
            "submit_label": "Save buttons",
            "submit_action": {
                "route": methods_route,
                "success_label": "Saved",
                # FROM `MC_ICONS` (portal.js), which is the short list of VERBS a
                # dashboard button may carry — not the sprite's symbol table, which is a
                # different set for a different control. `payment` is in the sprite and
                # not here, so naming it drew a button with no icon at all, which is what
                # the PIM grammar e2e refuses (measured 2026-10-27).
                "icon": "complete",
                "fixed": {"processor": _as_text(row.get("processor"))},
            } if offered else {},
            "empty_text": (f"{label} offers no buttons beyond a card."
                           if not offered else ""),
            "notice": " ".join(part for part in (
                base_note,
                "Switching one on adds its button to your own site's checkout. Where a "
                "button needs a step at the processor, it is named above — we cannot take "
                "that step for you, and the button will not appear until you have.",
            ) if part),
        }

    def _home_pane(self, private_dir: Any, sandbox: str = "",
                   bindings: list[dict[str, Any]] | None = None,
                   context: dict[str, Any] | None = None) -> dict[str, Any]:
        """What this account is, at a glance, and then the detail behind it.

        Operator, 2026-08-28: "the home tab should be a general page about services
        provided and storage used, perhaps also a small analytics overview on a single
        dashboard surface". And 2026-08-29: "the landing tab is not very styled or good
        info".

        Both are fair. It was three stacked tables — services, storage, months — with no
        hierarchy, so the first thing a client saw was a grid of numbers with nothing
        saying which mattered. A table is where you go to CHECK a figure; it is not how
        you learn how the month went.

        So the glance comes first, as tiles: what they pay, how the month is going, what
        their records occupy. Each tile that has somewhere to go carries the tab it opens,
        so "381 people this month" is the way into Analytics rather than a dead number.
        The tables stay underneath, because a glance that cannot be checked is a claim.

        ONE ACCOUNT SECTION (2026-10-26). The plan, the charges, the services and the
        storage read as one section, in that order, with the operator's note under it:
        storage is a meter (`_storage_meter`) rather than a tab, because *"the storage can
        be kept under the same section that shows their instance's account information
        like the plan and charges and services"*. The Tabs list — which tabs this instance
        shows — LEFT this page the same day: *"The landing tab of the PIM application
        should not have the tab toggles, those go under the utilities for configuring
        apps."* The host draws it on Utilities > Apps for the instance in focus
        (`fnd_app/instances/_shared/runtime/pim_features.tabs_pane`); no client surface
        draws it. (Between 2026-10-16 and then, Home said storage as tiles that opened a
        Storage tab holding the table, and embedded the table only where that tab was off.)

        AS DRAWN (2026-12-06, the owner's design handoff, screen 04): Your account (the
        figures), Storage (the meter), Plan (a sentence and its one act), and "Not set up
        yet" last (`build_panel_payload` adds it). Services follow the plan only where an
        account holds any.
        """
        context = context if isinstance(context, dict) else {}
        held, _total, why_not = account_of(context)
        return {
            "schema": _SCHEMA,
            "container": "composite",
            "direction": "column",
            "panes": [
                {"panel_payload": self._glance_tiles(context)},
                # What the account occupies, against what its plan includes.
                {"panel_payload": self._storage_meter(context)},
                # The plan, in a sentence; a free account's one action is on its row
                # ("See plans"), where the host names a door for it.
                {"panel_payload": self._plan_pane(context)},
                # The services, where there is something to say: lines held, or the reason
                # the books could not be read. An account holding none (every free
                # account) drew an empty table headed "Services".
                *([{"panel_payload": self._services_pane(context)}]
                  if held or why_not else []),
            ],
        }

    def _glance_tiles(self, context: dict[str, Any]) -> dict[str, Any]:
        """The four figures worth knowing before reading anything.

        Derived from the same host facts the tables below show, so a tile and the row it
        summarises cannot disagree. A tile with nothing to say is DROPPED rather than
        shown as zero — "0 people" on an instance whose analytics are not connected reads
        as a bad month rather than as an absent seam, and those are opposite situations.
        """
        tiles: list[dict[str, Any]] = []

        # THE DRAWN THREE LEAD (2026-12-06, the owner's design handoff, screen 04):
        # visitors, files, documents, in that order on every account. The two that open a
        # tab stand first, in their boxes; the count stands on the page after them.
        analytics = context.get("analytics")
        months = [m for m in ((analytics or {}).get("months") or [])
                  if isinstance(m, dict)] if isinstance(analytics, dict) else []
        if months:
            latest = sorted(months, key=lambda m: _as_text(m.get("period")))[-1]
            tiles.append({
                "value": _thousands(latest.get("visitors")),
                "label": f"visitors in {_month_name(latest.get('period'))}",
                "tab": "analytics",
            })

        resources = context.get("resources")
        types = [t for t in ((resources or {}).get("types") or [])
                 if isinstance(t, dict)] if isinstance(resources, dict) else []
        filed = sum(len(t.get("rows") or []) for t in types)
        if filed:
            tiles.append({"value": _thousands(filed), "label": "files", "tab": "resources"})

        # STORAGE IS NOT A TILE (2026-12-06): the two that said "website files · — of
        # none" and "records · 59.2% of 200.00 MB" restated the meter that stands
        # directly under the tiles, in its words and without its track.
        storage = context.get("storage")
        storage = storage if isinstance(storage, dict) else {}
        if _as_text(storage.get("documents")):
            tiles.append({"value": _thousands(storage.get("documents")),
                          "label": "documents"})

        held, total, _why = account_of(context)
        # ONLY WHEN SOMETHING IS HELD. `subscription_ledger` totals an empty book to
        # "$0.00", which is a string and therefore true — so an account holding nothing
        # drew "$0.00 per month" as its first tile, against this function's own rule.
        # Measured in a browser on 2026-09-16 on a provisioned test instance.
        #
        # THESE FOUR OPEN NOTHING (2026-12-06). Each named `home` as the tab it opens,
        # which is the tab it stands on; a tile that opens a tab now wears a chevron, and a
        # chevron to the page already open is a control that does nothing. They follow
        # the drawn three: the drawing is of an account that pays nothing and has none.
        if total and held:
            tiles.append({"value": total, "label": "per month"})
        # The label is the rest of a sentence the figure starts ("1 service", "12 trial
        # days left"), so it takes the figure's number: one account read "1 services".
        if held:
            tiles.append({"value": str(len(held)),
                          "label": "service" if len(held) == 1 else "services"})
        facts = plan_of(context)
        if facts["trial"].get("active"):
            left = facts["trial"].get("days_left")
            tiles.append({"value": str(left),
                          "label": "trial day left" if _int(left) == 1 else "trial days left"})
        if facts["balance"]:
            tiles.append({"value": facts["balance"], "label": "balance"})

        return {
            "schema": _SCHEMA,
            "container": "stat_tiles",
            "title": "Your account",
            "tiles": tiles,
        }

    @staticmethod
    def _drawn_without_building(fid: str, *, context: dict[str, Any],
                                email: dict[str, str], site: dict[str, str],
                                answers: Any) -> bool:
        """True when tab ``fid`` is certainly DRAWN, said without building its pane.

        Only a sufficient condition, never the rule: False means "build it and let the pane
        say", which is what every tab did before tabs were deferred. Each yes below is a
        case in which the pane's own `configured` is True on every path through it — a
        test (`test_pim_tabs_are_built_lazily`) holds the two to agreement.
        """
        if fid in ("home", "domain", "resources"):
            # Their panes carry no `configured`, so the hub has always drawn them.
            return True
        if fid == "payment":
            # `_payment_pane` reports `configured: True` on every path since 2026-10-26 —
            # it is the one tab whose own purpose is to configure itself, so it may not be
            # gated on being configured. Saying so HERE is not an optimisation: without it
            # the hub builds the pane just to learn it is drawn, and a built pane is not a
            # deferred one, so Payment arrived unstubbed in the first shell answer and
            # `test_pim_tabs_are_fetched_when_opened` failed on `built == [active]`. The
            # two statements of "is it drawn" have to agree, which is what
            # `test_pim_tabs_are_built_lazily` holds them to.
            return True
        if fid in ("design", "site"):
            # No `configured` of their own either; the hub asks the site seam for them.
            return bool(answers("site_hosting"))
        if fid == "analytics":
            # `_analytics_pane`: drawn when the seam is permitted, the port answers, or
            # there are months to draw. Asked cheapest first; the live summary — the
            # expensive read — is never needed for a yes.
            if site.get("permitted") == "yes" or answers("site_hosting"):
                return True
            facts = context.get("analytics")
            return isinstance(facts, dict) and any(
                isinstance(m, dict) for m in (facts.get("months") or []))
        if fid == "email":
            # `_email_pane`: any adapter that lists is configured (a refusal included);
            # with none, the seam pane's answer is `permitted`.
            if email.get("permitted") == "yes":
                return True
            port = context.get("port")
            if not callable(port):
                return False
            try:
                return hasattr(port("email_provider"), "list_aliases")
            except Exception:
                return False
        if fid == "payment":
            fact = context.get("payment")
            return isinstance(fact, dict) and bool(fact.get("connected"))
        return False

    @engine_handed
    def build_panel_payload(
        self,
        *,
        engine: Engine = None,
        sandbox_id: str = "",
        document_id: str = "",
        datum_address: str = "",
        private_dir: Any = None,
        extra_query: dict[str, Any] | None = None,
        host_context: dict[str, Any] | None = None,
        **_ignored: Any,
    ) -> dict[str, Any]:
        """PIM's tabs. The hub is a TABULAR, which is what makes the package an app.

        ``private_dir`` used to be a plain keyword nothing passed. Every call site —
        `build_tool_panels`, the instrument face, the export route — supplies four
        arguments and none of them is this one, so the seam row rendered
        "bound=no, permitted=no" on an instance where the port was both. The kind of
        wrong answer that is indistinguishable from the true one.

        It now arrives in ``host_context``, which is the declared way for a tool to be
        handed facts only the host holds. The keyword is kept so a direct caller that
        passes it still works, and the context wins when both are present.
        """
        del engine, document_id, datum_address
        context = host_context if isinstance(host_context, dict) else {}
        private_dir = context.get("private_dir", private_dir)
        query = dict(extra_query or {})
        sandbox = _as_text(sandbox_id)

        msn = _as_text(context.get("msn_id"))
        email = seam_state(_config(private_dir), port_id="email_provider",
                           sandbox=sandbox, msn_id=msn, bindings=context.get("bindings"))
        site = seam_state(_config(private_dir), port_id="site_hosting",
                          sandbox=sandbox, msn_id=msn, bindings=context.get("bindings"))

        design = PimDesign()

        # BUILT FROM THE FEATURE TABLE, not from a written-out list, and from ONE pass
        # over it. One source for every instance; what differs per client is which of
        # these is switched on, which services the account holds, and whether the seam
        # each needs is answering. See `FEATURES`.
        #
        # There used to be a SECOND pass here, appending a tab per paid service out of a
        # second map. It consulted the account and not the toggles, so a feature this pass
        # had just skipped for being OFF was re-added by that one: `email` sat in both
        # tables, and `features={"email": False}` on an account holding `user_email` still
        # rendered an Email tab. One table and one pass is why that cannot recur for the
        # next id somebody lists twice — there is no second place to list it.
        enabled = _enabled_features(context, private_dir)
        builders = {
            "home": lambda: self._home_pane(
                private_dir, sandbox, context.get("bindings"), context=context),
            "analytics": lambda: self._analytics_pane(site, context, query=query),
            "donations": lambda: self._donations_pane(context, query=query),
            "email": lambda: self._email_pane(email, context, query=query),
            "design": lambda: design.build_panel_payload(
                sandbox_id=sandbox, extra_query=query, host_context=context),
            "site": lambda: build_site_payload(context, sandbox=sandbox),
            "resources": lambda: self._resources_pane(context, query=query),
            "domain": lambda: self._domain_pane(context),
            "payment": lambda: self._payment_pane(context, query=query),
        }
        # WHAT THE CLIENT PAYS FOR, from the grantor's books — the host's fact, never
        # PIM's to read. A tab whose `held` names a service this account does not carry is
        # not drawn: a client who takes a new service gets its tab, and one who does not
        # is not shown a door to something they do not buy, which is the same rule the
        # gallery follows about apps.
        held, _total, _why = account_of(context)
        held_services = {_as_text(line.get("service")) for line in held}

        def answers(port_id: str) -> bool:
            """Whether the host hands this instance a live adapter for ``port_id`` — the
            same test every seam pane makes, asked here for the two tabs whose builders
            live in `pim_design` and return no `configured` of their own."""
            port = context.get("port")
            if not callable(port):
                return False
            try:
                return port(port_id) is not None
            except Exception:
                return False

        # LAZY TABS (2026-10-16). When the host says it can fetch a tab later
        # (`defer_inactive_tabs`, set only by the shell door), only the ACTIVE tab is
        # built; every other drawn tab goes out as a `deferred` stub that the client's tab
        # strip fills by re-posting with `pim_tab` set. Building every tab for every open
        # was most of the 870-911 ms a client waited for PIM, for panes they mostly never
        # looked at. Without the flag — the export, the instrument face, a direct caller —
        # every tab is built exactly as before.
        defer = bool(context.get("defer_inactive_tabs"))
        asked = _as_text(query.get(TAB_QUERY)) or DEFAULT_TAB

        drawn_features: list[dict[str, Any]] = []
        built: dict[str, Any] = {}
        not_shown: list[dict[str, str]] = []
        for feature in FEATURES:
            fid = feature["id"]
            if not enabled.get(fid, feature["default_on"]):
                # OFF for this instance. Absent entirely — a client who was never given a
                # feature should not be shown a locked door advertising it.
                continue
            unlocked_by = feature["held"]
            if unlocked_by and not held_services.intersection(unlocked_by):
                # NOT HELD. Also absent, and for a different reason the operator may want
                # to state elsewhere: this one is the account's answer, not the toggle's.
                continue
            build = builders.get(fid)
            if build is None:
                continue
            # WHETHER IT IS DRAWN, without building it, when that can be known for sure.
            # Only ever a YES: a tab the probe cannot vouch for is built and the pane
            # decides, exactly as below. So a deferred tab is never one the pane would
            # have hidden, and a hidden one is never hidden on a probe's say-so.
            if defer and fid != asked and self._drawn_without_building(
                    fid, context=context, email=email, site=site, answers=answers):
                drawn_features.append(feature)
                continue
            # ON BUT UNCONFIGURED IS OMITTED (2026-09-10), and the PANE says whether it
            # is: `configured` is the pane's own answer, from the adapter it reached or
            # the fact it was handed — never a second reading of the config here, which
            # is what went dark over answering ports on 2026-08-29. The two panes built
            # elsewhere (`pim_design`) carry no such field, so the site seam is asked for
            # them the way their own builders ask it.
            payload = build()
            configured = payload.get("configured") if isinstance(payload, dict) else None
            if configured is None:
                configured = answers("site_hosting") if fid in ("design", "site") else True
            if fid != "home" and configured is False:
                why = _as_text(payload.get("why_not")) if isinstance(payload, dict) else ""
                # A pane that gave no reason gets the client's sentence, the one every
                # unconnected seam gives. It read "not configured for this instance":
                # the hub's words, on a client's first screen.
                not_shown.append({"id": fid, "tab": feature["label"],
                                  "why": why or "not set up yet — your operator hasn't "
                                                "turned this on"})
                continue
            built[fid] = payload
            drawn_features.append(feature)

        drawn = [feature["id"] for feature in drawn_features]
        active = asked
        if active not in drawn:
            # The default, and then whatever IS drawn. `home` is a feature like any other
            # and an instance may switch it off — which left `active_tab: "home"` naming a
            # tab this payload does not carry, so the shell opened on nothing. Harmless
            # while nothing could write a toggle; `set_pim_features.py` is now that
            # writer, so the unreachable case became a reachable one.
            active = DEFAULT_TAB if DEFAULT_TAB in drawn else (drawn[0] if drawn else "")
        if active and active not in built:
            # The asked-for tab was not drawn, so the one shown instead was probed rather
            # than built. Build it now: the tab on screen is never a stub.
            built[active] = builders[active]()

        panes = []
        for feature in drawn_features:
            fid = feature["id"]
            tool_id = design.tool_id if fid in ("design", "site") else self.tool_id
            # The head it sits under, when it has one (`GROUPS`): the browser's grouping,
            # said beside the id it never replaces.
            group = {"group": feature["group"]} if feature.get("group") else {}
            if fid in built:
                panes.append({"id": fid, "label": feature["label"], "tool_id": tool_id,
                              **group, "panel_payload": built[fid]})
                continue
            panes.append({
                "id": fid, "label": feature["label"], "tool_id": tool_id, **group,
                # A STUB, said as one. The client fetches it by re-posting with
                # `tab_query_param` set to this id; the same door, the same sign-in.
                "deferred": True,
                "panel_payload": {"schema": _SCHEMA, "container": "deferred",
                                  "deferred": True, "tab": fid, "title": feature["label"]},
            })
        if not_shown and panes and panes[0]["id"] == "home" and "home" in built:
            # The work order the old rule kept on every dark tab, kept on the one tab
            # every instance has.
            #
            # A NAME PER ROW (2026-12-06, the owner's design handoff). It was a table,
            # "Not shown · 1 tab not configured", headed "tab | why", under a notice that
            # explained the table. Each row is the tab's name now, and under it the
            # sentence its own pane gives for what would turn it on: the rows' `why`
            # cells were always the client's words (F7, 2026-09-16), and the one that was
            # not (the donations book's, which named a package version) is the client's
            # at its source now, with the operator's work order kept for the operator
            # (`_donations_pane`).
            #
            # SET UP (2026-12-08, the owner's decision 6H): each row asks for its tab the way
            # Home's "Request the upgrade" asks for the base account. The button opens a
            # one-button form under the row that FILES the ask; turning the tab on stays
            # the operator's act. The HOST names the door (`feature_request`); a render it
            # gives no door (the operator's own shell, the phone app, which sells nothing)
            # keeps the rows without the button.
            #
            # ASKED ONCE, IT SAYS SO (2026-12-08, found by pressing it): the page redraws
            # when the ask is filed, and a row that only ever drew the button came back
            # reading as if nothing had been sent. A tab the host says was asked for says
            # the day, on every door, and offers no second button.
            home = panes[0]["panel_payload"]
            asking = _host_route(context, "feature_request", "")

            def row_of(row: dict[str, str]) -> dict[str, Any]:
                drawn: dict[str, Any] = {"text": row["tab"], "strong": True,
                                         "detail": _sentence(row["why"])}
                asked = _asked_on(context, row["id"])
                if asked:
                    drawn["badge"] = {"label": asked, "tone": "neutral"}
                elif asking:
                    drawn["action"] = {"label": "Set up", "reveals": _setup_ask(row, asking)}
                return drawn

            if isinstance(home, dict) and isinstance(home.get("panes"), list):
                home["panes"].append({"panel_payload": {
                    "schema": _SCHEMA, "container": "fact_rows", "title": "Not set up yet",
                    "rows": [row_of(row) for row in not_shown],
                }})

        return {
            "schema": _SCHEMA,
            "container": "tabbed",
            "title": "Client Portal",
            "sandbox_id": sandbox,
            "active_tab": active,
            "tab_query_param": TAB_QUERY,
            # Only the groups something drawn sits under: a head with nothing beneath it
            # is a door to nowhere.
            "groups": [dict(g) for g in GROUPS
                       if any(p.get("group") == g["id"] for p in panes)],
            "tabs": panes,
        }


register(PimOverview())
