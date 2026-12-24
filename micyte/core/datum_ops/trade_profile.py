"""A trade's profile as a DOCUMENT, read into the shape a page draws.

A trade's profile says who does the work, where, how to reach them and, per KIND of work,
what they do and what it looks like. It is one document, filed on the tree of the sandbox
that lists the trades:

====================  ==========================================  ======================
archetype             cells, in order                             one row per
====================  ==========================================  ======================
``workmen_profile``   msn_id SUBJECT, lcl_id NODE, title?,        the document (head)
                      service_area_msn* (the places served),
                      residential?, commercial?, insured?,
                      connected, industry_type?, logo?,
                      sole_proprietor, registered_entity?,
                      subcontractor_msn*
``project_text``      lcl_id KIND OF WORK, nominal order,         paragraph line
                      title text
``project_artifact``  lcl_id SLOT, lcl_id KIND OF WORK,           photograph
                      nominal order
====================  ==========================================  ======================

**The registrar holds the entity** (2026-11-28, the operator: "I only need the msn_id in the
handywork profiles so that they can inherit that information already defined and correlated.
Then my profiles only need to define and hold information that has yet to be denoted"). The
head's ``msn_id`` is the SUBJECT: the registrar entry the profile is about. Its name, email,
phone and website are the registrar's (`micyte.domains.registry.directory.entity_facts`), so
the document holds none of them, and a ``title`` of its own only when the registrar holds no
name — AgNet's rule. This reader reads the document; joining the registrar is its caller's,
because the registrar is another sandbox.

**Its people are documents of their own** (2026-11-29). Each person who works for the
business is a ``personnel_profile`` (``lcl_id`` NODE, ``ruiqi_id`` first and last name,
``principal`` yes/no, ``logo``?, ``service_type``*, and paragraphs for a bio), filed on a
node minted UNDER the business's node, so who belongs to which business is the tree's to
say and no cell repeats it. A person has no msn: the registrar holds legal entities, and a
business's people are its objects. Exactly one is its principal.

**One head since 2026-11-29**, ``workmen_profile``: a profile is always a legal entity's,
a sole proprietorship or a company. The two heads it replaced, below, are read as it.

**Two heads, one profile** (2026-11-26, the operator: "I want to differentiate each profile
with two principal types of doc archetypes; ``natural_entity`` and ``legal_entity``"). A
person's profile and a business's say the same things about the work; a business also says
who works for it and whom it subcontracts, and whether it is one person trading under a
name. ``sole_proprietor`` is REQUIRED on a business's head, written yes or no, because it is
what tells the two heads apart: archetypes are matched by subsequence, so a business head
that could omit everything a person's lacks would be read as both.

**What a profile is drawn with** (:func:`figure`): a business whose legal status is
disclosed (``registered_entity``) and that is not a sole proprietorship is drawn as a
business — a building for its picture, the folder holding one for its node on the tree.
Everything else, a sole proprietorship above all, is drawn as a person. A logo, where the
profile names one, is its picture in place of either.

**The head names its own node.** A profile is an object on the tree, and the ``lcl_id`` in
its first row is the node that stands for it, so the profile's glyph, its place among the
others and the document that describes it are one identity read three ways.

**Three of the head's fields say yes or no**: whether the business takes residential work,
commercial work, and is insured. They are Booleans because the sandbox's anchor types them
by its two-symbol radix (:mod:`.boolean_field`), and a head carries the ones that are on.
The reader is told which fields are Booleans (``booleans``), so it keeps no list of them.

**The body is the project convention** (:mod:`.project_document`), with the kind of work
where a project puts a role. Nothing new is declared for it: a paragraph is a
``project_text`` row and a photograph a ``project_artifact`` row, and this reader is a
view over :func:`.project_document.read_project`.

**Sections are ordered by the tree.** A profile shows one section per kind of work it
holds a paragraph or a photograph for. Text rows and photograph rows live in different
address families, so the order rows were written in orders nothing across them; sections
follow the kind's own address instead, which is the order the tree lists them in.

**The kinds of work are a class of the tree.** They are the nodes under the class
labelled ``job``, at any depth: a tree of categories whose leaves are the jobs. A
profile may speak for any of them, and a surface that lists the work a channel covers
lists that branch and nothing else of the tree. The profiles themselves are the children
of the object labelled ``profiles``.

Pure: takes the document and a registry the caller already holds, and touches no store.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from .boolean_field import is_on
from .datum_resolve import as_text, decode_label
from .local_domain import node_order, title_key
from .project_document import read_project

#: How a profile is DRAWN (:func:`figure`): as a business or as a person. Until 2026-11-29
#: these were also the two heads a profile could be declared as.
NATURAL_ENTITY, LEGAL_ENTITY = "natural_entity", "legal_entity"
#: A WORKMEN PROFILE (2026-11-29, the operator: "from now on a workmen_profile is the datum
#: doc archetype we further conventionalized to inherit the registrars information ... these
#: could be a sole proprietorship or an actual company, they are essentially still treated as
#: legal entities that will always have a principal personnel at the very least"). It is the
#: one head: only a legal entity claims a profile. Its people are not cells of it but
#: PERSONNEL PROFILES, documents keyed only by their node on the sandbox's own tree, minted
#: under the workmen profile's node (`1-3-#-1-1` under `1-3-#-1`), never registrar entries.
WORKMEN_PROFILE = "workmen_profile"
PERSONNEL_PROFILE = "personnel_profile"
HEAD_ARCHETYPES = (WORKMEN_PROFILE,)
#: What a profile's head was declared as before: a person's or a business's (2026-11-26 to
#: 2026-11-29) and, before those, `trade_profile`. Read as a workmen profile while a store
#: still holds one; the window that mints `workmen_profile` re-points every profile.
LEGACY_HEADS = (LEGAL_ENTITY, NATURAL_ENTITY, "trade_profile")
LEGACY_HEAD = "trade_profile"
#: Kept for the callers that ask for "the" head.
HEAD_ARCHETYPE = WORKMEN_PROFILE
#: How many photographs one kind of work shows. The page draws them as a block of four.
PHOTOS_PER_JOB = 4
#: How much one kind of work may say, paragraphs together.
DESCRIPTION_CHARS = 2000
#: The class whose descendants are the kinds of work, and the object whose children are
#: the profiles — both found by LABEL, because a tree is addressed by where a node was
#: minted and two sandboxes mint in different orders. `job` since 2026-11-24 (the operator
#: named it so, with every kind of work beneath it); it was `job_type`.
JOB_TYPE_CLASS = "job"
PROFILE_GROUP = "profiles"
#: The class whose children are the general trades a profile names in ``industry_type``
#: (2026-11-26, the operator: "`1-2-10` for an `industry_type` node ... one layer").
INDUSTRY_CLASS = "industry_type"
#: The head's yes/no fields, as the archetype declares them (2026-11-25, the operator: "a
#: Boolean toggle for residential and for commercial ... an insured toggle"). A sandbox that
#: keeps profiles grounds them in its anchor; a surface asks the anchor which fields are
#: Booleans rather than reading this.
YES_NO_FIELDS = ("residential", "commercial", "insured", "connected", "sole_proprietor",
                 "registered_entity", "principal")
#: The yes/no fields only a business's head declares.
LEGAL_ONLY_FIELDS = ("sole_proprietor", "registered_entity")
#: How a profile is drawn, by :func:`figure`: its picture, and its node on the tree.
PICTURE_GLYPHS = {LEGAL_ENTITY: "legal entity", NATURAL_ENTITY: "person"}
NODE_GLYPHS = {LEGAL_ENTITY: "legal entity profile", NATURAL_ENTITY: "natural entity profile"}


@dataclass(frozen=True)
class TradeSection:
    """What a profile says about ONE kind of work: its paragraphs and its photographs."""

    job_type: str
    paragraphs: tuple[str, ...] = ()
    photos: tuple[str, ...] = ()

    @property
    def text(self) -> str:
        """The paragraphs as one writing, a blank line between them."""
        return "\n\n".join(self.paragraphs)


@dataclass(frozen=True)
class TradeProfile:
    """What a trade's profile document says. ``node`` and every ``job_type`` and photo are
    addresses on the sandbox's tree; ``subject`` is the registrar entry the profile is about
    and ``counties`` the places it serves, both addresses in the registry of places.
    ``title`` is the profile's own name, which it holds only when the registrar holds none."""

    title: str = ""
    node: str = ""
    subject: str = ""
    counties: tuple[str, ...] = ()
    #: The yes/no fields that are on, in the head's order.
    flags: tuple[str, ...] = ()
    sections: tuple[TradeSection, ...] = ()
    unmatched: tuple[str, ...] = ()
    #: The head the document opens with: ``workmen_profile``, or a legacy head.
    kind: str = WORKMEN_PROFILE
    #: A node under the tree's ``industry_type`` class, or ``""``.
    industry: str = ""
    #: An image slot the profile wears as its picture, or ``""``.
    logo: str = ""
    personnel: tuple[str, ...] = ()
    subcontractors: tuple[str, ...] = ()

    def section(self, job_type: str) -> TradeSection | None:
        return next((s for s in self.sections if s.job_type == job_type), None)

    @property
    def figure(self) -> str:
        return figure(self.kind, self.flags)


def figure(kind: str, flags: Iterable[str]) -> str:
    """Whether a profile is DRAWN as a business or as a person: ``legal_entity`` or
    ``natural_entity``. A business is drawn as one when its legal status is disclosed and it
    is not a sole proprietorship (the operator: "sole proprietorships or none-disclosed legal
    status can be considered legal entities but still use the natural entity glyph")."""
    on = set(flags)
    if (kind in (WORKMEN_PROFILE, LEGAL_ENTITY) and "registered_entity" in on
            and "sole_proprietor" not in on):
        return LEGAL_ENTITY
    return NATURAL_ENTITY


def head_of(view_extras: dict[str, Any]) -> tuple[str, dict[str, Any] | None]:
    """``(kind, head)`` — the first profile head among a project view's extra rows, a legacy
    head read as the workmen profile it is now; ``("", None)`` when there is none."""
    for archetype in (*HEAD_ARCHETYPES, *LEGACY_HEADS):
        heads = view_extras.get(archetype) or []
        if heads:
            return WORKMEN_PROFILE, heads[0]
    return "", None


def job_type_root(log: Any) -> str:
    """The class node the kinds of work hang under, or ``""`` on a tree without one."""
    root = as_text(getattr(log, "class_root", ""))
    return log.child_labelled(root, JOB_TYPE_CLASS) if root else ""


def industry_root(log: Any) -> str:
    """The class node the general trades hang under, or ``""`` on a tree without one."""
    root = as_text(getattr(log, "class_root", ""))
    return log.child_labelled(root, INDUSTRY_CLASS) if root else ""


def industry_types(log: Any) -> list[dict[str, str]]:
    """``[{node, label}]`` for every trade under ``industry_type``, in the tree's order —
    one layer, as the operator drew it; empty on a tree without the class."""
    root = industry_root(log)
    return ([{"node": node, "label": as_text(getattr(entry, "label", ""))}
             for node, entry in log.children_of(root).items()] if root else [])


def profile_group(log: Any) -> str:
    """The object node the profiles hang under, or ``""`` on a tree without one."""
    root = as_text(getattr(log, "object_root", ""))
    return log.child_labelled(root, PROFILE_GROUP) if root else ""


def job_types(log: Any) -> list[dict[str, Any]]:
    """Every kind of work on the tree, parents before children, in the tree's own order:
    ``[{node, label, parent, depth, leaf}]``. ``parent`` is ``""`` for a top category and
    ``depth`` counts from 0 there. Empty on a tree with no ``job`` class."""
    root = job_type_root(log)
    out: list[dict[str, Any]] = []

    def walk(parent: str, depth: int) -> None:
        for node, entry in log.children_of(parent).items():
            at = len(out)
            out.append({"node": node, "label": as_text(getattr(entry, "label", "")),
                        "parent": "" if parent == root else parent, "depth": depth,
                        "leaf": True})
            walk(node, depth + 1)
            out[at]["leaf"] = len(out) == at + 1

    if root:
        walk(root, 0)
    return out


def image_slots(log: Any) -> set[str]:
    """Every slot under the artifact branch's ``image`` kind: what a photograph may be.

    The signed-in page (which slots a save may show) and the open channel (which slots a
    visitor may fetch) both ask this, so they agree on which of a sandbox's files are
    photographs."""
    kind = next((node for node, entry in log.artifact_kinds().items()
                 if title_key(entry.label) == "image"), "")
    return set(log.children_of(kind)) if kind else set()


def photo_version(entry: dict[str, Any]) -> str:
    """The version a photograph's address carries: twelve hex digits of its bytes' hash.

    ``entry`` is one of the store's `artifacts_filed_in` entries, which spell the hash
    ``sha256:<hex>``; the scheme's name is not part of the token. A replaced photograph is
    therefore a new address, and the old one may be cached for as long as a browser likes.
    """
    return as_text(entry.get("version_hash")).rpartition(":")[2][:12]


def read_trade_profile(document: Any, *, registry: Any, namespace: str,
                       booleans: Iterable[str] = ()) -> TradeProfile | None:
    """The profile ``document`` holds, or ``None`` when it opens with no profile head.

    ``registry`` is the archetype registry (`micyte.core.archetypes.registry_for`) and
    ``namespace`` the sandbox's field numbering. ``booleans`` are the fields the sandbox's
    anchor types as yes/no (`boolean_field.boolean_fields`); those whose cell is on are the
    profile's ``flags``. A document with a head and nothing else is a profile with no
    sections, which is what a new one is.
    """
    view = read_project(document, registry=registry, namespace=namespace)
    kind, head = head_of(view.extras)
    if head is None:
        return None
    fields = head.get("fields") or {}
    yes_no = set(booleans)

    def first(name: str) -> str:
        return as_text((fields.get(name) or [""])[0])

    def every(name: str) -> tuple[str, ...]:
        return tuple(as_text(v) for v in fields.get(name) or () if as_text(v))

    kinds = sorted({*view.texts, *view.artifacts}, key=node_order)
    sections = tuple(
        TradeSection(
            job_type=kind,
            paragraphs=tuple(as_text(t.get("text")) for t in view.texts.get(kind, ())
                             if as_text(t.get("text"))),
            photos=tuple(as_text(a.get("slot")) for a in view.artifacts.get(kind, ())
                         if as_text(a.get("slot"))))
        for kind in kinds)
    return TradeProfile(
        title=decode_label(first("title")), node=first("lcl_id"),
        subject=first("msn_id"), counties=every("service_area_msn"),
        flags=tuple(name for name in fields if name in yes_no and is_on(first(name))),
        sections=sections,
        unmatched=tuple(view.unmatched),
        kind=kind, industry=first("industry_type"), logo=first("logo"),
        personnel=every("personnel_msn"), subcontractors=every("subcontractor_msn"))


#: How much a person's bio may say, paragraphs together; and how many people one business
#: lists.
BIO_CHARS = 1000
MAX_PERSONNEL = 50


@dataclass(frozen=True)
class Personnel:
    """One person on a workmen profile, as their ``personnel_profile`` says. ``node`` is their
    node on the sandbox's tree, a child of the business's node; ``names`` their first and last
    name, in that order; ``services`` nodes of the tree's ``job`` class; ``logo`` the image
    slot they wear. No msn: a person here is an object of the business, not a registrar
    entry."""

    node: str = ""
    names: tuple[str, ...] = ()
    principal: bool = False
    logo: str = ""
    services: tuple[str, ...] = ()
    bio: tuple[str, ...] = ()

    @property
    def name(self) -> str:
        return " ".join(n for n in self.names if n)


def read_personnel_profile(document: Any, *, registry: Any, namespace: str) -> Personnel | None:
    """The person ``document`` describes, or ``None`` when it opens with no
    ``personnel_profile`` head. The bio is the document's paragraphs (``project_text``
    rows, the profile's own convention), in their order."""
    view = read_project(document, registry=registry, namespace=namespace)
    heads = view.extras.get(PERSONNEL_PROFILE) or []
    if not heads:
        return None
    fields = heads[0].get("fields") or {}

    def every(name: str) -> tuple[str, ...]:
        return tuple(as_text(v) for v in fields.get(name) or () if as_text(v))

    paragraphs = tuple(as_text(t.get("text")) for role in sorted(view.texts, key=node_order)
                       for t in view.texts[role] if as_text(t.get("text")))
    return Personnel(
        node=(every("lcl_id") or ("",))[0],
        names=tuple(decode_label(v) for v in every("ruiqi_id")),
        principal=is_on((every("principal") or ("",))[0]),
        logo=(every("logo") or ("",))[0], services=every("service_type"), bio=paragraphs)


def ordered_personnel(people: Iterable[Personnel]) -> list[Personnel]:
    """The principal first, then everyone else in the tree's order."""
    return sorted(people, key=lambda p: (not p.principal, node_order(p.node)))


__all__ = [
    "BIO_CHARS",
    "DESCRIPTION_CHARS",
    "HEAD_ARCHETYPE",
    "HEAD_ARCHETYPES",
    "INDUSTRY_CLASS",
    "JOB_TYPE_CLASS",
    "LEGACY_HEAD",
    "LEGACY_HEADS",
    "LEGAL_ENTITY",
    "LEGAL_ONLY_FIELDS",
    "MAX_PERSONNEL",
    "NATURAL_ENTITY",
    "NODE_GLYPHS",
    "PERSONNEL_PROFILE",
    "PHOTOS_PER_JOB",
    "PICTURE_GLYPHS",
    "PROFILE_GROUP",
    "WORKMEN_PROFILE",
    "YES_NO_FIELDS",
    "Personnel",
    "TradeProfile",
    "TradeSection",
    "figure",
    "head_of",
    "image_slots",
    "industry_root",
    "industry_types",
    "job_type_root",
    "job_types",
    "ordered_personnel",
    "photo_version",
    "profile_group",
    "read_personnel_profile",
    "read_trade_profile",
]
