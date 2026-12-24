"""The instance as a graph of discs: what it holds at each level, and what a press opens.

The specification is a picture (2026-12-10): the instance in the middle as a house, its parts
around it as dark discs joined to it by thick lines, and the operator's words beside it --
"Selecting the data node opens a similar node surface but with a small home node to go back.
Nodes attached are the sandboxes. Selecting a sandbox should open the redesigned graph node
surface."

So the drawing has LEVELS, and each is the same drawing:

* the first holds the instance and its parts. Data is drawn with the sandboxes it holds,
  because a sandbox is a node of the instance's own tree and the picture draws them there;
* a part's own level holds that part in the middle, a small house that goes back, and what
  the part holds around it: Data its sandboxes, Ports its sockets with what fills each,
  Extensions what is installed with the sockets each fills, Gadgets its applications,
  Settings the pages the host sets the instance on, Devices its managers each with the
  modules it manages.

A LINE IS STRUCTURE: the instance to a part, a part to what it holds. A RELATION is still
said in words, in the overlay a member opens ("Filled by", "Used by", "Lives in"): on
2026-11-17 the operator had the figure drop "all the connector vector lines", which drew
every relation, and that still holds.

A pure function over `micyte.tools.instance_diagram`'s payload, which is the instance's
facts. THE FACTS CARRY THE ADDRESSES: whoever reads the instance writes each address (or
leaves it empty where there is no such page), and nothing here builds or rewrites one. A
disc with nowhere to go is drawn and opens nothing. An address may come with the request
the shell follows in its place (``shell_request``), so a press redraws the page instead of
leaving it; the link is still what a new tab opens.
What a press on a level's disc changes is not an address at all: it is the page's own
``group``, set through the shell, so it means the same on every door.

``static`` (the facts say so) is the same instance with nothing to press: no address, no
overlay, and no disc that goes back -- a level is still drawn where the address names one
(a link elsewhere on the page may lead there), and the page's own bar leads home. The first
level is then drawn with all that every part holds, since a reader who cannot open a part
must be shown what is in it.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from micyte.state_machine.portal_shell.shell_registry import PRIMARY_PAGES
from micyte.state_machine.portal_shell.shell_schemas import (
    UTILITIES_GROUP_QUERY_KEY,
    UTILITIES_GROUPS,
)

from .instance_diagram import SCHEMA as FACTS_SCHEMA
from .instance_diagram import SOCKET_OPEN, SOCKET_REFUSED, SOCKET_WORKING

CONTAINER = "node_graph"
SCHEMA = "micyte.node_graph.v1"

#: How large a disc is drawn. The middle; a part that holds the instance's own things; any
#: other part; what a part holds; and the small disc that goes back.
HUB, LARGE, PART, MEMBER, BACK = "hub", "large", "part", "member", "back"
SIZES = (HUB, LARGE, PART, MEMBER, BACK)

#: The disc in the middle of the first level, and the small one that goes back to it.
HOME = "home"
HOME_LABEL = "Home"
HOME_ICON = "home_line"
INSTANCE_ITEM = "instance"

LEVEL_SETTINGS = "settings"
LEVEL_APPS = "apps"
LEVEL_SANDBOXES = "sandboxes"
LEVEL_EXTENSIONS = "extensions"
LEVEL_PORTS = "ports"
LEVEL_DEVICES = "devices"

MARKETPLACE = "marketplace"
MARKETPLACE_ICON = "marketplace"

#: How many of what Data holds the first level draws. Past it, the last disc says how many
#: more there are and opens Data's own level: seven parts and every sandbox of a large
#: instance do not fit a phone with their names legible, and the level is one press away.
PREVIEW = 3


@dataclass(frozen=True)
class _Part:
    """A part of the instance that has a level of its own."""

    level: str
    label: str
    icon_id: str
    size: str
    one: str
    many: str
    empty: str


#: The parts with a level, by level. Each level is a value of the page's ``group``.
_PARTS: dict[str, _Part] = {part.level: part for part in (
    _Part(LEVEL_SETTINGS, "Settings", "kind_settings", PART, "page", "pages",
          "Nothing to set here."),
    _Part(LEVEL_APPS, "Apps", "gallery", LARGE, "app", "apps",
          "No apps are installed."),
    _Part(LEVEL_SANDBOXES, "Data", "sandbox", LARGE, "sandbox", "sandboxes",
          "No sandboxes yet."),
    _Part(LEVEL_EXTENSIONS, "Extensions", "extensions", PART, "extension", "extensions",
          "No extension fills or could fill a port here."),
    _Part(LEVEL_PORTS, "Ports", "ports", PART, "port", "ports",
          "No ports are opened outward."),
    _Part(LEVEL_DEVICES, "Devices", "devices", PART, "device", "devices",
          "No device is seated in this instance yet."),
)}
if set(_PARTS) != set(UTILITIES_GROUPS):  # pragma: no cover - a declaration that drifted
    raise RuntimeError("a level of the graph and a value of the page's group are one list")


def way_back_to(level: str) -> dict[str, str]:
    """What a page one step inside a level calls the way back to it.

    A sandbox is a disc on Data's level, and its tree is the next drawing in: it draws the
    level it came from as a small disc over its root, the way a level draws the house. The
    name and the glyph are the level's own, stated here once; ``group`` is the value of the
    instance page's ``group`` that opens the level. The address is the host's to build.
    """
    part = _PARTS[level]
    return {"label": part.label, "icon_id": part.icon_id, "group": part.level}

#: THE FIRST LEVEL'S RING, clockwise from the top as the picture has it: the sliders, the
#: four shapes, the database, the mycelium, the person, the chip, the socket. A level's id,
#: or a page's (`PRIMARY_PAGES`).
#:
#: Extensions, which the picture does not draw, stood where the chip is from 2026-12-11 until
#: the chip came (2026-12-12, H4). It is still a level: the side bar's Extensions row opens
#: it, and Ports' level draws each port with what fills it. An eighth disc on the ring could
#: not be seated clean at 320 px with Settings, the Marketplace and three sandboxes.
RING: tuple[str, ...] = (
    LEVEL_SETTINGS, LEVEL_APPS, LEVEL_SANDBOXES, "network", "profile",
    LEVEL_DEVICES, LEVEL_PORTS,
)
#: The two lines the picture draws between parts: the sliders to the four shapes (what is
#: installed is what is set), and the socket to the chip (a device reaches the instance
#: through a port).
CROSS_LINES: tuple[tuple[str, str], ...] = (
    (LEVEL_SETTINGS, LEVEL_APPS),
    (LEVEL_PORTS, LEVEL_DEVICES),
)

_EXTENSION_STATE_TEXT = {
    SOCKET_WORKING: "connected here",
    SOCKET_REFUSED: "waiting to be allowed",
    SOCKET_OPEN: "not connected yet",
}


def _text(value: object) -> str:
    return "" if value is None else str(value).strip()


def _rows(value: object) -> list[Mapping[str, Any]]:
    return [row for row in (value or ()) if isinstance(row, Mapping)]


def _count(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def _key(kind: str, item_id: object) -> str:
    return f"{kind}:{_text(item_id)}"


def app_item(app_id: object) -> str:
    """The key of an application's overlay in ``items``, for a caller adding ``about``."""
    return _key("app", app_id)


def _items(
    diagram: Mapping[str, Any], about: Mapping[str, Iterable[tuple[str, str]]],
) -> dict[str, dict[str, Any]]:
    """What each member's overlay says, by key (``app:<id>``, ``port:<id>``,
    ``extension:<id>``, ``sandbox:<id>``, ``device:<address>``) and the instance's own under
    `INSTANCE_ITEM`.

    A fact is ``{term, refs, none}``: the members it names, each opening in the same
    overlay, or the words for there being none. ``about`` adds facts that are plain text
    (``{term, text}``) to a key: what the host knows of an installed package that the
    figure does not draw."""
    apps, sandboxes = _rows(diagram.get("apps")), _rows(diagram.get("sandboxes"))
    sockets, providers = _rows(diagram.get("sockets")), _rows(diagram.get("providers"))
    items: dict[str, dict[str, Any]] = {}

    def action(label: str, href: object) -> dict[str, str]:
        return {"label": label, "href": _text(href)} if _text(href) else {}

    sandbox_label = {_text(s.get("id")): _text(s.get("label")) or _text(s.get("id"))
                     for s in sandboxes}
    for sandbox in sandboxes:
        held = [_key("app", a.get("id")) for a in apps
                if _text(a.get("sandbox")) == _text(sandbox.get("id"))]
        tally = _count(len(held), "app", "apps")
        items[_key("sandbox", sandbox.get("id"))] = {
            "label": sandbox_label[_text(sandbox.get("id"))], "icon_id": "sandbox",
            "note": tally, "lead": f"Sandbox holding {tally}",
            "facts": [{"term": "Holds", "refs": held, "none": "no apps"}],
            "action": action("Open", sandbox.get("href")),
        }
    for app in apps:
        lives = _text(app.get("sandbox"))
        named = sandbox_label.get(lives, lives)
        items[_key("app", app.get("id"))] = {
            "label": _text(app.get("label")) or _text(app.get("id")),
            "icon_id": _text(app.get("icon_id")) or "generic",
            "note": f"in {named}" if lives else "",
            "lead": "App" + (f" in the {named} sandbox" if lives else ""),
            "facts": [
                {"term": "Lives in", "refs": [_key("sandbox", lives)] if lives else [],
                 "none": "no sandbox named"},
                {"term": "Uses", "refs": [_key("port", p) for p in app.get("employs") or ()],
                 "none": "no ports"},
            ],
            "action": action("Configure", app.get("href")),
        }
    state_of: dict[str, str] = {}
    for socket in sockets:
        port_id = _text(socket.get("port_id"))
        state_of[port_id] = _text(socket.get("state")) or SOCKET_OPEN
        filled = [_key("extension", p) for p in socket.get("providers") or ()]
        could = [_key("extension", p.get("id")) for p in providers
                 if port_id in [_text(c) for c in p.get("can_fill") or ()]]
        items[_key("port", port_id)] = {
            "label": _text(socket.get("label")) or port_id,
            "badge": _text(socket.get("badge")),
            "state": state_of[port_id], "note": _text(socket.get("state_text")),
            "lead": f"Port, {_text(socket.get('state_text'))}",
            "facts": [
                {"term": "Filled by", "refs": filled, "none": "nothing yet"},
                {"term": "Could be filled by", "refs": could,
                 "none": "nothing else installed" if filled else "nothing installed"},
                {"term": "Used by",
                 "refs": [_key("app", a) for a in socket.get("employed_by") or ()],
                 "none": "no app"},
            ],
            "action": action("Manage on Ports", socket.get("href")),
        }
    for provider in providers:
        fills = [_text(p) for p in provider.get("fills") or ()]
        # An extension is as connected as the ports it fills: a binding that waits to be
        # allowed is in `fills` too, so its state is the ports', not "bound" read as working.
        states = {state_of.get(port) for port in fills}
        state = (SOCKET_WORKING if SOCKET_WORKING in states
                 else SOCKET_REFUSED if SOCKET_REFUSED in states else SOCKET_OPEN)
        items[_key("extension", provider.get("id"))] = {
            "label": _text(provider.get("label")) or _text(provider.get("id")),
            "icon_id": _text(provider.get("icon_id")) or "generic",
            "state": state, "note": _EXTENSION_STATE_TEXT[state],
            "lead": f"Extension, {_EXTENSION_STATE_TEXT[state]}",
            "facts": [
                {"term": "Fills here", "refs": [_key("port", p) for p in fills],
                 "none": "nothing yet"},
                {"term": "Could fill",
                 "refs": [_key("port", p) for p in provider.get("can_fill") or ()],
                 "none": "nothing else here"},
            ],
            "action": action("Manage", provider.get("href")),
        }
    devices = [d for d in _rows(diagram.get("devices")) if not d.get("retired")]
    for device in devices:
        node, manager = _text(device.get("id")), _text(device.get("manager"))
        managed = [_key("device", d.get("id")) for d in devices
                   if _text(d.get("manager")) == node]
        where = _text(device.get("sandbox"))
        named = sandbox_label.get(where, where)
        if _text(device.get("rank")) == "manager":
            lead = f"Manager of the {named} sandbox"
            facts = [{"term": "Address", "text": node},
                     {"term": "Manages", "refs": managed, "none": "no module yet"}]
        else:
            said = ", ".join(f"{field} {value}" for field, value in device.get("last") or ())
            keeps = _text(device.get("document"))
            lead = f"Module in {named}" + (f", keeping {keeps}" if keeps else "")
            facts = [{"term": "Address", "text": node},
                     {"term": "Managed by",
                      "refs": [_key("device", manager)] if manager else [],
                      "none": "no manager is seated over it"},
                     {"term": "Last said", "text": said or "nothing yet"}]
            if _text(device.get("filled")):
                facts.append({"term": "Entries filled", "text": _text(device.get("filled"))})
        items[_key("device", node)] = {
            "label": _text(device.get("label")) or node, "icon_id": "devices",
            "lead": lead, "facts": facts, "action": {},
        }
    for key, facts in about.items():
        if key in items:
            items[key]["facts"] = items[key]["facts"] + [
                {"term": _text(term), "text": _text(text)} for term, text in facts
                if _text(term) and _text(text)]
    # A ref names a key; one that names nothing held here (an app whose sandbox the caller
    # never listed is drawn by the facts; a port a binding names and no table does is not)
    # would be a button that opens nothing.
    for item in items.values():
        for fact in item["facts"]:
            if "refs" in fact:
                fact["refs"] = [ref for ref in fact["refs"] if ref in items]
    instance = diagram.get("instance") if isinstance(diagram.get("instance"), Mapping) else {}
    address = _text(instance.get("msn_id"))
    items[INSTANCE_ITEM] = {
        "label": _text(instance.get("title")) or "This instance", "icon_id": HOME_ICON,
        "lead": _text(diagram.get("summary")),
        "facts": [{"term": "Address", "text": address}] if address else [],
        "action": {},
    }
    return items


def instance_graph(
    diagram: Mapping[str, Any] | None,
    *,
    pages: Mapping[str, str] | None = None,
    settings: Iterable[Mapping[str, Any]] = (),
    marketplace: Mapping[str, Any] | None = None,
    about: Mapping[str, Iterable[tuple[str, str]]] | None = None,
    icon_sprite: str = "",
) -> dict[str, Any]:
    """The graph payload, at the level the facts were asked for (``open_group``).

    ``diagram``     `instance_diagram`'s payload: the facts, their addresses, ``static``.
    ``pages``       ``{page_id: href}`` or ``{page_id: {href, shell_request}}`` for the
                    pages drawn as parts (``network``, ``profile``): a page left out is
                    not drawn, one with no address is drawn and opens nothing.
    ``settings``    ``{id, label, href[, shell_request, icon_id]}`` per page the instance
                    is set on. None, and there is no Settings part.
    ``marketplace`` ``{label, href[, shell_request]}``: where a gadget is found and added.
                    Drawn on Gadgets when it has an address.
    ``about``       ``{key: [(term, text)]}``: facts added to a member's overlay.
    ``icon_sprite`` where the browser finds the glyphs the discs name (``icon_id``).

    A level whose part this door does not draw is the first level.
    """
    facts = diagram if isinstance(diagram, Mapping) else {}
    if _text(facts.get("schema")) != FACTS_SCHEMA:
        return _payload(error="No instance to draw.")
    static = bool(facts.get("static"))
    items = _items(facts, dict(about or {}))
    setting_rows = [row for row in _rows(settings) if _text(row.get("id"))]
    market = marketplace if isinstance(marketplace, Mapping) else {}
    market_href = "" if static else _text(market.get("href"))
    page_at = {_text(page): (at if isinstance(at, Mapping) else {"href": at})
               for page, at in (pages or {}).items()}
    page_of = {page.page_id: page for page in PRIMARY_PAGES}

    nodes: list[dict[str, Any]] = []
    lines: list[list[str]] = []

    def node(node_id: str, label: str, size: str, **more: Any) -> str:
        entry = {"id": node_id, "label": label, "size": size}
        entry.update({key: value for key, value in more.items() if value})
        if static:
            for key in ("href", "item", "query"):
                entry.pop(key, None)
        # A request stands in for a link, so it goes where the link goes.
        if not entry.get("href") or not isinstance(entry.get("shell_request"), Mapping):
            entry.pop("shell_request", None)
        nodes.append(entry)
        return node_id

    def at(row: Mapping[str, Any]) -> dict[str, Any]:
        """Where a row is: its link, and the request that stands in for it."""
        return {"href": _text(row.get("href")), "shell_request": row.get("shell_request")}

    def member(node_id: str, key: str, *, press: bool = True, **more: Any) -> str:
        """A disc for an item: its glyph and its state. A press opens the item's overlay,
        unless ``more`` gives it somewhere to go instead."""
        item = items[key]
        fields = {"icon_id": item.get("icon_id"), "badge": item.get("badge"),
                  "state": item.get("state"),
                  "item": key if press and not more.get("href") else ""}
        fields.update(more)
        return node(node_id, item["label"], MEMBER, **fields)

    def said(key: str) -> dict[str, Any]:
        """The words of a member's state. A ring is drawn for a seam that works and for
        one that waits to be allowed, and a ring alone would say it in colour only, so
        those two are written beneath the name (``note``). An open seam has no ring and
        nothing written: its words are read with its name (``hint``) and no more."""
        item = items[key]
        words = _text(item.get("note"))
        lit = item.get("state") in (SOCKET_WORKING, SOCKET_REFUSED)
        return {"note": words if lit else "", "hint": "" if lit else words}

    def holdings(level: str) -> list[tuple[str, dict[str, Any], list[tuple[str, dict[str, Any]]]]]:
        """What a part holds: ``(node id, node fields, [(child id, child fields)])``."""
        if level == LEVEL_SANDBOXES:
            return [(_key("sandbox", s.get("id")),
                     {"key": _key("sandbox", s.get("id")), "icon_id": "", "press": False,
                      **at(s)}, [])
                    for s in _rows(facts.get("sandboxes"))]
        if level == LEVEL_APPS:
            return [(_key("app", a.get("id")), {"key": _key("app", a.get("id"))}, [])
                    for a in _rows(facts.get("apps"))]
        if level == LEVEL_PORTS:
            return [(_key("port", s.get("port_id")),
                     {"key": _key("port", s.get("port_id")),
                      **said(_key("port", s.get("port_id")))},
                     [(f"{_key('port', s.get('port_id'))}/{_key('extension', p)}",
                       {"key": _key("extension", p)})
                      for p in s.get("providers") or () if _key("extension", p) in items])
                    for s in _rows(facts.get("sockets"))]
        if level == LEVEL_DEVICES:
            # A manager with the modules it manages; a module nobody manages on its own.
            live = [d for d in _rows(facts.get("devices")) if not d.get("retired")]
            seated = {_text(d.get("id")) for d in live}
            return [(_key("device", d.get("id")),
                     {"key": _key("device", d.get("id")),
                      "hint": "manager" if _text(d.get("rank")) == "manager" else "module"},
                     [(f"{_key('device', d.get('id'))}/{_key('device', m.get('id'))}",
                       {"key": _key("device", m.get("id"))})
                      for m in live if _text(m.get("manager")) == _text(d.get("id"))])
                    for d in live if _text(d.get("manager")) not in seated]
        if level == LEVEL_EXTENSIONS:
            return [(_key("extension", p.get("id")),
                     {"key": _key("extension", p.get("id")),
                      **said(_key("extension", p.get("id")))},
                     [(f"{_key('extension', p.get('id'))}/{_key('port', port)}",
                       {"key": _key("port", port)})
                      for port in p.get("fills") or () if _key("port", port) in items])
                    for p in _rows(facts.get("providers"))]
        return []

    def held(level: str) -> int:
        if level == LEVEL_DEVICES:
            # Every device, not only those drawn around the chip: a module is a device too.
            return sum(1 for d in _rows(facts.get("devices")) if not d.get("retired"))
        return len(setting_rows) if level == LEVEL_SETTINGS else len(holdings(level))

    def drawn(level: str) -> bool:
        """Settings is a part only where there is something to set."""
        return level != LEVEL_SETTINGS or bool(setting_rows)

    def draw_holdings(parent: str, level: str, *, children: bool, limit: int = 0) -> None:
        rows = holdings(level)
        shown = rows if not limit or len(rows) <= limit else rows[:limit - 1]
        for node_id, fields, kids in shown:
            fields = dict(fields)
            lines.append([parent, member(node_id, fields.pop("key"), **fields)])
            for kid_id, kid in (kids if children else ()):
                lines.append([node_id, member(kid_id, kid["key"])])
        if len(shown) < len(rows):
            part = _PARTS[level]
            lines.append([parent, node(
                f"{level}/more", f"{len(rows) - len(shown)} more", MEMBER,
                query={UTILITIES_GROUP_QUERY_KEY: level},
                hint=_count(len(rows), part.one, part.many))])

    def draw_marketplace(parent: str) -> None:
        if market_href:
            lines.append([parent, node(
                MARKETPLACE, _text(market.get("label")) or "Marketplace", MEMBER,
                icon_id=MARKETPLACE_ICON, **at(market))])

    asked = _text(facts.get("open_group"))
    level = asked if asked in _PARTS and drawn(asked) else ""
    instance = items[INSTANCE_ITEM]
    empty_text = ""
    if not level:
        centre = node(HOME, instance["label"], HUB, icon_id=HOME_ICON, item=INSTANCE_ITEM)
        for ring_id in RING:
            if ring_id in _PARTS:
                if not drawn(ring_id):
                    continue
                part = _PARTS[ring_id]
                node(ring_id, part.label, part.size, icon_id=part.icon_id,
                     query={UTILITIES_GROUP_QUERY_KEY: ring_id},
                     hint=_count(held(ring_id), part.one, part.many))
                lines.append([centre, ring_id])
                if ring_id == LEVEL_APPS:
                    draw_marketplace(ring_id)
                if static and ring_id != LEVEL_SETTINGS:
                    # Nothing can be opened, so everything a part holds is out.
                    draw_holdings(ring_id, ring_id, children=False)
                elif ring_id == LEVEL_SANDBOXES:
                    draw_holdings(ring_id, ring_id, children=False, limit=PREVIEW)
            elif ring_id in page_at and ring_id in page_of:
                page = page_of[ring_id]
                node(ring_id, page.label, PART, icon_id=page.icon_id, **at(page_at[ring_id]))
                lines.append([centre, ring_id])
        ring = {entry["id"] for entry in nodes}
        lines.extend([a, b] for a, b in CROSS_LINES if a in ring and b in ring)
    else:
        part = _PARTS[level]
        centre = node(level, part.label, HUB, icon_id=part.icon_id,
                      hint=_count(held(level), part.one, part.many))
        if not static:
            lines.append([centre, node(
                HOME, HOME_LABEL, BACK, icon_id=HOME_ICON,
                query={UTILITIES_GROUP_QUERY_KEY: ""},
                hint=f"back to {instance['label']}")])
        if level == LEVEL_SETTINGS:
            for row in setting_rows:
                lines.append([centre, node(
                    _key("setting", row.get("id")),
                    _text(row.get("label")) or _text(row.get("id")), MEMBER,
                    icon_id=_text(row.get("icon_id")), **at(row))])
        else:
            draw_holdings(centre, level, children=True)
            if level == LEVEL_APPS:
                draw_marketplace(centre)
        if not held(level):
            empty_text = part.empty

    more: dict[str, Any] = {}
    if empty_text:
        more["empty_text"] = empty_text
    if _text(icon_sprite):
        more["icon_sprite"] = _text(icon_sprite)
    return _payload(
        label=(instance["label"] if not level
               else f"{_PARTS[level].label} of {instance['label']}"),
        summary=_text(facts.get("summary")),
        static=static,
        level=level,
        centre=centre,
        nodes=nodes,
        lines=lines,
        # A static graph opens no overlay, so it carries none.
        items={} if static else items,
        **more,
    )


def _payload(**fields: Any) -> dict[str, Any]:
    """The one shape a graph is sent in, whatever it holds: a graph that could not be
    built is the same shape, empty, with ``error`` saying why."""
    return {
        "container": CONTAINER,
        "schema": SCHEMA,
        "label": "",
        "summary": "",
        "static": True,
        "level": "",
        "centre": "",
        "nodes": [],
        "lines": [],
        "items": {},
        **fields,
    }


__all__ = [
    "BACK",
    "CONTAINER",
    "CROSS_LINES",
    "HOME",
    "HUB",
    "INSTANCE_ITEM",
    "LARGE",
    "MARKETPLACE",
    "MEMBER",
    "PART",
    "PREVIEW",
    "RING",
    "SCHEMA",
    "SIZES",
    "app_item",
    "instance_graph",
]
