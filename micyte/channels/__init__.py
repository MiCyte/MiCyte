"""Hosted channels — an instance's outward-facing resource interfaces.

The third member of the component taxonomy (hosted-channel convention
2026-08-02 §1), beside :mod:`micyte.tools` (surfaces offered against the
document in focus) and :mod:`micyte.automation` (condition-triggered writers):

* a TOOL is engaged by the operator against their own data;
* a ROUTINE runs unattended and writes;
* a CHANNEL is a session surface the OUTSIDE world engages — open (any caller)
  or closed (contract-holding instances) — terminating at a sandbox this
  instance hosts for it.

A channel is deliberately panel-shaped (`build_panel_payload`, same call shape
as a tool) so the operator views their channel through the same overlay the
palette already opens — the internal rendering and the public session serve
one payload from one builder, and the two cannot drift. What a channel is NOT:

* routed — it carries no ``route`` and no surface id; engagement happens from
  the interface search and the rail's channel section, never a bookmark;
* a writer — a channel declares no writes, and the open session routes are
  GET-only by construction (an anonymous request resolves to the operator
  identity, so "no write path exists" is the only safe posture).

The register enforces the taxonomy both ways, exactly as the other two do: a
tool or routine landing here is refused, and the mirror refusals live in
:func:`micyte.tools.register` / :func:`micyte.automation.register`.

The Protocol is ``runtime_checkable`` and :func:`register` isinstance-checks
it, so — the standing trap — a NEW attribute added to the Protocol later
un-registers every channel that lacks it. Grow the contract with ``getattr``
defaults, never with new Protocol members (see ``micyte/tools/_contract.py``).

``alias_fields`` is one such attribute: the values a member gives when they take a place in
an OPEN channel, as ``({"name", "label", "required", "max_length", "hint"}, ...)``. A channel
without it is not one a visitor can join from a profile; the host stores what the fields
name, because the channel itself writes nothing.

``channel_type`` is another (2026-11-12): which of the four kinds of channel app this is —
``assembly``, ``broadcast``, ``community_network``, ``subject_network`` — declared in
:mod:`micyte.channels.types`, or ``""`` for a channel that is not a channel app (a published
protocol surface). :func:`register` refuses a type it does not know, so the vocabulary is
enforced rather than conventional.

``governed_by`` names the application that governs the channel, as ``(tool_id, variant)``;
that app gets a default Channel tab previewing the channel as one of its aliases sees it
(:mod:`micyte.channels.preview`). ``preview_viewers(engine)`` lists the aliases a
preview may stand as, for a channel with a per-viewer reading.
"""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from micyte.engine import Engine

ACCESS_CLASSES = ("open", "closed")


@runtime_checkable
class HostedChannel(Protocol):
    """Protocol every hosted channel implements."""

    channel_id: str
    label: str
    summary: str
    #: "open" (any outside party) or "closed" (contract-gated instances).
    access: str
    #: The channel's own sandbox on the hosting instance (anchor + channel_profile
    #: + sources; the positive kind marker, never inferred).
    sandbox: str
    #: The session's tab vocabulary, in display order.
    tabs: tuple[str, ...]

    def build_panel_payload(
        self,
        *,
        engine: Engine,
        sandbox_id: str,
        document_id: str,
        datum_address: str,
    ) -> dict[str, Any]:
        """Return the session payload (container-dispatched, like a tool panel)."""
        ...


# channel_id -> HostedChannel instance.
CHANNEL_REGISTRY: dict[str, HostedChannel] = {}


def register(channel: HostedChannel) -> HostedChannel:
    """Add a channel to the registry, or raise. Returns the channel for fluent use."""
    if not isinstance(channel, HostedChannel):
        raise TypeError(
            f"register() expected a HostedChannel, got {type(channel).__name__}"
        )
    if hasattr(channel, "tool_id"):
        raise TypeError(
            f"{getattr(channel, 'tool_id', '?')!r} declares tool_id: a surface offered "
            "against the document in focus belongs in micyte.tools. Registering it here "
            "would offer it to the outside world."
        )
    if hasattr(channel, "routine_id"):
        raise TypeError(
            f"{getattr(channel, 'routine_id', '?')!r} declares routine_id: a "
            "condition-triggered writer belongs in micyte.automation. A channel "
            "writes nothing."
        )
    if hasattr(channel, "route"):
        raise TypeError(
            f"{channel.channel_id!r} declares a route: a channel is engaged from the "
            "interface search and the rail, never bookmarked — no route, no surface id "
            "(the 2026-06-05 no-new-root-surfaces ruling)."
        )
    if getattr(channel, "writes", ()):
        raise TypeError(
            f"{channel.channel_id!r} declares writes: a channel is read-only by "
            "construction. Its open sessions carry the operator's identity for an "
            "anonymous caller, so the only safe write path is none."
        )
    if channel.access not in ACCESS_CLASSES:
        raise ValueError(
            f"{channel.channel_id!r} declares access={channel.access!r}; "
            f"expected one of {ACCESS_CLASSES}."
        )
    declared_type = str(getattr(channel, "channel_type", "") or "").strip()
    if declared_type:
        from .types import CHANNEL_TYPES

        if declared_type not in CHANNEL_TYPES:
            raise ValueError(
                f"{channel.channel_id!r} declares channel_type={declared_type!r}; expected "
                f"one of {tuple(CHANNEL_TYPES)}, or \"\" for a channel that is not a channel app."
            )
    CHANNEL_REGISTRY[channel.channel_id] = channel
    return channel


def get(channel_id: str) -> HostedChannel | None:
    """Look up a channel by id, or None when absent."""
    return CHANNEL_REGISTRY.get(channel_id)


def all_channels() -> list[HostedChannel]:
    """Every registered channel, sorted by channel_id for stability."""
    return [CHANNEL_REGISTRY[k] for k in sorted(CHANNEL_REGISTRY)]


def open_channels() -> list[HostedChannel]:
    """The channels any outside party may engage — the public allowlist's source."""
    return [c for c in all_channels() if c.access == "open"]


def channel_ids() -> tuple[str, ...]:
    return tuple(sorted(CHANNEL_REGISTRY))


from . import agnet as _agnet  # noqa: E402,F401  (self-registration)
from . import convention as _convention  # noqa: E402,F401  (self-registration)

# NO CLOSED CHANNEL IS SHIPPED HERE, since 2026-10-04 (TASK-2026-10-02-002 P4).
#
# `grantor` was (2026-08-21): FND's hosting relationship served as a channel — closed
# because it is served per ALIAS, never to the world. Its own docstring calls it "the
# closed channel FND serves its clients through", which is the sentence that moved it:
# this package is published, and a published package carrying one host's client-facing
# channel is the mixing the repo split exists to prevent. It now lives in
# `fnd_app/instances/_shared/grantor/channel.py` and registers into THIS registry from
# there at the host's import time, so the transport, the refusals and the access class
# are unchanged — only where the member is declared.
#
# `county_line_records` was closed too (hosted by FND on behalf of an entity with no
# instance of its own) and was retired 2026-08-04: the instance's posture is one open
# channel until a counterparty exists to engage a closed one. `ACCESS_CLASSES` still
# carries "closed" and `register` still accepts it — the taxonomy is emptied of a member,
# not narrowed. The transport stays proven by `fnd_app/tests/_channel_fixtures.py`,
# which registers its own.
