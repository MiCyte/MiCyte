"""Channels DECLARED by their sandbox — the register read from data, not from classes.

Before this, the register held only the channels somebody had written a Python class for,
so a sandbox provisioned to support a public channel was not one until code was written for
it, and every surface that lists channels missed it. A channel should follow from the data
that says it exists, and every surface should follow from the channel.

The hosted-channel convention already says what makes a sandbox a channel: an anchor and a
``channel_profile`` document, its KIND MARKER (``SandboxInstance.is_channel``). This module
reads that document into a :class:`DeclaredChannel` and registers it into the one register,
so the profile's Channels row, the open catalog every site reads, the palette, the governing
app's preview tab and the session routes all find it with no code of their own. A channel
with a class keeps it; a declaration never shadows one.

THE DOCUMENT, in the sandbox's own numbering (the markers are the field registry's, so the
same rows mean the same thing however the sandbox numbers its fields)::

    0-0-1   ["channel_profile"]
    7-3-1   msn_id = the host, title = the channel id              [<channel id>]
    4-1-1   nominal = open | closed                                [access]
    4-1-2   nominal = a channel type, or absent                    [channel_type]
    4-1-3   title = the label a visitor reads                      [label]
    4-1-4   title = one sentence                                   [summary]
    4-2-N   nominal = the tab's KIND, title = its label,
            lcl_id = its subject node (members, classes), or for a
            places or soon tab the node whose glyph it wears       [tab_<id>]

TABS ARE DRAWN BY KIND, so a new channel needs no renderer: ``members`` — the documents under
an objects group, read by the generic project reader (head fields, then texts and photos per
class node), searchable, each opening as its page; ``classes`` — a class subtree, a leaf
filtering the members; ``places`` — the places the members name, shaded on the registrar's
outlines, an area filtering the members; ``soon`` — a label and nothing else yet; ``taxa`` —
the sandbox's own ``txa`` tree, drawn by the Almanac's browser from the Almanac's dataset
(`micyte.tools.taxonomy_browser.build_dataset`), each profile's photograph at this channel's
own artifact route. A channel whose one tab is ``taxa`` holds no member and nothing to join:
the only profiles it serves are the ones a taxon carries.

WHAT IT LOOKS LIKE IS THE TREE'S (2026-11-24). The session's head wears the channel's own node
(`LocalDomainLog.identity`: meta's sixth child, else the sandbox's fifth) — its label the
title, its glyph the mark — and each tab's button wears whatever its ``lcl_id`` node wears. A
glyph slot wears itself, so a tab with nothing to show from the tree may name the glyph
directly. Every face is decoded once, into the payload's ``icons``. No count is sent: the
operator, "Those make no sense and shouldn't exist, only hover titles on nodes."

READ-ONLY, as every channel is: a session names no write route, and a photograph is served
only through ``/__channel/<id>/artifact/<slot>``, which answers only for a slot a member of
the channel shows, or a taxon's profile on a ``taxa`` tab (:func:`shown_artifacts`).
"""

from __future__ import annotations

import json
import re
import threading
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any

from micyte.core.datum_ops.datum_resolve import as_text, decode_label, iter_marker_pairs
from micyte.core.web_address import website_url
from micyte.domains.registry import addressing as _ad
from micyte.engine import Engine, as_engine, engine_handed

from . import ACCESS_CLASSES, CHANNEL_REGISTRY, register

CHANNEL_PROFILE = "channel_profile"
TENANT = "fnd"
CONTAINER = "channel_session"
SESSION_SCHEMA = "mycite.v2.channel.declared.session.v1"

MEMBERS, CLASSES, PLACES, SOON, TAXA = "members", "classes", "places", "soon", "taxa"
#: kind -> whether its tab NEEDS a subject node. A places, soon or taxa tab may still name
#: one, for the glyph its button wears; nothing else of that tab reads it.
TAB_KINDS: dict[str, bool] = {MEMBERS: True, CLASSES: True, PLACES: False, SOON: False,
                              TAXA: False}

IDENTITY_ROW = "7-3-1"
SETTING_ROWS = {"access": "4-1-1", "channel_type": "4-1-2", "label": "4-1-3", "summary": "4-1-4"}
TAB_FAMILY = "4-2"
#: The filters a members tab is narrowed by, each picked on another tab: a place on the
#: map, a kind under a class. Each box wears the sandbox's glyph of this TITLE, found by title
#: as the default glyph is, else its tab's own (the operator's mock-up, 2026-11-24: a pin and
#: a funnel, top left, "whether on map, jobs or profiles").
FILTERS = ((PLACES, "place", "pin"), (CLASSES, "kind", "funnel"))
#: The one search's drawer button, and the filter no tab picks: a member's general trade
#: (2026-11-26, the operator: "a location, a service type or a handyman type").
FUNNEL_GLYPH = "funnel"
TRADE_FILTER = "trade"
#: The head fields a member card shows as ways to reach the member, and what to call them.
CONTACT_FIELDS = (("nominal", "Phone"), ("website", "Website"), ("email", "Email"))
#: What a reader with no contract is served in place of a PERSON's name, email and number:
#: the addressing rule's mask (`micyte.domains.registry.addressing`), one constant for every
#: reader that shows one.
MASK = _ad.MASK
#: A person's contact fields served masked. The website stays plain: it is how an instance
#: reaches them to make a contract.
_ADDRESSED = frozenset({"nominal", "email"})
_ID = re.compile(r"[a-z][a-z0-9_]{0,31}")
#: A ``title`` cell holds 64 ASCII characters (``labels.TITLE_BITS``).
TEXT_CHARS = 64


def _fits(text: str) -> bool:
    try:
        return len(as_text(text).encode("ascii")) <= TEXT_CHARS
    except UnicodeEncodeError:
        return False


@dataclass(frozen=True)
class TabSpec:
    id: str
    kind: str
    label: str
    subject: str = ""

    def to_dict(self) -> dict[str, str]:
        return {"id": self.id, "kind": self.kind, "label": self.label, "subject": self.subject}


@dataclass(frozen=True)
class ChannelSpec:
    channel_id: str
    label: str
    access: str = "open"
    channel_type: str = ""
    summary: str = ""
    tabs: tuple[TabSpec, ...] = ()

    def problems(self) -> list[str]:
        from .types import CHANNEL_TYPES

        out: list[str] = []
        if not _ID.fullmatch(self.channel_id):
            out.append(f"channel id {self.channel_id!r} is not a lower-case token")
        if not self.label.strip():
            out.append("a channel needs a label")
        if self.access not in ACCESS_CLASSES:
            out.append(f"access {self.access!r} is not one of {ACCESS_CLASSES}")
        if self.channel_type and self.channel_type not in CHANNEL_TYPES:
            out.append(f"channel type {self.channel_type!r} is not one of {tuple(CHANNEL_TYPES)}")
        if not self.tabs:
            out.append("a channel needs at least one tab")
        for what, text in (("label", self.label), ("summary", self.summary),
                           *((f"tab {t.id!r} label", t.label) for t in self.tabs)):
            if not _fits(text):
                out.append(f"the {what} must be at most {TEXT_CHARS} plain characters")
        seen: set[str] = set()
        for tab in self.tabs:
            if not _ID.fullmatch(tab.id) or tab.id in seen:
                out.append(f"tab id {tab.id!r} is not a lower-case token used once")
            seen.add(tab.id)
            if tab.kind not in TAB_KINDS:
                out.append(f"tab {tab.id!r} has kind {tab.kind!r}; expected one of {tuple(TAB_KINDS)}")
            elif TAB_KINDS[tab.kind] and not tab.subject:
                out.append(f"tab {tab.id!r} ({tab.kind}) names no subject node")
        if any(t.kind in (CLASSES, PLACES) for t in self.tabs) and not any(
                t.kind == MEMBERS for t in self.tabs):
            out.append("a classes or places tab filters a members tab, and there is none")
        return out


# --------------------------------------------------------------------------- the document
def _markers(namespace: str) -> dict[str, str]:
    from micyte.core.datum_ops import field_registry as fr

    return {name: fr.marker_in(namespace, name) for name in ("msn_id", "title", "nominal", "lcl_id")}


def channel_profile_rows(spec: ChannelSpec, *, msn_id: str,
                         namespace: str) -> list[tuple[str, list[Any]]]:
    """``(datum_address, raw)`` for every row of ``spec``'s ``channel_profile``."""
    from micyte.core.datum_ops.labels import encode_label_bits

    m = _markers(namespace)
    rows: list[tuple[str, list[Any]]] = [
        ("0-0-1", [["0-0-1"], [CHANNEL_PROFILE]]),
        (IDENTITY_ROW, [[IDENTITY_ROW, m["msn_id"], as_text(msn_id), m["title"],
                         encode_label_bits(spec.channel_id)], [spec.channel_id]]),
        (SETTING_ROWS["access"], [[SETTING_ROWS["access"], m["nominal"], spec.access], ["access"]]),
    ]
    if spec.channel_type:
        address = SETTING_ROWS["channel_type"]
        rows.append((address, [[address, m["nominal"], spec.channel_type], ["channel_type"]]))
    for name, value in (("label", spec.label), ("summary", spec.summary)):
        if as_text(value):
            address = SETTING_ROWS[name]
            rows.append((address, [[address, m["title"], encode_label_bits(value)], [name]]))
    for index, tab in enumerate(spec.tabs, start=1):
        address = f"{TAB_FAMILY}-{index}"
        head = [address, m["nominal"], tab.kind, m["title"], encode_label_bits(tab.label)]
        if tab.subject:
            head += [m["lcl_id"], tab.subject]
        rows.append((address, [head, [f"tab_{tab.id}"]]))
    return rows


def _token(value: Any) -> str:
    """A ``nominal`` cell as text: plain, or the older 8-bits-per-character spelling, which
    `decode_label` reads (it stops at a NUL and drops what is not printable)."""
    return decode_label(value).strip()


def read_channel_profile(document: Any, *, namespace: str) -> tuple[ChannelSpec | None, list[str]]:
    """``(spec, problems)`` for a ``channel_profile`` written by :func:`channel_profile_rows`."""
    m = _markers(namespace)
    channel_id, settings, tabs = "", {}, []
    for row in getattr(document, "rows", ()) or ():
        raw = getattr(row, "raw", None)
        if not (isinstance(raw, list) and raw and isinstance(raw[0], list) and raw[0]):
            continue
        address = as_text(getattr(row, "datum_address", "")) or as_text(raw[0][0])
        label = as_text(raw[1][0]) if len(raw) > 1 and isinstance(raw[1], list) and raw[1] else ""
        first = {marker: as_text(value)
                 for marker, value in reversed(list(iter_marker_pairs(raw[0])))}
        if address == IDENTITY_ROW:
            channel_id = decode_label(first.get(m["title"], "")) or label
        elif address in SETTING_ROWS.values():
            name = next(k for k, v in SETTING_ROWS.items() if v == address)
            settings[name] = (decode_label(first.get(m["title"], "")) if name in ("label", "summary")
                              else _token(first.get(m["nominal"], "")))
        elif address.startswith(TAB_FAMILY + "-") and label.startswith("tab_"):
            tabs.append((address, TabSpec(id=label[4:], kind=_token(first.get(m["nominal"], "")),
                                          label=decode_label(first.get(m["title"], "")) or label[4:],
                                          subject=first.get(m["lcl_id"], ""))))
    if not channel_id:
        return None, ["the channel_profile names no channel (no identity row in this numbering)"]
    tabs.sort(key=lambda pair: [int(p) for p in pair[0].split("-") if p.isdigit()])
    spec = ChannelSpec(channel_id=channel_id, label=settings.get("label") or channel_id,
                       # FAIL CLOSED: the writer always writes the access row, so a
                       # document without a readable one is damaged, and damage is not
                       # permission to serve the channel signed-out.
                       access=settings.get("access") or "closed",
                       channel_type=settings.get("channel_type", ""),
                       summary=settings.get("summary", ""), tabs=tuple(t for _a, t in tabs))
    problems = spec.problems()
    return (None if problems else spec), problems


# --------------------------------------------------------------------------- the channel
class DeclaredChannel:
    """A channel its sandbox declares. Built by :func:`register_declared`, never by hand."""

    #: The session reads which tab and which filters were asked for.
    wants_surface_query = True

    def __init__(self, spec: ChannelSpec, *, sandbox: str, host_msn: str,
                 governed_by: str = "") -> None:
        self.spec = spec
        self.channel_id = spec.channel_id
        self.label = spec.label
        self.summary = spec.summary
        self.access = spec.access
        self.channel_type = spec.channel_type
        self.sandbox = sandbox
        self.host_msn = host_msn
        self.icon = spec.channel_id
        self.tabs = tuple(tab.id for tab in spec.tabs)
        self.tab_specs = tuple(tab.to_dict() for tab in spec.tabs)
        self.governed_by = (governed_by, "") if governed_by else ()

    @engine_handed
    def build_panel_payload(self, *, engine: Engine, sandbox_id: str,
                            document_id: str, datum_address: str,
                            extra_query: dict[str, Any] | None = None) -> dict[str, Any]:
        del sandbox_id, document_id, datum_address
        return build_session(self, engine, query=extra_query or {})


def _head(channel: DeclaredChannel, active: str) -> dict[str, Any]:
    return {"container": CONTAINER, "schema": SESSION_SCHEMA,
            "channel": {"channel_id": channel.channel_id, "label": channel.label,
                        "summary": channel.summary, "access": channel.access,
                        "channel_type": channel.channel_type, "tabs": list(channel.tabs),
                        "tab_specs": [dict(t) for t in channel.tab_specs]},
            "active_tab": active, "sections": {}}


class _World:
    """One read of the channel's sandbox: its tree, its numbering, the archetype library."""

    def __init__(self, channel: DeclaredChannel, engine: Engine) -> None:
        engine = as_engine(engine)
        from micyte.core import archetypes as arc
        from micyte.core.datum_ops import field_registry as fr
        from micyte.core.datum_ops import local_domain as ld
        from micyte.core.instance_baseline import LCL_DOCUMENT

        self.channel = channel
        self.engine = engine
        self.store = engine.store
        self.namespace = fr.namespace_for_sandbox(channel.sandbox, msn_id=channel.host_msn)
        self.registry = arc.registry_for(self.store.read_documents_by_sandbox(
            tenant_id=TENANT, sandbox=arc.ARCHETYPE_SANDBOX))
        tree = self._document(LCL_DOCUMENT)
        self.log = ld.read_log(tree) if tree is not None else None
        self._filed: dict[str, dict[str, Any]] | None = None
        self._space: Any = None
        self._counties: dict[str, dict[str, str]] = {}
        self._communities: dict[str, dict[str, str]] = {}
        self._booleans: frozenset[str] | None = None

    def _document(self, name: str) -> Any:
        document_id = self.store.document_id_for(tenant_id=TENANT, msn_id=self.channel.host_msn,
                                                 sandbox=self.channel.sandbox, name=name)
        return (self.store.read_authoritative_document(tenant_id=TENANT, document_id=document_id)
                if document_id else None)

    def space(self) -> Any:
        """The registry of places the sandbox reads, as an address space, built once: the
        members' places and the map's backdrop both ask it."""
        if self._space is None:
            from micyte.tools._address_space import address_space_for
            from micyte.tools._node_names import name_index_for

            names = name_index_for(self.store, tenant_id=TENANT, sandbox=self.channel.sandbox,
                                   registry=self.registry)
            self._space = address_space_for(names, key_field="msn_id")
        return self._space

    def subjects(self, msns: Any) -> dict[str, dict[str, Any]]:
        """What the registrar says about each member's SUBJECT — the entry its head names by
        ``msn_id`` — read from the registrar's small profile and card documents by name
        (`directory.entity_facts`). A member says only what the channel adds (2026-11-28,
        AgNet's rule), so its name and contact are these, and so are a business's brand
        colours and monogram (`directory.brand_colors`, `directory.monograms`): the operator,
        2026-11-30, "a part of the legal entity profile native to registrar and ... another
        facet of the inherited information"."""
        from micyte.domains.registry import directory as _dir

        wanted = [as_text(m) for m in msns if as_text(m)]
        if not wanted:
            return {}
        documents = []
        for name in _dir.ENTITY_DOCUMENTS:
            document_id = self.store.document_id_for(tenant_id=TENANT, sandbox=_dir.SANDBOX,
                                                     name=name)
            document = (self.store.read_authoritative_document(tenant_id=TENANT,
                                                               document_id=document_id)
                        if document_id else None)
            if document is not None:
                documents.append(document)
        facts: dict[str, dict[str, Any]] = dict(_dir.entity_facts(documents, wanted))
        colors = _dir.brand_colors(documents, wanted)
        letters = _dir.monograms(documents, wanted)
        # Its own words and its picture (2026-12-02), the registrar's too. The picture is on
        # the registrar's tree, served by the host's open photo route (`directory.PHOTO_PATH`).
        said_of = _dir.bios(documents, wanted)
        shown = _dir.photos(documents, wanted)
        filed = (self.store.artifacts_filed_in(tenant_id=TENANT, msn_id=self.channel.host_msn,
                                               sandbox=_dir.SANDBOX) if shown else {})
        for msn, said in facts.items():
            said["colors"] = colors.get(msn, [])
            said["monogram"] = letters.get(msn, "")
            said["bio"] = said_of.get(msn, "")
            said["photo"] = _dir.photo_src(msn, filed.get(shown.get(msn, "")))
        return facts

    def booleans(self) -> frozenset[str]:
        """The fields the sandbox's anchor types as yes/no (`boolean_field`), read once."""
        if self._booleans is None:
            from micyte.core.datum_ops.boolean_field import boolean_fields

            anchor = self._document("anchor")
            self._booleans = frozenset(
                boolean_fields(anchor, namespace=self.namespace) if anchor is not None else ())
        return self._booleans

    def filed(self) -> dict[str, dict[str, Any]]:
        if self._filed is None:
            self._filed = self.store.artifacts_filed_in(
                tenant_id=TENANT, msn_id=self.channel.host_msn, sandbox=self.channel.sandbox)
        return self._filed

    def stop_for(self, node: str) -> str:
        """Where a kind's label starts: below the class a classes tab names when the kind is
        under one (``exterior / fence``), else below the tree's class branch — never the
        tree's own scaffolding (``local_domain / classes``)."""
        roots = [t.subject for t in self.channel.spec.tabs if t.kind == CLASSES and t.subject]
        under = [r for r in roots if node.startswith(r + "-")]
        if under:
            return max(under, key=len)
        root = getattr(self.log, "class_root", "") if self.log is not None else ""
        return root if root and node.startswith(root + "-") else ""

    def path_label(self, node: str, *, stop: str = "") -> str:
        """``exterior / fence`` — a node's label after its parents', below ``stop``."""
        parts: list[str] = []
        current = node
        while current and current != stop and self.log is not None:
            label = self.log.label_of(current)
            if not label:
                break
            parts.append(label)
            current = current.rpartition("-")[0]
        return " / ".join(reversed(parts))


def _photo_src(channel: DeclaredChannel, slot: str, entry: dict[str, Any]) -> str:
    from micyte.core.datum_ops.trade_profile import photo_version

    version = photo_version(entry)
    return f"/__channel/{channel.channel_id}/artifact/{slot}" + (f"?v={version}" if version else "")


def _counties(world: _World, states: set[str]) -> dict[str, str]:
    """``{county msn: "Summit County"}`` for every named county of ``states``, from the
    registry of places the sandbox reads. Each state's is kept on ``world``: a session asks
    for the members' places and again for the map's backdrop."""
    from micyte.tools._place import counties_of

    out: dict[str, str] = {}
    for state in sorted({as_text(s) for s in states if s}):
        if state not in world._counties:
            world._counties[state] = {
                county["msn"]: county["label"] for county in counties_of(world.space(), state)}
        out.update(world._counties[state])
    return out


def _communities(world: _World, counties: set[str]) -> dict[str, str]:
    """``{community msn: "Hudson City"}`` for every named community of ``counties``, kept on
    ``world`` per county."""
    from micyte.tools._place import communities_of

    out: dict[str, str] = {}
    space = None
    for county in sorted({as_text(c) for c in counties if c}):
        if county not in world._communities:
            space = space or world.space()
            world._communities[county] = {
                place["msn"]: place["label"] for place in communities_of(space, county)}
        out.update(world._communities[county])
    return out


def _place_labels(world: _World, places: set[str]) -> dict[str, str]:
    """The labels of the counties and communities ``places`` names."""
    from micyte.domains.registry import levels

    named = _counties(world, {levels.ancestor(p, levels.STATE) for p in places if p})
    named.update(_communities(world, {levels.ancestor(p, levels.COUNTY) for p in places
                                      if levels.depth_of(p) == levels.MUNICIPALITY}))
    return {p: named[p] for p in places if p in named}


def _place_index(world: _World, members: list[dict[str, Any]]) -> list[list[str]]:
    """``[[msn, label], ...]`` for the one search to find a place in: every county of the
    states the channel is hosted in and its members name, and the communities of each county
    a member works. A community is in its county by address (its msn begins with the
    county's), so the viewer nests them itself.

    Only the worked counties' communities: one in a county nobody works finds nobody, and all
    of a state's are thousands (Ohio's registry: 2,232, 96 KB of every visitor's session).
    """
    from micyte.domains.registry import levels

    states = {levels.ancestor(world.channel.host_msn, levels.STATE),
              *(levels.ancestor(place["msn"], levels.STATE)
                for card in members for place in card["places"])} - {""}
    counties = _counties(world, states)
    worked = {levels.ancestor(place["msn"], levels.COUNTY)
              for card in members for place in card["places"]} & set(counties)
    places = {**counties, **_communities(world, worked)}
    return [[msn, label] for msn, label in sorted(places.items(), key=lambda kv: (kv[1].lower(), kv[0]))]


def addressed(card: dict[str, Any], *, person: bool) -> dict[str, Any]:
    """``card`` as a reader with no contract is served it: a person's name, email and number
    masked and marked ``masked``; a business's as it is.

    Every reader of a channel session is such a reader today (no contract re-addresses a
    value yet), so a person is masked for all of them, the open page included."""
    if not person:
        return card
    return {**card, "title": MASK, "masked": True,
            "contact": [{"field": c["field"], "label": c["label"], "value": MASK, "href": ""}
                        if c["field"] in _ADDRESSED else c for c in card["contact"]]}


def addressed_person(person: dict[str, Any]) -> dict[str, Any]:
    """One of a business's people as a reader with no contract is served them: the name,
    picture and bio that say WHO they are held back and marked ``masked``; their role and
    the kinds of work they do as they are.

    The channel's rule for a person (:func:`addressed`), carried to the people a business
    lists (2026-11-29). Every reader is such a reader today. What a page shows of a person
    is decided here and nowhere else: the photograph route serves a personnel picture only
    when this leaves it in (:func:`shown_artifacts` reads the addressed cards)."""
    return {**person, "name": MASK, "face": {}, "bio": [], "masked": True}


def _personnel(world: _World, node: str) -> list[dict[str, Any]]:
    """The people a workmen profile lists, the principal first: each a ``personnel_profile``
    on a child of the profile's node (the tree says who works for whom)."""
    from micyte.core.datum_ops import trade_profile as tp

    log = world.log
    images = tp.image_slots(log)
    people = []
    for child, entry in log.children_of(node).items():
        slot = as_text(entry.slot)
        document = world._document(slot) if slot else None
        declared = as_text((getattr(document, "document_metadata", None) or {}).get("archetype"))
        if document is None or declared != tp.PERSONNEL_PROFILE:
            continue
        person = tp.read_personnel_profile(document, registry=world.registry,
                                           namespace=world.namespace)
        if person is not None and person.node == child:
            people.append(person)
    out = []
    for person in tp.ordered_personnel(people):
        filed = world.filed().get(person.logo) if person.logo in images else None
        out.append({
            "name": person.name, "principal": person.principal,
            "face": ({"logo": person.logo, "src": _photo_src(world.channel, person.logo, filed)}
                     if filed else {}),
            "services": [world.path_label(s, stop=world.stop_for(s)) for s in person.services
                         if s in log.entries],
            "bio": list(person.bio)})
    return out


def _is_person(card: dict[str, Any], said: dict[str, str] | None) -> bool:
    """Whether a member is a person: the registrar's kind for the entry it names, which is the
    fact (a new profile is drawn as a person until the page says otherwise); the profile's own
    archetype only where the registrar holds no entry."""
    kind = as_text((said or {}).get("kind"))
    return kind == "natural" if kind else card["kind"] == "natural_entity"


def _contact(values: dict[str, str]) -> list[dict[str, str]]:
    """``[{field, label, value, href}]`` for the contact fields that hold a value, each as
    the link a page draws: ``mailto:``, ``tel:``, or a web address read as one."""
    contact = []
    for name, label in CONTACT_FIELDS:
        value = as_text(values.get(name))
        if value:
            href = ("mailto:" + value if name == "email" else
                    "tel:" + re.sub(r"[^0-9+]", "", value) if name == "nominal" else
                    website_url(value))
            if href:
                contact.append({"field": name, "label": label, "value": value, "href": href})
    return contact


def _members(world: _World, group: str) -> list[dict[str, Any]]:
    """Every document the tree keeps under ``group``, as the card and page a visitor sees.

    Found from the TREE (a member is what a node under the group denotes), read by the
    generic project reader: the head's fields whatever its archetype, then the texts and
    photographs kept per class node. A head field the anchor types as yes/no is one of the
    member's ``flags`` when it is on, named by its field for the viewer's lens to read.

    A member's head names its SUBJECT by ``msn_id``: the registrar entry it is about, whose
    name and contact the card shows (`_World.subjects`); the places it serves are its
    ``service_area_msn`` cells. A PROFILE's head (a person's or a business's, `trade_profile`)
    also gives the card its
    ``face``: the logo it names where this tree files that photograph, else the glyph of the
    figure it is drawn with; and its ``trade``, the label of the `industry_type` node it names.
    ``connected`` — the profile is joined to the channel as an alias — is said apart from the
    flags: it is a fact about the channel, not one the member states to visitors.

    A PERSON's card (`_is_person`) is served `addressed`: name, email and number masked.
    """
    from micyte.core.datum_ops import trade_profile as tp
    from micyte.core.datum_ops.boolean_field import is_on
    from micyte.core.datum_ops.project_document import read_project
    from micyte.core.datum_ops.trade_profile import image_slots

    log = world.log
    if log is None or not group:
        return []
    images = image_slots(log)
    yes_no = world.booleans()
    cards: list[dict[str, Any]] = []
    for node, entry in log.children_of(group).items():
        slot = as_text(entry.slot)
        document = world._document(slot) if slot else None
        if document is None:
            continue
        view = read_project(document, registry=world.registry, namespace=world.namespace)
        archetype, head = tp.head_of(view.extras)
        heads = [head] if head is not None else [h for rows in view.extras.values() for h in rows]
        if not heads:
            continue
        fields = heads[0].get("fields") or {}

        def first(name: str, fields: dict = fields) -> str:
            return as_text((fields.get(name) or [""])[0])

        sections = []
        for kind in sorted({*view.texts, *view.artifacts},
                           key=lambda a: [int(p) for p in a.split("-") if p.isdigit()]):
            photos = []
            for item in view.artifacts.get(kind, ()):
                photo = as_text(item.get("slot"))
                filed = world.filed().get(photo)
                if photo in images and filed:
                    photos.append({"slot": photo, "src": _photo_src(world.channel, photo, filed)})
            sections.append({
                "node": kind, "label": world.path_label(kind, stop=world.stop_for(kind)),
                "paragraphs": [as_text(t.get("text")) for t in view.texts.get(kind, ())
                               if as_text(t.get("text"))],
                "photos": photos})
        contact = _contact({name: decode_label(first(name)) if name in ("email", "website")
                            else first(name) for name, _label in CONTACT_FIELDS})
        feature = next((p["src"] for s in sections for p in s["photos"]), "")
        on = [name for name in fields if name in yes_no and is_on(first(name))]
        face: dict[str, str] = {}
        if archetype:
            logo = first("logo")
            filed = world.filed().get(logo) if logo in images else None
            if filed:
                face = {"logo": logo, "src": _photo_src(world.channel, logo, filed)}
            else:
                face = {"icon": log.glyph_slot(tp.PICTURE_GLYPHS[tp.figure(archetype, on)])}
        industry = first("industry_type")
        industry = industry if industry in log.entries else ""
        cards.append({
            "slot": slot, "node": node,
            "subject": first("msn_id"),
            "title": decode_label(first("title")) or as_text(entry.label),
            "places": [as_text(p) for p in fields.get("service_area_msn") or () if as_text(p)],
            "contact": contact, "sections": sections, "feature": feature,
            "flags": [name for name in on if name != "connected"],
            "connected": "connected" in on,
            "kind": archetype, "face": face,
            # Its people (2026-11-29), each served `addressed_person`.
            "personnel": ([addressed_person(p) for p in _personnel(world, node)]
                          if archetype else []),
            "trade": as_text(log.label_of(industry)) if industry else "",
            "trade_node": industry,
            "classes": [s["node"] for s in sections]})
    # WHO EACH MEMBER IS: the registrar entry its head names, whose name and contact the card
    # shows; a name of the member's own only where the registrar holds none.
    facts = world.subjects({card["subject"] for card in cards})
    for card in cards:
        said = facts.get(card["subject"])
        if said is None:
            continue
        card["title"] = said["title"] or card["title"]
        card["contact"] = _contact({"nominal": said["phone"], "website": said["website"],
                                    "email": said["email"]}) or card["contact"]
        # A business's look, as the registrar holds it; a person's row holds neither.
        card["colors"] = list(said.get("colors") or ())
        card["monogram"] = as_text(said.get("monogram"))
        card["bio"] = as_text(said.get("bio"))
        # The registrar's photo is the face where the member shows no logo of its own: the
        # drawn figure was only ever the stand-in for a picture nobody had given.
        if as_text(said.get("photo")) and not card["face"].get("src"):
            card["face"] = {"src": as_text(said["photo"]), "from": "registrar"}
    # A PERSON's card is served addressed: the registrar's kind for the entry says who is one.
    cards = [addressed(card, person=_is_person(card, facts.get(card["subject"])))
             for card in cards]
    labels = _place_labels(world, {p for card in cards for p in card["places"]})
    for card in cards:
        card["places"] = [{"msn": p, "label": labels.get(p, p)} for p in card["places"]]
    return cards


def _classes(world: _World, root: str) -> dict[str, Any]:
    """The subtree under ``root``: each node's label, the glyph it wears, its place. Its face
    is decoded with every other glyph the session wears (`build_session`)."""
    log = world.log
    if log is None or not root or not log.label_of(root):
        return {"error": "the tree has no node at this tab's subject"}
    nodes: list[dict[str, Any]] = []

    def walk(node: str, parent: str, depth: int) -> None:
        children = list(log.children_of(node))
        nodes.append({"id": node, "parent": parent, "label": log.label_of(node), "depth": depth,
                      "leaf": not children, "icon": log.icon_of(node)})
        for child in children:
            walk(child, node, depth + 1)

    walk(root, "", 0)
    return {"root": root, "nodes": nodes}


def _places(world: _World, members: list[dict[str, Any]]) -> dict[str, Any]:
    from micyte.domains.registry import levels
    from micyte.tools._row_map import region_map

    # A member counts once in each county it works in: a community's own county, and the
    # county itself when it names that too.
    counties = _counties(world, {levels.ancestor(place["msn"], levels.STATE)
                                 for card in members for place in card["places"]})
    rows = [{"county_msn": county, "county": counties.get(county, county)}
            for card in members
            for county in dict.fromkeys(levels.ancestor(place["msn"], levels.COUNTY)
                                        for place in card["places"]) if county]
    # Drawn on the whole state the channel is hosted in (and any other a member names), so
    # the map is the place before anyone in it has been added.
    states = {levels.ancestor(world.channel.host_msn, levels.STATE),
              *(levels.ancestor(r["county_msn"], levels.STATE) for r in rows)}
    return region_map(rows, store=world.store, tenant_id=TENANT, level="county",
                      facet_param="place", backdrop=sorted(_counties(world, states).items()))


def _taxon_slots(world: _World) -> dict[str, str]:
    """``{taxon: slot}`` for every taxon profile the channel's sandbox holds a photograph for.
    Read from the collections alone, so a photograph request does not build the tree."""
    from micyte.tools import taxonomy_browser as tb

    if world.channel.sandbox != tb.SANDBOX:
        return {}
    profiles = tb.taxon_profiles(world.engine, msn=world.channel.host_msn, tenant_id=TENANT)
    return {taxon: as_text(profile.get("lcl_id")) for taxon, profile in profiles.items()
            if as_text(profile.get("lcl_id"))}


def _taxa(world: _World) -> dict[str, Any]:
    """A taxa tab's section: the Almanac's dataset for the channel's own sandbox, and where
    each profile's photograph is served (``photos``, slot -> this channel's artifact route).

    The dataset is the one the Almanac draws and micyte.com publishes; nothing is restated
    here. A sandbox that is not the one the Almanac reads has no tree to draw, and says so.
    """
    from micyte.tools import taxonomy_browser as tb

    channel = world.channel
    if channel.sandbox != tb.SANDBOX:
        return {"note": f"{channel.sandbox} holds no taxa to draw."}
    try:
        dataset = tb.build_dataset(world.engine, msn=channel.host_msn, tenant_id=TENANT)
    except LookupError as exc:
        return {"note": str(exc)}
    wanted = {as_text(profile.get("lcl_id"))
              for kinds in (dataset.get("profiles") or {}).values()
              for profile in kinds.values()} - {""}
    filed = world.filed() if wanted else {}
    return {"dataset": dataset,
            "photos": {slot: _photo_src(channel, slot, filed[slot])
                       for slot in sorted(wanted) if slot in filed}}


#: The session as the store gives it, per store version: ``(location, stamp, host, sandbox,
#: spec) -> the payload as JSON``. A channel's page, each business's page and the viewer's
#: fetch all ask for it, and it moves only when the store does. Kept as text and parsed for
#: each asker, so no two share a list one of them may change. Bounded, oldest out.
_SESSIONS: OrderedDict[tuple, str] = OrderedDict()
_SESSIONS_LOCK = threading.Lock()
_SESSIONS_MAX = 8


def build_session(channel: DeclaredChannel, engine: Engine, *,
                  query: dict[str, Any]) -> dict[str, Any]:
    """The whole session: every tab's section, built from one read of the sandbox
    (`_stored_session`, remembered per store version), opened as the asker's query says."""
    engine = as_engine(engine)
    asked = as_text(query.get("channel_tab"))
    payload = _stored_session(channel, engine)
    if asked in channel.tabs:
        payload["active_tab"] = asked
    # A search can arrive from outside the channel (the operator, 2026-12-01: "search ability
    # within and from outside"): ``?q=toilet repair`` opens it with those words in its box.
    payload["search"] = " ".join(as_text(query.get("q")).split())[:80]
    # ...and opens on the members it finds, unless the link names its tab: a visitor arriving
    # from a search lands on its answers, not on the first tab with the words in a box.
    if payload["search"] and asked not in channel.tabs:
        members = next((t["id"] for t in channel.tab_specs if t.get("kind") == MEMBERS), "")
        payload["active_tab"] = members or payload["active_tab"]
    return payload


def _stored_session(channel: DeclaredChannel, engine: Engine) -> dict[str, Any]:
    """The session on its first tab with nothing asked: what the store alone decides.

    Measured 2026-12-03 on a channel of 136 members: 1.35 s to build, for every page a
    crawler reads and every visitor's viewer, on a host that answers one request at a time.
    So it is remembered per store version (`Engine.identity`, read BEFORE the build it keys,
    so a commit in between can only build again), and a store whose version cannot be read is
    built every time. What comes back is parsed from the remembered text whether it was just
    built or not: a first asker and a later one are handed the same shapes, and neither can
    change what the next is served. A session that reports an error is not remembered.
    """
    from micyte.core.instance_scope import use_instance

    payload = _head(channel, channel.tabs[0] if channel.tabs else "")
    payload["search"] = ""
    if not engine.configured:
        payload["error"] = "no authority store configured"
        return payload
    location, stamp = engine.identity()
    key = ((location, stamp, channel.host_msn, channel.sandbox, channel.spec)
           if stamp is not None else None)
    if key is not None:
        with _SESSIONS_LOCK:
            hit = _SESSIONS.get(key)
            if hit is not None:
                _SESSIONS.move_to_end(key)
                return json.loads(hit)
    with use_instance(channel.host_msn):
        try:
            world = _World(channel, engine)
        except KeyError as exc:
            payload["error"] = f"{channel.sandbox} has no field numbering this build knows ({exc})"
            return payload
        directory = next((t for t in channel.spec.tabs if t.kind == MEMBERS), None)
        members = _members(world, directory.subject) if directory is not None else []
        for tab in channel.spec.tabs:
            section: dict[str, Any] = {"kind": tab.kind, "label": tab.label}
            if tab.kind == MEMBERS:
                section.update({"members": members if tab is directory else _members(world, tab.subject),
                                "empty_text": f"No {tab.label.lower()} yet."})
            elif tab.kind == CLASSES:
                section.update(_classes(world, tab.subject))
                section["members_tab"] = directory.id if directory is not None else ""
            elif tab.kind == PLACES:
                section.update(_places(world, members))
                section["members_tab"] = directory.id if directory is not None else ""
            elif tab.kind == TAXA:
                section.update(_taxa(world))
            else:
                section["note"] = "Coming soon."
            payload["sections"][tab.id] = section
        if directory is not None:
            # What the one search finds besides the tabs' own: every place to filter on, and
            # the general trades a member names (each wearing its node's glyph).
            from micyte.core.datum_ops import trade_profile as tp

            log = world.log
            payload["finder"] = {
                "places": _place_index(world, members),
                "trades": ([{"id": t["node"], "label": t["label"], "icon": log.icon_of(t["node"])}
                            for t in tp.industry_types(log)] if log is not None else []),
            }
        _dress(world, payload)
    text = json.dumps(payload)
    if key is not None:
        with _SESSIONS_LOCK:
            _SESSIONS[key] = text
            while len(_SESSIONS) > _SESSIONS_MAX:
                _SESSIONS.popitem(last=False)
    return json.loads(text)


def _dress(world: _World, payload: dict[str, Any]) -> None:
    """The faces the session wears, from the tree: the channel's own node for its head, the
    node each tab names for its button, every class node — decoded once, by the one codec,
    as the editor's graph draws them."""
    log = world.log
    if log is None:
        payload["icons"] = {}
        return
    named = log.identity(channel=True)
    payload["channel"]["identity"] = ({"node": named.node, "label": named.label,
                                       "icon": named.icon} if named is not None else {})
    specs = payload["channel"]["tab_specs"]
    for spec in specs:
        spec["icon"] = log.icon_of(spec["subject"]) if spec.get("subject") else ""
    filters = []
    if any(spec["kind"] == MEMBERS for spec in specs):
        for kind, key, glyph in FILTERS:
            tab = next((spec for spec in specs if spec["kind"] == kind), None)
            if tab is not None:
                filters.append({"key": key, "tab": tab["id"],
                                "icon": log.glyph_slot(glyph) or tab["icon"]})
        from micyte.core.datum_ops import trade_profile as tp

        trades = tp.industry_root(log)
        if trades:
            filters.append({"key": TRADE_FILTER, "tab": "", "icon": log.icon_of(trades)})
    payload["channel"]["filters"] = filters
    payload["channel"]["funnel"] = log.glyph_slot(FUNNEL_GLYPH) if filters else ""
    worn = {named.icon if named is not None else "", payload["channel"]["funnel"],
            *(spec["icon"] for spec in specs), *(f["icon"] for f in filters),
            *(t["icon"] for t in (payload.get("finder") or {}).get("trades") or ()),
            *(node["icon"] for section in payload["sections"].values()
              for node in section.get("nodes") or ()),
            *(as_text((card.get("face") or {}).get("icon"))
              for section in payload["sections"].values()
              for card in section.get("members") or ())} - {""}
    from micyte.tools.lcl_editor import icon_faces

    payload["icons"] = (icon_faces(world.engine, world.channel.sandbox, log,
                                   msn=world.channel.host_msn, only=worn) if worn else {})


#: :func:`shown_artifacts` per store version: ``(db, stamp, host, sandbox, spec) -> slots``. Every photograph on a channel's page asks, on a public route, and the answer
#: moves only when the store does (a redeclaration is a write too). Bounded, oldest out.
_SHOWN: OrderedDict[tuple, frozenset[str]] = OrderedDict()
_SHOWN_LOCK = threading.Lock()
_SHOWN_MAX = 32


def shown_artifacts(channel: DeclaredChannel, engine: Engine) -> frozenset[str]:
    """The photograph slots a member of ``channel`` shows, and the ones a taxon's profile
    names where the channel has a taxa tab — all the artifact route serves.

    Read from the members tabs and the collections alone (not the map, not the tree), since
    it answers every photograph request: remembered per store version, so a page of N
    photographs builds the members once. A store whose version cannot be read is read every
    time.
    """
    engine = as_engine(engine)
    from micyte.core.instance_scope import use_instance

    if not engine.configured:
        return frozenset()
    location, stamp = engine.identity()
    key = ((location, stamp, channel.host_msn, channel.sandbox, channel.spec)
           if stamp is not None else None)
    if key is not None:
        with _SHOWN_LOCK:
            hit = _SHOWN.get(key)
            if hit is not None:
                _SHOWN.move_to_end(key)
                return hit
    with use_instance(channel.host_msn):
        try:
            world = _World(channel, engine)
        except KeyError:
            return frozenset()
        cards = [card for tab in channel.spec.tabs if tab.kind == MEMBERS
                 for card in _members(world, tab.subject)]
        # A taxa tab shows the photograph each taxon's profile names, and no other slot.
        taxa = (set(_taxon_slots(world).values())
                if any(tab.kind == TAXA for tab in channel.spec.tabs) else set())
        # A logo is a photograph the member shows too: the face its card and page wear.
        shown = frozenset({*taxa,
                           *(photo["slot"] for card in cards for part in card["sections"]
                             for photo in part["photos"]),
                           *(card["face"]["logo"] for card in cards
                             if card.get("face", {}).get("logo")),
                           *(person["face"]["logo"] for card in cards
                             for person in card.get("personnel", ())
                             if person.get("face", {}).get("logo"))})
    if key is not None:
        with _SHOWN_LOCK:
            _SHOWN[key] = shown
            while len(_SHOWN) > _SHOWN_MAX:
                _SHOWN.popitem(last=False)
    return shown


# --------------------------------------------------------------------------- the register
def declared_sandboxes(engine: Engine) -> list[tuple[str, str]]:
    """``(host msn, sandbox)`` for every sandbox holding a ``channel_profile``."""
    engine = as_engine(engine)
    if not engine.configured:
        return []
    return engine.store.sandboxes_holding(tenant_id=TENANT, name=CHANNEL_PROFILE)


def register_declared(engine: Engine, *,
                      governed_by: dict[str, str] | None = None) -> list[str]:
    """Register every channel the store's sandboxes declare; one line per sandbox said.

    Re-runnable: a declared channel whose document is gone is taken out of the register,
    and one whose document changed is replaced. A sandbox a CLASS already serves is left to
    the class, and a declared id a class already holds is refused, by name.
    """
    engine = as_engine(engine)
    from micyte.core.datum_ops import field_registry as fr
    from micyte.core.instance_scope import use_instance

    if not engine.configured:
        return []
    governed_by = governed_by or {}
    classed = {as_text(getattr(c, "sandbox", "")) for c in CHANNEL_REGISTRY.values()
               if not isinstance(c, DeclaredChannel)}
    seen: dict[str, tuple[str, str]] = {}
    said: list[str] = []
    store = None
    for msn, sandbox in declared_sandboxes(engine):
        if sandbox in classed:
            continue
        try:
            namespace = fr.namespace_for_sandbox(sandbox, msn_id=msn)
        except KeyError:
            said.append(f"{sandbox}: no field numbering is claimed for it; not registered")
            continue
        store = store or engine.store
        with use_instance(msn):
            document_id = store.document_id_for(tenant_id=TENANT, msn_id=msn, sandbox=sandbox,
                                                name=CHANNEL_PROFILE)
            document = (store.read_authoritative_document(tenant_id=TENANT, document_id=document_id)
                        if document_id else None)
        spec, problems = read_channel_profile(document, namespace=namespace)
        if spec is None:
            said.append(f"{sandbox}: " + "; ".join(problems))
            continue
        held = CHANNEL_REGISTRY.get(spec.channel_id)
        if held is not None and not isinstance(held, DeclaredChannel):
            said.append(f"{sandbox}: channel id {spec.channel_id!r} belongs to a class; not registered")
            continue
        if spec.channel_id in seen:
            # Two sandboxes declaring one id: the first in (msn, sandbox) order keeps it, and
            # the second is SAID — registered over it, the first channel would vanish from
            # every surface while the report claimed both.
            first_msn, first_sandbox = seen[spec.channel_id]
            said.append(f"{sandbox}: channel id {spec.channel_id!r} is already declared by "
                        f"{first_msn}/{first_sandbox}; not registered")
            continue
        register(DeclaredChannel(spec, sandbox=sandbox, host_msn=msn,
                                 governed_by=as_text(governed_by.get(sandbox))))
        seen[spec.channel_id] = (msn, sandbox)
        said.append(f"{sandbox}: registered {spec.channel_id!r}")
    for channel_id, channel in list(CHANNEL_REGISTRY.items()):
        if isinstance(channel, DeclaredChannel) and channel_id not in seen:
            del CHANNEL_REGISTRY[channel_id]
            said.append(f"{channel.sandbox}: {channel_id!r} no longer declared; removed")
    return said


__all__ = [
    "CHANNEL_PROFILE", "CLASSES", "MEMBERS", "PLACES", "SOON", "TAB_KINDS", "TAXA", "ChannelSpec",
    "DeclaredChannel", "TabSpec", "build_session", "channel_profile_rows", "declared_sandboxes",
    "read_channel_profile", "register_declared", "shown_artifacts",
]
