"""The system tree: an instance's own tree, kept as the local domain of its ``system``
sandbox.

``docs/standards/mpi/system-tree.md`` is the convention. A registrar's tree says where an
instance is among instances; this one says where a thing is inside one instance, and the
instance mints it. Every sandbox has a local domain. Only the system sandbox's is the
instance's tree: the other sandboxes are nodes of it, beneath its fourth branch, and each
keeps its own local domain as it is.

``tree``      the nodes a call can name, and the seats at them
``rows``      those nodes as rows of a local domain document; the seats as rows of their own
``minting``   a new child, a retirement, a seat, a profile
``resolve``   a path to what it names in the store
``seats``     who calls as itself, and each seat's default grants

The functions below are the store's side of reading: finding the three documents an
instance's tree is kept in (the system sandbox's local domain, the anchor that denotes it,
its seats) and reading them. They are handed the store; nothing here opens one, and
nothing here writes: what one change writes is built by
``micyte.engine.local_domain.system_tree``, with the builder every verb of a tree mints
with.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from micyte.core.datum_ops.convention_standing import TENANT

from . import minting, resolve, rows, seats, tree
from .rows import SEATS_DOCUMENT, Markers
from .tree import SystemTreeError, Tree

#: The sandbox an instance keeps of itself. Its local domain is the instance's tree.
CORE_SANDBOX = "system"


class NoSystemTree(LookupError):
    """The store keeps no system tree for the instance asked about, or keeps more than one
    and was not told which."""


class AnotherBase(SystemTreeError):
    """The instance's system sandbox was made from another version of the base than the one
    its tree is being read with. Its addresses may mean other fields, so nothing is read."""


@dataclass(frozen=True)
class Held:
    """A system tree as it stands in a store: whose it is, the three documents it is kept
    in, the markers its rows are written with, and the tree they say."""

    msn_id: str
    domain: Any
    anchor: Any
    seated: Any
    markers: Markers
    tree: Tree


def keepers(store: Any, *, tenant_id: str = TENANT) -> tuple[str, ...]:
    """The instances that keep a system tree in ``store``: those whose system sandbox
    holds a seats document. An instance is seated in its own tree from the first write, so
    a system sandbox without one is a sandbox and not yet an instance's tree."""
    return tuple(sorted(store.sandbox_holders(
        tenant_id=tenant_id, sandbox=CORE_SANDBOX, name=SEATS_DOCUMENT)))


def _document(store: Any, tenant_id: str, msn: str, names: Any) -> Any:
    for name in names:
        document_id = store.document_id_for(
            tenant_id=tenant_id, sandbox=CORE_SANDBOX, name=name, msn_id=msn)
        if document_id:
            return store.read_authoritative_document(tenant_id=tenant_id, document_id=document_id)
    return None


def load(store: Any, base: Any, *, msn_id: str = "", tenant_id: str = TENANT) -> Held:
    """The system tree of ``msn_id``, or of the one instance that keeps one when none is
    named. :class:`NoSystemTree` when there is none, or several and none was named."""
    from micyte.core import msl
    from micyte.core.datum_ops import field_registry as fr
    from micyte.core.instance_baseline import LOCAL_DOMAIN_NAMES

    msn = str(msn_id or "").strip()
    if not msn:
        found = keepers(store, tenant_id=tenant_id)
        if len(found) != 1:
            raise NoSystemTree("this store keeps no system tree" if not found else
                               f"this store keeps {len(found)} system trees; say whose is meant")
        msn = found[0]
    seated = _document(store, tenant_id, msn, (SEATS_DOCUMENT,))
    if seated is None:
        raise NoSystemTree(f"{msn} keeps no system tree in this store")
    anchor_id = store.anchor_document_id(tenant_id=tenant_id, sandbox=CORE_SANDBOX, msn_id=msn)
    anchor = store.read_authoritative_document(
        tenant_id=tenant_id, document_id=anchor_id) if anchor_id else None
    domain = _document(store, tenant_id, msn, LOCAL_DOMAIN_NAMES)
    if anchor is None or domain is None:
        raise NoSystemTree(f"{msn}'s {CORE_SANDBOX} sandbox holds seats and no tree to seat "
                           "them in")
    _same_base(anchor, base)
    # The numbering the sandbox speaks: its anchor first (one made from the base says so by
    # what it holds, whatever this process was told), then the registry, asked for the
    # pair. The same order every write verb settles it in (``micyte.engine.write_kernel``).
    if msl.made_from(base, anchor):
        numbering = fr.MSL
    else:
        try:
            numbering = fr.namespace_for_sandbox(CORE_SANDBOX, msn_id=msn)
        except KeyError:
            raise SystemTreeError(f"no numbering is known for {msn}'s {CORE_SANDBOX} sandbox, "
                                  "so its tree cannot be read") from None
    markers = rows.markers_in(numbering)
    return Held(msn_id=msn, domain=domain, anchor=anchor, seated=seated, markers=markers,
                tree=rows.read(domain, seated.rows, markers))


def _same_base(anchor: Any, base: Any) -> None:
    """Refuse, by name, a system sandbox whose anchor says it was made from a base other
    than ``base``. An anchor that says nothing was not made from one, and is read as it is.

    The reason is a draft: an address in a draft may move, so two drafts can give one
    address to two fields, and rows written under one would be read under the other as
    something else. A published base keeps every earlier address, and reading a store made
    from an earlier one is then the library's business (``docs/standards/mpi/msl.md`` §5)."""
    from micyte.core import msl

    said, shipped = msl.said_base(anchor), msl.version_hash(base)
    if said and said != shipped:
        raise AnotherBase(
            f"this store was made from another version of the base ({_short(said)}) than the "
            f"one in use ({_short(shipped)}). A store made from a draft is for trying things "
            "out: make a new one")


def _short(digest: str) -> str:
    return digest.rsplit(":", 1)[-1][:8]


__all__ = [
    "CORE_SANDBOX", "SEATS_DOCUMENT", "TENANT", "AnotherBase", "Held", "Markers",
    "NoSystemTree", "SystemTreeError", "Tree", "keepers", "load", "minting", "resolve",
    "rows", "seats", "tree",
]
