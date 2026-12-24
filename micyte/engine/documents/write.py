"""The verbs that file documents on a sandbox's tree: create one, point a node at it, keep a
file, pin a source.

Every verb here takes the STORE and the name of one sandbox in it, as the tree's own verbs do
(:mod:`micyte.engine.local_domain.write`). It loads that sandbox's documents, changes rows,
and commits through :mod:`micyte.engine.write_kernel`. None opens a store, and none decides
who is asking: which store this is, whose sandbox it is and whether the caller may write it
are settled before the call. Until 2026-12-09 these lived in a host's runtime and each opened
the store from a path, so they ran only where that host is installed.

The local domain log (:mod:`micyte.core.datum_ops.local_domain`) made a node able to say
*which document it denotes*. These are the verbs that write that, and the one that creates
the document a node points at.

* :func:`create_document` mints a slot, creates the document it names and points a node at
  it. :func:`attach_document` points a node at a slot that exists, :func:`detach_document`
  releases it, and :func:`file_document` gives a document that already exists a slot.
* :func:`file_artifact` and :func:`file_artifacts` keep a FILE as a datum document and mint
  the slot that denotes it.
* :func:`set_node_icon` gives a node a glyph. :func:`name_sandbox`, :func:`bring_glyphs` and
  :func:`grow_vocabulary` name a sandbox, bring drawings from the glyph library and grow a
  whole vocabulary in one write. WHOSE glyph library that is, is the host's to name
  (``glyph_owner``), as it is for the provisioner
  (:mod:`micyte.engine.local_domain.provision`); a store that names none reads the one it
  holds.
* :func:`ground_yes_no_fields`, :func:`ground_color_fields`, :func:`ground_monogram_field`
  and :func:`ground_bio_field` give a sandbox's anchor the babelette a field is typed by.
* :func:`declare_tree_source` pins another sandbox's document as a source, on the tree.
* :func:`save_node_note` writes the text a NODE holds: it mints the node's slot through
  :func:`create_document` where the node has none, and replaces the lines through the note
  writer (:mod:`micyte.engine.local_domain.notes`) where it has.
* :func:`may_file` and :func:`reworn_tree` answer a question and write nothing.

## A document is named by its slot

A slot is an ordinary node under the meta branch, minted contiguously, and its LABEL is the
document's title. The datum document is CALLED that slot — ``lv.<msn>.<sandbox>.1-7.<hash>``
— so nothing about the association lives in a filename any more:

* the tree already lists every document, because a slot is a node on it;
* "which documents are unassigned" is "which slots nothing points at", answerable without
  reading a single document;
* re-keying a node costs no document rename at all, where the name-carried convention had
  to rewrite one per writing (measured at 6-8 s and about 300 MB each on a large store).

## Three kinds, and no fourth

A sandbox creates text, contacts and event logs. Each is an archetype the library
already holds, so a created document is a blank INSTANCE of a real shape rather than a file
whose kind nothing can check. A kind with nothing behind it would be a picker entry that
produces a document no tool can open, which is the decoration this codebase refuses.

The document is created EMPTY — one ``4-1-1`` no-op row, the same blank the package
installer writes — because "seeding one is what put a ``class_record``-shaped row in a job
log": the tool that owns the kind shapes it on its first write.

## A headed kind, and a document created UNDER a group

Some documents are about ONE subject, and say so in their first row: a head naming the node
of the tree that stands for the subject (``local_domain.HEADED_DOCUMENT_KINDS``). Such a
document cannot be blank and cannot be unassigned, so it is created on a node, or UNDER a
group — where the node is minted with it, already denoting it. That second form is how a
branch of objects grows: one act makes the object's node, its document and the link between
them, so there is no moment at which an object exists with nothing behind it.
"""

from __future__ import annotations

import dataclasses
import re
from typing import Any

from micyte.agro.doc_lib import TENANT, LclBuilder, _as_rows, _row
from micyte.core.datum_documents import (
    AuthoritativeDatumDocument,
    AuthoritativeDatumDocumentRow,
)
from micyte.core.datum_ops import archetype_shape as ash
from micyte.core.datum_ops import local_domain as _ld
from micyte.core.datum_ops.datum_resolve import (
    NODE_KIND_TYPE,
    as_text,
    node_kind_index,
)
from micyte.core.datum_ops.node_addrs import parent_of
from micyte.core.document_naming import format_canonical_document_id
from micyte.core.instance_baseline import LCL_DOCUMENT
from micyte.engine.local_domain.write import (
    _defined_node,
    _finalized,
    _reserved_refusal,
    _slug,
    _unique_child_label,
)
from micyte.engine.write_kernel import NO_NUMBERING as _NO_NUMBERING
from micyte.engine.write_kernel import agree_with_anchor as _agree_with_anchor
from micyte.engine.write_kernel import held_by_several as _held_by_several
from micyte.engine.write_kernel import load_live as _load_live
from micyte.engine.write_kernel import numbering_of as _numbering_of
from micyte.engine.write_kernel import owner_msn as _owner_msn
from micyte.engine.write_kernel import owner_of as _owner_of
from micyte.engine.write_kernel import persist as _persist
from micyte.engine.write_kernel import recompiled_anchor as _recompiled_anchor
from micyte.engine.write_kernel import refusal as _err
from micyte.engine.write_kernel import several_hold as _several_hold

#: What a document may BE, and how long a title is — both declared in core beside the log
#: they belong to, never restated here. The surface builds its picker from the same table
#: this writer checks against, so a kind it offers is a kind this accepts.
DOCUMENT_KINDS = _ld.DOCUMENT_KINDS
TITLE_CHARS = _ld.TITLE_CHARS

#: What an answer carries under ``lacks`` when it refuses because the sandbox's tree, or its
#: anchor, lacks part of the base structure every sandbox is seeded with. A verb says WHAT
#: is missing and does not make it: the structure is seeded, never minted as the side effect
#: of filing a document. It cannot say what to RUN, because that is not the same act on any
#: two hosts and a store on a laptop is born with the structure. A host that keeps a way to
#: bring an older tree up to it reads this and says so at its own door.
BASE_STRUCTURE = "base_structure"


def _lacking(sentence: str) -> dict[str, Any]:
    """The refusal for a tree that lacks part of the base structure: what is missing, and
    the mark a host's door adds its own remedy to."""
    return {**_err(sentence), "lacks": BASE_STRUCTURE}


def _words_of(exc: BaseException) -> str:
    """What an exception says, as part of a sentence.

    A ``KeyError`` printed is the REPR of what it was raised with, quotation marks and all,
    so its argument is read instead. The field registry raises one of two: a sentence (a
    field the numbering does not define), or the bare name of a field for its caller to
    refuse by name (``field_registry.markers_for``).
    """
    if not (isinstance(exc, KeyError) and exc.args):
        return str(exc)
    said = as_text(exc.args[0])
    return said if " " in said else f"its numbering keeps no field {said!r}"


#: What a verb says of a sandbox no numbering is known for. The registry's own sentence
#: names the instance the tree was loaded from, who is not always the one asking.


def _numbering_spoken(live: dict[str, Any], *, sandbox: str, msn_id: str) -> str:
    """The numbering the loaded sandbox speaks (the kernel's answer), for a verb about to
    place a field in it. Where none is known the ``KeyError`` says so in the words above."""
    try:
        return _numbering_of(live, sandbox=sandbox, msn_id=msn_id)
    except KeyError:
        raise KeyError(_NO_NUMBERING) from None


#: An artifact's header references the anchor's Boolean parent, which the base structure
#: gives every anchor. One sentence for the two verbs that keep a file.
_NO_BOOLEAN_PARENT = ("this sandbox's anchor declares no Boolean parent, which an artifact's "
                      "header must reference")


def _no_glyph_branch() -> dict[str, Any]:
    """The refusal of a verb that needs somewhere for a glyph to live, on a tree with none."""
    return _lacking(f"this sandbox's local domain has no {_ld.GLYPH_BRANCH_LABEL!r} branch, "
                    "so there is nowhere for a glyph to live")


def _log_of(live: dict[str, Any]) -> tuple[Any, str]:
    """``(log, error)`` — the sandbox's log, or why it has none.

    A sandbox whose tree has no meta branch has not adopted the log, and every verb here
    refuses BY NAME rather than minting the branch as a side effect. Which root is the
    document branch is a decision about the whole tree; making it happen because somebody
    pressed "add a document" is how a reserved address gets chosen by accident.
    """
    log = _ld.read_log(live[LCL_DOCUMENT])
    if not log.meta_root:
        return log, (
            f"this local domain has no {_ld.DOCUMENT_ROOT_LABEL!r} branch — no "
            f"{_ld.ROOT_LABEL!r} root with {_ld.META_LABEL!r} beneath it — so there is "
            "nowhere to file a document. The base structure is seeded, never minted as a "
            "side effect.")
    if not log.reserved_pair_present():
        # An UNMIGRATED branch. Filling the gap here would be minting two reserved
        # addresses as a side effect of somebody pressing "add a document", which is
        # exactly how a reserved address gets chosen by accident.
        missing = [slot for slot in log.reserved_slots() if slot not in log.entries]
        return log, (
            f"the {_ld.DOCUMENT_ROOT_LABEL} branch is missing its reserved slots "
            f"({', '.join(missing)}) — the anchor and the local domain log. A slot cannot "
            "be minted over a gap, because child ordinals must be contiguous.")
    return log, ""


def _trailing(row: Any, *, icon: str, slot: str, marker: str) -> Any:
    """``row`` with its trailing references replaced by exactly ``icon`` then ``slot``.

    The row keeps its node, its label and its title bits; what changes is the arity, and
    the arity IS the address. Callers supply the new address, because only they know which
    iterations are free.

    ICON FIRST. The two cells carry the same marker, so only position distinguishes them
    on a tree that has not subdivided yet — and both ends of that convention (here and
    ``LclBuilder._add_row``) have to agree or a node's icon becomes its document.
    """
    from micyte.core.datum_ops.refs import is_node_addr_reference, is_node_ref_marker

    old = list(row.raw[0])
    head = old[:5]
    for magnitude in (icon, slot):
        if magnitude:
            head += [marker, magnitude]
    # Every pair after the title that is NOT a trailing node reference is kept, AFTER
    # the references — a record container's VIEW marker, a source's pin. `[:5]` alone
    # dropped them the moment a node took a document (until 2026-09-29), and putting
    # them before the references hides the references from `trailing_refs`, which stops
    # at the first pair that is not one.
    index = 5
    while index + 1 < len(old):
        if not (is_node_ref_marker(old[index]) and is_node_addr_reference(old[index + 1])):
            head += [old[index], old[index + 1]]
        index += 2
    return dataclasses.replace(row, raw=[head, *list(row.raw[1:])])


def _rewritten(lcl: Any, node: str, *, slot: str, builder: LclBuilder,
               icon: str = "") -> list[Any]:
    """Every row of ``lcl``, with ``node``'s ONE definition row moved between families.

    Exactly one row per node is the invariant the whole design rests on — every reader
    matches definition rows by shape, and a second row for one node would make its label
    order-dependent (``LclBuilder.ensure`` records what that costs). So this REPLACES
    rather than appends, and the old address is not reused.
    """
    # THE FLOOR (2026-09-08): a row rewritten without a glyph wears the sandbox's
    # default, so attaching a document can never produce a `4-3` that denotes and does
    # not wear. `""` only on a tree with no glyph branch, which keeps its old shape.
    icon = icon or builder.default_glyph
    out: list[Any] = []
    for row in _as_rows(lcl):
        if _defined_node(row) != node:
            out.append(row)
            continue
        moved = _trailing(row, icon=icon, slot=slot, marker=builder.type_marker)
        # The family is the moved head's ARITY — its pairs, extras included — not a
        # count of what was carried in; the address is the arity (I7).
        address = builder.next_address(f"4-{(len(moved.raw[0]) - 1) // 2}")
        out.append(_row(address, [[address, *list(moved.raw[0])[1:]], *list(moved.raw[1:])]))
    return out


def reworn_tree(lcl: Any, node: str, glyph: str) -> Any | None:
    """The tree ``lcl`` with ``node`` wearing the glyph it holds titled ``glyph`` — PLANNED and
    not written, for a door that commits it beside another document (the trade profile's
    save) — or ``None`` when the node wears it already or the tree holds no such glyph."""
    log = _ld.read_log(lcl)
    slot = log.glyph_slot(glyph)
    if not slot or node not in log.entries or log.icon_of(node) == slot:
        return None
    builder = LclBuilder(_as_rows(lcl))
    rows = [*_rewritten(lcl, node, slot=log.denotation_of(node), builder=builder, icon=slot),
            *builder.overlay.values()]
    reworn, _hash = _finalized(lcl, rows)
    return reworn


def _blank(archetype: str, *, sandbox: str, msn_id: str, name: str,
           head: AuthoritativeDatumDocumentRow | None = None) -> AuthoritativeDatumDocument:
    """A new document declaring ``archetype``: one no-op row, then its ``head`` if it has one."""
    from micyte.core.mss.datum_identity import compute_mss_hash

    rows = (AuthoritativeDatumDocumentRow(datum_address="4-1-1", raw=[["4-1-1"]]),
            *((head,) if head is not None else ()))

    def build(version: str) -> AuthoritativeDatumDocument:
        return AuthoritativeDatumDocument(
            document_id=format_canonical_document_id(
                prefix="lv", msn_id=msn_id, sandbox=sandbox, name=name,
                version_hash=version),
            source_kind="sandbox_source", document_name=f"{name}.json",
            relative_path=f"{sandbox}/{name}.json", canonical_name=name,
            tool_id=sandbox, is_anchor=False, rows=rows,
            document_metadata={"archetype": archetype},
        )

    draft = build("0" * 64)
    return build(compute_mss_hash(draft)["version_hash"].removeprefix("sha256:"))


def _library(store: Any, *, tenant_id: str):
    """The registry of the archetype library ``store`` holds; empty where it holds none."""
    from micyte.core import archetypes as arc

    library = store.read_documents_by_sandbox(tenant_id=tenant_id, sandbox=arc.ARCHETYPE_SANDBOX)
    return arc.registry_for(library)


def _covered(registry: Any, row: AuthoritativeDatumDocumentRow, *, namespace: str,
             wanted: str) -> str:
    """``""`` when the archetype ``wanted`` covers ``row`` as ``namespace`` spells it, else
    why it does not."""
    archetype = registry.get(wanted)
    if archetype is None:
        return f"this store has no {wanted!r} archetype; mint the library first"
    shape = ash.row_shape_in(row.raw, numbering=namespace)
    if not archetype.covers(shape):
        return f"row {row.datum_address} folds to {shape}, which {wanted} does not cover"
    return ""


def _head_row(store: Any, archetype: str, *, sandbox: str, msn_id: str, title: str,
              node: str, anchor: Any = None, subject: str = "", subject_named: bool = False,
              names: tuple[str, ...] = (),
              ) -> tuple[AuthoritativeDatumDocumentRow | None, str]:
    """``(row, error)`` — a headed document's first row, in its archetype's own field order:
    the subject it names (``msn_id``) where the archetype declares one, the node it is about,
    its title, then a NO for each yes/no field its archetype requires.

    A new document knows its title, its node and — for an archetype whose head names its
    SUBJECT, a registrar entry (2026-11-28) — that entry, and nothing else. So a required
    field it could carry is one with a value that means "not said yet": a yes/no, written no
    (`connected`, a business's `sole_proprietor`). A required field of any other kind is
    refused by name, a required subject that was not given among them. A head whose subject
    the registrar names (``subject_named``) carries no title of its own unless its archetype
    requires one: the entry names it (AgNet's rule); the title is still the row's label and
    the slot's.
    Checked against the archetype it claims before anything is written. A head the library
    would not cover is a document every reader files under "unmatched", and it is refused
    here rather than discovered there.
    """
    from micyte.core.datum_ops import field_registry as _fr
    from micyte.core.datum_ops.boolean_field import OFF, boolean_fields
    from micyte.core.datum_ops.labels import encode_label_bits
    from micyte.core.datum_ops.row_address import next_row_address

    registry = _library(store, tenant_id=TENANT)
    shape = registry.get(archetype) if registry is not None else None
    declared = tuple(shape.declared_fields) if shape is not None else ("title", "lcl_id")
    required = set(shape.required_fields) if shape is not None else {"title", "lcl_id"}
    subject = as_text(subject)
    if "msn_id" in required and not subject:
        return None, (f"a {archetype} names the registrar entry it is about; pick the entry "
                      "(or enter it in the registrar) first")
    if subject and "msn_id" not in declared:
        return None, f"a {archetype} names no subject, so none can be given"
    try:
        namespace = _fr.namespace_for_sandbox(sandbox, msn_id=msn_id)
    except KeyError:
        return None, f"{sandbox} cannot spell a {archetype} head: {_NO_NUMBERING}"
    try:
        markers = _fr.markers_in(namespace, ("title", "lcl_id"), reserved=False)
        yes_no = set(boolean_fields(anchor, namespace=namespace)) if anchor is not None else set()
        head: list[Any] = [""]
        for field in declared:
            if field == "msn_id":
                if subject:
                    head += [_fr.markers_in(namespace, ("msn_id",), reserved=False)["msn_id"],
                             subject]
            elif field == "lcl_id":
                head += [markers["lcl_id"], node]
            elif field == "title":
                if "title" in required or not (subject and subject_named):
                    head += [markers["title"], encode_label_bits(title)]
            elif field == "ruiqi_id" and names:
                # A person's name parts, first then last, each its label bits: the
                # registrar's convention for a natural person's name (2026-11-29).
                marker = _fr.markers_in(namespace, ("ruiqi_id",))["ruiqi_id"]
                head += [cell for part in names for cell in (marker, encode_label_bits(part))]
            elif field in required:
                if field not in yes_no:
                    return None, (f"a {archetype} requires {field!r}, which a new document "
                                  f"cannot know and {sandbox}'s anchor does not type as yes/no")
                head += [_fr.markers_in(namespace, (field,))[field], OFF]
    except (KeyError, ValueError) as exc:
        return None, f"{sandbox} cannot spell a {archetype} head: {_words_of(exc)}"
    head[0] = next_row_address(["4-1-1"], head=head)
    row = AuthoritativeDatumDocumentRow(datum_address=head[0], raw=[head, [title]])
    problem = _covered(registry, row, namespace=namespace, wanted=archetype)
    return (None, problem) if problem else (row, "")


def _may_group(live: dict[str, Any], log: Any, node: str, *, kind: str = "",
               holds: str = "") -> str:
    """``""`` when a document may be created UNDER ``node``, else why it may not.

    The node must be a TYPE, which only its definition row says; the rest of the rule is
    the log's (:func:`local_domain.grouping_refusal`), read by the surface too. ``kind`` is
    the archetype being created and ``holds`` that of the document ``node`` holds.
    """
    node_kind = node_kind_index(live[LCL_DOCUMENT]).get(node)
    if node_kind is None:
        return f"{node} is not a defined lcl node"
    if node_kind != NODE_KIND_TYPE:
        return f"{node} is marked {node_kind!r}; only a type node groups others"
    return _ld.grouping_refusal(log, node, kind=kind, holds=holds)


def _declared_archetype(store: Any, *, sandbox: str, msn_id: str, slot: str) -> str:
    """The archetype the document named ``slot`` declares, or ``""``."""
    document_id = store.document_id_for(tenant_id=TENANT, msn_id=msn_id, sandbox=sandbox,
                                        name=slot) if slot else ""
    document = (store.read_authoritative_document(tenant_id=TENANT, document_id=document_id)
                if document_id else None)
    return as_text((getattr(document, "document_metadata", None) or {}).get("archetype"))


def _may_denote(live: dict[str, Any], log: Any, node: str) -> str:
    """``""`` when ``node`` may take a document, else why it may not.

    The leaf rule, asked before the write and not only in the surface: a node either GROUPS
    or SAYS. A node with children that also denoted a document would be both, and every
    reader that walks the tree would have to decide which it meant.
    """
    kinds = node_kind_index(live[LCL_DOCUMENT])
    if kinds.get(node) is None:
        return f"{node} is not a defined lcl node"
    # ANY defined node, type or instance. It was type-only for one day (2026-08-19), which
    # was tighter than the rule it was enforcing: the leaf rule is about GROUPS versus
    # SAYS, and an instance is a leaf that can perfectly well say something — a note about
    # this invoice, this contact. The name-carried convention allowed it, and narrowing on
    # kind took a capability away without stating a reason.
    if log.is_minted(node):
        return (f"{node} is on this instance's {_ld.SANDBOX_BRANCH_LABEL} branch, where a "
                "node is a sandbox, a source or a version: what it names is in the store, "
                "and it is given no document of its own")
    if log.is_structural(node):
        # A branch every tree has (its root, where documents, glyphs and classes are filed,
        # the objects branch, the sandbox's own node) is not a slot. Until 2026-12-09 it
        # was refused in the slot's words, on the documents branch or not.
        return (f"{node} is part of this tree's structure, not a subject in it: a branch "
                "is where things are filed, and it is given no document")
    if log.is_document_node(node):
        return (f"{node} is on the {_ld.DOCUMENT_ROOT_LABEL} branch — a slot IS a "
                "document, so it cannot denote another one")
    if any(parent_of(other) == node for other in log.entries):
        return (f"{node} has children, and a node with children takes no document. "
                "Add the document to one of them, or insert a group above it.")
    if log.denotation_of(node):
        return (f"{node} already denotes {log.denotation_of(node)}. Detach that first — a node "
                "denotes one thing, which is what keeps its definition row single.")
    return ""


def _write(store: Any, live: dict[str, Any], rows: list[Any],
           node_set: set[str], extra: Any = (), meanings: Any = ()) -> None:
    """The lcl and its anchor, in one transaction, with anything else the verb creates,
    and with what the write means for the instance's own tree (``meanings``, as
    ``write_kernel.persist`` takes them)."""
    new_lcl, lcl_hash = _finalized(live[LCL_DOCUMENT], rows)
    new_anchor, anchor_hash = _recompiled_anchor(live["anchor"], node_set)
    _persist(store, live,
             [(LCL_DOCUMENT, new_lcl, lcl_hash, False),
              ("anchor", new_anchor, anchor_hash, True), *(extra or ())],
             meanings=meanings)


# --------------------------------------------------------------------------- #
# create_document
# --------------------------------------------------------------------------- #
def create_document(
    store: Any, *, sandbox_id: str, title: str, kind: str = "text",
    node: str = "", under: str = "", msn_id: str = "", subject: str = "",
    names: tuple[str, ...] = (),
) -> dict[str, Any]:
    """Mint a slot, create the document it names, and point a node at it.

    ``node`` names an existing leaf to point at the document. ``under`` names a GROUP, and
    a new child of it is minted with the document, already denoting it — the node is called
    by the title's slug, numbered when a sibling has it, because two subjects may share a
    name and a node is an identity.

    Neither creates an UNASSIGNED document — a slot on the meta branch that nothing
    denotes. That is a real state, not an oversight: an operator writes something down
    before they know where it belongs, and the tree shows it hanging off the document
    branch rather than hiding it until somebody remembers its name. A headed kind has no
    such state: its first row names its own node, so it needs one of the two.

    ``subject`` is the registrar entry a headed document is about, for a kind whose head
    names one (a channel's profile, 2026-11-28); it must be an entry the registrar holds.
    """
    clean, refused = _ld.checked_title(title)
    if refused:
        return _err(refused)
    token = as_text(kind) or "text"
    target, group = as_text(node), as_text(under)
    if target and group:
        return _err("a document is created on a node or under one, not both")

    live, err = _load_live(store, needed=("anchor", LCL_DOCUMENT), sandbox=sandbox_id,
                           msn_id=msn_id)
    if err:
        return err
    log, refused = _log_of(live)
    if refused:
        return _lacking(refused)
    # Asked of THIS sandbox's log: a headed kind is offered only where the sandbox's own
    # class list holds its archetype, and the picker reads the same list.
    kinds = _ld.document_kinds(log)
    if token not in kinds:
        return _err(f"{token!r} is not a document kind here — this sandbox creates "
                    + ", ".join(sorted(kinds)))
    archetype, kind_label = kinds[token]
    headed = token in _ld.HEADED_DOCUMENT_KINDS
    if headed and not (target or group):
        return _err(f"a {kind_label.lower()} is about one node of the tree. Create it on a "
                    "node, or under a group.")
    holds = (_declared_archetype(store, sandbox=as_text(sandbox_id),
                                 msn_id=_owner_msn(live, as_text(msn_id)),
                                 slot=as_text(log.slot_of(group)))
             if group and log.slot_of(group) else "")
    problem = (_may_denote(live, log, target) if target
               else _may_group(live, log, group, kind=archetype, holds=holds) if group else "")
    if problem:
        return _err(problem)

    builder = LclBuilder(_as_rows(live[LCL_DOCUMENT]))
    label = ""
    if group:
        label = _slug(clean)
        if not label:
            return _err("a title needs a letter or a digit to name its node")
        label = _unique_child_label(builder, group, label)
    # The DOCUMENT branch, never the meta root: on a subdivided tree those are different
    # nodes, and minting here would file a text note among the icons. The slot wears the
    # `document` glyph where the sandbox holds one — a slot IS a document, and the tree
    # says so before anyone opens it (the floor, 2026-09-08).
    slot = builder.mint_new_child(
        log.slot_root, clean, builder.type_marker,
        icon=log.glyph_slot("document") or builder.default_glyph)
    if group:
        # The node and its link in ONE definition row, minted after the slot it names, wearing
        # the figure its kind is drawn with where the tree holds that glyph.
        figure = _ld.HEADED_DOCUMENT_GLYPHS.get(archetype, "") if headed else ""
        worn = log.glyph_slot(figure) if figure else ""
        target = builder.mint_new_child(group, label, builder.type_marker, slot=slot,
                                        icon=as_text(worn))
    rows = [*_as_rows(live[LCL_DOCUMENT]), *builder.overlay.values()]
    if target and not group:
        rows = [*_rewritten(live[LCL_DOCUMENT], target, slot=slot, builder=builder,
                            icon=log.icon_of(target)),
                *builder.overlay.values()]

    msn = _owner_msn(live, as_text(msn_id))
    head = None
    if headed:
        about, named = as_text(subject), False
        if about:
            from micyte.engine.registrar import entity_facts

            said = entity_facts(store, [about]).get(about)
            if said is None:
                return _err(f"{about} is not an entry the registrar holds; enter it there first")
            wanted = _ld.HEADED_SUBJECT_KINDS.get(archetype, "")
            if wanted and as_text(said.get("kind")) != wanted:
                return _err(f"a {kind_label.lower()} is about a {wanted} entity, and the "
                            f"registrar holds {about} as a {as_text(said.get('kind')) or 'different'} one")
            named = bool(said["title"])
        head, problem = _head_row(store, archetype, sandbox=as_text(sandbox_id), msn_id=msn,
                                  title=clean, node=target, anchor=live.get("anchor"),
                                  subject=about, subject_named=named,
                                  names=tuple(as_text(n) for n in names if as_text(n)))
        if problem:
            return _err(problem)
    document = _blank(archetype, sandbox=as_text(sandbox_id), msn_id=msn, name=slot,
                      head=head)
    # The DOCUMENT first, on the efficient path (`create_document_rows` never touches the
    # catalog blob and maintains the `documents` index itself). It refuses a name
    # that is taken, which is the loud early failure: a slot minted for a document that
    # then could not be created would be a name in the tree with nothing behind it, and
    # the next create would collide with it instead of quietly working.
    try:
        store.create_document_rows(tenant_id=TENANT, document=document)
    except ValueError as exc:
        return _err(f"{slot} could not be created: {exc}")
    _write(store, live, rows, builder.node_set)
    return {"ok": True, "slot": slot, "title": clean, "kind": token,
            "node": target, "under": group, "document_id": document.document_id}


# --------------------------------------------------------------------------- #
# attach_document / detach_document
# --------------------------------------------------------------------------- #
def attach_document(
    store: Any, *, sandbox_id: str, node: str, slot: str, msn_id: str = "",
) -> dict[str, Any]:
    """Point ``node`` at a slot that already exists — the picker's write.

    The picker shows TITLES, which is why this takes the slot rather than the title: two
    documents may honestly share a title, and resolving one here would pick by iteration
    order. The surface knows which row the operator clicked; it sends that.
    """
    live, err = _load_live(store, needed=("anchor", LCL_DOCUMENT), sandbox=sandbox_id,
                           msn_id=msn_id)
    if err:
        return err
    log, refused = _log_of(live)
    if refused:
        return _lacking(refused)
    target, chosen = as_text(node), as_text(slot)
    # ONE denotation, three branches (2026-09-08): a document slot, a source pin or an
    # artifact slot. Which reading the log gives the row is decided by the branch the
    # chosen slot sits under, never here — this only checks that it IS a slot.
    if not (chosen in log.slots() or chosen in log.sources() or chosen in log.artifacts()):
        return _err(f"{chosen!r} is not a slot — a slot is a child of the documents branch "
                    f"({log.slot_root}), the sources branch or an artifact kind, and its "
                    "label is the document's title")
    if log.is_reserved(chosen):
        # The anchor and the log keep their own filenames, and their slots only record which
        # lcl id each has. A node that denoted one would be given a writing under the slot's
        # address by the next save: a second document claiming the anchor's place.
        return _err(_reserved_refusal(chosen, log, "attached to a node"))
    holder = log.node_of_slot(chosen) or log.node_of_artifact(chosen) or next(
        (n for n, e in log.entries.items() if e.source == chosen), "")
    if holder and holder != target:
        return _err(f"{chosen} is already denoted by {holder}. A document hangs on one "
                    "node; detach it there first.")
    problem = _may_denote(live, log, target)
    if problem:
        return _err(problem)

    builder = LclBuilder(_as_rows(live[LCL_DOCUMENT]))
    # The node's ICON rides along. A row is rewritten whole, so a verb that forgot to
    # carry the other reference would erase it — and "my icon disappeared when I attached
    # a document" is a bug nobody would think to look for here.
    rows = _rewritten(live[LCL_DOCUMENT], target, slot=chosen, builder=builder,
                      icon=log.icon_of(target))
    _write(store, live, rows, builder.node_set)
    return {"ok": True, "node": target, "slot": chosen,
            "title": log.entries[chosen].label}


def detach_document(
    store: Any, *, sandbox_id: str, node: str, msn_id: str = "",
) -> dict[str, Any]:
    """Stop ``node`` denoting its document. The DOCUMENT survives, unassigned.

    Deliberately not a delete: the whole reason a slot is its own node is that a document
    outlives the node that happened to point at it, and an operator re-organising a tree
    should not lose what they wrote by moving where it hangs.
    """
    live, err = _load_live(store, needed=("anchor", LCL_DOCUMENT), sandbox=sandbox_id,
                           msn_id=msn_id)
    if err:
        return err
    log, refused = _log_of(live)
    if refused:
        return _lacking(refused)
    target = as_text(node)
    # A file or a source pin is denoted the same way, and `delete_node` refuses to delete
    # one while a node still points at it — so this is the verb that releases it too.
    slot = log.denotation_of(target)
    if not slot:
        return _err(f"{target} denotes no document, so there is nothing to detach")

    builder = LclBuilder(_as_rows(live[LCL_DOCUMENT]))
    rows = _rewritten(live[LCL_DOCUMENT], target, slot="", builder=builder,
                      icon=log.icon_of(target))
    _write(store, live, rows, builder.node_set)
    return {"ok": True, "node": target, "slot": slot, "unassigned": True}


# --------------------------------------------------------------------------- #
# set_node_icon
# --------------------------------------------------------------------------- #
def set_node_icon(
    store: Any, *, sandbox_id: str, node: str, icon: str, msn_id: str = "",
    library: str = "", glyph_owner: str = "",
) -> dict[str, Any]:
    """Give ``node`` a glyph, or take its glyph away when ``icon`` is empty.

    The picker shows TITLES and sends the SLOT, for the reason ``attach_document`` does:
    two glyphs may honestly share a title, and resolving one here would pick by iteration
    order.

    ``library`` names a drawing of the GLYPH LIBRARY instead (by title, the library's own
    key): the glyph library selection, 2026-11-20. A sandbox that already holds
    a glyph of that title wears it; otherwise the drawing is IMPORTED — a new slot on this
    tree's glyph branch, wearing itself as every glyph slot does, and the library's rows
    re-keyed under that slot's name — in the same write that puts it on the node, so a
    glyph never arrives without the node that asked for it.

    An icon lives on the ICON branch and a document on the DOCUMENT branch, which is what
    lets one row family carry either — so the refusal here is not a formality. A node
    pointed at a document slot as though it were an icon would read back as denoting that
    document, and the tree would show it holding something it never claimed.
    """
    live, err = _load_live(store, needed=("anchor", LCL_DOCUMENT), sandbox=sandbox_id,
                           msn_id=msn_id)
    if err:
        return err
    log, refused = _log_of(live)
    if refused:
        return _lacking(refused)
    if not log.subdivided:
        return _no_glyph_branch()
    target, chosen = as_text(node), as_text(icon)
    if target not in log.entries:
        return _err(f"{target} is not a defined lcl node")
    if log.is_minted(target):
        # A sandbox's face is its own node's, in its own tree (`is_identity`): dressing
        # its place among the sandboxes would give it a second one.
        return _err(f"{target} is on this instance's {_ld.SANDBOX_BRANCH_LABEL} branch, "
                    "and is not dressed there: a sandbox wears the glyph of its own node, "
                    "in its own tree")
    builder = LclBuilder(_as_rows(live[LCL_DOCUMENT]))
    imported: list[tuple[str, Any, str, bool]] = []
    if as_text(library):
        chosen, imported, refused = _from_library(
            store, log, builder, as_text(library), sandbox=as_text(sandbox_id),
            msn=_owner_msn(live, as_text(msn_id)), glyph_owner=glyph_owner)
        if refused:
            return _err(refused)
    if not chosen and log.default_glyph():
        # THE FLOOR (2026-09-08): every node wears a glyph. "Take it away" was a real
        # verb while a bare node was a legal shape; now it would mint the one row the
        # seed and every other writer refuse to write. Choose another instead.
        return _err("every node wears a glyph — choose another rather than none "
                    f"(this sandbox holds {', '.join(sorted(log.icons())) or 'none'})")
    if chosen and chosen not in log.icons() and not imported:
        held = ", ".join(sorted(log.icons())) or "none"
        return _err(f"{chosen!r} is not a glyph — a glyph is a child of {log.icon_root}, "
                    f"and this sandbox holds {held}")

    rows = [*_rewritten(live[LCL_DOCUMENT], target, slot=log.denotation_of(target),
                        builder=builder, icon=chosen),
            *builder.overlay.values()]
    _write(store, live, rows, builder.node_set, extra=imported)
    # An imported slot is labelled by the library's own title key (`_from_library`).
    title = (_ld.title_key(library) if imported
             else log.entries[chosen].label if chosen else "")
    return {"ok": True, "node": target, "icon": chosen, "title": title,
            "imported": bool(imported)}


def _from_library(store: Any, log: Any, builder: LclBuilder, title: str, *, sandbox: str,
                  msn: str, library: dict[str, Any] | None = None, glyph_owner: str = "",
                  ) -> tuple[str, list[tuple[str, Any, str, bool]], str]:
    """``(slot, documents to create, refusal)`` for the library drawing titled ``title``.

    The slot this sandbox already gives that title, with nothing to create; or the next
    slot of its glyph branch, minted on ``builder``, with the library's document re-keyed
    under it. Compared by title as the library keys it, so "Gear" finds `gear`. A caller
    bringing several glyphs in one write passes the ``library`` it read once; each call
    mints after the last, since the builder counts what it has minted.
    """
    from micyte.engine.local_domain.provision import library_glyphs
    from micyte.engine.local_domain.provision import rekeyed_glyph as _rekeyed_glyph

    key = _ld.title_key(title)
    held = log.glyph_slot(title)
    if held:
        return held, [], ""
    drawing = (library if library is not None
               else library_glyphs(store, glyph_owner=glyph_owner)).get(key)
    if drawing is None:
        return "", [], f"the glyph library holds no drawing titled {title!r}"
    slot = builder.mint_self_worn_child(log.icon_root, key)
    return slot, [(slot, _rekeyed_glyph(drawing, msn=msn, sandbox=sandbox, slot=slot),
                   "", False)], ""


# --------------------------------------------------------------------------- #
# name_sandbox / bring_glyphs
# --------------------------------------------------------------------------- #
def name_sandbox(
    store: Any, *, sandbox_id: str, title: str, glyph: str = "", channel: bool = False,
    msn_id: str = "", apply: bool = True, glyph_owner: str = "",
) -> dict[str, Any]:
    """Give the sandbox — or, with ``channel``, the channel it publishes — its name and face.

    Meta's fifth child IS the sandbox and its sixth the channel
    (`local_domain.SANDBOX_IDENTITY_ORDINAL`): the node is defined there when the tree lacks
    it, else retitled, and it wears ``glyph`` — a drawing of the glyph library, by title,
    brought onto the tree's glyph branch in the same write when the tree does not hold it.
    The label is a TITLE (``checked_title``), not a slugged token: it is the name a surface
    shows, and ``NorthField`` slugged is ``northfield``.

    ``{"ok", "node", "changes": [...], "written"}`` — ``changes`` empty when the tree already
    says this. A channel's node needs the sandbox's beside it, so naming the channel of a tree
    that names no sandbox is refused.
    """
    from micyte.engine.local_domain.write import _retitled

    clean, refused = _ld.checked_title(title)
    if refused:
        return _err(refused)
    live, err = _load_live(store, needed=("anchor", LCL_DOCUMENT), sandbox=sandbox_id,
                           msn_id=msn_id)
    if err:
        return err
    log, refused = _log_of(live)
    if refused:
        return _lacking(refused)
    if not log.subdivided:
        return _no_glyph_branch()
    if channel and not log.sandbox_node:
        return _err("a channel's node sits beside the sandbox's; name the sandbox first")
    ordinal = _ld.CHANNEL_IDENTITY_ORDINAL if channel else _ld.SANDBOX_IDENTITY_ORDINAL
    node = f"{log.meta_root}-{ordinal}"
    builder = LclBuilder(_as_rows(live[LCL_DOCUMENT]))
    worn, imported = log.icon_of(node), []
    if as_text(glyph):
        worn, imported, refused = _from_library(
            store, log, builder, as_text(glyph), sandbox=as_text(sandbox_id),
            msn=_owner_msn(live, as_text(msn_id)), glyph_owner=glyph_owner)
        if refused:
            return _err(refused)
    changes: list[str] = []
    rows = list(_as_rows(live[LCL_DOCUMENT]))
    if node not in log.entries:
        builder.define(node, clean, icon=worn or builder.default_glyph)
        changes.append(f"define {node} {clean!r}")
    else:
        if log.label_of(node) != clean:
            rows = [_retitled(row, clean) if _defined_node(row) == node else row for row in rows]
            changes.append(f"retitle {node} {log.label_of(node)!r} -> {clean!r}")
        if worn and worn != log.icon_of(node):
            rows = _rewritten(type("Doc", (), {"rows": tuple(rows)})(), node,
                              slot=log.denotation_of(node), builder=builder, icon=worn)
            changes.append(f"{node} wears {as_text(glyph)!r}")
    if imported:
        changes.append(f"bring {as_text(glyph)!r} from the glyph library")
    if apply and changes:
        _write(store, live, [*rows, *builder.overlay.values()], builder.node_set,
               extra=imported)
    return {"ok": True, "node": node, "changes": changes, "written": bool(apply and changes)}


def bring_glyphs(
    store: Any, *, sandbox_id: str, titles: Any, msn_id: str = "", refresh: bool = False,
    apply: bool = True, glyph_owner: str = "",
) -> dict[str, Any]:
    """Bring drawings of the glyph library onto this tree's glyph branch, by title.

    ``{"ok", "slots": {title: slot}, "changes", "written"}``. A title the tree holds keeps its
    slot. With ``refresh``, a held copy whose drawing is no longer the library's is redrawn
    in place — same slot, same label, the library's rows — for the day the library redraws
    a glyph a tree already wears.
    A glyph slot wears itself, so a glyph brought here with nothing else wearing it is still
    a complete node: what a channel's tab names when it wants a face and no subject.
    """
    from micyte.core.datum_ops import glyph as _gl
    from micyte.engine.local_domain.provision import library_glyphs
    from micyte.engine.local_domain.provision import rekeyed_glyph as _rekeyed_glyph

    live, err = _load_live(store, needed=("anchor", LCL_DOCUMENT), sandbox=sandbox_id,
                           msn_id=msn_id)
    if err:
        return err
    log, refused = _log_of(live)
    if refused:
        return _lacking(refused)
    if not log.subdivided:
        return _no_glyph_branch()
    library = library_glyphs(store, glyph_owner=glyph_owner)
    msn = _owner_msn(live, as_text(msn_id))
    builder = LclBuilder(_as_rows(live[LCL_DOCUMENT]))
    slots: dict[str, str] = {}
    made: list[tuple[str, Any, str, bool]] = []
    redrawn: list[tuple[str, Any, str, bool]] = []
    changes: list[str] = []
    brought_as: dict[str, str] = {}
    for title in dict.fromkeys(as_text(t) for t in titles or () if as_text(t)):
        # A title is compared as the library keys it, so "Gear" and "gear" are ONE drawing.
        # The second spelling is answered the slot the first was brought to: the log read
        # above does not hold it yet, and asked again it would be brought again.
        key = _ld.title_key(title)
        if key in brought_as:
            slots[title] = brought_as[key]
            continue
        held = log.glyph_slot(title)
        slot, brought, refused = _from_library(store, log, builder, title,
                                               sandbox=as_text(sandbox_id), msn=msn,
                                               library=library)
        if refused:
            return _err(refused)
        slots[title] = slot
        if brought:
            brought_as[key] = slot
            made.extend(brought)
            changes.append(f"bring {title!r} to {slot}")
            continue
        drawing = library.get(key)
        if (refresh and held and drawing is not None and held in live
                and _gl.glyph_of(live[held].rows) != _gl.glyph_of(drawing.rows)):
            redrawn.append((held, _rekeyed_glyph(drawing, msn=msn, sandbox=as_text(sandbox_id),
                                                 slot=held), "", False))
            changes.append(f"redraw {title!r} at {held} as the library draws it")
    if apply and made:
        _write(store, live, [*_as_rows(live[LCL_DOCUMENT]), *builder.overlay.values()],
               builder.node_set, extra=[*made, *redrawn])
    elif apply and redrawn:
        _persist(store, live, redrawn)
    return {"ok": True, "slots": slots, "changes": changes,
            "written": bool(apply and (made or redrawn))}


def ground_yes_no_fields(
    store: Any, *, sandbox_id: str, fields: Any, msn_id: str = "", apply: bool = True,
) -> dict[str, Any]:
    """Give this sandbox's anchor a yes/no babelette for each of ``fields``.

    A field is yes/no because the anchor types it by its two-symbol radix
    (`micyte.core.datum_ops.boolean_field`): each babelette goes where the sandbox's
    namespace keeps the field, backed by the anchor's Boolean parent, found by its label.
    ``{"ok", "changes", "written"}`` — ``changes`` empty when the anchor already carries
    them all; refused, writing nothing, when the anchor has no Boolean parent or holds
    another row at a field's address. Only the anchor is rewritten; no row moves.
    """
    from micyte.core.datum_ops.boolean_field import grounded_boolean_rows

    live, err = _load_live(store, needed=("anchor",), sandbox=sandbox_id, msn_id=msn_id)
    if err:
        return err
    sandbox = as_text(sandbox_id)
    try:
        namespace = _numbering_spoken(live, sandbox=sandbox, msn_id=as_text(msn_id))
        rows, added = grounded_boolean_rows(live["anchor"], namespace=namespace,
                                            fields=[as_text(f) for f in fields or ()])
    except (KeyError, ValueError) as exc:
        return _err(f"{sandbox}: {_words_of(exc)}")
    changes = [f"ground {what}" for what in added]
    if apply and added:
        anchor, _hash = _finalized(live["anchor"], rows)
        _persist(store, live, [("anchor", anchor, "", True)])
    return {"ok": True, "changes": changes, "written": bool(apply and added)}


def ground_color_fields(
    store: Any, *, sandbox_id: str, fields: Any, msn_id: str = "", apply: bool = True,
) -> dict[str, Any]:
    """Give this sandbox's anchor a colour babelette for each of ``fields``: what
    :func:`ground_yes_no_fields` does for a yes/no field, for a colour
    (`micyte.core.datum_ops.color_field`). The anchor gains ``nominal-256-3`` (three digits
    of its nominal radix) where it holds none, and each babelette goes where the sandbox's
    namespace keeps the field. ``{"ok", "changes", "written"}``; refused, writing nothing,
    when the anchor has no nominal radix or holds another row at an address."""
    from micyte.core.datum_ops.color_field import grounded_color_rows

    live, err = _load_live(store, needed=("anchor",), sandbox=sandbox_id, msn_id=msn_id)
    if err:
        return err
    sandbox = as_text(sandbox_id)
    try:
        namespace = _numbering_spoken(live, sandbox=sandbox, msn_id=as_text(msn_id))
        rows, added = grounded_color_rows(live["anchor"], namespace=namespace,
                                          fields=[as_text(f) for f in fields or ()])
    except (KeyError, ValueError) as exc:
        return _err(f"{sandbox}: {_words_of(exc)}")
    changes = [f"ground {what}" for what in added]
    if apply and added:
        anchor, _hash = _finalized(live["anchor"], rows)
        _persist(store, live, [("anchor", anchor, "", True)])
    return {"ok": True, "changes": changes, "written": bool(apply and added)}


def ground_monogram_field(
    store: Any, *, sandbox_id: str, msn_id: str = "", apply: bool = True,
) -> dict[str, Any]:
    """Give this sandbox's anchor the monogram's babelette: what :func:`ground_color_fields`
    does for a colour, for three ASCII characters (`micyte.core.datum_ops.monogram_field`).
    The anchor gains ``niu-baciloid-256-3`` where it holds none and ``monogram-babelette`` where
    the sandbox's namespace keeps the field. ``{"ok", "changes", "written"}``; refused, writing
    nothing, when the anchor has no nominal radix or holds another row at an address."""
    from micyte.core.datum_ops.monogram_field import grounded_monogram_rows

    live, err = _load_live(store, needed=("anchor",), sandbox=sandbox_id, msn_id=msn_id)
    if err:
        return err
    sandbox = as_text(sandbox_id)
    try:
        namespace = _numbering_spoken(live, sandbox=sandbox, msn_id=as_text(msn_id))
        rows, added = grounded_monogram_rows(live["anchor"], namespace=namespace)
    except (KeyError, ValueError) as exc:
        return _err(f"{sandbox}: {_words_of(exc)}")
    changes = [f"ground {what}" for what in added]
    if apply and added:
        anchor, _hash = _finalized(live["anchor"], rows)
        _persist(store, live, [("anchor", anchor, "", True)])
    return {"ok": True, "changes": changes, "written": bool(apply and added)}


def ground_bio_field(
    store: Any, *, sandbox_id: str, msn_id: str = "", apply: bool = True,
) -> dict[str, Any]:
    """Give this sandbox's anchor the bio's babelette (`micyte.core.datum_ops.bio_field`): a
    row at the namespace's ``bio`` address typed by what its title babelette is typed by, so
    a bio line reads as a title does. ``{"ok", "changes", "written"}``; refused, writing
    nothing, when the anchor types no title or holds another row at the address."""
    from micyte.core.datum_ops.bio_field import grounded_bio_rows

    live, err = _load_live(store, needed=("anchor",), sandbox=sandbox_id, msn_id=msn_id)
    if err:
        return err
    sandbox = as_text(sandbox_id)
    try:
        namespace = _numbering_spoken(live, sandbox=sandbox, msn_id=as_text(msn_id))
        rows, added = grounded_bio_rows(live["anchor"], namespace=namespace)
    except (KeyError, ValueError) as exc:
        return _err(f"{sandbox}: {_words_of(exc)}")
    changes = [f"ground {what}" for what in added]
    if apply and added:
        anchor, _hash = _finalized(live["anchor"], rows)
        _persist(store, live, [("anchor", anchor, "", True)])
    return {"ok": True, "changes": changes, "written": bool(apply and added)}


#: A vocabulary word as `grow_vocabulary` takes it: a snake-case token, its case KEPT — a
#: word written `HVAC` reads "HVAC" through the lens, where slugged it would read "Hvac".
_WORD = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,63}")


def grow_vocabulary(
    store: Any, *, sandbox_id: str, parent_node: str, kinds: Any, msn_id: str = "",
    apply: bool = True, glyph_owner: str = "",
) -> dict[str, Any]:
    """Grow a whole vocabulary under an EMPTY ``parent_node``, in ONE write.

    ``kinds`` is ``((label, glyph title, children), ...)``, first to last in the order they
    are numbered. Each word is minted at the next ordinal of its parent and wears its glyph,
    brought from the glyph library when the tree does not hold it. One write for the whole
    tree, not a `define_type` and a `set_node_icon` per word: thirty-seven words were
    seventy-four writes, each re-reading and re-writing the tree and its anchor.

    Refused on a parent that already has children — a vocabulary is grown once, and what a
    person has since added or renamed is theirs — on a word that is not a token, and on a
    word repeated among its siblings. ``{"ok", "nodes": {path: node}, "written"}``.
    """
    from micyte.engine.local_domain.provision import library_glyphs
    from micyte.engine.local_domain.write import _resolve_target

    live, err = _load_live(store, needed=("anchor", LCL_DOCUMENT), sandbox=sandbox_id,
                           msn_id=msn_id)
    if err:
        return err
    log, refused = _log_of(live)
    if refused:
        return _lacking(refused)
    _lcl, problem, _kinds = _resolve_target(live, parent_node, verb="grow_vocabulary")
    if problem:
        return _err(problem)
    if log.children_of(parent_node):
        return _err(f"{parent_node} already has children; a vocabulary is grown into an empty "
                    "node, and what is there now is somebody's")
    library = library_glyphs(store, glyph_owner=glyph_owner)
    msn = _owner_msn(live, as_text(msn_id))
    builder = LclBuilder(_as_rows(live[LCL_DOCUMENT]))
    imported: list[tuple[str, Any, str, bool]] = []
    nodes: dict[str, str] = {}
    # Brought once per title: `_from_library` asks the log as it was READ, so a second word
    # wearing a glyph this write brings would bring it again.
    worn_at: dict[str, str] = {}

    def grow(parent: str, words: Any, path: str) -> str:
        seen: set[str] = set()
        for label, glyph, children in words:
            label = as_text(label)
            if not _WORD.fullmatch(label):
                return f"{label!r} is not a word: letters, digits and _, starting with a letter"
            if label.lower() in seen:
                return f"{label!r} is named twice under {path or parent}"
            seen.add(label.lower())
            key = _ld.title_key(glyph)
            if key and key not in worn_at:
                slot, made, refused = _from_library(store, log, builder, as_text(glyph),
                                                    sandbox=as_text(sandbox_id), msn=msn,
                                                    library=library)
                if refused:
                    return refused
                worn_at[key] = slot
                imported.extend(made)
            slot = worn_at.get(key, "")
            node = builder.mint_new_child(parent, label, builder.type_marker, icon=slot)
            nodes[f"{path}/{label}" if path else label] = node
            refused = grow(node, children, f"{path}/{label}" if path else label)
            if refused:
                return refused
        return ""

    refused = grow(parent_node, kinds, "")
    if refused:
        return _err(refused)
    if apply and nodes:
        _write(store, live, [*_as_rows(live[LCL_DOCUMENT]), *builder.overlay.values()],
               builder.node_set, extra=imported)
    return {"ok": True, "nodes": nodes, "brought": [d[0] for d in imported],
            "written": bool(apply and nodes)}


# --------------------------------------------------------------------------- #
# file_document
# --------------------------------------------------------------------------- #
def _pinned_names(store: Any, *, sandbox: str, msn_id: str) -> dict[str, str]:
    """``{document name: the manifest that pins it}`` across this instance's sandboxes.

    A sources manifest declares what one sandbox reads from another BY NAME. So a rename
    that the tree is perfectly happy with can still break a pin, and the pin is the half
    that fails silently — `resolve_sources` reports it `missing`, which reads as "somebody
    retired that document" rather than "somebody renamed it".
    """
    from micyte.core.instance_scope import use_instance
    from micyte.core.sources import IDENTITY_ADDRESS
    from micyte.host import instance_msn_and_sandboxes, sandboxes_worked_in
    from micyte.tools.sources_manager import manifest_name_for

    # WHOSE: the msn the caller named; else the one instance that holds a sandbox of this
    # name, whoever is in scope (the store reads a name one instance holds as that
    # instance's: a scope says which among several, and never narrows); else the instance
    # in scope. Until 2026-12-09 the msn handed here was never read, and the scope came
    # first: with nobody in scope a sandbox several instances hold raised the store's
    # ambiguity error though the caller had said whose, and with ANOTHER instance in scope
    # its manifests were read.
    msn = as_text(msn_id)
    if not msn and sandbox:
        holders = store.sandbox_holders(tenant_id=TENANT, sandbox=sandbox)
        if len(holders) == 1:
            msn = next(iter(holders))
    if msn:
        # Not the archetype library: it holds blank kinds every sandbox reads, and is never
        # read for what an instance pins. The rule is the shared reader's.
        sandboxes = sandboxes_worked_in(
            store, tenant_id=TENANT, msn_id=msn, active_sandbox=sandbox)
    else:
        msn, sandboxes = instance_msn_and_sandboxes(
            store, tenant_id=TENANT, active_sandbox=sandbox)
    out: dict[str, str] = {}
    scope = use_instance(msn) if msn else None
    try:
        if scope is not None:
            scope.__enter__()
        for token in sandboxes:
            manifest = manifest_name_for(token)
            for document in store.read_documents_by_sandbox(
                    tenant_id=TENANT, sandbox=token, **({"msn_id": msn} if msn else {})):
                if as_text(getattr(document, "canonical_name", "")) != manifest and \
                        manifest not in as_text(getattr(document, "document_id", "")):
                    continue
                for row in getattr(document, "rows", ()) or ():
                    if as_text(getattr(row, "datum_address", "")) == IDENTITY_ADDRESS:
                        continue
                    raw = getattr(row, "raw", None)
                    for cell in (raw[1] if isinstance(raw, list) and len(raw) > 1 else ()):
                        name = as_text(cell)
                        if name:
                            out.setdefault(name, f"{token}/{manifest}")
    finally:
        if scope is not None:
            scope.__exit__(None, None, None)
    return out


def may_file(store: Any, *, name: str, sandbox: str, msn_id: str = "") -> str:
    """``""`` when the document called ``name`` may be filed, else why it may not.

    Filing RENAMES a document to its slot, and a name is sometimes a denotation:

    * the code declares it (``micyte.tools._requirements.structural_document_names``);
    * it is an ADDRESS — the registrar's documents are named for the msn nodes they
      profile, so the registrar's document called ``9-8-7`` IS the node ``9-8-7``'s;
    * it lives in the archetype LIBRARY, whose names are the registry's keys;
    * a sources manifest pins it, and a pin resolves by name.

    Read as a question rather than raised as an error, so a surface can grey the control
    and SAY why — a refusal an operator meets only after pressing the button teaches them
    the button is unreliable.
    """
    from micyte.adapters.sql.datum_store import AmbiguousSandboxError
    from micyte.host import structural_document_names

    token = as_text(name)
    if not token:
        return "no document named"
    structural = structural_document_names(sandbox=sandbox)
    if "*" in structural:
        return (f"{sandbox} is the archetype library — every document in it is named for "
                "the archetype it blank-instances, and that name is how every viewscope, "
                "class fold and blank mint finds its shape")
    if token in structural:
        return (f"{token!r} is a name the code looks documents up by, so filing it would "
                "rename it out from under whatever declares it")
    if _ld.is_node_address(token):
        return (f"{token!r} is already an address, and an address is a denotation — the "
                "registrar names each of its documents for the msn node it profiles")
    try:
        pinned = _pinned_names(store, sandbox=sandbox, msn_id=msn_id)
    except AmbiguousSandboxError as exc:
        # Nobody named, nobody in scope, and several instances hold a sandbox of this name:
        # the kernel's sentence, which names none of them. The store's own lists every msn.
        return _held_by_several(store, sandbox, exc)["error"]
    if token in pinned:
        return (f"{pinned[token]} pins {token!r} by name; re-point or retire that row "
                "before filing this document")
    return ""


def file_document(
    store: Any, *, sandbox_id: str, name: str, title: str, node: str = "",
    msn_id: str = "",
) -> dict[str, Any]:
    """Give an existing document a SLOT, and rename it to that slot.

    The verb that lets a sandbox adopt the log one document at a time. Most of a corpus
    will never use it and should not: the registrar's documents and the archetype library's
    carry their meaning in their names. It exists for the documents that carry no meaning
    in theirs, which is most of what an operator makes.
    """
    from micyte.engine.documents.rename import rename_documents
    from micyte.engine.local_domain.write import _sandbox_documents

    clean, refused = _ld.checked_title(title)
    if refused:
        return _err(refused)
    live, err = _load_live(store, needed=("anchor", LCL_DOCUMENT), sandbox=sandbox_id,
                           msn_id=msn_id)
    if err:
        return err
    log, refused = _log_of(live)
    if refused:
        return _lacking(refused)

    token = as_text(name)
    # WHOSE documents, and whose pins: the instance the tree was LOADED from. The msn as the
    # caller gave it is blank where the scope says whose, and the index lists a sandbox's
    # documents by its NAME for a blank msn: among several instances that hold the name it
    # answered with every one's, so a slot another instance had taken read as taken here,
    # and the document renamed was whichever of them the index listed last. It is blank
    # too for a name one instance holds, and then the manifests read were those of whoever
    # was in scope.
    owner = _owner_msn(live, as_text(msn_id))
    documents = _sandbox_documents(store, sandbox=as_text(sandbox_id), msn_id=owner)
    if token not in documents:
        return _err(f"{sandbox_id} holds no document named {token!r}")
    refused = may_file(store, name=token, sandbox=as_text(sandbox_id), msn_id=owner)
    if refused:
        return _err(refused)
    target = as_text(node)
    if target:
        problem = _may_denote(live, log, target)
        if problem:
            return _err(problem)

    builder = LclBuilder(_as_rows(live[LCL_DOCUMENT]))
    # The DOCUMENT branch, never the meta root: on a subdivided tree those are different
    # nodes, and minting here would file a text note among the icons. The slot wears the
    # `document` glyph where the sandbox holds one — a slot IS a document, and the tree
    # says so before anyone opens it (the floor, 2026-09-08).
    slot = builder.mint_new_child(
        log.slot_root, clean, builder.type_marker,
        icon=log.glyph_slot("document") or builder.default_glyph)
    if slot in documents:
        return _err(f"{slot} is already taken by another document — the log and the store "
                    "disagree about which slots are free, which is a defect worth fixing "
                    "before anything is renamed")
    rows = [*_as_rows(live[LCL_DOCUMENT]), *builder.overlay.values()]
    if target:
        rows = [*_rewritten(live[LCL_DOCUMENT], target, slot=slot, builder=builder,
                            icon=log.icon_of(target)),
                *builder.overlay.values()]
    _write(store, live, rows, builder.node_set)
    # The rename LAST and reported rather than rolled back, the posture `_follow_writings`
    # already takes: the tree is authoritative once written, and a document still under its
    # old name exists and can be renamed by hand, while an unwound tree cannot be un-unwound.
    try:
        rename_documents(store, tenant_id=TENANT,
                         renames=[(documents[token], slot)])
    except (ValueError, KeyError) as exc:
        return {"ok": True, "slot": slot, "title": clean, "node": target,
                "renamed": False, "warning": f"{token} kept its name: {exc}"}
    return {"ok": True, "slot": slot, "title": clean, "node": target,
            "renamed": True, "was": token}


# --------------------------------------------------------------------------- #
# file_artifact
# --------------------------------------------------------------------------- #
def _artifact_document(msn: str, sandbox_id: str, slot: str, blob: bytes, *, digest: str,
                       title: str, kind: str, boolean_parent: str) -> AuthoritativeDatumDocument:
    """A file kept as an `art.` document at ``slot``: its identity
    (`artifact.artifact_identity`, the naming rule's one statement), what the tree says of
    it, and its bytes as rows. Both filing doors build it here.

    The NAME says the sandbox as well as the slot (`artifact.filed_name` has the reason): a
    slot is an address in one tree, and every sandbox of an instance mints its first image
    at the same one. Named by the slot alone, the second sandbox to file an artifact
    replaced the first sandbox's in the index.
    """
    from micyte.core.datum_ops.artifact import artifact_identity, encode_artifact

    sandbox = as_text(sandbox_id)
    return AuthoritativeDatumDocument(
        **artifact_identity(msn, sandbox, slot, digest),
        source_kind="sandbox_source", is_anchor=False,
        document_metadata={"title": title, "artifact_kind": kind, "bytes": len(blob),
                           "sha256": digest, "sandbox": sandbox},
        rows=tuple(
            AuthoritativeDatumDocumentRow(datum_address=address, raw=[row, []])
            for address, row in encode_artifact(blob, boolean_parent=boolean_parent)),
    )


def _filed_glyph(log: Any, token: str, builder: Any) -> str:
    """The slot a file under the artifact kind ``token`` wears: the kind's convention mark (the
    hexagon) where the tree holds it, else a glyph titled for the kind, else the document."""
    return (log.glyph_slot(_ld.STRUCTURAL_GLYPHS.get(token, "")) or log.glyph_slot(token)
            or log.glyph_slot("document") or builder.default_glyph)


def file_artifact(
    store: Any, *, sandbox_id: str, name: str, blob: bytes, kind: str = "image",
    node: str = "", msn_id: str = "",
) -> dict[str, Any]:
    """Keep a FILE as a datum document and mint the slot that denotes it — step one of
    two (2026-09-10): an upload makes the datum document that holds the file's bytes, and
    the person is then asked for its name and its place on the tree. The document's node
    is made first, and the nodes that point at it after, for the eye.

    So this creates the `art.` document — the bytes as rows, under the artifact codec —
    and a slot under the artifact branch's KIND (`image`, `record`, `video`, `memo`)
    titled ``name``, and stops. Step two is `attach_document` with that slot, which is
    the editor's own verb and needs nothing new: the picker already offers the artifact
    branch. ``node`` given here does both in one write for a caller that already knows
    where the picture hangs.

    THE SLOT IS THE ARTIFACT'S NAME WITHIN ITS SANDBOX, as a document slot is a
    document's — `create_document` names its `lv.` by the slot it minted. An `lv.` id says
    its sandbox in a segment of its own; an `art.` id has none, so the name says it:
    `<sandbox>_<slot>` (`_artifact_document`). The slot is still the one token that ties the row
    on the tree to the rows in the store, and a reader asks the store for "what this
    sandbox filed at this slot" (`artifacts_filed_in`). The document is written FIRST, past the catalog snapshot (the store's own
    `store_artifact_document`, which refuses to put 2.41 characters per byte into the blob
    every reader parses), and the tree second: an artifact nobody points at is a real
    state the branch shows as unassigned, while a slot with nothing behind it would be a
    name the next upload collides with.
    """
    from micyte.core.datum_ops.artifact import (
        artifact_digest,
        boolean_parent_of,
    )

    clean, refused = _ld.checked_title(name)
    if refused:
        return _err(refused)
    token = as_text(kind) or "image"
    if token not in _ld.ARTIFACT_KINDS:
        return _err(f"{token!r} is not an artifact kind — the branch holds "
                    + ", ".join(_ld.ARTIFACT_KINDS))
    if not blob:
        return _err("an artifact needs bytes: nothing was uploaded")
    live, err = _load_live(store, needed=("anchor", LCL_DOCUMENT), sandbox=sandbox_id,
                           msn_id=msn_id)
    if err:
        return err
    log, refused = _log_of(live)
    if refused:
        return _lacking(refused)
    kind_node = next((n for n, entry in log.artifact_kinds().items()
                      if entry.label.strip().lower() == token), "")
    if not kind_node:
        return _lacking(f"this tree has no {token!r} kind under its artifacts branch — the "
                        "base structure mints the four kinds, so a tree without them "
                        "predates it")
    boolean_parent = boolean_parent_of(live["anchor"])
    if not boolean_parent:
        return _lacking(_NO_BOOLEAN_PARENT)
    target = as_text(node)
    if target:
        problem = _may_denote(live, log, target)
        if problem:
            return _err(problem)

    builder = LclBuilder(_as_rows(live[LCL_DOCUMENT]))
    # Under the KIND, never the branch: the branch's children are the kinds, and a slot
    # minted beside them would read as a fifth kind. The slot wears its kind's mark (the
    # hexagon, 2026-11-26) where the tree holds it, else the kind's own glyph where the
    # sandbox holds one (`image`), else the document glyph, else the floor.
    slot = builder.mint_new_child(
        kind_node, clean, builder.type_marker, icon=_filed_glyph(log, token, builder))
    rows = [*_as_rows(live[LCL_DOCUMENT]), *builder.overlay.values()]
    if target:
        rows = [*_rewritten(live[LCL_DOCUMENT], target, slot=slot, builder=builder,
                            icon=log.icon_of(target)),
                *builder.overlay.values()]
    msn = _owner_msn(live, as_text(msn_id))
    digest = artifact_digest(blob)
    document = _artifact_document(msn, sandbox_id, slot, blob, digest=digest, title=clean,
                                  kind=token, boolean_parent=boolean_parent)
    try:
        store.store_artifact_document(tenant_id=TENANT, document=document)
    except Exception as exc:  # the store's own refusal, in its words
        return _err(f"{slot} could not be kept: {exc}")
    _write(store, live, rows, builder.node_set)
    return {"ok": True, "slot": slot, "title": clean, "kind": token, "node": target,
            "document_id": document.document_id, "bytes": len(blob), "sha256": digest}


def file_artifacts(
    store: Any, *, sandbox_id: str, items: list[dict[str, Any]], msn_id: str = "",
) -> dict[str, Any]:
    """`file_artifact` for MANY files in ONE tree write — the migration's shape.

    A tree write costs the catalog (every writer here re-persists the lcl and the anchor),
    so ninety-five photographs through `file_artifact` would be ninety-five catalog
    rewrites. This keeps each file as its own `art.` document (cheap, past the snapshot)
    and mints every slot in one pass. ``items`` are ``{name, blob, kind?}``; every one is
    checked before anything is written, so the batch is all or nothing on the tree, and
    the artifacts are written first for the reason `file_artifact` gives.
    Returns ``{ok, slots: [{name, slot, document_id, bytes}]}``.
    """
    from micyte.core.datum_ops.artifact import (
        artifact_digest,
        boolean_parent_of,
    )

    checked: list[tuple[str, bytes, str]] = []
    for index, item in enumerate(items or [], start=1):
        clean, refused = _ld.checked_title(as_text(item.get("name")))
        if refused:
            return _err(f"item {index}: {refused}")
        token = as_text(item.get("kind")) or "image"
        if token not in _ld.ARTIFACT_KINDS:
            return _err(f"item {index}: {token!r} is not an artifact kind")
        blob = item.get("blob") or b""
        if not blob:
            return _err(f"item {index}: an artifact needs bytes")
        checked.append((clean, bytes(blob), token))
    if not checked:
        return _err("nothing to file")
    live, err = _load_live(store, needed=("anchor", LCL_DOCUMENT), sandbox=sandbox_id,
                           msn_id=msn_id)
    if err:
        return err
    log, refused = _log_of(live)
    if refused:
        return _lacking(refused)
    kind_nodes = {entry.label.strip().lower(): node
                  for node, entry in log.artifact_kinds().items()}
    missing = sorted({token for _c, _b, token in checked if token not in kind_nodes})
    if missing:
        return _lacking(
            f"this tree has no {', '.join(missing)} kind under its artifacts branch")
    boolean_parent = boolean_parent_of(live["anchor"])
    if not boolean_parent:
        return _lacking(_NO_BOOLEAN_PARENT)
    msn = _owner_msn(live, as_text(msn_id))
    builder = LclBuilder(_as_rows(live[LCL_DOCUMENT]))
    filed: list[dict[str, Any]] = []
    for clean, blob, token in checked:
        slot = builder.mint_new_child(
            kind_nodes[token], clean, builder.type_marker, icon=_filed_glyph(log, token, builder))
        digest = artifact_digest(blob)
        document = _artifact_document(msn, sandbox_id, slot, blob, digest=digest,
                                      title=clean, kind=token,
                                      boolean_parent=boolean_parent)
        try:
            store.store_artifact_document(tenant_id=TENANT, document=document)
        except Exception as exc:
            return _err(f"{slot} ({clean}) could not be kept: {exc}; "
                        f"{len(filed)} artifact(s) were kept and no slot was minted")
        filed.append({"name": clean, "slot": slot, "document_id": document.document_id,
                      "bytes": len(blob), "sha256": digest})
    rows = [*_as_rows(live[LCL_DOCUMENT]), *builder.overlay.values()]
    _write(store, live, rows, builder.node_set)
    return {"ok": True, "slots": filed}


# --------------------------------------------------------------------------- #
# declare_tree_source
# --------------------------------------------------------------------------- #
def declare_tree_source(
    store: Any, *, sandbox_id: str, declared_name: str, msn_id: str = "",
    owner_msn: str = "",
) -> dict[str, Any]:
    """Pin another sandbox's document as a source of this one, ON THE TREE.

    The sources branch (``1-1-3``) has carried pins since 2026-09-08 and `resolve_sources`
    has read them since, but only the convention's writer ever WROTE one — and only its own.
    So "bind a taxonomy source first", which two refusals tell an operator to do, was not
    something any surface could perform on a sandbox holding no ``sources`` manifest, and
    such a sandbox could therefore name no taxon at all (2026-09-12).

    On the tree rather than in a manifest because the tree is what every sandbox has: the
    base structure gives one a sources branch whether or not anybody ever wrote a manifest,
    and a pin there is read by the same resolver, verified by the same hash discipline and
    re-pinned by the same writer.

    The pin's title is ``<owner msn>.<sandbox>_<name>`` — the spelling `local_domain_pins`
    reads — so it says WHOSE document, which a manifest row cannot.
    """
    from micyte.core.document_naming import parse_canonical_document_id
    from micyte.core.sources import bare_hash

    declared = as_text(declared_name)
    if not declared:
        return _err("a source name is required, as <sandbox>_<document>")
    live, err = _load_live(store, needed=("anchor", LCL_DOCUMENT), sandbox=sandbox_id,
                           msn_id=msn_id)
    if err:
        return err
    log, refused = _log_of(live)
    if refused:
        return _lacking(refused)
    if not log.source_root:
        return _lacking(f"{sandbox_id}'s tree has no sources branch to pin against")

    owner, name, why = _split_source_name(store, declared)
    if why:
        return _err(why)
    holders = _source_holders(store, sandbox=owner, name=name)
    whose = as_text(owner_msn) or (holders[0] if len(holders) == 1 else "")
    if not whose:
        return _err(
            f"{len(holders)} instances hold {owner}/{name}; name owner_msn so the pin says "
            "whose document it means" if holders else
            f"no instance holds a document called {name!r} in {owner}")
    document_id = store.document_id_for(
        tenant_id=TENANT, msn_id=whose, sandbox=owner, name=name)
    if not document_id:
        return _err(f"{whose} holds no {name!r} in {owner}, so there is nothing to pin")
    # THE ID CARRIES THE VERSION, which is what the resolver compares against — the same
    # read `convention_status` takes ("one document read per tree from its own semantics
    # row, never the catalog"). An attribute of that name exists on some documents and is
    # blank on others, so asking for it would pin nothing on exactly the fresh sandbox this
    # verb is for.
    pin = bare_hash(parse_canonical_document_id(str(document_id)).version_hash)
    if not pin:
        return _err(f"{owner}/{name} carries no version in its id, so a pin could not be "
                    "checked against it")

    title = f"{whose}.{declared}"
    if any(as_text(entry.label) == title for entry in log.sources().values()):
        return _err(f"{sandbox_id} already pins {title}; re-pin it rather than declaring it twice")
    # The hash cell rides the marker the tree's OWN pins use. A tree with no pin yet falls
    # back to its namespace's ring; with neither, the pin is written without a hash and
    # reported `unverifiable` by the resolver — the seed's own rule, never a refusal.
    marker = _hash_marker_of(live[LCL_DOCUMENT], log)
    if not marker:
        from micyte.core.datum_ops import field_registry as _fr
        try:
            marker = _fr.marker_in(
                _numbering_of(live, sandbox=as_text(sandbox_id), msn_id=as_text(msn_id)),
                "mss_source_binary")
        except KeyError:
            marker = ""
    builder = LclBuilder(_as_rows(live[LCL_DOCUMENT]))
    # A pin wears the silcrow (2026-11-26; its branch the books since 11-30) where the tree
    # holds it.
    slot = builder.mint_new_child(
        log.source_root, title, builder.type_marker,
        extra=((marker, pin),) if marker else (),
        icon=(log.glyph_slot(_ld.MEMBER_GLYPHS["sources"]) or log.glyph_slot("link")
              or builder.default_glyph))
    rows = [*_as_rows(live[LCL_DOCUMENT]), *builder.overlay.values()]
    # Taking a version fixes it (``docs/standards/mpi/system-tree.md`` §5): the HOLDER's
    # instance gives the document a source node if it has none and a version carrying the
    # pinned hash, in this write. The holder is whoever keeps the document, which is this
    # sandbox's own instance or another one of the store.
    from micyte.engine.local_domain import keeping

    _write(store, live, rows, builder.node_set,
           meanings=[keeping.Fixed(whose, owner, name, pin)])
    return {"ok": True, "sandbox_id": as_text(sandbox_id), "declared_name": declared,
            "owner_sandbox": owner, "owner_msn": whose, "node": slot, "title": title,
            "pin": pin, "hashed": bool(marker), "document_id": document_id}


def _hash_marker_of(lcl: Any, log: Any) -> str:
    """The marker the tree's existing source pins carry their hash under, or ``""``."""
    pinned = {slot for slot, entry in log.sources().items() if as_text(getattr(entry, "hash", ""))}
    if not pinned:
        return ""
    for row in _as_rows(lcl):
        head = (list(row.raw[0])
                if isinstance(row.raw, list) and row.raw and isinstance(row.raw[0], list)
                else [])
        if len(head) >= 5 and as_text(head[2]) in pinned:
            marker, magnitude = as_text(head[-2]), as_text(head[-1])
            if len(magnitude) == 64 and marker.startswith("rf."):
                return marker
    return ""


def _split_source_name(store: Any, declared: str) -> tuple[str, str, str]:
    """``(owner sandbox, document name, why not)`` for ``taxonomy_txa``."""
    from micyte.core.sources import _split_declared_name

    known = set(store.sandbox_names(tenant_id=TENANT))
    owner, name = _split_declared_name(declared, known)
    if not owner:
        return "", "", (f"{declared!r} does not name a sandbox this store holds — a source "
                        "is spelled <sandbox>_<document>")
    return owner, name, ""


def _source_holders(store: Any, *, sandbox: str, name: str) -> list[str]:
    """The instances that hold a document called ``name`` in ``sandbox``, sorted. Nobody
    holds a document with no name: the store's door reads a blank name as "any document"."""
    if not name:
        return []
    return sorted(store.sandbox_holders(tenant_id=TENANT, sandbox=sandbox, name=name))


# --------------------------------------------------------------------------- #
# save_node_note
# --------------------------------------------------------------------------- #
def _defined_lcl_nodes(
    store: Any, *, tenant_id: str, sandbox: str, msn_id: str = "",
) -> set[str]:
    """Every node the sandbox's lcl DEFINES — the set a stored lcl ref must come from.

    ``msn_id`` says WHOSE sandbox. A SANDBOX NAME IS NOT AN ADDRESS: every instance of a
    store may hold a `system`, and `document_id_for` raises `AmbiguousSandboxError` rather
    than merging them — "a read that merged them would look like it worked". So a caller on
    a sandbox name several instances hold MUST pass the msn, or have that instance in
    scope, or this cannot run at all (measured 2026-09-02, when a verb's undefined-node
    check raised for exactly that reason).
    """
    from micyte.tools._viewscope import local_domain_document_id, read_document

    doc_id = local_domain_document_id(
        store, tenant_id=tenant_id, sandbox=sandbox, msn_id=msn_id)
    if not doc_id:
        return set()
    return set(node_kind_index(read_document(store, tenant_id=tenant_id, document_id=doc_id)))


def _no_local_domain(sandbox: str) -> dict[str, Any]:
    """The refusal for a sandbox with no tree to file a writing in."""
    return _err(f"{sandbox} has no local domain, so it can hold no writing")


def _slot_for(
    store: Any, *, sandbox: str, msn: str, node: str, option: str,
    tenant_id: str,
) -> tuple[str, str, dict[str, Any] | None]:
    """``(slot, title, refusal)``: the slot this writing is on; or no slot, and the TITLE a
    new slot for it would carry.

    An ANSWER is a slot titled ``<node> <option>``; a node's own writing is the slot that
    node already denotes, or a new one titled with the node's label. Nothing is minted
    here. The caller mints, through ``create_document`` (the one verb that mints a slot: a
    second minter would be a second answer to "what is the next slot", which the reserved
    pair already proved is a question two implementations get differently), and only once
    it knows the text will be taken.
    """
    from micyte.tools._viewscope import local_domain_document_id, read_document

    domain_id = local_domain_document_id(
        store, tenant_id=tenant_id, sandbox=sandbox, msn_id=msn)
    if not domain_id:
        return "", "", _no_local_domain(sandbox)
    log = _ld.read_log(
        read_document(store, tenant_id=tenant_id, document_id=domain_id))
    if not log.meta_root:
        return "", "", _lacking(
            f"{sandbox}'s local domain has no {_ld.DOCUMENT_ROOT_LABEL!r} branch, so "
            "there is nowhere to file a writing")
    if option:
        title = _ld.slot_title(node, option)
        return next((slot for slot, entry in log.slots().items() if entry.label == title),
                    ""), title, None
    return as_text(log.slot_of(node)), log.label_of(node) or node, None


def save_node_note(
    store: Any, *, sandbox_id: str, msn_id: str = "", node: str,
    text: str = "", option: str = "", tenant_id: str = TENANT,
) -> dict[str, Any]:
    """Create-or-replace the writing a node holds — its SLOT on the documents branch.

    The graph's selection pane posts a node and its text. Under the local domain log the
    writing is a slot: an ordinary node on the reserved ``documents`` branch, whose title
    is what the document is called and whose ADDRESS is the document's filename. The node
    denotes it through a cell in its own definition row.

    It landed at ``note_<lcl_id>`` until 2026-08-20 — the association carried in the
    filename. Both conventions were live for one day; this is now the only one, and the
    ``note_`` half is gone from the reader, the re-key and the name gate alike.

    One action, both prices, honestly: absent MINTS the slot and creates the document on
    the efficient path; present replaces through :func:`save_note`, whose archetype-covers
    check and name guard apply unchanged.

    **Nothing is minted for a text that will be refused.** The lines are judged against
    the archetype before a slot is made for them. Until 2026-12-09 the slot was minted
    first, so a store with no ``text_note`` archetype (every store a laptop makes, today)
    answered a refusal and kept an empty document on the node all the same.

    **Whose sandbox** is the store's own order: the msn named; else the one instance that
    holds a sandbox of that name; else, among several, the instance in scope. With nothing
    to say which of several, the refusal is the one every write verb gives.

    A node the sandbox's lcl does not DEFINE is refused — a writing filed under an
    undefined id would be organization by typo.

    ``option`` writes an ANSWER: a slot titled ``<node> <option>``. An option is a
    document rather than a child node because a node holding a writing takes no children
    (the leaf rule), so a node that posed its question in a writing could not own
    ``yes``/``no`` NODES — it owns ``yes``/``no`` writings.
    """
    from micyte.core import archetypes as arc
    from micyte.engine.local_domain.notes import (
        checked_lines,
        lines_as_rows,
        save_note,
        scoped,
    )
    from micyte.tools.note_books import NOTE_ARCHETYPE

    sandbox, node = as_text(sandbox_id), as_text(node)
    if not sandbox:
        return _err("no sandbox selected; a note has to be written in someone's shelf")
    if not node:
        return _err("a node note needs the node it is about")
    lines, refused = checked_lines(text)
    if refused:
        return _err(refused)

    msn = _owner_of(store, sandbox=sandbox, msn_id=as_text(msn_id), tenant_id=tenant_id)
    if not msn:
        holders = len(store.sandbox_holders(tenant_id=tenant_id, sandbox=sandbox))
        return _several_hold(sandbox, holders) if holders > 1 else _no_local_domain(sandbox)
    # The agreement the loader makes with the anchor is made here too. Minting a slot loads
    # the sandbox, and replacing a writing hands on to `save_note`, and each of them asks. A
    # node whose slot holds no document yet is written on below by neither.
    problem = _agree_with_anchor(store, sandbox=sandbox, msn_id=msn, tenant_id=tenant_id)
    if problem:
        return _err(problem)

    with scoped(msn):
        if node not in _defined_lcl_nodes(store, tenant_id=tenant_id, sandbox=sandbox):
            return _err(f"{node!r} is not a node this sandbox's lcl defines")

        chosen = _ld.option_slug(option)
        if as_text(option) and not chosen:
            return _err(f"{option!r} has nothing storable in it — an option is named with "
                        "letters and digits")
        name, title, refusal = _slot_for(
            store, sandbox=sandbox, msn=msn, node=node, option=chosen,
            tenant_id=tenant_id)
        if refusal:
            return refusal

        def spelled() -> tuple[list[AuthoritativeDatumDocumentRow], str]:
            """The text as this sandbox's rows, or why it cannot be spelled here."""
            library = store.read_documents_by_sandbox(
                tenant_id=tenant_id, sandbox=arc.ARCHETYPE_SANDBOX)
            return lines_as_rows(
                lines, sandbox=sandbox, msn_id=msn, registry=arc.registry_for(library))

        if not name:
            # The text is judged BEFORE the slot it would go on is made.
            _rows, refused = spelled()
            if refused:
                return _err(refused)
            made = create_document(
                store, sandbox_id=sandbox, title=title, kind="text", msn_id=msn,
                **({} if chosen else {"node": node}))
            if not made.get("ok"):
                return made
            name = as_text(made.get("slot"))
        existing = store.document_id_for(
            tenant_id=tenant_id, sandbox=sandbox, name=name, msn_id=msn)
        if existing:
            return save_note(
                store, sandbox_id=sandbox, msn_id=msn, name=name, text=text,
                tenant_id=tenant_id)

        rows, refused = spelled()
        if refused:
            return _err(refused)

        # BOTH closure variables bound as defaults — the install runtime's B023 lesson.
        def build(version: str, doc_name: str = name) -> AuthoritativeDatumDocument:
            return AuthoritativeDatumDocument(
                document_id=format_canonical_document_id(
                    prefix="lv", msn_id=msn, sandbox=sandbox, name=doc_name,
                    version_hash=version),
                source_kind="sandbox_source", document_name=f"{doc_name}.json",
                relative_path=f"{sandbox}/{doc_name}.json", canonical_name=doc_name,
                tool_id=sandbox, is_anchor=False,
                rows=tuple(rows),
                document_metadata={"archetype": NOTE_ARCHETYPE},
            )

        from micyte.core.mss.datum_identity import compute_mss_hash

        draft = build("0" * 64)
        document = build(
            compute_mss_hash(draft)["version_hash"].removeprefix("sha256:"))
        try:
            result = store.create_document_rows(tenant_id=tenant_id, document=document)
        except ValueError as exc:
            return _err(str(exc))
    return {"ok": True, "name": name, "node": node, "option": chosen,
            "document_id": result["document_id"], "lines": len(lines)}


__all__ = [
    "DOCUMENT_KINDS",
    "TITLE_CHARS",
    "attach_document",
    "bring_glyphs",
    "create_document",
    "declare_tree_source",
    "detach_document",
    "file_artifact",
    "file_artifacts",
    "file_document",
    "ground_bio_field",
    "ground_color_fields",
    "ground_monogram_field",
    "ground_yes_no_fields",
    "grow_vocabulary",
    "may_file",
    "name_sandbox",
    "reworn_tree",
    "save_node_note",
    "set_node_icon",
]
