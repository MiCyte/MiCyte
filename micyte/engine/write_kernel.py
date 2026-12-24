"""What every write verb does around its own rows.

A verb that changes a sandbox reads the sandbox's documents, changes some rows, and commits.
What the rows are is the verb's own business. Three things around them are the same for every
verb, and each is here once:

* :func:`load_live` reads one sandbox's documents by short name. The anchor answers to
  ``anchor`` and the local domain to both of its names, whatever each is called in the
  store, and a sandbox name several instances hold is refused until the msn says whose.
* :func:`recompiled_anchor` gives the anchor whose local-domain magnitude denotes the node set
  the write leaves. A verb that mints or removes a node calls it, or the tree a reader draws
  from the magnitude and the rows that define its nodes say different things.
* :func:`persist` commits every document of one write in a single transaction.

Beside them: whose sandbox was loaded (:func:`owner_msn`), and whose a caller means before
anything is loaded (:func:`owner_of`), the name a document already carries
(:func:`own_name`), the highest ordinal a family has used (:func:`next_idx`), whether a tree
can spare the nodes a verb would drop (:func:`hard_delete_safe`), the shape a verb answers a
refusal in (:func:`refusal`), the refusal for a sandbox name several instances hold
(:func:`held_by_several`, :func:`several_hold`), the words for a sandbox whose numbering
nobody knows (:data:`NO_NUMBERING`), the title the local domain gives a node
(:func:`node_label`), and
the typed confirmation a destructive verb checks (:func:`expected_confirmation`,
:func:`confirmation_ok`, :func:`selection_confirmation`).

Nothing here knows which verb is calling or what kind of document it writes.
"""

from __future__ import annotations

import dataclasses
import re
from collections.abc import Sequence
from typing import Any

from micyte.agro.doc_lib import TENANT, _as_rows, _finalize
from micyte.core.document_naming import document_in_sandbox
from micyte.core.instance_baseline import LCL_DOCUMENT
from micyte.ports.datum_store import AuthoritativeDatumDocumentRequest


def refusal(message: str) -> dict[str, Any]:
    """What a write verb answers when it declines: nothing was written, and why."""
    return {"ok": False, "error": message}


def held_by_several(store: Any, sandbox: str, said: Exception) -> dict[str, Any]:
    """The refusal for a sandbox NAME several instances hold, when nothing says whose.

    ``said`` is what the store's door raised. Its sentence lists every instance that holds
    the name, and those are not the caller's to be told: the refusal keeps the count and
    names none of them. The index is the second reading, for a store whose sentence carries
    no count.
    """
    found = re.search(r"held by (\d+) instances", str(said))
    if found:
        count = int(found.group(1))
    else:
        index = store.read_document_index(AuthoritativeDatumDocumentRequest(tenant_id=TENANT))
        count = len({d.document_id.split(".")[1] for d in index.documents
                     if document_in_sandbox(d.document_id, sandbox)})
    return several_hold(sandbox, count)


#: What a verb says of a sandbox whose numbering nobody knows. The registry's own error
#: names the instance the sandbox was asked for; a refusal names nobody. A sentence, and so
#: not one of the functions ``__all__`` lists: the verbs that say it import it by name.
NO_NUMBERING = ("no numbering is known for this sandbox — its anchor names no base, and "
                "none has been claimed for it")


def several_hold(sandbox: str, count: int) -> dict[str, Any]:
    """The same refusal, for a verb that has counted the holders itself: how many instances
    hold a sandbox of this name, and none of them named."""
    return refusal(
        f"{count} instances hold a sandbox named {sandbox!r}; the write "
        "needs the msn_id to land in the right books")


# --------------------------------------------------------------------------- #
# Reading what a write starts from
# --------------------------------------------------------------------------- #
def load_live(store: Any, needed: Sequence[str], *, sandbox: str, msn_id: str = ""):
    """One sandbox's documents keyed by short name, or ``(None, refusal)``.

    ``needed`` names the documents the verb cannot go on without; a missing one is refused by
    name. No sandbox is assumed: an empty ``sandbox`` is refused, never resolved to one.

    ``msn_id`` says WHICH instance's sandbox. Several instances may each hold a sandbox of
    one name (every instance has a ``system``). Blank still resolves a name only one of them
    holds; a name several hold is refused, never merged. Merged, the answer was the union
    of their documents, and "the local domain" was whichever one the catalog yielded last.

    The anchor is also keyed ``"anchor"`` whatever its reserved name says in the store. An
    instance's core anchor is called ``anthology``, and a lookup by the one literal made every
    core sandbox's tree read-only.

    The local domain is keyed under both of its names for the same reason: it is ``lcl`` in a
    sandbox made before the rename and ``lcl_domain`` after, and a rename of a live document
    is two moves (what the code expects and what the store holds) that cannot be
    simultaneous. Keying both lets them happen in either order with no window in which every
    write to the tree refuses.
    """
    if not sandbox:
        return None, refusal("no sandbox specified")
    # ONE sandbox is read, not the catalog. The store's door refuses a sandbox NAME several
    # instances hold unless the msn says which; that refusal is this loader's own sentence,
    # so it is caught and said here.
    from micyte.adapters.sql.datum_store import AmbiguousSandboxError
    from micyte.core.document_naming import ANCHOR_DOCUMENT_NAMES
    from micyte.core.instance_baseline import LOCAL_DOMAIN_NAMES

    msn = str(msn_id or "").strip()
    live: dict[str, Any] = {}
    holders: set[str] = set()
    try:
        documents = store.read_documents_by_sandbox(tenant_id=TENANT, sandbox=sandbox, msn_id=msn)
    except AmbiguousSandboxError as exc:
        return None, held_by_several(store, sandbox, exc)
    for d in documents:
        if not document_in_sandbox(d.document_id, sandbox, msn_id=msn):
            continue
        holders.add(d.document_id.split(".")[1])
        live[d.document_id.split(".")[3]] = d
    if len(holders) > 1:
        return None, several_hold(sandbox, len(holders))
    if "anchor" not in live:
        anchored = next(
            (live[name] for name in ANCHOR_DOCUMENT_NAMES if name in live), None)
        if anchored is not None:
            live["anchor"] = anchored
    domain = next((live[name] for name in LOCAL_DOMAIN_NAMES if name in live), None)
    if domain is not None:
        # BOTH keys. The canonical one is what callers ask for; the earlier one stays, so a
        # `live[LCL_DOCUMENT]` reads the right document instead of raising KeyError in a
        # write path.
        for key in LOCAL_DOMAIN_NAMES:
            live.setdefault(key, domain)
    for n in needed:
        if n not in live:
            return None, refusal(f"{sandbox}.{n} not found")
    problem = _claimed_by_its_anchor(live, sandbox=sandbox, msn_id=msn)
    if problem:
        return None, refusal(problem)
    return live, None


def owner_msn(live: dict[str, Any], msn_id: str = "") -> str:
    """Whose sandbox ``live`` (a :func:`load_live` result) was loaded from: ``msn_id`` when
    the caller named it, else the instance its local domain's canonical id names (its
    anchor's, where the sandbox has no tree), ``""`` for an id that is not canonical.
    Splitting the id on ``.`` instead answers the wrong segment for an id that is not
    canonical."""
    from micyte.core.document_naming import CanonicalNameError, parse_canonical_document_id

    named = str(msn_id or "").strip()
    if named:
        return named
    held = live.get(LCL_DOCUMENT) or live.get("anchor")
    if held is None:
        return ""
    try:
        return parse_canonical_document_id(str(held.document_id)).msn_id
    except CanonicalNameError:
        return ""


def owner_of(store: Any, *, sandbox: str, msn_id: str = "", tenant_id: str = TENANT) -> str:
    """Whose sandbox a caller means, for a verb that must know before it loads anything.

    The store's own order, which :func:`load_live` gets from the store by reading: the msn
    the caller named; else the one instance that holds a sandbox of this name, whoever is
    in scope (a scope says which among several, and never narrows); else, among several,
    the instance in scope. ``""`` where that settles nobody: no instance holds the name, or
    several do and nothing says which.
    """
    named = str(msn_id or "").strip()
    if named:
        return named
    holders = store.sandbox_holders(tenant_id=tenant_id, sandbox=sandbox)
    if len(holders) == 1:
        return next(iter(holders))
    if not holders:
        return ""
    from micyte.core.instance_scope import active_instance_msn

    return str(active_instance_msn() or "").strip()


def _claimed_by_its_anchor(live: dict[str, Any], *, sandbox: str, msn_id: str) -> str:
    """Make the field registry agree with an anchor made from the base; ``""``, or why it
    cannot.

    The registry answers "which numbering does this sandbox speak" from claims held in the
    process, and for a pair nobody claimed it answers for the sandbox's NAME. An anchor made
    from the base this package ships says which numbering it is by what it holds
    (:func:`micyte.core.msl.made_from`), whoever opened the store and whatever they claimed.
    So the ANCHOR is asked first: its pair is claimed for the base's numbering where the
    process had not, and every reader a verb goes on to call is answered the same. An
    anchor that names no base costs one dictionary read and is left to the registry.
    """
    from micyte.core import msl
    from micyte.core.datum_ops import field_registry as fr

    anchor = live.get("anchor")
    if anchor is None or not msl.said_base(anchor):
        return ""
    owner = owner_msn(live, msn_id)
    if not owner or fr.claimed_namespace(owner, sandbox) == fr.MSL:
        return ""
    if not msl.made_from(msl.load_base(), anchor):
        return ""
    try:
        fr.register_instance_namespace(owner, sandbox, fr.MSL,
                                       source="an anchor made from the MSL base")
    except ValueError:
        return (f"{sandbox}'s anchor is made from the MSL base, and this process holds "
                "another numbering for that sandbox; nothing is written until they agree")
    return ""


def agree_with_anchor(store: Any, *, sandbox: str, msn_id: str, tenant_id: str = TENANT) -> str:
    """For a verb that never loads the sandbox: the agreement :func:`load_live` makes with
    the anchor, at the cost of reading the anchor, and only for a pair the process holds no
    claim for. ``""``, or why the write cannot go on."""
    from micyte.core.datum_ops import field_registry as fr

    msn = str(msn_id or "").strip()
    if not msn or fr.claimed_namespace(msn, sandbox):
        return ""
    anchor_id = store.anchor_document_id(tenant_id=tenant_id, sandbox=sandbox, msn_id=msn)
    anchor = (store.read_authoritative_document(tenant_id=tenant_id, document_id=anchor_id)
              if anchor_id else None)
    if anchor is None:
        return ""
    return _claimed_by_its_anchor({"anchor": anchor}, sandbox=sandbox, msn_id=msn)


def numbering_of(live: dict[str, Any], *, sandbox: str, msn_id: str = "") -> str:
    """Which numbering the sandbox ``live`` was loaded from speaks.

    The registry is asked for the PAIR: the owner the tree was loaded from, never the msn
    as the caller gave it. A caller that names no msn and has nobody in scope was answered
    for the sandbox's name, which for a sandbox numbered by a claim is another numbering or
    none. :func:`load_live` has already made the registry agree with an anchor made from
    the base, so the anchor's answer is the one given here.

    What comes back is a numbering and nothing else: ask the registry about it with the
    lookups that read a numbering exactly (``address_in``, ``marker_in``, ``markers_in``).
    Raises ``KeyError`` for a sandbox no numbering is known for, as the registry does.
    """
    from micyte.core.datum_ops import field_registry as fr

    return fr.namespace_for_sandbox(str(sandbox or ""), msn_id=owner_msn(live, msn_id))


def own_name(document: Any) -> str:
    """The canonical short name a document already carries.

    A re-finalize is not a RENAME. A writer that passes a literal name into the canonical id
    renames the document to that literal on its next write.
    """
    from micyte.core.document_naming import parse_canonical_document_id

    return parse_canonical_document_id(str(document.document_id)).name


def next_idx(rows: Sequence[Any], prefix: str) -> int:
    """Highest N among addresses ``{prefix}N[-...]`` (0 if none)."""
    mx = 0
    for r in rows:
        a = r.datum_address
        if a.startswith(prefix):
            try:
                mx = max(mx, int(a[len(prefix):].split("-")[0]))
            except ValueError:
                pass
    return mx


# --------------------------------------------------------------------------- #
# Writing
# --------------------------------------------------------------------------- #
def recompiled_anchor(anchor_doc: Any, node_set: set[str]) -> tuple[Any, str]:
    """``anchor_doc`` with ITS lcl-SAMRAS magnitude recompiled for ``node_set``, and its hash.

    The rows are core's (:func:`micyte.core.datum_ops.samras_deps.recompiled_anchor_rows`),
    so a store's first seed and every verb after it recompile through one implementation.
    The magnitude's row is DISCOVERED by its label, never assumed at an address: it sits at
    different addresses in different numberings, and a fixed address once replaced another
    magnitude and reported success. Only the bitstream moves. An anchor with no such row is
    REFUSED (``InvalidSamrasStructure``), never returned unchanged: unchanged, the verb
    reports success over a tree its anchor does not denote.

    What is added here is the finalize, under the document's OWN name and never the literal
    ``"anchor"``: an instance's core anchor is called ``anthology``, and finalizing it as
    ``anchor`` would rename it on the first write to its tree.
    """
    from micyte.core.datum_ops.samras_deps import recompiled_anchor_rows

    rows = recompiled_anchor_rows(anchor_doc, node_set, name="lcl")
    name = str(anchor_doc.document_id).split(".")[3]
    return _finalize(dataclasses.replace(anchor_doc, rows=tuple(rows)), name or "anchor")


def hard_delete_safe(node_set: set[str], drop: set[str]) -> bool:
    """Would dropping ``drop`` from ``node_set`` leave a VALID SAMRAS tree?

    The magnitude is recompiled on every write, and the validator requires roots contiguous
    from 1 and child ordinals contiguous from 1 under every parent. So a node can only be
    hard-deleted from the TAIL: dropping the first of two children leaves their parent with
    children [2], which the recompile rejects outright. The same holds in the middle of any
    run of siblings.

    A caller retires instead when this answers False. Retiring is always structurally safe
    (it keeps every node), and a hard delete stays available for the common case, dropping
    the newest child, so an edit-and-save loop does not leave a subtree behind per edit.
    """
    keep = node_set - drop
    by_parent: dict[str, list[int]] = {}
    for n in keep:
        parent, _, last = n.rpartition("-")
        try:
            ordn = int(last or n)
        except ValueError:
            return False
        by_parent.setdefault(parent or "<root>", []).append(ordn)
        if parent and parent not in keep:
            return False  # would orphan a kept node
    return all(sorted(o) == list(range(1, len(o) + 1)) for o in by_parent.values())


def persist(store: Any, live: dict[str, Any], updates: list[tuple[str, Any, str, bool]],
            meanings: Sequence[Any] = ()) -> None:
    """Commit every document of one write in a SINGLE transaction.

    ``updates`` is ``(key in live, document, hash, is the anchor)`` for each document; a key
    ``live`` does not hold is a new document.

    A verb that mints a node writes the local domain, recompiles the anchor to match, and
    writes the document the node is for: three documents for one act. Committed one at a
    time, a failure on the third leaves the first two: a node nobody asked for, denoted by an
    anchor that says it exists, with no row citing it, while the verb answers that nothing
    was written. One transaction makes the write all or nothing, and reads the catalog once
    instead of once for each document.

    The store's index rows are the door's too, in the same transaction: each is keyed by
    the name in the DOCUMENT's own id (the key ``"anchor"`` is a lookup alias, and the
    document under it may be an ``anthology``), kept under the row it had, stamped with this
    write's clock. Nothing writes the index after the door. ``updates`` still carries each
    document's hash and anchor flag for the verbs that compute them; the door reads both off
    the document.

    **The instance's own tree rides here.** ``meanings`` is what the verb says its write
    means for the tree its instance keeps (``micyte.engine.local_domain.keeping``: a
    version fixed, a sandbox made). One meaning is read off the write itself, so no verb
    can forget it: a write that changes what a sandbox calls itself (the label of its
    identity node, whichever verb changed it) retitles the sandbox's node. An instance
    that keeps no tree costs this one index lookup and is written as it always was.
    """
    replacements = [
        # None prior: append a new document
        (live[name].document_id if name in live else None, doc)
        for name, doc, _hash, _is_anchor in updates
    ]
    known: dict[str, bool] = {}
    said = [*meanings, *_named_anew(store, live, updates, known)]
    if said:
        from micyte.engine.local_domain import keeping

        replacements = keeping.ride(store, replacements, said, known=known)
    store.replace_documents_efficient(tenant_id=TENANT, replacements=replacements)


def _own_label(lcl_document: Any) -> str:
    """What the sandbox whose tree this is calls itself: the label of its identity node,
    ``""`` when the tree defines none."""
    from micyte.core.datum_ops import local_domain as ld

    log = ld.read_log(lcl_document)
    return str(log.label_of(log.sandbox_node) or "") if log.sandbox_node else ""


def _named_anew(store: Any, live: dict[str, Any],
                updates: list[tuple[str, Any, str, bool]], known: dict[str, bool]) -> list[Any]:
    """A ``Named`` for each local domain in ``updates`` whose sandbox calls itself something
    it did not before this write, where its instance keeps a tree. Asked in that order: the
    index first, the two trees only when there is a tree to keep."""
    from micyte.core.instance_baseline import LOCAL_DOMAIN_NAMES
    from micyte.engine.local_domain import keeping

    found: list[Any] = []
    for name, document, _hash, _is_anchor in updates:
        if name not in LOCAL_DOMAIN_NAMES or name not in live:
            continue
        msn, sandbox, _name = keeping.own_of(getattr(document, "document_id", ""))
        if not sandbox or not keeping.kept(store, msn, known):
            continue
        now = _own_label(document)
        if now and now != _own_label(live[name]):
            found.append(keeping.Named(msn, sandbox, now))
    return found


# --------------------------------------------------------------------------- #
# The typed confirmation a destructive verb checks
# --------------------------------------------------------------------------- #
# A delete replaces a document in place, so there is no earlier version to restore. The
# person types the thing's own name back before it goes, and the SERVER checks it: a dialog
# in the browser is a suggestion, and the verb is reachable without one. Typing the name also
# fails closed on a stale page, since a rename elsewhere changes what the form is asking
# for. Every destructive verb shares these three functions, so no two of them come to ask
# with different strength. What each verb asks FOR is still its own: the name a record
# shows, the label a map draws, the size of a selection.
def node_label(lcl_doc: Any, node: str) -> str:
    """The title the local domain's definition row gives ``node``, or ``""``.

    A destructive verb asks for the name the SURFACE displays, and for a node of the tree
    that is this. A definition row is read in whichever family it lives in: a node that
    denotes a document keeps its row at ``4-3-*``, and a lookup that read ``4-2-*`` alone
    would answer ``""`` for exactly the nodes somebody has said the most about.
    """
    from micyte.core.datum_ops.local_domain import is_definition_address

    for row in _as_rows(lcl_doc) if lcl_doc is not None else ():
        head = row.raw[0] if isinstance(row.raw, list) and row.raw else None
        if (not is_definition_address(row.datum_address) or not isinstance(head, list)
                or len(head) < 3 or str(head[2]) != node):
            continue
        tail = row.raw[1] if len(row.raw) > 1 else []
        return str(tail[0]).strip() if tail else ""
    return ""


def expected_confirmation(*candidates: Any) -> str:
    """The text a destructive verb asks for: the first candidate that is not blank.

    Callers pass the most recognizable first: the displayed name, then the node's label, then
    its address. The fallbacks are not decoration. A name can be blank (an optional first
    field, a thing made before naming was required), and a delete that cannot be confirmed is
    a delete that cannot happen.
    """
    for candidate in candidates:
        text = str(candidate or "").strip()
        if text:
            return text
    return ""


def confirmation_ok(confirm: Any, expected: str) -> bool:
    """Trimmed, case-insensitive. Exact enough to be deliberate, forgiving of a stray capital."""
    return str(confirm or "").strip().casefold() == str(expected or "").strip().casefold()


def selection_confirmation(names: Sequence[Any], *, noun: str) -> str:
    """What a BULK destructive verb asks for, the size of what is about to go: ``3 plots``.

    One item still asks for its own name, because it has one. Several have no single name, and
    asking for one of them (or for the word "delete") would confirm something other than the
    operation: the SIZE is the part the person has to have looked at.
    """
    if len(names) == 1:
        return expected_confirmation(names[0], f"1 {noun}")
    return f"{len(names)} {noun}s"


__all__ = [
    "agree_with_anchor", "confirmation_ok", "expected_confirmation", "hard_delete_safe",
    "held_by_several", "load_live", "next_idx", "node_label", "numbering_of", "own_name",
    "owner_msn", "owner_of", "persist", "recompiled_anchor", "refusal",
    "selection_confirmation", "several_hold",
]
