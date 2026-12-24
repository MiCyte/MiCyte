"""The UI manager: the shell, its container renderers, and what serves them.

Everything a browser draws a MiCyte instance with — the shell (`static/v2_portal_shell*.js`),
the container renderers every panel payload names (`static/v2_portal_*renderers.js`, held to
`micyte.ui_contract`), the stylesheet, the icons and the page (`templates/portal.html`) — with
the manifest that says what the page loads (`manifest.py`). A host serves `STATIC_DIR` at
``/portal/static/`` and renders `TEMPLATES_DIR`'s page; a host's own containers register
beside these through ``window.__MYCITE_V2_CONTAINER_RENDERERS``.
"""

from __future__ import annotations

from pathlib import Path

#: The shell's scripts, stylesheet and icons, served at ``/portal/static/``.
STATIC_DIR = Path(__file__).resolve().parent / "static"
#: The shell's page.
TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"

__all__ = ["STATIC_DIR", "TEMPLATES_DIR"]
