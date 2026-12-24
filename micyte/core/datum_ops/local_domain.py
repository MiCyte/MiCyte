"""The local domain LOG — a node may denote a document, and the log is where it says so.

A local domain document has always answered one question per row: *what is this node
called*. From 2026-08-19 it answers a second one for the rows that have it to give: *which
document does this node denote*. The operator's words: "create a type of lcl_id entry that
not only associates a title to that node address, but ... defines that node as a 'pointer'
in essence to that document."

## The address IS the arity

A datum address is ``<layer>-<value_group>-<iteration>`` and **value_group is the tuple
count** (:mod:`micyte.core.mss.document_codec`: "the VG number = tuple count"). So the two
shapes a local domain row can take are not a convention this module invents — they are
where the rows already have to live:

======================================================  ===========================
``4-2-N``  ``[addr, lcl_id, <node>, title, <bits>]``     a node
``4-3-N``  ``[addr, lcl_id, <node>, title, <bits>,       a node that DENOTES a document
            lcl_id, <slot>]``
======================================================  ===========================

``<slot>`` is a child of the **meta root** — the reserved branch whose children are
document slots — and the datum document it names is CALLED that slot (``lv.<msn>.<sandbox>
.1-7.<hash>``). That is the whole change: the association used to ride the document's
filename (``note_2-1-3_yes``) and now rides a cell.

## Exactly one definition row per node

Attaching a document MOVES a node's row from ``4-2-*`` to ``4-3-*``; detaching moves it
back. Never both. :class:`~micyte.core.datum_ops.datum_resolve.NameIndex` resolves a label
by ``setdefault`` — first row in document order wins — and ``LclBuilder.ensure`` already
records what a second definition row costs: "Two definition rows make a node's label
order-dependent and its kind ambiguous." One row per node is what lets every existing
reader (:func:`defined_node_addrs`, :func:`node_kind_index`, :func:`view_token_index`) keep
working untouched: they match by SHAPE, not by address family.

## What a slot's TITLE carries

The slot node's label is the DOCUMENT's title — which is what makes "the drop-down should
simply display the titles of the datum docs, not the lcl_id's" one read of the tree rather
than a second index.

An ANSWER is a slot titled ``<node> <option>`` (``2-1-3 yes``). That is the operator's own
naming from 2026-08-19, moved off the filename and onto the title cell. The leaf rule is
untouched by it: an answer is still a document, never a child node, so a node that poses a
question in a writing still takes no children.

## The meta root is found by LABEL

The operator named node ``1``. This module finds it by its reserved label anyway, the way
``actions_root`` finds the actions branch — ``insert_node`` can re-key any address, and a
hardcoded ``1`` would be a second statement of a fact the tree already carries. Seeding and
the migration put it at ``1``; a tree that later moves it keeps working.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from typing import Any

from micyte.core.structures.samras.structure import as_text

from .datum_resolve import NODE_KIND_TYPE, decode_label, kind_of_marker
from .lens_transforms import text, words
from .node_addrs import parent_of
from .refs import _head, _is_definition_head, is_node_addr_reference, is_node_ref_marker

#: THE BASE STRUCTURE every local domain carries (operator, 2026-09-08), found by LABEL
#: at every level — the ordinals are only where the SEED puts it, because `insert_node`
#: can re-key any address and a reader that trusted an ordinal would break on the first
#: tree that moved.
#:
#:     1        local_domain                      ROOT_LABEL
#:     1-1      meta                              META_LABEL
#:     1-1-1    glyphs      1-1-1-n  a drawing    GLYPH_BRANCH_LABEL
#:     1-1-2    documents   1-1-2-n  a slot       DOCUMENT_BRANCH_LABEL (reserved 1, 2)
#:     1-1-3    sources     1-1-3-n  a pin        SOURCE_BRANCH_LABEL
#:     1-1-4    artifacts   1-1-4-k  a KIND       ARTIFACT_BRANCH_LABEL / ARTIFACT_KINDS
#:     1-2      classes     1-2-k    a vocabulary CLASS_BRANCH_LABEL / CLASS_KINDS
#:     1-3      objects     free-form             OBJECT_BRANCH_LABEL
#:
#: ONE root. The operator's own tree, which was root `2` (and root `1` on five live trees
#: whose meta sat at `2`), is the `objects` branch's children. A second top-level node is
#: no longer a shape this module writes, and since the 25 live trees migrated
#: (2026-09-09) not one it reads either: the pre-2026-09-08 shape — a root labelled
#: `documents` with `icons`/`documents` beneath — is read by exactly one program,
#: `migrate_local_domain_base._read_legacy_log`, which needs it in order to leave it.
ROOT_LABEL = "local_domain"
META_LABEL = "meta"
META_ORDINAL = 1
CLASS_BRANCH_LABEL = "classes"
CLASS_BRANCH_ORDINAL = 2
OBJECT_BRANCH_LABEL = "objects"
OBJECT_BRANCH_ORDINAL = 3
#: THE SYSTEM TREE's one branch more (``docs/standards/mpi/system-tree.md`` §1). An
#: instance's own tree is the local domain of its ``system`` sandbox, and its other
#: sandboxes are nodes beneath this branch: ``1-4-s`` a sandbox, ``1-4-s-r`` a source of it,
#: ``1-4-s-r-v`` a version of that source.
#:
#: Found by its PLACE AND its label, where every other branch is found by label alone: its
#: ordinal is written into every address beneath it, so it is the root's fourth child or it
#: is not this branch. The place alone is not enough either. Measured 2026-12-11 on a copy
#: of a hosted store: one tree of 33 already holds a fourth child of its root, a vocabulary
#: three scripts wrote there, and it is nobody's sandboxes.
SANDBOX_BRANCH_LABEL = "sandboxes"
SANDBOX_BRANCH_ORDINAL = 4
#: The three vocabularies under `classes`, in ordinal order: 'type' denotations the
#: interface offers when a datum document is created (archetypes), the babelette chains
#: an anchor declares (datum_types), and the kinds of dated thing the calendar draws.
CLASS_KINDS: tuple[str, ...] = ("archetypes", "datum_types", "events")
#: The four kinds under `artifacts`, in ordinal order. An artifact slot hangs UNDER its
#: kind (`1-1-4-1-n`), which is how a client's Resources tab derives its subtabs.
ARTIFACT_KINDS: tuple[str, ...] = ("image", "record", "video", "memo")

#: The label a ROOT must carry for its children to be the document namespace — the
#: PRE-2026-09-08 meta root. Still read (every live tree carries it until Phase 3 of
#: TASK-2026-09-08-001 migrates it); never seeded again.
DOCUMENT_ROOT_LABEL = "documents"

#: THE FLOOR. Every definition row wears a glyph, so the least a row may be is `4-3`
#: (node, title, glyph) and a row that denotes something is `4-4`. `4-2` is READ — every
#: live tree still has them — and never written where there is a glyph to wear:
#: `LclBuilder._add_row` defaults the glyph and `set_node_icon` refuses to take one away.
#: A tree with no glyph branch at all (the pre-migration shape) keeps writing `4-2`,
#: because a default glyph that does not exist would be a dangling reference written into
#: every node at once — the 2026-08-20 lesson.
DEFAULT_GLYPH = "circle"
#: The canonical drawings every sandbox holds under `glyphs`, in slot order — `circle`
#: first because it is the default every ordinary node wears. Eleven, not twelve: FND's
#: `glyph` library carries a twelfth document that is its own icon-branch copy of `circle`.
CANONICAL_GLYPHS: tuple[str, ...] = (
    "circle", "disc", "dot", "ring", "square", "document", "folder", "anchor mark",
    "log", "link", "code brackets",
)
#: What the STRUCTURAL nodes wear, by role. Fixed rather than chosen: a structural node is
#: the same thing in every sandbox, so it looks the same in every sandbox.
STRUCTURAL_GLYPHS: dict[str, str] = {
    # The glyph mark since 2026-11-30 (the operator's mock-up: "the new symbol for glyphs ...
    # for the meta node but also the resource offered up and also the sandbox from which
    # that resource is made" — the glyph sandbox's own face is `SANDBOX_GLYPHS`).
    ROOT_LABEL: "ring", META_LABEL: "folder", "glyphs": "glyph mark", "documents": "document",
    # The tag and the honeycomb since 2026-11-26 (the operator: "a hexagon and three hexagons
    # ... for artifact child nodes and the binary artifact parent node respectively"; "for the
    # class parent node, `1-2`, ... a glyph of a tag"). The books on `sources` since
    # 2026-11-30 ("a new icon for sources overall"); the silcrow it wore from 11-26 stays on
    # every pin under it (`MEMBER_GLYPHS`). A file wears its artifact kind's mark
    # (`convention_standing.member_dress`) without being listed here, and a pin naming an
    # ARCHETYPE wears the type it defines (2026-11-29). The kinds' hexagon gave way to a mark each.
    "sources": "books", "artifacts": "three hexagons", CLASS_BRANCH_LABEL: "tag",
    # The cube since 2026-11-22: the operator's sketch of a local domain (2026-11-19) draws
    # the objects branch as one, its kinds of object beneath. A unit is measured, an event
    # is a time; until then both kinds wore their branch's mark and said nothing.
    OBJECT_BRANCH_LABEL: "cube", "anchor": "anchor mark",
    # A GLYPH PER TYPE (2026-11-29, the operator: "each datum doc type to have a glyph
    # defined", "the artifact glyphs each need their own type representation"). The slot
    # holding the tree document wears the local domain log's type, the joined nodes; each
    # artifact kind its own medium, and a file filed under it wears its kind's.
    "local_domain_slot": "node tree",
    "image": "picture", "record": "record button", "video": "play", "memo": "waveform",
    "archetypes": "code brackets", "datum_types": "ruler", "events": "clock",
}

#: What a sandbox's OWN node (`SANDBOX_IDENTITY_ORDINAL`) wears until somebody dresses it: the
#: sandbox mark, a ring carrying six dots (2026-11-29, the operator: "a sandbox defines its
#: glyph under meta, so for system we can keep it a default glyph"). Not a structural role —
#: a structural node is re-dressed by every apply, and this one is the tree's to choose.
SANDBOX_GLYPH = "sandbox"
#: The sandboxes with a mark of their own, which their own node wears in place of the sandbox
#: mark (2026-11-30, the operator's mock-up drew the registrar, the glyph library and AgNet):
#: the face a resource is drawn with when it is offered up (`lcl_editor.sandbox_faces`). Not a
#: structural role either; a face somebody chose on the node stays.
SANDBOX_GLYPHS: dict[str, str] = {"registrar": "scroll", "glyph": "glyph mark", "agnet": "barn"}
#: What a node FILED under a structural branch wears where that is not the branch's own mark:
#: a source pin keeps the silcrow (2026-11-26, "used across all local domains for source
#: nodes") now the branch wears the books. A branch not named here lends its members its own.
MEMBER_GLYPHS: dict[str, str] = {"sources": "silcrow"}

#: What a structural node wears while the convention's own glyph cannot be drawn — one of the
#: canonical eleven every tree holds, and what each wore before 2026-11-22 — so a store whose
#: glyph library lacks the cube shows the objects branch as it always did, not as a blank.
STRUCTURAL_FALLBACK: dict[str, str] = {
    OBJECT_BRANCH_LABEL: "disc", "datum_types": "code brackets", "events": "log",
    "sources": "link", "artifacts": "square", CLASS_BRANCH_LABEL: "code brackets",
    "image": "square", "record": "document", "video": "square", "memo": "document",
    "glyphs": "dot",
    "local_domain_slot": "log",
}

#: The meta root's THREE branches, found by label exactly as the meta root itself is.
#:
#: The operator's numbering (2026-08-20): "canonicalizing icons as child nodes of ``1-1``
#: and all other documents as child nodes under ``1-2``". The split is not filing tidiness
#: — it is what makes a third reference SELF-DESCRIBING. An icon reference and a document
#: reference are both an ``lcl_id`` marker naming a node, so nothing in the cell tells them
#: apart; once icons live under one branch and documents under the other, the ADDRESS does,
#: and one row family can carry either.
#: The third branch, added 2026-08-23 for the `artifact` datum type (plan P5): a file
#: whose bytes are datum rows, filed by the node that denotes it exactly as a document is.
#:
#: ORDINAL 3 UNDER THE META ROOT, never the literal address `1-3`. Measured across all 13
#: live trees: the meta root is `1` in seven and `2` in six, so `artifacts` lands at `1-3`
#: in seven and `2-3` in six. Writing `1-3` would file artifacts into the ORDINARY domain
#: tree of the other six — where `1-3` is already `classification` or `event_class` in four
#: of them. Ordinal 3 under the correct meta root is free in 13 of 13, which is the only
#: reason this can be additive the way the 2026-08-20 documents retrofit was.
#: `glyphs` since 2026-09-08 (the operator's word). `icons` is the spelling every live
#: tree carries and is READ as the same branch; the seed writes `glyphs`.
GLYPH_BRANCH_LABEL = "glyphs"
ICON_BRANCH_LABEL = "icons"
DOCUMENT_BRANCH_LABEL = "documents"
SOURCE_BRANCH_LABEL = "sources"
ARTIFACT_BRANCH_LABEL = "artifacts"
GLYPH_BRANCH_ORDINAL = 1
ICON_BRANCH_ORDINAL = GLYPH_BRANCH_ORDINAL
DOCUMENT_BRANCH_ORDINAL = 2
SOURCE_BRANCH_ORDINAL = 3
#: 4 under the canonical meta (`1-1-4`). It was ordinal 3 under the legacy meta from
#: 2026-08-23 to 2026-09-08 and no live tree ever minted it, which is what let it move.
ARTIFACT_BRANCH_ORDINAL = 4

#: THE TREE'S OWN NAME AND FACE (2026-11-24). The operator: "have a 5th node for the
#: sandbox, denoting a datum with the sandbox's title, glyph, `1-1-5`. Make that canonical
#: so that less code is needed to build things 'One-Off' and are more deterministic by
#: looking for expected conventions of datum structure like this. Similarly have `1-1-6`
#: be the node for a channel, if applicable."
#:
#: So meta's fifth child IS the sandbox — its label the sandbox's title, the glyph it wears
#: the sandbox's glyph — and its sixth, on a sandbox that publishes a channel, is the
#: channel. A surface that shows a sandbox or its channel reads them here, rather than
#: carrying a title or a sprite of its own; changing either is renaming a node or choosing
#: its glyph, which the tree already does.
#:
#: Found by ORDINAL, unlike the four branches beside them, because the label IS the title:
#: the one thing a reader cannot know before it reads. Measured before choosing: on
#: 2026-11-24 all 31 live trees held exactly the four branches, so 5 and 6 were free in
#: every one of them.
SANDBOX_IDENTITY_ORDINAL = 5
CHANNEL_IDENTITY_ORDINAL = 6

#: The three families a definition row can live in. Stated here rather than spelled at each
#: reader, because they are one fact — a row's arity — written three ways.
#:
#: ``4-3`` widened rather than split on 2026-08-20. It used to mean "denotes a document";
#: it now means "carries one further lcl reference", and which KIND that is comes from the
#: branch the address sits under. A fourth family for "icon" would have been a second way
#: to say the same arity, and the address is the arity.
NODE_FAMILY = "4-2"
REF_FAMILY = "4-3"
FULL_FAMILY = "4-4"

#: The families the BASE shapes live in, in arity order: a node (2 pairs), a node wearing
#: a glyph or denoting a document (3), a node doing both (4). NOT every family a definition
#: row can live in: a row minted with further pairs — a record container's VIEW marker, a
#: source's pin — carries one pair more per extra and lives one family higher, because the
#: address IS the arity (I7). Readers that mean "is this row a node definition at all"
#: ask :func:`is_definition_address` and the head's shape, never these names; six readers
#: matched these prefixes until 2026-09-29 and would have been blind to a five-pair row.
DEFINITION_FAMILIES: tuple[str, ...] = (NODE_FAMILY, REF_FAMILY, FULL_FAMILY)
#: The same, as address PREFIXES — for the base shapes only (see above).
DEFINITION_PREFIXES: tuple[str, ...] = tuple(f"{family}-" for family in DEFINITION_FAMILIES)


def is_definition_row(address: Any, head: Any) -> bool:
    """Is this lcl row a node definition — a layer-4 row whose head opens with a node?

    Looser than `refs._is_definition_head` on purpose: that predicate also requires a
    KNOWN node-ref marker, and the tree must still see a node written on a marker nobody
    classified (the delete verbs refuse to sweep exactly those — "unclassified" is a
    finding, not an invisibility). In the local domain document every layer-4 row is a
    definition row or the structural blank, so the shape asked here is the node itself.
    """
    if not is_definition_address(address) or not isinstance(head, list) or len(head) < 3:
        return False
    from micyte.core.datum_ops.refs import is_node_addr_reference

    return is_node_addr_reference(head[2])


def is_definition_address(address: Any) -> bool:
    """Could ``address`` hold a node definition row — is it an instance (layer-4) row?

    The family says the arity, not the kind; the KIND is the head's shape
    (`refs._is_definition_head`: an id-pair on a node marker, then a title). A reader
    that filters on a family tuple decides the arity a node may have, and no reader has
    that authority.
    """
    text = str(address or "")
    parts = text.split("-")
    return len(parts) == 3 and parts[0] == "4" and all(p.isdigit() for p in parts)

#: What separates a node address from an OPTION in a slot's title. A space, because a title
#: is 64 characters of printable ASCII that a person reads, and ``2-1-3 yes`` is what the
#: operator wrote. A node address cannot contain one, which is what lets the split be exact.
OPTION_SEP = " "

#: What a document created on the domain surface can BE — ``token -> (archetype, label)``.
#:
#: The operator asked for text, contacts and event logs and nothing else. Each is an
#: archetype the library already holds, so a created document is a blank INSTANCE of a real
#: shape rather than a file whose kind nothing can check; a kind with nothing behind it
#: would be a picker entry producing a document no tool can open.
#:
#: Declared HERE rather than in the write runtime because the surface and the writer both
#: need it and two lists of what a document may be is how a picker offers a kind the writer
#: refuses (the ``JOB_LOG`` rule).
DOCUMENT_KINDS: dict[str, tuple[str, str]] = {
    "text": ("text_note", "Text"),
    "contacts": ("natural_entity_profile", "Contacts"),
    "event_log": ("event_log_entry", "Event log"),
}

#: The kinds whose document OPENS WITH A HEAD ROW naming a node of the tree as its own —
#: ``token -> (archetype, label)``. A blank document is a valid instance of the three kinds
#: above: their rows arrive later, one per thing recorded. A headed kind is one subject, and
#: its first row says which node of the tree stands for it, so it cannot be created
#: unassigned: it is created ON a node, or UNDER a group, where its node is minted with it.
#:
#: Offered only where the sandbox's own ``classes/archetypes`` vocabulary holds the archetype
#: (see :func:`document_kinds`), so a sandbox seeded before a kind existed neither offers it
#: nor accepts it.
HEADED_DOCUMENT_KINDS: dict[str, tuple[str, str]] = {
    # A business's profile and its people (2026-11-29); a person's profile and a business's
    # (`natural_entity`, `legal_entity`) from 2026-11-26, and `trade_profile` before that.
    "workmen_profile": ("workmen_profile", "Workmen profile"),
    "personnel_profile": ("personnel_profile", "Personnel profile"),
}

#: The one exception to the leaf rule, as data: a headed document whose node may be minted
#: UNDER a node that already holds a document, by the kind created -> the kinds of the
#: document that node holds. A business's people are filed under the business's own node
#: (the operator, 2026-11-29: `<business>` at ``1-3-#-1``, `<person>` at ``1-3-#-1-1``), so
#: who belongs to whom is the tree's to say. Asked of the DECLARED archetype of the document
#: the node holds, which the caller reads; the log alone cannot say it.
MEMBER_KINDS: dict[str, tuple[str, ...]] = {
    "personnel_profile": ("workmen_profile",),
}

#: What kind of registrar entry a headed document's SUBJECT must be, where its archetype
#: says: only a legal entity claims a workmen profile (the operator, 2026-11-29: "only legal
#: entities can claim a profile"). The registrar's own word for it (``legal``/``natural``).
HEADED_SUBJECT_KINDS: dict[str, str] = {
    "workmen_profile": "legal",
}

#: The glyph a headed document's NODE wears when it is minted, by archetype. A new profile is
#: drawn as a person until a business's registration is disclosed (`trade_profile.figure`),
#: and its save re-dresses the node when the figure changes; a tree without the glyph mints
#: the node with the default, as before.
HEADED_DOCUMENT_GLYPHS: dict[str, str] = {
    "workmen_profile": "natural entity profile",
    "personnel_profile": "natural entity profile",
}

#: The archetypes whose documents are WRITTEN AGAINST THE TREE THEY ARE FILED ON. Each is
#: created through a door that mints a slot on this log, names the document by that slot, and
#: checks every node the document cites against this same log. So a citation in one of them
#: is known to point INTO this tree — which is what lets it FOLLOW when the tree is
#: re-addressed. Nothing weaker would do: a marker names a field, not which tree its value
#: is in, and a cell that merely looks like one of this tree's addresses may be a node of
#: another sandbox's. A document outside this set is never rewritten; an edit that would
#: re-address a node it cites is refused with the row named instead.
TREE_WRITTEN_ARCHETYPES: frozenset[str] = frozenset({
    "project_profile", "job", "workmen_profile", "personnel_profile",
    # A person's and a business's heads (2026-11-26 to 2026-11-29), until the window
    # re-points them as workmen profiles.
    "natural_entity", "legal_entity",
    # Every profile's head until 2026-11-26; still written against its tree while a store
    # holds one, until the window re-points it.
    "trade_profile"})

#: The fields whose cell is a node of the sandbox's OWN tree, whatever numbering spells
#: them: the node a row is about, and the two a job keeps beside it (where it sits in the
#: pipeline, how the work arrived), and the kinds of work a business's person does
#: (``service_type``, nodes of the ``job`` class, 2026-11-29). A row address
#: (``project_ref``) is not one.
LOCAL_CITATION_FIELDS: tuple[str, ...] = ("lcl_id", "status_ref", "lead_ref", "tag_ref",
                                          "service_type")


def follows_the_tree(log: Any, name: str, metadata: Any) -> bool:
    """Whether the document ``name`` is one whose citations follow a re-key of ``log``.

    Both halves are needed. The NAME must be a slot of this log — the document is filed on
    this tree, by the address the tree gave it. And its recorded archetype must be one of
    :data:`TREE_WRITTEN_ARCHETYPES` — a document whose writer checked each cited node
    against this tree. A table that happens to sit in the sandbox answers False.
    """
    if log is None:
        return False
    archetype = as_text(metadata.get("archetype")) if hasattr(metadata, "get") else ""
    return archetype in TREE_WRITTEN_ARCHETYPES and as_text(name) in log.slots()


def document_kinds(log: Any) -> dict[str, tuple[str, str]]:
    """What a document created in THIS sandbox can be — ``token -> (archetype, label)``.

    The one list: the surface builds its picker from it and the writer checks against it,
    both for the same log, so a kind one offers is a kind the other accepts.
    """
    kinds = dict(DOCUMENT_KINDS)
    if log is None:
        return kinds
    held: set[str] = set()
    for node, entry in log.class_kinds().items():
        if entry.label.strip().lower() == "archetypes":
            held = {as_text(child.label) for child in log.children_of(node).values()}
    for token, (archetype, label) in HEADED_DOCUMENT_KINDS.items():
        if archetype in held:
            kinds[token] = (archetype, label)
    return kinds


def grouping_refusal(log: Any, node: str, *, kind: str = "", holds: str = "") -> str:
    """``""`` when a document's node may be minted UNDER ``node``, else why it may not.

    The leaf rule from the group's side — a node that holds a document groups nothing —
    and the meta branch is the sandbox's own inventory (its glyphs, documents, sources and
    files), so a subject's node never goes there. Stated once: the surface reads it to
    decide what to offer and the writer reads it to decide what to refuse.

    ``kind`` is the archetype of the document being created and ``holds`` the declared
    archetype of the document ``node`` holds, if any: the pair :data:`MEMBER_KINDS` names
    is the one exception (a business's people under the business).

    Says nothing about the node's KIND; that is a fact of its definition row, which the
    caller holds and the log does not.
    """
    meta = as_text(getattr(log, "meta_root", ""))
    if meta and (node == meta or node.startswith(meta + "-")):
        return (f"{node} is on the {META_LABEL} branch, which lists what the sandbox "
                "holds. Create the document under a class or an object instead.")
    minted = getattr(log, "is_minted", None)
    if minted is not None and minted(node):
        return (f"{node} is on this instance's {SANDBOX_BRANCH_LABEL} branch, where a node "
                "is a sandbox, a source or a version. A document is created in the sandbox "
                "it belongs to, under a class or an object there.")
    slot = as_text(log.slot_of(node))
    if slot:
        if as_text(holds) and as_text(holds) in MEMBER_KINDS.get(as_text(kind), ()):
            return ""
        return (f"{node} denotes {slot}, and a node that holds a document groups "
                "nothing. Create this one beside it, under its parent.")
    return ""


#: A title is one title babelette: 64 characters of printable ASCII. Longer is refused with
#: the overage named rather than truncated — a document whose title is silently cut is one
#: an operator cannot find by the name they gave it.
TITLE_CHARS = 64

#: The two slots every log RESERVES, in the operator's own numbering (2026-08-20): the
#: first names the sandbox's anchor and the second names the log itself.
#:
#: They are reserved rather than minted because they are the two documents a sandbox cannot
#: be without — a sandbox with no anchor "has no namespace at all and is not a sandbox this
#: or any tool can be installed into" (``instance_baseline``), and a sandbox with no log has
#: no namespace to file anything INTO. Reserving them is what makes the id space COMPLETE:
#: with the anchor at ``1-1`` and the log at ``1-2``, every document in an adopted sandbox
#: has an lcl id, which is the property that makes "a single name space" true rather than
#: nearly true.
#:
#: Both keep their reserved FILENAMES. The operator's first brief exempted "the local domain
#: log doc itself or the anchor file" from lcl_id naming, and the exemption is load-bearing
#: in a way the exemption for any other document would not be: every reader of a sandbox
#: finds its anchor and its log BY NAME, and a document that can only be found through the
#: log cannot be the log.
ANCHOR_SLOT_ORDINAL = 1
LOG_SLOT_ORDINAL = 2

#: The first ordinal a MINTED document slot may take. Not a style choice: a slot below it
#: would collide with a reserved one, and the collision would read as a document that had
#: quietly become the anchor.
FIRST_FREE_SLOT_ORDINAL = 3

#: What the reserved slots are TITLED — the operator's own names for the two documents
#: (2026-09-08): `anchor` and `local_domain`. The title IS the document's name here, which
#: is the one place a slot's title and its document's name agree by construction.
RESERVED_SLOT_TITLES: dict[int, str] = {
    ANCHOR_SLOT_ORDINAL: "anchor",
    LOG_SLOT_ORDINAL: "local_domain",
}
#: What they were titled from 2026-08-20 to 2026-09-08, still on every live tree until
#: Phase 3 of TASK-2026-09-08-001 retitles them. `is_reserved` accepts either, because a
#: reserved slot that stopped being reserved on a relabel would let a customer's document
#: take the anchor's id — the exact hazard the title check exists to close.
LEGACY_RESERVED_SLOT_TITLES: dict[int, str] = {
    ANCHOR_SLOT_ORDINAL: "Anchor",
    LOG_SLOT_ORDINAL: "Local domain log",
}

_ADDRESS = re.compile(r"^[0-9]+(?:-[0-9]+)*$")


def is_node_address(text: str) -> bool:
    """``2-1-3`` yes, ``1`` yes, ``services`` no, ``2-1-3 yes`` no."""
    return bool(_ADDRESS.match(as_text(text)))


def option_slug(option: str) -> str:
    """An option's storable form: lowercase, ``a-z0-9-``, and never a space.

    A space is the separator :func:`parse_slot_title` splits on, so an option carrying one
    would put the split in the wrong place and the answer would read back as an unattached
    document. A dash is kept because it cannot be confused with the separator and reads the
    way somebody would type "not sure".
    """
    out: list[str] = []
    for ch in as_text(option).strip().lower():
        if ch.isascii() and ch.isalnum():
            out.append(ch)
        elif out and out[-1] != "-":
            out.append("-")
    return "".join(out).strip("-")


def slot_title(node: str, option: str = "") -> str:
    """The title an ANSWER's slot carries: ``2-1-3 yes``. Inverse of :func:`parse_slot_title`."""
    slug = option_slug(option)
    return f"{as_text(node)}{OPTION_SEP}{slug}" if slug else as_text(node)


def parse_slot_title(title: str) -> tuple[str, str]:
    """``(node, option)`` for a title that names one, else ``("", "")``.

    ``2-1-3 yes`` -> ``("2-1-3", "yes")``; ``Driveway cleaning`` -> ``("", "")``. Split at
    the FIRST space and ask whether the left half is an address — an option is one word by
    construction (:func:`option_slug`), so anything after a second space is prose that
    merely starts with something address-shaped.
    """
    text = as_text(title).strip()
    head, sep, tail = text.partition(OPTION_SEP)
    if not sep or not tail or " " in tail:
        return "", ""
    if not is_node_address(head):
        return "", ""
    return head, tail


def checked_title(title: str) -> tuple[str, str]:
    """``(title, error)`` — printable ASCII, one line, within the babelette.

    Here rather than in the write runtime because two verbs need it — creating a document
    and retitling its slot — and a second copy is how one of them starts accepting a title
    the other refuses.
    """
    text = as_text(title).strip()
    if not text:
        return "", "a document needs a title — it is what the tree and the picker show"
    bad = {ch for ch in text if not (32 <= ord(ch) <= 126)}
    if bad:
        return "", (f"the title carries {''.join(sorted(bad))!r}, which a title babelette "
                    "cannot store — it is fixed-width printable ASCII")
    if len(text) > TITLE_CHARS:
        return "", (f"this title is {len(text)} characters; a title holds at most "
                    f"{TITLE_CHARS}. Trim {len(text) - TITLE_CHARS}.")
    return text, ""


# ---------------------------------------------------------------------------- markers


def domain_markers(namespace: str) -> tuple[str, str]:
    """``(node marker, title marker)`` for one namespace's local domain rows.

    Which marker says "type" varies by anchor and always has: the farm/taxonomy stack
    carries a type on ``txa_id`` (``rf.3-1-1``) while the registrar's ``lcl`` is a pure
    vocabulary riding ``lcl_id`` (``rf.3-1-13``) throughout. Both read as a TYPE through
    ``_KIND_BY_MARKER``; the wrong one for a namespace is not an error, it is a cell that
    means something else — in the registrar numbering ``rf.3-1-1`` is
    ``HOPS-babelette-coordinate`` and ``rf.3-1-2`` is ``SAMRAS-babelette-msn_id``.

    That is not hypothetical. Measured on BPW's live ``oveure`` lcl on 2026-08-19: the
    seeded root (written through the registry) folds to ``L4:lcl_id,title`` while every row
    ``mint_child`` wrote folds to ``L4:coordinate,msn_id``. It broke nothing while nothing
    read the fold; it breaks the moment an ARCHETYPE has to recognise these rows.

    A namespace in which no candidate reads as a type is REFUSED by name. Every namespace
    the registry declares answers today: ``system`` did not until 2026-11-20, because it
    named no ``lcl_id`` at all — its ``rf.3-1-1`` is ``utc`` — and so the one sandbox
    numbered that way was the one sandbox without a tree. It now borrows the registrar's
    ``lcl_id`` address (``field_registry.EXTRA_FIELDS``), which is the fix this refusal
    was pointing at: give the namespace a type marker, never write the row without one.

    ``namespace`` is taken as the registry's by-name lookups take it, "a numbering's name or
    a sandbox token": with an instance in scope, that instance answers first for its sandbox
    of the name. That is the door for a caller that holds a SANDBOX. One that has settled
    which numbering it means asks :func:`domain_markers_in`.
    """
    from . import field_registry as fr

    return _domain_markers(namespace, fr.marker)


def domain_markers_in(numbering: str) -> tuple[str, str]:
    """:func:`domain_markers`, for the numbering NAMED ``numbering``, read exactly: no scope
    is consulted, and a name that is no numbering is refused as one with no type marker is."""
    from . import field_registry as fr

    return _domain_markers(numbering, fr.marker_in)


def _domain_markers(namespace: str, marker: Any) -> tuple[str, str]:
    tried: list[str] = []
    for field in ("txa_id", "lcl_id"):
        try:
            node_marker = marker(namespace, field)
            title_marker = marker(namespace, "title")
        except KeyError:
            tried.append(field)
            continue
        if kind_of_marker(node_marker) == NODE_KIND_TYPE:
            return node_marker, title_marker
        tried.append(field)
    raise ValueError(
        f"the {as_text(namespace) or '?'} namespace cannot express a local-domain type "
        f"node (tried {', '.join(tried)}) — a row written here would be one the editor "
        "cannot read, so it is refused instead"
    )


# ---------------------------------------------------------------------------- the log


@dataclass(frozen=True)
class Entry:
    """One node's single definition row, whichever family it lives in."""

    node: str
    label: str
    #: The document slot this node denotes, or ``""``. A child of the log's DOCUMENT
    #: branch, and the NAME of the datum document itself.
    slot: str
    #: Where the row is, so a writer can replace exactly it.
    address: str
    #: The icon slot this node wears, or ``""``. A child of the log's ICON branch, and the
    #: name of a glyph document imported from the ``glyph`` library.
    icon: str = ""
    #: The ARTIFACT this node denotes, or ``""``. A child of the log's ARTIFACT branch.
    #:
    #: NOT A THIRD TRAILING REFERENCE — the arity is unchanged, and that matters because
    #: THE ADDRESS IS THE ARITY. A head carries at most two references (`FULL_FAMILY`,
    #: `4-4`): the icon it wears and the ONE thing it denotes. `artifact` and `slot` are
    #: two readings of that single denotation, told apart by the branch the reference sits
    #: under — exactly as `4-3`'s own note already says: "it now means 'carries one further
    #: lcl reference', and which KIND that is comes from the branch the address sits under."
    #: A node therefore denotes a document or an artifact, never both, and no new family is
    #: needed to say so.
    #:
    #: A resource entry reads as three lcl ids all the same — its own node address, its
    #: icon, and the file it stands for — because the node's address is one of them.
    #:
    #: SEPARATE FIELD rather than overloading `slot`, because a caller asking "what document
    #: does this node denote" must not be handed an artifact id that will not resolve in
    #: the document store. `ARTIFACT_BRANCH_LABEL` was declared 2026-08-23 and nothing read
    #: it until 2026-08-31 — `artifacts_viewer` says so itself: "until nodes denote
    #: artifacts there is nothing to group by".
    artifact: str = ""
    #: The SOURCE this node denotes, or ``""``. A child of the log's SOURCE branch
    #: (2026-09-08): a pin on a document held elsewhere — another sandbox's, or FND's
    #: archetype library — by title and content hash, never by holding it. Like
    #: `artifact`, a third reading of the ONE denotation, told apart by branch.
    source: str = ""
    #: The content hash a SOURCE row carries in its fourth tuple (`local_domain_source`,
    #: 4-4: lcl_id, title, glyph, mss_source_binary). Empty on every other row.
    hash: str = ""

    @property
    def denotes(self) -> bool:
        return bool(self.slot)

    @property
    def wears(self) -> bool:
        return bool(self.icon)

    @property
    def denotes_artifact(self) -> bool:
        return bool(self.artifact)

    @property
    def denotes_source(self) -> bool:
        return bool(self.source)


@dataclass(frozen=True)
class LocalDomainLog:
    """What a local domain document says, read once.

    ``entries`` is keyed on node and holds at most one row per node — see the module note.
    ``meta_root`` is ``""`` for a sandbox that has not adopted the log, and every method
    below then answers emptily rather than guessing, which is the honest shape: a tree with
    no document branch denotes no documents.
    """

    entries: dict[str, Entry]
    meta_root: str
    #: The meta root's document branch, found by LABEL. Falls back to the meta root itself
    #: on a tree that has not subdivided yet, so every reader here works unchanged across
    #: the migration and nothing has to ask which shape it is looking at.
    document_root: str = ""
    #: The meta root's icon branch, found by LABEL. ``""`` until a tree subdivides — and a
    #: log with no icon branch honestly has no icons rather than a default nobody wrote.
    icon_root: str = ""
    #: The meta root's ARTIFACT branch, found by LABEL. ``""`` on every tree that has not
    #: minted one — which was all 13 of them until 2026-08-31 — and a log without it
    #: honestly denotes no artifacts rather than borrowing the document branch.
    artifact_root: str = ""
    #: THE CANONICAL SHAPE (2026-09-08). ``root`` is the node labelled `local_domain`;
    #: ``meta_root`` is its child labelled `meta`. Every root is ``""`` on a tree that
    #: has not adopted the log, and every method below answers emptily for it — such a
    #: tree honestly has no branches rather than guessed ones.
    root: str = ""
    source_root: str = ""
    class_root: str = ""
    object_root: str = ""
    #: Meta's fifth and sixth children, when the tree defines them (`SANDBOX_IDENTITY_ORDINAL`).
    sandbox_node: str = ""
    channel_node: str = ""
    #: The root's fourth child when it is labelled `sandboxes` (`SANDBOX_BRANCH_ORDINAL`):
    #: the branch a SYSTEM tree holds its instance's sandboxes under. ``""`` on every other
    #: tree, a tree whose fourth child is something else included.
    sandbox_root: str = ""

    def identity(self, *, channel: bool = False) -> Entry | None:
        """The node that names this sandbox: its title is the label, its glyph the glyph it
        wears. Asked for the CHANNEL, the channel's node — or the sandbox's, when the sandbox
        names no channel of its own, since a channel published by a sandbox is that sandbox
        until it is told otherwise. ``None`` on a tree that names neither."""
        node = (self.channel_node if channel else "") or self.sandbox_node
        return self.entries.get(node) if node else None

    def is_identity(self, node: str) -> bool:
        return bool(as_text(node)) and as_text(node) in (self.sandbox_node, self.channel_node)

    @property
    def canonical(self) -> bool:
        """Whether this tree carries the 2026-09-08 base structure (a `local_domain` root
        with `meta` beneath it) — which, since the live trees migrated, is whether it has
        a log at all. The WRITERS ask, and refuse a second root on a canonical tree."""
        return bool(self.root)

    @property
    def glyph_root(self) -> str:
        """The glyph branch — the same node ``icon_root`` names, under the operator's
        word for it. The field keeps its old name because thirty readers use it."""
        return self.icon_root

    def glyphs(self) -> dict[str, Entry]:
        return self.icons()

    def glyph_slot(self, title: str) -> str:
        """The slot of the glyph titled ``title`` (case-insensitive), or ``""``."""
        wanted = title_key(title)
        for slot, entry in self.icons().items():
            if title_key(entry.label) == wanted:
                return slot
        return ""

    def child_labelled(self, parent: str, label: str) -> str:
        """The child of ``parent`` labelled ``label`` (case-insensitive), or ``""``."""
        wanted = title_key(label)
        return next((node for node, entry in self.children_of(parent).items()
                     if title_key(entry.label) == wanted), "")

    def default_glyph(self) -> str:
        """The slot every ordinary node wears until somebody chooses: `circle`, or the
        first glyph the branch holds when there is no circle, or ``""`` when the sandbox
        holds no glyph at all — in which case there is nothing to default TO, and the
        writers keep the pre-migration `4-2` shape rather than write a dangling
        reference into every node at once."""
        return self.glyph_slot(DEFAULT_GLYPH) or next(iter(self.icons()), "")

    def sources(self) -> dict[str, Entry]:
        """``{source slot: its entry}`` — every pin this sandbox keeps, in address order."""
        if not self.source_root:
            return {}
        return {
            node: entry
            for node, entry in sorted(self.entries.items(), key=lambda kv: node_order(kv[0]))
            if parent_of(node) == self.source_root
        }

    def is_source_node(self, node: str) -> bool:
        return bool(self.source_root) and parent_of(as_text(node)) == self.source_root

    def artifact_kinds(self) -> dict[str, Entry]:
        """``{kind node: entry}`` — the children of the artifact branch whose labels are
        the four kinds. Empty on a tree with no artifact branch."""
        if not self.artifact_root:
            return {}
        return {
            node: entry
            for node, entry in sorted(self.entries.items(), key=lambda kv: node_order(kv[0]))
            if parent_of(node) == self.artifact_root
            and entry.label.strip().lower() in ARTIFACT_KINDS
        }

    def class_kinds(self) -> dict[str, Entry]:
        """``{kind node: entry}`` for `archetypes` / `datum_types` / `events`."""
        if not self.class_root:
            return {}
        return {
            node: entry
            for node, entry in sorted(self.entries.items(), key=lambda kv: node_order(kv[0]))
            if parent_of(node) == self.class_root
            and entry.label.strip().lower() in CLASS_KINDS
        }

    @property
    def slot_root(self) -> str:
        """Where document slots hang. The document branch, or the meta root before it."""
        return self.document_root or self.meta_root

    @property
    def subdivided(self) -> bool:
        """Whether this tree carries the icon/document split."""
        return bool(self.icon_root and self.document_root)

    # -- what a node says -----------------------------------------------------
    def slot_of(self, node: str) -> str:
        entry = self.entries.get(as_text(node))
        return entry.slot if entry else ""

    def denotation_of(self, node: str) -> str:
        """The ONE thing ``node`` denotes — a document slot, a filed artifact or a source pin
        — or ``""``. `slot_of` answers the document reading only; a rewrite of the node's
        definition row that carried `slot_of` alone erased a file or a pin the node held."""
        entry = self.entries.get(as_text(node))
        return (entry.slot or entry.artifact or entry.source) if entry else ""

    def label_of(self, node: str) -> str:
        entry = self.entries.get(as_text(node))
        return entry.label if entry else ""

    # -- what a document says -------------------------------------------------
    def slots(self) -> dict[str, Entry]:
        """``{slot: its own entry}`` — every document slot, in address order.

        A slot IS a node: a child of the meta root whose label is the document's title. So
        "list the documents" and "list the children of that branch" are one question, which
        is why the retired documents gallery could be folded into the tree.
        """
        root = self.slot_root
        if not root:
            return {}
        return {
            node: entry
            for node, entry in sorted(self.entries.items(), key=lambda kv: node_order(kv[0]))
            if parent_of(node) == root
        }

    def node_of_slot(self, slot: str) -> str:
        """Which node denotes ``slot``, or ``""`` when nothing does (it is unassigned)."""
        target = as_text(slot)
        for node, entry in self.entries.items():
            if entry.slot == target:
                return node
        return ""

    def unassigned(self) -> list[str]:
        """Slots no node points at. Visible on the tree by construction — they hang off the
        meta root — which is the whole reason a separate gallery stopped being needed.

        The RESERVED pair is excluded. The anchor and the log are permanently unattached by
        design, so counting them as unassigned would show every sandbox two documents
        "waiting for a home" forever — a number that never goes down teaches nobody
        anything.
        """
        pointed = {entry.slot for entry in self.entries.values() if entry.slot}
        reserved = self.reserved_slots()
        return [slot for slot in self.slots()
                if slot not in pointed and slot not in reserved]

    def artifacts(self) -> dict[str, Entry]:
        """``{node: its entry}`` for every child of the ARTIFACT branch, in address order.

        The artifact-branch twin of :meth:`slots`, and the same sentence holds: an artifact
        slot IS a node, so "list the artifacts" and "list the children of that branch" are
        one question. ``{}`` on a tree that has not minted the branch, which is honest —
        it denotes no artifacts — rather than falling back to the document branch and
        reporting documents as if they were files.
        """
        root = self.artifact_root
        if not root:
            return {}
        # The branch's children are the four KINDS and the artifacts hang beneath them;
        # a child of the branch that is not a kind (none, on a seeded tree) still reads
        # as an artifact rather than vanishing.
        kinds = set(self.artifact_kinds())
        return {
            node: entry
            for node, entry in sorted(self.entries.items(), key=lambda kv: node_order(kv[0]))
            if (parent_of(node) == root and node not in kinds)
            or parent_of(node) in kinds
        }

    def node_of_artifact(self, artifact: str) -> str:
        """Which node denotes ``artifact``, or ``""`` when nothing does."""
        target = as_text(artifact)
        for node, entry in self.entries.items():
            if entry.artifact == target:
                return node
        return ""

    def children_of(self, node: str) -> dict[str, Entry]:
        """``{node: entry}`` for the direct children of ``node``, in address order.

        The tree walk every grouping surface needs, written once here rather than in each
        of them. A caller that re-derived it from `entries` would have to know `node_order` and
        `parent_of`, which is how two surfaces come to disagree about what a tree is.
        """
        parent = as_text(node)
        if not parent:
            return {}
        return {
            child: entry
            for child, entry in sorted(self.entries.items(), key=lambda kv: node_order(kv[0]))
            if parent_of(child) == parent
        }

    def attachable(self) -> dict[str, Entry]:
        """The slots a node may be pointed AT — every slot but the reserved pair.

        A node denoting the anchor would be a node claiming to say what the sandbox's
        ground truth is, and a node denoting the log would be a node inside the thing that
        records it. Neither is a sentence the tree can mean.
        """
        reserved = self.reserved_slots()
        return {slot: entry for slot, entry in self.slots().items()
                if slot not in reserved}

    def next_slot(self) -> str:
        """The next contiguous child of the meta root.

        Contiguous, and the SAMRAS validator means it literally: "child ordinals must be
        contiguous". That is why the RESERVED PAIR is two real rows rather than a rule
        somebody remembers — a log that merely promised to keep ``1-1`` and ``1-2`` free
        and started its documents at ``1-3`` would not compile at all.
        """
        return self._next_child(self.slot_root)

    def next_icon_slot(self) -> str:
        """The next contiguous child of the ICON branch, or ``""`` before one exists.

        A tree that has not subdivided cannot take an icon: there is nowhere for it to hang
        that a reader could tell apart from a document, and inventing the branch here would
        make "which root is reserved" a side effect of pressing a button.
        """
        return self._next_child(self.icon_root)

    def _next_child(self, root: str) -> str:
        if not root:
            return ""
        highest = 0
        for node in self.entries:
            if parent_of(node) == root:
                tail = node.rsplit("-", 1)[-1]
                if tail.isdigit():
                    highest = max(highest, int(tail))
        return f"{root}-{highest + 1}"

    def icons(self) -> dict[str, Entry]:
        """``{icon slot: its own entry}`` — every glyph this sandbox holds, in order."""
        if not self.icon_root:
            return {}
        return {
            node: entry
            for node, entry in sorted(self.entries.items(), key=lambda kv: node_order(kv[0]))
            if parent_of(node) == self.icon_root
        }

    def icon_of(self, node: str) -> str:
        entry = self.entries.get(as_text(node))
        return entry.icon if entry else ""

    # -- what a node IS -------------------------------------------------------
    def is_slot_node(self, node: str) -> bool:
        """Whether ``node`` is a document slot — a child of the DOCUMENT branch.

        Asked here rather than spelled ``parent_of(node) == log.meta_root`` at each
        reader, which is what nine of them did. On a subdivided tree that comparison is
        false for every slot, and the readers went quiet rather than wrong: the tree still
        drew, the slots simply stopped being slots and their Open links vanished.
        """
        root = self.slot_root
        return bool(root) and parent_of(as_text(node)) == root

    def is_icon_node(self, node: str) -> bool:
        """Whether ``node`` is a glyph — a child of the ICON branch."""
        return bool(self.icon_root) and parent_of(as_text(node)) == self.icon_root

    def is_document_node(self, node: str) -> bool:
        """Whether ``node`` IS a document — on either branch.

        A glyph is a datum document exactly as a text note is; it is filed on the icon
        branch rather than the document branch because that is what tells an icon
        reference from a pointer. Every rule that follows from "this node IS a document"
        — it takes no children, it is not offered as a parent, its title is the
        document's, it opens — is the same rule for both, and asking two questions where
        one fact exists is how the second one goes stale.
        """
        return (self.is_slot_node(node) or self.is_icon_node(node)
                or self.is_source_node(node) or as_text(node) in self.artifacts())

    def branch_roots(self) -> frozenset[str]:
        """The root, the meta root, every branch and every fixed KIND: the nodes that are
        STRUCTURE, not subject.

        None of them may be moved, deleted, or given a document. They are where every
        document in the sandbox is filed, and filing them under a topic would put them all
        inside one. The `objects` branch is structural; its CHILDREN are the operator's.

        The IDENTITY nodes are here too: a sandbox's name moved under a topic, or deleted,
        is a sandbox no surface can name. They are the one structural node a person
        DRESSES — renamed to retitle the sandbox, given a glyph to change its face — which
        is why the node card asks `is_identity` before refusing a glyph to structure.
        """
        fixed = (self.root, self.meta_root, self.icon_root, self.document_root,
                 self.source_root, self.artifact_root, self.class_root, self.object_root,
                 self.sandbox_node, self.channel_node, self.sandbox_root)
        return frozenset(node for node in fixed if node) | frozenset(
            self.artifact_kinds()) | frozenset(self.class_kinds())

    def named_structure(self) -> frozenset[str]:
        """The nodes the structure is FOUND at by what they are called: the root, meta,
        each branch, each fixed kind, a system tree's sandboxes branch.

        A reader finds every one of them by its label (:func:`read_log`). Renamed, the
        tree has no such branch; and a tree whose root is not called ``local_domain`` has
        no structure at all, so every rule that protects one stops applying to it. They
        are not renamed. The identity nodes are found by their place, and are the ones a
        person retitles."""
        return self.branch_roots() - {self.sandbox_node, self.channel_node}

    def keeps_its_name(self, node: str) -> bool:
        """Whether no verb of the tree retitles ``node``: a part of the named structure, a
        node the instance minted, or a reserved slot (the anchor, the log).

        The rule the card reads to draw a name that cannot be typed over. ``rename_node``
        refuses the same three, each with its own sentence
        (``micyte.engine.local_domain.write.retitled_tree``); a test holds the two together
        for every node of a tree."""
        token = as_text(node)
        if self.is_minted(token) or token in self.named_structure():
            return True
        return ((self.is_document_node(token) or self.is_identity(token))
                and self.is_reserved(token))

    def takes_no_group_above(self, node: str) -> bool:
        """Whether no group is inserted above ``node``: the root, a part of the structure,
        a node the instance minted, or an entry of a listing (a glyph, a document, a pin,
        a file, a kind of class or of file), which is a list and not a tree.

        The rule the card reads to offer **Above**. ``insert_node`` refuses the same nodes,
        each with its own sentence (``micyte.engine.local_domain.write.insert_node``); a
        test holds the two together for every node of a tree."""
        token = as_text(node)
        parent = token.rpartition("-")[0]
        if not parent or self.is_structural(token):
            return True
        listings = {self.glyph_root, self.document_root, self.source_root, self.artifact_root,
                    self.class_root, *self.artifact_kinds(), *self.class_kinds()} - {""}
        return parent in listings

    def is_minted(self, node: str) -> bool:
        """Whether ``node`` is the sandboxes branch of a system tree, or beneath it.

        There the INSTANCE mints, by rules no other part of a tree keeps: an ordinal is
        allocated, never reused, and a node that is no longer used is retired and stays
        (``docs/standards/mpi/system-tree.md`` §4). An address there is one that other
        parties hold, so no verb of the tree inserts above such a node, moves it, deletes
        it, renames it, dresses it, or hangs anything on it."""
        token = as_text(node)
        return bool(self.sandbox_root) and (
            token == self.sandbox_root or token.startswith(f"{self.sandbox_root}-"))

    def is_structural(self, node: str) -> bool:
        return as_text(node) in self.branch_roots() or self.is_minted(node)

    def takes_no_child(self, node: str) -> str:
        """``""`` when a child may be DEFINED under ``node``, else why not, naming where
        such a child goes instead.

        A child is read by where it hangs. Under the root it would be a branch beside the
        structure, and the fourth of them sits where a system tree keeps its sandboxes;
        under meta it would be read as one of the six things a sandbox keeps about itself
        (the sixth is its channel's name); in a listing of meta it would be read as a
        glyph, a document, a pin or a file that nothing drew, wrote, pinned or filed; and
        beneath the sandboxes branch it would be a sandbox no store holds. So the verbs
        that define a child, and the card that offers one, ask here. ``classes`` and
        ``objects`` take children, as does any branch a tree's owner made for itself. A
        tree with no canonical root is not judged: it has no structure to protect."""
        token = as_text(node)
        if not self.root or not token:
            return ""

        def within(branch: str) -> bool:
            return bool(branch) and (token == branch or token.startswith(f"{branch}-"))

        own = self.object_root or "its objects branch"
        if token == self.root:
            return (f"{token} is the root of this tree and holds its structure; a branch of "
                    f"your own is a child of {OBJECT_BRANCH_LABEL} ({own})")
        if self.is_minted(token):
            return (f"{token} is on this instance's {SANDBOX_BRANCH_LABEL} branch "
                    f"({self.sandbox_root}), where the instance mints a node for a sandbox, "
                    "a source or a version and nothing else is defined")
        if token in (self.sandbox_node, self.channel_node):
            return (f"{token} names the sandbox itself and holds nothing beneath it; a node "
                    f"of your own is a child of {OBJECT_BRANCH_LABEL} ({own})")
        for branch, filled in ((self.icon_root, "a glyph is brought from the library"),
                               (self.document_root, "a document is created or attached"),
                               (self.source_root, "a source is pinned"),
                               (self.artifact_root, "a file is filed")):
            if within(branch):
                return (f"{token} is on the {self.label_of(branch)} listing ({branch}), which "
                        f"is filled by its own verb ({filled}); a child defined here would "
                        "be read as an entry nothing made")
        if within(self.meta_root):
            return (f"{token} is {META_LABEL}, which keeps what the sandbox says about itself "
                    "at fixed places; a child here would be read as one of them. A node of "
                    f"your own is a child of {OBJECT_BRANCH_LABEL} ({own})")
        return ""

    # -- the reserved pair ----------------------------------------------------
    def reserved_slots(self) -> dict[str, int]:
        """``{slot address: ordinal}`` for the two reserved slots this log would use.

        Computed from the meta root rather than hardcoded, for the reason the meta root is
        found by label at all: ``insert_node`` can re-key the branch, and a reserved slot
        that stopped being reserved when its parent moved is worse than no reservation.
        """
        root = self.slot_root
        if not root:
            return {}
        return {
            f"{root}-{ordinal}": ordinal
            for ordinal in (ANCHOR_SLOT_ORDINAL, LOG_SLOT_ORDINAL)
        }

    def is_reserved(self, slot: str) -> bool:
        """Whether ``slot`` IS the reserved anchor or log slot — address AND title.

        The address alone is not enough, and the migration rehearsal is what proved it:
        BPW's ``oveure`` already had a ``1-1``, titled "Driveway cleaning", from the day
        the log was minted with no reservation. An address-only check read that branch as
        "already reserved" and would have left a customer's driveway note occupying the
        anchor's id.

        The title is a safe second half BECAUSE a reserved slot cannot be retitled — the
        one thing that could make this drift is the one thing the verbs refuse.
        """
        token = as_text(slot)
        ordinal = self.reserved_slots().get(token)
        if ordinal is None:
            return False
        entry = self.entries.get(token)
        return entry is not None and entry.label in (
            RESERVED_SLOT_TITLES[ordinal], LEGACY_RESERVED_SLOT_TITLES[ordinal])

    def reserved_pair_present(self) -> bool:
        """Whether both reserved slots are actual ROWS, carrying their reserved titles.

        Not a formality. A slot is a node, node ordinals must be contiguous from 1, and the
        magnitude is recompiled from the node set — so a branch that has not been seeded
        with the pair cannot have a document at ``1-3`` at all. A tree missing it is an
        unmigrated tree, and every verb that would mint a slot says so rather than filling
        the gap as a side effect.
        """
        return bool(self.slot_root) and all(
            self.is_reserved(slot) for slot in self.reserved_slots())

    def document_name_of_slot(self, slot: str, *, anchor_name: str = "") -> str:
        """The datum document a slot NAMES — the reserved filename, or the slot itself.

        ``anchor_name`` is passed in rather than assumed because a sandbox's anchor is
        called ``anchor`` or ``anthology`` depending on when it was made, and both are
        reserved. An empty one means the caller does not know, so the anchor slot resolves
        to nothing rather than to a guess.
        """
        token = as_text(slot)
        ordinal = self.reserved_slots().get(token)
        if ordinal == ANCHOR_SLOT_ORDINAL:
            return as_text(anchor_name)
        if ordinal == LOG_SLOT_ORDINAL:
            from micyte.core.instance_baseline import LCL_DOCUMENT

            return LCL_DOCUMENT
        return token


def node_order(node: str) -> tuple[int, ...]:
    """The sort key of a tree address: ``1-2-10`` after ``1-2-9``. Every surface that lists
    nodes in the tree's own order sorts by this, so no two of them disagree about it."""
    return tuple(int(part) for part in as_text(node).split("-") if part.isdigit())


def title_key(title: object) -> str:
    """How two labels are compared, a glyph's title above all: ``"Gear"`` and ``" gear"``
    are one glyph. Every comparison of a title a person typed goes through this."""
    return as_text(title).strip().lower()


def sandbox_glyph(sandbox: object, drawable: Any) -> str:
    """The face ``sandbox``'s own node is born in, of the glyph titles ``drawable`` names: its
    own mark (`SANDBOX_GLYPHS`), else the sandbox mark, else the default."""
    can_draw = {title_key(title) for title in drawable}
    for title in (SANDBOX_GLYPHS.get(as_text(sandbox).strip(), ""), SANDBOX_GLYPH):
        if title and title_key(title) in can_draw:
            return title
    return DEFAULT_GLYPH


def lens(label: object) -> str:
    """How a label READS: ``lawn_care`` -> ``Lawn Care``, ``HVAC`` -> ``HVAC``.

    The operator (2026-11-24): "the hover should show a lens of the nominal human-readable
    snake text by simply showing the same text but eliminating underscores for spaces and
    capitalizing each word. This way the code can be more simple and rely on the convention
    of datums." So a label is written once, in snake case, and every surface derives the
    words from it; no display title is stored beside it to drift. Only each word's FIRST
    letter is raised, so a label written in capitals keeps them. It is the ``label`` lens
    (``micyte/state_machine/lens/lenses.json``); the browser runs the same declaration
    (``MyCiteLens`` in ``v2_portal_lens.js``), held to the same answers.
    """
    return words(text(label))


def trailing_refs(head: Any) -> tuple[str, ...]:
    """Every node reference a definition head carries AFTER its node and title.

    The third tuple and, since 2026-08-20, the fourth. Read positionally and stopped at
    the first pair that is not a node reference, because a head may carry further pairs a
    later field adds and "the last node reference" would silently adopt one of them.
    """
    if not isinstance(head, list):
        return ()
    out: list[str] = []
    index = 5
    while index + 1 < len(head):
        if not is_node_ref_marker(head[index]) or not is_node_addr_reference(head[index + 1]):
            break
        out.append(as_text(head[index + 1]))
        index += 2
    return tuple(out)


def pointer_of(head: Any) -> str:
    """The FIRST trailing reference, unclassified.

    Kept for readers that predate the icon branch and only ever see a document pointer. On
    a subdivided tree this is the ICON, so a caller that means "the document" must ask the
    log — which is why :func:`read_log` classifies rather than leaving this to guess.
    """
    refs = trailing_refs(head)
    return refs[0] if refs else ""


def read_log(document: Any | None) -> LocalDomainLog:
    """Read one local domain document into a :class:`LocalDomainLog`.

    ``None`` and a document with no definition rows both give an empty log with no meta
    root, so every caller has one shape to handle.
    """
    entries: dict[str, Entry] = {}
    refs: dict[str, tuple[str, ...]] = {}
    heads: dict[str, list[Any]] = {}
    for row in getattr(document, "rows", ()) or ():
        head = _head(getattr(row, "raw", None))
        if head is None or not _is_definition_head(head):
            continue
        node = as_text(head[2])
        if not node or node in entries:
            # First row wins, which is what `NameIndex` already does. A second definition
            # row for one node is a defect this module reports by ignoring rather than by
            # letting the last writer decide what a node is called.
            continue
        heads[node] = head
        raw = getattr(row, "raw", None)
        label = ""
        if isinstance(raw, list) and len(raw) > 1 and isinstance(raw[1], list) and raw[1]:
            label = as_text(raw[1][0])
        if not label and len(head) >= 5:
            label = decode_label(head[4])
        entries[node] = Entry(
            node=node, label=label, slot="", address=as_text(
                getattr(row, "datum_address", "")),
        )
        refs[node] = trailing_refs(head)

    ordered = sorted(entries.items(), key=lambda kv: node_order(kv[0]))

    def child_labelled(parent: str, label: str) -> str:
        wanted = label.lower()
        for node, entry in ordered:
            if parent_of(node) == parent and entry.label.strip().lower() == wanted:
                return node
        return ""

    # ONE SHAPE, one reader (since the 25 live trees migrated, 2026-09-08). The root is
    # the top-level node labelled `local_domain` and the meta is its child labelled
    # `meta`; every branch beneath is found by label. A tree with no such root is a
    # sandbox that has not adopted the log — meta ``""``, every method answering emptily
    # — which is the honest shape and the one every reader already handles.
    #
    # The 2026-08-20 shape (a top-level `documents` that WAS the meta) is read by exactly
    # one thing now: `migrate_local_domain_base._read_legacy_log`, which is the one
    # program that needs the old shape in order to leave it.
    root = ""
    for node, entry in ordered:
        if not parent_of(node) and entry.label.strip().lower() == ROOT_LABEL:
            root = node
            break
    meta = child_labelled(root, META_LABEL) if root else ""
    class_root = child_labelled(root, CLASS_BRANCH_LABEL) if root else ""
    object_root = child_labelled(root, OBJECT_BRANCH_LABEL) if root else ""

    # The branches, by LABEL, exactly as the meta root itself was found. `glyphs` is the
    # operator's word and `icons` is what every live tree carries; they are one branch.
    icon_root = (child_labelled(meta, GLYPH_BRANCH_LABEL)
                 or child_labelled(meta, ICON_BRANCH_LABEL)) if meta else ""
    document_root = child_labelled(meta, DOCUMENT_BRANCH_LABEL) if meta else ""
    source_root = child_labelled(meta, SOURCE_BRANCH_LABEL) if meta else ""
    artifact_root = child_labelled(meta, ARTIFACT_BRANCH_LABEL) if meta else ""
    artifact_kinds = {
        node for node, entry in ordered
        if artifact_root and parent_of(node) == artifact_root
        and entry.label.strip().lower() in ARTIFACT_KINDS
    }

    # Classify each trailing reference by the branch it sits under. On an unsubdivided
    # tree there is one branch and every reference is a document slot, which is what these
    # rows have always meant.
    for node, found in refs.items():
        icon = slot = artifact = source = ""
        for ref in found:
            parent = parent_of(ref)
            if icon_root and parent == icon_root:
                icon = icon or ref
            elif document_root and parent == document_root:
                slot = slot or ref
            elif artifact_root and (parent == artifact_root or parent in artifact_kinds):
                artifact = artifact or ref
            elif source_root and parent == source_root:
                source = source or ref
            elif not icon_root and not document_root:
                # The UNSUBDIVIDED tree, where there is one branch and every reference has
                # always meant a document slot. `artifact_root` is deliberately absent from
                # this condition: a tree with no branches at all cannot have minted an
                # artifact branch, so reaching here with one would be a contradiction, and
                # widening the fallback would file artifacts as documents on exactly the
                # trees least able to tell the difference.
                slot = slot or ref
        if icon or slot or artifact or source:
            entries[node] = replace(
                entries[node], icon=icon, slot=slot, artifact=artifact, source=source)

    # A SOURCE row's fourth tuple is its content hash — a literal, not a node reference,
    # so `trailing_refs` stopped before it. Read it off the head by position: the pair
    # after the last node reference.
    for node, entry in list(entries.items()):
        if not (source_root and parent_of(node) == source_root):
            continue
        head = heads.get(node) or []
        refs_seen = len(refs.get(node, ()))
        index = 5 + 2 * refs_seen
        if index + 1 < len(head):
            entries[node] = replace(entry, hash=as_text(head[index + 1]))

    def identity_node(ordinal: int) -> str:
        node = f"{meta}-{ordinal}" if meta else ""
        return node if node in entries else ""

    # The sandboxes branch of a system tree: the root's fourth child AND so labelled.
    fourth = f"{root}-{SANDBOX_BRANCH_ORDINAL}" if root else ""
    sandbox_root = fourth if (
        fourth in entries
        and entries[fourth].label.strip().lower() == SANDBOX_BRANCH_LABEL) else ""

    return LocalDomainLog(entries=entries, meta_root=meta,
                          document_root=document_root, icon_root=icon_root,
                          artifact_root=artifact_root, root=root,
                          source_root=source_root, class_root=class_root,
                          object_root=object_root,
                          sandbox_node=identity_node(SANDBOX_IDENTITY_ORDINAL),
                          channel_node=identity_node(CHANNEL_IDENTITY_ORDINAL),
                          sandbox_root=sandbox_root)


def filed_documents(
    log: LocalDomainLog, names: Any, *, anchor_name: str = "",
) -> tuple[dict[str, str], tuple[str, ...]]:
    """``({document name: slot}, unfiled names)`` for one sandbox's documents.

    A document is FILED when a slot names it. Everything else is UNFILED — and unfiled is
    shown, never hidden: a sandbox that holds documents its log does not know about has to
    say so, which is the same rule the sources section follows and the same reason the
    unassigned slot is drawn on the tree.

    Unfiled is the honest state for most of the corpus and will stay that way. Registrar's
    482 documents are NAMED for the msn nodes they profile and the archetype library's 77
    are named for the archetype they blank-instance; in both the name IS the denotation, so
    filing them would trade a meaning for an ordinal. The log records what it knows and
    makes no claim about the rest.
    """
    held = tuple(as_text(name) for name in (names or ()) if as_text(name))
    by_name: dict[str, str] = {}
    for slot in log.slots():
        document = log.document_name_of_slot(slot, anchor_name=anchor_name)
        if document:
            by_name[document] = slot
    filed = {name: by_name[name] for name in held if name in by_name}
    unfiled = tuple(name for name in held if name not in by_name)
    return filed, unfiled


__all__ = [
    "ANCHOR_SLOT_ORDINAL",
    "ARTIFACT_BRANCH_LABEL",
    "ARTIFACT_BRANCH_ORDINAL",
    "ARTIFACT_KINDS",
    "CANONICAL_GLYPHS",
    "CHANNEL_IDENTITY_ORDINAL",
    "CLASS_BRANCH_LABEL",
    "CLASS_BRANCH_ORDINAL",
    "CLASS_KINDS",
    "DEFAULT_GLYPH",
    "DEFINITION_FAMILIES",
    "DEFINITION_PREFIXES",
    "DOCUMENT_BRANCH_LABEL",
    "DOCUMENT_BRANCH_ORDINAL",
    "DOCUMENT_KINDS",
    "DOCUMENT_ROOT_LABEL",
    "FIRST_FREE_SLOT_ORDINAL",
    "FULL_FAMILY",
    "GLYPH_BRANCH_LABEL",
    "GLYPH_BRANCH_ORDINAL",
    "HEADED_DOCUMENT_GLYPHS",
    "HEADED_DOCUMENT_KINDS",
    "HEADED_SUBJECT_KINDS",
    "ICON_BRANCH_LABEL",
    "ICON_BRANCH_ORDINAL",
    "LEGACY_RESERVED_SLOT_TITLES",
    "LOCAL_CITATION_FIELDS",
    "LOG_SLOT_ORDINAL",
    "MEMBER_GLYPHS",
    "MEMBER_KINDS",
    "META_LABEL",
    "META_ORDINAL",
    "NODE_FAMILY",
    "OBJECT_BRANCH_LABEL",
    "OBJECT_BRANCH_ORDINAL",
    "OPTION_SEP",
    "REF_FAMILY",
    "RESERVED_SLOT_TITLES",
    "ROOT_LABEL",
    "SANDBOX_GLYPH",
    "SANDBOX_GLYPHS",
    "SANDBOX_IDENTITY_ORDINAL",
    "SOURCE_BRANCH_LABEL",
    "SOURCE_BRANCH_ORDINAL",
    "STRUCTURAL_GLYPHS",
    "TITLE_CHARS",
    "TREE_WRITTEN_ARCHETYPES",
    "Entry",
    "LocalDomainLog",
    "checked_title",
    "document_kinds",
    "domain_markers",
    "domain_markers_in",
    "filed_documents",
    "follows_the_tree",
    "grouping_refusal",
    "is_definition_address",
    "is_definition_row",
    "is_node_address",
    "lens",
    "node_order",
    "option_slug",
    "parse_slot_title",
    "pointer_of",
    "read_log",
    "sandbox_glyph",
    "slot_title",
    "title_key",
    "trailing_refs",
]
