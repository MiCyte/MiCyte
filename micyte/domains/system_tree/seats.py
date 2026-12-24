"""Seats: who calls as itself, and what each may do before anyone grants it more.

``docs/standards/mpi/system-tree.md`` §7. Rank is depth:

    principal   1          the instance itself     everything
    manager     1-4-s      runs a sandbox          everything in its sandbox
    module      1-4-s-r    one document of its own its own source and its own profile

The grants below are the defaults a seat is born with. They are written in the vocabulary
of ``micyte.ports.datum_write_policy``, so the door asks the gate that every other writer
asks, and a host that wants to grant a seat more (or less) hands the door its own.

Pure. Which sender a call really came from is the transport's to prove
(``micyte.adapters.local_policy``); nothing here believes a caller's word.
"""

from __future__ import annotations

from collections.abc import Iterable

from micyte.core.mpi import format_path
from micyte.core.mpi.paths import kind_of, source_of
from micyte.ports.datum_write_policy.contracts import ANY, DatumWriteGrant

from .resolve import resolve
from .tree import ROOT, Tree, chain

#: The tool a call is made through, as the write gate names it.
TOOL = "mpi"

PRINCIPAL = ROOT


def actor_id(path: Iterable[int], *, msn_id: str) -> str:
    """Who a call is made as, in the write gate's words. The instance is the operator of
    itself; a seat is its own address."""
    wanted = tuple(path)
    return f"operator:{msn_id}" if wanted == PRINCIPAL else f"seat:{format_path(wanted)}"


def below(above: Iterable[int], under: Iterable[int]) -> bool:
    """Whether ``under`` is strictly beneath ``above`` in the tree: every node but the
    instance is beneath the instance, a source and its versions beneath their sandbox."""
    high, low = tuple(above), tuple(under)
    return high != low and high in chain(low)


def profile_kind(path: Iterable[int]) -> str:
    """What the gate is asked about when a call names a node itself."""
    return f"profile:{format_path(tuple(path))}"


def source_kind(path: Iterable[int]) -> str:
    """What the gate is asked about when a call names a datum of the document at a node:
    the source the node is, or is a version of."""
    wanted = tuple(path)
    return f"source:{format_path(source_of(wanted) or wanted)}"


def default_grants(tree: Tree, path: Iterable[int], *, msn_id: str) -> tuple[DatumWriteGrant, ...]:
    """What the party seated at ``path`` may do by default. Nothing for a node that is not
    seated, is retired, or lies under a retired node: an empty set denies everything."""
    wanted = tuple(path)
    if tree.seat(wanted) is None or not tree.live(wanted):
        return ()
    actor = actor_id(wanted, msn_id=msn_id)
    if wanted == PRINCIPAL:
        return (DatumWriteGrant(actor_id=actor),)
    found = resolve(tree, wanted)
    if found is None or not found.sandbox:
        return ()
    tools, sandboxes = frozenset({TOOL}), frozenset({found.sandbox})
    if kind_of(wanted) == "sandbox":
        return (DatumWriteGrant(actor_id=actor, tool_ids=tools, sandbox_ids=sandboxes,
                                document_kinds=frozenset({ANY}), actions=frozenset({ANY})),)
    return (DatumWriteGrant(
        actor_id=actor, tool_ids=tools, sandbox_ids=sandboxes,
        document_kinds=frozenset({source_kind(wanted), profile_kind(wanted)}),
        actions=frozenset({ANY})),)


__all__ = ["PRINCIPAL", "TOOL", "actor_id", "below", "default_grants", "profile_kind",
           "source_kind"]
