"""AgNet's profile document — the one reader, and the one head a writer builds.

A channel that holds profiles for producers, hubs and consumers keeps ONE document of them,
``agnet/agnet_profiles``, in the channel sandbox's own numbering. A row is a **still**
profile: what the channel adds to the registrar's record of the subject, and nothing the
registrar already holds.

=================  ==========================================================================
``msn_id``         the subject; it keys everything the registrar holds (title, email, phone,
                   website, domain)
``entity_kind``    the ag type, a node of the registrar's ``ag_profile`` branch
``coordinate``     where it is, as a HOPS coordinate
``title``          the profile's OWN name, only when the registrar holds no such name for the
                   subject (a farmers market a city runs is not the city); empty otherwise
``owner_msn``      a principal owner, one cell for each (its own reserved field, so an owner's
                   msn never folds into the subject's); one empty cell when none is known
=================  ==========================================================================

Every cell is present and empty when unknown, so a fact learned later is an edit in place,
never a move: the row's arity is its address.

Before 2026-11-12 the channel kept two documents, and the older one carried the
registrar's title and domain beside its type. Its readers found it by a substring of its
document id and read it in the REGISTRAR's numbering inside a sandbox that speaks its own,
a borrow that decoded as the wrong fields more than once. Every consumer now reads this
module.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from micyte.core.datum_ops import field_registry as _fr
from micyte.core.document_naming import document_in_sandbox, parse_canonical_document_id

SANDBOX = "agnet"
DOCUMENT = "agnet_profiles"
#: The name a ``sources`` manifest declares the document by (``<sandbox>_<name>``).
DECLARED_NAME = f"{SANDBOX}_{DOCUMENT}"


@dataclass(frozen=True)
class Markers:
    msn_id: str
    entity_kind: str
    coordinate: str
    title: str
    owner_msn: str


def markers(sandbox: str = SANDBOX) -> Markers:
    """The document's markers, in the numbering ``sandbox`` speaks."""
    ns = _fr.namespace_for_sandbox(sandbox)
    return Markers(
        msn_id=_fr.marker_in(ns, "msn_id"),
        entity_kind=_fr.marker_in(ns, "entity_kind"),
        coordinate=_fr.marker_in(ns, "coordinate"),
        title=_fr.marker_in(ns, "title"),
        owner_msn="rf." + _fr.RESERVED_NEW_FIELDS[ns]["owner_msn"],
    )


@dataclass(frozen=True)
class AgnetProfile:
    msn_id: str
    entity_kind: str
    coordinate: str
    #: The profile's own name, decoded; "" when the registrar's title is the name.
    title: str
    owners: tuple[str, ...]
    datum_address: str = ""
    label: str = ""


def is_profile_document(document: Any) -> bool:
    document_id = str(getattr(document, "document_id", "") or "")
    if not document_in_sandbox(document_id, SANDBOX):
        return False
    try:
        return parse_canonical_document_id(document_id).name == DOCUMENT
    except Exception:
        # The directory's rule (``directory._document_name``): a document that arrives as a
        # decoded still may carry a malformed hash, and is read by its positional name
        # rather than dropped.
        parts = document_id.split(".")
        return len(parts) >= 5 and parts[3] == DOCUMENT


def profile_document(documents: Iterable[Any]) -> Any | None:
    """AgNet's profile document among ``documents``, or ``None`` when it is not in hand."""
    return next((d for d in documents or () if is_profile_document(d)), None)


def _head(row: Any) -> list[Any]:
    raw = getattr(row, "raw", None)
    return list(raw[0]) if isinstance(raw, list) and raw and isinstance(raw[0], list) else []


def _label(row: Any) -> str:
    raw = getattr(row, "raw", None)
    if isinstance(raw, list) and len(raw) > 1 and isinstance(raw[1], list) and raw[1]:
        return "" if raw[1][0] is None else str(raw[1][0])
    return ""


def _decode(value: str) -> str:
    from micyte.domains.registry.directory import decode_display_text

    return decode_display_text(value).strip("\x00 ").strip()


def read_profiles(document: Any) -> tuple[AgnetProfile, ...]:
    """Every row of the document as a profile, in row order; a row naming no msn is skipped."""
    m = markers()
    out: list[AgnetProfile] = []
    for row in getattr(document, "rows", ()) or ():
        head = _head(row)
        cells: dict[str, list[str]] = {}
        for i in range(1, len(head) - 1, 2):
            cells.setdefault(str(head[i]), []).append("" if head[i + 1] is None else str(head[i + 1]))
        msn = (cells.get(m.msn_id) or [""])[0].strip()
        if not msn:
            continue
        out.append(AgnetProfile(
            msn_id=msn,
            entity_kind=(cells.get(m.entity_kind) or [""])[0].strip(),
            coordinate=(cells.get(m.coordinate) or [""])[0].strip(),
            title=_decode((cells.get(m.title) or [""])[0]),
            owners=tuple(v.strip() for v in cells.get(m.owner_msn, ()) if v.strip()),
            datum_address=str(getattr(row, "datum_address", "") or ""),
            label=_label(row),
        ))
    return tuple(out)


def profiles_by_msn(documents: Iterable[Any]) -> dict[str, list[AgnetProfile]]:
    """``{msn: [profile, ...]}`` from AgNet's document among ``documents``; {} without it."""
    out: dict[str, list[AgnetProfile]] = {}
    for profile in read_profiles(profile_document(documents)):
        out.setdefault(profile.msn_id, []).append(profile)
    return out


def encode_title(title: str) -> str:
    """The title cell for ``title``: "" for none, else the sandbox's 64-character label."""
    from micyte.core.datum_ops.labels import encode_label_bits

    text = ascii_name(title)
    return encode_label_bits(text) if text else ""


def profile_head(address: str, *, msn_id: str, entity_kind: str, coordinate: str,
                 title: str = "", owners: Iterable[str] = ()) -> list[str]:
    """A row head in the document's one shape: every cell present, one per owner (at least one)."""
    m = markers()
    head = [address, m.msn_id, msn_id, m.entity_kind, entity_kind, m.coordinate, coordinate,
            m.title, encode_title(title)]
    for owner in [o for o in owners if str(o).strip()] or [""]:
        head += [m.owner_msn, str(owner).strip()]
    return head


def lonlat(coordinate: str) -> tuple[float, float] | None:
    """``(lon, lat)`` of a HOPS coordinate, or ``None`` when it is not one."""
    from micyte.core.structures.hops import decode_hops_coordinate_token

    decoded = decode_hops_coordinate_token(str(coordinate or "").strip())
    if not isinstance(decoded, dict):
        return None
    lon = (decoded.get("longitude") or {}).get("value")
    lat = (decoded.get("latitude") or {}).get("value")
    if lon is None or lat is None:
        return None
    return float(lon), float(lat)


# --------------------------------------------------------------------------- #
# Whose name is it
# --------------------------------------------------------------------------- #
_LEGAL_SUFFIXES = {"llc", "inc", "lp", "llp", "ltd", "corp", "co", "company", "incorporated"}
_SEAT_FORMS = {"county": "county", "township": "township", "city": "", "village": ""}


def ascii_name(text: str) -> str:
    """``text`` as the ASCII a 64-character label holds (``José`` → ``Jose``)."""
    folded = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", folded).strip()


def name_key(text: str) -> str:
    """What two spellings of one name share.

    ``Szalay's Farm & Market`` and ``szalays_farm_and_market``; ``Ashtabula County`` and
    ``county_of_ashtabula``; ``Snake Hill Farm`` and ``snake_hill_farm_lp``. Not a fuzzy
    match: a market a city runs keeps its own name (``Mentor Farmers Market`` is not
    ``city_of_mentor``), which is the whole point of asking.
    """
    t = ascii_name(text).lower().replace("&", " and ").replace("'", "")
    words = re.findall(r"[a-z0-9]+", t)
    if len(words) > 2 and words[0] in _SEAT_FORMS and words[1] == "of":
        seat = _SEAT_FORMS[words[0]]
        words = words[2:] + ([seat] if seat else [])
    if words and words[0] == "the":
        words = words[1:]
    joined = " ".join(words).replace("co op", "cooperative").replace("coop", "cooperative")
    words = joined.split()
    while words and words[-1] in _LEGAL_SUFFIXES:
        words = words[:-1]
    # One farm or several, one hydroponic or hydroponics: a plural is a spelling.
    return "".join(w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w
                   for w in words)


def is_registrar_name(title: str, registrar_titles: Iterable[str]) -> bool:
    """Whether ``title`` is one the registrar already holds for the subject."""
    key = name_key(title)
    return bool(key) and any(name_key(t) == key for t in registrar_titles if t)


_SMALL_WORDS = {"and", "of", "the", "at", "on", "in", "for", "a", "an", "de"}
_UPPER_WORDS = {"llc": "LLC", "lp": "LP", "llp": "LLP", "csa": "CSA", "usa": "USA"}


def display_name(text: str) -> str:
    """A registrar slug as a name a person reads: ``szalays_farm_and_market`` → ``Szalays
    Farm and Market``. Text that is not a slug (it has a space or a capital) is left alone."""
    value = str(text or "").strip()
    if not value or " " in value or value != value.lower():
        return value
    words = [w for w in value.split("_") if w]
    out = []
    for i, word in enumerate(words):
        if word in _UPPER_WORDS:
            out.append(_UPPER_WORDS[word])
        elif i and word in _SMALL_WORDS:
            out.append(word)
        else:
            out.append(word[:1].upper() + word[1:])
    return " ".join(out)


# --------------------------------------------------------------------------- #
# The type
# --------------------------------------------------------------------------- #
def type_path(entity_kind: str, vocabulary: Any) -> tuple[str, ...]:
    """The labels from the ag_profile root down to the type — ``("hub",
    "farmers_market_host")`` — or ``()`` when the cell names no ag type."""
    if vocabulary is None or not entity_kind:
        return ()
    return tuple(vocabulary.category_path(vocabulary.translate(entity_kind)))


__all__ = [
    "DECLARED_NAME", "DOCUMENT", "SANDBOX", "AgnetProfile", "Markers", "ascii_name",
    "display_name", "encode_title", "is_profile_document", "is_registrar_name", "lonlat", "markers",
    "name_key", "profile_document", "profile_head", "profiles_by_msn", "read_profiles",
    "type_path",
]
