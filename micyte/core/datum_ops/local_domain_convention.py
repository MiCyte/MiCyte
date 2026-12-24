"""The local domain CONVENTION as data — what a tree is made of, read off a tree.

TASK-2026-09-11-001 P4. Operator: *"edit the local domain archetype document from the FND
instance in the archetype sandbox … mostly organization of defaults and icon selection so
that I can update the convention from there."*

Until now the convention lived in code: :mod:`local_domain`'s labels and ordinals,
``CANONICAL_GLYPHS``, ``STRUCTURAL_GLYPHS``, ``ARTIFACT_KINDS``, ``CLASS_KINDS`` — and the
seed (:func:`micyte.core.instance_baseline.seeded_local_domain_rows`) turned them into
rows. The archetype library's own ``lcl_domain`` is that seed written out, so it already
SAYS the convention; this module reads it back as a :class:`Convention` and the seed takes
one instead of reaching for the constants. The constants stay as the BOOTSTRAP — a store
with no library yet — and :func:`disagreements` is the test that the two say the same
thing, so an edit to the library that the code cannot honour is a red test, not a drift.

What a Convention holds is exactly what the operator asked to edit: the branch LABELS,
the GLYPH each structural role wears, the canonical glyph titles in slot order, the
artifact and class kinds, and the class VOCABULARIES (the children under each class kind
— which is where `project_roles` and `project_facts` live). Ordinals are not in it: they
are where the seed puts a branch, and every reader finds a branch by label.

Pure: no I/O. A tree arrives as a :class:`local_domain.LocalDomainLog`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from . import local_domain as ld
from .datum_resolve import as_text

#: The structural ROLES a convention names a glyph for, in the order the seed writes them.
#: A role is how the seed knows a node, and the label under which the library's tree
#: carries it; the two are one table here so neither can name a role the other lacks.
STRUCTURAL_ROLES: tuple[str, ...] = (
    ld.ROOT_LABEL, ld.META_LABEL, "glyphs", "documents", "anchor", "local_domain_slot",
    "sources", "artifacts", *ld.ARTIFACT_KINDS, ld.CLASS_BRANCH_LABEL, *ld.CLASS_KINDS,
    ld.OBJECT_BRANCH_LABEL,
)

#: The class vocabularies the convention seeds beyond the derived three — the project
#: document's roles and fact kinds (docs/wiki/44-project-documents.md), so a website's
#: resolver finds them on every instance that took the base.
PROJECT_ROLE_KIND = "project_roles"
PROJECT_FACT_KIND = "project_facts"
PROJECT_STATUS_KIND = "project_status"
#: What a movement of stock can BE (TASK-2026-09-12-001). The direction each one moves the
#: balance is `micyte.core.datum_ops.stock_log.DIRECTIONS`, so a kind seeded here and
#: absent there is refused at the door rather than silently untotalled.
STOCK_EVENT_KIND = "stock_events"
#: Where a contact's EMAIL VERIFICATION stands (decision D5, 2026-10-26): the words a
#: `natural_entity_profile`'s `status_ref` may name, each an lcl node under this kind on
#: the instance's own tree. The value a profile row carries is the WORD's address; the
#: "magnitude of steps" is the word's ordinal here — `unverified` is 1, `verified` is 3.
#: Written by the `email_verification_sync` routine from the AWS answer, never by a
#: render; read by the contacts table, the profile's lens overlay and PIM's Email tab.
CONTACT_STATUS_KIND = "contact_status"
#: The three words, in the order a verification advances. A reader that needs the
#: ordinal counts here; a tree that lacks one is brought up by `apply_convention`.
CONTACT_STATUS_WORDS: tuple[str, ...] = ("unverified", "verification_sent", "verified")
#: HOW A DOOR WAS REACHED (2026-11-29), the canvassing review's toggles. The operator:
#: *"review each entry where they can toggle on class defined 'types' ... whether they
#: contact them in person, sent a mailer, left a flyer, etc."* A type toggled on is a
#: `canvass_visit` row naming the word; the words are this kind's children on the
#: instance's own tree, so an instance adds `postcard` in the LCL Editor with no code.
CONTACT_TYPE_KIND = "contact_types"
#: THE TAGS A CONTACT IS FILED UNDER (2026-11-29), a profile's `tag_ref` run. The operator:
#: *"tag types that the user creates like 'family' or 'client' or 'peer' or 'professional'"*.
#: Those four are SEEDED as words, which is data: a user deletes one or adds another on
#: their own tree, and nothing here insists they exist.
CONTACT_TAG_KIND = "contact_tags"
BASE_VOCABULARIES: dict[str, tuple[str, ...]] = {
    # Picture roles first, then text roles: what a site's profile carries today
    # (BHN's `mycite.site_core.profile.v1`), each a ROLE a resolver reads by name.
    PROJECT_ROLE_KIND: (
        "feature", "gallery", "tour", "plan", "hidden",
        "summary", "story", "fact", "detail", "feature_interior", "feature_exterior",
        "address", "location", "marketing_name", "property_type", "map_url",
        "tour_title"),
    PROJECT_FACT_KIND: ("beds", "baths", "half_baths", "square_feet", "lot_acres",
                        "stories", "year", "sold_price", "sold_year"),
    # Where a project stands, as the header's `status_ref` names it.
    PROJECT_STATUS_KIND: ("for_sale", "sold", "coming_soon", "completed", "in_progress"),
    # What came in and what went out. `output` and `spoilage` are both subtractions and
    # are two kinds because "sold" and "lost" are different answers to "why did it fall".
    STOCK_EVENT_KIND: ("supply", "return", "adjustment_up",
                       "output", "spoilage", "adjustment_down"),
    # Where a contact's email verification stands, as a profile's `status_ref` names it.
    CONTACT_STATUS_KIND: CONTACT_STATUS_WORDS,
    # How a door was reached, and what a contact is filed under (2026-11-29).
    CONTACT_TYPE_KIND: ("in_person", "mailer", "flyer", "door_hanger"),
    CONTACT_TAG_KIND: ("family", "client", "peer", "professional"),
}

#: What a CLASS wears, by label (2026-11-22, the operator: "a lack of glyph completion in
#: nodes"). The glyph a class node wears is the one a document of that class is drawn with —
#: on the objects branch, where the convention places it, and anywhere else the class is
#: shown — so sixteen archetypes in one mark said nothing about any of them.
#:
#: Only the classes with a glyph OF THEIR OWN are named. Every other class wears its KIND's
#: (a unit the ruler, a kind of event the clock, a word its vocabulary's), which is
#: :func:`class_glyph`'s rule, so a class the library adds tomorrow is dressed on arrival.
#: The three derived kinds (`archetypes`, `datum_types`, `events`) are structural and wear
#: what `local_domain.STRUCTURAL_GLYPHS` says.
CLASS_GLYPHS: dict[str, str] = {
    PROJECT_ROLE_KIND: "tag", PROJECT_FACT_KIND: "hash", PROJECT_STATUS_KIND: "flag",
    STOCK_EVENT_KIND: "box", CONTACT_STATUS_KIND: "envelope",
    CONTACT_TYPE_KIND: "door", CONTACT_TAG_KIND: "tag",
    "ag_profile": "sprout", "canvass_visit": "door", "channel_account": "card",
    "event": "clock", "event_log_entry": "log", "geospatial_point": "pin",
    "geospatial_polygon": "polygon", "invoice": "receipt", "job_event": "wrench",
    "job_service": "toolbox", "legal_entity_profile": "legal entity profile",
    "local_domain_log": "node tree", "local_domain_source": "silcrow",
    "market_observation": "chart", "market_observation_anon": "chart",
    "msn_contact_card": "contact card", "natural_entity_profile": "natural entity profile",
    "network_source_entry": "link", "planting": "sprout", "record": "document",
    "site_analytics_month": "chart", "source_entry": "link", "stock_entry": "box",
    "subscription": "cycle", "system_profile": "contact card",
    "temporal_point": "calendar", "text_note": "note",
    # A class that holds what fits under no sibling (2026-11-26, the operator: the
    # hannunvaakuna "for miscellaneous nodes like the one we use as the parent node under
    # job_type under classes"). By label, so every tree's `miscellaneous` wears it.
    "miscellaneous": "hannunvaakuna",
}

#: What a class wore before the convention gave it a mark of its own: ``{label: old title}``.
#: A node still wearing its old mark is wearing the convention's previous word, not a choice
#: somebody made, so `class_dress` re-dresses it — the rule that lets a class's glyph change
#: at all, since a mark other than the default or its kind's is otherwise left alone.
SUPERSEDED_CLASS_GLYPHS: dict[str, str] = {
    # 2026-11-26: the entity profiles wear a folder holding their figure, which is the mark
    # the operator drew for a profile kept as an object; the bare building and person are
    # what a profile's PICTURE wears (`trade_profile.PICTURE_GLYPHS`).
    "legal_entity_profile": "building", "natural_entity_profile": "person",
    "local_domain_source": "link", "miscellaneous": "ellipsis",
    # 2026-11-29: the local domain log wears the joined nodes its tree is drawn as.
    "local_domain_log": "log",
}

#: THE ARCHETYPE LIBRARY's sandbox — `micyte.core.archetypes.ARCHETYPE_SANDBOX`, spelled
#: here because this module is pure and imports no store-side package. A pin titled
#: ``<msn>.archetype_<name>`` names the archetype ``<name>``.
ARCHETYPE_LIBRARY_SANDBOX = "archetype"

#: A GLYPH FOR EVERY DATUM DOCUMENT TYPE (2026-11-29, the operator: "I want each datum doc
#: type to have a glyph defined, and when it's the archetype of that type of datum doc it can
#: simply be depicted as the same glyph but inside the corner borders"). The archetypes
#: `CLASS_GLYPHS` does not name, each given an existing drawing that says what it holds.
#:
#: Read only for a node that IS an archetype — a word of the `archetypes` vocabulary, a pin
#: naming the library, a document the library holds — never by label across every class:
#: `job` or `offer` is a word other vocabularies may use for something else.
#:
#: `lcl_domain` is the library's own tree, the CONVENTION every tree is brought up to — not a
#: shape, so it wears the joined nodes filled where the log's type wears them hollow.
TYPE_GLYPHS: dict[str, str] = {
    "administrative_entity_profile": "building", "anchor": "anchor mark",
    "boundary_node": "polygon", "class_record": "code brackets", "farm_identity": "sprout",
    "farm_profile_identity": "sprout", "house_profile": "building", "job": "wrench",
    "lcl_domain": "node tree filled", "offer": "receipt", "offering_record": "receipt",
    "personnel_profile": "natural entity profile", "plantae_entry": "sprout",
    "project_artifact": "hexagon", "project_fact": "hash", "project_profile": "folder",
    "project_text": "note", "region_profile": "polygon", "setting_row": "code brackets",
    "sited_feature": "pin", "street_profile": "pin", "svg_glyph": "dot",
    "taxon_record": "tag", "workmen_profile": "legal entity profile",
    # The library's KIND FAMILIES (`kind_<family>`), each its own mark where a drawing allows,
    # as the sprite gives each kind its own icon: two kinds side by side in a tree must not
    # look alike (`icon_sprite`'s class-tree table, whose intent each of these follows).
    "admin_entity_profile": "map", "canvass_log": "house", "classification": "funnel",
    "contacts": "person", "drawing": "picture", "entity_profile": "legal entity",
    "event_log": "calendar", "job_log": "gear check", "job_profile": "hard hat",
    "log": "log", "market_log": "chart", "measure": "ruler",
    # One party's copy of a contract's conversation (2026-12-02): the inbox tray, since the
    # registry already wears the envelope.
    "message_log": "tray in", "network_log": "link",
    # A person's values sealed to the hidden address (2026-12-02): the padlock, the class and
    # its one archetype alike.
    "addressed_values": "padlock", "addressed_value": "padlock",
    "note": "note", "place_profile": "pin", "plantae_profile": "sprout",
    "product_profile": "box", "profile": "contact card", "project": "folder",
    "registry": "envelope", "roster": "handshake", "settings": "gear",
    "site_analytics": "chart", "stock_log": "moving truck", "trade_profile": "briefcase",
    # A tax ledger (2026-12-16): the number sign for the book of figures, and the receipt
    # for one entry of it, which is what an entry is kept with. Both are marks the glyph
    # library already draws, so no tree waits on a new drawing to wear them.
    "tax_ledger": "hash", "tax_entry": "receipt",
}

#: How the library names what belongs to an archetype beside the archetype itself: its
#: document head (`kind_X`), its view (`viewscope_X`), its taxonomy form (`X_txa`). Each
#: wears X's glyph, so a type's mark is stated once.
_TYPE_PREFIXES = ("kind_", "viewscope_")
_TYPE_SUFFIXES = ("_txa",)


def archetype_of(name: str) -> str:
    """The archetype a library document's ``name`` belongs to: ``viewscope_event`` ->
    ``event``. A name with no such prefix or suffix is its own archetype."""
    name = as_text(name)
    for prefix in _TYPE_PREFIXES:
        if name.startswith(prefix) and len(name) > len(prefix):
            name = name[len(prefix):]
            break
    for suffix in _TYPE_SUFFIXES:
        if name.endswith(suffix) and len(name) > len(suffix):
            name = name[:-len(suffix)]
            break
    return name


def type_glyph(name: str, convention: Convention | None = None) -> str:
    """The glyph TITLE the datum document type ``name`` wears — its own (the convention's
    class glyph, then :data:`TYPE_GLYPHS`), else its archetype's when ``name`` is a kind,
    view or taxonomy form of one, else the `archetypes` kind's mark. Never ``""``."""
    convention = convention or from_constants()
    return (own_type_glyph(name, convention)
            or convention.structural_glyphs.get(ld.CLASS_KINDS[0], "") or convention.default_glyph)


def own_type_glyph(name: str, convention: Convention | None = None) -> str:
    """:func:`type_glyph` without its fallback: ``""`` for a type nothing names a mark for."""
    convention = convention or from_constants()
    for candidate in dict.fromkeys((as_text(name), archetype_of(name))):
        title = convention.class_glyphs.get(candidate, "") or TYPE_GLYPHS.get(candidate, "")
        if title:
            return title
    return ""


def pinned_archetype(title: str) -> str:
    """The archetype a source pin titled ``<msn>.archetype_<name>`` names, or ``""`` when the
    pin names a document of any other sandbox."""
    _owner, _dot, declared = as_text(title).partition(".")
    declared = declared or as_text(title)
    prefix = f"{ARCHETYPE_LIBRARY_SANDBOX}_"
    return declared[len(prefix):] if declared.startswith(prefix) else ""


@dataclass(frozen=True)
class Convention:
    """What every local domain is made of."""

    #: role -> the label the branch carries (root, meta, glyphs, documents, …).
    labels: dict[str, str] = field(default_factory=dict)
    #: The canonical glyph titles in slot order.
    glyphs: tuple[str, ...] = ()
    #: role -> the glyph TITLE a structural node of that role wears.
    structural_glyphs: dict[str, str] = field(default_factory=dict)
    #: role -> what a node FILED under that branch wears where it is not the branch's own
    #: mark (`MEMBER_GLYPHS`: a source pin's silcrow under the books).
    member_glyphs: dict[str, str] = field(default_factory=dict)
    #: The kinds under `artifacts`, in order.
    artifact_kinds: tuple[str, ...] = ()
    #: The kinds under `classes`, in order — the derived three and any the convention adds.
    class_kinds: tuple[str, ...] = ()
    #: class kind -> the labels its children carry, for the kinds the convention SEEDS
    #: (a derived kind's children come from the library and the anchor, not from here).
    vocabularies: dict[str, tuple[str, ...]] = field(default_factory=dict)
    #: class label -> the glyph TITLE it wears (`CLASS_GLYPHS`; off a tree, every class node).
    class_glyphs: dict[str, str] = field(default_factory=dict)
    #: The default glyph an ordinary node wears.
    default_glyph: str = ld.DEFAULT_GLYPH
    #: Where it came from — a document id, or "constants".
    source: str = "constants"

    def label(self, role: str) -> str:
        return self.labels.get(role) or role

    def to_dict(self) -> dict[str, Any]:
        return {
            "labels": dict(self.labels), "glyphs": list(self.glyphs),
            "structural_glyphs": dict(self.structural_glyphs),
            "member_glyphs": dict(self.member_glyphs),
            "artifact_kinds": list(self.artifact_kinds), "class_kinds": list(self.class_kinds),
            "vocabularies": {k: list(v) for k, v in self.vocabularies.items()},
            "class_glyphs": dict(self.class_glyphs),
            "default_glyph": self.default_glyph, "source": self.source,
        }


def from_constants() -> Convention:
    """The convention the code carries — the bootstrap, and what a library must agree with."""
    labels = {role: role for role in STRUCTURAL_ROLES}
    labels.update({
        "glyphs": ld.GLYPH_BRANCH_LABEL, "documents": ld.DOCUMENT_BRANCH_LABEL,
        "sources": ld.SOURCE_BRANCH_LABEL, "artifacts": ld.ARTIFACT_BRANCH_LABEL,
        "anchor": ld.RESERVED_SLOT_TITLES[ld.ANCHOR_SLOT_ORDINAL],
        "local_domain_slot": ld.RESERVED_SLOT_TITLES[ld.LOG_SLOT_ORDINAL],
    })
    return Convention(
        labels=labels, glyphs=tuple(ld.CANONICAL_GLYPHS),
        structural_glyphs={role: ld.STRUCTURAL_GLYPHS.get(role, ld.DEFAULT_GLYPH)
                           for role in STRUCTURAL_ROLES},
        member_glyphs=dict(ld.MEMBER_GLYPHS),
        artifact_kinds=tuple(ld.ARTIFACT_KINDS),
        class_kinds=(*ld.CLASS_KINDS, *BASE_VOCABULARIES),
        vocabularies={k: tuple(v) for k, v in BASE_VOCABULARIES.items()},
        class_glyphs=dict(CLASS_GLYPHS),
        default_glyph=ld.DEFAULT_GLYPH, source="constants",
    )


def _child_labelled(log: Any, parent: str, label: str) -> str:
    return log.child_labelled(parent, label)


def from_log(log: Any, *, source: str = "") -> Convention:
    """Read the convention a tree states — the library's, when the tree is the library's.

    Roles are found by POSITION in the base structure (the meta root's branches, the
    reserved slots, the kinds under `artifacts` and `classes`) and their labels and glyphs
    are whatever the tree carries, which is the point: the operator renames a branch or
    changes what it wears in the library and this reads it back.
    """
    glyph_title = {slot: as_text(entry.label) for slot, entry in log.icons().items()}

    def wears(node: str) -> str:
        return glyph_title.get(log.icon_of(node), "") if node else ""

    labels: dict[str, str] = {}
    structural: dict[str, str] = {}

    def take(role: str, node: str) -> None:
        if node:
            labels[role] = as_text(log.label_of(node))
            structural[role] = wears(node)

    take(ld.ROOT_LABEL, log.root)
    take(ld.META_LABEL, log.meta_root)
    take("glyphs", log.glyph_root)
    take("documents", log.document_root)
    if log.document_root:
        reserved = dict(log.reserved_slots())          # {slot: ordinal}
        take("anchor", next((s for s, o in reserved.items() if o == ld.ANCHOR_SLOT_ORDINAL), ""))
        take("local_domain_slot",
             next((s for s, o in reserved.items() if o == ld.LOG_SLOT_ORDINAL), ""))
    take("sources", log.source_root)
    take("artifacts", log.artifact_root)
    artifact_kinds: list[str] = []
    for node, entry in log.children_of(log.artifact_root).items() if log.artifact_root else ():
        kind = as_text(entry.label)
        artifact_kinds.append(kind)
        take(kind, node)
    take(ld.CLASS_BRANCH_LABEL, log.class_root)
    class_kinds: list[str] = []
    vocabularies: dict[str, tuple[str, ...]] = {}
    for node, entry in log.children_of(log.class_root).items() if log.class_root else ():
        kind = as_text(entry.label)
        class_kinds.append(kind)
        take(kind, node)
        children = tuple(as_text(e.label) for e in log.children_of(node).values())
        if kind not in ld.CLASS_KINDS:
            vocabularies[kind] = children
    # What every class wears, by label, the first node of a label deciding (a class may sit
    # under two kinds — `event` is an archetype and a kind of event — and wears one glyph).
    class_glyphs: dict[str, str] = {}
    for node in sorted(log.entries, key=ld.node_order):
        if node != log.class_root and _kind_of(log, node):
            class_glyphs.setdefault(as_text(log.label_of(node)), wears(node))
    take(ld.OBJECT_BRANCH_LABEL, log.object_root)
    glyphs = tuple(as_text(entry.label) for entry in log.icons().values())
    default = glyph_title.get(log.default_glyph(), ld.DEFAULT_GLYPH)
    return Convention(
        labels=labels, glyphs=glyphs, structural_glyphs=structural,
        # The code's word: the library's own sources hold only archetype pins, each wearing
        # its type, so its tree has no plain pin to state a member's mark by.
        member_glyphs=dict(ld.MEMBER_GLYPHS),
        artifact_kinds=tuple(artifact_kinds), class_kinds=tuple(class_kinds),
        vocabularies=vocabularies,
        # A class the tree does not carry wears what the code's bootstrap gives it: the
        # library's tree holds the classes ITS anchor declares, and an archetype minted
        # after it (`canvass_visit`, `job_service`) would otherwise be named by no
        # convention at all and wear its kind's mark in every tree. What the tree states wins.
        class_glyphs={**CLASS_GLYPHS,
                      **{label: title for label, title in class_glyphs.items() if title}},
        default_glyph=default or ld.DEFAULT_GLYPH, source=source or "log",
    )


def _kind_of(log: Any, node: str) -> str:
    """The KIND a class node sits under — the child of `classes` on its parent chain — or
    ``""`` for a node that is not under `classes` at all (or is `classes` itself)."""
    root = as_text(log.class_root)
    token = as_text(node)
    if not root or not token.startswith(root + "-"):
        return ""
    depth = root.count("-") + 1
    return "-".join(token.split("-")[:depth + 1])


def is_archetype_word(log: Any, node: str) -> bool:
    """Whether ``node`` is a word of the `archetypes` vocabulary — a type, drawn framed."""
    kind = _kind_of(log, node)
    return bool(kind) and kind != as_text(node) and (
        as_text(log.label_of(kind)) == ld.CLASS_KINDS[0])


def class_glyph(log: Any, node: str, convention: Convention) -> str:
    """The glyph TITLE the convention dresses a class node in, or ``""`` for any other node.

    A structural kind wears its role's glyph; any other class wears its own
    (`class_glyphs`, by label) or, having none, its kind's — so a unit wears the ruler and
    a word of a vocabulary wears its vocabulary's mark without either being listed.
    """
    kind = _kind_of(log, node)
    if not kind:
        return ""
    kind_label = as_text(log.label_of(kind))
    kind_wears = (convention.structural_glyphs.get(kind_label, "")
                  if kind_label in ld.CLASS_KINDS
                  else convention.class_glyphs.get(kind_label, ""))
    if node == kind:
        return kind_wears
    label = as_text(log.label_of(node))
    if kind_label == ld.CLASS_KINDS[0]:
        # A word of the `archetypes` vocabulary IS a type: it wears that type's mark.
        return own_type_glyph(label, convention) or kind_wears
    return convention.class_glyphs.get(label, "") or kind_wears


def undrawable(convention: Convention, drawable: Any) -> list[str]:
    """The glyph titles ``convention`` dresses a tree in that nothing in ``drawable`` draws
    — what the glyph library must be seeded with before any tree can wear them."""
    can_draw = {ld.title_key(t) for t in drawable}
    named = [*convention.structural_glyphs.values(), *convention.member_glyphs.values(),
             *convention.class_glyphs.values(), *TYPE_GLYPHS.values(), ld.SANDBOX_GLYPH,
             *ld.SANDBOX_GLYPHS.values()]
    return sorted({t for t in named if t and ld.title_key(t) not in can_draw})


def class_dress(log: Any, convention: Convention) -> dict[str, str]:
    """``{class node: the glyph title it should wear}`` for every class still wearing a
    GENERIC mark — the default, or what its kind wears or is to wear — that the convention
    would change. A glyph somebody chose is not generic, and is left on the node.

    The structural kinds are not here: they are re-worn by role (`_structural_nodes`).
    """
    titles = {slot: as_text(entry.label) for slot, entry in log.icons().items()}

    def worn(node: str) -> str:
        return titles.get(log.icon_of(node), "")

    out: dict[str, str] = {}
    for node in sorted(log.entries, key=ld.node_order):
        kind = _kind_of(log, node)
        if not kind or (node == kind and as_text(log.label_of(kind)) in ld.CLASS_KINDS):
            continue
        wanted = class_glyph(log, node, convention)
        now = worn(node)
        # What counts as generic is what the node would wear had nobody chosen: the default,
        # or its PARENT's mark. For a word that parent is its kind; for a kind node itself
        # (`node == kind`) it is the classes branch — the kind's own glyph is the very thing
        # in question, and counting it generic would re-dress every glyph an operator chose.
        if node == kind:
            generic = {convention.default_glyph, worn(log.class_root)}
        else:
            generic = {convention.default_glyph, worn(kind), class_glyph(log, kind, convention)}
        generic.add(SUPERSEDED_CLASS_GLYPHS.get(as_text(log.label_of(node)), ""))
        generic.discard("")
        if wanted and now != wanted and (not now or now in generic):
            out[node] = wanted
    return out


#: The kind a document with no archetype is placed under.
UNKINDED_OBJECTS = "documents"


def placed_objects(log: Any, documents: Any, convention: Convention, *,
                   anchor_name: str = "") -> list[dict[str, Any]]:
    """Where the convention PLACES the documents no node of the tree reaches: by kind.

    ``documents`` is ``(name, archetype, label)`` for every document the sandbox holds,
    the label being what its node is called (a title, or the name when no title is read). A
    document is REACHED when a slot files it, when it is a node's own (a glyph or an
    artifact is named for its node), or when it is the anchor or the tree; the rest are
    placed under the objects branch, one kind per archetype (`documents` for none), in the
    order the kinds first appear. The operator's convention (2026-11-19): documents
    "organized by type or however a user might change a default convention of
    organization" — this is the default, read on every paint, so a document made by any
    door appears under its kind with no write; filing one on the tree is the person's
    change, and it leaves its kind for the node they chose.

    Each kind wears the glyph the tree's class node of that name wears, else the glyph the
    convention gives the class when the tree holds it, else `document` — the glyph a datum
    document of that class is drawn with. Pure: the caller reads the documents.
    """
    from micyte.core.document_naming import ANCHOR_DOCUMENT_NAMES, LOCAL_DOMAIN_DOCUMENT_NAMES

    if not as_text(getattr(log, "object_root", "")):
        return []
    # A slot files its document by the slot's own address (`file_document` renames it to
    # the slot), so a filed document is a node's name like a glyph's; the reserved pair
    # names the anchor and the tree, which are `own`.
    own = set(ANCHOR_DOCUMENT_NAMES) | set(LOCAL_DOMAIN_DOCUMENT_NAMES) | {as_text(anchor_name)}
    classes = {}
    for node in sorted(log.entries, key=ld.node_order):
        if _kind_of(log, node):
            classes.setdefault(as_text(log.label_of(node)), node)
    kinds: dict[str, dict[str, Any]] = {}
    for name, archetype, title in documents or ():
        token = as_text(name)
        if not token or token in log.entries or token in own:
            continue
        kind = as_text(archetype) or UNKINDED_OBJECTS
        if kind not in kinds:
            node = classes.get(kind, "")
            glyph = (log.icon_of(node) if node else "") or log.glyph_slot(
                convention.class_glyphs.get(kind, "")) or log.glyph_slot("document") or (
                log.default_glyph())
            kinds[kind] = {"kind": kind, "label": kind.replace("_", " "), "class_node": node,
                           "glyph": as_text(glyph), "documents": []}
        kinds[kind]["documents"].append({"name": token, "title": as_text(title) or token})
    return list(kinds.values())


def disagreements(stated: Convention, expected: Convention, *,
                  drawable: Any = None) -> list[str]:
    """Every way ``stated`` differs from ``expected`` on what the SEED needs, by name.

    The seed needs labels for the roles it mints, a glyph for each, the kinds and the
    vocabularies. A library that renamed a branch, changed what a role wears, or added a
    vocabulary is a convention the seed must honour — and the constants must be brought
    to say the same, or a fresh store (no library) would seed a different tree than a
    live one. So this is the agreement test, and it is symmetric on purpose.

    ``drawable`` (glyph titles, compared as the library keys them) limits the glyph
    comparisons to glyphs the store can draw: a wear nobody can draw is not a change the
    library could take, so it is a missing DRAWING (`undrawable`), not a disagreement that
    would read as behind for ever. ``None`` compares every glyph — the pure agreement test.
    """
    can_draw = (None if drawable is None
                else {ld.title_key(t) for t in drawable})

    def differs(now: str, wanted: str) -> bool:
        return bool(now and wanted and now != wanted
                    and (can_draw is None or wanted.strip().lower() in can_draw))

    out: list[str] = []
    for role in STRUCTURAL_ROLES:
        if stated.label(role) != expected.label(role):
            out.append(f"{role}: label {stated.label(role)!r} vs {expected.label(role)!r}")
        wear_s = stated.structural_glyphs.get(role, "")
        wear_e = expected.structural_glyphs.get(role, "")
        if differs(wear_s, wear_e):
            out.append(f"{role}: wears {wear_s!r} vs {wear_e!r}")
    # Glyph titles are compared IN ORDER: a slot's ordinal is the drawing every node cites.
    # Kinds and vocabularies are compared as SETS: a reader finds them by label, and a tree
    # brought up later minted its missing kind after the ones it had.
    # The expected glyphs are the PREFIX of the stated: a tree holds more after them once the
    # convention dresses its classes (2026-11-22), and those are compared by class below.
    if tuple(stated.glyphs[:len(expected.glyphs)]) != tuple(expected.glyphs):
        out.append(f"glyphs: {list(stated.glyphs)} vs {list(expected.glyphs)}")
    if set(stated.artifact_kinds) != set(expected.artifact_kinds):
        out.append(f"artifact kinds: {sorted(stated.artifact_kinds)} vs {sorted(expected.artifact_kinds)}")
    if set(stated.class_kinds) != set(expected.class_kinds):
        out.append(f"class kinds: {sorted(stated.class_kinds)} vs {sorted(expected.class_kinds)}")
    for kind in sorted(set(stated.vocabularies) | set(expected.vocabularies)):
        if set(stated.vocabularies.get(kind, ())) != set(expected.vocabularies.get(kind, ())):
            out.append(f"{kind}: {sorted(stated.vocabularies.get(kind, ()))} vs "
                       f"{sorted(expected.vocabularies.get(kind, ()))}")
    # A class both sides dress must wear the same glyph. One side only is not a difference:
    # a tree's classes come from its anchor, and the constants name only the classes with a
    # glyph of their own.
    for label in sorted(set(stated.class_glyphs) & set(expected.class_glyphs)):
        if differs(stated.class_glyphs[label], expected.class_glyphs[label]):
            out.append(f"class {label}: wears {stated.class_glyphs[label]!r} vs "
                       f"{expected.class_glyphs[label]!r}")
    if stated.default_glyph != expected.default_glyph:
        out.append(f"default glyph: {stated.default_glyph!r} vs {expected.default_glyph!r}")
    return out


__all__ = [
    "ARCHETYPE_LIBRARY_SANDBOX",
    "BASE_VOCABULARIES",
    "CLASS_GLYPHS",
    "CONTACT_STATUS_KIND",
    "CONTACT_STATUS_WORDS",
    "CONTACT_TAG_KIND",
    "CONTACT_TYPE_KIND",
    "PROJECT_FACT_KIND",
    "PROJECT_ROLE_KIND",
    "PROJECT_STATUS_KIND",
    "STOCK_EVENT_KIND",
    "STRUCTURAL_ROLES",
    "SUPERSEDED_CLASS_GLYPHS",
    "TYPE_GLYPHS",
    "UNKINDED_OBJECTS",
    "Convention",
    "archetype_of",
    "class_dress",
    "class_glyph",
    "disagreements",
    "from_constants",
    "from_log",
    "is_archetype_word",
    "own_type_glyph",
    "pinned_archetype",
    "placed_objects",
    "type_glyph",
    "undrawable",
]
