"""LCL Editor — the node graph as the navigation AND the selection for editing.

One tool, composed from parts that already exist: the ``local_tree`` on the left is the same
:class:`LocalDomainViewer` payload the FARM tab renders, and the right pane is whatever the
SELECTED node can offer. No new container renderer — a ``composite`` of a ``record_table`` and
``record_form`` panes, all of which the shell already paints.

**The right pane is built for the selection and nothing else.** A tree of seventy nodes would
otherwise ship seventy forms on every render, and the four instance containers would each ship
their whole record table. Selection arrives as the ``lcl_node`` surface query, so an unselected
tree costs exactly the tree.

What a node offers follows from what it IS, which the tree already carries (``node_kind`` from
Phase 1, corrected against the corpus in Phase 2) and which the write path enforces again on the
server:

* a **type** can always define a child type, or declare a child RECORD TYPE — a container
  minted with its own VIEW marker plus a field list written into the ``record_spec`` datum
  document, which is how a new kind of record arrives without a code change. It also offers to
  DELETE itself once nothing but record-less nodes sits beneath it, which is what keeps a record
  type declared with the wrong fields from being permanent;
* a **type carrying a VIEW marker** is an instance container, so it also shows its records and a
  form to add one — unless a bespoke route owns that view, in which case the pane says so by
  name rather than offering a form that would be refused;
* an **instance** is a record: its own row is shown beside a form that EDITS it and one that
  DELETES it, and nothing offers to mint beneath it. A record whose view a bespoke route owns is
  shown read-only and says which route edits it. An instance whose content is an
  ``object_profiles`` row rather than a record row — a barn, a tractor, an employee — shows that
  profile and offers the same delete, since an object's node is marked exactly as a record's is;
* an **unmarked** node offers no verb at all, because the corpus has not said what it is.

The form's fields come from :mod:`micyte.core.datum_ops.record_spec` — the same specification
``create_instance`` validates against, so the form cannot offer a field the writer would reject.
That resolution goes through ``specs_for``, so a container the tenant declared gets a real form
built from its own field list exactly as a built-in one does.
"""

from __future__ import annotations

import threading
from collections.abc import Collection
from typing import Any
from urllib.parse import quote

from micyte.core.datum_ops import local_domain as _ld
from micyte.core.datum_ops.datum_resolve import (
    NODE_KIND_INSTANCE,
    NODE_KIND_TYPE,
)
from micyte.core.datum_ops.node_addrs import parent_of
from micyte.core.datum_ops.record_spec import (
    SPEC_DOCUMENT,
    owner_of,
    read_record,
    spec_for,
    specs_for,
)
from micyte.core.instance_baseline import LCL_DOCUMENT
from micyte.core.instance_scope import active_instance_msn
from micyte.engine import Engine, as_engine, engine_handed
from micyte.ports.datum_write_policy import DeclaredWrite
from micyte.ports.tool_package import DocumentRequirement, ToolRequirement
from micyte.state_machine.portal_shell.shell_schemas import (
    WORKBENCH_UI_TOOL_ROUTE,
    sandbox_display_name,
)

from . import _domain_reading as _domain
from ._registry import register
from ._shared.utilities import as_text as _as_text
from ._viewscope import local_domain_document_id
from .local_domain_viewer import LocalDomainViewer, build_record_view
from .note_books import LINE_CHARS as _LINE_CHARS
from .note_books import NOTE_CHAR_BUDGET as _NOTE_CHAR_BUDGET
from .samras_structure_viewer import SamrasStructureViewer

_SCHEMA = "mycite.v2.portal.workbench.tool.lcl_editor.v1"
#: The SAMRAS STRUCTURE the local domain rides. Not the document's name — the two
#: were one constant until 2026-08-20, which is how a document rename would have
#: silently re-pointed a structure lookup.
_LCL_STRUCTURE = "lcl"
_SELECT_PARAM = "lcl_node"
_AGRO_ROUTE = "/portal/api/v2/agro"
_NOTES_ROUTE = "/portal/api/v2/notes"

#: Every door the surface asks, stated once and carried in the payload: the writes it posts,
#: and the one read. The client holds no route of its own: a URL hardcoded in JavaScript is
#: a second declaration of where a write goes, and the register that gates these actions
#: cannot see it.
ROUTES = {
    "create_document": f"{_AGRO_ROUTE}/create_document",
    "attach_document": f"{_AGRO_ROUTE}/attach_document",
    "detach_document": f"{_AGRO_ROUTE}/detach_document",
    "file_artifact": f"{_AGRO_ROUTE}/file_artifact",
    "set_node_icon": f"{_AGRO_ROUTE}/set_node_icon",
    "save_note": f"{_NOTES_ROUTE}/save_note",
    "rename_node": f"{_AGRO_ROUTE}/rename_node",
    "move_node": f"{_AGRO_ROUTE}/move_node",
    "delete_node": f"{_AGRO_ROUTE}/delete_node",
    "insert_node": f"{_AGRO_ROUTE}/insert_node",
    "define_type": f"{_AGRO_ROUTE}/define_type",
    "define_root_type": f"{_AGRO_ROUTE}/define_root_type",
    "save_node_note": f"{_NOTES_ROUTE}/save_node_note",
    # The one READ: the door that answers a document drawn as a panel, which View on a
    # node's card fetches. Named here for the reason the writes are: until 2026-12-24 its
    # address was written in the page's script, so a host that does not serve that door
    # (the local one) drew a View that could only answer "HTTP 404". A host that serves no
    # such door takes this key out of the `routes` it hands the page, and no View is drawn.
    "view_document": "/portal/api/tool-panels",
}


def _writings(engine: Engine, sandbox: str) -> tuple[dict[str, Any], Any, str]:
    """``(writings, log, anchor name)`` — this sandbox's documents on its tree, and how.

    The one read, through the one read model. An empty answer for a missing store is the
    honest shape rather than an error: the tree still renders, and every node simply says
    it holds nothing, which is true.

    The LOG comes back beside the writings because the surface needs both and they are one
    read of one document: which slots exist, what they are titled, and which nodes point at
    them. A sandbox with no meta branch answers with an empty log, and every caller below
    treats that as "this tree names its documents the old way" rather than as an error.
    """
    engine = as_engine(engine)
    empty: dict[str, Any] = {"by_node": {}, "options": {}, "unassigned": []}
    blank = _ld.LocalDomainLog(entries={}, meta_root="")
    if not engine.configured or not sandbox:
        return empty, blank, ""
    from micyte.core import archetypes as arc

    store = engine.store
    log = _ld.read_log(_lcl_document(store, sandbox))
    library = store.read_documents_by_sandbox(
        tenant_id="fnd", sandbox=arc.ARCHETYPE_SANDBOX)
    return (
        _domain.read_writings(
            store, tenant_id="fnd", sandbox=sandbox,
            registry=arc.registry_for(library), log=log),
        log,
        _anchor_name(store, sandbox),
    )


def _tree_owner(store: Any, sandbox: str) -> str:
    """The msn whose tree of ``sandbox`` this surface draws.

    The tree itself is found through `local_domain_document_id`, which has already applied the
    store's rule for a name several instances hold (DISAMBIGUATE, never narrow): the request's
    scope decides only when the name is ambiguous, and a shared sandbox (registrar, glyph,
    archetype) answers with its owner under any scope. Every other read for the same paint —
    the glyph faces, the placed objects — must name the instance THAT read named, or a
    non-owner scope draws the owner's nodes with no faces and no objects. The scope is the
    fallback only when no tree is found.
    """
    from micyte.core.document_naming import parse_canonical_document_id

    document_id = local_domain_document_id(store, tenant_id="fnd", sandbox=sandbox)
    try:
        owner = parse_canonical_document_id(document_id).msn_id if document_id else ""
    except Exception:
        owner = ""
    return _as_text(owner) or active_instance_msn()


def icon_faces(engine: Engine, sandbox: str, log: Any, *, msn: str = "",
                only: Collection[str] | None = None) -> dict[str, dict[str, Any]]:
    """``{icon slot: {title, paths}}`` — every glyph this sandbox holds, DECODED.

    ``only`` names the slots a caller will draw (a profile's one glyph, a channel's worn
    ones); the others are neither read nor decoded.

    Read in ONE INSTANCE's sandbox: ``msn``, else the owner of the tree being drawn
    (`_tree_owner`). Every instance
    keeps a sandbox called ``system``, and a slot's drawing is that tree's own — once trees
    bring glyphs from the library in their own order, ``1-1-1-26`` is a calendar in one
    `system` and a person in the next. Read by the sandbox's name alone (until 2026-11-22),
    a node was drawn with whichever instance's row the index returned last.

    Read here rather than by the client, for the reason every other denotation on this
    surface is: the rows are the drawing, and a client that decoded them would be a second
    implementation of the codec — one that could disagree with the one the store validates
    against.

    A glyph whose rows do not decode is SKIPPED and its slot simply has no face. The tree
    then draws that node with no icon, which is true, rather than with a broken one. So is a
    glyph the index lists but the store holds no rows for (:func:`_read_face`).
    """
    engine = as_engine(engine)
    faces: dict[str, dict[str, Any]] = {}
    slots = getattr(log, "icons", lambda: {})()
    if only is not None:
        slots = {slot: entry for slot, entry in slots.items() if slot in only}
    if not engine.configured or not sandbox or not slots:
        return faces
    from micyte.adapters.sql.datum_store import AmbiguousSandboxError
    from micyte.core.datum_ops import glyph as _glyph

    store = engine.store
    owner = _as_text(msn) or _tree_owner(store, sandbox)
    # TARGETED reads, by name, one per icon. `read_documents_by_sandbox` was the first cut
    # and it is the wrong tool here: the registrar holds 482 documents and this needs one
    # of them, so the domain surface paid for the whole sandbox on every paint. Measured
    # after: the first navigation went from 44 s to under a second.
    # Each id comes with the version hash the store recorded for its rows, the one the
    # per-sandbox door stamps a document with, so `_face_paths` answers a glyph only for the
    # rows it decoded.
    try:
        held = store.document_versions_by_name(tenant_id="fnd", sandbox=sandbox,
                                               names=slots, msn_id=owner)
    except AmbiguousSandboxError:       # no tree and no scope to say whose: no faces
        return faces
    for slot, entry in slots.items():
        listed = held.get(slot)
        if listed is None:
            continue
        paths = _face_paths(engine, *listed)
        if paths is None:
            continue
        faces[slot] = {"title": entry.label, "view_box": _glyph.VIEW_BOX, "paths": list(paths)}
    return faces


#: ``{local domain document id: (title, glyph slot, glyph title) or None}`` — what a sandbox's
#: own node SAYS, read once per version of its tree (the id carries the tree's hash). Only the
#: tree's reading is kept: the drawing is the glyph copy's, a document of its own that a
#: library redraw rewrites without touching the tree, so it is read per ITS version
#: (`icon_faces`, `_face_paths`). A tree that does not read is kept as ``None`` too, so a
#: broken one is not re-read on every navigation.
_FACE_MEMO: dict[str, tuple[str, str, str] | None] = {}
_FACE_MEMO_LOCK = threading.Lock()
_FACE_MEMO_MAX = 512


def sandbox_faces(engine: Engine, sandboxes: Collection[tuple[str, str]] | Collection[str], *,
                  trees: dict[str, str] | None = None) -> dict[str, dict[str, Any] | None]:
    """``{sandbox: its face}`` — the glyph each sandbox's OWN node wears (meta's fifth child,
    `local_domain.SANDBOX_IDENTITY_ORDINAL`), decoded, with the node's title as ``label``.

    The operator (2026-11-29): "a sandbox defines its glyph under meta ... I want sources to
    carry that glyph when they are offered up and used in other instances or sandbox's". So a
    surface that names a sandbox draws the face its OWNER gave it, read from the owner's tree:
    ``sandboxes`` may pair each name with the msn that holds it — a pin names another
    instance's sandbox as often as its own — and a bare name is read in the request's scope.
    ``trees`` maps a sandbox to its tree's document id when the caller already holds it (the
    shelf's own catalog does), which spares the lookup.

    ``None`` for a sandbox with no tree, no such node, a tree that does not read, or one still
    in the default circle: the default says nothing, and the caller draws the sandbox mark it
    always drew. One sandbox that cannot be read leaves the others' faces standing.

    Keyed by the sandbox's NAME, so one call answers one owner per name: a caller holding two
    instances' `system` asks twice.
    """
    engine = as_engine(engine)
    out: dict[str, dict[str, Any] | None] = {}
    if not engine.configured:
        return out
    known = trees or {}
    for item in sandboxes:
        sandbox, msn = (item, "") if isinstance(item, str) else (_as_text(item[0]), _as_text(item[1]))
        if not sandbox or sandbox in out:
            continue
        try:
            document_id = known.get(sandbox) or local_domain_document_id(
                engine.store, tenant_id="fnd", sandbox=sandbox, msn_id=msn)
            out[sandbox] = _sandbox_face(engine, sandbox, document_id) if document_id else None
        except Exception:
            out[sandbox] = None
    return out


def _sandbox_face(engine: Engine, sandbox: str, document_id: str) -> dict[str, Any] | None:
    from types import SimpleNamespace

    from micyte.core.datum_ops.glyph_library import title_key
    from micyte.core.document_naming import parse_canonical_document_id

    with _FACE_MEMO_LOCK:
        known = document_id in _FACE_MEMO
        said = _FACE_MEMO.get(document_id)
    if not known:
        said = _identity_of(engine, document_id)
        with _FACE_MEMO_LOCK:
            if len(_FACE_MEMO) >= _FACE_MEMO_MAX:
                _FACE_MEMO.clear()
            _FACE_MEMO[document_id] = said
    if said is None:
        return None
    label, slot, title = said
    if title_key(title) == title_key(_ld.DEFAULT_GLYPH):
        return None
    owner = _as_text(parse_canonical_document_id(document_id).msn_id)
    worn = SimpleNamespace(icons=lambda: {slot: SimpleNamespace(label=title)})
    face = icon_faces(engine, sandbox, worn, msn=owner, only={slot}).get(slot)
    return {**face, "label": label} if face else None


def _identity_of(engine: Engine, document_id: str) -> tuple[str, str, str] | None:
    """``(title, glyph slot, glyph title)`` of the sandbox's own node in the tree
    ``document_id``, or ``None`` when the tree is absent, does not read, or names nothing."""
    from ._viewscope import read_document

    try:
        document = read_document(engine.store, tenant_id="fnd", document_id=document_id)
        if document is None:
            return None
        log = _ld.read_log(document)
        named = log.identity()
        if named is None or not named.icon:
            return None
        worn = log.icons().get(named.icon)
        return (_as_text(named.label), named.icon, _as_text(worn.label)) if worn else None
    except Exception:
        return None


def _pin_source(log: Any, node: str, known: set[str]) -> dict[str, Any]:
    """Where a source pin's document lives — ``{msn, sandbox, label, archetype}`` — read off the
    pin's title (``<msn>.<sandbox>_<name>``, `micyte.core.sources`). ``{}`` for any other node."""
    from micyte.core.datum_ops import local_domain_convention as ldc
    from micyte.core.sources import split_declared_name

    if log is None or not log.is_source_node(node):
        return {}
    title = _as_text(log.label_of(node))
    owner, _dot, declared = title.partition(".")
    if not declared:
        owner, declared = "", title
    sandbox, _name = split_declared_name(declared, known)
    archetype = ldc.pinned_archetype(title)
    if archetype and not sandbox:
        sandbox = ldc.ARCHETYPE_LIBRARY_SANDBOX
    return {"msn": owner, "sandbox": sandbox, "archetype": archetype,
            "label": sandbox_display_name(sandbox) if sandbox else ""}


def _pin_sandboxes(engine: Engine, log: Any) -> set[str]:
    """Every sandbox name the store holds — what splits a pin's title — read only for a tree
    that has pins to split (`micyte.tools._sources._known_sandboxes`' rule: the whole store,
    since a pin names another instance's sandbox as often as its own)."""
    if log is None or not log.sources() or not engine.configured:
        return set()
    try:
        return set(engine.store.sandbox_names(tenant_id="fnd"))
    except Exception:
        return set()


def _library_faces(engine: Engine, log: Any) -> dict[str, dict[str, Any]]:
    """``{title: {title, paths}}`` — the glyph LIBRARY's drawings this sandbox does not hold.

    The node card offers them beside the sandbox's own glyphs, and choosing one imports it
    (the ``set_node_icon`` door's ``library``): the operator's "glyph library selection"
    (2026-11-20). Read through the library's one reader, so the picker offers exactly what
    the door can import; decoded here for the reason :func:`icon_faces` gives. A title the
    sandbox already holds is left out, so no glyph is offered twice.

    Every card that may set an icon asks this, so the library is LISTED from the index
    (`library_drawings`) and each drawing decoded through :func:`_face_paths`, whose memo
    keeps it per version: its rows are read once per process per version, not per card.
    """
    engine = as_engine(engine)
    if not engine.configured or log is None or not getattr(log, "icon_root", ""):
        return {}
    from micyte.core.datum_ops import glyph as _glyph
    from micyte.core.datum_ops.glyph_library import library_drawings, title_key

    held = {title_key(entry.label) for entry in log.icons().values()}
    faces: dict[str, dict[str, Any]] = {}
    for title, listed in library_drawings(engine.store).items():
        paths = None if title in held else _face_paths(engine, *listed)
        if paths:
            faces[title] = {"title": title, "view_box": _glyph.VIEW_BOX, "paths": list(paths)}
    return faces


#: The memo of :func:`_face_paths`, for the process's lifetime: ``(db, document_id) ->
#: (version, paths)``. An entry answers only the version of the glyph's rows its paths were
#: decoded from (the hash the store recorded for them, :func:`_read_face`). A glyph of another
#: version is decoded again and replaces its id's entry in place, so the memo holds one version
#: of an id. Every version kept is a hash the store recorded, so unlike
#: ``datum_resolve.cached_index`` the key needs no stamped flag: an unversioned read keeps nothing.
#: Bounded: an id nothing asks for again (a glyph deleted, or re-minted under a new id) would
#: otherwise stay for the portal's lifetime. FIFO eviction of the oldest entry (dicts preserve
#: insertion order), the bound the ``lru_cache`` it replaced had.
_FACE_CACHE: dict[tuple[str, str], tuple[str, tuple[dict[str, Any], ...] | None]] = {}
_FACE_CACHE_MAX = 512
#: Held while a miss checks the bound, evicts and inserts; never on a hit. Unlocked, two
#: callers that missed at once could remove one victim twice (KeyError), take from an iterator
#: over a memo another changed (RuntimeError) or both insert past the bound: the discipline
#: ``datum_resolve.cached_index`` keeps (6825dece).
_FACE_CACHE_LOCK = threading.Lock()


def _face_paths(engine: Engine, document_id: str, version: str) -> tuple[dict[str, Any], ...] | None:
    """The decoded paths of one glyph document, memoized on its id and answered only for the
    version of its rows they were decoded from.

    The operator's "loaded or cached as SVGs" (2026-09-08). Every sandbox holds the eleven
    canonical drawings as its OWN documents, so without the memo the same eleven paths were
    decoded once per sandbox per paint; with it each is decoded once per process per version
    of its rows.

    ``version`` is the hash the store recorded for the glyph's rows, as the caller listed it
    beside the id (``""`` when the store records none). The id alone is no version: a
    canonical id's last segment is the hash it was minted with, and
    ``replace_authoritative_document`` keeps a document's id while its rows change, which was
    how the datum workbench's DOV save wrote a glyph's row until 2026-11-20 (it now leaves the
    glyph under the id its rows give it; the same-id door remains). Keyed on ``(db, document_id)``,
    this drew a glyph's drawing from before such a save until an eviction or a restart
    (side-2026-11-03-0052; 0024 found the same in three other memos). So an entry is answered
    only when the listed version is the one its paths were decoded from: the version
    ``datum_resolve.document_version`` answers for a document the store's per-sandbox door
    stamped. A miss keeps what it decoded under the version its rows carry, and a glyph the
    store records no version for is decoded each time and not kept, which is why its read
    never takes the store's whole-catalog fallback.

    ``None`` for a document that is missing or does not decode, which the caller reads as
    "no face" — true, rather than a broken one.
    """
    engine = as_engine(engine)
    key = (engine.key, document_id)
    entry = _FACE_CACHE.get(key)
    # A kept version is never "", so a glyph listed with no version always misses.
    if entry is not None and entry[0] == version:
        return entry[1]
    built, paths = _read_face(engine, document_id)
    if built:
        with _FACE_CACHE_LOCK:
            # A key already held needs no room made: another caller stored it while this one
            # read, or it holds another version of the glyph, which this one replaces.
            if key not in _FACE_CACHE and len(_FACE_CACHE) >= _FACE_CACHE_MAX:
                _FACE_CACHE.pop(next(iter(_FACE_CACHE)))
            _FACE_CACHE[key] = (built, paths)
    return paths


def _read_face(engine: Engine, document_id: str) -> tuple[str, tuple[dict[str, Any], ...] | None]:
    """``(version, paths)`` of one glyph document: the hash the store recorded for its rows,
    and the paths those rows draw.

    Both come from ONE statement (``read_document_version_identity``: the document's semantics
    row, whose payload and hash are also what the per-sandbox door stamps a document from), so
    the version names exactly the rows decoded. A save that lands between the caller's listing
    and this read is then kept under the version its rows carry, never the listed one, which a
    later write may make current again. A document whose id has no semantics row has no
    version: it is read through the append delta that may carry its rows
    (``read_authoritative_document`` without the whole-catalog fallback) and answered with
    ``""``, which nothing keeps; with no rows there either it is ``None``, no face.
    """
    engine = as_engine(engine)

    store = engine.store
    identity = store.read_document_version_identity(tenant_id="fnd", document_id=document_id)
    if identity is None:
        # No semantics row, so no version. The rows may still be a delta on a base id (the
        # shape an older build's append left), which the one-document read resolves. Never
        # its WHOLE-catalog fallback: that catalog is assembled from the same semantics table,
        # so it holds no rows for this id either (only a store whose tables hold no catalog
        # document at all reads the pre-2026-09-21 blob). Nothing is kept for an unversioned
        # glyph, so every paint would pay the fallback and log "missed the semantics table",
        # and the first paint after any write would assemble the tenant's whole catalog
        # again (4.2 s, 666 MB peak on the live corpus, measured 2026-09-22). An id with no
        # rows is no face, as a missing glyph is (side-2026-11-03-0052).
        document = store.read_authoritative_document(
            tenant_id="fnd", document_id=document_id, allow_catalog_fallback=False)
        if document is None:
            return "", None
        return "", _drawn(getattr(document, "rows", ()) or ())
    payload = identity.get("canonical_payload") or {}
    return (_as_text(identity.get("version_hash")),
            _drawn([item.get("raw") for item in payload.get("rows", ())]))


def _drawn(rows: Any) -> tuple[dict[str, Any], ...] | None:
    """The paths ``rows`` draw, or ``None`` for rows that do not decode as a glyph."""
    from micyte.core.datum_ops import glyph as _glyph

    try:
        drawing = _glyph.glyph_of(rows)
    except _glyph.GlyphError:
        return None
    return tuple({"d": path.to_text(), "fill": bool(path.fill)} for path in drawing.paths)


def _anchor_name(store: Any, sandbox: str) -> str:
    """What this sandbox calls its anchor — ``anchor`` or ``anthology``.

    Slot ``1-1`` names it, and which literal it is depends on when the sandbox was made,
    so the reserved slot cannot resolve without asking. Asked through the documents index,
    which is one query and no rows.
    """
    from micyte.core.document_naming import ANCHOR_DOCUMENT_NAMES
    from micyte.tools._sandboxes import sandbox_document_names

    try:
        held = sandbox_document_names(store, tenant_id="fnd", sandbox=sandbox)
    except Exception:
        return ""
    for name in sorted(set(held) & ANCHOR_DOCUMENT_NAMES):
        return name
    return ""


def _lcl_document(store: Any, sandbox: str) -> Any:
    """The sandbox's own local domain, read by NAME — or ``None``.

    By name through the documents index rather than by walking the catalog: the surface
    already pays one sandbox read for the writings, and a second catalog fold to find one
    document would cost the 138 MB blob to answer a question the index answers.
    """
    from micyte.tools._viewscope import read_document

    document_id = local_domain_document_id(store, tenant_id="fnd", sandbox=sandbox)
    if not document_id:
        return None
    return read_document(store, tenant_id="fnd", document_id=document_id)


def _notice(title: str, text: str) -> dict[str, Any]:
    """A pane that explains itself. Rendered by the shared record_table renderer's empty state."""
    return {"schema": _SCHEMA, "container": "record_table", "title": title,
            "columns": [], "rows": [], "row_count": 0, "count_label": "", "empty_text": text}


def _insert_node_form(sandbox: str, node: str, label: str) -> dict[str, Any]:
    """Insert a grouping node ABOVE the selection — the SAMRAS re-address verb.

    The name-first tree's remedy for extending beneath a leaf: the new node takes
    this node's address and this node (with its whole subtree, notes following)
    becomes its first child.
    """
    return {
        "schema": _SCHEMA, "container": "record_form",
        "title": f"Insert a group above {label or node}",
        "fields": [{
            "key": "label",
            "label": (f"Group name — takes address {node}; "
                      f"{label or node} becomes {node}-1"),
            "type": "text", "value": "",
        }],
        "submit_label": "Insert group",
        "submit_action": {"route": f"{_AGRO_ROUTE}/insert_node", "sandbox_id": sandbox,
                          "success_label": "Inserted", "fixed": {"node": node}},
    }


def _root_branch_form(sandbox: str) -> dict[str, Any]:
    """Name a new TOP-LEVEL branch — the only verb that widens the tree at its root.

    Offered on a root selection, because that is where "beside this one" is a thing a
    person can see. Everywhere else it would be an action whose effect appears somewhere
    the operator is not looking.
    """
    return {
        "schema": _SCHEMA, "container": "record_form",
        "title": "Name a top-level branch",
        "fields": [{
            "key": "label",
            "label": "Branch name — a new root beside this one, at the next free number",
            "type": "text", "value": "",
        }],
        "submit_label": "Add branch",
        "submit_action": {"route": f"{_AGRO_ROUTE}/define_root_type",
                          "sandbox_id": sandbox, "success_label": "Added"},
    }


def _sibling_form(sandbox: str, node: str, label: str) -> dict[str, Any]:
    """Name a sibling — define_type fixed to the PARENT, the name-first tree's other
    half ('create nodes by giving them a name … either as a sibling or child')."""
    return {
        "schema": _SCHEMA, "container": "record_form",
        "title": f"Define a type beside {label or node}",
        "fields": [{"key": "label", "label": "Type name", "type": "text", "value": ""}],
        "submit_label": "Define sibling",
        "submit_action": {"route": f"{_AGRO_ROUTE}/define_type", "sandbox_id": sandbox,
                          "fixed": {"parent_node": parent_of(node)}},
    }


def _define_type_form(sandbox: str, node: str, label: str) -> dict[str, Any]:
    return {
        "schema": _SCHEMA, "container": "record_form",
        "title": f"Define a type under {label or node}",
        "fields": [{"key": "label", "label": "Type name", "type": "text", "value": ""}],
        "submit_label": "Define type",
        "submit_action": {"route": f"{_AGRO_ROUTE}/define_type", "sandbox_id": sandbox,
                          "fixed": {"parent_node": node}},
    }


def _define_record_type_form(sandbox: str, node: str, label: str) -> dict[str, Any]:
    """Declare a record type in data — the form that makes a new record type need no Python.

    The field list is one textarea, one field per line, because the number of fields is the
    thing the tenant is choosing: a fixed set of inputs cannot express it, and a repeating-row
    widget would be a bespoke renderer for one form. The syntax is stated in the placeholder
    and parsed server-side by ``record_spec.parse_field_lines``, so the client stays dumb and
    the rules live with the format.
    """
    return {
        "schema": _SCHEMA, "container": "record_form",
        "title": f"Declare a record type under {label or node}",
        "fields": [
            {"key": "label", "label": "Record type name", "type": "text", "value": ""},
            {"key": "fields", "label": "Fields — one per line, 'name* | Label' (* = required)",
             "type": "textarea", "value": "",
             "placeholder": "name* | Supplier name\nemail | Email\nlead_time_days | Lead time"},
        ],
        "submit_label": "Declare record type",
        "submit_action": {"route": f"{_AGRO_ROUTE}/define_record_type", "sandbox_id": sandbox,
                          "fixed": {"parent_node": node}},
    }


def _delete_type_form(sandbox: str, node: str, label: str, declares: str) -> dict[str, Any]:
    """Remove this container — offered only when the tree says nothing but husks is under it.

    The tool asks the cheap question the TREE can answer (is any descendant a type, an
    unclassified node, or a node with a record in this view's table?); the server asks the whole
    one, over every document in the sandbox. That asymmetry is deliberate and is the same posture
    the confirmation dialog takes: this is the affordance, the write path is the gate. It means
    the button can occasionally be refused with a reason — never that a refusal is silent.
    """
    return {
        "schema": _SCHEMA, "container": "record_form",
        "title": f"Delete {label or node}",
        "fields": [],
        "submit_label": "Delete type",
        "submit_action": {
            "route": f"{_AGRO_ROUTE}/delete_type", "sandbox_id": sandbox,
            "fixed": {"node": node}, "danger": True, "success_label": "Deleted",
            "confirm": {"expect": label or node, "key": "confirm",
                        "text": f"This removes the type node {node}"
                                + (f" and the {declares!r} record type it declares"
                                   if declares else "")
                                + ". It cannot be undone."},
        },
    }


def _type_delete_pane(sandbox: str, node: str, label: str, tree: dict[str, Any],
                      record_ids: set[str], declares: str) -> dict[str, Any] | None:
    """The delete offer for a type node — a form, an explanation, or nothing.

    Three outcomes because the two reasons a delete cannot happen are not alike:

    * the container HOLDS something — a child type, an unclassified node, a record. Nothing is
      drawn: the pane already lists what is in there, so a button explaining itself would be
      restating what the operator can see;
    * the container is empty but is not the LAST child of its parent, so dropping it would leave
      non-contiguous ordinals and the lcl-SAMRAS magnitude would not compile. Here the absence
      needs explaining — the container looks removable and is not — so this says why instead;
    * otherwise, the form.

    Both questions are answered from the TREE, which the payload already carries, so no extra
    read is paid for a selection. The write path asks them again over every document in the
    sandbox: this is the affordance, and the affordance must not offer what would be refused.
    """
    for entry in tree.get("nodes", ()):
        slug = _as_text(entry.get("full_slug"))
        if not slug.startswith(node + "-"):
            continue
        if _as_text(entry.get("node_kind")) != NODE_KIND_INSTANCE or slug in record_ids:
            return None
    later = _later_siblings(node, tree)
    if later:
        return _notice(
            f"Delete {label or node}",
            f"{node} is not the last child of {parent_of(node)}: {', '.join(later[:3])} "
            f"{'come' if len(later) > 1 else 'comes'} after it, so taking it out would leave a "
            f"gap in the numbering under {parent_of(node)}. It can be deleted once "
            f"{'those are' if len(later) > 1 else 'that is'} gone.")
    return _delete_type_form(sandbox, node, label, declares)


def _later_siblings(node: str, tree: dict[str, Any]) -> list[str]:
    """Siblings of ``node`` with a higher ordinal — what the contiguity rule protects."""
    parent = parent_of(node)

    def ordinal(address: str) -> int:
        try:
            return int(address.rpartition("-")[2] or address)
        except ValueError:
            return 0

    mine = ordinal(node)
    return sorted((slug for slug in (_as_text(n.get("full_slug")) for n in tree.get("nodes", ()))
                   if parent_of(slug) == parent and ordinal(slug) > mine), key=ordinal)


def _create_instance_form(sandbox: str, node: str, label: str, spec: Any) -> dict[str, Any]:
    return {
        "schema": _SCHEMA, "container": "record_form",
        "title": f"New record in {label or node}",
        "fields": [
            {"key": field.name, "type": "text", "value": "",
             "label": field.display + (" *" if field.required else "")}
            for field in spec.fields
        ],
        "submit_label": "Create record",
        # `fields_key` nests the collected inputs under `fields`, which is the shape
        # create_instance takes; `fixed` carries the node the tree selected.
        "submit_action": {"route": f"{_AGRO_ROUTE}/create_instance", "sandbox_id": sandbox,
                          "fixed": {"type_node": node}, "fields_key": "fields"},
    }


def _save_instance_form(sandbox: str, node: str, label: str, spec: Any,
                        values: dict[str, str]) -> dict[str, Any]:
    """The record's own values, editable. Keyed by NODE — the address is not the identity."""
    return {
        "schema": _SCHEMA, "container": "record_form",
        "title": f"Edit {label or node}",
        "fields": [
            {"key": field.name, "type": "text", "value": values.get(field.name, ""),
             "label": field.display + (" *" if field.required else "")}
            for field in spec.fields
        ],
        "submit_label": "Save record",
        "submit_action": {"route": f"{_AGRO_ROUTE}/save_instance", "sandbox_id": sandbox,
                          "fixed": {"node": node}, "fields_key": "fields"},
    }


def _delete_instance_form(sandbox: str, node: str, label: str, spec: Any,
                          values: dict[str, str]) -> dict[str, Any]:
    """The one destructive form on this surface, so it asks for the record's title back.

    The confirmation is declared, not drawn: `submit_action.confirm` sends the button through the
    shared typed-confirmation dialog the Objects panel's delete uses, so the two surfaces present
    one gate rather than two that drift. `expect` names the exact text — the pane shows the
    record's title and its node label side by side, and leaving the operator to work out which is
    meant is how a confirmation becomes a formality.
    """
    expected = _as_text(values.get(spec.title_field, "")).strip() or label or node
    return {
        "schema": _SCHEMA, "container": "record_form",
        "title": f"Delete {label or node}",
        "fields": [],
        "submit_label": "Delete record",
        # No `fields_key`: delete_instance takes the confirmation flat, beside the node.
        "submit_action": {
            "route": f"{_AGRO_ROUTE}/delete_instance", "sandbox_id": sandbox,
            "fixed": {"node": node}, "danger": True, "success_label": "Deleted",
            "confirm": {"expect": expected, "key": "confirm",
                        "text": f"This deletes the {spec.document} record on {node}. "
                                "It cannot be undone."},
        },
    }


def _object_pane(engine: Engine, sandbox: str, node: str, label: str) -> dict[str, Any] | None:
    """A typed object's profile, a note naming its editor, and the delete — or ``None``.

    An object's node is an INSTANCE marked exactly like a record's; what differs is where its
    content lives (an ``object_profiles`` row rather than a record row). So the tree can offer the
    same thing it offers a record, and until now it offered nothing: the pane fell through to
    "this record's container has no record table", which is true and useless.

    Editing stays with the Objects panel — the same posture this pane already takes for `invoice`
    and `product`. A typed object carries a kind, free attributes and sometimes drawn geometry,
    and a second editor for that shape is how two writers of one document drift apart. Delete is
    different: it is one verb over one node, already generic, already gated.
    """
    engine = as_engine(engine)
    profile = _object_profile(engine, sandbox, node)
    if profile is None:
        return None
    attrs = profile.get("attrs") or {}
    rows = [{"field": "Node", "value": node}, {"field": "Name", "value": profile.get("name", "")},
            {"field": "Kind", "value": profile.get("kind", "")}]
    rows += [{"field": key, "value": value} for key, value in sorted(attrs.items())]
    shown = {"schema": _SCHEMA, "container": "record_table",
             "title": f"{profile.get('name') or label or node} — object",
             "columns": ["field", "value"], "rows": rows, "row_count": len(rows),
             "count_label": f"{profile.get('kind') or 'object'}", "empty_text": ""}
    name = _as_text(profile.get("name")) or label or node
    return {"schema": _SCHEMA, "container": "composite", "direction": "column", "panes": [
        {"panel_payload": shown},
        {"panel_payload": _notice(
            "Object profile",
            "The name, kind and attributes of a typed object are edited in the Infrastructure & "
            "People panel, which knows its shape. This node can be deleted from here.")},
        {"panel_payload": {
            "schema": _SCHEMA, "container": "record_form",
            "title": f"Delete {name}", "fields": [], "submit_label": "Delete object",
            "submit_action": {
                "route": f"{_AGRO_ROUTE}/delete_object", "sandbox_id": sandbox,
                "fixed": {"object_node": node}, "danger": True, "success_label": "Deleted",
                "confirm": {"expect": name, "key": "confirm",
                            "text": f"This removes the object on {node} and any geometry it "
                                    "owns. It cannot be undone."},
            },
        }},
    ]}


def _object_profile(engine: Engine, sandbox: str, node: str) -> dict[str, Any] | None:
    """This node's ``object_profiles`` row, read through the reader every object surface uses.

    `build_object_rows` is what the Objects panel and the micyte.com export both read, and what
    `delete_object` now agrees with about an object's displayed name — so the text this pane asks
    the operator to type is the text the server will expect.
    """
    engine = as_engine(engine)
    from ._archetype import find_named_document, read_sandbox_catalog
    from .object_profiles_view import build_object_rows

    docs, err = read_sandbox_catalog(engine, sandbox=sandbox)
    if err:
        return None
    document = find_named_document(docs, sandbox=sandbox, name="object_profiles")
    if document is None:
        return None
    return next((row for row in build_object_rows(document)
                 if _as_text(row.get("node")) == node), None)


def _instance_pane(engine: Engine, sandbox: str, node: str, label: str,
                   views: dict[str, str]) -> dict[str, Any]:
    """A record's own row, plus the form that edits it when this surface may write it."""
    engine = as_engine(engine)
    view = views.get(parent_of(node), "")
    table = build_record_view(view, engine=engine, sandbox_id=sandbox) if view else None
    if table is None:
        # A view a bespoke route owns says so even with no table to show — the ledger
        # tokens lost their bespoke tables in the old-model pane cleanup, and the
        # refusal must not silently degrade into "nothing to show".
        owned = owner_of(view) if view else ""
        if owned:
            return _notice(label or node,
                           f"Records of the {view} view are written by {owned}, "
                           "not from the tree.")
        # No record table — but an object is an instance too, and its content is elsewhere.
        objects = _object_pane(engine, sandbox, node, label)
        if objects is not None:
            return objects
        return _notice(label or node,
                       "This record's container has no record table, so there is nothing to show.")
    owner = owner_of(view)
    rows = [r for r in table.get("rows", []) if _as_text(r.get("lcl_id")) == node]
    if not rows:
        return _notice(label or node,
                       f"{node} is marked a record, but no row in the {view} table names it. " +
                       (f"Records of this view are written by {owner}, not from the tree."
                        if owner else
                        "Entering it from its container will adopt this node rather than "
                        "duplicate it."))
    shown = {**table, "title": f"{label or node} — record", "rows": rows, "row_count": len(rows),
             "count_label": "1 record"}

    if owner:
        # The row is shown, but editing it belongs to the route that knows its shape.
        return {"schema": _SCHEMA, "container": "composite", "direction": "column", "panes": [
            {"panel_payload": shown},
            {"panel_payload": _notice(f"{view} records",
                                      f"Records of this view are edited by {owner}, not here.")},
        ]}
    spec = _spec_for_view(engine, sandbox, view)
    found = _read_record(engine, sandbox, spec, node) if spec is not None else None
    if found is None:
        return shown
    return {"schema": _SCHEMA, "container": "composite", "direction": "column", "panes": [
        {"panel_payload": shown},
        {"panel_payload": _save_instance_form(sandbox, node, label, spec, found[1])},
        {"panel_payload": _delete_instance_form(sandbox, node, label, spec, found[1])},
    ]}


def _read_record(engine: Engine, sandbox: str, spec: Any, node: str) -> Any:
    """This record's stored values, read through the SAME parser the writer inverts.

    Prefilling from the rendered table would work today and break the moment a normalizer
    renamed a column; the row format has one reader, and this is it.
    """
    engine = as_engine(engine)
    from ._archetype import find_named_document, read_sandbox_catalog

    docs, err = read_sandbox_catalog(engine, sandbox=sandbox)
    if err:
        return None
    return read_record(find_named_document(docs, sandbox=sandbox, name=spec.document), spec, node)


def _spec_for_view(engine: Engine, sandbox: str, view: str) -> Any:
    """The record shape behind a VIEW token — built in, or declared by this sandbox's data.

    Read only when a selected node actually carries a view, so an unselected tree never pays
    for the catalog read.
    """
    engine = as_engine(engine)
    builtin = spec_for(view)
    if builtin is not None:
        return builtin
    from ._archetype import find_named_document, read_sandbox_catalog

    docs, err = read_sandbox_catalog(engine, sandbox=sandbox)
    if err:
        return None
    spec_doc = find_named_document(docs, sandbox=sandbox, name=SPEC_DOCUMENT)
    return specs_for({SPEC_DOCUMENT: spec_doc}, sandbox_id=sandbox).get(view)


def _record_panes(engine: Engine, sandbox: str, node: str, tree: dict[str, Any],
                  noted: Any = (), childless: bool = False) -> list[dict[str, Any]]:
    """The RECORD half of a selection — the table, the create form, the declaration.

    Everything a node offers because of what it CONTAINS rather than because of where it
    sits. The structural half (rename, re-parent, insert, add, move, delete) and the
    node's own writing moved onto the domain card, where they are one gesture each; this
    is what is left, and it is only ever built for a node that actually carries records.

    Returned as a list so an empty one costs nothing: a note tree — every Oveure sandbox
    — never pays for a record pane it has no records for.
    """
    engine = as_engine(engine)
    by_slug = {_as_text(n.get("full_slug")): n for n in tree.get("nodes", ())}
    selected = by_slug.get(node)
    if selected is None:
        return []
    label = _as_text(selected.get("label"))
    kind = _as_text(selected.get("node_kind"))
    views = {_as_text(n.get("full_slug")): _as_text(n.get("record_view"))
             for n in tree.get("nodes", ()) if _as_text(n.get("record_view"))}

    if kind == NODE_KIND_INSTANCE:
        inner = _instance_pane(engine, sandbox, node, label, views)
        if inner.get("container") == "composite":
            return list(inner.get("panes") or ())
        return [{"panel_payload": inner}]
    if kind != NODE_KIND_TYPE:
        return [{"panel_payload": _notice(
            label or node,
            "The corpus has not classified this node, so there is nothing safe to create "
            "here. Classify it first (audit_lcl_node_kinds).")}]

    panes: list[dict[str, Any]] = []
    view = _as_text(selected.get("record_view"))
    record_ids: set[str] = set()
    spec = None
    if not view:
        # Declaring a record type in DATA is what lets a new record shape arrive without a
        # code change, and it is offered on a plain type node because that is where a
        # container is declared. Kept out of the card on purpose: the card is the four
        # gestures a tree needs, and a field-list textarea is not one of them.
        #
        # Not offered on a node that holds a writing: the declaration MINTS a child, and a
        # node with a writing takes none. Offering it there would be a form the write path
        # refuses — the affordance must not promise what the gate declines. The same holds
        # wherever the tree takes no child (`LocalDomainLog.takes_no_child`): its root, the
        # listings of meta, and a system tree's sandboxes branch.
        if node in noted or childless:
            return []
        return [{"panel_payload": _define_record_type_form(sandbox, node, label)}]
    if view:
        owner = owner_of(view)
        spec = _spec_for_view(engine, sandbox, view)
        table = build_record_view(view, engine=engine, sandbox_id=sandbox)
        if table is not None:
            record_ids = {_as_text(r.get("lcl_id")) for r in table.get("rows", ())}
            panes.append({"label": f"{label or node} records", "panel_payload": table})
        if owner:
            panes.append({"panel_payload": _notice(
                f"{view} records",
                f"Records of this view are written by {owner}, not from the tree.")})
        elif spec is not None:
            panes.append({"panel_payload": _create_instance_form(sandbox, node, label, spec)})
        else:
            panes.append({"panel_payload": _notice(
                f"{view} records",
                f"No record specification for view {view!r} yet. Declaring a record type of "
                "that name here would give it one.")})
        if not owner:
            # Only where `delete_type` would actually accept the write: a view a bespoke
            # route owns is refused by that verb BY NAME, and a button that always
            # refuses is the affordance promising what the gate declines.
            #
            # A type with NO view offers no form here at all — the card's delete is the
            # verb for one, and it re-keys the siblings that follow where `delete_type`
            # can only refuse them. This form survives for the one case the card hands
            # off: a container whose record-type DECLARATION goes with it.
            declares = view if spec_for(view) is None else ""
            delete = _type_delete_pane(sandbox, node, label, tree, record_ids, declares)
            if delete is not None:
                panes.append({"panel_payload": delete})
    return panes


def _ledger(log: Any, writings: dict[str, Any]) -> dict[str, Any]:
    """The document branch, as the surface needs it: where, what kinds, which slots.

    Empty ``root`` is the honest answer for a tree that has not adopted the log — every
    document control then hides rather than offering a write the runtime would refuse.
    """
    root = _as_text(getattr(log, "slot_root", ""))
    if not root:
        return {"root": "", "kinds": [], "slots": [], "unassigned": 0}
    by_name = {_as_text(entry.get("name")): entry for entry in _every(writings)}
    # ONE pass for "which node denotes each slot". Asking the log per slot is the same
    # answer computed n times, and this list is what the attach picker and the unassigned
    # count are both built from.
    holder = {entry.slot: node for node, entry in log.entries.items() if entry.slot}
    reserved = log.reserved_slots()
    slots = [
        {"slot": slot, "title": entry.label, "node": holder.get(slot, ""),
         # RESERVED slots are LISTED and not offered. The operator put the anchor and the
         # log in the namespace deliberately ("1-1 is the anchor file and 1-2 is the
         # lcl_domain file"), so hiding them would be hiding two of the sandbox's
         # documents; what the surface withholds is attaching or deleting them.
         "reserved": slot in reserved,
         "kind": _as_text((by_name.get(slot) or {}).get("kind")),
         "preview": _as_text((by_name.get(slot) or {}).get("preview"))}
        for slot, entry in log.slots().items()
    ]
    # THE OTHER TWO THINGS A NODE MAY DENOTE (2026-09-08): a source pin and an artifact,
    # each a slot on its own branch. Offered beside the documents, grouped, so the attach
    # picker is one picker over one denotation — the branch the chosen slot sits under
    # is what tells the log which reading to give it.
    holder_any = {ref: node for node, entry in log.entries.items()
                  for ref in (entry.slot, entry.artifact, entry.source) if ref}
    sources = [
        {"slot": slot, "title": entry.label, "node": holder_any.get(slot, ""),
         "hash": _as_text(getattr(entry, "hash", ""))}
        for slot, entry in getattr(log, "sources", dict)().items()
    ]
    kinds_of = {kind: entry.label for kind, entry in getattr(log, "artifact_kinds", dict)().items()}
    artifacts = [
        {"slot": slot, "title": entry.label, "node": holder_any.get(slot, ""),
         "kind": kinds_of.get(parent_of(slot), "")}
        for slot, entry in getattr(log, "artifacts", dict)().items()
    ]
    return {
        "root": root,
        # What a document created HERE can be: the one list the writer checks against,
        # asked of this sandbox's log. A HEADED kind names its own node in its first row,
        # so the surface offers it only where a node is in hand.
        "kinds": [{"value": token, "label": label,
                   "headed": token in _ld.HEADED_DOCUMENT_KINDS}
                  for token, (_archetype, label) in sorted(_ld.document_kinds(log).items())],
        "slots": slots,
        "sources": sources,
        "artifacts": artifacts,
        # How many documents hang on no node: the log's own count, and the nodes it counts
        # are the ones `_decorated` marks `unassigned`, so the button's number is the number
        # of nodes its filter finds.
        "unassigned": len(log.unassigned()),
    }


def _top_level(log: Any) -> dict[str, str]:
    """``{node, label}`` of the node a top-level branch is filed under, or both empty where
    it becomes a root beside the others.

    The rule is the writer's (`define_root_type`, and `move_node` to no parent): a tree
    that carries the base structure keeps ONE root, and "the top level" there is the top of
    its objects branch. Said here so the page's sentence and the write cannot differ: until
    2026-12-24 the dialog said "a new root beside the others" on every tree and the branch
    was filed under `objects`.
    """
    top = _as_text(getattr(log, "object_root", "")) if getattr(log, "canonical", False) else ""
    return {"node": top, "label": _as_text(log.label_of(top)) if top else ""}


def _every(writings: dict[str, Any]) -> list[dict[str, Any]]:
    """Every writing in the sandbox, however it is filed. One list, three buckets."""
    return [
        *writings["by_node"].values(),
        *[entry for bucket in writings["options"].values() for entry in bucket],
        *writings["unassigned"],
    ]


def _opening(log: Any) -> tuple[list[str], list[str]]:
    """``(collapse, expand)`` — how EVERY host opens this tree on its first paint.

    The operator's default (2026-11-20, superseding 2026-10-26's two levels): "most of the
    meta nodes should be collapsed on default, only showing the convention of object
    organization". The graph draws every branch closed but the root's, so what this says
    is what OPENS: ``objects``, one level — its types on the screen, each closed, which is
    the convention a reader learns the tree by. META is still named as the fold, because
    a host that opens more than the graph does (and Enchir, which extends the list with
    `classes`) keeps it folded beneath its own choices.

    Found off the log already in memory, never by address: the meta root is `1-1` in the
    seed and was `2` on six live trees before 2026-09-09. Both lists are hints for the
    first paint only — every toggle after it is the person's — and the selection's
    ancestors always open over them.
    """
    meta = _as_text(getattr(log, "meta_root", ""))
    objects = _as_text(getattr(log, "object_root", ""))
    return ([meta] if meta else []), ([objects] if objects else [])


def _card(
    engine: Engine, sandbox: str, node: str, tree: dict[str, Any],
    writings: dict[str, Any], actions: dict[str, str], log: Any = None,
    anchor_name: str = "",
) -> dict[str, Any]:
    """Everything the SELECTED node is and can become — one card, built for one node.

    The domain surface's whole editing model. A node's address, its label and its parent
    are edited in place because all three are facts about the node itself; everything that
    changes the SHAPE of the tree is an explicit action with its own confirmation. The
    node's writing rides here too, because selecting a node in the graph to edit the
    document associated with it is what this surface is for.

    Built only for the selection — a tree of seventy nodes ships one card, the rule the
    split pane established and the reason an unselected tree costs exactly the tree.
    """
    engine = as_engine(engine)
    by_slug = {_as_text(n.get("full_slug")): n for n in tree.get("nodes", ())}
    selected = by_slug.get(node)
    if selected is None:
        return {"node": node, "missing": True,
                "why": f"{node} is not a node of this tree."}

    label = _as_text(selected.get("label"))
    kind = _as_text(selected.get("node_kind"))
    parent = parent_of(node)
    if kind not in (NODE_KIND_TYPE, NODE_KIND_INSTANCE):
        # The existing refusal, kept whole: an UNMARKED node is one the corpus has never
        # said anything about, and a surface that offered to write on it, name children
        # under it or move it would be organizing by guess. The card explains instead of
        # showing controls that would each be a different kind of wrong.
        return {"node": node, "label": label, "kind": "unclassified",
                "parent": parent, "unclassified": True,
                "why": ("The corpus has not classified this node, so there is nothing "
                        "safe to do here yet. Classify it first "
                        "(audit_lcl_node_kinds).")}
    subtree = sorted(slug for slug in by_slug
                     if slug != node and slug.startswith(node + "-"))
    children = sorted(slug for slug in by_slug if parent_of(slug) == node)
    own = writings["by_node"].get(node)
    options = list(writings["options"].get(node, ()))
    if log is not None and log.is_document_node(node):
        # A SLOT is the document. Selecting one shows what it holds — which is not what
        # `by_node` answers, because that is keyed on the node POINTING at a document and
        # a slot points at nothing. Found by name, which is what a slot is called.
        own = next((entry for entry in _every(writings)
                    if _as_text(entry.get("name")) == node), None)
        options = []

    # Which nodes could take this one. A TYPE that is neither this node nor inside it,
    # and that holds no writing of its own — the leaf rule, asked here so the picker
    # cannot offer a parent `move_node` would refuse.
    # A SLOT hangs off the DOCUMENT branch, which on a subdivided tree is `1-2` and not
    # the meta root. Asked of the log, because "where slots hang" is a fact about the tree
    # and every reader that spelled it as `parent == meta_root` went silently blind.
    meta_root = _as_text(getattr(log, "meta_root", ""))
    structural = log.branch_roots() if log is not None else frozenset()
    # At or beneath a system tree's sandboxes branch the instance mints, and the card
    # offers none of the tree's verbs (`LocalDomainLog.is_minted`).
    minted = bool(log is not None and log.is_minted(node))
    on_branch = log is not None and log.is_document_node(node)
    # Two nodes are offered NOWHERE, and for the same reason `move_node` refuses them:
    #
    # * a SLOT is a document filed on the reserved branch. Moving it into the tree would
    #   take it off `log.slots()`, and the surface would stop listing it while the
    #   document sat there perfectly intact;
    # * the BRANCH itself is where every document in the sandbox is filed. Filing it under
    #   a topic would put them all inside one.
    # "(top level)" is where `move_node` files a node named to no parent: the top of
    # `objects` on a canonical tree (2026-09-08), beside the roots on any other. A node
    # already there is not offered it, as no node is offered the parent it has.
    top = log.object_root if log is not None and log.canonical else ""
    parents: list[dict[str, str]] = []
    if not on_branch and node not in structural and not minted:
        parents = ([{"value": "", "label": "(top level)"}]
                   if parent and parent != top else [])
        for slug, entry in sorted(by_slug.items()):
            if slug == node or slug.startswith(node + "-") or slug == parent:
                continue
            if _as_text(entry.get("node_kind")) != NODE_KIND_TYPE:
                continue
            if slug in writings["by_node"]:
                continue
            if slug in structural or (log is not None and (
                    log.is_document_node(slug) or log.is_minted(slug))):
                continue
            parents.append({"value": slug,
                            "label": f"{slug}  {_as_text(entry.get('label')) or slug}"})

    # What a delete would destroy, NAMED. The same list the server builds its refusal
    # from, so the dialog asks for exactly what the gate expects.
    doomed = [own["name"]] if own else []
    doomed += [entry["name"] for entry in options]
    for slug in subtree:
        if slug in writings["by_node"]:
            doomed.append(writings["by_node"][slug]["name"])
        doomed += [entry["name"] for entry in writings["options"].get(slug, ())]
    # And the FILES: a file's slot deleted with the branch takes its bytes with it.
    doomed_files = ([log.label_of(slot) or slot for slot in log.artifacts()
                     if slot == node or slot in subtree]
                    if log is not None else [])

    # The ONE document this node addresses — its own slot, or the one it denotes —
    # resolved once and carried two ways: as the Compendium address it OPENS at, and
    # as the canonical id the card can ask a FACE for.
    reserved = bool(on_branch and getattr(log, "is_reserved", lambda _s: False)(node))
    document_id = _document_id_of(
        _document_of(node, on_branch, log, anchor_name),
        {_as_text(entry.get("name")): entry for entry in _every(writings)})

    return {
        "node": node,
        "label": label,
        "kind": kind or "unclassified",
        "parent": parent,
        "parent_label": _as_text((by_slug.get(parent) or {}).get("label")),
        "parents": parents,
        "children": children,
        "subtree": len(subtree),
        # ...and a node the instance minted takes no writing: nothing on the card saves one
        # there, because the writer would refuse it.
        "note": ({**_writing_block(own, sandbox, node, log), "save": {}}
                 if minted and not own else _writing_block(own, sandbox, node, log)),
        "options": [
            {**_writing_block(entry, sandbox, node, log), **entry,
             "action": _domain.resolve_action(entry["text"], actions),
             "reference": _domain.action_reference(entry["text"])}
            for entry in options
        ],
        "is_decision": bool(options),
        # A slot IS a document. Selecting one shows what it holds and offers to retitle or
        # delete it; it never offers to hang a document on it, which is the one thing a
        # document cannot do.
        "is_slot": on_branch,
        "denotes": _as_text(getattr(log, "slot_of", lambda _n: "")(node)),
        # Where the DOCUMENT is, when this node addresses one. Selecting a document node
        # on the tree opens it at the Compendium's document level rather than in a second
        # inline reader here — that level already has the raw datum tab and the crumbs
        # back out to this tree.
        # Named `open_href` (2026-12-11; it was `open`): a door that serves this page to a
        # hosted client re-points every key named `href` or ending `_href` to its own
        # address, and under `open` this one was passed over. Measured at a client's door:
        # the node's Open went to the operator's portal, which that domain does not serve.
        "open_href": _document_href(sandbox, document_id),
        # VIEW (2026-10-26): the same document, drawn IN THE CARD through the viewscope
        # its archetype declares — the operator's "lens view … of a profile datum doc
        # associated with a node", fetched through the read-only tool-panels door
        # (`ROUTES["view_document"]`; no View is drawn on a host that hands none). Empty
        # wherever `open_href` is empty (a glyph, a source and a node denoting nothing address
        # no document), and ALSO for the two reserved slots: the log's own viewscope is
        # this surface, and a face of the anchor inside a card inside the tree it anchors
        # is a picture of a picture. Open still reaches both at the Compendium level.
        "document_id": "" if reserved else document_id,
        # A RESERVED slot is the anchor or the log. Listed, and never retitled or deleted:
        # every reader of a sandbox finds those two by name.
        "reserved": reserved,
        # The glyph this node wears, and whether it may wear one. A node on the ICON
        # branch is a glyph itself; giving it an icon would be a picture of a picture.
        "icon": _as_text(log.icon_of(node)) if log is not None else "",
        # A sandbox's own node is structure that a person DRESSES: its glyph is the
        # sandbox's face (`LocalDomainLog.is_identity`).
        "can_icon": bool(log is not None and log.subdivided and not log.is_icon_node(node)
                         and (log.is_identity(node) or not log.is_structural(node))),
        # A node holding a writing takes no children (the leaf rule) — stated here rather
        # than left for the client to re-derive, because the server enforces it again and
        # two derivations of one rule drift.
        # ...and a child is read by where it hangs, so the card offers one only where
        # the writer would define it (`LocalDomainLog.takes_no_child`, 2026-12-11).
        "can_child": (kind == NODE_KIND_TYPE and not own and not on_branch
                      and not (log is not None and log.takes_no_child(node))),
        # …and the same rule from the other side: a node with children says nothing of its
        # own. Under the log a document is ATTACHED rather than typed into, so what the
        # card offers is "add" and "attach", both of which need a title and a kind.
        "can_document": bool(meta_root) and kind == NODE_KIND_TYPE and not own
        and not on_branch and node not in structural and not children and not minted,
        # …and a document created UNDER this node, with a node of its own minted beside
        # the others. How a branch of objects grows; the rule is the log's, the same one
        # the writer refuses by.
        "can_document_under": _can_document_under(log, node, node_kind=kind, own=own),
        # A group goes above a node of a person's own arranging, and above no other
        # (`LocalDomainLog.takes_no_group_above`, the rule `insert_node` refuses by).
        "can_insert": (bool(parent) and not minted if log is None
                       else bool(kind) and not log.takes_no_group_above(node)),
        # Whether the name on the card can be typed over, by the rule `rename_node` refuses
        # by (`LocalDomainLog.keeps_its_name`): the structure is found by its names, a node
        # the instance minted is titled by the instance, and the anchor and the log are
        # found by theirs. Drawn read-only where it is False, so nobody types a name to be
        # told it is refused. Whether the node can MOVE is `parents` being non-empty: one
        # list, read by the control beside the name and by the button.
        "can_rename": not (log is not None and log.keeps_its_name(node)),
        "can_delete": (node not in structural) and not minted and (bool(parent) or len(
            [slug for slug in by_slug if not parent_of(slug)]) > 1),
        "delete_expect": label or node,
        "destroys": doomed,
        "destroys_files": doomed_files,
    }


def _writing_block(entry: Any, sandbox: str, node: str, log: Any) -> dict[str, Any]:
    """One writing as the CARD needs it: its text, and where a save or a delete goes.

    The routes are computed here, not chosen on the client, so a client that learned
    where a save goes could not learn it wrongly.

    A writing is a SLOT. It is saved by name (``save_note``, the slot's address) and
    deleted by deleting the slot — one verb, already gated, and already re-keying the
    slots after it. `save_node_note` remains the CREATE: a node with nothing on it yet
    has no slot to name. ``delete`` is ``None`` where that verb would refuse the slot.
    """
    del sandbox
    if not entry:
        return {"exists": False, "text": "", "name": "", "title": "", "kind": "",
                "confirm": "", "delete": None,
                "save": {"route": ROUTES["save_node_note"],
                         "fixed": {"node": node, "option": ""}}}
    name = _as_text(entry.get("name"))
    save = {"route": ROUTES["save_note"], "fixed": {"name": name}}
    # The bin deletes the SLOT, and `delete_node` refuses a slot a node still denotes. No
    # verb deletes a document from under the node that holds it and keeps the node, so
    # there the card offers no bin: until 2026-12-24 it drew one on every document, and on
    # the card of the node holding it every press was refused ("... still denote
    # document(s) or file(s) here"). The way is Detach, then the slot's own card; or the
    # node's Delete, which names the document it destroys.
    held = log is not None and bool(_as_text(log.node_of_slot(name)))
    delete = None if held else {
        "route": ROUTES["delete_node"],
        "fixed": {"node": name, "descendants": "delete"},
        "expect": _as_text(entry.get("confirm"))}
    return {
        "exists": True,
        "text": _as_text(entry.get("text")),
        "name": name,
        "title": _as_text(entry.get("title")),
        "kind": _as_text(entry.get("kind")),
        "confirm": _as_text(entry.get("confirm")),
        "save": save,
        "delete": delete,
    }


def _decorated(
    nodes: Any, writings: dict[str, Any], actions: dict[str, str], actions_root: str,
    log: Any = None, sandbox: str = "", anchor_name: str = "", known: Collection[str] = (),
) -> list[dict[str, Any]]:
    """The tree nodes, each carrying what it SAYS as well as where it sits.

    This is what lets the picture answer "which nodes hold documents" before anything is
    clicked — the one thing the split pane could never show, because it learned a node's
    writing only after that node was selected.

    Under the log it answers a second question the shape alone cannot: WHICH document.
    A node carries the slot it denotes, and the slot carries the node that denotes it —
    both ends of one thread, so the picture can draw it at both ends and the operator can
    follow it in either direction.
    """
    meta = _as_text(getattr(log, "slot_root", ""))
    by_name = {_as_text(entry.get("name")): entry for entry in _every(writings)}
    holder = ({entry.slot: node for node, entry in log.entries.items() if entry.slot}
              if meta else {})
    # WHAT IS BENEATH (2026-10-26). Every node that denotes a document, with the kind
    # of the document it denotes — read once off `by_node`, which is already in memory,
    # so a type's chip can say how many of the nodes under it carry a document without
    # a read: one prefix scan per node over the handful of nodes that denote.
    denoting = [(node, _as_text(entry.get("kind")))
                for node, entry in writings["by_node"].items()]
    from micyte.core.datum_ops import local_domain_convention as ldc

    known = set(known)
    # The documents no node points at, as the LOG counts them (`unassigned`): document slots
    # only, and never the anchor or the log itself. The Unassigned button's count is this
    # list's length and its filter keeps the nodes marked here. Until 2026-12-24 the page
    # worked the filter out for itself, as "a slot nothing denotes", which also took in
    # every glyph and both reserved slots: the button said 1 and found 14.
    loose = set(log.unassigned()) if log is not None else set()
    out: list[dict[str, Any]] = []
    for entry in nodes or ():
        slug = _as_text(entry.get("full_slug"))
        parent = _as_text(entry.get("parent_slug"))
        is_slot = log is not None and log.is_document_node(slug)
        own = by_name.get(slug) if is_slot else writings["by_node"].get(slug)
        options = () if is_slot else writings["options"].get(slug, ())
        slot = _as_text(log.slot_of(slug)) if meta else _as_text(
            (own or {}).get("name") if own else "")
        below = [kind for node, kind in denoting if node.startswith(slug + "-")]
        source = _pin_source(log, slug, known)
        out.append({
            **entry,
            # AN ARCHETYPE is drawn as its type's glyph inside corner brackets (2026-11-29,
            # the operator): a word of the `archetypes` vocabulary, or a pin naming the
            # archetype library. The glyph is the node's own; the frame is the surface's.
            "framed": bool(source.get("archetype")) or (
                log is not None and ldc.is_archetype_word(log, slug)),
            # Where a pin's document lives, so the surface can say so rather than call a pin
            # "unassigned" — a pin denotes a document in another sandbox, not nothing.
            "source": source or None,
            "doc": ({"name": own["name"], "lines": own["lines"],
                     "preview": own["preview"], "confirm": own["confirm"],
                     "kind": own.get("kind", ""), "title": own.get("title", "")}
                    if own else None),
            "options": [{"option": o["option"], "preview": o["preview"],
                         "action": _domain.resolve_action(o["text"], actions)}
                        for o in options],
            "is_decision": bool(options),
            # An ACTION is a child of the actions root: a word the tree has agreed on, not
            # a subject. Marked so the surface can draw the vocabulary apart from the
            # policy that references it.
            "is_action": bool(actions_root) and parent == actions_root,
            # A SLOT is a document filed on the meta branch. Drawn apart from the domain
            # because it is a different KIND of thing — the ledger, not the policy.
            "is_slot": is_slot,
            "slot": slot if not is_slot else "",
            # Which node denotes THIS slot, so the ledger end of the thread reads as a
            # sentence rather than as an orphan.
            "denoted_by": holder.get(slug, "") if is_slot else "",
            "unassigned": slug in loose,
            # The GLYPH this node wears, as a slot on the icon branch. The face is sent
            # once at the top of the payload rather than per node: a hundred nodes wearing
            # the circle is one drawing, not a hundred.
            "icon": _as_text(log.icon_of(slug)) if log is not None else "",
            # Where the DOCUMENT is. Selecting a document node on the tree navigates to
            # it (operator, 2026-08-20) rather than opening a second inline reader: the
            # Compendium already has a level for an open document, with the raw datum
            # tab and the crumbs back out, and a second one here would be a third way
            # of looking at the same rows.
            "open_href": _document_href(sandbox, _document_id_of(
                _document_of(slug, is_slot, log, anchor_name), by_name))
            if (is_slot or slot) else "",
            "can_child": _as_text(entry.get("node_kind")) == NODE_KIND_TYPE and not own
            and not is_slot,
            # Whether a document may be created UNDER this node (see the card's
            # `can_document_under`): carried per node so the graph's own menu can offer it.
            "can_document_under": _can_document_under(
                log, slug, node_kind=_as_text(entry.get("node_kind")), own=own),
            # How many nodes BENEATH this one denote a document — so the Director's
            # tree says that the profiles it shows have their datum documents, on the
            # type's own chip, before any of them is opened. The node's own document is
            # on its spine; this is its subtree's.
            "documents_below": len(below),
            # …and their one kind, when they are all of one kind: `3 msn_profile` is a
            # sentence, `3 (two kinds)` is a shrug, so the chip tags the first and says
            # only the number for the second.
            "kind_below": below[0] if below and all(k == below[0] for k in below) else "",
        })
    return out


#: How many documents one kind lists on the tree before its last node opens the List: the
#: registrar's 482 profiles are one kind, and a graph that drew them all would be a list
#: drawn as circles.
PLACED_LIMIT = 60


def _can_document_under(log: Any, node: str, *, node_kind: str, own: Any) -> bool:
    """May a document be created UNDER ``node``, with a node of its own minted beside the
    others? How a branch of objects grows: the tree has a meta root, the node is a type,
    it holds no document itself, and the log's grouping rule (the one the writer refuses
    by) allows it. The node card and the graph's menu both ask here; until 2026-11-23 each
    carried its own copy (the menu's asked of `slot_root`, which falls back to the meta
    root, so the two agreed; a third copy would not have had to)."""
    return (bool(_as_text(getattr(log, "meta_root", ""))) and node_kind == NODE_KIND_TYPE
            and not own and not _ld.grouping_refusal(log, node))


def _placed_nodes(engine: Engine, sandbox: str, log: Any, anchor_name: str) -> list[dict[str, Any]]:
    """The documents no node reaches, as the CONVENTION places them: under the objects
    branch, one kind per archetype (`local_domain_convention.placed_objects`).

    Read on every paint from the documents index — one query for the names, and the catalog
    index the shell has already read for their kinds — so a document made by any door is on
    the tree the next time it is drawn. Not rows of the log: each node says ``placed`` and
    offers no verb that would write to one; the kind's node is addressed under the objects
    branch by its archetype (``1-3/system_profile``) and a document by its place in it.

    Each placed document is labelled by its NAME: the rows-free index carries no title, so
    the name goes where `placed_objects` takes a label.
    """
    engine = as_engine(engine)
    root = _as_text(getattr(log, "object_root", ""))
    if not engine.configured or not sandbox or not root:
        return []
    from micyte.core.datum_ops import local_domain_convention as ldc

    from ._sandboxes import sandbox_document_names

    store = engine.store
    msn = _tree_owner(store, sandbox)
    try:
        held = sandbox_document_names(store, tenant_id="fnd", sandbox=sandbox, msn_id=msn)
        index = store.read_document_index({"tenant_id": "fnd"})
    except Exception:
        return []
    kinds = {_as_text(getattr(d, "document_id", "")): _as_text(getattr(d, "archetype", ""))
             for d in getattr(index, "documents", ()) or ()}
    documents = [(name, kinds.get(_as_text(document_id), ""), name)
                 for name, document_id in sorted(held.items())]
    out: list[dict[str, Any]] = []
    # The ARCHETYPE LIBRARY's documents are the types themselves: each wears its own type's
    # glyph, framed, rather than its group's mark (2026-11-29).
    library = sandbox == ldc.ARCHETYPE_LIBRARY_SANDBOX
    convention = ldc.from_log(log)
    for group in ldc.placed_objects(log, documents, convention, anchor_name=anchor_name):
        kind_id = f"{root}/{group['kind']}"
        members = group["documents"]
        out.append({
            "full_slug": kind_id, "parent_slug": root, "label": group["label"],
            "icon": group["glyph"], "placed": True, "class_node": group["class_node"],
            "doc": None, "options": [], "is_slot": False, "slot": "", "open_href": "",
            "documents_below": len(members), "kind_below": group["label"],
        })
        for number, member in enumerate(members[:PLACED_LIMIT], start=1):
            own = (log.glyph_slot(ldc.type_glyph(member["name"], convention))
                   if library else "")
            out.append({
                "full_slug": f"{kind_id}/{number}", "parent_slug": kind_id,
                "label": member["title"], "icon": own or group["glyph"], "placed": True,
                "framed": library,
                "doc": None, "options": [], "is_slot": False, "slot": "",
                "open_href": _document_href(sandbox, _as_text(held.get(member["name"]))),
            })
        if len(members) > PLACED_LIMIT:
            out.append({
                "full_slug": f"{kind_id}/more", "parent_slug": kind_id,
                "label": f"{len(members) - PLACED_LIMIT} more {group['label']}",
                "icon": group["glyph"], "placed": True, "doc": None, "options": [],
                "is_slot": False, "slot": "",
                "open_href": f"{WORKBENCH_UI_TOOL_ROUTE}?sandbox_filter={quote(sandbox)}&view=list",
            })
    return out


def _document_id_of(name: str, by_name: dict[str, Any]) -> str:
    """The canonical id of the document called ``name``, or ``""``.

    Empty when the log names a document the sandbox does not hold — a slot can outlive its
    document, and a link to nothing is worse than no link.
    """
    entry = by_name.get(_as_text(name))
    return _as_text((entry or {}).get("document_id"))


def _document_of(slug: str, is_slot: bool, log: Any, anchor_name: str = "") -> str:
    """The document NAME a tree node addresses: its own slot, or the one it denotes.

    ``anchor_name`` because slot ``1-1`` names the sandbox's ANCHOR, which is called
    ``anchor`` or ``anthology`` depending on when the sandbox was made. Without it that
    one slot resolves to nothing and the anchor becomes the single document on the tree
    with no way to open it — measured on the migrated BPW tree before this was passed.
    """
    slot = slug if is_slot else _as_text(log.slot_of(slug) if log is not None else "")
    if not slot:
        return ""
    if log is None:
        return slot
    return _as_text(log.document_name_of_slot(slot, anchor_name=anchor_name))


def document_href(sandbox: str, document_id: str) -> str:
    """The address a document opens at, for a caller that has just made one."""
    return _document_href(sandbox, document_id)


def _document_href(sandbox: str, document_id: str) -> str:
    """The Compendium address of one document in one sandbox.

    Built here because the surface needs a real link and the client must not assemble
    one: a URL composed on the client is a second statement of the address grammar, and
    the level-honest-query rule (2026-08-16) is enforced on the server.

    The ``document`` param is the CANONICAL ID, never the short name. The workbench
    resolves it by matching ``document_rows``' ids, and a name that matches none of them
    is not an error there — it silently falls back to the sandbox's preferred document,
    which is the anchor. So a link built from a name opened the anchor for every document
    on the tree, and the page looked like it had worked.
    """
    if not document_id or not sandbox:
        return ""
    return (f"{WORKBENCH_UI_TOOL_ROUTE}?sandbox_filter={quote(sandbox)}"
            f"&document={quote(document_id)}")


class LclEditorViewer:
    """The lcl node graph beside whatever the selected node can be edited into."""

    tool_id = "lcl_editor"
    writes = (
        DeclaredWrite(document_kind="lcl_type", action="define_type"),
        DeclaredWrite(document_kind="lcl_type", action="delete_type"),
        DeclaredWrite(document_kind="lcl_type", action="define_record_type"),
        DeclaredWrite(document_kind="lcl_instance", action="create_instance"),
        DeclaredWrite(document_kind="lcl_instance", action="save_instance"),
        DeclaredWrite(document_kind="lcl_instance", action="delete_instance"),
        # The SAMRAS re-address verb (the name-first tree): a grouping node takes the
        # selection's address, the subtree re-keys, node notes follow. Non-destructive.
        DeclaredWrite(document_kind="lcl_type", action="insert_node"),
        # A SECOND top-level branch, beside `1`. Declared apart from `define_type`
        # because it is the one write here that changes the tree's shape at its widest
        # point, and an operator narrowing a grant should be able to allow growing an
        # existing branch while withholding starting a new one.
        DeclaredWrite(document_kind="lcl_type", action="define_root_type"),
        # The three restructuring verbs the domain card offers. Separately declared for
        # the same reason as above, and because they are not alike: a rename moves
        # nothing, a move re-keys two branches, and a delete destroys writings. An
        # operator narrowing a grant can allow tidying labels while withholding the verb
        # that can empty a branch.
        DeclaredWrite(document_kind="lcl_type", action="rename_node"),
        DeclaredWrite(document_kind="lcl_type", action="move_node"),
        DeclaredWrite(document_kind="lcl_type", action="delete_node"),
        # The document verbs. Separately declared because they are a different KIND of
        # write from the structural ones: creating a document adds a datum document to the
        # sandbox, attaching only changes which node denotes one, and an operator narrowing
        # a grant should be able to allow re-filing what exists while withholding creation.
        DeclaredWrite(document_kind="lcl_document", action="create_document"),
        DeclaredWrite(document_kind="lcl_document", action="attach_document"),
        DeclaredWrite(document_kind="lcl_document", action="detach_document"),
        # A FILE kept as a document and the slot that names it (2026-09-11): the artifact
        # twin of create_document, under the artifact branch's kind rather than the
        # documents branch. Declared here because the slot is a tree write whatever the
        # surface that posts it — Enchir's project page uploads through it, and the
        # route resolves the owner from the action, never from the poster.
        DeclaredWrite(document_kind="lcl_document", action="file_artifact"),
        # Its own declaration, and separately grantable for the same reason attach is: an
        # icon changes how a tree READS and never what it holds, so an operator narrowing
        # a grant can allow the polish and withhold the filing.
        DeclaredWrite(document_kind="lcl_document", action="set_node_icon"),
        # The WRITING verbs, owned here since `note_manager` retired with the name
        # convention (2026-08-20). An action has one owning tool and `_write_owners`
        # RAISES on a second declaration, so this is a move, not a copy.
        DeclaredWrite(document_kind="note", action="save_note"),
        DeclaredWrite(document_kind="note", action="save_node_note"),
    )
    label = "LCL Editor"
    # UI copy: the rail hover, one sentence from the user's side.
    summary = "Select a node in the graph to name types, add records, or write notes."
    route = WORKBENCH_UI_TOOL_ROUTE
    applies_to_archetype: tuple[str, ...] = SamrasStructureViewer.applies_to_archetype
    applies_to_source_kind: tuple[str, ...] = ()
    wants_surface_query = True
    # Launched by address (?tool=lcl_editor), opening on the active instance's own
    # structure — the instance switcher's answer, never a sandbox named in code.
    #: Every instance defines its own classification, so this is generic — but it needs a
    #: document to edit. An instance without an `lcl` has nothing for it to open.
    requires = ToolRequirement(
        documents=(
            DocumentRequirement(
                name=LCL_DOCUMENT, archetype="local_domain_log",
                why="the classification nodes this edits"),
        ),
    )
    # Demoted from the rail (calendar-only rail, 2026-08-16): the editor now opens
    # by OPENING a sandbox's `lcl` document in the Compendium, and stays composed
    # as Oveure's Domain tab. The capability moved into the document layer; the
    # tool stayed the one implementation of it.
    core = False

    @engine_handed
    def build_panel_payload(
        self,
        *,
        engine: Engine,
        sandbox_id: str,
        document_id: str,
        datum_address: str,
        extra_query: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        eq = extra_query or {}
        structure = _as_text(eq.get("samras_structure")) or _LCL_STRUCTURE
        tree = LocalDomainViewer().build_panel_payload(
            engine=engine,
            sandbox_id=sandbox_id,
            document_id=document_id,
            datum_address=datum_address,
            extra_query={"samras_structure": structure},
        )
        if tree.get("error"):
            return {**tree, "schema": _SCHEMA, "container": "domain_surface"}

        sandbox = _as_text(tree.get("sandbox_id")) or _as_text(sandbox_id)
        node = _as_text(eq.get(_SELECT_PARAM))

        # ONE read of everything this sandbox says — shared by the picture and the card.
        # Two readers of the writings would be two answers to "what does this instance
        # hold", and the operator would have no way to tell which one ran.
        writings, log, anchor_name = _writings(engine, sandbox)
        nodes = tree.get("nodes", ())
        actions_root = _domain.actions_root(nodes)
        actions = _domain.actions_index(nodes)

        payload: dict[str, Any] = {
            "schema": _SCHEMA,
            "container": "domain_surface",
            "sandbox_id": sandbox,
            # Its name, for the disc at the head of the tree: the words the Docs bar's switch
            # and the disc that opened this page print.
            "sandbox_title": sandbox_display_name(sandbox),
            "structure": _as_text(tree.get("structure")) or structure,
            "structures": tree.get("structures", []),
            "select_param": _SELECT_PARAM,
            "selected_node": node,
            "actions_root": actions_root,
            "actions": [{"node": address, "label": label}
                        for address, label in sorted(actions.items())],
            # The tree's own nodes, then the documents it does not reach, placed under the
            # objects branch by kind — the convention's default organization (2026-11-22).
            "nodes": [*_decorated(nodes, writings, actions, actions_root, log, sandbox,
                                  anchor_name, known=_pin_sandboxes(engine, log)),
                      *_placed_nodes(engine, sandbox, log, anchor_name)],
            "denoted_count": tree.get("denoted_count", 0),
            "defined_count": tree.get("defined_count", 0),
            "undenoted_nodes": tree.get("undenoted_nodes", []),
            "undenoted_reason": tree.get("undenoted_reason", ""),
            "routes": ROUTES,
            "limits": {"line_chars": _LINE_CHARS, "note_chars": _NOTE_CHAR_BUDGET,
                       "title_chars": _ld.TITLE_CHARS},
            # The document ledger, as data: where it lives, what kinds this surface can
            # create, and every slot with its title. The attach picker reads `slots` and
            # shows the TITLES, which is the operator's whole point about it — a picker
            # listing `1-7` beside `1-8` asks somebody to remember which is which.
            "log": _ledger(log, writings),
            # Where a branch named at the top of the tree is filed, so the dialog that asks
            # for its name says what will happen: under `objects` on a tree that keeps one
            # root, beside the roots on any other (`define_root_type`'s own rule).
            "top_level": _top_level(log),
            # Every glyph this sandbox holds, decoded ONCE. The tree draws from it by slot
            # and the card's picker lists it by title, so "what glyphs are there" has one
            # answer on the screen instead of two that can disagree.
            "icons": icon_faces(engine, sandbox, log),
            "empty_text": "This local domain holds no nodes yet.",
            # The instance this tree was read AS — the request's scope, carried so a
            # read the card makes later (the View act's face) names the same instance
            # when the shell's own global is not set, as in a tool-panels overlay.
            "msn_id": active_instance_msn(),
        }
        # HOW IT OPENS, decided here for every host: `objects` open one level, the meta
        # root named as the fold. First-paint only; a hub that wants more folded
        # (Enchir) extends `collapse` after this.
        payload["collapse"], payload["expand"] = _opening(log)
        if node:
            payload["card"] = _card(
                engine, sandbox, node, tree, writings, actions, log,
                anchor_name)
            if payload["card"].get("can_icon"):
                payload["library_icons"] = _library_faces(engine, log)
            panes = _record_panes(engine, sandbox, node, tree,
                                  noted=writings["by_node"],
                                  childless=bool(log is not None and log.takes_no_child(node)))
            if panes:
                payload["panes"] = panes
        return payload


# Self-register on import.
register(LclEditorViewer())
