"""An instance keeping its own tree true to its store.

The system tree lists the sandboxes an instance holds and the documents of them that have
an address others use (``docs/standards/mpi/system-tree.md``). Things come and go in a
store through many verbs; each of them says here what its write means for the tree, and
the tree is written in that verb's own transaction:

    Made      a sandbox was given its tree           -> its node, if it has none
    Named     a sandbox now calls itself something   -> its node's title
    Fixed     a version of a document was fixed      -> the source's node if the document
                                                        had none, and a version under it
    Renamed   a document was re-keyed                -> its source's node follows

:func:`ride` is the one way in. It is handed the documents a verb is about to commit and
what that write means, and answers the documents to commit instead: the verb's own, with
the instance's tree beside them. A verb that wrote the system sandbox's own tree gets that
tree back with the instance's change made on top of it, so one transaction never holds two
copies of a document.

**An instance that keeps no tree is not written.** A system sandbox with no seats document
is a sandbox and not yet an instance's tree (``system_tree.keepers``): the verb's documents
come back as they were, after one lookup in the store's index. **A tree that is kept and
cannot be read refuses the verb**, by name: going on would leave a sandbox its instance
does not number, with nothing to say so.

Nothing is retired here. A retirement is for good, so it is asked for
(``micyte.engine.calls``), never inferred from what a store no longer holds.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from micyte.core import msl
from micyte.core.document_naming import CanonicalNameError, parse_canonical_document_id
from micyte.domains import system_tree
from micyte.domains.system_tree import minting, rows
from micyte.domains.system_tree import resolve as resolving
from micyte.domains.system_tree.rows import SEATS_DOCUMENT
from micyte.domains.system_tree.tree import ROOT, SystemTreeError, Tree

Pair = tuple[str | None, Any]


@dataclass(frozen=True)
class Made:
    """The sandbox was given its tree."""

    msn_id: str
    sandbox: str
    title: str = ""


@dataclass(frozen=True)
class Named:
    """The sandbox now calls itself ``title``."""

    msn_id: str
    sandbox: str
    title: str


@dataclass(frozen=True)
class Fixed:
    """A version of ``sandbox``'s ``document`` was fixed at ``hash`` (``sha256:`` and 64
    hex digits, or the 64 digits alone)."""

    msn_id: str
    sandbox: str
    document: str
    hash: str


@dataclass(frozen=True)
class Renamed:
    """``sandbox``'s document ``was`` is now stored as ``now``."""

    msn_id: str
    sandbox: str
    was: str
    now: str


Meaning = Made | Named | Fixed | Renamed


def titled(name: str) -> str:
    """What a node is titled when it is minted for a thing stored under ``name``: the name
    read as a sentence, its words spelled as they are everywhere else
    (``micyte.core.instances.sentence_token``).

    One table of words, not a second one here. A title-case of this module's own wrote
    ``Agnet`` for a sandbox its owner spells ``AgNet``, which that table had already been
    taught; and a title is written into a tree, where a wrong spelling stays until
    somebody retitles the node."""
    from micyte.core.instances import sentence_token

    return sentence_token(name)


def keeps(store: Any, msn_id: str, *, tenant_id: str = system_tree.TENANT) -> bool:
    """Whether ``msn_id`` keeps a system tree in ``store``: one lookup in the index."""
    return bool(msn_id) and bool(store.document_id_for(
        tenant_id=tenant_id, sandbox=system_tree.CORE_SANDBOX, name=SEATS_DOCUMENT,
        msn_id=msn_id))


def kept(store: Any, msn_id: str, known: dict[str, bool], *,
         tenant_id: str = system_tree.TENANT) -> bool:
    """:func:`keeps`, asked once for each instance in ``known``."""
    if msn_id not in known:
        known[msn_id] = keeps(store, msn_id, tenant_id=tenant_id)
    return known[msn_id]


def _full_hash(digest: str) -> str:
    return "sha256:" + rows.bare_hash(digest)


def _numbered(tree: Tree, sandbox: str) -> tuple[Tree, Any]:
    found = resolving.named(tree, ROOT, sandbox)
    if found is not None:
        return tree, found
    return minting.mint(tree, ROOT, title=titled(sandbox), name=sandbox)


def meant(tree: Tree, meanings: Iterable[Meaning]) -> Tree:
    """``tree`` after what each of ``meanings`` says, in order. Pure.

    Every one of them says what is so, so each is safe to say twice: a sandbox that is
    numbered is not numbered again, a version whose hash the source's newest version
    carries is not fixed again. A sandbox the tree does not number is numbered by the
    first thing said of it."""
    renames = [m for m in meanings if isinstance(m, Renamed)]
    for meaning in meanings:
        if isinstance(meaning, Made):
            found = resolving.named(tree, ROOT, meaning.sandbox)
            if found is None:
                tree, _ = minting.mint(tree, ROOT, title=meaning.title or titled(meaning.sandbox),
                                       name=meaning.sandbox)
        elif isinstance(meaning, Named):
            if not meaning.title:
                continue
            tree, box = _numbered(tree, meaning.sandbox)
            tree = minting.retitle(tree, box.path, title=meaning.title)
        elif isinstance(meaning, Fixed):
            digest = _full_hash(meaning.hash)
            tree, box = _numbered(tree, meaning.sandbox)
            source = resolving.named(tree, box.path, meaning.document)
            if source is None:
                tree, source = minting.mint(tree, box.path, title=titled(meaning.document),
                                            name=meaning.document)
            versions = tree.children(source.path)
            newest = max(versions, key=lambda each: each.path[-1], default=None)
            if newest is None or newest.retired is not None or newest.hash != digest:
                ordinal = minting.next_ordinal(tree, source.path)
                tree, _ = minting.mint(tree, source.path, title=f"version {ordinal}",
                                       hash=digest)
    if renames:
        tree = _rebound(tree, renames)
    return tree


def _rebound(tree: Tree, renames: Sequence[Renamed]) -> Tree:
    """Every re-keyed source under its new name, all at once: in one batch a name is
    freed by another step (``a`` to ``b`` while ``b`` goes to ``c``), so the names are
    judged as they end, never one step at a time."""
    moving: dict[tuple[int, ...], Renamed] = {}
    for rename in renames:
        box = resolving.named(tree, ROOT, rename.sandbox)
        source = resolving.named(tree, box.path, rename.was) if box is not None else None
        if source is not None:
            moving[source.path] = rename
    if not moving:
        return tree
    nodes = []
    for node in tree.nodes:
        rename = moving.get(node.path)
        if rename is None:
            nodes.append(node)
            continue
        # The title follows when it was the name's own; a title somebody gave is kept.
        title = titled(rename.now) if node.title == titled(rename.was) else node.title
        nodes.append(dataclasses.replace(node, name=rename.now, title=title))
    return system_tree.tree.check_tree(Tree(tuple(nodes), tree.seats))


def _prior_of(store: Any, held: system_tree.Held, pairs: Sequence[Pair]) -> system_tree.Held:
    """``held`` as it will stand once ``pairs`` are committed: a verb that is itself
    writing the system sandbox's tree (or its anchor) is read at what it is about to
    write."""
    pending = {str(prior): document for prior, document in pairs if prior}
    domain = pending.get(str(held.domain.document_id), held.domain)
    anchor = pending.get(str(held.anchor.document_id), held.anchor)
    if domain is held.domain and anchor is held.anchor:
        return held
    if str(held.seated.document_id) in pending:
        raise SystemTreeError("the instance's seats are being re-keyed in this write; its "
                              "tree is kept by a write of its own")
    return dataclasses.replace(
        held, domain=domain, anchor=anchor,
        tree=rows.read(domain, held.seated.rows, held.markers))


def ride(store: Any, pairs: Sequence[Pair], meanings: Sequence[Meaning], *,
         tenant_id: str = system_tree.TENANT,
         known: dict[str, bool] | None = None) -> list[Pair]:
    """The pairs to commit in place of ``pairs`` (``(prior document id or None,
    document)``, as the store's door takes them), given what the write means.

    For each instance named in ``meanings`` that keeps a tree: the tree is read as the
    write will leave it, changed by what is meant, and its documents are written beside
    the verb's own, or in place of the verb's copy when the verb wrote one of them.
    :class:`SystemTreeError` when a kept tree cannot be read or the change is refused; the
    caller commits nothing then. ``known`` is what the caller already learned of who keeps
    a tree (:func:`kept`), so one write asks the index once for each instance."""
    from micyte.engine.local_domain import system_tree as tree_writes

    out: list[Pair] = list(pairs)
    learned = {} if known is None else known
    by_instance: dict[str, list[Meaning]] = {}
    for meaning in meanings:
        by_instance.setdefault(str(meaning.msn_id or ""), []).append(meaning)
    for msn, said in by_instance.items():
        if not kept(store, msn, learned, tenant_id=tenant_id):
            continue
        stored = system_tree.load(store, msl.load_base(), msn_id=msn, tenant_id=tenant_id)
        held = _prior_of(store, stored, out)
        changed = meant(held.tree, said)
        if changed == held.tree:
            continue
        # Each document the tree is kept in is replaced under the id the STORE holds it
        # by, whichever copy the change was made on.
        store_id = {str(held.domain.document_id): str(stored.domain.document_id),
                    str(held.anchor.document_id): str(stored.anchor.document_id),
                    str(held.seated.document_id): str(stored.seated.document_id)}
        for written_over, document in tree_writes.replacements(held, changed):
            prior = store_id[str(written_over)]
            at = next((i for i, (was, _doc) in enumerate(out) if was and str(was) == prior), None)
            if at is None:
                out.append((prior, document))
            else:
                out[at] = (prior, document)
    return out


def commit(store: Any, meanings: Sequence[Meaning], *,
           tenant_id: str = system_tree.TENANT) -> list[Pair]:
    """What ``meanings`` write, committed by themselves: for a caller with no write of its
    own (a command). Returns what was written, empty when the tree already said it or the
    instance keeps none."""
    pairs = ride(store, [], meanings, tenant_id=tenant_id)
    if pairs:
        store.replace_documents_efficient(tenant_id=tenant_id, replacements=pairs)
    return pairs


def own_of(document_id: Any) -> tuple[str, str, str]:
    """``(msn, sandbox, name)`` a document id says, or three empty texts for an id that is
    not a sandbox's document."""
    try:
        parsed = parse_canonical_document_id(str(document_id or ""))
    except CanonicalNameError:
        return "", "", ""
    return str(parsed.msn_id or ""), str(parsed.sandbox or ""), str(parsed.name or "")


__all__ = ["Fixed", "Made", "Meaning", "Named", "Renamed", "commit", "keeps", "kept", "meant",
           "own_of", "ride", "titled"]
