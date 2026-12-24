"""An instance's public address, and an open channel's: minted from the title, looked up.

Operator, 2026-11-17: "Opening an instance on the network page should set the url search bar
to something like `micyte.com/<TITLE>-<MSN_id>` or for a channel something like
`micyte.com/<TITLE>-<MSN_id>/open-<CHANNEL_TITLE>` ... I want to be able to visit open
channels even from a regular browser."

## Minted, never parsed

An msn is hyphenated digit groups, and a title may end in digits ("Studio 54"), so an address
cannot be split back into the two: ``studio-54-9-4-2-1`` has no boundary a reader can find.
It is MINTED from what the directory holds (``address_for``) and LOOKED UP against it
(``resolve``): a path is the address of the entry whose minted address it is. The title is
spelling; the msn is the identity.

## A stale spelling

A title changes, and another site may spell a title its own way. A first segment that is no
entry's address but ends in ``-<msn>`` for an msn the directory holds is that entry's address
spelled differently, and so is the msn alone; the caller answers either with a permanent
redirect to the current one.
This is a LOOKUP too: each known msn is tried as a suffix; none is read out of the path. Where
one known msn is a suffix of another, the longer is the one meant.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass

#: What a channel's part of an address starts with: ``<instance>/open-<channel>``.
CHANNEL_PREFIX = "open-"
#: Longer titles are cut at a dash at or before this, so an address stays readable.
SLUG_MOST = 48
#: The slug of a title with nothing left in it.
EMPTY_SLUG = "instance"

_RUNS = re.compile(r"[^a-z0-9]+")


def slug(text: str) -> str:
    """``"Fruitful Network Development"`` -> ``"fruitful-network-development"``.

    Letters lose their accents, everything is lowercase, and every run of anything else is
    one dash; ``v2_public_address.js`` is the same rule, held to this one by a test."""
    folded = unicodedata.normalize("NFKD", str(text or ""))
    ascii_only = folded.encode("ascii", "ignore").decode("ascii").lower()
    out = _RUNS.sub("-", ascii_only).strip("-")
    if len(out) > SLUG_MOST:
        cut = out[:SLUG_MOST + 1]
        out = cut[:cut.rfind("-")] if "-" in cut else out[:SLUG_MOST]
        out = out.strip("-")
    return out or EMPTY_SLUG


def address_for(title: str, msn: str) -> str:
    """An instance's address, without a leading slash."""
    return f"{slug(title)}-{msn}"


def channel_address_for(title: str, msn: str, channel_label: str) -> str:
    """An open channel's address on the instance that hosts it."""
    return f"{address_for(title, msn)}/{CHANNEL_PREFIX}{slug(channel_label)}"


@dataclass(frozen=True)
class Found:
    """What a path names: the entry, the channel part if any, and whether the spelling is
    current. ``canonical`` is the path as it should be written."""

    msn: str
    title: str
    channel_slug: str
    current: bool
    canonical: str


def resolve(path: str, entries: Iterable[tuple[str, str]]) -> Found | None:
    """``path`` (``<instance>`` or ``<instance>/open-<channel>``, slashes either side
    tolerated) against ``entries`` (``(msn, title)``). ``None`` when it names no entry or is
    not an address's shape. The channel part is returned as written; whether the instance has
    that channel is the caller's question."""
    parts = [part for part in str(path or "").strip().split("/") if part]
    if not parts or len(parts) > 2:
        return None
    head = parts[0].lower()
    channel = ""
    if len(parts) == 2:
        tail = parts[1].lower()
        if not tail.startswith(CHANNEL_PREFIX) or tail == CHANNEL_PREFIX:
            return None
        channel = tail[len(CHANNEL_PREFIX):]
        if slug(channel) != channel:
            return None
    known = [(str(msn), str(title)) for msn, title in entries if str(msn)]
    exact = [(msn, title) for msn, title in known if address_for(title, msn) == head]
    if exact:
        msn, title = exact[0]
        current = True
    elif any(msn == head for msn, _ in known):
        # The msn alone, with no title before it: that msn, not a shorter one it ends in.
        msn, title = next(pair for pair in known if pair[0] == head)
        current = False
    else:
        ending = [(msn, title) for msn, title in known
                  if head.endswith(f"-{msn}") and slug(head[:-len(msn) - 1]) == head[:-len(msn) - 1]]
        if not ending:
            return None
        msn, title = max(ending, key=lambda pair: len(pair[0]))
        current = False
    canonical = address_for(title, msn) + (f"/{CHANNEL_PREFIX}{channel}" if channel else "")
    return Found(msn=msn, title=title, channel_slug=channel, current=current, canonical=canonical)
