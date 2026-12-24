"""What an address of the system tree names in the store.

    1            the instance
    1-4-s        a sandbox                       -> its name
    1-4-s-r      a source: one document of it    -> the sandbox's name, the document's name
    1-4-s-r-v    a version of that source        -> both, and the hash the version fixes

What a path names is read from its branch and its segment count, and from nothing else
(``docs/standards/mpi/system-tree.md`` §1). Pure.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from micyte.core.mpi import Cite, check_of
from micyte.core.mpi.paths import kind_of, sandbox_of, source_of

from .tree import Node, Tree


@dataclass(frozen=True)
class Resolved:
    kind: str
    path: tuple[int, ...]
    sandbox: str = ""
    document: str = ""
    hash: str = ""


def resolve(tree: Tree, path: Iterable[int]) -> Resolved | None:
    """What the node at ``path`` names, or ``None`` when the tree has no such node. A
    retired node still resolves: whether it may be used is :meth:`Tree.live`'s to say."""
    wanted = tuple(path)
    found = tree.node(wanted)
    if found is None:
        return None
    sandbox, source = tree.node(sandbox_of(wanted)), tree.node(source_of(wanted))
    return Resolved(
        kind=kind_of(wanted), path=wanted,
        sandbox=sandbox.name if sandbox is not None else "",
        document=source.name if source is not None else "",
        hash=found.hash)


def named(tree: Tree, parent: Iterable[int], name: str) -> Node | None:
    """The live child of ``parent`` that resolves to ``name``: a sandbox by its name under
    the instance, a source by its document's name under a sandbox."""
    return next((child for child in tree.children(parent)
                 if child.name == name and child.retired is None), None)


def holds(tree: Tree, cite: Cite, *, own: tuple[int, ...] | None = None) -> bool:
    """Whether this instance holds the library version ``cite`` names, so that it can check
    what a party says against it (``docs/standards/mpi/msl.md`` §5).

    The cite's instance is this one when it is empty or equals ``own`` (this instance's msn
    as a path, when it has one a path can spell). The node must be a live version, and the
    check must be the first 32 bits of the hash that version carries."""
    if cite.msn and tuple(cite.msn) != tuple(own or ()):
        return False
    version = tree.node(cite.node)
    if version is None or not version.hash or not tree.live(version.path):
        return False
    try:
        return check_of(version.hash) == cite.check
    except ValueError:
        return False


__all__ = ["Resolved", "holds", "named", "resolve"]
