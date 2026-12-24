"""Node-address-level operations (mint / relocate / repoint / rename / drop) plus
the cross-sheet reference rewrite and SAMRAS-magnitude recompile.

These build on :mod:`node_addrs` (the variable-depth tree algebra), :mod:`refs`
(the sandbox reference index), and :mod:`samras_deps`. Unlike the row-level ops
(which reorder ``layer-vg-iteration`` row keys), these change the **node-address
values** stored as magnitudes — and therefore must cascade across every sheet
that references the moved node. Each op returns a :class:`WorkbookDelta` touching
*all* affected sheets, computed against the workbook it is given, so a sequence
composes correctly (the next op sees prior edits).
"""

from __future__ import annotations

import copy
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from typing import Any

from micyte.core.datum_documents import (
    AuthoritativeDatumDocument,
    AuthoritativeDatumDocumentRow,
)
from micyte.core.datum_semantics import parse_datum_address
from micyte.core.document_naming import CanonicalNameError, parse_canonical_document_id
from micyte.core.instance_scope import use_instance
from micyte.core.structures.samras.structure import as_text

from . import field_registry as _fr
from . import labels, row_address, samras_deps
from . import node_addrs as na
from .datum_resolve import _title_slots, title_marker, title_slots
from .local_domain import domain_markers
from .ops import InsertRow, Workbook, WorkbookDelta
from .refs import (
    _head,
    _is_definition_head,
    build_reference_index,
    defined_node_addrs,
    definition_rows,
    is_reference_marker,
    node_ref_markers_for,
)


def _rewrite_row_node_values(row: AuthoritativeDatumDocumentRow, remap: dict[str, str]) -> AuthoritativeDatumDocumentRow:
    """Exact-match remap every head value token (index ≥ 1; self-address preserved)."""
    head = _head(row.raw)
    if head is None:
        return row
    changed = False
    new_head = [head[0]]
    for token in head[1:]:
        mapped = remap.get(token, token) if isinstance(token, str) else token
        if mapped != token:
            changed = True
        new_head.append(mapped)
    if not changed:
        return row
    return AuthoritativeDatumDocumentRow(datum_address=row.datum_address, raw=[new_head, *list(row.raw[1:])])


def _rewrite_sheet(doc: AuthoritativeDatumDocument, remap: dict[str, str], *, skip_row: str | None = None) -> AuthoritativeDatumDocument:
    # skip_row protects a folded node's own definition row from being rewritten onto its target.
    rows = tuple(
        r if r.datum_address == skip_row else _rewrite_row_node_values(r, remap)
        for r in doc.rows
    )
    if rows == doc.rows:
        return doc
    return replace(doc, rows=rows)


def _apply_remap_all_sheets(workbook: Workbook, remap: dict[str, str], *, skip: tuple[str, str] | None = None) -> dict[str, AuthoritativeDatumDocument]:
    """Apply a node-address remap to every sheet; return only the sheets that changed.

    ``skip`` is an optional ``(sheet, row)`` whose row is left untouched.
    """
    touched: dict[str, AuthoritativeDatumDocument] = {}
    for name in workbook.names():
        skip_row = skip[1] if (skip and skip[0] == name) else None
        updated = _rewrite_sheet(workbook.sheet(name), remap, skip_row=skip_row)
        if updated is not workbook.sheet(name):
            touched[name] = updated
    return touched


#: The head a mint given no row writes: a node id pair and a title pair.
_ID_AND_TITLE: tuple[None, ...] = (None,) * 5


def _family_of_address(address: Any) -> str:
    """``"<layer>-<value group>"`` of a datum address, ``""`` for a value that is not one."""
    try:
        layer, value_group, _iteration = parse_datum_address(address)
    except ValueError:
        return ""
    return f"{layer}-{value_group}"


def _def_family_next_address(doc: AuthoritativeDatumDocument, head: Sequence[Any], *, sent: Any = "") -> str:
    """The address a new definition row with ``head`` takes in ``doc``.

    The row's OWN family, the family of its pair count, one past the highest iteration that
    family reaches (:func:`row_address.next_row_address`). That is the store's rule, not a choice
    made here: a row carrying ``n`` pairs lives in ``4-n`` (I7), and an appended row lands one past
    its family's highest (I8). So a sheet of several definition families takes each row in its
    own, and a hole an earlier writer left in a family is neither filled nor in the way.

    Until 2026-11-03 this was the next address of the sheet's ONE definition family, whatever the
    row carried, and a sheet with more was refused "multiple definition families": 27 of the 69
    live documents with definition rows (side-2026-11-03-0146).

    Raises ``ValueError``: ``sheet has no definition family`` when ``doc`` defines no node, and
    ``definition_family_untold`` when the row's family cannot be told: the address it was sent at
    (``sent``) names another family than its pair count, or ``doc`` files definition rows of that
    pair count in another family. The refusal names families and pair counts, never a cell's value.
    """
    family = row_address.family_of(head)
    defines = False
    filed: set[str] = set()
    for row in doc.rows:
        other = _head(row.raw)
        if other is None or not _is_definition_head(other):
            continue
        defines = True
        if row_address.family_of(other) == family:
            filed.add(_family_of_address(row.datum_address) or family)
    if not defines:
        raise ValueError("sheet has no definition family")
    named = _family_of_address(sent) if as_text(sent) else ""
    why: list[str] = []
    if named and named != family:
        why.append(f"it was sent at an address of family {named}")
    elsewhere = sorted(filed - {family})
    if elsewhere:
        why.append(f"this sheet files definition rows of that pair count in {', '.join(elsewhere)}")
    if why:
        pairs = row_address.value_group_of(head)
        raise ValueError(
            f"definition_family_untold: a definition row of {pairs} pair(s) lives in family {family} "
            f"by its pair count, but {' and '.join(why)}, so which family it joins cannot be told "
            "and nothing is written")
    return row_address.next_row_address((row.datum_address for row in doc.rows), head=head)


def _drop_and_renumber(doc: AuthoritativeDatumDocument, drop_addrs: set[str]) -> AuthoritativeDatumDocument:
    """Remove ``drop_addrs`` rows and compact each affected family from its lower bound.

    Family lower bounds are preserved (only gaps left by drops are closed), and
    each kept row's self-address (head[0]) is updated to its new key.
    """
    drop_families = {parse_datum_address(a)[:2] for a in drop_addrs}
    survivors = [r for r in doc.rows if r.datum_address not in drop_addrs]
    # group survivors of affected families, renumber from each family's lower bound
    lowers: dict[tuple[int, int], int] = {}
    for r in doc.rows:
        fam = parse_datum_address(r.datum_address)[:2]
        it = parse_datum_address(r.datum_address)[2]
        lowers[fam] = min(lowers.get(fam, it), it)
    by_family: dict[tuple[int, int], list[AuthoritativeDatumDocumentRow]] = {}
    for r in survivors:
        by_family.setdefault(parse_datum_address(r.datum_address)[:2], []).append(r)
    new_rows: list[AuthoritativeDatumDocumentRow] = []
    for r in survivors:
        fam = parse_datum_address(r.datum_address)[:2]
        if fam not in drop_families:
            new_rows.append(r)
    for fam in drop_families:
        layer, vg = fam
        ordered = sorted(by_family.get(fam, []), key=lambda r: parse_datum_address(r.datum_address)[2])
        nxt = lowers[fam]
        for r in ordered:
            new_addr = f"{layer}-{vg}-{nxt}"
            nxt += 1
            head = _head(r.raw)
            if head is not None and head[0] == r.datum_address:
                new_raw = [[new_addr, *head[1:]], *list(r.raw[1:])]
                new_rows.append(AuthoritativeDatumDocumentRow(datum_address=new_addr, raw=new_raw))
            else:
                new_rows.append(AuthoritativeDatumDocumentRow(datum_address=new_addr, raw=r.raw))
    return replace(doc, rows=tuple(new_rows))


# --------------------------------------------------------------------------- #
# Node-address ops
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class MintNode:
    """Append a new definition row that mints ``node_addr`` (a contiguous child).

    Given no ``row``, the row is ``[row, <node marker>, node_addr, <title marker>, <title blob>],
    [title]``. Given the ``row`` the editor sent, which :func:`compiler.compile_workbook` passes,
    it is that row, as below. Either way each marker of its node id and title pairs is one the
    row's OWN numbering names, read off the sheet's canonical id: ``rf.3-1-1`` / ``rf.3-1-2`` in
    FARM and TAXONOMY, ``rf.3-1-13`` / ``rf.3-1-3`` in REGISTRAR, ARCHETYPE and GLYPH.

    THE ROW IS THE EDITOR'S (2026-11-03, side-2026-11-03-0145). This was handed the node and the
    title of the editor's row and wrote two pairs. On a read-only snapshot of the live store the
    same day, every definition row of glyph's and taxonomy's ``lcl_domain`` (98 and 164 rows) and
    of taxonomy's ``1-1-2-3`` (18) carries a third pair, a glyph or icon node or an ``lcl_id``:
    the mint dropped it, and filed its two-pair row in their three-pair family ``4-3``, which the
    store's replace door refuses (I7). It did the same on 35 slot documents whose rows are a bare
    id pair (``4-1``): 38 of the 42 one-family documents it reached could not take a mint. Now
    the row is written whole: its node id pair and its title pair first, where every definition
    row of every numbering carries them, each marker one its sheet's numbering names
    (:func:`definition_markers`, else ``definition_marker_otherwise``); then every further pair,
    in the order the row holds it; then its tail and anything after the tail. The node cell is
    ``node_addr``, the title cell the blob of ``title`` and the tail's first cell ``title``, so the
    row says what the op mints. A bare id pair is minted bare.

    THE FAMILY IS THE ROW'S (2026-11-03, side-2026-11-03-0146). This minted one past the highest
    iteration of the sheet's ONE definition family and refused a sheet with more: 27 of the 69
    live documents with definition rows, 26 ``lcl_domain`` documents of ``4-3`` and ``4-4`` and
    taxonomy's ``txa`` of ``4-2``, ``4-3`` and ``4-4``, so ``mutate_txa``'s mint could not mint
    on live. A row's family is its pair count, and it lands one past that family's highest
    iteration (:func:`_def_family_next_address`); a row given none is two pairs, in ``4-2``. It is
    refused ``definition_family_untold`` only when its family cannot be told, and no live
    document is a sheet where it cannot.

    THE NUMBERING IS THE ROW'S (2026-11-03, side-2026-11-03-0076). This minted FARM's ``txa_id``
    and ``title`` markers into every sheet. In REGISTRAR and ARCHETYPE numbering ``rf.3-1-1`` is
    ``coordinate`` and ``rf.3-1-2`` is ``msn_id``; in SYSTEM they are ``utc`` and ``coordinate``;
    GLYPH defines neither. Through the ``apply_workbook`` verb, on a REGISTRAR lcl sheet, it
    answered ok/applied and stored the node address in the coordinate cell and the title blob in
    the msn_id cell. A row given none is written in :func:`_definition_markers_of`'s markers, and
    FARM and TAXONOMY mints come out byte for byte as before.

    A FAMILY SPELLED OTHERWISE IS REFUSED (2026-11-03, side-2026-11-03-0070). The markers above
    are the sheet's numbering's, and a family can be spelled in another numbering's: every
    definition row of the sheet is asked :func:`datum_resolve.title_slots` first, so a mint
    never writes one numbering's markers beside rows that speak another's. None of the live
    one-family documents of a read-only snapshot the same day was refused by it.

    Raises ``ValueError`` when the node is already defined, its parent is absent or it is not the
    next contiguous child; when ``row`` does not define the node (``mint_row_defines_another_node``);
    when the sheet defines no node (``sheet has no definition family``) or the row's family cannot
    be told (``definition_family_untold``); then when the sheet's numbering cannot be named
    (``title_numbering_unresolved``), declares no title (``title_undeclared``) or no node id
    (``node_id_undeclared``); when a definition row of the sheet, or a title cell of
    ``row``, is spelled in another numbering (``title_spelled_otherwise``); and when ``row``'s
    node id or title marker is not the numbering's (``definition_marker_otherwise``).
    """

    sheet: str
    node_addr: str
    title: str
    #: The definition row the editor sent, ``[head, tail, ...]``; ``None`` mints two pairs.
    row: Any = field(default=None, hash=False)

    def apply(self, workbook: Workbook) -> WorkbookDelta:
        doc = workbook.sheet(self.sheet)
        node_set = defined_node_addrs(doc)
        if self.node_addr in node_set:
            raise ValueError(f"node already defined: {self.node_addr}")
        parent = na.parent_of(self.node_addr)
        if parent and parent not in node_set:
            raise ValueError(f"mint parent not present: {parent!r}")
        if self.node_addr != na.next_child(parent, node_set):
            raise ValueError(
                f"mint must be the next contiguous child of {parent!r}: "
                f"expected {na.next_child(parent, node_set)}, got {self.node_addr}"
            )
        label = labels.label_for_encoding(self.title)
        sent = self._sent_head()
        row_addr = _def_family_next_address(doc, sent or _ID_AND_TITLE, sent=sent[0] if sent else "")
        node, title = _definition_markers_of(doc)
        # The family the row joins speaks this numbering, or the mint is refused, not written in
        # this numbering's markers beside rows spelled in another's. ``title`` is the pair's title
        # marker (_title_marker_of), so it is resolved once for the sheet, not once per row.
        msn, sandbox = _pair_of(doc)
        for row in doc.rows:
            head = _head(row.raw)
            if head is not None and _is_definition_head(head):
                _title_slots(row.raw, title, sandbox=sandbox, msn_id=msn)
        blob = labels.encode_label_bits(label)
        if sent is None:
            raw = [[row_addr, node, self.node_addr, title, blob], [self.title]]
        else:
            finding = definition_markers(doc).otherwise(sent)
            if finding:
                raise ValueError(finding)
            raw = _as_minted(self.row, sent, address=row_addr, node_addr=self.node_addr, blob=blob,
                             title=self.title)
            # A further pair the editor sent may sit after the title marker too; a title cell
            # that holds an address is refused here as it is in every other row.
            _title_slots(raw, title, sandbox=sandbox, msn_id=msn)
        delta = InsertRow(self.sheet, row_addr, raw).apply(workbook)
        return WorkbookDelta(touched_sheets=delta.touched_sheets, address_map=delta.address_map)

    def _sent_head(self) -> list[Any] | None:
        """The head of :attr:`row`, ``None`` without one; refused unless it defines the node."""
        if self.row is None:
            return None
        head = _head(self.row)
        defines = as_text(head[2]) if head is not None and _is_definition_head(head) else None
        if defines != self.node_addr:
            raise ValueError(
                f"mint_row_defines_another_node: the row sent to mint {self.node_addr!r} "
                + (f"defines {defines!r}" if defines is not None else "defines no node")
                + ", and written it would not mint the node the op names")
        return head


def _as_minted(row: Any, head: Sequence[Any], *, address: str, node_addr: str, blob: str,
               title: str) -> list[Any]:
    """``row`` as :class:`MintNode` writes it at ``address``: every cell of ``head`` and every pair
    in the order it holds them, with the node cell ``node_addr``, the title cell (when it has one)
    ``blob`` and the tail's first cell ``title``; the rest of the tail and anything after it as
    sent. Copied, so the editor's row is never the stored one."""
    written = copy.deepcopy(list(head))
    written[0], written[2] = address, node_addr
    if len(written) >= 5:
        written[4] = blob
    tail = row[1] if len(row) > 1 and isinstance(row[1], (list, tuple)) else ()
    return [written, [title, *copy.deepcopy(list(tail[1:]))], *copy.deepcopy(list(row[2:]))]


@dataclass(frozen=True)
class RelocateNode:
    """Re-parent ``node_addr`` under ``new_parent`` (sibling-renumber + ref cascade)."""

    sheet: str
    node_addr: str
    new_parent: str

    def apply(self, workbook: Workbook) -> WorkbookDelta:
        doc = workbook.sheet(self.sheet)
        node_set = defined_node_addrs(doc)
        if self.node_addr not in node_set:
            raise ValueError(f"node not defined in {self.sheet}: {self.node_addr}")
        remap, _new_node = na.relocate_subtree_remap(self.node_addr, self.new_parent, node_set)
        touched = _apply_remap_all_sheets(workbook, remap)
        return WorkbookDelta(touched_sheets=touched, node_addr_remap=remap)


@dataclass(frozen=True)
class RepointNode:
    """Fold references to ``node_addr`` onto an existing ``target`` node.

    Rewrites every *reference* to ``node_addr`` across the sandbox to ``target``,
    leaving ``node_addr``'s own definition row intact (so a subsequent
    :class:`DropNode` can remove it). ``target`` must already be defined.
    """

    sheet: str
    node_addr: str
    target: str

    def apply(self, workbook: Workbook) -> WorkbookDelta:
        index = build_reference_index(workbook)
        if self.target not in index.defined_nodes():
            raise ValueError(f"repoint target not defined: {self.target}")
        owner = index.defining_row(self.node_addr)
        skip = (owner.sheet, owner.row) if owner else None
        touched = _apply_remap_all_sheets(workbook, {self.node_addr: self.target}, skip=skip)
        return WorkbookDelta(touched_sheets=touched, node_addr_remap={self.node_addr: self.target})


def _pair_of(doc: AuthoritativeDatumDocument) -> tuple[str, str]:
    """The ``(msn, sandbox)`` ``doc``'s own canonical id names, ``lv.<msn>.<sandbox>.<name>.<hash>``.

    A numbering belongs to that pair, so a marker read through it is the row's own. An id that
    names no pair is refused, as the retitle refuses it.
    """
    try:
        address = parse_canonical_document_id(doc.document_id)
    except CanonicalNameError as exc:
        raise ValueError(
            f"title_numbering_unresolved: {doc.document_id!r} is not a canonical id, so it names "
            "no (msn, sandbox) whose numbering could say which cell is the title"
        ) from exc
    return address.msn_id or "", address.sandbox or ""


def _title_marker_of(doc: AuthoritativeDatumDocument) -> str:
    """The marker that heads a TITLE cell in the numbering ``doc``'s rows speak.

    Read off the document's own canonical id (:func:`_pair_of`) by
    :func:`datum_resolve.title_marker`, so the answer is the row's own, and no caller can pass one
    that disagrees with the row it writes.
    """
    msn, sandbox = _pair_of(doc)
    return title_marker(sandbox, msn_id=msn)


def _definition_markers_of(doc: AuthoritativeDatumDocument) -> tuple[str, str]:
    """``(node marker, title marker)`` a NEW definition row of ``doc`` is written with.

    Both from the numbering of the document's own ``(msn, sandbox)``, by the rule that already
    writes each: the title by :func:`_title_marker_of` (the rule :class:`RenameNode` writes by,
    with its refusals), and the node by :func:`local_domain.domain_markers` (the rule every seeded
    local domain and the marker migration write by: the numbering's ``txa_id`` or ``lcl_id`` that
    reads as a TYPE). The node marker is asked with the SANDBOX inside the pair's own instance
    scope, which is how :func:`datum_resolve.title_marker` asks for the title, so both come from
    one numbering and neither from the caller's scope.

    Raises ``ValueError`` ``node_id_undeclared`` for a numbering that numbers no node id: a row
    minted there could not say which node it defines. (SYSTEM was one until 2026-11-20, when it
    borrowed ``lcl_id``; every numbering the registry names now answers.)
    """
    title = _title_marker_of(doc)
    msn, sandbox = _pair_of(doc)
    with use_instance(msn):
        try:
            return domain_markers(sandbox)[0], title
        except ValueError:
            # Named as the title's refusal names it: the pair resolved, or the title would have
            # refused first, so this lookup answers.
            numbering = _fr.namespace_for_sandbox(sandbox, msn_id=msn)
            raise ValueError(
                f"node_id_undeclared: the {numbering} numbering ({msn!r}, {sandbox!r}) declares no "
                "node id that reads as a type (txa_id or lcl_id), so a row minted there could not "
                "say which node it defines"
            ) from None


@dataclass(frozen=True)
class DefinitionMarkers:
    """The markers a DEFINITION row of a sheet carries, in the numbering its canonical id names.

    A definition row (:func:`refs._is_definition_head`) opens with a node id pair and, unless it is
    a bare id pair, a title pair. Which markers those are is the numbering's: the node id one it
    reads as a node id (:func:`refs.node_ref_markers_for`, its ``txa_id`` or ``lcl_id``), the
    title the one it names ``title`` (:func:`datum_resolve.title_marker`). A row is recognised as
    a definition by the UNION of three numberings' node id markers, so a row can read as one in a
    sheet whose numbering reads those markers as other fields: in REGISTRAR and ARCHETYPE
    ``rf.3-1-1`` is the ``coordinate`` and ``rf.3-1-2`` the ``msn_id``, and GLYPH names neither.
    Pairs after the title pair are the row's own, and are not judged here.
    """

    numbering: str
    msn: str
    sandbox: str
    node_ids: frozenset[str]
    title: str

    def otherwise(self, head: Sequence[Any]) -> str:
        """``""`` when the definition ``head`` carries this numbering's markers, else the
        ``definition_marker_otherwise`` finding. It names the markers the row carries, the ones
        the numbering names, the numbering and its pair, and never a cell's value."""
        found = as_text(head[1]) if len(head) > 1 else ""
        titled = len(head) >= 5
        found_title = as_text(head[3]) if titled else ""
        if found.lower() in self.node_ids and (not titled or found_title == self.title):
            return ""
        carries = f"defines its node by {_marker_shown(found)}"
        names = "defines a node by " + (" or ".join(sorted(self.node_ids)) or "no marker (it numbers no node id)")
        if titled:
            carries += f" and titles it after {_marker_shown(found_title)}"
            names += f" and titles it after {self.title}"
        return (
            f"definition_marker_otherwise: the row {carries}, where the {self.numbering} numbering of "
            f"({self.msn!r}, {self.sandbox!r}) {names}. It is spelled in another numbering, and "
            "this one reads its cells as other fields than a node and its title")


def _marker_shown(token: str) -> str:
    """A marker as a finding may name it: a cell that is not one is data, and is not shown."""
    return token if is_reference_marker(token) else "a cell that is not a marker"


def definition_markers(doc: AuthoritativeDatumDocument) -> DefinitionMarkers:
    """The :class:`DefinitionMarkers` of the numbering ``doc``'s own canonical id names.

    The pair is read off the id (:func:`_pair_of`), and the title marker by the rule every title
    writer reads it by (:func:`datum_resolve.title_marker`). The numbering is the pair's claim, or
    its sandbox name where the name answers alone, and its node ids are asked of that numbering
    exactly, whoever is in scope.

    Raises ``ValueError`` (``title_numbering_unresolved``, ``title_undeclared``) when nothing names
    the numbering or it declares no title.
    """
    msn, sandbox = _pair_of(doc)
    title = title_marker(sandbox, msn_id=msn)
    with use_instance(msn):
        numbering = (_fr.claimed_namespace(msn, sandbox) if msn else "") or _fr.namespace_for_sandbox(
            sandbox, msn_id=msn)
    node_ids = node_ref_markers_for(numbering)
    return DefinitionMarkers(numbering=numbering, msn=msn, sandbox=sandbox, node_ids=node_ids, title=title)


@dataclass(frozen=True)
class RenameNode:
    """Rename a node's title (label tail + 512-bit title magnitude); address unchanged.

    The row is the node's FIRST definition row in ``sheet`` (:func:`refs.definition_rows`). The
    title magnitude is the cell after the marker that the row's OWN numbering names
    ``title``, read off the sheet's canonical id (:func:`_title_marker_of`): ``rf.3-1-2`` in FARM
    and TAXONOMY, ``rf.3-1-3`` in REGISTRAR, ARCHETYPE and GLYPH, ``rf.3-1-5`` in SYSTEM. Only the
    odd, marker slots are read as markers (a head is ``[self_address] + pairs``), so a magnitude
    that happens to equal the marker stays data. Every title pair the head carries is rewritten;
    a head that carries none (a bare id pair) is left as it is, and its title is the tail's alone.
    The tail's first element becomes ``new_title``, and the rest of the row is kept
    (:func:`labels.retitled_raw`).

    THE ROW IS THE ONE THE COMPILER READ (2026-11-03, side-2026-11-03-0077). This wrote the node's
    first definition in the WORKBOOK (:func:`build_reference_index`), while ``compile_workbook``
    diffed the node's LAST definition row of the sheet. Where a sheet defines a node twice, a tail
    edit of the second row renamed the first and left the edited row as it was. Where an earlier
    sheet defines the same address, this refused the sheet's own row (``node not defined in
    txa_registry``): a read-only snapshot of the live store the same day held 4,775 such
    definitions, 4,718 in a taxonomy sandbox whose ``txa`` comes before ``txa_registry``,
    ``lcl_domain`` and one more sheet, and 57 in two registrar-numbered sandboxes. Both now read
    the sheet's own first definition row, the row every reader of a title shows.

    WHAT A RETITLE KEEPS (2026-11-03, side-2026-11-03-0079). This replaced the whole tail with
    ``[new_title]`` and dropped any sidecar, where the other two retitle writers
    (``datum_resolve.rewrite_title``, the local-domain verbs' ``_retitled``) keep ``tail[1:]`` and
    ``raw[2:]``. It keeps them too now. No definition row of that snapshot carried either, so the
    13,198 live definition rows rename byte for byte as before.

    THE NUMBERING IS THE ROW'S (2026-11-03, side-2026-11-03-0065). This rewrote the cell after
    EVERY ``rf.3-1-2`` token, at any slot, in every numbering, and ``rf.3-1-2`` is the title only
    in FARM and TAXONOMY: it is ``msn_id`` in REGISTRAR and ARCHETYPE and ``coordinate`` in
    SYSTEM. ``compile_workbook`` turned a tail edit of two REGISTRAR lcl rows into two renames.
    One left the row's head title as it was under the new tail, and the other wrote the row's
    ``msn_id`` with the title blob. The ``apply_workbook`` verb plans and writes exactly that. A
    read-only snapshot of the live store the same day held 2,689 REGISTRAR, ARCHETYPE and GLYPH
    definition rows, and none carried either mark. Every one of the 2,650 that carry a title
    cell would have kept its old head title under a renamed tail. The 10,509 FARM and TAXONOMY
    definition rows come out byte for byte as before.

    THE ROW'S SPELLING TOO (2026-11-03, side-2026-11-03-0070). A row can be spelled in another
    numbering than its sheet's, and its title cells now come from
    :func:`datum_resolve.title_slots`, which refuses such a row. In a FARM sheet holding a
    REGISTRAR-spelled family, this wrote the title blob over the msn id REGISTRAR keeps after
    ``rf.3-1-2``, and on a row with no FARM title cell it renamed the tail under the head's old
    title. None of the 13,198 definition rows of a read-only snapshot of the live store the same
    day was spelled otherwise, so every one renames as before.

    Raises ``ValueError`` when the sheet does not define the node (``node not defined in``), when
    the sheet's numbering cannot be named (``title_numbering_unresolved``) or declares no title
    (``title_undeclared``), both from :func:`datum_resolve.title_marker`, or when the row is
    spelled in another numbering (``title_spelled_otherwise``, :func:`datum_resolve.title_slots`).
    """

    sheet: str
    node_addr: str
    new_title: str

    def apply(self, workbook: Workbook) -> WorkbookDelta:
        doc = workbook.sheets.get(self.sheet)
        defining = definition_rows(doc).get(as_text(self.node_addr)) if doc is not None else None
        if not defining:
            raise ValueError(f"node not defined in {self.sheet}: {self.node_addr}")
        target = defining[0]
        msn, sandbox = _pair_of(doc)
        rows: list[AuthoritativeDatumDocumentRow] = []
        for row in doc.rows:
            if row is not target:
                rows.append(row)
                continue
            head = _head(row.raw)
            label = labels.label_for_encoding(self.new_title)
            new_head = list(head)
            # the row's own title cells (a row spelled in another numbering is refused)
            for i in title_slots(row.raw, sandbox=sandbox, msn_id=msn):
                new_head[i] = labels.encode_label_bits(label)
            rows.append(AuthoritativeDatumDocumentRow(
                datum_address=row.datum_address, raw=labels.retitled_raw(row.raw, new_head, self.new_title)))
        return WorkbookDelta(touched_sheets={self.sheet: replace(doc, rows=tuple(rows))})


@dataclass(frozen=True)
class DropNode:
    """Delete a node's definition row(s) (+ sibling renumber). Blocked if referenced."""

    sheet: str
    node_addr: str

    def apply(self, workbook: Workbook) -> WorkbookDelta:
        index = build_reference_index(workbook)
        if index.is_referenced(self.node_addr):
            raise ValueError(f"cannot drop still-referenced node: {self.node_addr}")
        doc = workbook.sheet(self.sheet)
        node_set = defined_node_addrs(doc)
        if self.node_addr not in node_set:
            raise ValueError(f"node not defined in {self.sheet}: {self.node_addr}")
        sibling_remap, removed_subtree = na.remove_subtree_remap(self.node_addr, node_set)
        # rows that DEFINE a removed node (head[2] in removed_subtree) get dropped
        drop_rows: set[str] = set()
        for row in doc.rows:
            head = _head(row.raw)
            if head is not None and len(head) >= 3 and str(head[2]) in removed_subtree and _is_definition_head(head):
                drop_rows.add(row.datum_address)
        new_doc = _drop_and_renumber(doc, drop_rows)
        # apply the sibling node-address renumber across all sheets (post-drop workbook)
        post = workbook.with_sheet(self.sheet, new_doc)
        touched = _apply_remap_all_sheets(post, sibling_remap)
        touched.setdefault(self.sheet, post.sheet(self.sheet))
        return WorkbookDelta(touched_sheets=touched, node_addr_remap=sibling_remap)


# --------------------------------------------------------------------------- #
# Cross-sheet primitives
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class RewriteRefs:
    """Apply a node-address remap to every reference slot across all sheets."""

    remap: dict[str, str]

    def apply(self, workbook: Workbook) -> WorkbookDelta:
        touched = _apply_remap_all_sheets(workbook, dict(self.remap))
        return WorkbookDelta(touched_sheets=touched, node_addr_remap=dict(self.remap))


@dataclass(frozen=True)
class RecompileMagnitude:
    """Recompute a SAMRAS magnitude row over a source sheet's current node set."""

    sheet: str
    anchor_address: str
    node_source_sheet: str

    def apply(self, workbook: Workbook) -> WorkbookDelta:
        doc = workbook.sheet(self.sheet)
        node_set = defined_node_addrs(workbook.sheet(self.node_source_sheet))
        rows: list[AuthoritativeDatumDocumentRow] = []
        found = False
        for row in doc.rows:
            if row.datum_address == self.anchor_address:
                found = True
                rows.append(AuthoritativeDatumDocumentRow(
                    datum_address=row.datum_address,
                    raw=samras_deps.recompiled_magnitude_raw(row, node_set),
                ))
            else:
                rows.append(row)
        if not found:
            raise ValueError(f"magnitude row not found: {self.anchor_address}")
        return WorkbookDelta(touched_sheets={self.sheet: replace(doc, rows=tuple(rows))})


@dataclass(frozen=True)
class RebuildCollection:
    """Rebuild a RUDI collection row (e.g. txa 5-0-1) over the current def-family rows."""

    sheet: str
    collection_address: str
    label: str

    def apply(self, workbook: Workbook) -> WorkbookDelta:
        doc = workbook.sheet(self.sheet)
        refs = [
            r.datum_address
            for r in sorted(doc.rows, key=lambda x: parse_datum_address(x.datum_address))
            if (h := _head(r.raw)) is not None and _is_definition_head(h)
        ]
        rows: list[AuthoritativeDatumDocumentRow] = []
        found = False
        for row in doc.rows:
            if row.datum_address == self.collection_address:
                found = True
                rows.append(AuthoritativeDatumDocumentRow(
                    datum_address=row.datum_address,
                    raw=[[self.collection_address, "~", *refs], [self.label]],
                ))
            else:
                rows.append(row)
        if not found:
            rows.append(AuthoritativeDatumDocumentRow(
                datum_address=self.collection_address,
                raw=[[self.collection_address, "~", *refs], [self.label]],
            ))
        return WorkbookDelta(touched_sheets={self.sheet: replace(doc, rows=tuple(rows))})
