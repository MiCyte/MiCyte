"""The instance's facts: its apps, its sandboxes, the seams it opens outward, and what fills them.

What the instance's drawing is drawn FROM. The drawing itself has been three things (a canvas
on 2026-11-05, four tiles on 2026-11-17, a graph of discs on 2026-12-11:
`micyte.tools.instance_graph`), and these facts are what stayed:

* the instance's **apps**, each in the sandbox it lives in;
* its **sandboxes**;
* each port an app employs is a **socket**, wearing a **badge** for its kind (a robot for an
  AI provider, a globe for site hosting, an envelope for email, a speech bubble for text
  messages);
* the **providers** that fill sockets, or could;
* its **devices**: the managers and modules seated in its own tree, and what each last said.

A pure function over plain facts, so the drawing is OF the instance rather than a picture of
one: whatever reads the instance (its install record, its bindings, its sandboxes) hands the
facts in, and nothing here touches a store or the network.

A socket says one of three things, and the middle one is the one worth drawing right:

``open``     an app employs the seam and nothing fills it;
``refused``  something fills it and is not yet allowed to act — the correct resting state
             for anything nobody has approved (wiki 92), drawn as waiting, never as a fault;
``working``  filled, and every function it was bound for is allowed.

``static`` draws the same instance with nothing to select: no links, nothing focusable. It is
how an account that cannot change its instance sees it (MiCyte Lite, wiki 99).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from micyte.state_machine.portal_shell.shell_schemas import UTILITIES_GROUPS, sandbox_display_name

SCHEMA = "micyte.instance_diagram.v1"

#: The badge a socket wears, per port type. One badge per KIND of seam, composed onto the one
#: socket shape, rather than one drawing per port.
PORT_BADGES: dict[str, str] = {
    "ai_provider": "robot",
    "site_hosting": "globe",
    "email_provider": "envelope",
    "sms_provider": "speech",
    "payment_instrument": "card",
    "commerce_offering": "tag",
    "package_source": "box",
}

#: The badge for a port type this table does not name yet: a plain socket, never nothing.
#: (It was a plug until 2026-11-18, when the operator's sketch gave the plug to extensions:
#: a port is the socket, an extension is what plugs into it.)
DEFAULT_BADGE = "socket"

SOCKET_OPEN = "open"
SOCKET_REFUSED = "refused"
SOCKET_WORKING = "working"

_STATE_TEXT = {
    SOCKET_OPEN: "nothing fills it yet",
    SOCKET_REFUSED: "waiting to be allowed",
    SOCKET_WORKING: "working",
}


def _text(value: object) -> str:
    return "" if value is None else str(value).strip()


def _ids(values: object) -> list[str]:
    if isinstance(values, str):
        values = [values]
    out: list[str] = []
    for value in values or ():
        token = _text(value)
        if token and token not in out:
            out.append(token)
    return out


def socket_state(bindings: list[Mapping[str, Any]]) -> str:
    """``working`` when a binding of the port may act, ``refused`` when one exists and none
    may, ``open`` when nothing is bound."""
    if not bindings:
        return SOCKET_OPEN
    if any(bool(b.get("authorized")) for b in bindings):
        return SOCKET_WORKING
    return SOCKET_REFUSED


def instance_diagram(
    *,
    msn_id: str,
    title: str = "",
    apps: Iterable[Mapping[str, Any]] = (),
    sandboxes: Iterable[Any] = (),
    bindings: Iterable[Mapping[str, Any]] = (),
    providers: Iterable[Mapping[str, Any]] = (),
    port_labels: Mapping[str, str] | None = None,
    port_order: Iterable[str] = (),
    ports_href: str = "",
    static: bool = False,
    open_group: str = "",
    devices: Iterable[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    """The diagram payload.

    ``apps``       ``{id, label, icon_id, sandbox, employs: [port_id], href}`` per installed app.
    ``sandboxes``  sandbox ids, or ``{id, label, href, shell_request}``: where its tree is,
                   as a link and (optionally) as the request the shell follows in place.
    ``bindings``   ``{port_id, adapter_id, authorized}`` per binding ON THIS INSTANCE.
    ``providers``  ``{id, label, icon_id, ports: [port_id], href}`` per installed extension,
                   ``ports`` being the seams it CAN fill. A binding's ``adapter_id`` names the
                   provider that fills it HERE; the caller resolves it to the provider's id.
    ``port_order`` the build's port types in catalogue order, so sockets keep one order.
    ``ports_href`` where a socket opens: the page a seam is connected and allowed on.
    ``devices``    ``{id, label, rank, sandbox, document, manager, retired, last, filled}``
                   per seated manager or module (`micyte.tools.devices.device_facts`):
                   ``id`` and ``manager`` are addresses in the instance's tree, ``last``
                   is ``[(field, value)]``.

    ``open_group`` which group (`UTILITIES_GROUPS`) the page was asked to draw open;
                   anything else is ``""``, so the payload never names a group no
                   renderer draws.

    Every ``href`` is dropped when ``static``: a static drawing has nothing to open.
    """
    labels = dict(port_labels or {})

    def href(value: object) -> str:
        return "" if static else _text(value)

    app_rows: list[dict[str, Any]] = []
    for app in apps:
        app_id = _text(app.get("id"))
        if not app_id or any(a["id"] == app_id for a in app_rows):
            continue
        app_rows.append({
            "id": app_id,
            "label": _text(app.get("label")) or app_id,
            "icon_id": _text(app.get("icon_id")) or "generic",
            "sandbox": _text(app.get("sandbox")),
            "employs": _ids(app.get("employs")),
            "href": href(app.get("href")),
        })

    sandbox_rows: list[dict[str, Any]] = []
    for sandbox in sandboxes:
        row = sandbox if isinstance(sandbox, Mapping) else {"id": sandbox}
        sandbox_id = _text(row.get("id"))
        if not sandbox_id or any(s["id"] == sandbox_id for s in sandbox_rows):
            continue
        sandbox_rows.append({
            "id": sandbox_id,
            # Its name, as the Docs bar's switch prints it, where the caller gives none: a
            # disc that said `agnet` under a bar that said AgNet was two names for one thing.
            "label": _text(row.get("label")) or sandbox_display_name(sandbox_id),
            "apps": [a["id"] for a in app_rows if a["sandbox"] == sandbox_id],
            "href": href(row.get("href")),
        })
        if isinstance(row.get("shell_request"), Mapping) and sandbox_rows[-1]["href"]:
            sandbox_rows[-1]["shell_request"] = dict(row["shell_request"])
    # An app's sandbox is drawn even when the caller's sandbox list missed it: an app tied
    # to a sandbox the figure does not show would point at nothing.
    for app in app_rows:
        if app["sandbox"] and not any(s["id"] == app["sandbox"] for s in sandbox_rows):
            sandbox_rows.append({"id": app["sandbox"], "label": sandbox_display_name(app["sandbox"]),
                                 "apps": [a["id"] for a in app_rows
                                          if a["sandbox"] == app["sandbox"]],
                                 "href": ""})

    by_port: dict[str, list[Mapping[str, Any]]] = {}
    for binding in bindings:
        port_id = _text(binding.get("port_id"))
        if port_id:
            by_port.setdefault(port_id, []).append(binding)

    # A socket for every seam an app employs or a binding fills, in the build's port order.
    wanted = {port for app in app_rows for port in app["employs"]} | set(by_port)
    order = [p for p in _ids(list(port_order)) if p in wanted]
    order += sorted(wanted - set(order))
    sockets: list[dict[str, Any]] = []
    for port_id in order:
        port_bindings = by_port.get(port_id, [])
        state = socket_state(port_bindings)
        sockets.append({
            "port_id": port_id,
            "label": _text(labels.get(port_id)) or port_id.replace("_", " "),
            "badge": PORT_BADGES.get(port_id, DEFAULT_BADGE),
            "employed_by": [a["id"] for a in app_rows if port_id in a["employs"]],
            "providers": _ids([b.get("adapter_id") for b in port_bindings]),
            "state": state,
            "state_text": _STATE_TEXT[state],
            "href": href(ports_href),
        })

    # PROVIDERS: what fills a socket HERE (a binding names it), and what installed could
    # fill one that is open. Only those two: an extension with nothing to do with this
    # instance's seams is not part of its picture.
    bound_by: dict[str, list[str]] = {}
    for port_id, port_bindings in by_port.items():
        for binding in port_bindings:
            adapter = _text(binding.get("adapter_id"))
            if adapter:
                bound_by.setdefault(adapter, [])
                if port_id not in bound_by[adapter]:
                    bound_by[adapter].append(port_id)
    socket_ids = [s["port_id"] for s in sockets]
    provider_rows: list[dict[str, Any]] = []
    listed: set[str] = set()
    for provider in providers:
        provider_id = _text(provider.get("id"))
        if not provider_id or provider_id in listed:
            continue
        listed.add(provider_id)
        fills = bound_by.get(provider_id, [])
        can_fill = [p for p in _ids(provider.get("ports")) if p in socket_ids and p not in fills]
        if not fills and not can_fill:
            continue
        provider_rows.append({
            "id": provider_id,
            "label": _text(provider.get("label")) or provider_id,
            "icon_id": _text(provider.get("icon_id")) or "generic",
            "fills": fills,
            "can_fill": can_fill,
            "href": href(provider.get("href")),
        })
    # A binding whose adapter the caller could not name is still what fills that socket.
    for adapter, ports in bound_by.items():
        if adapter not in listed:
            provider_rows.append({"id": adapter, "label": adapter, "icon_id": "generic",
                                  "fills": ports, "can_fill": [], "href": ""})

    filled = sum(1 for s in sockets if s["state"] != SOCKET_OPEN)
    return {
        "schema": SCHEMA,
        "static": bool(static),
        "instance": {"msn_id": _text(msn_id), "title": _text(title)},
        "open_group": _text(open_group) if _text(open_group) in UTILITIES_GROUPS else "",
        "apps": app_rows,
        "sandboxes": sandbox_rows,
        "sockets": sockets,
        "providers": provider_rows,
        "devices": _device_rows(devices),
        # The figure's text alternative, and the line a reader of the page gets first.
        "summary": _summary(len(app_rows), len(sandbox_rows), len(sockets), filled),
    }


def _device_rows(devices: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for device in devices:
        if not isinstance(device, Mapping):
            continue
        node = _text(device.get("id"))
        if not node or any(row["id"] == node for row in rows):
            continue
        rows.append({
            "id": node,
            "label": _text(device.get("label")) or node,
            "rank": _text(device.get("rank")),
            "sandbox": _text(device.get("sandbox")),
            "document": _text(device.get("document")),
            "manager": _text(device.get("manager")),
            "retired": bool(device.get("retired")),
            "last": [[_text(field), _text(value)] for field, value in device.get("last") or ()],
            "filled": _text(device.get("filled")),
        })
    return rows


def _count(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def _summary(apps: int, sandboxes: int, sockets: int, filled: int) -> str:
    seams = (f"{_count(sockets, 'seam', 'seams')} opened outward, {filled} filled"
             if sockets else "no seams opened outward")
    return (f"{_count(apps, 'app', 'apps')} in {_count(sandboxes, 'sandbox', 'sandboxes')}; "
            f"{seams}.")


__all__ = [
    "DEFAULT_BADGE",
    "PORT_BADGES",
    "SCHEMA",
    "SOCKET_OPEN",
    "SOCKET_REFUSED",
    "SOCKET_WORKING",
    "instance_diagram",
    "socket_state",
]
