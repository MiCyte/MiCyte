"""Minting beneath the sandboxes branch: allocated, never derived; never reused; retired,
never removed. A node's title follows what it names; what it names is written once, and a
source follows its document when the instance re-keys it.

``docs/standards/mpi/system-tree.md`` §4. The first two rules are the ones the registrar's
tree is minted by (``micyte/domains/registry/minting.py``); here they hold in a tree whose
nodes come and go, which is why a node that is no longer used stays in the tree. They hold
beneath the branch and nowhere else: the rest of the tree is a local domain as it always
was.

Pure: a tree in, a tree out.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Iterable

from micyte.core.mpi import Cite, format_path
from micyte.core.mpi.paths import kind_of

from .tree import ROOT, Node, Seat, SystemTreeError, Tree, check_tree, parent_slot


def _said(path: Iterable[int]) -> str:
    wanted = tuple(path)
    return format_path(wanted) if wanted else "nothing"


def next_ordinal(tree: Tree, parent: Iterable[int]) -> int:
    """One past the highest ordinal ever used under ``parent``. Retired children count:
    they are still in the tree, which is the whole reason they are kept."""
    return max((child.path[-1] for child in tree.children(parent)), default=0) + 1


def mint(tree: Tree, parent: Iterable[int], *, title: str, name: str = "",
         hash: str = "") -> tuple[Tree, Node]:
    """A new child of ``parent``: a sandbox under the instance, a source under a sandbox, a
    version under a source. Refused under a node that is retired or is not there."""
    above = tuple(parent)
    if not tree.live(above):
        raise SystemTreeError(f"{_said(above)} is not a node to mint under")
    if kind_of(above) == "version":
        raise SystemTreeError("nothing is minted under a version")
    made = Node(path=(*parent_slot(above), next_ordinal(tree, above)), title=str(title or ""),
                name=str(name or ""), hash=str(hash or ""))
    nodes = tuple(sorted((*tree.nodes, made), key=lambda each: each.path))
    return check_tree(Tree(nodes, tree.seats)), made


def retire(tree: Tree, path: Iterable[int], *, at: int) -> Tree:
    """The node marked retired at ``at``. It keeps its row and its ordinal. The instance
    itself is not retired, and retiring twice changes nothing."""
    wanted = tuple(path)
    found = tree.node(wanted)
    if found is None:
        raise SystemTreeError(f"{_said(wanted)} is not a node")
    if wanted == ROOT:
        raise SystemTreeError("an instance does not retire itself")
    if found.retired is not None:
        return tree
    nodes = tuple(dataclasses.replace(n, retired=int(at)) if n.path == wanted else n
                  for n in tree.nodes)
    return check_tree(Tree(nodes, tree.seats))


def retitle(tree: Tree, path: Iterable[int], *, title: str) -> Tree:
    """The title of a sandbox's node or a source's, as the thing it names is now called.

    A title is a label: nothing is addressed by it, so changing it re-points nothing. What
    the node names does not change here. A retired node keeps the title it had when it was
    retired, and neither the instance (its title is its seat's) nor a version (it is named
    by its hash) is retitled."""
    wanted = tuple(path)
    found = tree.node(wanted)
    if found is None:
        raise SystemTreeError(f"{_said(wanted)} is not a node")
    if kind_of(wanted) not in ("sandbox", "source"):
        raise SystemTreeError(f"{format_path(wanted)} is not retitled: a sandbox's node and "
                              "a source's are")
    if found.title == str(title or ""):
        return tree
    if found.retired is not None:
        raise SystemTreeError(f"{format_path(wanted)} is retired and keeps the title it had")
    nodes = tuple(dataclasses.replace(n, title=str(title or "")) if n.path == wanted else n
                  for n in tree.nodes)
    return check_tree(Tree(nodes, tree.seats))


def rebind(tree: Tree, path: Iterable[int], *, name: str) -> Tree:
    """The source at ``path`` under the name its document is now stored by.

    For a document the instance re-keyed: it is the same document, so it keeps its node and
    every address beneath it. A sandbox is never re-bound (the name it is stored under is
    an id, and an id is not renamed), and a retired source names what it named."""
    wanted = tuple(path)
    found = tree.node(wanted)
    if found is None:
        raise SystemTreeError(f"{_said(wanted)} is not a node")
    if kind_of(wanted) != "source":
        raise SystemTreeError(f"{format_path(wanted)} is not a source: only a source follows "
                              "its document to a new name")
    if not str(name or ""):
        raise SystemTreeError(f"{format_path(wanted)} would name nothing in the store")
    if found.name == str(name):
        return tree
    if found.retired is not None:
        raise SystemTreeError(f"{format_path(wanted)} is retired and names what it named")
    nodes = tuple(dataclasses.replace(n, name=str(name)) if n.path == wanted else n
                  for n in tree.nodes)
    return check_tree(Tree(nodes, tree.seats))


def seat(tree: Tree, path: Iterable[int], *, at: int, title: str = "") -> Tree:
    """A seat at the node, with no profile yet: the party states that itself. ``title`` is
    what the instance calls the party until it does. A node holds one seat, and a version
    holds none."""
    wanted = tuple(path)
    if not tree.live(wanted):
        raise SystemTreeError(f"{_said(wanted)} is not a node to seat at")
    if kind_of(wanted) == "version":
        raise SystemTreeError("a version is never a seat")
    if tree.seat(wanted) is not None:
        raise SystemTreeError(f"{format_path(wanted)} is already seated")
    return check_tree(Tree(tree.nodes, (*tree.seats, Seat(wanted, int(at), str(title or "")))))


def state_profile(tree: Tree, path: Iterable[int], *, cite: Cite, type: int,
                  title: str) -> Tree:
    """The profile of the party seated at the node: a later statement replaces the earlier
    one. All of it is the seat's, the title included: a node's title is what the thing it
    names is called, and no party's statement writes it."""
    wanted = tuple(path)
    if tree.seat(wanted) is None:
        raise SystemTreeError(f"{_said(wanted)} is not seated")
    seats = tuple(dataclasses.replace(s, cite=cite, type=int(type), title=str(title))
                  if s.path == wanted else s for s in tree.seats)
    return check_tree(Tree(tree.nodes, seats))


def new_tree(*, title: str, at: int) -> Tree:
    """An instance's first tree: its own node, seated (the instance is the principal)."""
    return check_tree(Tree((Node(ROOT),), (Seat(ROOT, int(at), str(title or "")),)))


__all__ = ["mint", "new_tree", "next_ordinal", "rebind", "retire", "retitle", "seat",
           "state_profile"]
