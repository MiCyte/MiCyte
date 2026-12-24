"""The tool-panel loop: every tool a shell asks for, built into a panel it can draw.

``build_panels(engine, tool_ids, ...)`` looks each id up (the tool register, then the
channel register), hands the tool the engine (:func:`micyte.engine.panel_kwargs`), and
wraps a failure so one broken tool never costs the page the others. It is the loop FND's
portal ran as ``build_tool_panels``; a host adds what is its own through three hooks rather
than a second copy of the loop:

``gate(tool_id) -> bool``
    whether this host runs the tool. A refused tool still answers, with the reason, so a
    tool switched off is not mistaken for one that drew nothing.
``finish(payload, *, tool_id, sandbox_id, msn_id) -> payload``
    the host's last word on a payload (FND publishes a map's ground as an asset here).
``host_context`` / ``copy_context``
    facts a tool cannot reach for itself, handed only to tools declaring
    ``wants_host_context``, as ``extra_query`` goes only to tools declaring
    ``wants_surface_query``. ``copy_context`` makes each tool's copy (default: ``dict``).
``lacking(tool_id) -> Lacking | None``
    what the sandbox in focus does not hold of what this app needs there. An app is
    opened on a sandbox it is enabled for; where that sandbox lacks its documents the
    app is not built and its panel says which (:func:`lacking_panel`). Only a host that
    keeps a record of what is installed where can answer, so only such a host passes it.

Which INSTANCE the render is for is entered once, here: the request's ``msn_id`` (or
``msn_filter``), else the instance already in scope.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from micyte.core.instance_scope import active_instance_msn, use_instance
from micyte.engine import Engine, panel_kwargs

Gate = Callable[[str], bool]
Finish = Callable[..., Any]

LACKING_SCHEMA = "micyte.ui.panels.lacking.v1"


@dataclass(frozen=True)
class Lacking:
    """What a sandbox does not hold of what an app needs there.

    ``documents`` are needed, every one. ``any_of`` is a set of which one would do, given
    whole when the sandbox holds none of them, so the reader sees the choice and not one
    name picked for them. ``fields`` are the fields the app writes that the sandbox's anchor
    does not define: no document added to the sandbox changes that, so the sentence sends
    the reader to another sandbox and does not offer to add anything.
    """

    documents: tuple[str, ...] = ()
    any_of: tuple[str, ...] = ()
    fields: tuple[str, ...] = ()

    def __bool__(self) -> bool:
        return bool(self.documents or self.any_of or self.fields)


Lacks = Callable[[str], "Lacking | None"]
#: A host's apps that are no tool of the package: an id, answered its label and what
#: builds the payload its frame is handed, or ``None`` for an id the host keeps no app by.
Apps = Callable[[str], "tuple[str, Callable[[], dict[str, Any]]] | None"]


def _as_text(value: object) -> str:
    return str(value or "").strip()


def _listed(names: Sequence[str]) -> str:
    """The documents by the names the store keeps them under, as a reader lists things."""
    named = [_as_text(name) for name in names]
    if len(named) < 3:
        return " and ".join(named)
    return ", ".join(named[:-1]) + " and " + named[-1]


def lacking_sentence(label: str, sandbox: str, lacking: Lacking) -> str:
    """What the app's surface says on a sandbox that lacks what it needs: which documents,
    which fields, and what to do about it."""
    app, where = _as_text(label) or "This app", _as_text(sandbox) or "this sandbox"
    parts: list[str] = []
    if lacking.documents:
        many = len(lacking.documents) > 1
        parts.append(
            f"{app} reads {_listed(lacking.documents)}, and {where} holds no "
            f"{'documents by those names' if many else 'document by that name'}.")
    if lacking.any_of:
        parts.append(
            f"{'It also' if parts else app} needs one of {_listed(lacking.any_of)}, and "
            f"{where} holds none of them.")
    if lacking.fields:
        many = len(lacking.fields) > 1
        parts.append(
            f"{'It also' if parts else app} writes {_listed(lacking.fields)}, and {where}'s "
            f"anchor defines no {'fields by those names' if many else 'field by that name'}.")
        parts.append(f"No document added to {where} changes what its anchor defines. "
                     f"Open {app} on another sandbox.")
    else:
        parts.append(f"Open {app} on a sandbox that holds them, or add them to {where}.")
    return " ".join(parts)


def lacking_panel(label: str, sandbox: str, lacking: Lacking) -> dict[str, Any]:
    """The panel drawn in the app's place: a table with nothing in it and the sentence.

    Not an ``error``. Nothing failed: the app is enabled for a sandbox that does not hold
    what it reads, which is a state the reader put it in and can take it out of.
    """
    return {
        "container": "record_table", "schema": LACKING_SCHEMA,
        "title": _as_text(label), "columns": [], "rows": [], "row_count": 0,
        "empty_text": lacking_sentence(label, sandbox, lacking),
    }


def build_panels(
    engine: Engine,
    tool_ids: Sequence[str],
    *,
    sandbox_id: str = "",
    document_id: str = "",
    datum_address: str = "",
    surface_query: Mapping[str, Any] | None = None,
    gate: Gate | None = None,
    finish: Finish | None = None,
    host_context: Any = None,
    copy_context: Callable[[Any], Any] | None = None,
    lacking: Lacks | None = None,
    apps: Apps | None = None,
) -> list[dict[str, Any]]:
    """One ``{tool_id, tool_label, panel_payload}`` per id, in order.

    ``apps`` is the host's word for the apps it keeps that are no tool of the package: an
    app that arrived as a file (``micyte.engine.apps``). An id neither register holds is
    asked of it before it is unknown, and is answered ``(label, build)``; ``build()`` is the
    payload the app's frame is handed. A register's id is never asked of it, so an app
    cannot stand in for a tool."""
    panels: list[dict[str, Any]] = []
    if not tool_ids:
        return panels
    # Imported here so the registers fill where a panel is wanted, and so a test that
    # replaces `micyte.tools.get` replaces it for this loop too.
    from micyte.channels import get as _channels_get
    from micyte.tools import get as _tools_get

    extra_query = dict(surface_query) if isinstance(surface_query, Mapping) else {}
    request_msn = (
        _as_text(extra_query.get("msn_id"))
        or _as_text(extra_query.get("msn_filter"))
        or active_instance_msn()
    )
    with use_instance(request_msn):
        for tid in tool_ids:
            tool = _tools_get(tid) or _channels_get(tid)
            if tool is None:
                kept = apps(tid) if apps is not None else None
                if kept is None:
                    panels.append({"tool_id": tid, "tool_label": tid,
                                   "panel_payload": {"error": f"unknown tool: {tid}"}})
                    continue
                label, build = kept
                try:
                    payload = build()
                except Exception as exc:  # an app's failure is its own pane's
                    payload = {"error": f"app failed: {exc}"}
                panels.append({"tool_id": tid, "tool_label": label, "panel_payload": payload})
                continue
            if gate is not None and not gate(tid):
                panels.append({
                    "tool_id": tid,
                    "tool_label": getattr(tool, "label", tid),
                    "panel_payload": {"error": f"tool not enabled on this instance: {tid}"},
                })
                continue
            lacks = lacking(getattr(tool, "tool_id", tid)) if lacking is not None else None
            if lacks:
                # Said before the app is built, and in its place: a tool reading a sandbox
                # that holds none of its documents answers each in its own words (an error
                # line, an empty table), and none of them names the document.
                panels.append({
                    "tool_id": getattr(tool, "tool_id", tid),
                    "tool_label": getattr(tool, "label", tid),
                    "panel_payload": lacking_panel(getattr(tool, "label", tid), sandbox_id, lacks),
                })
                continue
            try:
                kwargs: dict[str, Any] = {
                    **panel_kwargs(tool, engine),
                    "sandbox_id": sandbox_id,
                    "document_id": document_id,
                    "datum_address": datum_address,
                }
                if getattr(tool, "wants_surface_query", False):
                    kwargs["extra_query"] = extra_query
                if getattr(tool, "wants_host_context", False):
                    kwargs["host_context"] = (copy_context or _plain_copy)(host_context)
                payload = tool.build_panel_payload(**kwargs)
                if finish is not None:
                    payload = finish(payload, tool_id=getattr(tool, "tool_id", tid),
                                     sandbox_id=sandbox_id, msn_id=request_msn)
            except Exception as exc:  # one tool's failure is its own pane's, never the page's
                payload = {"error": f"tool failed: {exc}"}
            panels.append({
                "tool_id": getattr(tool, "tool_id", tid),
                "tool_label": getattr(tool, "label", tid),
                "panel_payload": payload,
            })
    return panels


def _plain_copy(context: Any) -> Any:
    return dict(context) if isinstance(context, Mapping) else context


__all__ = ["LACKING_SCHEMA", "Apps", "Lacking", "build_panels", "lacking_panel", "lacking_sentence"]
