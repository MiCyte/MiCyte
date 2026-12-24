"""A value addressed, not published: who may read an entity's facts, decided by its kind.

The rule (operator, 2026-11-28, confirmed 2026-12-02): every entity's fields are ADDRESSED.
A legal entity's are addressed to the universal VISIBLE address, so every reader's lens
decodes them — a business's name, email and phone are public. A natural entity's are
addressed to the universal HIDDEN address, so they are served and delivered the same way
and only the holder resolves them: the person, the registrar that keeps them, and an
instance the person holds a contract with. Anyone else's lens shows masked characters.
The kind decides; there is no switch. The same fields and the same archetypes serve both
("this way all the same datum fields and archetypes for docs can stay congruent").

What is never addressed: the msn, the website and domain, the endpoint and the public
signature. They are how an instance reaches an msn to make the contract that lets it read
the rest.

## The cell

A person's addressed cell keeps its marker and its place, so the row's arity — its address
— never moves, and holds a CODE instead of the value: ``~`` and twelve base32 characters,
sixty bits of the SHA-256 of the sealed value. It fits the narrowest field a value is kept
in (a thirteen-character phone), and to a reader that does not know it, it is an opaque code
that says nothing: from the network's side "conceptually a hashcode that could be seen".

## The envelope

The sealed value is kept beside the rows, in the registrar's ``addressed_values`` document:
one row per value — whose it is (msn), when it was sealed (utc), and title lines. The first
line names the address, the code and the field (``hidden ~ABC… email``); the rest are the
envelope in base64, sixty-four characters a line, the width a title cell holds.

## What is not here

The cipher and the keys. A value is sealed to the hidden address's public key by the host
that holds the address (``micyte.core.crypto`` is a port; this package installs where no
cipher does), and a host's lens opens it for the readers the rule names. The visible
address's private half is public by definition, so a value addressed to it is kept as it
reads: the reading every lens would produce.
"""

from __future__ import annotations

import base64
import hashlib
import re
from collections.abc import Callable, Iterable
from typing import Any, Protocol

#: The two universal addresses a value is addressed to.
VISIBLE = "visible"
HIDDEN = "hidden"
ADDRESSES = (VISIBLE, HIDDEN)

#: The registrar fields a natural entity's values are addressed on: what says who they are
#: and how to reach them in person — the name (its parts, or a title), the email, the phone
#: (``nominal``), the voter id (``sosvid``), the birthday (``utc``) and what they say about
#: themselves (``bio``). A person's photograph is addressed too, in its own file.
ADDRESSED_FIELDS = frozenset({"ruiqi_id", "title", "email", "nominal", "sosvid", "utc", "bio"})
#: Never addressed, whoever holds them: how an instance finds an msn and reaches it, and the
#: references that place a row in a tree.
PLAIN_FIELDS = frozenset({"msn_id", "lcl_id", "dns", "website", "instance_endpoint",
                          "public_signature", "status_ref", "tag_ref", "mailing_msn",
                          "photo_ref"})

#: What a reader who cannot open a value is shown. Every value gets the same length, so the
#: mask does not say how long a name is.
MASK = "•" * 8

CODE_PREFIX = "~"
CODE_CHARS = 12
_CODE = re.compile(r"~[A-Z2-7]{12}")
#: One envelope line: what a title cell holds (``labels.TITLE_BITS``, 64 ASCII characters).
LINE_CHARS = 64


def address_of(kind: object) -> str:
    """The address an entity of ``kind`` has its values addressed to: ``natural`` (or
    ``natural_entity``) is HIDDEN, any other kind VISIBLE."""
    text = str(kind or "").strip().lower()
    return HIDDEN if text in {"natural", "natural_entity"} else VISIBLE


def is_addressed(kind: object, field: str) -> bool:
    """Whether ``field`` of an entity of ``kind`` is held sealed: a natural entity's
    addressed fields; nothing of a legal one (its address is the visible one)."""
    return address_of(kind) == HIDDEN and field in ADDRESSED_FIELDS


def code_for(envelope: bytes) -> str:
    """The code a cell holds for ``envelope``."""
    digest = base64.b32encode(hashlib.sha256(bytes(envelope)).digest()).decode("ascii")
    return CODE_PREFIX + digest[:CODE_CHARS]


def is_code(value: object) -> bool:
    return isinstance(value, str) and _CODE.fullmatch(value) is not None


def not_a_value(value: object) -> str:
    """Why ``value`` is not something to keep as a person's value, or ``""``.

    The mask is what a reader without standing was SHOWN, and a code is what a sealed cell
    HOLDS; neither is what anybody typed. A form that posts the mask back would seal the mask
    over the value it stood for, and a typed code would be kept as a code no envelope
    answers, which no later edit could open."""
    text = "" if value is None else str(value)
    if MASK in text:
        return "it holds the mask shown in place of a value, not a value"
    if is_code(text.strip()):
        return "it is shaped like the code a sealed cell holds"
    return ""


def header(address: str, code: str, field: str) -> str:
    """An envelope's first line."""
    if address not in ADDRESSES or not is_code(code) or not re.fullmatch(r"[a-z_]{1,32}", field):
        raise ValueError("an envelope header names an address, a code and a field")
    return f"{address} {code} {field}"


def read_header(line: object) -> tuple[str, str, str] | None:
    """``(address, code, field)`` from an envelope's first line, ``None`` when it is not one."""
    parts = str(line or "").split(" ")
    if len(parts) != 3 or parts[0] not in ADDRESSES or not is_code(parts[1]):
        return None
    return parts[0], parts[1], parts[2]


def lines_of(envelope: bytes) -> list[str]:
    """An envelope as title lines of base64."""
    text = base64.b64encode(bytes(envelope)).decode("ascii")
    return [text[i:i + LINE_CHARS] for i in range(0, len(text), LINE_CHARS)]


def envelope_of(lines: Iterable[object]) -> bytes:
    """The envelope back from its lines; ``ValueError`` when they are not base64."""
    text = "".join(str(line or "") for line in lines)
    try:
        return base64.b64decode(text.encode("ascii"), validate=True)
    except (ValueError, UnicodeEncodeError) as exc:
        raise ValueError("an envelope is base64 lines") from exc


class Lens(Protocol):
    """A reader's lens: whether the reader stands for a subject (is them, keeps their values,
    or holds a contract with them), and the value a code stands for — ``None`` when this
    reader may not open it, or it will not open."""

    def stands(self, subject: str) -> bool: ...

    def open(self, subject: str, field: str, code: str) -> str | None: ...


#: The host's custodian: given the engine a tool is handed, the lens of the registrar that
#: keeps the values (Director's). Installed by a host that holds the hidden address, at
#: wiring time, the way `micyte.core.crypto.signature.install_verifier` is; absent, a tool
#: reads every code as the mask.
_CUSTODIAN: Callable[[Any], Lens | None] | None = None


def install_custodian(factory: Callable[[Any], Lens | None] | None) -> None:
    """Register the process-wide custodian (``None`` removes it)."""
    global _CUSTODIAN
    _CUSTODIAN = factory


def custodian_lens(engine: Any) -> Lens | None:
    """The custodian's lens over ``engine``'s store, or ``None`` when no host installed one."""
    if _CUSTODIAN is None:
        return None
    try:
        return _CUSTODIAN(engine)
    except Exception:
        return None


def read(value: object, *, subject: str, field: str, lens: Lens | None = None) -> str:
    """A cell as ``lens`` reads it: a plain value as it is; a code opened, else ``MASK``."""
    text = "" if value is None else str(value)
    if not is_code(text):
        return text
    if lens is not None:
        opened = lens.open(subject, field, text)
        if opened is not None:
            return opened
    return MASK


__all__ = [
    "ADDRESSED_FIELDS",
    "ADDRESSES",
    "CODE_CHARS",
    "CODE_PREFIX",
    "HIDDEN",
    "LINE_CHARS",
    "MASK",
    "PLAIN_FIELDS",
    "VISIBLE",
    "Lens",
    "address_of",
    "code_for",
    "custodian_lens",
    "envelope_of",
    "header",
    "install_custodian",
    "is_addressed",
    "is_code",
    "lines_of",
    "not_a_value",
    "read",
    "read_header",
]
