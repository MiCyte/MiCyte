"""Replace a node's WRITING: its own small document of ``text_note`` rows, filed as a slot.

A node of a local domain can hold a writing. The writing is a document of the sandbox,
named by the address of the slot it hangs on (``1-7``), each row one line of text in the
anchor's title field. :func:`save_note` replaces the lines of a writing that exists, the
whole note at once, through the store's door (`replace_documents_efficient`). That cost is
why a surface saves on an explicit button and never on keystrokes.

It lived in a host's runtime until 2026-12-09. The local-domain verbs call it (a node that
moves takes the writings that say its address with it), so it is here, where a store on any
machine has it. MINTING a slot for a node that holds no writing yet is the document verbs'
act, and is not in this module.

The line rules live in `micyte.tools.note_books` (``wrap_lines``, ``unstorable``): ONE
statement of what a note can hold, shared with the read model and the tests. They are
imported where they are used, because importing `micyte.tools` registers every tool and a
store's write verb does not need one. Every row is archetype-checked before it is
persisted: a row no reader will ever draw is refused, not written.

``save_note`` refuses any name that is not a SLOT ADDRESS and any existing rows the
``text_note`` archetype does not cover: a verb that replaced ARBITRARY documents by name
would be a datum eraser wearing a notes label.
"""

from __future__ import annotations

import dataclasses
from contextlib import nullcontext as _no_scope
from typing import Any

from micyte.agro.doc_lib import TENANT, _finalize
from micyte.core import archetypes as arc
from micyte.core.datum_documents import AuthoritativeDatumDocumentRow
from micyte.core.datum_ops import archetype_shape as ash
from micyte.core.datum_ops import field_registry as _fr
from micyte.core.datum_ops import local_domain as _ld
from micyte.core.datum_ops.datum_resolve import as_text
from micyte.core.datum_ops.labels import encode_label_bits
from micyte.engine.write_kernel import NO_NUMBERING, agree_with_anchor, held_by_several, refusal


def scoped(msn: str):
    """Instance scope for the write, when the msn is known.

    The archetype fold resolves a sandbox's namespace through the (msn, sandbox) PAIR
    (`namespace_for_sandbox` reads the ambient scope when no explicit msn rides the
    call), and an app sandbox's claim exists ONLY under the pair — measured on the
    oveure-install rehearsal, where an unscoped save folded every line to `<3-1-3>`
    and refused its own rows.
    """
    from micyte.core.instance_scope import use_instance

    return use_instance(msn) if msn else _no_scope()


def title_marker(sandbox: str, *, msn_id: str = "") -> str:
    """The marker a writing's line carries its text by, as ``(msn_id, sandbox)`` numbers it.

    The numbering is settled once and then read EXACTLY. Asked by its name again, the
    registry answered for a sandbox of that name where the instance in scope keeps one under
    another numbering."""
    return _fr.marker_in(_fr.namespace_for_sandbox(sandbox, msn_id=msn_id), "title")


def line_marker(sandbox: str, *, msn_id: str) -> tuple[str, str]:
    """``(the marker a line is carried by, "")``, or ``("", why this sandbox spells none)``.

    A sandbox spells no line when nobody knows its numbering: its anchor names no base and
    none has been claimed for it. Until 2026-12-10 that was the registry's own ``KeyError``,
    raised through both verbs that write a line: a door answered with an exception whose
    text names the instance, a node with no slot had been given one for the words first,
    and a writing that existed was refused as holding rows that are not a writing's, because
    its rows had been folded by a numbering asked for by the sandbox's name.
    """
    try:
        # Every numbering keeps a title, so what can fail here is the sandbox's numbering.
        return title_marker(sandbox, msn_id=msn_id), ""
    except KeyError:
        return "", f"{sandbox}: {NO_NUMBERING}"


def lines_as_rows(
    lines: list[str], *, sandbox: str, msn_id: str, registry: Any,
) -> tuple[list[AuthoritativeDatumDocumentRow], str]:
    """``lines`` as the rows ``(msn_id, sandbox)`` spells them, or ``(.., why not)``: the
    sandbox spells no line (:func:`line_marker`), or the archetype does not take these
    (:func:`note_rows`)."""
    marker, why = line_marker(sandbox, msn_id=msn_id)
    if why:
        return [], why
    return note_rows(lines, marker=marker, sandbox=sandbox, registry=registry)


def note_rows(
    lines: list[str], *, marker: str, sandbox: str, registry: Any,
) -> tuple[list[AuthoritativeDatumDocumentRow], str]:
    """The note's rows, archetype-checked, or ``(.., error)``.

    Zero lines yields the blank-document no-op row the package installer writes — a
    document must hold a row, and a no-op is not a line (the read model skips it).
    """
    from micyte.tools.note_books import NOTE_ARCHETYPE

    archetype = registry.get(NOTE_ARCHETYPE)
    if archetype is None:
        return [], f"this store has no {NOTE_ARCHETYPE} archetype; mint the library first"
    if not lines:
        return [AuthoritativeDatumDocumentRow(datum_address="4-1-1", raw=[["4-1-1"]])], ""
    rows: list[AuthoritativeDatumDocumentRow] = []
    for index, line in enumerate(lines, start=1):
        address = f"4-1-{index}"
        head = [address, marker, encode_label_bits(line)]
        shape = ash.row_shape([head], sandbox=sandbox)
        if not archetype.covers(shape):
            return [], f"line {index} would fold to {shape}, which {NOTE_ARCHETYPE} does not cover"
        rows.append(AuthoritativeDatumDocumentRow(datum_address=address, raw=[head]))
    return rows, ""


def checked_lines(text: str) -> tuple[list[str], str]:
    from micyte.tools.note_books import NOTE_CHAR_BUDGET, unstorable, wrap_lines

    bad = unstorable(text)
    if bad:
        return [], (
            f"the note carries {bad!r}, which a title babelette cannot store — it is "
            "fixed-width printable ASCII, one line per row. Replace those characters "
            "and try again.")
    normalized = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    if len(normalized) > NOTE_CHAR_BUDGET:
        # The writing budget (the name-first tree): 4096 ASCII per note, stated once
        # in note_books and refused here with the overage named.
        return [], (
            f"this writing is {len(normalized)} characters; a note holds at most "
            f"{NOTE_CHAR_BUDGET}. Trim {len(normalized) - NOTE_CHAR_BUDGET}, or split "
            "it across nodes — grouping is what the tree is for.")
    return wrap_lines(text), ""


def is_writing_name(name: str) -> bool:
    """Whether ``name`` is a document THIS surface writes: a SLOT address.

    The guard `save_note` has always stated — "a route that replaced ARBITRARY documents by
    name would be a datum eraser wearing a notes label". A local domain log names a
    document by the slot it hangs on (``1-7``), and a bare node address is as narrow a
    class as the retired ``note_`` prefix was: it cannot collide with ``anchor``,
    ``lcl_domain`` or any baseline document, all of which carry letters.

    The ``note_`` half went with the convention on 2026-08-20 — zero documents on the
    corpus carry it, and a name class nothing can be in is a gate that only ever widens
    what may be overwritten.

    The archetype check downstream is unchanged and still does the real work: whatever the
    name, a document whose rows are not ``text_note`` is refused.
    """
    return _ld.is_node_address(as_text(name))


def save_note(
    store: Any, *, sandbox_id: str, msn_id: str = "", name: str,
    text: str = "", tenant_id: str = TENANT,
) -> dict[str, Any]:
    """Replace the note's lines with ``text``'s. The whole note, atomically.

    The writing is addressed by ``(msn, sandbox, name)``, the store's own rule
    (``document_id_for``). With no ``msn_id``, a sandbox name only one instance holds still
    answers. One several hold is read as the instance in scope, and with no scope it is
    refused: a lookup by name alone answers whichever instance the index yields, and a write
    that landed in another instance's books looks exactly like one that worked.

    Once the writing is FOUND its owner is known, and its lines are read and spelled as that
    instance numbers the sandbox. Until 2026-12-09 they were read as the caller's msn said,
    and a caller that named none and had nobody in scope had the sandbox read by its NAME:
    in a sandbox numbered by a claim its instance made, every line folded to another field
    and the writing was refused as "not text_note".
    """
    from micyte.adapters.sql.datum_store import AmbiguousSandboxError
    from micyte.core.document_naming import CanonicalNameError, parse_canonical_document_id
    from micyte.tools._viewscope import read_document
    from micyte.tools.note_books import NOTE_ARCHETYPE

    sandbox, note_name = as_text(sandbox_id), as_text(name)
    if not sandbox:
        return refusal("no sandbox selected; a note has to be written in someone's shelf")
    if not is_writing_name(note_name):
        return refusal(
            f"{note_name!r} is not a writing — this route rewrites note_* documents and "
            "local-domain slots only")
    lines, refused = checked_lines(text)
    if refused:
        return refusal(refused)

    msn = as_text(msn_id)
    with scoped(msn):
        try:
            document_id = store.document_id_for(
                tenant_id=tenant_id, sandbox=sandbox, name=note_name, msn_id=msn)
        except AmbiguousSandboxError as exc:
            return held_by_several(store, sandbox, exc)
        if not document_id:
            return refusal(f"{sandbox} has no note named {note_name!r} — write it first")
    try:
        owner = msn or parse_canonical_document_id(str(document_id)).msn_id
    except CanonicalNameError:
        owner = msn
    problem = agree_with_anchor(store, sandbox=sandbox, msn_id=owner, tenant_id=tenant_id)
    if problem:
        return refusal(problem)
    with scoped(owner):
        document = read_document(store, tenant_id=tenant_id, document_id=document_id)
        if document is None:
            return refusal(f"{note_name!r} is in the index but could not be read")
        # Asked before a row is folded: the rows there are read by the same numbering.
        marker, why = line_marker(sandbox, msn_id=owner)
        if why:
            return refusal(why)

        library = store.read_documents_by_sandbox(
            tenant_id=tenant_id, sandbox=arc.ARCHETYPE_SANDBOX)
        registry = arc.registry_for(library)
        archetype = registry.get(NOTE_ARCHETYPE)
        for row in getattr(document, "rows", ()) or ():
            head = ash._row_head(row.raw)
            if len(head) <= 1:  # the blank-document no-op row
                continue
            if archetype is None or not archetype.covers(
                ash.row_shape(row.raw, sandbox=sandbox)
            ):
                return refusal(
                    f"{note_name!r} holds rows that are not {NOTE_ARCHETYPE} — refusing "
                    "to replace a document this surface did not write")

        rows, refused = note_rows(lines, marker=marker, sandbox=sandbox, registry=registry)
        if refused:
            return refusal(refused)

        updated, _ = _finalize(dataclasses.replace(document, rows=tuple(rows)), note_name)
        # The store door keys the `documents` row under the row id it had, stamps it with
        # this write's clock and edits the persisted projection in place, in its own
        # transaction. A second writer of that row after the door (removed 2026-11-02)
        # moved the note to the end of the catalog order and cost every reader after it
        # a whole-projection rebuild.
        store.replace_documents_efficient(
            tenant_id=tenant_id, replacements=[(document_id, updated)])
    return {"ok": True, "name": note_name, "document_id": updated.document_id,
            "lines": len(lines)}


__all__ = ["checked_lines", "is_writing_name", "line_marker", "lines_as_rows", "note_rows",
           "save_note", "scoped", "title_marker"]
