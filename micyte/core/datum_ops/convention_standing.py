"""Where every tree stands against the local domain convention — the READ half.

TASK-2026-09-11-001 P4. In the published package rather than beside the apply verb,
because the `convention` surface and the `convention` channel draw it and a tool in the
package cannot reach the host's runtime (`micyte` imports no part of `fnd_app`). The
WRITE half — `apply_convention`, which needs the tree writers — is
`fnd_app/instances/_shared/runtime/convention_runtime.py`, and it imports this.

The archetype library's own `lcl_domain` states the convention
(:mod:`local_domain_convention`); every tree pins it in its sources branch as
``<msn>.archetype_lcl_domain``. A pin is a declaration with a hash, so the verdict is the
sources resolver's own: FRESH when the pinned hash is the library tree's current version,
STALE when the library moved, UNPINNED when the tree never declared it, UNVERIFIABLE when
the tree's namespace cannot carry a hash cell (the glyph and taxonomy libraries) — that
last one reported, never counted as behind, as the seed's own rule reads such a source.
Cheap: one document read per tree from its own semantics row, never the catalog.
"""

from __future__ import annotations

from typing import Any

from micyte.core.document_naming import parse_canonical_document_id
from micyte.engine import Engine, as_engine

from . import local_domain as _ld
from . import local_domain_convention as ldc
from .datum_resolve import as_text

TENANT = "fnd"
FRESH, STALE, UNPINNED, LIBRARY = "fresh", "stale", "unpinned", "library"
#: A pin the tree carries WITHOUT a hash: its namespace cannot express the hash cell (the
#: glyph and taxonomy libraries), so the seed wrote the pin bare — reported, never
#: counted as behind, exactly as the seed's own rule reads such a source.
UNVERIFIABLE = "unverifiable"
BEHIND = (STALE, UNPINNED)
#: The library's own tree STATES the convention every other tree pins, so while it and the
#: code's bootstrap disagree, every tree's FRESH answers a narrower question than a reader
#: asks: each is faithfully carrying the library, and the library is not what the code
#: says. `disagreements` is SYMMETRIC by design — either side may hold what the other
#: lacks, and both are faults, because a fresh store seeds from the constants while a live
#: one seeds from the library. So the word names the CONDITION and never guesses the
#: direction; `agrees_with_constants` names it by field.
#: Measured 2026-10-28: `contact_status` joined the bootstrap on 10-27, the library never
#: took it, 27 of 27 trees lacked the vocabulary and every stage write was refused — while
#: this summary read `fresh` and the per-sandbox apply answered `fresh, nothing to do`.
#: The disagreements had been computed here since 2026-09-11; being computed is not being
#: reported.
LIBRARY_DISAGREES = "library_disagrees"


def library_tree(store: Any) -> Any | None:
    """The archetype library's own `lcl_domain` document, or ``None``."""
    from micyte.core import archetypes as arc
    from micyte.core import instance_baseline as baseline

    documents = list(store.read_documents_by_sandbox(
        tenant_id=TENANT, sandbox=arc.ARCHETYPE_SANDBOX))
    return next((d for d in documents if d.canonical_name in baseline.LOCAL_DOMAIN_NAMES), None)


def pin_title(tree: Any) -> str:
    """``<msn>.archetype_lcl_domain`` — the spelling the sources resolver splits."""
    from micyte.core import archetypes as arc

    parsed = parse_canonical_document_id(str(tree.document_id))
    return f"{parsed.msn_id}.{arc.ARCHETYPE_SANDBOX}_{parsed.name}"


def _every_tree(store: Any) -> list[tuple[str, str, str]]:
    """``[(msn, sandbox, document_id)]`` for every local domain the index names."""
    from micyte.core import instance_baseline as baseline

    with store._connect() as connection:
        rows = connection.execute(
            "SELECT msn_id, sandbox, document_id, name FROM documents WHERE tenant_id = ? "
            "ORDER BY msn_id, sandbox", (TENANT,)).fetchall()
    return [(as_text(r["msn_id"]), as_text(r["sandbox"]), as_text(r["document_id"]))
            for r in rows if as_text(r["name"]) in baseline.LOCAL_DOMAIN_NAMES]


def _pin_of(log: Any, title: str) -> tuple[str, str]:
    """``(slot, recorded hash)`` of the pin titled ``title`` on ``log``, or ``("", "")``."""
    for slot, entry in log.sources().items():
        if as_text(entry.label) == title:
            return slot, as_text(getattr(entry, "hash", ""))
    return "", ""


def convention_status(engine: Engine, *, sandbox: str = "", msn: str = "") -> dict[str, Any]:
    """Every tree's verdict against the library's tree, cheaply — one document read per
    tree from its own semantics row, never the catalog."""
    engine = as_engine(engine)
    from micyte.core import archetypes as arc

    store = engine.store
    tree = library_tree(store)
    if tree is None:
        return {"ok": False, "error": "this store holds no archetype library tree", "trees": []}
    current = parse_canonical_document_id(str(tree.document_id)).version_hash
    title = pin_title(tree)
    convention = ldc.from_log(_ld.read_log(tree), source=str(tree.document_id))
    expected = ldc.from_constants()
    library = drawable(store)
    trees: list[dict[str, Any]] = []
    for tree_msn, tree_sandbox, document_id in _every_tree(store):
        if sandbox and tree_sandbox != sandbox:
            continue
        if msn and tree_msn != msn:
            continue
        if document_id == str(tree.document_id):
            trees.append({"msn": tree_msn, "sandbox": tree_sandbox, "verdict": LIBRARY,
                          "pinned": current, "slot": "",
                          "wants": _wants(_ld.read_log(tree), expected, library=library,
                                          sandbox=tree_sandbox)})
            continue
        document = store.read_authoritative_document(
            tenant_id=TENANT, document_id=document_id, allow_catalog_fallback=False)
        if document is None:
            trees.append({"msn": tree_msn, "sandbox": tree_sandbox, "verdict": "unreadable",
                          "pinned": "", "slot": ""})
            continue
        try:
            log = _ld.read_log(document)
        except Exception as exc:
            trees.append({"msn": tree_msn, "sandbox": tree_sandbox, "verdict": "unreadable",
                          "pinned": "", "slot": "", "why": str(exc)})
            continue
        slot, pinned = _pin_of(log, title)
        verdict = (UNPINNED if not slot else UNVERIFIABLE if not pinned
                   else FRESH if pinned == current else STALE)
        wants = _wants(log, convention, library=library, sandbox=tree_sandbox)
        if verdict in (UNVERIFIABLE, FRESH) and wants:
            # Behind on what it CAN be measured on. A pin that is current says the tree has
            # seen the library's latest; a node the CODE requires (the sandbox's own,
            # 2026-11-24) is not the library's to move, so a fresh pin missing one is behind.
            verdict = STALE
        trees.append({"msn": tree_msn, "sandbox": tree_sandbox, "verdict": verdict,
                      "pinned": pinned, "slot": slot, "wants": wants})
    counts = {}
    for t in trees:
        counts[t["verdict"]] = counts.get(t["verdict"], 0) + 1
    # What the store can DRAW: the library tree's own glyphs and the glyph library's. A
    # glyph the code names that neither holds is a drawing to seed, said as such.
    can_draw = {*library, *(as_text(e.label) for e in _ld.read_log(tree).icons().values())}
    disagrees = ldc.disagreements(convention, expected, drawable=can_draw)
    return {
        "ok": True, "library": str(tree.document_id), "current": current, "pin_title": title,
        "sandbox": arc.ARCHETYPE_SANDBOX, "convention": convention.to_dict(),
        "agrees_with_constants": disagrees,
        "undrawable": ldc.undrawable(expected, can_draw),
        "trees": trees, "counts": counts,
        "summary": _summary(trees, disagreements=len(disagrees)),
    }


def _summary(trees: list[dict[str, Any]], *, disagreements: int) -> str:
    """One word for the whole store: the LIBRARY's standing first, then the trees'.

    A tree's verdict is measured against the library, so while the library and the code
    disagree the trees' own count cannot be read as all-clear. BOTH are reported when both
    hold, because bringing the library up is what makes every tree stale — a reader shown
    only the first word would read that second, expected state as a regression.
    """
    behind = sum(1 for t in trees if t["verdict"] in BEHIND)
    if disagreements:
        word = f"{LIBRARY_DISAGREES}({disagreements})"
        return word if not behind else f"{word}+{STALE}({behind})"
    return FRESH if not behind else f"{STALE}({behind})"


def drawable(store: Any) -> frozenset[str]:
    """The glyph TITLES (as the library keys them) the glyph library can lend a tree."""
    from .glyph_library import library_glyphs

    return frozenset(library_glyphs(store))


def wearable(log: Any, title: str, library: frozenset[str]) -> bool:
    """Whether ``log`` can wear the glyph titled ``title``: it holds one, or the library can
    lend it. A glyph neither has is not a change anybody can make, so it is not WANTED —
    the rule that keeps a store whose library lacks the drawing from reading as behind for
    ever."""
    from .glyph_library import title_key

    return bool(log.glyph_slot(title)) or title_key(title) in library


def dress(log: Any, convention: ldc.Convention,
          library: frozenset[str] = frozenset(), *, sandbox: str = "") -> dict[str, str]:
    """``{node: the glyph title it should wear}`` — the structural nodes by role, then every
    class still in a generic mark (`class_dress`), the filed nodes, and the face of
    ``sandbox``'s own node — limited to what the tree can wear."""
    glyph_title = {slot: as_text(e.label) for slot, e in log.icons().items()}
    out: dict[str, str] = {}
    for role, node in _structural_nodes(log).items():
        wanted = convention.structural_glyphs.get(role, "")
        if wanted and glyph_title.get(log.icon_of(node), "") != wanted:
            out[node] = wanted
    out.update(ldc.class_dress(log, convention))
    for node, title in (*member_dress(log, convention, library).items(),
                        *identity_dress(log, convention, sandbox=sandbox,
                                        library=library).items()):
        out.setdefault(node, title)
    return {node: title for node, title in out.items() if wearable(log, title, library)}


def identity_dress(log: Any, convention: ldc.Convention, *, sandbox: str = "",
                   library: frozenset[str] = frozenset()) -> dict[str, str]:
    """``{the sandbox's own node: its face}`` while that node wears nothing, the default or
    the sandbox mark — the face a sandbox has until somebody gives it one: its own mark where
    it has one the tree can wear (`local_domain.SANDBOX_GLYPHS`, 2026-11-30), else the sandbox
    mark (`SANDBOX_GLYPH`, 2026-11-29). A glyph somebody chose stays."""
    node = log.sandbox_node
    if not node:
        return {}
    now = as_text(getattr(log.icons().get(log.icon_of(node)), "label", ""))
    if now and now not in (convention.default_glyph, _ld.SANDBOX_GLYPH):
        return {}
    own = _ld.SANDBOX_GLYPHS.get(as_text(sandbox).strip(), "")
    wanted = own if own and wearable(log, own, library) else _ld.SANDBOX_GLYPH
    return {node: wanted} if now != wanted else {}


#: What a pin or a filed file wore before its branch had a mark of its own to lend it: the
#: writers gave a pin the link and a file its kind's own drawing or the document
#: (`micyte.engine.documents.write`). A member still wearing one is wearing the writer's old
#: word.
MEMBER_GENERIC = frozenset({"link", "document", "square", "image", "record", "video", "memo"})


def member_dress(log: Any, convention: ldc.Convention,
                 library: frozenset[str] = frozenset()) -> dict[str, str]:
    """``{node: glyph title}`` for every node FILED under a structural branch that still
    wears a generic mark: a file wears what its artifact kind wears (2026-11-26, the
    hexagon), and a source pin the member mark `sources` lends it (the silcrow, under the
    books since 2026-11-30). The mark is the convention's, not whatever the branch wears
    today, so one apply dresses the branch and its members together. A mark somebody chose
    is left on the node."""
    titles = {slot: as_text(entry.label) for slot, entry in log.icons().items()}
    generic = {*MEMBER_GENERIC, convention.default_glyph}
    branches = [("sources", log.source_root)]
    branches += [(as_text(entry.label), node) for node, entry in log.artifact_kinds().items()]
    out: dict[str, str] = {}
    for role, branch in branches:
        mark = convention.member_glyphs.get(role) or convention.structural_glyphs.get(role, "")
        if not (branch and mark):
            continue
        for node in _descendants(log, branch):
            # A pin naming an ARCHETYPE wears the type it defines (2026-11-29); the surface
            # draws it in corner brackets. Every other pin and every file wears the branch's,
            # and so does an archetype pin whose type's glyph this tree cannot wear yet.
            named = ldc.pinned_archetype(log.label_of(node)) if role == "sources" else ""
            typed = ldc.type_glyph(named, convention) if named else ""
            wanted = typed if typed and wearable(log, typed, library) else mark
            now = titles.get(log.icon_of(node), "")
            was = {mark, _was(log, branch, titles)} if named else {_was(log, branch, titles)}
            if now != wanted and (not now or now in generic or now in was):
                out[node] = wanted
    return out


def _was(log: Any, branch: str, titles: dict[str, str]) -> str:
    """What ``branch`` wears now — a member wearing its parent's present mark is generic too."""
    return titles.get(log.icon_of(branch), "")


def _descendants(log: Any, node: str) -> list[str]:
    out: list[str] = []
    for child in log.children_of(node):
        out += [child, *_descendants(log, child)]
    return out


def _wants(log: Any, convention: ldc.Convention, *,
           library: frozenset[str] = frozenset(), sandbox: str = "") -> list[str]:
    """What `apply_convention` would change on ``log``, by name — the dry run's sentence."""
    out: list[str] = []
    if log.meta_root and not log.sandbox_node:
        # Meta's fifth child names the sandbox (`local_domain.SANDBOX_IDENTITY_ORDINAL`).
        out.append(f"mint the sandbox's own node at "
                   f"{log.meta_root}-{_ld.SANDBOX_IDENTITY_ORDINAL}")
    have_kinds = {as_text(e.label) for e in log.artifact_kinds().values()}
    for kind in convention.artifact_kinds:
        if kind not in have_kinds:
            out.append(f"mint artifact kind {kind!r}")
    class_kinds = {as_text(e.label): node for node, e in log.children_of(log.class_root).items()} if log.class_root else {}
    for kind in convention.class_kinds:
        if kind not in class_kinds:
            out.append(f"mint class kind {kind!r}")
            for child in convention.vocabularies.get(kind, ()):
                out.append(f"mint {kind}/{child}")
            continue
        have = {as_text(e.label) for e in log.children_of(class_kinds[kind]).values()}
        for child in convention.vocabularies.get(kind, ()):
            if child not in have:
                out.append(f"mint {kind}/{child}")
    glyph_title = {slot: as_text(e.label) for slot, e in log.icons().items()}
    roles = {node: role for role, node in _structural_nodes(log).items()}
    members = member_dress(log, convention, library)
    classes: list[str] = []
    filed: dict[str, int] = {}
    for node, wanted in dress(log, convention, library, sandbox=sandbox).items():
        now = glyph_title.get(log.icon_of(node), "") or "nothing"
        if node in roles and wanted == convention.structural_glyphs.get(roles[node], ""):
            out.append(f"{roles[node]} wears {now!r}, convention says {wanted!r}")
        elif node == log.sandbox_node:
            out.append(f"the sandbox's own node wears {now!r}, convention says {wanted!r}")
        elif node in members and members[node] == wanted:
            filed[wanted] = filed.get(wanted, 0) + 1
        else:
            classes.append(f"{as_text(log.label_of(node))} {wanted!r}")
    if classes:
        shown = ", ".join(classes[:8]) + (f", and {len(classes) - 8} more" if len(classes) > 8 else "")
        out.append(f"dress {len(classes)} classes in their glyphs: {shown}")
    for wanted, count in filed.items():
        out.append(f"dress {count} filed node{'s' if count != 1 else ''} in {wanted!r}")
    held = set(glyph_title.values())
    imports = sorted({t for t in dress(log, convention, library, sandbox=sandbox).values()
                      if t not in held})
    if imports:
        out.append("bring from the glyph library: " + ", ".join(imports))
    return out


def _structural_nodes(log: Any) -> dict[str, str]:
    """role -> node, for the structural nodes a tree has (by position, as the reader does)."""
    out: dict[str, str] = {}
    for role, node in ((_ld.ROOT_LABEL, log.root), (_ld.META_LABEL, log.meta_root),
                       ("glyphs", log.glyph_root), ("documents", log.document_root),
                       ("sources", log.source_root), ("artifacts", log.artifact_root),
                       (_ld.CLASS_BRANCH_LABEL, log.class_root),
                       (_ld.OBJECT_BRANCH_LABEL, log.object_root)):
        if node:
            out[role] = node
    for slot, ordinal in dict(log.reserved_slots()).items():
        if ordinal == _ld.ANCHOR_SLOT_ORDINAL:
            out["anchor"] = slot
        elif ordinal == _ld.LOG_SLOT_ORDINAL:
            out["local_domain_slot"] = slot
    for node, entry in log.artifact_kinds().items():
        out[as_text(entry.label)] = node
    if log.class_root:
        for node, entry in log.children_of(log.class_root).items():
            out[as_text(entry.label)] = node
    return out



__all__ = [
    "BEHIND", "FRESH", "LIBRARY", "STALE", "UNPINNED", "UNVERIFIABLE",
    "convention_status", "drawable", "dress", "library_tree", "member_dress", "pin_title",
    "wearable",
]
