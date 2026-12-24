"""The theme codec — a portal theme whose rows ARE its colours.

The glyph codec's move, made for colour. A theme was five CSS classes in the shell's
stylesheet and a list of their ids in its script; a person's choice among them lived in one
browser. Here a theme is a datum document: its rows decode to a set of named colours and
nothing else is consulted, so a theme can be added, edited or carried to another instance
without a release.

## The abstraction

``(((((ppu;256:);256:);256:);1:);0)`` is a colour — a point in a 256x256x256 cube, **24
bits**, red in the high eight. It chains off the photon-particle-unit rudi (``0-0-10``), and
it is read with the rule the glyph's spatial chain established: each nesting names one
dimension's EXTENT, so the width is the sum of their logs (8 + 8 + 8), not the product the
nominal chain's count would give. Three extents, then a count, then the ``0`` that makes it
referencable: five deep, so its babelette is ``5-1-1`` and a colour row is layer **6**. That
is a derivation, not a choice.

## A colour is read by its LABEL

Each colour row carries the name of the token it sets (``paper``, ``accent``...) as its
label, and :func:`theme_of` answers a mapping from those names. Not a list read by position:
a positional register can never drop or reorder a name without moving every colour after it
(an append-path document whose arity is the address cannot remove a field), and a name read
from the row it labels can.

## The row shapes

=========================================  =================================================
``6-1-N``  ``[colour, <24b>]``             one token's colour; label = the token's name
``7-0-1``  ``[~, <6-1-N>, ...]``           the palette, in document order
``8-1-1``  ``[<7-0-1>, <colour count>]``   the document's top datum
=========================================  =================================================

A theme's id is its document's name and its title is that name made readable
(``micyte.core.instances.prettify_token``): the convention, not a stored second spelling.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from . import field_registry as _fr

#: One channel of the cube. A colour addresses ``EXTENT ** 3`` values.
CHANNEL_EXTENT = 256
CHANNEL_BITS = (CHANNEL_EXTENT - 1).bit_length()       # 8
COLOUR_BITS = CHANNEL_BITS * 3                          # 24

#: Row families, by the arity each shape has.
COLOUR_FAMILY = "6-1"
PALETTE_FAMILY = "7-0"
THEME_FAMILY = "8-1"

#: The reference that spells "this row's cell is a local datum" — as in every anchor.
LOCAL = "~"

#: What a token name may be: the custom property it sets, without its ``--``. Lowercase
#: words joined by hyphens, so a name read from a row can be handed to a stylesheet as-is.
TOKEN_NAME = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*")

_HEX = re.compile(r"#([0-9a-fA-F]{6})")


class ThemeError(ValueError):
    """A theme is malformed: a colour outside the cube, a name no stylesheet can take, or
    rows that do not decode to one palette."""


@dataclass(frozen=True)
class Theme:
    """Named colours, in document order. ``colours`` holds ``(token, "#rrggbb")`` pairs."""

    colours: tuple[tuple[str, str], ...]

    def __post_init__(self) -> None:
        seen: set[str] = set()
        for token, colour in self.colours:
            if not isinstance(token, str) or not TOKEN_NAME.fullmatch(token):
                raise ThemeError(f"{token!r} is not a token name (lowercase words joined "
                                 "by hyphens, without the leading --)")
            if token in seen:
                raise ThemeError(f"{token!r} is named twice; a theme sets each token once")
            seen.add(token)
            encode_colour(colour)  # refuses by value

    def as_dict(self) -> dict[str, str]:
        return dict(self.colours)


# --- the colour ---------------------------------------------------------------------------

def encode_colour(text: str) -> str:
    """``"#rrggbb"`` -> 24 bits, red high. Six hex digits and nothing else: a short form or
    a name would be a second spelling of a value the cube already has one spelling for."""
    match = _HEX.fullmatch(text) if isinstance(text, str) else None
    if match is None:
        raise ThemeError(f"a colour is written #rrggbb, not {text!r}")
    return format(int(match.group(1), 16), f"0{COLOUR_BITS}b")


def decode_colour(bits: str) -> str:
    """24 bits -> ``"#rrggbb"`` (lowercase), the exact inverse of :func:`encode_colour`."""
    if not isinstance(bits, str) or len(bits) != COLOUR_BITS or set(bits) - {"0", "1"}:
        raise ThemeError(f"a colour is {COLOUR_BITS} bits, not {bits!r}")
    return "#" + format(int(bits, 2), "06x")


# --- rows ---------------------------------------------------------------------------------

def marker(namespace: str = _fr.THEME) -> str:
    """The colour marker, resolved by NAME against the namespace's anchor.

    ``namespace`` is a NUMBERING and is read exactly, for the reason the glyph codec's
    markers are: a palette is spelled in the theme numbering wherever it is kept.
    """
    return _fr.marker_in(namespace, "colour")


def rows_of(theme: Theme, *, namespace: str = _fr.THEME) -> list[list]:
    """A theme -> its rows, as ``[[address, *cells], [label]]``, in document order."""
    mark = marker(namespace)
    rows: list[list] = []
    members: list[str] = []
    for index, (token, colour) in enumerate(theme.colours, start=1):
        address = f"{COLOUR_FAMILY}-{index}"
        rows.append([[address, mark, encode_colour(colour)], [token]])
        members.append(address)
    palette = f"{PALETTE_FAMILY}-1"
    rows.append([[palette, LOCAL, *members], ["palette"]])
    rows.append([[f"{THEME_FAMILY}-1", palette, str(len(members))], ["theme"]])
    return rows


def is_theme(rows: object) -> bool:
    """Whether ``rows`` carry a theme's top datum (the cheap test, before decoding)."""
    return any(_address(row) == f"{THEME_FAMILY}-1" for row in rows or ())


def theme_of(rows: object, *, namespace: str = _fr.THEME) -> Theme:
    """Rows -> the theme they hold. The inverse of :func:`rows_of`, exactly; refuses rows
    that name a colour the palette does not hold, or a palette the count does not match."""
    mark = marker(namespace)
    by_address: dict[str, list] = {}
    labels: dict[str, str] = {}
    for row in rows or ():
        head, label = _cells(row)
        if head:
            by_address[str(head[0])] = head
            labels[str(head[0])] = label
    top = by_address.get(f"{THEME_FAMILY}-1")
    if top is None or len(top) != 3:
        raise ThemeError(f"no {THEME_FAMILY}-1 [palette, count] row: not a theme")
    palette = by_address.get(str(top[1]))
    if palette is None or not str(top[1]).startswith(f"{PALETTE_FAMILY}-") or (
            len(palette) < 2 or palette[1] != LOCAL):
        raise ThemeError(f"the theme names {top[1]!r}, which is not a palette row")
    members = [str(cell) for cell in palette[2:]]
    if str(len(members)) != str(top[2]):
        raise ThemeError(f"the theme counts {top[2]} colours and its palette holds "
                         f"{len(members)}")
    colours: list[tuple[str, str]] = []
    for address in members:
        head = by_address.get(address)
        if head is None or not address.startswith(f"{COLOUR_FAMILY}-"):
            raise ThemeError(f"the palette names {address!r}, which is not a colour row")
        if len(head) != 3 or head[1] != mark:
            raise ThemeError(f"{address} is not [{mark}, <{COLOUR_BITS}b>]")
        colours.append((labels.get(address, ""), decode_colour(str(head[2]))))
    return Theme(tuple(colours))


def _cells(row: object) -> tuple[list, str]:
    """``(head, label)`` from a row as stored (``[[address, ...], [label]]``) or as a
    document row object carrying ``raw``."""
    raw = getattr(row, "raw", row)
    if not isinstance(raw, (list, tuple)) or not raw or not isinstance(raw[0], (list, tuple)):
        return [], ""
    label = ""
    if len(raw) > 1 and isinstance(raw[1], (list, tuple)) and raw[1]:
        label = str(raw[1][0])
    return list(raw[0]), label


def _address(row: object) -> str:
    head, _label = _cells(row)
    return str(head[0]) if head else ""


__all__ = [
    "CHANNEL_BITS", "CHANNEL_EXTENT", "COLOUR_BITS", "COLOUR_FAMILY", "LOCAL",
    "PALETTE_FAMILY", "THEME_FAMILY", "TOKEN_NAME", "Theme", "ThemeError",
    "decode_colour", "encode_colour", "is_theme", "marker", "rows_of", "theme_of",
]
