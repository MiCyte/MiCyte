"""A host for one machine: the shell, over a store on this disk, with no hosting service.

``create_local_app(engine)`` serves the package's page and files and answers the shell's one
request, so a MiCyte store can be opened in a browser by whoever holds it — the same page,
the same renderers and the same tool panels a hosted portal draws, through the same loop
(``panels.build_panels``) and the same envelope (``envelope.build_portal_runtime_envelope``).

What it draws: the tools, on the system root's page (``SYSTEM_ROOT_ROUTE``,
``/portal/compendium``). ``?tool=<id>`` opens a tool's panel in the workbench; the bare page
lists every tool, each a link to itself. A tool reads
the sandbox ``?sandbox_filter=`` names and the instance ``?msn_filter=`` names.

Over a store that keeps a system tree (one made by ``python -m micyte.ui init``) the bare
page
also draws the instance's own tree, above the tools, and ``?node=<address>`` opens a node of
it: a source's document as tables of what it holds, a sandbox's node as the documents the
sandbox holds, each opened from there (``micyte.ui.instance_page``). A node's card on a
sandbox's own graph says a document opens at the address a hosting portal serves its
reader at (``WORKBENCH_UI_TOOL_ROUTE``); asked for there, this host sends the browser to
that document on the instance's page.

What it does not: sign anyone in, or carry a host's in-page extensions; a front end passed
as ``framed`` draws in an app frame (``micyte.ui.app_frame``). Bind it to the loopback
address, which is what ``python -m micyte.ui`` does.

**Who is answered.** Bound to loopback (``any_host`` false, the default), every route
answers only a request whose ``Host`` names this machine: ``localhost`` or a loopback
address. A page of some other site can be pointed at this port by a name that resolves to
127.0.0.1 (DNS rebinding), and the browser would then let that page read what it is
answered; asked for under that name, it is answered nothing. Bound wider
(``python -m micyte.ui serve --host``), the page reads to whoever reaches the port, and
nothing is written but from this machine.

Two things are written through this host, and nothing else is.

**The call door.** Handed a ``door`` (``micyte.adapters.local_policy.LocalDoor``), it
answers MPI calls at ``/__instance/mpi`` (``micyte.adapters.mpi_http`` is the binding): a
seated party on this machine posts a call with its token, the engine decides it by that
seat's grants, and what it writes is the document at the party's own node. It is off
unless a door is handed in.

**The page, as the instance.** Handed a ``session``
(``micyte.adapters.local_policy.InstanceSession``), it answers the actions a tool's panel
posts (``micyte.engine.actions``: the verbs of a sandbox's tree and of the documents on
it), at the routes the tools already name, ``/portal/api/v2/<family>/<action>``. The
family is how a hosting service files its routes and is not read here: the action is.
Each is decided at the engine's door as the instance's own (``micyte.engine.calls.act``),
and only for a request that carries the key the session issued, as a password the browser
asks for once (``EDIT_ROUTE`` asks for it before anything is edited, and then shows the
page). A page that has not been given it draws the same controls, and each write is
answered with why not. An action this package does not perform is answered the same way,
in a sentence.

**An app's write.** A write the shell makes for a framed app is marked with
``micyte.ui.app_frame.APP_HEADER``. For an app passed as ``apps`` (one served from its
directory, opened on one sandbox: ``micyte.ui.app_dev.DirectoryApp``) this host makes it
when the app's own half allows (``micyte.engine.apps.write_refusal``: the app declares the
write, it names the sandbox the app is opened on, and the record is of a type the app
keeps) and the request carries the key, as every write here does. Any other marked write
is refused: a front end passed as ``framed`` belongs to a hosting service, which judges
its writes by what the instance configured it for, and this host keeps no such
configuration.

Needs Flask (``pip install "micyte[ui]"``); importing this module does not.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any
from urllib.parse import urlencode

from micyte import __version__
from micyte.engine import Engine
from micyte.state_machine.portal_shell import (
    PORTAL_SHELL_ENTRYPOINT_ID,
    PORTAL_SHELL_REGION_WORKBENCH_SCHEMA,
    SYSTEM_ROOT_ROUTE,
    SYSTEM_ROOT_SURFACE_ID,
    build_shell_composition_payload,
)
from micyte.state_machine.portal_shell.icon_sprite import icon_id_or_generic
from micyte.state_machine.portal_shell.shell_schemas import (
    PORTAL_ICON_SPRITE,
    WORKBENCH_UI_TOOL_ROUTE,
)

from . import STATIC_DIR, TEMPLATES_DIR, instance_page
from .app_frame import (
    APP_FRAME_ROUTE,
    APP_HEADER,
    FramedExtension,
    FrameRefused,
    frame_response,
)
from .envelope import (
    PORTAL_REGION_FAMILY_REFLECTIVE_WORKSPACE,
    PORTAL_RUNTIME_ENVELOPE_SCHEMA,
    attach_region_family_contract,
    build_portal_runtime_envelope,
)
from .manifest import build_shell_asset_manifest
from .panels import build_panels
from .policy import shell_policy_headers
from .served import served_static
from .themes import GROUND_THEME, page_themes
from .themes import TENANT as THEME_TENANT

#: The cache-buster on every file the page loads: the files change only with the package.
BUILD_ID = f"micyte-{__version__}"
#: The query keys a local page keeps in its address: which tool or which node of the
#: instance's tree, which sandbox, whose.
KEPT_QUERY = ("tool", instance_page.NODE_PARAM, instance_page.HELD_PARAM, "sandbox_filter",
              "msn_filter")
#: What a link to somewhere else on the page leaves behind: whatever is open now.
_OPEN = ("tool", instance_page.NODE_PARAM, instance_page.HELD_PARAM)
#: The workbench payload a tool host draws (FND's portal names the same schema).
TOOL_HOST_SCHEMA = "mycite.v2.portal.workbench.tool_host.v1"
#: The tools index's own rail cell.
INDEX_ITEM_ID = "tools"
TOOLS_INDEX_SCHEMA = "micyte.ui.local_host.tools.v1"


#: Doors a tool's page may name in its ``routes`` that this host does not serve. A page is
#: not handed one, so it draws no control that asks it. ``view_document`` is the door that
#: answers a document drawn as a panel (the tree editor's View): here a document is opened
#: on the instance's page, which the card's Open does.
NOT_SERVED = ("view_document",)


def _as_text(value: object) -> str:
    return str(value or "").strip()


def _without_unserved_doors(payload: Any, **_about: Any) -> Any:
    """A tool's payload with the doors of :data:`NOT_SERVED` taken out of its ``routes``:
    the last word this host has on every panel (``panels.build_panels``' ``finish``).

    A copy: a tool hands every payload the same table of routes, and the next host to ask
    for one is owed all of it."""
    routes = payload.get("routes") if isinstance(payload, Mapping) else None
    if not isinstance(routes, Mapping) or not any(door in routes for door in NOT_SERVED):
        return payload
    return {**payload, "routes": {name: route for name, route in routes.items()
                                  if name not in NOT_SERVED}}


def _tools() -> list[Any]:
    from micyte.tools import TOOL_REGISTRY

    return sorted(TOOL_REGISTRY.values(), key=lambda tool: _as_text(tool.label).lower())


def _href(query: Mapping[str, str]) -> str:
    kept = {key: query[key] for key in KEPT_QUERY if _as_text(query.get(key))}
    return SYSTEM_ROOT_ROUTE + (f"?{urlencode(kept)}" if kept else "")


def tools_index_panel(query: Mapping[str, str]) -> dict[str, Any]:
    """Every registered tool as a row of a ``record_table`` (a declared container kind,
    ``micyte.ui_contract``), each name a link that opens it with the page's sandbox."""
    rows = [{
        "Tool": {"text": _as_text(tool.label) or tool.tool_id,
                 "href": _href({**query, "tool": tool.tool_id})},
        "About": _as_text(tool.summary),
    } for tool in _tools()]
    return {
        "tool_id": INDEX_ITEM_ID,
        "tool_label": "Tools",
        "panel_payload": {
            "container": "record_table",
            "schema": TOOLS_INDEX_SCHEMA,
            "title": "Registered tools",
            "columns": ["Tool", "About"],
            "rows": rows,
            "row_count": len(rows),
            "filter": True,
        },
    }


def _app_said(app: Any) -> tuple[Any, Any, str]:
    """``(declaration, version, why not)`` for an app served from its directory, read now."""
    from .app_archive import ArchiveRefused
    from .app_version import AppVersionError

    try:
        return app.declaration(), app.version(), ""
    except (ArchiveRefused, AppVersionError, OSError) as exc:
        return None, None, str(exc)


def served_app(apps: Sequence[Any], app_id: str) -> tuple[Any, Any, Any]:
    """``(app, declaration, version)`` for the app this host serves by that id, or three
    ``None``. The id is the declaration's, read now, so a directory is served under the
    id it states today."""
    for app in apps:
        declared, version, _why = _app_said(app)
        if declared is not None and declared.app_id == app_id:
            return app, declared, version
    return None, None, None


def app_panel(engine: Engine, apps: Sequence[Any], app_id: str, *,
              can_write: bool = False) -> tuple[str, Any] | None:
    """What ``build_panels`` is answered for an app served from its directory: its label
    and what builds the payload its frame is handed (``micyte.engine.apps.handed``)."""
    from micyte.engine import apps as kept

    app, declared, version = served_app(apps, app_id)
    if app is None:
        return None
    title = _as_text(app.title) or declared.title or app_id

    def build() -> dict[str, Any]:
        return kept.handed(
            engine.store, sandbox_id=app.sandbox_id, app_id=app_id,
            container=declared.containers[0], records=declared.records, title=title,
            version=version.version, can_write=can_write)

    return title, build


def apps_index_panel(apps: Sequence[Any], query: Mapping[str, str]) -> dict[str, Any]:
    """The apps this host serves from their directories, each a link that opens it; one
    whose files cannot be read says why in place of the link."""
    rows = []
    for app in apps:
        declared, version, why = _app_said(app)
        if declared is None:
            rows.append({"App": _as_text(app.title) or _as_text(app.directory),
                         "Version": "", "About": f"cannot be opened: {why}"})
            continue
        rows.append({
            "App": {"text": _as_text(app.title) or declared.app_id,
                    "href": _href({**{k: v for k, v in query.items() if k not in _OPEN},
                                   "tool": declared.app_id, "sandbox_filter": app.sandbox_id})},
            "Version": version.version, "About": declared.summary})
    return {
        "tool_id": "apps", "tool_label": "Apps",
        "panel_payload": {"container": "record_table", "schema": TOOLS_INDEX_SCHEMA,
                          "title": "Apps served from a directory",
                          "columns": ["App", "Version", "About"], "rows": rows,
                          "row_count": len(rows)},
    }


def activity_items(open_tool: str, query: Mapping[str, str], *,
                   rail: Sequence[str] = ()) -> list[dict[str, Any]]:
    """The index's cell, then one per tool on ``rail`` -- and the open tool's, lit, when the
    rail does not already hold it."""
    from micyte.tools import get as tools_get

    items = [{
        "item_id": INDEX_ITEM_ID, "label": "Tools", "icon_id": icon_id_or_generic("gallery"),
        "href": _href({k: v for k, v in query.items() if k not in _OPEN}),
        "active": not open_tool, "nav_kind": "surface", "nav_behavior": "direct",
    }]
    for tool_id in [*rail, *([open_tool] if open_tool and open_tool not in rail else [])]:
        tool = tools_get(tool_id)
        if tool is None:
            continue
        items.append({
            "item_id": tool_id, "label": _as_text(tool.label) or tool_id,
            "icon_id": icon_id_or_generic(getattr(tool, "icon_id", "")),
            "href": _href({**{k: v for k, v in query.items() if k not in _OPEN},
                           "tool": tool_id}), "active": tool_id == open_tool,
            "nav_kind": "tool", "nav_group": "app", "nav_behavior": "direct",
        })
    return items


def shell_envelope(engine: Engine, request_payload: Mapping[str, Any] | None, *,
                   instance_id: str = "local", rail: Sequence[str] = (),
                   apps: Sequence[Any] = (), can_write: bool = False) -> dict[str, Any]:
    """The envelope for one shell request: the open tool's panel, the open node of the
    instance's tree, or the index (the tree when the store keeps one, then the tools).

    ``apps`` are the apps this host serves from their directories; one is opened by its id
    as a tool is, on its own sandbox whatever the address says, and ``can_write`` tells
    it whether the request carried the key a write needs."""
    payload = request_payload if isinstance(request_payload, Mapping) else {}
    raw_query = payload.get("surface_query")
    query = {key: _as_text(value) for key, value in dict(
        raw_query if isinstance(raw_query, Mapping) else {}).items() if _as_text(value)}
    open_tool = query.get("tool", "")
    if open_tool:
        # One thing is open at a time, and a tool is asked for by name.
        query.pop(instance_page.NODE_PARAM, None)
    open_node = query.get(instance_page.NODE_PARAM, "")
    if open_tool or not open_node:
        # A held document is named beside the sandbox's node that holds it, and nowhere else.
        query.pop(instance_page.HELD_PARAM, None)
    open_held = query.get(instance_page.HELD_PARAM, "")
    elsewhere = {key: value for key, value in query.items() if key not in _OPEN}
    held, why = (None, "") if open_tool else instance_page.load(
        engine, msn_id=query.get("msn_filter", ""))
    if open_tool:
        panels = build_panels(
            engine, [open_tool],
            sandbox_id=query.get("sandbox_filter", ""),
            surface_query={**query, **({"msn_id": query["msn_filter"]}
                                       if query.get("msn_filter") else {})},
            finish=_without_unserved_doors,
            apps=lambda app_id: app_panel(engine, apps, app_id, can_write=can_write))
        title = _as_text(panels[0].get("tool_label")) if panels else open_tool
    elif open_node:
        title, panels = instance_page.node_panels(engine, held, why, open_node, elsewhere,
                                                  _href, document=open_held)
    else:
        panels = [*instance_page.index_panels(engine, held, why, elsewhere, _href),
                  *([apps_index_panel(apps, elsewhere)] if apps else []),
                  tools_index_panel(elsewhere)]
        title = "Tools"
    surface_payload = {
        "schema": TOOL_HOST_SCHEMA,
        "kind": "tool_host",
        "title": title,
        "subtitle": "",
        "tool_ids": [open_tool] if open_tool else [],
        "panels": panels,
        # A document opened from its sandbox's node closes back to that node.
        "chrome": ({"back": {"label": "Close", "href": _href(
            {**elsewhere, instance_page.NODE_PARAM: open_node} if open_held else elsewhere)}}
                   if open_tool or open_node else {}),
    }
    workbench = attach_region_family_contract(
        {"schema": PORTAL_SHELL_REGION_WORKBENCH_SCHEMA, "kind": "tool_host", "title": title,
         "subtitle": "", "visible": True},
        family=PORTAL_REGION_FAMILY_REFLECTIVE_WORKSPACE, surface_id=SYSTEM_ROOT_SURFACE_ID)
    composition = build_shell_composition_payload(
        active_surface_id=SYSTEM_ROOT_SURFACE_ID,
        portal_instance_id=instance_id,
        page_title=title,
        page_subtitle="",
        activity_items=activity_items(open_tool, query, rail=rail),
        workbench=workbench,
        icon_sprite=f"{PORTAL_ICON_SPRITE}?v={BUILD_ID}",
    )
    canonical_query = {key: query[key] for key in KEPT_QUERY if key in query}
    return build_portal_runtime_envelope(
        portal_scope={"scope_id": instance_id, "capabilities": []},
        requested_surface_id=SYSTEM_ROOT_SURFACE_ID,
        surface_id=SYSTEM_ROOT_SURFACE_ID,
        entrypoint_id=PORTAL_SHELL_ENTRYPOINT_ID,
        read_write_posture="read-only",
        reducer_owned=False,
        canonical_route=SYSTEM_ROOT_ROUTE,
        canonical_query=canonical_query,
        canonical_url=_href(canonical_query),
        shell_state=None,
        surface_payload=surface_payload,
        shell_composition=composition,
        warnings=[],
        error=None,
    )


#: Where a browser is asked for the instance's key before anything is edited: it answers
#: with the page once the key is given, and the browser keeps the key for this host.
EDIT_ROUTE = "/edit"
#: What a card's Open is answered when this host's page cannot open what it names.
NOT_OPENED = ("this host opens a document from its instance's own tree, and that tree numbers "
              "no such sandbox, or the sandbox holds no such document")
#: What a write the shell makes for a framed app is answered here (see the module's docstring).
APP_WRITE_REFUSED = ("this host makes no write for that app: it makes the writes of an app it "
                     "serves from a directory, and what any other app may write is judged by "
                     "what an instance configured it for, which this host does not keep")


def create_local_app(engine: Engine | str | None, *, instance_id: str = "local",
                     rail: Sequence[str] = (), framed: Sequence[FramedExtension] = (),
                     door: Any = None, session: Any = None, any_host: bool = False,
                     apps: Sequence[Any] = ()) -> Any:
    """A Flask app serving the shell over ``engine``'s store. ``rail`` names the tools that
    keep a cell on the rail; every tool is reachable from the index whatever it holds.
    ``framed`` are front ends drawn in an app frame, served at ``APP_FRAME_ROUTE``.
    ``apps`` are apps served from their directories (``micyte.ui.app_dev.DirectoryApp``):
    each is framed from its files as they are when asked for, listed on the page, handed
    its records, and its writes are made (see the module's docstring).
    ``door`` proves who sends an MPI call and says what they may do; with none, the host
    answers no call. ``session`` proves that a request is the instance's own page; with
    none, the page writes nothing. ``any_host`` answers a request under any name, for a
    host bound wider than loopback (see the module's docstring)."""
    from flask import (
        Flask,
        abort,
        jsonify,
        make_response,
        redirect,
        render_template,
        request,
        send_from_directory,
    )

    engine = Engine.open(engine)
    if engine.identity()[1] is not None:
        # Before any tool reads a cell: which of this store's sandboxes are numbered as the
        # base is. Without it the registry answers for `system` by its NAME. A store that is
        # not there yet (no version to read) holds no sandbox to claim.
        from micyte.engine import provision

        provision.claim_numbering(engine.store)
    app = Flask(__name__, static_folder=None, template_folder=str(TEMPLATES_DIR))
    framed = tuple(framed)
    apps = tuple(apps)
    manifest = build_shell_asset_manifest(build_id=BUILD_ID, framed=framed)
    icons_dir = STATIC_DIR / "icons"

    def _framed_now() -> tuple[FramedExtension, ...]:
        """What is framed for this request: the host's own, then each app whose directory
        reads as an app now. One that does not is left out, and its row says why."""
        from .app_archive import ArchiveRefused

        now = list(framed)
        for app in apps:
            try:
                now.append(app.extension())
            except (ArchiveRefused, FrameRefused, OSError):
                continue
        return tuple(now)

    def _manifest_now() -> Any:
        if not apps:
            return manifest
        try:
            return build_shell_asset_manifest(build_id=BUILD_ID, framed=_framed_now())
        except FrameRefused:
            # An app that claims a container kind the package draws: the page is served
            # without it, and `python -m micyte.ui app check` says which.
            return manifest

    from micyte.adapters.local_policy import InstanceSession
    from micyte.adapters.mpi_http import (
        ACTION_BODY_MAX,
        CHALLENGE,
        NO_KEY,
        NO_KEY_MADE,
        NOT_THIS_MACHINE,
        answer_action,
        basic_password,
        from_elsewhere,
        names_this_machine,
    )
    from micyte.adapters.mpi_http import passed_on as _passed_on

    if session is None:
        session = InstanceSession()     # no key issued: it proves nothing

    if not any_host:
        @app.before_request
        def _only_this_machine() -> Any:
            if names_this_machine(request.host):
                return None
            if request.path.startswith("/portal/api/"):
                # Answered as the routes there answer a refusal, for a page that reads it.
                return jsonify({"ok": False, "error": NOT_THIS_MACHINE}), 403, {
                    "Cache-Control": "no-store"}
            return (NOT_THIS_MACHINE + "\n", 403,
                    {"Content-Type": "text/plain; charset=utf-8", "Cache-Control": "no-store"})

    @app.get("/")
    def _root() -> Any:
        return redirect(SYSTEM_ROOT_ROUTE)

    @app.get(EDIT_ROUTE)
    def _edit() -> Any:
        """Ask the browser for the key, then show the page. Nothing is written here: it
        is where the key is asked for before a write needs it."""
        elsewhere = from_elsewhere(peer=request.remote_addr or "", host=request.host,
                                   forwarded=_passed_on(request.headers.keys()))
        if elsewhere:
            return elsewhere + "\n", 403, {"Content-Type": "text/plain; charset=utf-8"}
        if session.prove(basic_password(request.headers.get("Authorization", ""))) is None:
            said = NO_KEY if session.issued else NO_KEY_MADE
            headers = {"Content-Type": "text/plain; charset=utf-8", "Cache-Control": "no-store"}
            if session.issued:
                headers["WWW-Authenticate"] = CHALLENGE
            return said + "\n", 401, headers
        kept = [(k, v) for k, v in request.args.items(multi=True)]
        return redirect(SYSTEM_ROOT_ROUTE + (f"?{urlencode(kept)}" if kept else ""))

    @app.post("/portal/api/v2/<family>/<action>")
    def _action(family: str, action: str) -> Any:
        # The length is checked before the body is read, as a call's is.
        length = request.content_length
        if length is None or length > ACTION_BODY_MAX:
            abort(411 if length is None else 413)
        marked = _as_text(request.headers.get(APP_HEADER))
        if marked:
            # The app's half, before the key is asked for: what an app may ask for is no
            # secret, and a write that is not its own is refused whoever holds the key.
            refused = _app_write_refused(marked, family, action,
                                         request.get_data(cache=True))
            if refused:
                return jsonify({"ok": False, "error": refused}), 403, {
                    "Cache-Control": "no-store"}
        status, kind, body = answer_action(
            engine, session, action=action, body=request.get_data(cache=True),
            content_type=request.content_type or "",
            authorization=request.headers.get("Authorization", ""),
            peer=request.remote_addr or "", host=request.host,
            forwarded=_passed_on(request.headers.keys()),
            origin=request.headers.get("Origin", ""))
        answered = make_response(body, status)
        answered.headers["Content-Type"] = kind
        answered.headers["Cache-Control"] = "no-store"
        if status == 401 and session.issued:
            answered.headers["WWW-Authenticate"] = CHALLENGE
        return answered

    def _app_write_refused(app_id: str, family: str, action: str, body: bytes) -> str:
        """Why this host does not make a write the shell marked as ``app_id``'s; ``""``
        when the app's own half allows it."""
        import json

        from micyte.engine import apps as kept

        app, declared, _version = served_app(apps, app_id)
        if app is None:
            return APP_WRITE_REFUSED
        if family != kept.FAMILY:
            return (f"an app's writes are made at {kept.FAMILY}/<action>, and this one was "
                    f"posted to {family}/{action}")
        try:
            posted = json.loads(body.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            posted = None
        if not isinstance(posted, dict):
            return "an app's write is posted as one JSON object"
        return kept.write_refusal(engine.store, sandbox_id=app.sandbox_id, app_id=app_id,
                                  writes=declared.writes, action=action, body=posted)

    if door is not None:
        from micyte.adapters.mpi_http import BODY_MAX, MPI_ROUTE, passed_on
        from micyte.adapters.mpi_http import answer as answer_mpi

        @app.post(MPI_ROUTE)
        def _mpi() -> Any:
            # The length is checked before the body is read: a call is small, and a body
            # that is not is never buffered.
            length = request.content_length
            if length is None or length > BODY_MAX:
                abort(411 if length is None else 413)
            status, kind, body = answer_mpi(
                engine, door, body=request.get_data(cache=False),
                content_type=request.content_type or "",
                authorization=request.headers.get("Authorization", ""),
                peer=request.remote_addr or "", host=request.host,
                forwarded=passed_on(request.headers.keys()),
                origin=request.headers.get("Origin", ""))
            answered = make_response(body, status)
            answered.headers["Content-Type"] = kind
            answered.headers["Cache-Control"] = "no-store"
            return answered

    @app.get("/portal")
    @app.get(SYSTEM_ROOT_ROUTE)
    def _page() -> Any:
        query = {str(k): str(v) for k, v in request.args.items() if str(v).strip()}
        page = make_response(render_template(
            "portal.html",
            default_theme=GROUND_THEME,
            portal_themes=page_themes(engine),
            portal_instance_id=instance_id,
            host_shape="micyte",
            portal_domain=request.host,
            portal_build_id=BUILD_ID,
            bootstrap_shell_request={
                "schema": "mycite.v2.portal.shell.request.v1",
                "requested_surface_id": SYSTEM_ROOT_SURFACE_ID,
                "portal_scope": {"scope_id": instance_id, "capabilities": []},
                **({"surface_query": query} if query else {}),
            },
            runtime_envelope_schema=PORTAL_RUNTIME_ENVELOPE_SCHEMA,
            shell_endpoint="/portal/api/v2/shell",
            shell_asset_manifest=_manifest_now(),
            menubar_tools=[{"tool_id": tool.tool_id, "label": _as_text(tool.label),
                            "summary": _as_text(tool.summary), "route": SYSTEM_ROOT_ROUTE,
                            "kind": "tool"} for tool in _tools()],
            palette_discovery=False,
        ))
        page.headers.update(shell_policy_headers())
        return page

    @app.get(WORKBENCH_UI_TOOL_ROUTE)
    def _open() -> Any:
        """Where a node's card says a document opens. A hosting portal serves its reader at
        this address; this host reads a document on the instance's own page, so the browser
        is sent there: to the document's own address when it has one, else to its sandbox's
        node and the document's name. It reads, and needs no key."""
        held, _why = instance_page.load(engine, msn_id=_as_text(request.args.get("msn_filter")))
        where = instance_page.opening(
            engine, held, sandbox=_as_text(request.args.get("sandbox_filter")),
            document_id=_as_text(request.args.get("document")))
        if where is None:
            return (NOT_OPENED + "\n", 404,
                    {"Content-Type": "text/plain; charset=utf-8", "Cache-Control": "no-store"})
        return redirect(_href(where))

    @app.get("/portal/static/<path:filename>")
    def _static(filename: str) -> Any:
        return served_static(STATIC_DIR, filename)

    @app.get("/assets/icons/<name>")
    def _icon(name: str) -> Any:
        if "/" in name or not name.endswith(".svg"):
            abort(404)
        return send_from_directory(icons_dir, name)

    def _version_refusals(version: Any) -> list[str]:
        """What this host holds against an app's ``app.json``: its surface, its engine, and the
        archetypes its store's library holds."""
        from .. import __version__
        from .app_version import version_refusals

        held: dict[str, str] = {}
        if version.archetypes:
            try:
                library = engine.store.read_documents_by_sandbox(tenant_id=THEME_TENANT,
                                                                 sandbox="archetype")
                held = {str(d.canonical_name): str(d.document_id).rsplit(".", 1)[-1]
                        for d in library if not getattr(d, "is_anchor", False)}
            except Exception:  # an unreadable library holds nothing an app could be pinned to
                held = {}
        return version_refusals(version, held_archetypes=held,
                                ui_surfaces=(PORTAL_RUNTIME_ENVELOPE_SCHEMA,), engine=__version__)

    @app.get(f"{APP_FRAME_ROUTE}/<extension_id>")
    def _app_frame(extension_id: str) -> Any:
        status, body, headers = frame_response(_framed_now(), extension_id,
                                               refusals=_version_refusals)
        return body, status, headers

    @app.post("/portal/api/v2/shell")
    def _shell() -> Any:
        # An app is told whether THIS browser could write: whether it sent the key, as
        # it does for every request once it was given it at EDIT_ROUTE.
        keyed = bool(apps) and session.prove(
            basic_password(request.headers.get("Authorization", ""))) is not None
        return jsonify(shell_envelope(engine, request.get_json(silent=True),
                                      instance_id=instance_id, rail=rail, apps=apps,
                                      can_write=keyed))

    return app


__all__ = ["APP_WRITE_REFUSED", "BUILD_ID", "EDIT_ROUTE", "NOT_OPENED", "TOOL_HOST_SCHEMA",
           "activity_items", "app_panel", "apps_index_panel", "create_local_app", "served_app",
           "shell_envelope", "tools_index_panel"]
