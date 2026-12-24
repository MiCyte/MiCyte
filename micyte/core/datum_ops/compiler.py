"""Compile an edited WORKBOOK into an ordered, rule-checked op sequence.

Diffs an edited :class:`Workbook` against its baseline and infers the rudimentary
ops that transform one into the other, so the UI can hand back edited YAML without
knowing the op grammar. Node-definition identity is tracked by **title** (a moved
node keeps its title; its address changes), which lets relocate/mint/drop/rename be
distinguished. When a sheet's node set changes, the housekeeping ops
(:class:`RecompileMagnitude` + :class:`RebuildCollection`) are appended so the
SAMRAS magnitude and the id-collection stay consistent — exactly the order
:func:`migrate.plan_migration` expects.

Scope: definition-structure edits (relocate / mint / drop / rename) and the
housekeeping cascade. Pure reference re-points without a node move are expressed by
the explicit :class:`RewriteRefs` / :class:`RepointNode` primitives, not inferred.
"""

from __future__ import annotations

from typing import Any

from . import node_addrs as na
from .node_ops import (
    DropNode,
    MintNode,
    RebuildCollection,
    RecompileMagnitude,
    RelocateNode,
    RenameNode,
)
from .ops import Workbook
from .refs import definition_rows
from .samras_deps import TXA_ID_COLLECTION, samras_magnitude_addr


def _title_of(row: Any) -> str:
    """A definition row's title as the editor sends it: its tail's first element, or ``""``."""
    return str(row.raw[1][0]) if len(row.raw) > 1 and row.raw[1] else ""


def _def_title_map(rows_by_node: dict[str, list[Any]]) -> dict[str, str]:
    """node_addr → title, for every node a sheet defines (:func:`refs.definition_rows`).

    A node's title is its FIRST definition row's, the row :class:`RenameNode` writes. This read the
    LAST until 2026-11-03 (side-2026-11-03-0077): where a sheet defined a node twice, a tail edit of
    the second row compiled to a rename that wrote the first row and left the edited one as it was,
    and an edit of the first compiled to no op. Live, agnet's ``lcl_domain`` defines two nodes twice.
    """
    return {node: _title_of(rows[0]) for node, rows in rows_by_node.items()}


def _refuse_what_no_op_writes(
    sheet: str,
    before: dict[str, list[Any]],
    after: dict[str, list[Any]],
    *,
    moved: dict[str, str],
    minted: set[str],
) -> None:
    """Refuse an edit of a node defined more than once that no op here writes as it was sent.

    The ops name a NODE. A node's title is its first definition row's: :class:`RenameNode` writes
    that row, :class:`MintNode` writes one row, and :class:`DropNode` and :class:`RelocateNode` take
    every row of the node. So where a sheet defines a node twice, before or after the edit, they
    write two edits as sent: a new title on the first row, and the node dropped or moved whole with
    its other rows as they were. Any other change to its definition rows (another row retitled, a
    row added or removed, a node minted twice) would be dropped, or written to a row the editor did
    not change, so it is refused ``node_defined_twice``. ``moved`` maps each relocated node to the
    address the edit gave it. The refusal names the sheet, the node and its rows, never a title.
    """
    for node in sorted(set(before) | set(after), key=na.parse_node_addr):
        if node in moved.values():
            continue  # a relocate's new address: compared with the node it moved, below
        was, now = before.get(node, []), after.get(moved.get(node, node), [])
        if len(was) < 2 and len(now) < 2:
            continue
        if node in moved:
            # the move re-addresses every row of the node, so its other rows must be as they were
            changed = _titles(was[1:]) != _titles(now[1:])
        else:
            changed = bool(was and now) and _addressed(was[1:]) != _addressed(now[1:])
        if node in minted or changed:
            rows_before = ", ".join(r.datum_address for r in was) or "none"
            rows_after = ", ".join(r.datum_address for r in now) or "none"
            to = f" (moved to {moved[node]!r})" if node in moved else ""
            raise ValueError(
                f"node_defined_twice: node {node!r}{to} of sheet {sheet!r} is defined by more than "
                f"one row (before the edit: {rows_before}; after: {rows_after}). A node's title is "
                "its first definition row's, the row a rename writes, and no op writes this edit of "
                "its definition rows as it was sent: it would be dropped or written to another row")


def _titles(rows: list[Any]) -> list[str]:
    return [_title_of(row) for row in rows]


def _addressed(rows: list[Any]) -> list[tuple[str, str]]:
    return [(row.datum_address, _title_of(row)) for row in rows]


def compile_workbook(baseline: Workbook, edited: Workbook) -> list[Any]:
    """Infer the op sequence that turns ``baseline`` into ``edited``."""
    ops: list[Any] = []
    housekeeping: list[tuple[str, str, str]] = []  # (sheet, anchor_addr, collection_addr)

    for name in edited.names():
        if name not in baseline.sheets:
            continue
        before_rows = definition_rows(baseline.sheet(name))
        after_rows = definition_rows(edited.sheet(name))
        before = _def_title_map(before_rows)
        after = _def_title_map(after_rows)
        after_by_title = {t: n for n, t in after.items()}

        removed = {n: t for n, t in before.items() if n not in after}
        added = {n: t for n, t in after.items() if n not in before}
        node_set_changed = False

        # relocate: same title, address changed (matched between removed & added)
        relocated_added: set[str] = set()
        moved: dict[str, str] = {}
        for b_node, title in sorted(removed.items(), key=lambda kv: na.parse_node_addr(kv[0]), reverse=True):
            e_node = after_by_title.get(title)
            if e_node is not None and e_node in added:
                ops.append(RelocateNode(name, b_node, na.parent_of(e_node)))
                relocated_added.add(e_node)
                moved[b_node] = e_node
                node_set_changed = True

        # A node this sheet defines more than once takes only the edits the ops below write as
        # sent; any other is refused here, before an op could drop it or write another row
        # (side-2026-11-03-0077).
        _refuse_what_no_op_writes(name, before_rows, after_rows, moved=moved,
                                  minted=set(added) - relocated_added)

        # rename: same address, title changed. Which cell holds the title is the numbering's,
        # and RenameNode reads it off this sheet's own canonical id when it applies, the id
        # this compiler would read it from; so a rename carries no copy that could disagree
        # with the row it writes (side-2026-11-03-0065). The row is the node's first definition
        # row in this sheet, the one the title above was read from (side-2026-11-03-0077).
        for node in sorted(set(before) & set(after), key=na.parse_node_addr):
            if before[node] != after[node]:
                ops.append(RenameNode(name, node, after[node]))

        # mint: new title not explained by a relocate (parents first). The op is handed the row
        # the editor sent, and writes it whole, in the family of its own pair count: until
        # 2026-11-03 it was handed the node and the title alone, so a third pair was dropped
        # (side-2026-11-03-0145) and a sheet of several definition families refused
        # (side-2026-11-03-0146). Which markers its node id and title pairs carry is the
        # numbering's, read off this sheet's own canonical id when the op applies, as RenameNode
        # reads its title (side-2026-11-03-0076); a row spelled in another is refused. The
        # compiler has refused a minted node defined twice above, so the row is its only one.
        for e_node, title in sorted(added.items(), key=lambda kv: na.depth(kv[0])):
            if e_node in relocated_added:
                continue
            ops.append(MintNode(name, e_node, title, row=after_rows[e_node][0].raw))
            node_set_changed = True

        # drop: removed title with no relocate match (descending ordinal → trailing-child)
        for b_node, title in sorted(removed.items(), key=lambda kv: na.parse_node_addr(kv[0]), reverse=True):
            if after_by_title.get(title) in added:
                continue
            ops.append(DropNode(name, b_node))
            node_set_changed = True

        # Which anchor row denotes this sheet is DISCOVERED from the row's own
        # `<name>-SAMRAS` tail label, not looked up in a per-sandbox address table: the
        # table said lcl lived at 1-1-5, which is true of a farm anchor and false of the
        # registrar's (see samras_deps). A sheet no anchor row denotes needs no
        # housekeeping — that is the structure-only case, not a miss.
        if node_set_changed and "anchor" in edited.names():
            anchor_addr = samras_magnitude_addr(edited.sheet("anchor"), name)
            if anchor_addr:
                housekeeping.append((name, anchor_addr, TXA_ID_COLLECTION))

    for name, anchor_addr, collection_addr in housekeeping:
        # An entry exists only when discovery found the row, so the anchor is present.
        ops.append(RecompileMagnitude("anchor", anchor_addr, name))
        label = _collection_label(edited.sheet(name), collection_addr)
        if label is not None:
            ops.append(RebuildCollection(name, collection_addr, label))

    return ops


def _collection_label(doc: Any, collection_address: str) -> str | None:
    for row in doc.rows:
        if row.datum_address == collection_address and len(row.raw) > 1 and row.raw[1]:
            return str(row.raw[1][0])
    return None
