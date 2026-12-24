"""The browser's model of the registry: regions to navigate, nodes to select,
and the profile a selected node yields.

Why this is not the map payload
-------------------------------
``network_map_viewer`` builds the *agronomics* map: it reads the
``network_sources`` manifest and yields one point per (entity x ag-profile), so
it sees 177 of the registry's 235 nodes and nothing at all about the 58 that
publish no ag profile. That is the right slice for a map of who sells food. It
is the wrong slice for a browser of the network, where a township with no farm
stand is still a node you must be able to find.

So the browser's backbone is the ``registry`` card document — one row per
distinct ``msn_id``, type-agnostic, already covering exactly the union of
``legal_entity`` + ``natural_entity`` + ``administrative_entity``. Everything
else in here enriches that backbone rather than replacing it.

The msn_profile
---------------
A node's profile is assembled by scanning **every** registrar document for rows
carrying that ``msn_id``, and emitting one section per document that has any.
Nothing enumerates which documents may contribute. That is deliberate and it is
the point: the operator's model is that an ``lcl_id`` does not *change* a
profile, it *denotes the expectation* that further detail exists, and that the
detail lives in a separate datum document for nodes with no instance of their
own. Adding that document later must be a data change, not a code change — so
this reads the sandbox, not a list.

Pure: no I/O, no MOS, no filesystem. It takes documents someone else read,
whether from the live authority or from a decoded still.
"""

from __future__ import annotations

import re
import threading
from collections import OrderedDict
from collections.abc import Iterable
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

from micyte.core import instance_baseline as _baseline
from micyte.core.datum_ops import field_registry as _fr
from micyte.core.datum_ops.datum_resolve import as_text, decode_label
from micyte.core.document_naming import document_in_sandbox, parse_canonical_document_id

from . import agnet_profiles as _agnet
from . import agnet_vocabulary as _av

SANDBOX = "registrar"

#: The card directory: one row per distinct msn_id, type-agnostic.
REGISTRY_DOCUMENT = "registry"
#: The gazetteer whose rows label region nodes.
GAZETTEER_DOCUMENT = "administrative"
#: Named jurisdictions. These drive region navigation: an administrative entity
#: names a region and says what kind of jurisdiction it is.
ADMIN_ENTITY_DOCUMENT = "administrative_entity"
#: The local classification list — lcl_id -> label, for every denotation.
#:
#: Read through :data:`LCL_DOCUMENT_NAMES`, never against one literal: the document was
#: renamed to ``lcl_domain`` on 2026-08-20 and a directory that looked up only the old name
#: would report the registrar's own classification MISSING for the whole msn browser.
LCL_DOCUMENT = _baseline.LCL_DOCUMENT
LCL_DOCUMENT_NAMES = _baseline.LOCAL_DOMAIN_NAMES
#: Per-node ag denotations: AgNet's profile document. Not a registrar document: it lives in
#: the channel's sandbox and is read through `agnet_profiles` from among whatever documents
#: the caller holds (2026-11-12; until then this named `member_ag_profiles` and looked for it
#: among the REGISTRAR's documents, where it has not been since 2026-08-05, so it read nothing).
AG_PROFILE_DOCUMENT = _agnet.DOCUMENT
AG_PROFILE_SANDBOX = "agnet"
#: Depth-9 street addresses. Split from the gazetteer only by size.
ADDRESS_DOCUMENT = "address_nodes"

# --------------------------------------------------------------------------- #
# Contact cards and profiles: two kinds of document, named once
# --------------------------------------------------------------------------- #
#: The CONTACT CARD is the ``registry`` row: one per msn, what the network publishes about a
#: node (its type, domain, website, email, and for a node that runs an instance its signature
#: and endpoint). A PROFILE is the row in the document its kind keeps. Until 2026-11-10 the
#: two were told apart only by document name, and Director's Directory drew neither as what
#: it is: the card was not drawn at all, and every profile row was one more "entry".
CARD_DOCUMENT = REGISTRY_DOCUMENT
CARD_ARCHETYPE = "msn_contact_card"

#: The label of the local-domain node whose children are the entity KINDS and whose
#: grandchildren are their subtypes. Found by LABEL, never by address: the branch was
#: re-rooted once already (``1-1-*`` to ``1-3-1-1-*``), and a module that named the address
#: would have kept offering the old one.
ENTITY_CLASS_LABEL = "entity_class"


@dataclass(frozen=True)
class ProfileDocument:
    """One profile document: which kinds it holds, and the archetype its rows are written to.

    ``kinds`` are kind LABELS from the entity_class branch. ``legal_entity`` holds informal
    entities as well as legal ones (a community garden is not incorporated, and its profile
    has the same four fields), so a kind and a document are not one-to-one.
    """

    document: str
    archetype: str
    label: str
    kinds: tuple[str, ...]


PROFILE_DOCUMENTS: tuple[ProfileDocument, ...] = (
    ProfileDocument("legal_entity", "legal_entity_profile", "Legal entity profile",
                    ("legal", "informal")),
    ProfileDocument("natural_entity", "natural_entity_profile", "Natural entity profile",
                    ("natural",)),
    ProfileDocument(ADMIN_ENTITY_DOCUMENT, "administrative_entity_profile",
                    "Administrative entity profile", ("administrative",)),
)

#: An administrative profile's TYPE is the registrar's administrative subtype, the same
#: entity_class vocabulary every other kind's type comes from. Its rows record the
#: gazetteer import's ``jurisdiction_type`` instead (city, village, township, county), which
#: is the finer fact (Ohio law tells a city from a village by population) and is kept as it
#: is. This is the one crosswalk between the two vocabularies, by subtype LABEL, so the node
#: is still found in the local domain rather than named here. Decided 2026-11-11
#: (TASK-2026-11-11-001): a value missing from it gives no type, and the Profile types tab
#: says how many rows that is.
ADMIN_SUBTYPE_OF_JURISDICTION: dict[str, str] = {
    "city": "municipal_government",
    "village": "municipal_government",
    "township": "township_government",
    "county": "county_government",
}
ADMIN_KIND_LABEL = "administrative"

#: A boundary document is NAMED for the gazetteer node it outlines, so the catalog itself says
#: which places are drawable. Ohio is 3-2-3-17; every node below it is a region of the service
#: area.
_GAZETTEER_NODE = re.compile(r"3-2-3-17(-\d+)+")

_MSN = _fr.marker_in(_fr.REGISTRAR, "msn_id")
_TITLE = _fr.marker_in(_fr.REGISTRAR, "title")
_LCL = _fr.marker_in(_fr.REGISTRAR, "lcl_id")
_DNS = _fr.marker_in(_fr.REGISTRAR, "dns")
_WEBSITE = _fr.marker_in(_fr.REGISTRAR, "website")
_SIGNATURE = _fr.marker_in(_fr.REGISTRAR, "public_signature")
_ENDPOINT = _fr.marker_in(_fr.REGISTRAR, "instance_endpoint")
_JURISDICTION = _fr.marker_in(_fr.REGISTRAR, "jurisdiction_type")
_REGION_REF = _fr.marker_in(_fr.REGISTRAR, "region_polygon_ref")

#: Marker -> readable label, so a profile row says ``dns``, not ``rf.3-1-9``. Built
#: from the field registry rather than hand-listed, so a new registrar field is
#: named here the moment it is defined there.
_FIELD_LABEL: dict[str, str] = {}
for _name, _addr in _fr.FIELD_ADDRESS[_fr.REGISTRAR].items():
    _FIELD_LABEL.setdefault(f"rf.{_addr}", _name)
# The reserved ones too, after the defined ones so a defined name wins its address. Without
# them a row's ``mailing_msn`` was a field named ``rf.3-1-62``: the profile form, which reads
# a held value by field name, showed it as an empty box, and saving the form unchanged
# posted that empty box and erased the address.
for _name, _addr in _fr.RESERVED_NEW_FIELDS.get(_fr.REGISTRAR, {}).items():
    _FIELD_LABEL.setdefault(f"rf.{_addr}", _name)
# And the BORROWED ones, last, for the same reason (2026-12-02): a business's phone is the
# borrowed ``nominal``, and until it was named here it reached the form as ``rf.3-1-31``.
# The form showed an empty Phone box for every business with a phone, and its Save, which
# posts every box, would have erased the number (0 had been: the 42 phones held on
# 2026-11-29 were all still held on 2026-12-02).
for _name, _addr in _fr.EXTRA_FIELDS.get(_fr.REGISTRAR, {}).items():
    _FIELD_LABEL.setdefault(f"rf.{_addr}", _name)

#: The county is the depth-5 gazetteer node, the municipality the depth-7 — the
#: same walk ``network_map_viewer.region_of`` does, and the same depths the map
#: and calendar filters already page by. Data-driven within those bounds: a
#: prefix is a region only if the gazetteer actually names it.
_COUNTY_DEPTH = 5
_MUNICIPALITY_DEPTH = 7


# --------------------------------------------------------------------------- #
# Row reading
# --------------------------------------------------------------------------- #
def _head(row: Any) -> list[Any]:
    raw = getattr(row, "raw", None)
    if isinstance(raw, list) and raw and isinstance(raw[0], list):
        return raw[0]
    if isinstance(raw, list):
        return raw
    return []


def _tail_label(row: Any) -> str:
    raw = getattr(row, "raw", None)
    if isinstance(raw, list) and len(raw) > 1 and isinstance(raw[1], list) and raw[1]:
        return "" if raw[1][0] is None else str(raw[1][0]).strip()
    return ""


def _pairs(head: list[Any]) -> dict[str, list[str]]:
    """``{marker: [value, ...]}`` from a ``[addr, marker, value, ...]`` head.

    A marker may repeat (a natural entity carries two ``ruiqi_id`` values, one
    per name part), so values are collected rather than overwritten.
    """
    out: dict[str, list[str]] = {}
    for i in range(1, len(head) - 1, 2):
        key = "" if head[i] is None else str(head[i]).strip()
        val = "" if head[i + 1] is None else str(head[i + 1]).strip()
        if key:
            out.setdefault(key, []).append(val)
    return out


def _first(pairs: dict[str, list[str]], marker: str) -> str:
    values = pairs.get(marker)
    return values[0] if values else ""


@lru_cache(maxsize=8192)
def decode_display_text(value: str) -> str:
    """Decode the corpus's 8-bit-aligned bit-string display encoding.

    The gazetteer and the lcl list store their labels this way. A value that is
    not one is returned untouched — several registrar documents store the same
    field as plain text, and a browser that showed one and not the other would
    be reporting an encoding choice as if it were data.

    MEMOIZED, and the decode is one `int()` rather than one per byte. MEASURED
    2026-08-30: the operator's profile page spent 1.45s of local work per render, and
    this function was 2.45s of a 4.6s cold profile — 48,601 calls driving 2.87 million
    generator evaluations. It is called once per ROW per gazetteer, and a gazetteer is
    mostly repeated place names, so the same few thousand strings are decoded over and
    over.

    Safe to cache because it is pure: a `str` in, a `str` out, no clock and no store. The
    cache is BOUNDED — an unbounded one would hold every label the process ever saw,
    including the plain-text values that take the early return. `to_bytes` is byte-identical
    to the per-byte loop it replaces (proved over 4,014 cases, including padding, an
    all-zero payload, non-UTF-8 bytes and every unaligned length).
    """
    if len(value) < 8 or len(value) % 8 or set(value) - {"0", "1"}:
        return value
    try:
        raw = int(value, 2).to_bytes(len(value) // 8, "big")
        text = raw.decode("utf-8").rstrip("\x00")
    except (ValueError, UnicodeDecodeError):
        return value
    # An all-zero payload is padding, not an empty label; keep the caller's
    # fallback rather than replacing a name with "".
    return text or value


def _document_name(document: Any) -> str:
    """The short name out of ``lv.<msn>.<sandbox>.<name>.<hash>``.

    A directory may arrive from *another instance* as a decoded still, so an
    unparseable id is untrusted input rather than a programming error: it must
    drop the document, not raise out of a surface render. Falling back to the
    positional segment keeps a document readable when only its hash is
    malformed, which is the difference between a browser that degrades and one
    that goes blank.
    """
    document_id = str(getattr(document, "document_id", "") or "")
    try:
        parsed = parse_canonical_document_id(document_id)
    except Exception:
        parsed = None
    name = getattr(parsed, "name", "") if parsed is not None else ""
    if name:
        return name
    segments = document_id.split(".")
    return segments[3] if len(segments) > 4 else ""


def registrar_documents(
    documents: Iterable[Any], *, sandbox: str = SANDBOX, msn_id: str = ""
) -> dict[str, Any]:
    """``name -> document`` for the registrar sandbox, from any document source.

    ``msn_id`` scopes to one instance's copy. The registrar is FND-only today, so the
    default keeps the name-only question; a caller holding the msn should pass it.
    """
    out: dict[str, Any] = {}
    for document in documents:
        document_id = str(getattr(document, "document_id", "") or "")
        if not document_in_sandbox(document_id, sandbox, msn_id=msn_id):
            continue
        name = _document_name(document)
        if name:
            out[name] = document
    return out


# --------------------------------------------------------------------------- #
# The model
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class Region:
    """A navigable area, named by the gazetteer and typed by an administrative entity."""

    node: str
    label: str
    depth: int
    parent: str = ""
    #: "city" / "village" / "township" / "county" — from the administrative
    #: ENTITY that governs this area, when one is registered. Empty means the
    #: gazetteer names the area but no entity has been registered for it, which
    #: is a real and common state, not a gap to paper over.
    jurisdiction_type: str = ""
    governed_by: str = ""
    node_count: int = 0


@dataclass(frozen=True)
class Node:
    """One selectable msn node — the card projection, plus where it sits."""

    msn_id: str
    title: str
    entity_kind: str = ""
    entity_kind_label: str = ""
    #: The type the node's PROFILE row has (``row_profile_type``): a ``legal_entity`` row's
    #: lcl_id (a subtype such as llc, or the kind itself), or an ``administrative_entity``
    #: row's subtype by its jurisdiction. ``entity_kind`` is the card's, which names the kind
    #: only.
    profile_type: str = ""
    profile_type_label: str = ""
    dns: str = ""
    website: str = ""
    #: base64 of the raw Ed25519 public key this node publishes. It is what makes a
    #: signed message from this node checkable by anyone holding the card — and it is
    #: therefore the ONLY place an identity key may come from: a contract that carried
    #: the key authorising it would be authorising itself. Empty for a node that runs
    #: no instance, which is most of them.
    public_signature: str = ""
    #: The https origin at which this node's instance answers contract traffic. The
    #: other half of reachability, published in the same document and for the same
    #: reason: a request must be delivered before there is a contract to carry an
    #: address. Never taken from ``dns``, which is a website. Empty for a node that
    #: runs no reachable instance.
    instance_endpoint: str = ""
    region_node: str = ""
    region_label: str = ""
    county_node: str = ""
    county_label: str = ""
    ag_profiles: tuple[str, ...] = ()


@dataclass(frozen=True)
class ProfileSection:
    """What one registrar document knows about a node."""

    document: str
    rows: tuple[dict[str, Any], ...] = ()


@dataclass(frozen=True)
class PlaceLevel:
    """One rung of the geospatial profile: the node, what it is, and whether it has an outline."""

    depth: int
    band: str
    node: str
    label: str
    has_polygon: bool = False


@dataclass(frozen=True)
class Profile:
    """The msn_profile: the default identity block, plus whatever is appended.

    ``sections`` is every registrar document carrying a row for this node. It is
    discovered, never enumerated — see the module docstring.

    ``place`` is the geospatial profile presented as an aspect of this one. It is DERIVED from
    the msn rather than stored, because the msn already is the address: walking it names the
    county, the municipality, the street and the street address, and says which of those have a
    boundary the map can draw. ``contains`` is the reciprocal — on a region node, the entities
    that sit inside it.
    """

    msn_id: str
    title: str = ""
    identity: tuple[tuple[str, str], ...] = ()
    sections: tuple[ProfileSection, ...] = ()
    place: tuple[PlaceLevel, ...] = ()
    contains: tuple[dict[str, str], ...] = ()

    @property
    def is_empty(self) -> bool:
        return not self.identity and not self.sections


@dataclass(frozen=True)
class RegistryDirectoryModel:
    """Everything the browser navigates, derived once per read."""

    nodes: tuple[Node, ...] = ()
    regions: tuple[Region, ...] = ()
    lcl_labels: dict[str, str] = field(default_factory=dict)
    entity_kinds: tuple[EntityKind, ...] = ()
    #: Documents that were expected and absent. A browser reading a partial
    #: still must say which part is missing rather than render a short list as
    #: though it were the whole registry.
    missing_documents: tuple[str, ...] = ()

    def node(self, msn_id: str) -> Node | None:
        for candidate in self.nodes:
            if candidate.msn_id == msn_id:
                return candidate
        return None


# --------------------------------------------------------------------------- #
# Building it
# --------------------------------------------------------------------------- #
#: `_gazetteer` answers, keyed on the DOCUMENT ID. A canonical id carries the content
#: hash, so two document objects with one id are one content — which is the key the
#: 2026-08-30 attempt (a `WeakKeyDictionary` on the object) did not have: the four calls
#: per profile render arrive with four distinct objects that never outlive the render, and
#: it never hit once. Keyed on the id it hits from the second call on, across renders,
#: until the document is rewritten. Four entries: the gazetteer and the address nodes
#: (~97,000 rows, the profile's warm second), and one spare pair for a second store.
#: Readers only look labels up; the dict is shared, not copied.
_GAZETTEER_LOCK = threading.Lock()
_GAZETTEER: OrderedDict[str, dict[str, str]] = OrderedDict()
_GAZETTEER_MAX = 4


def _gazetteer(document: Any) -> dict[str, str]:
    """``{msn node: display label}`` for one gazetteer-shaped document.

    Remembered by document id ONLY when the id is content-addressed (a canonical `lv.`
    id carries the version hash, so the id names the rows). A made-up id — a fixture's
    `.deadbeef` — names nothing, and remembering under it handed one suite's gazetteer to
    the next (found 2026-09-22 as an order-dependent red in the directory suite).
    """
    from micyte.core.document_naming import is_canonical_document_id

    document_id = str(getattr(document, "document_id", "") or "")
    if document_id and not is_canonical_document_id(document_id):
        document_id = ""
    if document_id:
        with _GAZETTEER_LOCK:
            hit = _GAZETTEER.get(document_id)
            if hit is not None:
                _GAZETTEER.move_to_end(document_id)
                return hit
    labels: dict[str, str] = {}
    for row in getattr(document, "rows", ()) or ():
        pairs = _pairs(_head(row))
        node = _first(pairs, _MSN)
        if not node:
            continue
        labels.setdefault(node, decode_display_text(_first(pairs, _TITLE) or _tail_label(row)))
    if document_id:
        with _GAZETTEER_LOCK:
            _GAZETTEER[document_id] = labels
            _GAZETTEER.move_to_end(document_id)
            while len(_GAZETTEER) > _GAZETTEER_MAX:
                _GAZETTEER.popitem(last=False)
    return labels


def _lcl_labels(document: Any) -> dict[str, str]:
    labels: dict[str, str] = {}
    for row in getattr(document, "rows", ()) or ():
        pairs = _pairs(_head(row))
        lcl_id = _first(pairs, _LCL)
        if not lcl_id:
            continue
        labels.setdefault(lcl_id, decode_display_text(_first(pairs, _TITLE) or _tail_label(row)))
    return labels


def local_domain_labels(documents: dict[str, Any]) -> dict[str, str]:
    """``{lcl node: label}`` from the registrar's local domain, under either of its names."""
    return _lcl_labels(next(
        (documents[name] for name in LCL_DOCUMENT_NAMES if name in documents), None))


@dataclass(frozen=True)
class EntityKind:
    """One child of the entity_class node, with its own children as subtypes."""

    node: str
    label: str
    subtypes: tuple[tuple[str, str], ...] = ()

    def holds(self, lcl_id: str) -> bool:
        """Is ``lcl_id`` this kind or one of its declared subtypes?"""
        return lcl_id == self.node or any(lcl_id == node for node, _ in self.subtypes)

    def label_of(self, lcl_id: str) -> str:
        return self.label if lcl_id == self.node else dict(self.subtypes).get(lcl_id, "")


def _children(parent: str, labels: dict[str, str]) -> list[str]:
    depth = parent.count("-") + 1
    return sorted(
        (node for node in labels
         if node.startswith(parent + "-") and node.count("-") == depth),
        key=lambda node: [int(part) if part.isdigit() else 0 for part in node.split("-")])


def entity_classes(labels: dict[str, str]) -> tuple[EntityKind, ...]:
    """The registrar's entity kinds and their subtypes, from its local domain.

    Empty when no node is labelled ``entity_class``, and empty when more than one is: two
    candidates is a vocabulary nobody can choose between, and a guess here would be offered
    to the operator as the list of types a profile may take.
    """
    roots = [node for node, label in labels.items() if label == ENTITY_CLASS_LABEL]
    if len(roots) != 1:
        return ()
    return tuple(
        EntityKind(node=kind, label=labels[kind],
                   subtypes=tuple((sub, labels[sub]) for sub in _children(kind, labels)))
        for kind in _children(roots[0], labels))


def kind_of(lcl_id: str, kinds: Iterable[EntityKind]) -> EntityKind | None:
    """The kind ``lcl_id`` names or sits under, or ``None``."""
    for kind in kinds:
        if lcl_id == kind.node or lcl_id.startswith(kind.node + "-"):
            return kind
    return None


def person_msns(by_name: dict[str, Any], kinds: Iterable[EntityKind] | None = None) -> set[str]:
    """Every msn the registrar holds as a natural person, from its documents by name
    (:func:`registrar_documents`): a ``natural_entity`` row's, and a contact card's whose type
    is the natural kind or under it (`addressing`: the kind decides). ``kinds`` defaults to
    the registrar's own entity classes."""
    if kinds is None:
        kinds = entity_classes(local_domain_labels(by_name))
    natural = [k for k in kinds if k.label == "natural"]
    out = {_first(_pairs(_head(row)), _MSN)
           for row in getattr(by_name.get("natural_entity"), "rows", ()) or ()}
    for row in getattr(by_name.get(REGISTRY_DOCUMENT), "rows", ()) or ():
        msn, lcl = row_msn_and_type(row)
        if msn and lcl and kind_of(lcl, natural) is not None:
            out.add(msn)
    out.discard("")
    return out


def profile_document_for(kind: EntityKind | None) -> ProfileDocument | None:
    """Where a kind's profiles are kept."""
    if kind is None:
        return None
    return next((doc for doc in PROFILE_DOCUMENTS if kind.label in doc.kinds), None)


def profile_document_named(name: str) -> ProfileDocument | None:
    return next((doc for doc in PROFILE_DOCUMENTS if doc.document == name), None)


#: What each depth of an msn names. The msn IS a hierarchical address, so these are bands of
#: one identifier rather than separate fields somebody has to keep in step.
PLACE_BANDS = {
    5: "county", 6: "municipality class", 7: "municipality", 8: "street", 9: "street address",
}


def boundary_nodes(documents: Iterable[Any], *, sandbox: str = SANDBOX) -> set[str]:
    """Gazetteer nodes that have a boundary document — the outlines a map can draw.

    A boundary document is NAMED for the node it outlines, so this is a read of the catalog
    rather than a list anybody maintains: publish a boundary and the place becomes selectable.
    """
    return {name for name in registrar_documents(documents, sandbox=sandbox)
            if _GAZETTEER_NODE.fullmatch(name)}


def _place_of(
    msn_id: str, labels: dict[str, str], outlines: set[str]
) -> tuple[PlaceLevel, ...]:
    levels: list[PlaceLevel] = []
    for depth, band in sorted(PLACE_BANDS.items()):
        prefix = _prefix_at(msn_id, depth)
        if not prefix:
            continue
        label = labels.get(prefix, "")
        if not label:
            continue
        levels.append(PlaceLevel(depth=depth, band=band, node=prefix, label=label,
                                 has_polygon=prefix in outlines))
    return tuple(levels)


#: The state's depth in every numbering (docs/contracts/msn_address_convention.md: "the same
#: depth means the same kind in every state"); the place bands above start at its counties.
_STATE_DEPTH = 4


def state_names(documents: Iterable[Any], msn_ids: Iterable[str], *,
                sandbox: str = SANDBOX) -> dict[str, str]:
    """``{msn: the state it sits in, as the gazetteer spells it}`` for each msn the gazetteer
    names a state for; an msn under no labelled state is left out rather than guessed.
    A reader who is told "Summit County" learns which state from this, not from the msn."""
    labels = _gazetteer(registrar_documents(list(documents), sandbox=sandbox)
                        .get(GAZETTEER_DOCUMENT))
    out: dict[str, str] = {}
    for msn_id in msn_ids:
        label = labels.get(_prefix_at(str(msn_id or ""), _STATE_DEPTH), "")
        if label:
            out[str(msn_id)] = label
    return out


def community_names(documents: Iterable[Any], msn_ids: Iterable[str], *,
                    sandbox: str = SANDBOX) -> dict[str, str]:
    """``{msn: the community it sits in, as the gazetteer spells it}``: the city, village or
    township at the municipality's depth of each msn. One under no labelled community (a
    county's own address, a node the gazetteer does not name) is left out rather than
    guessed. `state_names`'s sibling: an address says where a thing is only once it is read
    against the gazetteer."""
    labels = _gazetteer(registrar_documents(list(documents), sandbox=sandbox)
                        .get(GAZETTEER_DOCUMENT))
    out: dict[str, str] = {}
    for msn_id in msn_ids:
        label = labels.get(_prefix_at(str(msn_id or ""), _MUNICIPALITY_DEPTH), "")
        if label:
            out[str(msn_id)] = label
    return out


def _prefix_at(msn_id: str, depth: int) -> str:
    segments = msn_id.split("-")
    return "-".join(segments[:depth]) if len(segments) >= depth else ""


def _region_of(msn_id: str, labels: dict[str, str]) -> tuple[str, str]:
    """The deepest gazetteer node this msn sits under, municipality-first."""
    for depth in (_MUNICIPALITY_DEPTH, _COUNTY_DEPTH):
        prefix = _prefix_at(msn_id, depth)
        if prefix and prefix in labels:
            return prefix, labels[prefix]
    return "", ""


def card_cell(documents: Iterable[Any], msn_id: str, field: str, *,
              sandbox: str = SANDBOX, document: str = REGISTRY_DOCUMENT) -> str:
    """One cell of ``msn_id``'s card in the registry document, named as the registrar's field
    registry names it (``"email"``), or ``""``. ``document`` reads the node's row in another
    registrar document instead (a profile document: ``legal_entity``), whose rows carry the
    same field markers; the first row for the msn answers, as it does for the card.

    For a reader that publishes a cell the directory model does not carry. It is asked for
    by name so nothing wider leaves with it: the model's nodes are read by visitor-facing
    builders, and a field added there is a field every one of them could hand out."""
    marker = _fr.marker_in(_fr.REGISTRAR, field)
    by_name = registrar_documents(documents, sandbox=sandbox)
    for row in getattr(by_name.get(document), "rows", ()) or ():
        pairs = _pairs(_head(row))
        if _first(pairs, _MSN) == msn_id:
            return _first(pairs, marker)
    return ""


#: The registrar documents an entity's own facts are read from, in the order they answer: a
#: legal entity's profile row, a person's, then the contact card.
ENTITY_DOCUMENTS: tuple[str, ...] = ("legal_entity", "natural_entity", REGISTRY_DOCUMENT)
_EMAIL = _fr.marker_in(_fr.REGISTRAR, "email")
_NOMINAL = _fr.marker_in(_fr.REGISTRAR, "nominal")
_NAME_PART = _fr.marker_in(_fr.REGISTRAR, "ruiqi_id")


def entity_msns(documents: Iterable[Any], *, sandbox: str = SANDBOX) -> list[str]:
    """Every msn a registrar profile row (``legal_entity``, ``natural_entity``) names, once
    each, in document order."""
    by_name = registrar_documents(documents, sandbox=sandbox)
    out: dict[str, None] = {}
    for name in ENTITY_DOCUMENTS[:2]:
        for row in getattr(by_name.get(name), "rows", ()) or ():
            msn = _first(_pairs(_head(row)), _MSN)
            if msn:
                out.setdefault(msn, None)
    return list(out)


def entity_facts(documents: Iterable[Any], msn_ids: Iterable[str], *,
                 sandbox: str = SANDBOX, lens: Any = None) -> dict[str, dict[str, str]]:
    """``{msn: {msn, title, kind, email, phone, website}}`` — what the registrar says about
    each entity in ``msn_ids``, for a document elsewhere that names one by its msn and says
    only what the registrar does not (operator, 2026-11-28: "I only need the msn_id in the
    handywork profiles so that they can inherit that information already defined").

    A legal entity's ``legal_entity`` row answers its title, email and phone; a person's
    ``natural_entity`` row answers their email, phone and website, and their name parts
    (else its label) their name; the
    ``registry`` card answers the website (its ``dns`` when it records no website) and, for
    an entity no profile row titles, nothing else. ``kind`` is ``legal`` or ``natural`` by
    the row that answered. An msn the registrar holds no row for is absent, so a caller can
    tell "the registrar says nothing" from "the registrar says this is empty".

    Asked for by msn, so nothing wider leaves with it — the reason :func:`card_cell` gives.

    A person's values are ADDRESSED (`addressing`, operator 2026-11-28): their cells hold
    codes, and each is read through ``lens`` — opened where the reader stands for the
    person, the mask where it does not or where no lens is given. A name with any part
    masked is masked whole; it never falls back to the row's label.
    """
    from micyte.domains.registry import addressing as _ad

    wanted = {as_text(m) for m in msn_ids if as_text(m)}
    if not wanted:
        return {}
    by_name = registrar_documents(documents, sandbox=sandbox)
    out: dict[str, dict[str, str]] = {}
    # A card's cells are plain. A person's email is kept on their row, sealed, and one left
    # on their card from before that (2026-12-02) is not read out past the lens.
    people = person_msns(by_name) & wanted

    def entry(msn: str) -> dict[str, str]:
        return out.setdefault(msn, {"msn": msn, "title": "", "kind": "", "email": "",
                                    "phone": "", "website": ""})

    for name in ENTITY_DOCUMENTS:
        for row in getattr(by_name.get(name), "rows", ()) or ():
            pairs = _pairs(_head(row))
            msn = _first(pairs, _MSN)
            if msn not in wanted:
                continue
            facts = entry(msn)
            if name == REGISTRY_DOCUMENT:
                facts["website"] = facts["website"] or decode_label(
                    _first(pairs, _WEBSITE) or _first(pairs, _DNS))
                if msn not in people:
                    facts["email"] = facts["email"] or decode_label(_first(pairs, _EMAIL))
                continue
            if facts["kind"]:
                continue                       # the first profile row for the msn answers
            facts["kind"] = "legal" if name == "legal_entity" else "natural"
            if facts["kind"] == "natural":

                def said(value: Any, field: str, msn: str = msn) -> str:
                    return _ad.read(decode_label(value), subject=msn, field=field, lens=lens)

                # A person's name is their name parts, never the row's label (a label was a
                # slug of the name until the values were addressed).
                read = [said(v, "ruiqi_id") for v in pairs.get(_NAME_PART, ())]
                read = [p for p in read if p and not p.startswith("rf.")]
                title = said(_first(pairs, _TITLE), "title")
                facts["title"] = (_ad.MASK if _ad.MASK in (*read, title)
                                  else _display_name(title or " ".join(read)))
                facts["email"] = said(_first(pairs, _EMAIL), "email") or facts["email"]
                facts["phone"] = said(_first(pairs, _NOMINAL), "nominal")
                facts["website"] = decode_label(_first(pairs, _WEBSITE)) or facts["website"]
                continue
            # A slug (``acme_pressure_washing``) is read as the name a person reads, the way
            # the AgNet channel reads one (``agnet_profiles.display_name``).
            facts["title"] = _display_name(decode_label(_first(pairs, _TITLE))
                                           or decode_label(_tail_label(row)))
            facts["email"] = decode_label(_first(pairs, _EMAIL)) or facts["email"]
            facts["phone"] = decode_label(_first(pairs, _NOMINAL))
            facts["website"] = decode_label(_first(pairs, _WEBSITE)) or facts["website"]
    return out


#: A legal entity's brand colours (`color_field`), a run on its ``legal_entity`` row. Reserved
#: rather than defined, so resolved through ``markers_for`` like every reserved field.
_BRAND_COLOR = _fr.markers_in(_fr.REGISTRAR, ("brand_color",))["brand_color"]


def brand_colors(documents: Iterable[Any], msn_ids: Iterable[str], *,
                 sandbox: str = SANDBOX) -> dict[str, list[str]]:
    """``{msn: ["#rrggbb", ...]}``: each legal entity's brand colours, in the order its row
    holds them. Read from the ``legal_entity`` row only: a colour is a brand's, and a person
    has none. A cell that holds no colour (`color_field.hex_of` reads ``""``) is left out;
    an entity with no colour is absent. Asked for by msn, for :func:`entity_facts`'s
    reason."""
    from micyte.core.datum_ops.color_field import hex_of

    wanted = {as_text(m) for m in msn_ids if as_text(m)}
    if not wanted:
        return {}
    out: dict[str, list[str]] = {}
    for row in getattr(registrar_documents(documents, sandbox=sandbox).get("legal_entity"),
                       "rows", ()) or ():
        pairs = _pairs(_head(row))
        msn = _first(pairs, _MSN)
        if msn not in wanted or msn in out:
            continue                           # the first row for the msn answers
        colors = [c for c in (hex_of(v) for v in pairs.get(_BRAND_COLOR, ())) if c]
        if colors:
            out[msn] = colors
    return out


#: A legal entity's monogram (`monogram_field`), three ASCII characters on its ``legal_entity``
#: row. Reserved rather than defined, so resolved through ``markers_for`` like the colours.
_MONOGRAM = _fr.markers_in(_fr.REGISTRAR, ("monogram",))["monogram"]


def monograms(documents: Iterable[Any], msn_ids: Iterable[str], *,
              sandbox: str = SANDBOX) -> dict[str, str]:
    """``{msn: "FND"}``: each legal entity's monogram, read from its ``legal_entity`` row as
    :func:`brand_colors` reads a colour (a person has none). A cell that holds no monogram
    (`monogram_field.text_of` reads ``""``) is left out, and so is an entity without one: a
    caller that draws one anyway draws `monogram_field.initials` and says so."""
    from micyte.core.datum_ops.monogram_field import text_of

    wanted = {as_text(m) for m in msn_ids if as_text(m)}
    if not wanted:
        return {}
    out: dict[str, str] = {}
    for row in getattr(registrar_documents(documents, sandbox=sandbox).get("legal_entity"),
                       "rows", ()) or ():
        pairs = _pairs(_head(row))
        msn = _first(pairs, _MSN)
        if msn not in wanted or msn in out:
            continue
        text = text_of(_first(pairs, _MONOGRAM))
        if text:
            out[msn] = text
    return out


#: What a profile says about itself (`bio_field`), a run of title lines on its ``legal_entity``
#: row, and the picture it is shown by, an image slot on the registrar's own tree (2026-12-02).
_BIO = _fr.markers_in(_fr.REGISTRAR, ("bio",))["bio"]
#: Where a host serves a legal entity's photo, open and signed out: a business's picture is
#: published as its name is. ``<path><msn>?v=<version>``; the host answers only for a slot a
#: ``legal_entity`` row points at.
PHOTO_PATH = "/__registrar/photo/"
_PHOTO = _fr.markers_in(_fr.REGISTRAR, ("photo_ref",))["photo_ref"]


def bios(documents: Iterable[Any], msn_ids: Iterable[str], *,
         sandbox: str = SANDBOX) -> dict[str, str]:
    """``{msn: "text"}``: each legal entity's bio, its lines joined by line breaks, read from
    its ``legal_entity`` row as :func:`monograms` reads a monogram. An entity with none is
    absent. A person's is not read here: what a person says of themselves is theirs, and
    this reads what a business publishes."""
    from micyte.core.datum_ops.bio_field import text_of

    wanted = {as_text(m) for m in msn_ids if as_text(m)}
    if not wanted:
        return {}
    out: dict[str, str] = {}
    for row in getattr(registrar_documents(documents, sandbox=sandbox).get("legal_entity"),
                       "rows", ()) or ():
        pairs = _pairs(_head(row))
        msn = _first(pairs, _MSN)
        if msn not in wanted or msn in out:
            continue
        text = text_of(pairs.get(_BIO, ()))
        if text:
            out[msn] = text
    return out


def photo_src(msn: str, entry: dict[str, Any] | None) -> str:
    """The address a legal entity's photo is served at, carrying the bytes' version so a
    replaced photo is a new address; ``""`` when no file is kept for its slot."""
    if not entry:
        return ""
    version = as_text(entry.get("version_hash")).rpartition(":")[2][:16]
    return f"{PHOTO_PATH}{as_text(msn)}" + (f"?v={version}" if version else "")


def photos(documents: Iterable[Any], msn_ids: Iterable[str], *,
           sandbox: str = SANDBOX, document: str = "legal_entity") -> dict[str, str]:
    """``{msn: slot}``: the slot each ``document`` row (a legal entity's, unless a caller
    that keeps people's photos asks for ``natural_entity``) points at, on the registrar's
    own tree. Only the slot: whether a file is kept there, and whether it is an image, is the
    reader of the bytes' to say (it refuses anything else)."""
    wanted = {as_text(m) for m in msn_ids if as_text(m)}
    if not wanted:
        return {}
    out: dict[str, str] = {}
    for row in getattr(registrar_documents(documents, sandbox=sandbox).get(document),
                       "rows", ()) or ():
        pairs = _pairs(_head(row))
        msn = _first(pairs, _MSN)
        if msn not in wanted or msn in out:
            continue
        slot = _first(pairs, _PHOTO)
        if slot:
            out[msn] = slot
    return out


def _display_name(text: str) -> str:
    from micyte.domains.registry.agnet_profiles import display_name

    return display_name(text)


def build_directory_model(
    documents: Iterable[Any], *, sandbox: str = SANDBOX
) -> RegistryDirectoryModel:
    """The browser's model, from whatever documents the caller has in hand.

    An entity's ag types come from AgNet's profile document when the caller holds it; a
    caller that passes only the registrar's documents gets entities with no ag type, which
    is what they asked for.
    """
    from micyte.domains.registry import addressing as _ad

    documents = list(documents)
    by_name = registrar_documents(documents, sandbox=sandbox)
    missing = tuple(
        name
        for name in (REGISTRY_DOCUMENT, GAZETTEER_DOCUMENT, ADMIN_ENTITY_DOCUMENT)
        if name not in by_name
    )
    # The local domain, asked about as a PAIR — the same rule the anchor's two reserved
    # names have always had. Dropping it from the tuple above would have quietly stopped
    # reporting a registrar with no classification at all.
    if not any(name in by_name for name in LCL_DOCUMENT_NAMES):
        missing = (*missing, LCL_DOCUMENT)

    gazetteer = _gazetteer(by_name.get(GAZETTEER_DOCUMENT))
    lcl_labels = local_domain_labels(by_name)
    kinds = entity_classes(lcl_labels)

    # The type each profile row has (``row_profile_type``: its lcl_id, or an administrative
    # row's subtype by its jurisdiction). The first row wins, as it does for the card: a
    # second profile row for one msn is a disagreement the detail view states, not one the
    # list resolves.
    profile_types: dict[str, str] = {}
    for doc in PROFILE_DOCUMENTS:
        for row in getattr(by_name.get(doc.document), "rows", ()) or ():
            node = _first(_pairs(_head(row)), _MSN)
            profile_type = row_profile_type(row, kinds)
            if node and profile_type:
                profile_types.setdefault(node, profile_type)

    # Named jurisdictions -> the region navigation. An administrative entity's
    # region_polygon_ref IS a gazetteer node; that join is what makes the tree
    # administrative-entity-driven rather than a hardcoded list of counties.
    jurisdiction: dict[str, tuple[str, str]] = {}
    for row in getattr(by_name.get(ADMIN_ENTITY_DOCUMENT), "rows", ()) or ():
        pairs = _pairs(_head(row))
        region_ref = _first(pairs, _REGION_REF)
        if not region_ref:
            continue
        name = decode_display_text(_first(pairs, _TITLE) or _tail_label(row))
        jurisdiction.setdefault(region_ref, (_first(pairs, _JURISDICTION), name))

    # An AgNet profile's type is a node of AgNet's OWN tree (2026-11-30: the ag types left the
    # registrar's), so it is named by AgNet's labels when the caller holds that tree, and by
    # its address when it does not: never by whatever the registrar's tree keeps there.
    vocabulary = _av.vocabulary(documents)
    farm_labels = dict(vocabulary.category_labels)
    ag_profiles: dict[str, list[str]] = {}
    for profile in _agnet.read_profiles(_agnet.profile_document(documents)):
        lcl_id = vocabulary.translate(profile.entity_kind)
        if lcl_id:
            ag_profiles.setdefault(profile.msn_id, []).append(farm_labels.get(lcl_id, lcl_id))

    # A PERSON is listed by the mask (`addressing`): their name is addressed to the hidden
    # address, and a card's label is not a place to keep it. A reader who stands for them
    # re-titles the node through its lens (:func:`entity_facts`). The kind decides: a card
    # typed natural is a person's whether or not a profile row has been written for them.
    people = person_msns(by_name, kinds)
    nodes: list[Node] = []
    counts: dict[str, int] = {}
    seen: set[str] = set()
    for row in getattr(by_name.get(REGISTRY_DOCUMENT), "rows", ()) or ():
        pairs = _pairs(_head(row))
        msn_id = _first(pairs, _MSN)
        if not msn_id or msn_id in seen:
            continue
        seen.add(msn_id)
        region_node, region_label = _region_of(msn_id, gazetteer)
        county_node = _prefix_at(msn_id, _COUNTY_DEPTH)
        lcl_id = _first(pairs, _LCL)
        nodes.append(
            Node(
                msn_id=msn_id,
                title=(_ad.MASK if msn_id in people else
                       decode_display_text(_tail_label(row) or _first(pairs, _TITLE) or msn_id)),
                entity_kind=lcl_id,
                entity_kind_label=lcl_labels.get(lcl_id, lcl_id),
                profile_type=profile_types.get(msn_id, ""),
                profile_type_label=lcl_labels.get(profile_types.get(msn_id, ""), ""),
                dns=_first(pairs, _DNS),
                website=_first(pairs, _WEBSITE),
                public_signature=_first(pairs, _SIGNATURE),
                instance_endpoint=_first(pairs, _ENDPOINT),
                region_node=region_node,
                region_label=region_label,
                county_node=county_node if county_node in gazetteer else "",
                county_label=gazetteer.get(county_node, ""),
                ag_profiles=tuple(sorted(set(ag_profiles.get(msn_id, ())))),
            )
        )
        for key in {region_node, county_node} - {""}:
            counts[key] = counts.get(key, 0) + 1

    regions: list[Region] = []
    for node_id, count in counts.items():
        if node_id not in gazetteer:
            continue
        depth = node_id.count("-") + 1
        kind, governed_by = jurisdiction.get(node_id, ("", ""))
        regions.append(
            Region(
                node=node_id,
                label=gazetteer[node_id],
                depth=depth,
                parent=_prefix_at(node_id, _COUNTY_DEPTH) if depth > _COUNTY_DEPTH else "",
                jurisdiction_type=kind,
                governed_by=governed_by,
                node_count=count,
            )
        )

    return RegistryDirectoryModel(
        nodes=tuple(sorted(nodes, key=lambda n: (n.title.lower(), n.msn_id))),
        regions=tuple(sorted(regions, key=lambda r: (r.depth, r.label.lower()))),
        lcl_labels=lcl_labels,
        entity_kinds=kinds,
        missing_documents=missing,
    )


def _shown(marker: str, value: str) -> str:
    """A cell as a person reads it: a colour as ``#rrggbb`` (its 24 bits decoded as text
    are three meaningless characters), a bio line by its own reader, anything else by
    :func:`decode_display_text`. A person's ADDRESSED value is its code, left for the
    reader's lens to open (`addressing`)."""
    from micyte.domains.registry import addressing as _ad

    if _ad.is_code(value):
        return value
    if marker == _BRAND_COLOR:
        from micyte.core.datum_ops.color_field import hex_of

        return hex_of(value) or decode_display_text(value)
    if marker == _MONOGRAM:
        from micyte.core.datum_ops.monogram_field import text_of

        return text_of(value) or decode_display_text(value)
    if marker == _BIO:
        # A bio line, the blank one between paragraphs included: that one is a title of
        # zeros, which reads as nothing, never as its digits.
        from micyte.core.datum_ops.bio_field import text_of as bio_text

        return bio_text([value])
    return decode_display_text(value)


def row_view(row: Any) -> dict[str, Any]:
    """One row as a profile section shows it: address, label, and each field but the msn."""
    pairs = _pairs(_head(row))
    return {
        "datum_address": str(getattr(row, "datum_address", "") or ""),
        "label": _tail_label(row),
        "fields": [
            {"field": _FIELD_LABEL.get(marker, marker), "marker": marker,
             "value": _shown(marker, value)}
            for marker, values in pairs.items()
            for value in values
            if marker != _MSN
        ],
    }


def row_msn_and_type(row: Any) -> tuple[str, str]:
    """The ``msn_id`` a row is about, and the type (``lcl_id``) it carries, if any."""
    pairs = _pairs(_head(row))
    return _first(pairs, _MSN), _first(pairs, _LCL)


def row_jurisdiction_type(row: Any) -> str:
    """The ``jurisdiction_type`` an administrative profile row records, or ``""``."""
    return _first(_pairs(_head(row)), _JURISDICTION)


def row_profile_type(row: Any, kinds: Iterable[EntityKind]) -> str:
    """The type node a profile row has: its own ``lcl_id``, else, for an administrative row,
    the subtype its ``jurisdiction_type`` crosses to (:data:`ADMIN_SUBTYPE_OF_JURISDICTION`).
    ``""`` when it has neither, or when the crosswalk names no subtype the local domain holds.
    """
    _, lcl_id = row_msn_and_type(row)
    if lcl_id:
        return lcl_id
    subtype = ADMIN_SUBTYPE_OF_JURISDICTION.get(row_jurisdiction_type(row), "")
    if not subtype:
        return ""
    admin = next((kind for kind in kinds if kind.label == ADMIN_KIND_LABEL), None)
    if admin is None:
        return ""
    return next((node for node, label in admin.subtypes if label == subtype), "")


def is_placeholder_msn(msn_id: str) -> bool:
    """Is this msn a place followed only by zeros (``3-2-3-17-0-0-0-0-0-0``)?

    No SAMRAS ordinal is 0, so a run of zeros names no county, street or house: it is where an
    entity with no address yet was filed. Measured 2026-11-11, four different people share one;
    an occupant ordinal under it would invent a house, so each needs their address first.
    """
    parts = str(msn_id or "").split("-")
    tail = parts[4:]
    return bool(tail) and all(part == "0" for part in tail)


def is_self_title_row(row: Any) -> bool:
    """Is this a document's bare self-title row (one ``title`` and nothing else)?

    The ``text_note`` archetype's second reading: ``registry`` opens with ``4-1-1`` titled
    "registry", as 51 other documents open with theirs. It names the document; it is not a
    card with its msn missing.
    """
    pairs = _pairs(_head(row))
    return list(pairs) == [_TITLE] and len(pairs[_TITLE]) == 1


def card_row(documents: dict[str, Any], msn_id: str) -> Any | None:
    """The node's contact card row, or ``None``. The first row wins, as it does in the model."""
    for row in getattr(documents.get(CARD_DOCUMENT), "rows", ()) or ():
        if _first(_pairs(_head(row)), _MSN) == msn_id:
            return row
    return None


def build_profile(
    documents: Iterable[Any],
    msn_id: str,
    *,
    model: RegistryDirectoryModel | None = None,
    sandbox: str = SANDBOX,
) -> Profile:
    """The msn_profile for one node.

    The default identity block comes from the card. Every registrar document
    with a row for this node then appends a section — including documents this
    module has never heard of.
    """
    if not msn_id:
        return Profile(msn_id="")

    documents = tuple(documents)
    by_name = registrar_documents(documents, sandbox=sandbox)
    model = model or build_directory_model(documents, sandbox=sandbox)
    node = model.node(msn_id)

    identity: list[tuple[str, str]] = [("msn_id", msn_id)]
    if node is not None:
        if node.entity_kind:
            identity.append(
                ("entity kind", f"{node.entity_kind_label} ({node.entity_kind})")
            )
        if node.region_label:
            identity.append(("region", node.region_label))
        if node.county_label and node.county_label != node.region_label:
            identity.append(("county", node.county_label))
        if node.dns:
            identity.append(("dns", node.dns))
        if node.website:
            identity.append(("website", node.website))
        if node.ag_profiles:
            identity.append(("ag profiles", ", ".join(node.ag_profiles)))

    sections: list[ProfileSection] = []
    for name in sorted(by_name):
        # The card is the identity block above; repeating it as a section would
        # show the operator the same six values twice.
        if name == REGISTRY_DOCUMENT:
            continue
        rows = [row_view(row) for row in getattr(by_name[name], "rows", ()) or ()
                if _first(_pairs(_head(row)), _MSN) == msn_id]
        if rows:
            sections.append(ProfileSection(document=name, rows=tuple(rows)))
    # AgNet's profile of the node, when the caller holds it: the channel's document, in the
    # channel's numbering, so it is matched through its own reader rather than `_MSN`.
    agnet = _agnet.profile_document(documents)
    if agnet is not None:
        own = {p.datum_address for p in _agnet.read_profiles(agnet) if p.msn_id == msn_id}
        rows = [row_view(row) for row in getattr(agnet, "rows", ()) or ()
                if str(getattr(row, "datum_address", "")) in own]
        if rows:
            sections.append(ProfileSection(document=AG_PROFILE_DOCUMENT, rows=tuple(rows)))

    gazetteer = _gazetteer(by_name.get(GAZETTEER_DOCUMENT))
    addresses = _gazetteer(by_name.get(ADDRESS_DOCUMENT))
    outlines = boundary_nodes(documents, sandbox=sandbox)
    place = _place_of(msn_id, {**gazetteer, **addresses}, outlines)

    # A region node is browsable in its own right: selecting an outline on the map has to lead
    # somewhere, and where it leads is the entities standing on that ground.
    contains = tuple(
        {"msn_id": other.msn_id, "title": other.title,
         "entity_kind": other.entity_kind_label or other.entity_kind}
        for other in model.nodes
        if other.msn_id != msn_id and other.msn_id.startswith(msn_id + "-")
    ) if msn_id in gazetteer else ()

    return Profile(
        msn_id=msn_id,
        title=node.title if node is not None else (gazetteer.get(msn_id) or msn_id),
        identity=tuple(identity),
        sections=tuple(sections),
        place=place,
        contains=contains,
    )


__all__ = [
    "ADMIN_ENTITY_DOCUMENT",
    "AG_PROFILE_DOCUMENT",
    "CARD_ARCHETYPE",
    "CARD_DOCUMENT",
    "ENTITY_CLASS_LABEL",
    "ENTITY_DOCUMENTS",
    "GAZETTEER_DOCUMENT",
    "LCL_DOCUMENT",
    "PROFILE_DOCUMENTS",
    "REGISTRY_DOCUMENT",
    "SANDBOX",
    "EntityKind",
    "Node",
    "Profile",
    "ProfileDocument",
    "ProfileSection",
    "Region",
    "RegistryDirectoryModel",
    "build_directory_model",
    "build_profile",
    "card_row",
    "community_names",
    "decode_display_text",
    "entity_classes",
    "entity_facts",
    "entity_msns",
    "kind_of",
    "local_domain_labels",
    "person_msns",
    "profile_document_for",
    "profile_document_named",
    "registrar_documents",
    "row_msn_and_type",
    "row_view",
    "state_names",
]
