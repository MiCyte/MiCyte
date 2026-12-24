"""How a contact field a person typed is checked: one rule per field, for every door.

An email address was checked five ways (the portal's sign-in routes, the grantee schema, the
CSV intake, a trade profile's save, and a template's regex), and an address one surface
accepted another could refuse. The shape here is the loose one every door already used: a
name, an ``@``, and a domain with a dot in it, with no space and no second ``@``. Anything
stricter is the mail server's to say.
"""

from __future__ import annotations

import re
from typing import Any

#: A name, an ``@`` and a dotted domain, with no whitespace and no second ``@``.
EMAIL_SHAPE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


def checked_email(value: Any, *, max_chars: int = 0) -> tuple[str, str]:
    """``(clean, error)``: ``value`` stripped, or why it is not an email address.

    ``("", "")`` for an empty value, which an optional field takes as "none given".
    ``max_chars`` (0 for no limit) is the field's own length, refused by name.
    """
    clean = str(value or "").strip()
    if not clean:
        return "", ""
    if max_chars and len(clean) > max_chars:
        return "", f"an email address holds at most {max_chars} characters"
    if not EMAIL_SHAPE.fullmatch(clean):
        return "", f"{clean!r} is not an email address: it needs a name, an @ and a domain"
    return clean, ""


__all__ = ["EMAIL_SHAPE", "checked_email"]
