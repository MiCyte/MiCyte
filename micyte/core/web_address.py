"""A web address a page may carry as a link — read from text somebody else wrote.

A profile's ``website`` cell is its owner's text, and a page draws it as an ``href``. So it is
read as a web address and nothing else: ``http`` or ``https`` (a bare host is read as
``https``), a host, no user part, no whitespace or control character. ``javascript:`` and every
other scheme come back empty: a page that drew "anything with ``://``" once put a script link
on a public page for whoever wrote the cell, and a member card that tested ``startswith("http")``
turned ``httpbin.org`` into a link relative to the page.

One reading for every surface that draws one — the public page, the network card, a declared
channel's member card — which is why it lives in the public package rather than beside any of
them.
"""

from __future__ import annotations

import urllib.parse
from typing import Any


def website_url(raw: Any) -> str:
    """``raw`` as a link a page may carry, or ``""``."""
    text = "" if raw is None else str(raw).strip()
    if not text or any(ch.isspace() or ord(ch) < 32 for ch in text):
        return ""
    if "://" not in text:
        text = f"https://{text}"
    try:
        parts = urllib.parse.urlsplit(text)
        # Reading `.port` is what refuses a port that is not a number.
        if (parts.scheme.lower() not in {"http", "https"} or not parts.hostname
                or "@" in parts.netloc or (parts.port is not None and parts.port < 1)):
            return ""
    except ValueError:
        return ""
    return urllib.parse.urlunsplit((parts.scheme.lower(), parts.netloc, parts.path or "/",
                                    parts.query, ""))


__all__ = ["website_url"]
