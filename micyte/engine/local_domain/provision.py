"""Provision a local domain WHOLE: its base structure, the glyphs it wears, the anchor
that denotes it.

The ONE thing every creator of a sandbox calls, so that an installer, an instance
provisioner and a bootstrap script cannot assemble the pieces three slightly different ways
(which is how ten sandboxes once came to hold a ``glyphs`` branch with nothing under it and
every node bare). It lived in a host until 2026-12-09; it is here so that a store the package
makes on one machine gives a sandbox the same tree a hosted one gets.

## The three writes, in the order they must land

1. **The glyph documents.** Copied out of the glyph library under the slots the seed gives
   them (``1-1-1-1`` … ``1-1-1-11``): COPIED, not referenced, because a glyph's rows cite only
   its own anchor's abstractions, which every anchor carries by logical name, so the copy
   reads correctly here and the sandbox keeps drawing if the library is unreachable.
   BEFORE the log, because the log's rows wear them: a default glyph that does not exist is
   a dangling reference written into every node at once.
2. **The log**, ``instance_baseline.seeded_local_domain_rows``: the base structure, every
   row wearing a glyph, the authority sources pinned by the hashes the library holds NOW.
3. **The anchor**, recompiled to denote exactly the seed. A copied anchor denotes the tree it
   was copied from until this write.

An anchor that carries NO local-domain chain is GROUNDED first: given the magnitude, the
space and the two fields a local domain is written in (``samras_deps.grounded_anchor_rows``).
Everything is resolved before anything is written (:func:`prepare_local_domain`), so an
anchor that cannot be grounded, or cannot be recompiled, leaves nothing behind.

## Two ways to land them

:func:`provision_local_domain` writes the three through the store's doors, in that order, for
a sandbox whose anchor is already stored. :func:`prepare_local_domain` returns the same three
unwritten, for a caller that commits them in a transaction of its own with whatever else it
is making (a store's first documents; a new sandbox and the tree that numbers it).

## The libraries

The glyphs come from the one sandbox that holds them (``glyph_library``). A host that knows
WHOSE it is says so (``glyph_owner``): the read is then that instance's and nobody else's.
Unnamed, the library is read by its sandbox name, which a store answers only while one
instance holds it. A store with no library seeds every slot empty and SAYS so in its notes,
rather than refusing a sandbox its structure; a drawing that arrives later fills the slot
that was always its own.

The library sandbox itself is never dressed from itself: a bundle for it carries no glyph
documents, and its slots stay unfilled until the library's own seed fills them.

## What it refuses

A namespace no marker of which reads as a type (the seed raises by name); an anchor with no
unit to count a magnitude in. Whether the sandbox already holds a local domain is the
caller's to ask: finishing a half-made sandbox is an installer's job, not this module's.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from micyte.agro.doc_lib import TENANT
from micyte.core import archetypes as arc
from micyte.core import instance_baseline as baseline
from micyte.core.datum_ops import archetype_class as ac
from micyte.core.datum_ops import field_registry as fr
from micyte.core.datum_ops import glyph_library
from micyte.core.datum_ops import local_domain as ld
from micyte.core.datum_ops.samras_deps import grounded_anchor_rows
from micyte.core.document_naming import (
    format_canonical_document_id,
    parse_canonical_document_id,
)
from micyte.core.instance_scope import use_instance
from micyte.core.instances import prettify_token
from micyte.core.mss import compute_mss_hash
from micyte.engine.write_kernel import recompiled_anchor

#: The sandbox the glyphs come from.
GLYPH_SANDBOX = glyph_library.LIBRARY_SANDBOX
#: The documents every sandbox's ``sources`` branch pins on creation: the convention it
#: follows and the log it keeps, as the archetype library declares them. A pin has to name
#: what exists, so these are the names the library files them under.
AUTHORITY_SOURCES: tuple[str, ...] = ("anchor", "local_domain_log", "lcl_domain")


def library_convention(store: Any) -> Any:
    """The CONVENTION every new tree is seeded from: read off the archetype library's own
    ``lcl_domain``, or the code's constants when the store holds no library yet (a first
    store; a bootstrap). Returned with its ``source`` naming the document, so a seed can say
    what it was made from."""
    from micyte.core.datum_ops import local_domain_convention as ldc

    documents = list(store.read_documents_by_sandbox(
        tenant_id=TENANT, sandbox=arc.ARCHETYPE_SANDBOX))
    tree = next((d for d in documents if d.canonical_name in baseline.LOCAL_DOMAIN_NAMES), None)
    if tree is None:
        return ldc.from_constants()
    try:
        log = ld.read_log(tree)
    except Exception:                                   # a library tree in the legacy shape
        return ldc.from_constants()
    if not getattr(log, "canonical", False):
        return ldc.from_constants()
    return ldc.from_log(log, source=str(tree.document_id))


@dataclass(frozen=True)
class SeedBundle:
    """Everything a new local domain is made of, resolved and not yet written."""

    rows: tuple[Any, ...]
    #: ``{slot: document}``: the glyph drawings, re-keyed under the target sandbox.
    glyph_documents: dict[str, Any] = field(default_factory=dict)
    sources: tuple[tuple[str, str], ...] = ()
    classes: dict[str, tuple[str, ...]] = field(default_factory=dict)
    notes: tuple[str, ...] = ()


@dataclass(frozen=True)
class Prepared:
    """A local domain resolved WHOLE and not yet written: the three writes, in order."""

    #: ``{slot: document}``, to be created first.
    glyph_documents: dict[str, Any]
    #: The caller's ``lcl_domain`` document, holding the seeded rows; created second.
    log_document: Any
    #: The anchor, grounded if it had to be and recompiled to denote the seed; written last.
    anchor: Any
    #: The id the anchor was handed in under: what the anchor write replaces, when stored.
    replaces: str
    #: The rows the anchor had to be given before it could denote anything.
    grounded: tuple[str, ...]
    bundle: SeedBundle

    def documents(self) -> tuple[Any, ...]:
        """Every document, in the order the writes must land."""
        return (*self.glyph_documents.values(), self.log_document, self.anchor)


# --------------------------------------------------------------------------- libraries


def library_glyphs(store: Any, *, glyph_owner: str = "") -> dict[str, Any]:
    """``{title: document}`` for every drawing the glyph library holds, by title.

    Read by the package's one reader of the library (``glyph_library``), which the node
    card's picker and the import door read too. ``glyph_owner`` is the instance that holds
    the library, where the caller knows it: the read is then asked of that instance, as that
    instance. ``{}`` when the library is unreachable: the caller then seeds slots with
    nothing behind them and SAYS so, rather than refusing a sandbox its structure.
    """
    if not glyph_owner:
        return glyph_library.library_glyphs(store, tenant_id=TENANT)
    with use_instance(glyph_owner):
        return glyph_library.library_glyphs(store, tenant_id=TENANT, msn_id=glyph_owner)


def library_sources(store: Any) -> tuple[tuple[str, str], ...]:
    """``((title, hash), …)`` for the authority documents a new sandbox pins.

    The title is ``<msn>.<sandbox>_<name>`` and the hash is the document's CURRENT version
    hash, read off its canonical id, so a pin says what the library held the day the sandbox
    was made, which is exactly what a pin is for.
    """
    documents = list(store.read_documents_by_sandbox(
        tenant_id=TENANT, sandbox=arc.ARCHETYPE_SANDBOX))
    by_name = {d.canonical_name: d for d in documents}
    out: list[tuple[str, str]] = []
    for name in AUTHORITY_SOURCES:
        document = by_name.get(name)
        if document is None:
            continue
        parsed = parse_canonical_document_id(str(document.document_id))
        # `<msn>.<sandbox>_<name>`: the msn says WHOSE, and the rest is the spelling the
        # sources resolver already splits (`registrar_lcl_domain` -> registrar, lcl_domain).
        # A bare `<msn>.anchor` names an anchor every sandbox of that instance holds and
        # resolves to nothing; this one resolves to exactly one document.
        out.append((f"{parsed.msn_id}.{arc.ARCHETYPE_SANDBOX}_{name}", parsed.version_hash))
    return tuple(out)


def class_seed(namespace: str, anchor: Any, library: Any) -> dict[str, tuple[str, ...]]:
    """What the three `classes` vocabularies hold for one sandbox, derived, not typed.

    ``archetypes``  every archetype in the library whose REQUIRED fields this namespace
                    can express: the shapes a datum document created here could be.
    ``datum_types`` the babelette chains this anchor declares: its layer-1 and layer-2
                    rows' own labels, minus the SAMRAS/HOPS structures, which are
                    magnitudes and not types.
    ``events``      the archetypes organised by TIME in the class library: the kinds
                    of dated thing the calendar draws.
    """
    registry = arc.registry_for(library)
    try:
        # ``namespace`` is a NUMBERING, already settled by whoever is making the sandbox,
        # and is read exactly: by name, the instance in scope answered for a sandbox of
        # that name where it keeps one under another numbering.
        writable = fr.writable_fields_in(namespace)
    except KeyError:
        writable = frozenset()
    archetypes = tuple(sorted(
        a.name for a in registry.archetypes
        if writable and set(a.required_fields) <= set(writable)))

    datum_types: list[str] = []
    for row in getattr(anchor, "rows", ()) or ():
        address = str(getattr(row, "datum_address", ""))
        if not (address.startswith("1-1-") or address.startswith("2-1-")):
            continue
        raw = getattr(row, "raw", None)
        label = (str(raw[1][0]) if isinstance(raw, list) and len(raw) > 1
                 and isinstance(raw[1], list) and raw[1] else "")
        if not label or label.endswith("-SAMRAS") or label.startswith("HOPS-"):
            continue
        if label not in datum_types:
            datum_types.append(label)

    classes, _problems = ac.load_classes(library)
    events = tuple(sorted(
        a.name for a in registry.archetypes
        if classes.organizer_of(a.name) == "time"))
    return {"archetypes": archetypes, "datum_types": tuple(datum_types), "events": events}


# --------------------------------------------------------------------------- the bundle


def rekeyed_glyph(glyph: Any, *, msn: str, sandbox: str, slot: str) -> Any:
    """The library's drawing, under the target sandbox's slot name and a fresh hash."""
    def keyed(version: str) -> Any:
        return dataclasses.replace(
            glyph,
            document_id=format_canonical_document_id(
                prefix="lv", msn_id=msn, sandbox=sandbox, name=slot, version_hash=version),
            document_name=f"{slot}.json", relative_path=f"{sandbox}/{slot}.json",
            canonical_name=slot, tool_id=sandbox,
            document_metadata={**(glyph.document_metadata or {}),
                               "imported_from": f"{GLYPH_SANDBOX}/{glyph.canonical_name}"})
    draft = keyed("0" * 64)
    return keyed(compute_mss_hash(draft)["version_hash"].removeprefix("sha256:"))


def seed_bundle(store: Any, *, msn: str, sandbox: str, namespace: str,
                anchor: Any = None, glyph_owner: str = "") -> SeedBundle:
    """Resolve everything a new local domain needs against the libraries, write nothing.

    Raises ``ValueError`` (by name) for a namespace no marker of which reads as a type:
    the seed's own refusal, passed through.
    """
    notes: list[str] = []
    is_library = sandbox == GLYPH_SANDBOX and msn == (glyph_owner or msn)
    library = {} if is_library else library_glyphs(store, glyph_owner=glyph_owner)
    if is_library:
        notes.append("this IS the glyph library; its slots are filled by its own seed")
    convention = library_convention(store)
    # The glyphs the CONVENTION's tree holds (the canonical eleven first, then what it
    # dresses its classes in), so a new tree is born wearing what an old one is brought up
    # to. Each is filed with its drawing; one the library lacks is an empty slot.
    seeded = tuple(convention.glyphs) or ld.CANONICAL_GLYPHS
    titles = tuple(t for t in seeded if t in library)
    missing = tuple(t for t in seeded if t not in library)
    if missing and not is_library:
        notes.append("glyphs not in the library, seeded as empty slots: " + ", ".join(missing))
    # Every canonical slot is SEEDED whether or not its drawing is here, so the slot
    # numbering is the same in every sandbox and a drawing that arrives later fills the
    # slot that was always its own.
    sources = library_sources(store)
    if not sources:
        notes.append("no authority documents found; the sources branch is seeded empty")
    archetype_library = list(store.read_documents_by_sandbox(
        tenant_id=TENANT, sandbox=arc.ARCHETYPE_SANDBOX))
    classes = (class_seed(namespace, anchor, archetype_library)
               if anchor is not None else {})
    if convention.source != "constants":
        notes.append(f"convention read from {convention.source}")
    # The sandbox's own node (1-1-5) is born titled for the sandbox and wearing its face:
    # its own mark, else the sandbox mark, else the default circle, of what the library
    # draws. A title and a face the person then changes on the node itself.
    face = ld.sandbox_glyph(sandbox, library)
    rows = baseline.seeded_local_domain_rows(
        namespace, glyphs=seeded, sources=sources, wear_from=tuple(library),
        classes=classes, convention=convention,
        identity=(prettify_token(sandbox), face))
    log = ld.read_log(type("Doc", (), {"rows": rows})())
    glyph_documents = {
        log.glyph_slot(title): rekeyed_glyph(
            library[title], msn=msn, sandbox=sandbox, slot=log.glyph_slot(title))
        for title in dict.fromkeys((*titles, *(e.label for e in log.icons().values())))
        if title in library and log.glyph_slot(title)
    }
    return SeedBundle(rows=tuple(rows), glyph_documents=glyph_documents,
                      sources=sources, classes=classes, notes=tuple(notes))


# --------------------------------------------------------------------------- the anchor


def grounded_anchor(anchor: Any, *, namespace: str) -> tuple[Any, tuple[str, ...]]:
    """``(anchor, added)``: the anchor able to hold a local domain, and what that took.

    The SAME document with the chain's rows added, under the id it already has. It is not
    minted here, because the one anchor write replaces the stored id with the recompiled
    result and a second id in between would be a document nothing holds. An anchor that
    already carries the chain comes back as the object it was, with ``added`` empty.
    """
    rows, added = grounded_anchor_rows(anchor, namespace=namespace)
    if not added:
        return anchor, ()
    return dataclasses.replace(anchor, rows=tuple(rows)), added


def grounded_for_an_instance(anchor: Any, *, namespace: str) -> tuple[Any, tuple[str, ...]]:
    """``(anchor, added)``: a core sandbox's anchor able to hold its INSTANCE's tree, and
    what that took.

    An instance's own tree is its core sandbox's local domain with one branch more, and
    the rows beneath that branch are written with seven fields
    (``micyte.domains.system_tree.rows.FIELDS``). An anchor made from the base types all
    seven. An older one types the ones its numbering always had, so two things are added,
    and only what is missing:

    - what a local domain needs of any anchor (:func:`grounded_anchor`: the tree's
      structure, a node's field, a pin's hash);
    - each remaining field the anchor holds no row for, with the chain the base types it
      by (``micyte.core.msl.grounded``), at the address ``namespace`` keeps the field at.

    A field the anchor already types is left as the anchor types it. The same document,
    under the id it already has; ``added`` is empty for an anchor that needed nothing, and
    that anchor comes back as the object it was. Raises (``InvalidSamrasStructure``,
    ``micyte.core.msl.BaseError``) when the anchor cannot be grounded, naming why."""
    from micyte.core import msl
    from micyte.domains.system_tree.rows import FIELDS

    rows, added = grounded_anchor_rows(anchor, namespace=namespace)
    held = {str(getattr(row, "datum_address", "")) for row in rows}
    as_the_base_names = {mine: theirs for theirs, mine in fr.MSL_FIELD_NAMES.items()}
    wanted = {}
    for name in FIELDS:
        address = fr.address_in(namespace, name)
        if address not in held:
            wanted[as_the_base_names.get(name, name)] = address
    rows, more = msl.grounded(msl.load_base(), rows, wanted)
    if not added and not more:
        return anchor, ()
    return dataclasses.replace(anchor, rows=tuple(rows)), (*added, *more)


# --------------------------------------------------------------------------- the write


def prepare_local_domain(
    store: Any, *, msn: str, sandbox: str, namespace: str,
    anchor: Any, build_document: Callable[[tuple[Any, ...]], Any], glyph_owner: str = "",
) -> Prepared:
    """Resolve the three writes and write none of them.

    ``build_document`` turns the seeded rows into the caller's ``lcl_domain`` document: the
    caller decides the id and the metadata the same way it decides them for every other
    document it makes; this module owns what the tree holds and the anchor that denotes it.

    The order is the order of the refusals. FIRST the grounding: an anchor that cannot be
    grounded raises here. The classes are read off the grounded anchor, so the seed describes
    the anchor that will be stored, not the one that was. LAST the recompile, which needs the
    seed's nodes.
    """
    replaces = str(anchor.document_id)
    anchor, grounded = grounded_anchor(anchor, namespace=namespace)
    bundle = seed_bundle(store, msn=msn, sandbox=sandbox, namespace=namespace,
                         anchor=anchor, glyph_owner=glyph_owner)
    log_document = build_document(bundle.rows)
    with use_instance(msn):
        recompiled, _ = recompiled_anchor(anchor, baseline.seeded_node_set(bundle.rows))
    return Prepared(glyph_documents=dict(bundle.glyph_documents), log_document=log_document,
                    anchor=recompiled, replaces=replaces, grounded=tuple(grounded),
                    bundle=bundle)


def provision_local_domain(
    store: Any, *, msn: str, sandbox: str, namespace: str,
    anchor: Any, build_document: Callable[[tuple[Any, ...]], Any], glyph_owner: str = "",
) -> dict[str, Any]:
    """Write the bundle: the glyphs, then the log, then the anchor that denotes it.

    For a sandbox whose anchor is already stored (``anchor`` is that document). Returns what
    it wrote, and the notes the resolver left (a library it could not reach, a namespace
    that cannot carry a hash). ``grounded`` names the rows the anchor had to be given before
    it could denote anything; empty for an anchor that already carried them.
    """
    prepared = prepare_local_domain(
        store, msn=msn, sandbox=sandbox, namespace=namespace, anchor=anchor,
        build_document=build_document, glyph_owner=glyph_owner)
    bundle = prepared.bundle
    written: list[str] = []
    with use_instance(msn):
        for slot, document in prepared.glyph_documents.items():
            store.create_document_rows(tenant_id=TENANT, document=document)
            written.append(slot)
        store.create_document_rows(tenant_id=TENANT, document=prepared.log_document)
        written.append(str(prepared.log_document.canonical_name))
        # Every door above keeps the `documents` index in its own transaction: the
        # anchor's row stays under the row id it had, stamped with this write's clock,
        # with the persisted projection edited in place. Nothing writes that row after the
        # door: a second writer of it once moved the anchor to the end of the catalog
        # order and cost every reader after it a whole-projection rebuild.
        #
        # The sandbox's node in its instance's own tree is minted in this write, where the
        # instance keeps one (``.keeping``): a sandbox its instance does not number is a
        # state nothing later would report.
        from micyte.engine.local_domain import keeping

        store.replace_documents_efficient(
            tenant_id=TENANT, replacements=keeping.ride(
                store, [(prepared.replaces, prepared.anchor)],
                [keeping.Made(msn, sandbox)]))
        own_name = str(prepared.anchor.document_id).split(".")[3]
    return {"ok": True, "written": written, "glyphs": len(bundle.glyph_documents),
            "sources": len(bundle.sources),
            "classes": {k: len(v) for k, v in bundle.classes.items()},
            "notes": list(bundle.notes), "anchor": own_name,
            "grounded": list(prepared.grounded)}


__all__ = [
    "AUTHORITY_SOURCES",
    "GLYPH_SANDBOX",
    "Prepared",
    "SeedBundle",
    "class_seed",
    "grounded_anchor",
    "grounded_for_an_instance",
    "library_convention",
    "library_glyphs",
    "library_sources",
    "prepare_local_domain",
    "provision_local_domain",
    "rekeyed_glyph",
    "seed_bundle",
]
