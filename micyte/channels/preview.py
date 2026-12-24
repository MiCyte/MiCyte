"""The default CHANNEL tab: what an alias of a governed channel sees, drawn in a window.

Operator, 2026-11-11: channel interfaces *"should be a defaulted 'channel' tab under any
governing channel application"*, and the preview should show what a member's *"alias profile
interface would see … from within a window provided inside that preview tab"*. A channel names
the app that governs it (``governed_by = (tool_id, variant)``); every declared app finds the
channels it governs here and draws this pane as a Channel tab, so no app declares the tab and
none can forget it.

THE SESSION IS THE CHANNEL'S OWN. The window holds exactly what the channel's
``build_panel_payload`` returns for the chosen alias — the builder the member's own door calls —
drawn by that payload's own container renderer. A preview built by a second builder would be a
picture of the interface, not the interface, and the two would drift.

READ-ONLY BY CONSTRUCTION. A channel declares no writes, but a viewer payload may NAME a door
the member's own page posts to (``services_door``). A preview is the governor looking, not the
member acting, so every ``*_door`` key is removed before the window is drawn and the payload
says it is a preview.
"""

from __future__ import annotations

from typing import Any

from micyte.core.datum_ops.datum_resolve import as_text
from micyte.engine import Engine, as_engine, panel_kwargs

from . import all_channels
from .types import type_of

CONTAINER = "channel_preview"
#: The surface params the tab reads: which governed channel (when an app governs more than
#: one) and which alias the window stands as.
CHANNEL_PARAM = "channel_preview"
VIEWER_PARAM = "channel_viewer"


def channels_governed_by(tool_id: str, variant: str = "") -> list[Any]:
    """The registered channels whose ``governed_by`` names this app (and configuration).

    Read at request time, not import time: a host registers its own channels after
    :mod:`micyte` loads, and a list taken at import would miss every one of them.
    """
    wanted = (as_text(tool_id), as_text(variant))
    out = []
    for channel in all_channels():
        governed = getattr(channel, "governed_by", ()) or ()
        if isinstance(governed, str):
            governed = (governed, "")
        pair = (as_text(governed[0]) if len(governed) > 0 else "",
                as_text(governed[1]) if len(governed) > 1 else "")
        if pair[0] and pair[0] == wanted[0] and (not pair[1] or pair[1] == wanted[1]):
            out.append(channel)
    return out


def without_doors(value: Any) -> Any:
    """``value`` with every ``*_door`` key removed, at any depth."""
    if isinstance(value, dict):
        return {k: without_doors(v) for k, v in value.items() if not str(k).endswith("_door")}
    if isinstance(value, list):
        return [without_doors(v) for v in value]
    return value


def _viewers(channel: Any, engine: Engine) -> list[dict[str, str]]:
    engine = as_engine(engine)
    lister = getattr(channel, "preview_viewers", None)
    if not callable(lister) or not engine.configured:
        return []
    try:
        listed = lister(engine)
    except Exception:
        return []
    return [{"value": as_text(msn), "label": as_text(label) or as_text(msn)}
            for msn, label in listed or () if as_text(msn)]


def session_for(channel: Any, *, engine: Engine, viewer_msn: str = "",
                extra_query: dict[str, Any] | None = None) -> dict[str, Any]:
    """The channel's own session, by the same call shape the session routes use."""
    engine = as_engine(engine)
    kwargs: dict[str, Any] = {**panel_kwargs(channel, engine),
                              "sandbox_id": as_text(getattr(channel, "sandbox", "")),
                              "document_id": "", "datum_address": ""}
    if getattr(channel, "wants_surface_query", False):
        kwargs["extra_query"] = dict(extra_query or {})
    if viewer_msn and getattr(channel, "wants_viewer_identity", False):
        kwargs["viewer_msn"] = viewer_msn
    return channel.build_panel_payload(**kwargs)


def channel_preview(channels: list[Any], context: dict[str, Any]) -> dict[str, Any]:
    """The Channel tab's payload for the channels an app governs."""
    query = dict(context.get("query") or {})
    engine = as_engine(context.get("engine") or context.get("authority_db_file"))
    schema = as_text(context.get("schema"))
    payload: dict[str, Any] = {"schema": schema, "container": CONTAINER, "title": "Channel",
                               "channel_param": CHANNEL_PARAM, "viewer_param": VIEWER_PARAM}
    if not channels:
        payload["empty_text"] = "This application governs no channel."
        return payload
    asked = as_text(query.get(CHANNEL_PARAM))
    channel = next((c for c in channels if c.channel_id == asked), channels[0])
    kind = type_of(channel)
    payload["channel"] = {
        "channel_id": channel.channel_id, "label": as_text(getattr(channel, "label", "")),
        "summary": as_text(getattr(channel, "summary", "")),
        "access": as_text(getattr(channel, "access", "")),
        "type": kind.to_dict() if kind is not None else None,
    }
    if len(channels) > 1:
        payload["channels"] = [{"value": c.channel_id, "label": as_text(getattr(c, "label", "")),
                                "current": c is channel} for c in channels]
    viewers = _viewers(channel, engine)
    viewer = ""
    if getattr(channel, "wants_viewer_identity", False):
        wanted = as_text(query.get(VIEWER_PARAM))
        viewer = next((v["value"] for v in viewers if v["value"] == wanted),
                      viewers[0]["value"] if viewers else "")
        payload["viewers"] = {"current": viewer, "options": viewers}
        if not viewer:
            payload["empty_text"] = (f"{payload['channel']['label']} holds no member yet, so "
                                     "there is nobody to preview it as.")
            return payload
    label = next((v["label"] for v in viewers if v["value"] == viewer), "")
    try:
        session = session_for(channel, engine=engine, viewer_msn=viewer,
                              extra_query=query)
    except Exception as exc:  # pragma: no cover - a builder's own fault, stated
        session = {"error": f"the {channel.channel_id} session could not be built ({type(exc).__name__})"}
    payload["window"] = {
        "title": (f"What {label} sees" if label else
                  f"What a visitor to {payload['channel']['label']} sees"),
        "note": ("A preview: the member's own interface, built the way their door builds it. "
                 "Its controls belong to the member and do nothing here."),
        "session": {**without_doors(session), "preview": True},
    }
    return payload


__all__ = ["CHANNEL_PARAM", "CONTAINER", "VIEWER_PARAM", "channel_preview",
           "channels_governed_by", "session_for", "without_doors"]
