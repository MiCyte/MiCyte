"""What one change to an instance's own tree writes.

The system tree is the local domain of the ``system`` sandbox
(``micyte.domains.system_tree``; ``docs/standards/mpi/system-tree.md``). Its model is pure
and its rows are read there. They are WRITTEN here, with the builder every verb of a tree
mints with and the recompile every such verb makes, so a node beneath the sandboxes branch
is in the family its arity gives it, wears a glyph where the tree has one, and is denoted
by the anchor in the same write.

    planted(rows)                       the branch itself, at the root's fourth place
    written(rows, before, after, …)     a node minted, a node retired, a title, a re-keyed
                                        source's name; nothing else
    first(…)                            an instance's first tree, for ``init``
    replacements(held, changed)         what writing one changed tree replaces

Nothing here commits. The caller hands what it is given to the store's door in one
transaction, beside whatever else the change makes (a new sandbox's documents, a module's
document): a tree its anchor does not denote is the half-state nothing later would report.

The verbs of a local domain (``.write``, ``micyte.engine.documents.write``) refuse every
node at or beneath the branch, so this is the only writer there.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Iterable
from typing import Any

from micyte.agro.doc_lib import LclBuilder, _row
from micyte.core.datum_ops import local_domain as ld
from micyte.core.mpi import format_path
from micyte.core.mpi.paths import kind_of
from micyte.domains.system_tree import Held, rows, tree
from micyte.domains.system_tree.rows import LAYER, Markers, bare_hash, definition, when
from micyte.domains.system_tree.tree import BRANCH_PATH, ROOT, Node, SystemTreeError, Tree


def _log(lcl_rows: list[Any]) -> Any:
    return ld.read_log(type("Rows", (), {"rows": tuple(lcl_rows)})())


def planted(lcl_rows: Iterable[Any]) -> tuple[list[Any], set[str]]:
    """``lcl_rows`` with the sandboxes branch defined at the root's fourth place, and the
    node set the tree then holds. For a tree whose root holds its base structure and
    nothing more; any other is refused, because the branch has one place and that place
    would be taken."""
    held = list(lcl_rows)
    log = _log(held)
    branch = format_path(BRANCH_PATH)
    if log.root != format_path(ROOT) or not log.canonical:
        raise SystemTreeError("the sandboxes branch is planted in a tree whose root is 1 and "
                              "holds the base structure")
    builder = LclBuilder(held)
    if log.sandbox_root == branch:
        return held, set(builder.node_set)
    if builder.child_max.get(log.root, 0) != ld.SANDBOX_BRANCH_ORDINAL - 1:
        raise SystemTreeError(
            f"the root of this tree holds {builder.child_max.get(log.root, 0)} children; the "
            "sandboxes branch is its fourth, so it is planted beside the first three and "
            "nowhere else")
    builder.define(branch, ld.SANDBOX_BRANCH_LABEL, icon=log.glyph_slot(ld.SANDBOX_GLYPH) or "")
    return [*held, *builder.overlay.values()], set(builder.node_set)


def written(lcl_rows: Iterable[Any], before: tuple[Node, ...], after: tuple[Node, ...],
            markers: Markers) -> tuple[list[Any], set[str]]:
    """``lcl_rows`` with the nodes of ``after`` in place of those of ``before``, and the
    node set the tree then holds.

    Four changes are written and no other: a node that is new, a node that is now
    retired, a live node's title, and the name a live source's document is stored under
    (``minting.retitle``, ``minting.rebind``: the instance keeping a label and a key true).
    A new node must sit one past the highest ordinal its parent's rows hold, which is the
    highest ever used, because no row beneath the branch is ever removed. Anything else
    that differs (a node gone, a hash changed, a sandbox stored under another name, a
    retirement undone, a retired node touched) is refused: none of them is something an
    instance does to its own tree."""
    held = list(lcl_rows)
    log = _log(held)
    if not log.sandbox_root:
        raise SystemTreeError("this tree has no sandboxes branch to mint beneath")
    was = {each.path: each for each in before}
    now = {each.path: each for each in after}
    gone = sorted(set(was) - set(now))
    if gone:
        raise SystemTreeError(f"{format_path(gone[0])} is retired, never removed")
    builder = LclBuilder(held)
    retiring: dict[str, int] = {}
    retitling: dict[str, str] = {}
    renaming: dict[str, str] = {}
    for path in sorted(now):
        new, old = now[path], was.get(path)
        if old is None:
            parent = format_path(path[:-1])
            if path[-1] != builder.child_max.get(parent, 0) + 1:
                raise SystemTreeError(
                    f"{format_path(path)} is not the next node under {parent}: an ordinal is "
                    "one past the highest ever used there, and never one used before")
            said: list[tuple[str, Any]] = (
                [(markers.hash, bare_hash(new.hash))] if new.hash
                else [(markers.name, new.name)])
            if new.retired is not None:
                said.append((markers.instant, when(new.retired, "a retirement")))
            glyph = log.glyph_slot(ld.SANDBOX_GLYPH) if kind_of(path) == "sandbox" else ""
            try:
                made = builder.mint_new_child(parent, new.title, builder.type_marker,
                                              extra=tuple(said), icon=glyph or "")
            except ValueError as exc:
                raise SystemTreeError(f"{format_path(path)}: {exc}") from None
            if made != format_path(path):
                raise SystemTreeError(f"{format_path(path)} was minted as {made}")
        elif old != new:
            where = format_path(path)
            if old.retired is not None:
                raise SystemTreeError(f"{where} is retired for good: it keeps its title and "
                                      "what it named")
            if old.hash != new.hash:
                raise SystemTreeError(f"{where} fixes the hash it was minted with")
            if old.name != new.name:
                if kind_of(path) != "source":
                    raise SystemTreeError(f"{where} is stored under the name it was made with")
                renaming[where] = new.name
            if old.title != new.title:
                clean, refused = ld.checked_title(new.title)
                if refused or clean != new.title:
                    raise SystemTreeError(f"{where}: {refused or 'a title has no space around it'}")
                retitling[where] = new.title
            if new.retired is not None:
                retiring[where] = when(new.retired, "a retirement")
    out: list[Any] = []
    for row in held:
        defined = definition(row)
        where = defined[0] if defined is not None else ""
        if where not in retiring and where not in retitling and where not in renaming:
            out.append(row)
            continue
        if where in retitling:
            row = _retitled(row, retitling[where])
        head = list(row.raw[0])
        if where in renaming:
            head = _renamed(head, markers.name, renaming[where], where)
            row = dataclasses.replace(row, raw=[head, *list(row.raw[1:])])
        if where not in retiring:
            out.append(row)
            continue
        head = [*head, markers.instant, retiring[where]]
        # The address is the arity: one pair more is one family higher, at an iteration
        # that family has not used.
        address = builder.next_address(f"{LAYER}-{(len(head) - 1) // 2}")
        out.append(_row(address, [[address, *head[1:]], *list(row.raw[1:])]))
    return [*out, *builder.overlay.values()], set(builder.node_set)


def _retitled(row: Any, title: str) -> Any:
    """The row under a new title: the cell and the tail both, as every retitle of a local
    domain writes them (``local_domain.write._retitled``)."""
    from micyte.engine.local_domain.write import _retitled as retitled

    return retitled(row, title)


def _renamed(head: list[Any], marker: str, name: str, where: str) -> list[Any]:
    """``head`` with the one name pair it carries saying ``name``. The pair is found by its
    marker among the pairs after the title; a row without exactly one is not a source's."""
    found = [i for i in range(5, len(head) - 1, 2) if str(head[i]) == marker]
    if len(found) != 1:
        raise SystemTreeError(f"the row of {where} does not say what it names, and only that")
    out = list(head)
    out[found[0] + 1] = name
    return out


def _denoting(anchor: Any, node_set: set[str], msn: str) -> Any:
    """``anchor`` with its local-domain structure recompiled to denote ``node_set``, under
    the id its rows then give it: the recompile every verb of a tree makes."""
    from micyte.core.instance_scope import use_instance
    from micyte.engine.write_kernel import recompiled_anchor

    with use_instance(msn):
        recompiled, _hash = recompiled_anchor(anchor, node_set)
    return recompiled


def first(msn_id: str, domain: Any, anchor: Any, made: Tree, markers: Markers,
          seats_document: Any) -> tuple[Any, Any, Any]:
    """An instance's first tree, for a system sandbox that was just given its local domain:
    ``(the local domain with the sandboxes branch planted and every node of made beneath
    it, the anchor that denotes it, the seats document)``. ``seats_document`` is an empty
    document under the name the seats are kept by; the caller makes it as it makes every
    document of the sandbox. Nothing is written here."""
    from micyte.core.mss import content_addressed

    tree.check_tree(made)
    with_branch, _ = planted(domain.rows)
    rows_, node_set = written(with_branch, (Node(ROOT),), made.nodes, markers)
    return (content_addressed(dataclasses.replace(domain, rows=tuple(rows_))),
            _denoting(anchor, node_set, msn_id),
            content_addressed(dataclasses.replace(
                seats_document, rows=rows.seat_rows(made.seats, markers))))


def replacements(held: Held, changed: Tree) -> list[tuple[str, Any]]:
    """What writing ``changed`` in place of ``held.tree`` replaces, as the store's door
    takes it: the local domain when a node was minted or retired, the anchor with it when
    the set of nodes changed (its structure denotes the tree, so the two are written
    together or not at all), and the seats document when a seat changed. Empty when
    nothing did."""
    from micyte.core.mss import content_addressed

    tree.check_tree(changed)
    out: list[tuple[str, Any]] = []
    if changed.nodes != held.tree.nodes:
        rows_, node_set = written(held.domain.rows, held.tree.nodes, changed.nodes, held.markers)
        out.append((str(held.domain.document_id), content_addressed(
            dataclasses.replace(held.domain, rows=tuple(rows_)))))
        if {n.path for n in changed.nodes} != {n.path for n in held.tree.nodes}:
            out.append((str(held.anchor.document_id),
                        _denoting(held.anchor, node_set, held.msn_id)))
    if changed.seats != held.tree.seats:
        out.append((str(held.seated.document_id), content_addressed(dataclasses.replace(
            held.seated, rows=rows.seat_rows(changed.seats, held.markers)))))
    return out


__all__ = ["first", "planted", "replacements", "written"]
