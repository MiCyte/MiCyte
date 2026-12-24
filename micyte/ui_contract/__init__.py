"""The UI payload contract: every container kind Python hands the browser, and what it carries.

A panel payload is a JSON object. Its ``container`` names the kind of thing the browser draws
— a ``record_table``, a ``composite`` of panes, a ``tabbed`` set — and the browser draws it
with the renderer registered under that name. Until this package, the kinds were bare strings
in some three hundred builders and nothing said what each one carries; a second renderer had
to read the first one to find out.

Here each kind is declared once (:mod:`.kinds`): one sentence on what is drawn, every key a
payload of it may carry with one sentence each, which keys are always there, and how the
browser comes to draw it. The page ``docs/contracts/ui_payload_contract.md`` is generated
from these declarations, and the ratchets hold the code to them:

* every kind a builder names is declared, and every key a builder writes is declared for it;
* every key a renderer reads is declared, or listed as read-but-unwritten;
* every published demo payload validates (:func:`problems`);
* every kind drawn by the registry has a renderer registered under its name, and every
  registered renderer draws a declared kind.

A host adds the kinds only it builds with :func:`declare`, under its own ``owner``; they are
held to the same ratchets and documented on the host's own page, not in the public one.
"""

from __future__ import annotations

from . import (
    kinds as _kinds,  # noqa: F401  the package's declarations, before any host adds its own
)
from .contract import (
    COMMON,
    DRAWN_BY,
    ENVELOPE,
    Kind,
    declare,
    declared,
    payloads_in,
    problems,
    render_markdown,
)

__all__ = ["COMMON", "DRAWN_BY", "ENVELOPE", "Kind", "declare", "declared", "payloads_in",
           "problems", "render_markdown"]
