"""The closed set a lens is composed from: pure transforms, and the checks a typed value meets.

A lens is a DECLARATION (``micyte/state_machine/lens/lenses.json``) naming steps from this
set, never a class. The set is closed: a declaration naming a step that is not here is
refused by name when it loads, so a lens can only ever do what these functions do, and the
browser's runner (``micyte/ui/static/v2_portal_lens.js``) implements the same set and is held
to the same answers.

Every step takes one value and returns one. A step that takes a parameter is written
``[name, parameter]`` in a declaration. ``text`` begins every pipeline but the passthrough's:
it is what turns a stored cell (``None``, a number, a string with stray spaces) into the text
the other steps read.

Digits are ASCII digits. A node address or a price typed in another script's digits is not
one this system stores, and ``str.isdigit`` would have let ``"²"`` through to an ``int()``
that refuses it.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from typing import Any

from . import monogram_field
from .color_field import bits_of, hex_of
from .fiat_datum import FiatChainError, format_cents, parse_cents

_DIGITS = re.compile(r"[0-9]+")
_BITS = re.compile(r"[01]+")
_NUMBER = re.compile(r"-?[0-9]+(\.[0-9]+)?|[0-9]+(-[0-9]+)+")


def text(value: Any) -> str:
    """A stored value as text: ``None`` is empty, anything else is ``str`` of it, stripped."""
    return "" if value is None else str(value).strip()


def collapse_spaces(value: str) -> str:
    """Every run of whitespace becomes one space; none at either end."""
    return " ".join(value.split())


def upper(value: str) -> str:
    return value.upper()


def lower(value: str) -> str:
    return value.lower()


def default(value: str, shown: str) -> str:
    """``shown`` in place of an empty value."""
    return value if value else shown


def cents_to_currency(value: str) -> str:
    """``450`` -> ``$4.50``. A value that is not whole cents is shown unchanged: a cell that
    cannot be read as money is a fact about the row, not about the lens."""
    if not value:
        return ""
    try:
        return format_cents(value)
    except FiatChainError:
        return value


def currency_to_cents(value: str) -> str:
    """``$4.50`` -> ``450``, through the write path's own ``parse_cents``, so the workbench and
    the store cannot disagree about what a price is. A value that is not a price is kept."""
    if not value:
        return ""
    if not value.isascii():
        return value
    try:
        return str(parse_cents(value))
    except FiatChainError:
        return value


def bits_to_ascii(value: str) -> str:
    """A bit string as the text it encodes, 8 bits a character, stopping at the first NUL
    (the zero padding ``encode_label`` writes) or a trailing partial byte. A byte outside
    printable ASCII shows as ``·`` so a legible prefix is not lost; a string that decodes to
    nothing shows as ``<N> bits``; a value that is not a bit string is shown unchanged."""
    if not value:
        return ""
    if not _BITS.fullmatch(value):
        return value
    chars: list[str] = []
    for index in range(0, len(value), 8):
        group = value[index:index + 8]
        if len(group) < 8:
            break
        code = int(group, 2)
        if code == 0:
            break
        chars.append(chr(code) if 32 <= code <= 126 else "·")
    return "".join(chars).strip() or f"{len(value)} bits"


def words(value: str) -> str:
    """A snake_case label as words: ``lawn_care`` -> ``Lawn Care``. Only each word's first
    letter is raised, so ``HVAC`` stays ``HVAC`` (the operator, 2026-11-24)."""
    return " ".join(word[:1].upper() + word[1:] for word in value.split("_") if word)


def bits_to_hex_color(value: str) -> str:
    """A colour's 24 binary digits as ``#rrggbb`` (`color_field`); anything else is shown
    unchanged."""
    return hex_of(value) or value


def hex_color_to_bits(value: str) -> str:
    """``#rrggbb``, ``rrggbb`` or ``#rgb`` as the 24 binary digits a colour cell holds;
    anything else unchanged, for the ``hex_color`` check to refuse."""
    return bits_of(value)[0] or value


def bits_to_monogram(value: str) -> str:
    """A monogram's 24 binary digits as its one to three characters (`monogram_field`);
    anything else is shown unchanged."""
    return monogram_field.text_of(value) or value


def monogram_to_bits(value: str) -> str:
    """One to three printable ASCII characters as the 24 binary digits a monogram cell
    holds, padded on the right; anything else unchanged, for the ``monogram`` check to
    refuse."""
    return monogram_field.bits_of(value)[0] or value


TRANSFORMS: dict[str, Callable[..., str]] = {
    "text": text,
    "collapse_spaces": collapse_spaces,
    "upper": upper,
    "lower": lower,
    "default": default,
    "cents_to_currency": cents_to_currency,
    "currency_to_cents": currency_to_cents,
    "bits_to_ascii": bits_to_ascii,
    "bits_to_hex_color": bits_to_hex_color,
    "hex_color_to_bits": hex_color_to_bits,
    "bits_to_monogram": bits_to_monogram,
    "monogram_to_bits": monogram_to_bits,
    "words": words,
}
#: The transforms a declaration writes as ``[name, parameter]``.
TAKES_PARAMETER = frozenset({"default"})


def required(value: str) -> bool:
    return bool(value)


def ascii_only(value: str) -> bool:
    return value.isascii()


def email_shape(value: str) -> bool:
    return "@" in value and not value.startswith("@") and not value.endswith("@")


def excludes(value: str, word: str) -> bool:
    """True when ``word`` (written in lower case) is nowhere in the value, in any case."""
    return word not in value.lower()


def digit_groups(value: str) -> bool:
    """Digits in groups joined by single hyphens: a SAMRAS or HOPS node address."""
    return all(_DIGITS.fullmatch(part) for part in value.split("-"))


def currency(value: str) -> bool:
    if not value.isascii():
        return False
    try:
        parse_cents(value)
    except FiatChainError:
        return False
    return True


def bits(value: str) -> bool:
    return bool(_BITS.fullmatch(value))


def hex_color(value: str) -> bool:
    """A colour as a person types one: ``#rrggbb``, ``rrggbb`` or ``#rgb``."""
    return bool(value) and not bits_of(value)[1]


def monogram(value: str) -> bool:
    """A monogram as a person types one: one to three printable ASCII characters, no space."""
    return bool(value) and not monogram_field.bits_of(value)[1]


CHECKS: dict[str, Callable[..., bool]] = {
    "required": required,
    "ascii": ascii_only,
    "email_shape": email_shape,
    "excludes": excludes,
    "digit_groups": digit_groups,
    "currency": currency,
    "bits": bits,
    "hex_color": hex_color,
    "monogram": monogram,
}
CHECK_TAKES_PARAMETER = frozenset({"excludes"})


#: What a lens's display reads as. A NUMBER is a value: a count, a price, a node address. A
#: NOMINAL is a name or words. A lens declares one, or ``as_read`` when only the value can
#: say: the passthrough and the label lens show ``42`` and ``lawn_care`` alike, and one is a
#: value while the other is a name. The shell draws a number in its own container and figures,
#: so a value is never taken for a name that looks like one (the operator, 2026-11-26: "this
#: distinction is very important"). Numbers are not told apart from each other, only from
#: names.
PRESENTS = ("number", "nominal", "as_read")


def reads_as(declared: str, shown: Any) -> str:
    """``"number"`` or ``"nominal"``: what ``shown``, the display of a lens that declares
    ``declared``, reads as."""
    if declared != "as_read":
        return declared
    return "number" if _NUMBER.fullmatch(text(shown)) else "nominal"


def run(steps: Sequence[Any], value: Any) -> Any:
    """``value`` through ``steps`` in order. No steps is the passthrough: the value itself,
    whatever its type."""
    for step in steps:
        if isinstance(step, str):
            value = TRANSFORMS[step](value)
        else:
            name, parameter = step
            value = TRANSFORMS[name](value, parameter)
    return value


def first_issue(checks: Sequence[dict[str, Any]], value: str) -> tuple[str, ...]:
    """The issue code of the first check ``value`` fails, or ``()``. One code at most: a value
    that is missing is not also reported as malformed."""
    for check in checks:
        fn = CHECKS[check["check"]]
        passed = fn(value, check["value"]) if "value" in check else fn(value)
        if not passed:
            return (check["issue"],)
    return ()


__all__ = ["CHECKS", "CHECK_TAKES_PARAMETER", "PRESENTS", "TAKES_PARAMETER", "TRANSFORMS",
           "first_issue", "reads_as", "run"]
