"""A host reading and writing ONE hosted instance's own ``system/msn_profile``.

The capability Director's Instances pane has promised since 2026-10-19 and nothing
supplied. Its notice says *"its profile is the msn_profile in its own system sandbox,
edited on the Profile tab"*, and the Profile tab is ``ProfileAdminEditViewer``, which
reads ``read_sandbox_catalog(..., sandbox="registrar")`` and says so: *"The registrar
sandbox and nothing else: every document this tool draws is one."* The tab the notice
sends you to cannot reach the document the notice names.

TWO READINGS OF ONE NAME, which is why this is a separate door and not a wider one
(``feedback_two_denotations_or_none``):

* ``directory.build_profile`` ASSEMBLES a profile by scanning registrar documents for
  rows carrying an msn. It is the right answer for the 121 of 123 farm legal entities
  that have no instance of their own, where the registrar IS their directory.
* ``system/msn_profile`` is a DOCUMENT each provisioned instance holds in its own core
  sandbox -- what it maintains of itself. That is this module's subject, and nothing
  wrote it.

WHAT IS AND IS NOT CHECKED HERE. Bounded by a declared field set, per the rule the
registrar's own writer states: a field this module does not name cannot be set, and a
field the target anchor does not DEFINE is refused rather than written at a guessed
address -- when it carries a value; an EMPTY one is dropped, because the form posts every
declared column and an empty cell asks for a field to be absent, which a row that cannot
hold it already is. The ROW is judged against the archetype the document declares
(``system_profile``, per ``instance_baseline.BASELINE_DOCUMENTS``) before it is written,
and refused by that name when the archetype does not cover it: the replace door this
writer goes through judges I6/I7/I8 and not I9. The ACTOR is not judged here. The route
gates, exactly as ``/portal/api/v2/registrar/<action>`` does through
``_datum_write_denied`` -- so a caller reaching this function directly is already past
the gate, and this docstring is the only thing that says so.

NUMBERING IS NOT THE SANDBOX NAME. Every instance's core sandbox is called ``system``,
and three field-registry namespaces disagree about where ``title`` sits: ``3-1-3`` under
REGISTRAR, ``3-1-5`` under SYSTEM, ``3-1-2`` under FARM. Six of the nine live instances
hold a ``system`` sandbox whose anchor speaks REGISTRAR. So every marker here is resolved
through ``namespace_for_sandbox(sandbox, msn_id=...)`` and never through the sandbox name
-- writing ``rf.3-1-5`` into a registrar-numbered row would not error, it would put a
title into the ``website`` slot.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from dataclasses import field as _field
from pathlib import Path
from typing import Any

from micyte.core.datum_ops.datum_resolve import as_text, decode_label
from micyte.core.document_naming import CanonicalNameError, parse_canonical_document_id
from micyte.core.instance_baseline import MSN_PROFILE_DOCUMENT

TENANT_DEFAULT = "fnd"

#: What a host may set on a hosted instance's own profile, and nothing else.
#:
#: ``msn_id`` is absent deliberately: it is the row's IDENTITY, the thing every other
#: cell is about, and a door that could change it is a door that can point one
#: instance's profile at another instance. It is seeded on a new row from the document
#: the row lives in, which cannot be wrong.
EDITABLE_FIELDS: tuple[str, ...] = ("title", "dns", "email", "website")

#: Fields this WRITER stores as a fixed-width ASCII babelette rather than plain text.
#:
#: Measured across all eight populated ``msn_profile`` rows on 2026-10-25: every
#: ``title`` is bit-encoded. ``decode_label`` accepts both, so a plain title would READ
#: correctly and sit in the store as the one row of nine written in a different shape --
#: which is how a convention stops being one.
#:
#: What is READ is a different question from what is written. Re-measured 2026-10-29
#: (`evidence/director-profile-door-shape-2026-10-29`): ``dns`` is plain on seven rows
#: and bit-encoded on one, so "is this cell unchanged" is asked of the cell AS STORED
#: (:func:`_same_reading`), never of one spelling of it. Compared against the plain
#: spelling, that row's ``dns`` read as changed on every post and a no-op post rewrote it.
LABEL_ENCODED_FIELDS: frozenset[str] = frozenset({"title"})


@dataclass(frozen=True)
class ClientProfile:
    """One hosted instance's own profile row, resolved under its own numbering."""

    msn_id: str
    sandbox: str
    namespace: str
    document_id: str
    datum_address: str = ""
    label: str = ""
    fields: dict[str, str] = _field(default_factory=dict)

    @property
    def has_row(self) -> bool:
        """Does the document carry a row yet?

        The document exists on every provisioned instance -- it is in
        ``instance_baseline.BASELINE_DOCUMENTS`` -- and one live instance's holds ZERO
        rows. An empty profile is a thing to FILL, not a thing to create, which is why
        :func:`save_client_profile` refuses a missing document and accepts an empty one.
        """
        return bool(self.datum_address)


def _err(message: str) -> dict[str, Any]:
    return {"ok": False, "error": message}


def _rows(document: Any) -> list[Any]:
    return list(getattr(document, "rows", ()) or ())


def _head(row: Any) -> list[Any]:
    raw = getattr(row, "raw", None)
    if isinstance(raw, list) and raw and isinstance(raw[0], list):
        return list(raw[0])
    return list(raw) if isinstance(raw, list) else []


def _label(row: Any) -> str:
    raw = getattr(row, "raw", None)
    if isinstance(raw, list) and len(raw) > 1 and isinstance(raw[-1], list) and raw[-1]:
        return "" if raw[-1][0] is None else str(raw[-1][0])
    return ""


def _profile_document(store: Any, *, msn_id: str, tenant_id: str) -> Any | None:
    """The ``msn_profile`` document this msn holds, found by ADDRESS not by sandbox name.

    The index is scanned for the pair rather than asking for ``sandbox="system"``,
    because "the core sandbox is called system" is true of every instance NOW and the
    farms predate it -- ``PortalInstance.is_provisioned`` records the same lesson about
    the same guess, and a predicate that names a sandbox is one rename from being wrong.
    """
    from micyte.ports.datum_store import AuthoritativeDatumDocumentRequest

    index = store.read_document_index(AuthoritativeDatumDocumentRequest(tenant_id=tenant_id))
    for entry in index.documents:
        document_id = as_text(getattr(entry, "document_id", ""))
        try:
            parsed = parse_canonical_document_id(document_id)
        except CanonicalNameError:
            continue
        if parsed.msn_id != msn_id or parsed.name != MSN_PROFILE_DOCUMENT:
            continue
        return store.read_authoritative_document(
            tenant_id=tenant_id, document_id=document_id)
    return None


def _same_reading(held: str, text: str) -> bool:
    """Does the cell AS STORED already read as ``text``?

    A plain cell equals the text; an encoded cell decodes to it. The form posts back the
    reading this module gave it, so this is exactly the question "did the operator change
    this cell". The question the first cut asked instead -- "is the stored cell the
    spelling I would write" -- counted one live row's bit-encoded ``dns`` as changed on
    every post, and the no-op post rewrote and re-denoted the row.
    """
    return held == text or decode_label(held) == text


def _declared_archetype(document: Any) -> str:
    """The archetype the document declares for its rows, else the baseline's.

    Every live ``msn_profile`` declares ``system_profile`` in its metadata (provisioning
    writes it there); the baseline is what provisioning copied it from, so a document
    that lost the key is held to the same declaration rather than to none.
    """
    from micyte.core.instance_baseline import BASELINE_DOCUMENTS

    metadata = getattr(document, "document_metadata", None)
    declared = as_text(metadata.get("archetype")) if isinstance(metadata, dict) else ""
    if declared:
        return declared
    return next((as_text(requirement.archetype) for requirement in BASELINE_DOCUMENTS
                 if requirement.name == MSN_PROFILE_DOCUMENT), "")


def _not_an(archetype: Any, name: str, shape: Any) -> str:
    """The refusal for a row ``archetype`` does not cover, in this writer's words."""
    optional = [run.field for run in archetype.runs if run.optional]
    return (f"that would not be a {name}: the row would read "
            f"{', '.join(shape.fields) or 'nothing'}, and a {name} is "
            f"{', '.join(archetype.required_fields)}"
            + (f" (optionally {', '.join(optional)})" if optional else "")
            + " in that order")


def read_client_profile(
    authority_db: Path, *, msn_id: str, tenant_id: str = TENANT_DEFAULT,
) -> ClientProfile | None:
    """One hosted instance's profile, or ``None`` when it holds no such document.

    ``None`` is "this msn is not a provisioned instance", which is a different answer
    from a profile with no row -- and the surface says a different thing about each.
    """
    from micyte.adapters.sql import open_mos_store
    from micyte.core.datum_ops import archetype_shape as _ash
    from micyte.core.datum_ops import field_registry as fr
    from micyte.core.datum_ops.datum_resolve import iter_marker_pairs
    from micyte.core.instance_scope import use_instance

    msn = as_text(msn_id).strip()
    if not msn:
        return None
    document = _profile_document(
        open_mos_store(authority_db, cache=True), msn_id=msn, tenant_id=tenant_id)
    if document is None:
        return None
    parsed = parse_canonical_document_id(as_text(getattr(document, "document_id", "")))
    try:
        namespace = fr.namespace_for_sandbox(parsed.sandbox, msn_id=msn)
    except KeyError:
        # NAMED, not guessed. An unclaimed pair means nothing in the row can be read,
        # and SYSTEM-by-fallback would return cells belonging to other fields.
        return ClientProfile(msn_id=msn, sandbox=parsed.sandbox, namespace="",
                             document_id=as_text(getattr(document, "document_id", "")))
    rows = _rows(document)
    fields: dict[str, str] = {}
    address, label = "", ""
    if rows:
        row = rows[0]
        address, label = as_text(getattr(row, "datum_address", "")), _label(row)
        with use_instance(msn):
            for marker, magnitude in iter_marker_pairs(_ash._row_head(row.raw)):
                name = _ash._field_name_in(as_text(marker), numbering=namespace)
                if name:
                    fields[name] = decode_label(magnitude)
    return ClientProfile(
        msn_id=msn, sandbox=parsed.sandbox, namespace=namespace,
        document_id=as_text(getattr(document, "document_id", "")),
        datum_address=address, label=label, fields=fields)


def save_client_profile(
    authority_db: Path, *, msn_id: str, fields: dict[str, Any] | None = None,
    label: str = "", tenant_id: str = TENANT_DEFAULT,
) -> dict[str, Any]:
    """Set declared fields on a hosted instance's own profile row.

    The same contract the registrar's writer offers, because an operator who has learned
    one of these doors has learned both: **omitted fields keep their value, a field set
    to the empty string is REMOVED**, and a row that gains or loses a pair moves to the
    family its new pair count names -- the address is the arity. A row another row CITES
    is not moved from under it; the caller is told to use the readdress cascade.

    FOUR RULES, each the fix for a defect measured on a copy of the live store on
    2026-10-29 (`evidence/director-profile-door-shape-2026-10-29`):

    * **A posted column this numbering cannot express is dropped when it is empty** and
      refused only when it carries a value. The form posts every declared column, and a
      door that resolved a marker for every posted name refused EVERY save on the two
      instances whose numbering lacks ``website`` (SYSTEM) or ``email`` and ``website``
      (FARM) -- an unchanged re-post included.
    * **A changed cell is replaced IN PLACE; a new one lands where the declared
      archetype's run order puts it.** ``covers`` is ordered, so removing a changed pair
      and appending it turned a Name edit into ``msn_id,dns,lcl_id,title`` (covered by
      nothing) and a Domain edit into ``msn_id,title,lcl_id,dns`` (``legal_entity_profile``,
      not the ``system_profile`` the document declares) on 6 of 6 registrar-numbered rows.
      The rule `contact_write_runtime.set_contact_stage` states: the pair in the
      ARCHETYPE's order.
    * **The row is judged against the archetype the document declares before it is
      written** and refused by that name when the archetype does not cover it. The
      replace door takes no ``expects_archetype``, so an uncovered row was written
      silently and the pane read it back as if nothing were wrong. Asked the way
      `set_contact_stage` asks: the library's registry, the archetype by name,
      `Archetype.covers` on the row's shape -- under ``use_instance``, as the reader
      folds it. A clear of a REQUIRED cell is therefore refused: ``system_profile``
      requires ``dns``, and a profile without one is not a profile of an instance.
    * **An unchanged post writes nothing**, compared in the STORED encoding
      (:func:`_same_reading`). One live row keeps its ``dns`` bit-encoded; compared
      against the plain spelling it read as changed on every post.

    An empty document gets its FIRST row here, seeded with the instance's own msn from
    the document it lives in. A missing document is refused: provisioning creates the
    baseline, and a writer that invents one would produce a document that looks canonical
    on an msn nobody established.
    """
    from micyte.adapters.sql import open_mos_store
    from micyte.agro.doc_lib import _finalize, _row
    from micyte.core import archetypes as arc
    from micyte.core.datum_ops import archetype_shape as _ash
    from micyte.core.datum_ops import field_registry as fr
    from micyte.core.datum_ops.labels import encode_label_bits
    from micyte.core.datum_ops.row_address import next_row_address
    from micyte.core.instance_scope import use_instance
    from micyte.core.mss.invariants import arity_convention_holds

    msn = as_text(msn_id).strip()
    if not msn:
        return _err("an instance msn is required")
    requested = {str(k): v for k, v in (fields or {}).items()}
    unknown = sorted(set(requested) - set(EDITABLE_FIELDS))
    if unknown:
        return _err(f"msn_profile has no editable field {', '.join(unknown)}")
    if not requested and not label:
        return _err("no fields to save")

    store = open_mos_store(authority_db)
    document = _profile_document(store, msn_id=msn, tenant_id=tenant_id)
    if document is None:
        return _err(f"{msn} holds no {MSN_PROFILE_DOCUMENT}; it is not a provisioned instance")
    parsed = parse_canonical_document_id(as_text(getattr(document, "document_id", "")))
    try:
        namespace = fr.namespace_for_sandbox(parsed.sandbox, msn_id=msn)
    except KeyError:
        return _err(
            f"no field-registry namespace is claimed for ({msn}, {parsed.sandbox}); "
            "every marker in this row would be resolved under the wrong anchor")

    # Resolve EVERY marker before writing any of them: a half-applied save would leave a
    # row whose arity moved for some fields and not others, and the address is the arity.
    # A field this numbering does not define is refused only when it carries a VALUE. An
    # empty one asks for the field to be absent, and a row that cannot hold it already
    # is -- so it is dropped, and the refusal stays for the value the row cannot express.
    markers: dict[str, str] = {}
    for name, raw_value in list(requested.items()):
        try:
            markers[name] = fr.marker_in(namespace, name)
        except Exception:
            if as_text(raw_value).strip():
                return _err(f"{namespace} does not define {name}; refusing to guess an address")
            del requested[name]

    rows = _rows(document)
    row = rows[0] if rows else None
    address = as_text(getattr(row, "datum_address", "")) if row is not None else ""
    head = _head(row) if row is not None else []
    pairs: list[tuple[str, str]] = [
        (str(head[i]), "" if head[i + 1] is None else str(head[i + 1]))
        for i in range(1, len(head) - 1, 2)
    ]
    if row is None:
        # The first row of an empty profile. Seeded with the msn from the DOCUMENT it
        # lives in -- never from the request -- so a new profile cannot be minted
        # pointing at someone else's instance.
        try:
            pairs = [(fr.marker_in(namespace, "msn_id"), msn)]
        except Exception:
            return _err(f"{namespace} does not define msn_id; cannot seed a profile row")

    # Which cells change, judged against each cell AS STORED. ``(name, marker, text)``
    # with an empty text meaning "remove".
    edits: list[tuple[str, str, str]] = []
    for name, raw_value in requested.items():
        marker = markers[name]
        text = as_text(raw_value).strip()
        held = [v for m, v in pairs if m == marker]
        if not text and not held:
            continue
        if text and len(held) == 1 and _same_reading(held[0], text):
            continue
        edits.append((name, marker, text))

    tail_label = as_text(label).strip() or _label(row) if row is not None else as_text(label).strip()
    if not edits and (row is None or tail_label == _label(row)):
        return {"ok": True, "datum_address": address, "changed": [], "note": "no change"}

    # THE ARCHETYPE THE DOCUMENT DECLARES decides two things below: where a NEW pair goes,
    # and whether the row may be written at all. Read only once something is to be
    # written, so a no-op post costs no library read.
    declared = _declared_archetype(document)
    library = store.read_documents_by_sandbox(tenant_id=tenant_id, sandbox=arc.ARCHETYPE_SANDBOX)
    archetype = arc.registry_for(library).get(declared)
    if archetype is None:
        return _err(f"the archetype library declares no archetype named {declared!r}; "
                    f"refusing to write a {MSN_PROFILE_DOCUMENT} row nothing can judge")
    order: dict[str, int] = {}
    for position, field_name in enumerate(archetype.declared_fields):
        order.setdefault(field_name, position)
    with use_instance(msn):
        # The reader's own fold: a marker's field is a fact about the pair's numbering
        # under THIS instance's claim, and the memo behind `_field_name` is keyed on it.
        ranked = {
            marker: order.get(_ash._field_name_in(marker, numbering=namespace), len(order))
            for marker in {m for m, _v in pairs} | {m for _n, m, _t in edits}
        }

    changed: list[str] = []
    for name, marker, text in edits:
        if text and name in LABEL_ENCODED_FIELDS:
            try:
                text = encode_label_bits(text)
            except ValueError as exc:
                return _err(str(exc))
        held_at = [i for i, (m, _v) in enumerate(pairs) if m == marker]
        if held_at:
            # IN PLACE. A profile field has one cell; a duplicate an earlier writer left is
            # folded into it rather than carried.
            first, *rest = held_at
            for index in reversed(rest):
                del pairs[index]
            if text:
                pairs[first] = (marker, text)
            else:
                del pairs[first]
        elif text:
            # A field the row did not hold lands where the archetype's run order puts it:
            # before the first pair of a LATER field, else last. Request order is not an
            # order -- the form posts its columns, a caller posts a dict.
            at = next((i for i, (m, _v) in enumerate(pairs) if ranked[m] > ranked[marker]),
                      len(pairs))
            pairs.insert(at, (marker, text))
        changed.append(name)

    new_head: list[Any] = []
    for marker, value in pairs:
        new_head += [marker, value]
    # THE ADDRESS IS THE ARITY. A row whose pair count changed moves to the family its
    # new count names, one past that family's highest; a row something CITES is not
    # moved from under it.
    landing = address
    if not address or (arity_convention_holds(rows)
                       and address.split("-")[1] != str(len(pairs))):
        citing = [as_text(getattr(r, "datum_address", "")) for r in rows
                  if r is not row and address
                  and address in {str(c) for c in _head(r)[1:]}]
        if citing:
            return _err(f"{address} changes shape ({len(pairs)} pairs) and is cited by "
                        f"{', '.join(citing[:3])}; re-denote it with the readdress cascade")
        landing = next_row_address(
            (as_text(getattr(r, "datum_address", "")) for r in rows),
            head=[address or landing, *new_head])

    replacement = _row(landing, [[landing, *new_head], [tail_label]])
    # THE DOOR'S OWN JUDGEMENT, asked here because the replace door does not ask it: the
    # row the writer is about to hand over, folded as the reader will fold it, against
    # the archetype the document declares. A parent-bound run (none in `system_profile`)
    # judges a field by the radix the anchor backs it with, so the anchor is read for
    # such an archetype only -- the engine's `_archetype_cover` draws the same line.
    radices = None
    if archetype.has_parent_runs:
        from micyte.core.datum_ops.viewscope_edit import backing_radices

        anchor = next((doc for doc in store.read_documents_by_sandbox(
            tenant_id=tenant_id, sandbox=parsed.sandbox, msn_id=msn)
            if getattr(doc, "is_anchor", False)), None)
        radices = backing_radices(anchor) if anchor is not None else {}
    with use_instance(msn):
        shape = _ash.row_shape_in(replacement.raw, numbering=namespace, radices=radices)
    if not archetype.covers(shape):
        return _err(_not_an(archetype, declared, shape))

    if row is None:
        rows = [*rows, replacement]
    else:
        rows[0] = replacement
    updated, _ = _finalize(
        dataclasses.replace(document, rows=tuple(rows)), MSN_PROFILE_DOCUMENT)
    # The store door keeps the `documents` index row inside this write's own transaction
    # (since 42143eac, 2026-08-07): the re-keyed name under the row id it had, stamped with
    # the write's clock, the persisted projection edited in place. A second index write
    # followed here until 2026-10-29, copied from the registrar's writer: it gave the row a
    # new id -- the end of the catalog order -- and a later stamp, so every read after a
    # save rebuilt the whole projection (4.9 s on the live-size store).
    store.replace_single_document_efficient(
        tenant_id=tenant_id,
        prior_document_id=as_text(getattr(document, "document_id", "")) or None,
        updated_document=updated)
    out: dict[str, Any] = {"ok": True, "datum_address": landing, "label": tail_label,
                           "changed": changed, "msn_id": msn, "archetype": declared}
    if address and landing != address:
        out["moved_from"] = address
    if row is None:
        out["created"] = True
    return out


__all__ = [
    "EDITABLE_FIELDS",
    "LABEL_ENCODED_FIELDS",
    "TENANT_DEFAULT",
    "ClientProfile",
    "read_client_profile",
    "save_client_profile",
]
