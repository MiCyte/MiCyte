"""The app frame: a front end that is not the host's own draws in an opaque-origin frame.

A host's own renderers load INTO the shell's page (``ShellExtension``) with everything the page
can do. A front end from anyone else (a third party's app) is a :class:`FramedExtension`
instead: the shell draws each of its containers in an ``<iframe sandbox="allow-scripts">``
(never ``allow-same-origin``, so its origin is opaque: no cookie, no storage, no reach into the
page), loaded from a frame document the host serves at ``APP_FRAME_ROUTE/<extension_id>`` with
its own policy (:func:`frame_headers`).

The frame document carries its scripts and stylesheet INLINE, allowed by a nonce minted per
response. Files would not load: a request the opaque frame makes for a subresource is
cross-site, so it carries no session cookie, and a host behind a sign-in proxy would answer it
with the sign-in page. The frame's policy allows no request at all (``connect-src 'none'``,
``default-src 'none'``): an app draws from what it is handed.

The frame and the shell speak over ``postMessage`` (``v2_portal_app_bridge.js``), only in these
verbs, and each side checks ``event.source``:

* the frame sends ``ready``; the shell answers ``payload``: the panel payload the server built
  for the tool, which is what the tool declared it reads;
* the frame may send ``resize`` (its height) and ``open`` (a path on the shell's own origin);
* the frame may send ``write`` ``{id, path, body}``; the shell answers ``written``
  ``{id, ok, status, result}``;
  anything else is ignored.

WRITING (the operator, 2026-11-26): "apps should be able to write, apps are configured for use
of ports ... sandboxes, etc." The frame still makes no request of its own: the shell makes it,
to one of the host's write routes (``APP_WRITE_PREFIX`` + a path the extension declares in
``writes``), and marks it with ``APP_HEADER``. The host refuses a marked write unless ALL of
these hold (:func:`write_refusal` for the first two, the host's own write gate for the rest):

* the extension declares the path;
* the sandbox is one this instance configured the app for (its install records);
* the action is declared by one of the app's own package's tools — what the operator was shown
  before installing it;
* the person signed in may make that write themselves.

So an app can never write more than the person using it could, nor anywhere the instance did
not configure it for. Declaring is not approving: the configuration is the instance's, never
the app's own claim. What a frame is handed it can still carry away by navigating itself, so a
payload holds only what the tool's declaration reads.

Every framed app carries its one version file, ``app.json`` (:mod:`micyte.ui.app_version`).
The host refuses to frame an app whose file is missing, unreadable, or pinned to archetypes,
a surface or an engine this host does not hold, and the refusal names each difference.
"""

from __future__ import annotations

import re
import secrets
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from html import escape
from pathlib import Path
from typing import Any

from . import STATIC_DIR
from .app_version import AppVersionError, read_app_version

#: Where a host serves a framed extension's frame document.
APP_FRAME_ROUTE = "/portal/app-frame"
#: Both halves of the bridge; the shell loads it as the ``app_bridge`` module, the frame inlines it.
BRIDGE_SCRIPT = "v2_portal_app_bridge.js"
#: Where the host's write routes live; an extension's ``writes`` are paths under it.
APP_WRITE_PREFIX = "/portal/api/v2/"
#: The mark the shell puts on a write it makes for an app: the extension's id.
APP_HEADER = "X-MyCite-App"
_EXTENSION_ID = re.compile(r"[a-z][a-z0-9_]{0,63}")
_WRITE_PATH = re.compile(r"[a-z][a-z0-9_]{0,63}/[a-z][a-z0-9_]{0,63}")
_CLOSES = {".js": re.compile(r"</script", re.IGNORECASE), ".css": re.compile(r"</style", re.IGNORECASE)}


class FrameRefused(ValueError):
    """A framed extension that cannot be framed, named with the reason."""


@dataclass(frozen=True)
class FramedExtension:
    """A front end the shell draws in an app frame, never in its own page.

    ``containers`` are the container kinds it draws; ``script`` (and ``stylesheet``) are files
    in ``directory``, beside its ``app.json``. The script registers a renderer per container with
    ``MyCiteApp.register(container, function (payload, mount) {...})``.

    ``package_id`` is the package it belongs to: the instance's install records for that package
    say which sandboxes it is configured for, and its tools say which actions it declares.
    ``writes`` are the write routes it uses, as ``family/action`` under ``APP_WRITE_PREFIX``.
    """

    extension_id: str
    label: str
    containers: tuple[str, ...]
    directory: str
    script: str
    stylesheet: str = ""
    package_id: str = ""
    writes: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not _EXTENSION_ID.fullmatch(self.extension_id):
            raise FrameRefused(f"extension id {self.extension_id!r} is not [a-z][a-z0-9_]*")
        if not self.containers:
            raise FrameRefused(f"framed extension {self.extension_id!r} draws no container")
        bad = [w for w in self.writes if not _WRITE_PATH.fullmatch(str(w))]
        if bad:
            raise FrameRefused(f"framed extension {self.extension_id!r} writes {bad[0]!r}, "
                               "which is not family/action")
        if self.writes and not self.package_id:
            raise FrameRefused(f"framed extension {self.extension_id!r} writes but names no "
                               "package: nothing would say where it is configured to write")


def find(extensions: Sequence[FramedExtension], extension_id: str) -> FramedExtension | None:
    return next((e for e in extensions if e.extension_id == extension_id), None)


_FRAME_ROUTE = re.compile(r"(/[A-Za-z0-9_.-]+)+")


def frame_url(extension: FramedExtension, build_id: str = "", *,
              route: str = APP_FRAME_ROUTE) -> str:
    return f"{route}/{extension.extension_id}" + (f"?v={build_id}" if build_id else "")


def manifest_entries(extensions: Sequence[FramedExtension], build_id: str = "", *,
                     frame_route: str = APP_FRAME_ROUTE) -> list[dict]:
    """What the shell is told about each framed extension: its containers, its frame and the
    write routes the shell may make for it.

    ``frame_route`` is where this host serves its frames, when that is not
    :data:`APP_FRAME_ROUTE`: a path of this site, as a door that forwards only some of a
    host's paths needs. Anything else is refused, so a manifest never frames another site."""
    if not _FRAME_ROUTE.fullmatch(frame_route):
        raise FrameRefused(f"a frame is served at a path of this host, and {frame_route!r} "
                           "is not one")
    return [{"extension_id": e.extension_id, "label": e.label, "containers": list(e.containers),
             "frame_url": frame_url(e, build_id, route=frame_route), "writes": list(e.writes)}
            for e in extensions]


def write_refusal(extension: FramedExtension | None, *, path: str, sandbox_id: str,
                  configured_sandboxes: Sequence[str]) -> str:
    """Why the host refuses a write the shell made for ``extension``; ``""`` when the app's own
    half allows it. The host's write gate then judges the action and the person."""
    if extension is None:
        return "the write names an app this host does not frame"
    route = str(path or "")
    if not route.startswith(APP_WRITE_PREFIX) or route[len(APP_WRITE_PREFIX):] not in extension.writes:
        return f"app {extension.extension_id!r} does not declare the write {route!r}"
    if not sandbox_id or sandbox_id not in set(configured_sandboxes):
        return (f"app {extension.extension_id!r} is not configured for sandbox "
                f"{sandbox_id or '(none)'!r} on this instance")
    return ""


def inline_refusal(name: str, text: str) -> str:
    """Why ``text`` cannot be put inline as the file ``name`` (a ``.js`` or a ``.css``);
    ``""`` when it can. The frame document carries an app's files inline, so one that holds
    its own closing tag would end the tag early and the rest would be read as the page."""
    closes = _CLOSES[Path(name).suffix]
    if closes.search(text):
        return f"{Path(name).name} holds {closes.pattern!r}, which would end its inline tag"
    return ""


def _inline(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    refused = inline_refusal(path.name, text)
    if refused:
        raise FrameRefused(refused)
    return text


def frame_document(extension: FramedExtension, nonce: str) -> str:
    """The frame's page: the bridge, then the extension's own script and stylesheet, inline."""
    directory = Path(extension.directory)
    style = (f'<style nonce="{nonce}">\n{_inline(directory / extension.stylesheet)}\n</style>\n'
             if extension.stylesheet else "")
    return (
        '<!doctype html>\n<html lang="en" data-mycite-app-frame>\n<head>\n'
        '<meta charset="utf-8">\n<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{escape(extension.label)}</title>\n{style}</head>\n"
        '<body>\n<main id="app"></main>\n'
        f'<script nonce="{nonce}">\n{_inline(STATIC_DIR / BRIDGE_SCRIPT)}\n</script>\n'
        f'<script nonce="{nonce}">\n{_inline(directory / extension.script)}\n</script>\n'
        "</body>\n</html>\n"
    )


def frame_policy(nonce: str) -> str:
    return "; ".join((
        "default-src 'none'",
        f"script-src 'nonce-{nonce}'",
        f"style-src 'nonce-{nonce}' 'unsafe-inline'",
        "img-src data: blob:",
        "font-src data:",
        "connect-src 'none'",
        "form-action 'none'",
        "base-uri 'none'",
        "frame-ancestors 'self'",
        "sandbox allow-scripts",
    ))


def frame_headers(nonce: str) -> dict[str, str]:
    """The frame document's own policy. ``sandbox`` holds even when the document is opened
    outside the shell's frame, and ``frame-ancestors`` keeps another site from framing it."""
    return {
        "Content-Security-Policy": frame_policy(nonce),
        "Content-Type": "text/html; charset=utf-8",
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        "Cache-Control": "no-store",
    }


def frame_response(extensions: Sequence[FramedExtension], extension_id: str, *,
                   refusals: Callable[[Any], list[str]] | None = None) -> tuple[int, str, dict[str, str]]:
    """``(status, body, headers)`` for ``APP_FRAME_ROUTE/<extension_id>``: what every host
    answers. Only a declared extension is framed; anything else is a 404 naming nothing.

    ``refusals`` is the host's judgement of the app's version file
    (:func:`micyte.ui.app_version.version_refusals` over what the host holds). An app without a
    readable file, or one the host refuses, is answered 409 with each reason, in place of the app.
    """
    extension = find(extensions, extension_id)
    plain = {"Content-Type": "text/plain; charset=utf-8", "Cache-Control": "no-store",
             "X-Content-Type-Options": "nosniff"}
    if extension is None:
        return 404, "", plain
    try:
        version = read_app_version(extension.directory)
    except AppVersionError as exc:
        return 409, f"{extension.label} cannot open here: it {exc}.\n", plain
    reasons = refusals(version) if refusals is not None else []
    if reasons:
        lines = "".join(f"- {r}\n" for r in reasons)
        return 409, f"{extension.label} {version.version} cannot open here:\n{lines}", plain
    nonce = secrets.token_urlsafe(18)
    try:
        document = frame_document(extension, nonce)
    except (FrameRefused, OSError) as exc:
        # A bundle that cannot be framed, or a file it declares that is not there: the same
        # 409 with the reason, where this answered a bare 500.
        return 409, f"{extension.label} {version.version} cannot open here: {exc}\n", plain
    return 200, document, frame_headers(nonce)


__all__ = ["APP_FRAME_ROUTE", "APP_HEADER", "APP_WRITE_PREFIX", "BRIDGE_SCRIPT", "FrameRefused",
           "FramedExtension", "find", "frame_document", "frame_headers", "frame_policy",
           "frame_response", "frame_url", "inline_refusal", "manifest_entries", "write_refusal"]
