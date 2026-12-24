"""The system tree as a call reads it: its nodes, and who is seated at them.

``docs/standards/mpi/system-tree.md`` is the convention. An instance's own tree is the local
domain of its ``system`` sandbox; this is the part of it a call can name:

    1            the instance
    1-4-s        a sandbox                       its name in the store
    1-4-s-r      a source: one document of it    the document's name
    1-4-s-r-v    a version of that source        the hash the version fixes

``1-4`` itself is the branch that holds them and is not a node here. A seat is a party that
calls as itself at one of those nodes; it is kept beside the tree, not in it
(:mod:`.rows`).

Pure: no store, no rows.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from micyte.core.mpi import Cite, MpiFormatError, format_path
from micyte.core.mpi.paths import BRANCH, ROOT, check_cite, kind_of, node

Path = tuple[int, ...]

#: The branch itself: the root's fourth child. Every node but the instance is beneath it.
BRANCH_PATH: Path = (*ROOT, BRANCH)


class SystemTreeError(ValueError):
    """The rows are not a system tree, or the change asked for would not leave one."""


@dataclass(frozen=True)
class Node:
    """A node a call can name. ``title`` is the node's own, as a person reads it; ``name``
    is what a sandbox or a source is stored under, which is how the store is asked for it;
    ``hash`` is what a version fixes."""

    path: Path
    title: str = ""
    name: str = ""
    hash: str = ""
    retired: int | None = None


@dataclass(frozen=True)
class Seat:
    """A party that calls as itself, at a node. ``title`` is what the party is called: the
    instance's word when it is seated, its own once it states its profile. ``cite`` is
    ``None`` until then; ``type`` is the document type it named, 0 for none."""

    path: Path
    seated: int
    title: str = ""
    cite: Cite | None = None
    type: int = 0


@dataclass(frozen=True)
class Tree:
    """Nodes in the order minted, the instance first; seats in the order seated."""

    nodes: tuple[Node, ...] = ()
    seats: tuple[Seat, ...] = ()

    def node(self, path: Iterable[int]) -> Node | None:
        wanted = tuple(path)
        return next((n for n in self.nodes if n.path == wanted), None)

    def seat(self, path: Iterable[int]) -> Seat | None:
        wanted = tuple(path)
        return next((s for s in self.seats if s.path == wanted), None)

    def children(self, path: Iterable[int]) -> tuple[Node, ...]:
        """The nodes minted under ``path``: the sandboxes under the instance, the sources
        under a sandbox, the versions under a source."""
        above = parent_slot(path)
        return tuple(n for n in self.nodes if n.path != ROOT and n.path[:-1] == above)

    def live(self, path: Iterable[int]) -> bool:
        """Whether the node is there and neither it nor any node above it is retired."""
        wanted = tuple(path)
        if self.node(wanted) is None:
            return False
        return all(found is not None and found.retired is None
                   for found in map(self.node, chain(wanted)))


def parent_slot(path: Iterable[int]) -> Path:
    """Where the children of the node at ``path`` hang: under the branch for the instance,
    under the node itself for any other."""
    above = tuple(path)
    return BRANCH_PATH if above == ROOT else above


def chain(path: Iterable[int]) -> tuple[Path, ...]:
    """The nodes from the instance down to ``path``, the branch left out: it is a place and
    not a node."""
    wanted = tuple(path)
    if not wanted:
        return ()
    return (ROOT, *(wanted[:depth] for depth in range(len(BRANCH_PATH) + 1, len(wanted) + 1)))


def check_tree(tree: Tree) -> Tree:
    """``tree``, refused unless it is one: the instance first, every other node under a
    node that is there, each path once, a version carrying a hash and nothing else carrying
    one, a sandbox and a source naming something, no two live siblings naming the same
    thing, and a seat only at a node that may hold one."""
    seen: set[Path] = set()
    for index, item in enumerate(tree.nodes):
        try:
            path = node(item.path)
            kind = kind_of(path)
        except MpiFormatError as exc:
            raise SystemTreeError(str(exc)) from None
        if index == 0 and path != ROOT:
            raise SystemTreeError("a system tree begins with its instance, the node 1")
        if path in seen:
            raise SystemTreeError(f"the node {format_path(path)} is written twice")
        if path != ROOT and chain(path)[-2] not in seen:
            raise SystemTreeError(f"{format_path(path)} has no node above it")
        if (kind == "version") != bool(item.hash):
            raise SystemTreeError(f"{format_path(path)}: a version carries a hash, and only a "
                                  "version does")
        if (kind in ("sandbox", "source")) != bool(item.name):
            raise SystemTreeError(
                f"{format_path(path)} names nothing in the store" if not item.name else
                f"{format_path(path)}: only a sandbox and a source name something in the store")
        if path == ROOT and item.retired is not None:
            raise SystemTreeError("an instance is not retired")
        seen.add(path)
    if ROOT not in seen:
        raise SystemTreeError("a system tree begins with its instance, the node 1")
    names: set[tuple[Path, str]] = set()
    for item in tree.nodes:
        if item.name and item.retired is None:
            key = (item.path[:-1], item.name)
            if key in names:
                raise SystemTreeError(
                    f"two nodes under {format_path(key[0])} are named {item.name!r}")
            names.add(key)
    seated: set[Path] = set()
    for seat in tree.seats:
        if seat.path not in seen or kind_of(seat.path) == "version":
            raise SystemTreeError(f"a seat at {format_path(seat.path)}: no such node, or a version")
        if seat.path in seated:
            raise SystemTreeError(f"{format_path(seat.path)} is seated twice")
        if seat.cite is not None:
            try:
                check_cite(seat.cite)
            except MpiFormatError as exc:
                raise SystemTreeError(f"the seat at {format_path(seat.path)}: {exc}") from None
        seated.add(seat.path)
    return tree


__all__ = ["BRANCH_PATH", "ROOT", "Node", "Path", "Seat", "SystemTreeError", "Tree", "chain",
           "check_tree", "parent_slot"]
