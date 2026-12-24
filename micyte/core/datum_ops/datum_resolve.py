"""Shared datum reference-resolution primitives (consolidation spine, Phase 2).

Single-sources the four things every agro_erp viewer/tool needs and that were
previously copy-pasted across the tool modules and ingest scripts:

* :class:`Markers` — the one ``rf.3-1-X`` reference-marker registry (was redeclared
  under inconsistent names: ``_LCL_MARKER`` vs ``_RF_LCL_ID``, ``_HOPS_MARKER`` vs
  ``_HOPS_COORD_MARKER``, ``RF_TITLE`` vs ``_TITLE_MARKER`` …). Re-exports the three
  in :mod:`.labels` so there is exactly one definition of each token.
* :func:`iter_marker_pairs` — the canonical ``(marker, magnitude)`` head walk, the
  loop reimplemented in contracts (×2), product_document and the invoice reader.
* :class:`NameIndex` + :func:`cached_index` — node-address → display-name resolution
  built by SHAPE (``refs._is_definition_head``, every prefix — not the hardcoded
  ``4-2-*`` the old ``LclNameIndex`` used, which silently returned nothing for
  invoice/contact definitions). One process-lifetime cache keyed on ``document_id`` (a
  stamped and an unstamped read apart), each entry answered only for the version of the
  document it was built from, so contracts/txa stop rebuilding the 1.6k-entry decode.
* :func:`document_version` / :func:`is_version_of` / :func:`is_stamped` — what a memo over a
  document's rows keeps to answer only the rows it was built from (this cache, the product
  index and the geospatial projection).
* :func:`decode_label` / :func:`encode_label` / :func:`resolve_coordinate` — the
  title codec + HOPS ring decode (was hand-rolled as ``_decode_title_bits`` /
  ``_encode_bits`` / ``_ring_coords``).

Layering: this is ``core`` and must not import ``state_machine`` — the label decode
is implemented here over the same 8-bit ASCII encoding :mod:`.labels` produces
(canonical: stop at the first NUL byte), so no dependency on the ``binary_text`` lens.
"""

from __future__ import annotations

import dataclasses
import threading
import weakref
from collections.abc import Container, Iterable, Mapping
from typing import Any

from micyte.core.document_naming import (
    ANCHOR_DOCUMENT_NAMES,
    LOCAL_DOMAIN_DOCUMENT_NAMES,
)
from micyte.core.instance_scope import use_instance
from micyte.core.structures.hops import decode_hops_coordinate_token
from micyte.core.structures.samras.structure import as_text

from . import field_registry as _fr
from . import labels as _labels
from .refs import _MULTI_SEG_RE, _head, _is_definition_head


class Markers:
    """The agro_erp ``rf.3-1-X`` reference-marker vocabulary, single-sourced.

    Each marker types the *following* magnitude slot in a row head. ``NODE_ID`` /
    ``LCL_ID`` carry node-address references; the rest carry encoded literals
    (title blob, HOPS coordinate/UTC tokens, msn id, nominal value).
    """

    NODE_ID = _labels.RF_NODE_ID      # rf.3-1-1 — txa node-id reference
    TITLE = _labels.RF_TITLE          # rf.3-1-2 — 512-bit ASCII title babelette
    COORDINATE = _fr.marker_in(_fr.FARM, "coordinate")   # rf.3-1-3 — HOPS lon/lat token
    MSN = _fr.marker_in(_fr.FARM, "msn_id")              # rf.3-1-4 — msn-id literal
    LCL_ID = _labels.RF_LCL_ID                        # rf.3-1-5 — lcl node-id reference
    UTC = _fr.marker_in(_fr.FARM, "utc")                 # rf.3-1-6 — HOPS-UTC date token
    NOMINAL = _fr.marker_in(_fr.FARM, "nominal")         # rf.3-1-7 — nominal-256-17 value
    VIEW = _fr.marker_in(_fr.FARM, "view")               # rf.3-1-8 — record-view token: flags a
    #                                   node as an instance-container the local_domain tool
    #                                   can expand into a record table (product/invoice/…).
    LCL_ID_MYC = _fr.marker_in(_fr.REGISTRAR, "lcl_id")  # rf.3-1-13 — registrar (mycelium) lcl
    #                                   node-id reference (that sandbox's rf.3-1-1/3-1-5
    #                                   slots are coordinate/identification, so the agro
    #                                   markers cannot double).

    # Markers whose magnitude is a node-address REFERENCE (not a literal).
    NODE_REF = frozenset({NODE_ID, LCL_ID, LCL_ID_MYC})

    @classmethod
    def is_node_ref(cls, marker: object) -> bool:
        return as_text(marker).lower() in cls.NODE_REF


def iter_marker_slots(head: list[Any]):
    """Yield ``(index, marker, magnitude)`` for each pair in a datum row head, ``index``
    being the MAGNITUDE's position: what a writer that rewrites a cell in place needs.

    A head is ``[self_address, marker, magnitude, marker, magnitude, …]`` — the
    canonical positional ``2N+1`` pair model. Marker is returned stripped; the
    magnitude is returned verbatim (callers decode per the marker's kind).
    """
    for i in range(1, len(head) - 1, 2):
        yield i + 1, as_text(head[i]), head[i + 1]


def iter_marker_pairs(head: list[Any]):
    """Yield ``(marker, magnitude)`` for each pair in a datum row head
    (:func:`iter_marker_slots` without the positions)."""
    for _index, marker, magnitude in iter_marker_slots(head):
        yield marker, magnitude


def marker_buckets(head: list[Any]) -> dict[str, list[Any]]:
    """``{marker: [magnitude, …]}`` for a row head, markers lowercased, order kept.

    Every reader of a record row wants the same thing: the lcl refs in order, the
    nominals in order, the date. That walk — three list comprehensions over
    ``range(1, len(head) - 1, 2)``, or a hand-rolled ``setdefault`` loop — was written
    out separately in the consumption model, the inventory table, the synopsis, the
    contract tool, the record-viewer base and the write runtime. Six spellings of one
    grammar, and the row head is positional, so a seventh is how a reader ends up
    indexing a slot that moved.

    Bucketing by marker (rather than zipping positionally) is also what makes a reader
    survive an added pair: a magnitude the caller did not write occupies its own
    marker's slot and shifts nothing in another's.
    """
    buckets: dict[str, list[Any]] = {}
    for marker, magnitude in iter_marker_pairs(head):
        buckets.setdefault(marker.lower(), []).append(magnitude)
    return buckets


# Canonical title encode (re-export) + decode (inverse, NUL-terminated).
encode_label = _labels.encode_label_bits


def decode_label(bits: object) -> str:
    """Decode a fixed-width ASCII title/nominal babelette to text.

    Only a genuine binary babelette — char-set ⊆ {0,1} and length a non-zero multiple
    of 8 — is decoded; any other value (a plain label, or a short all-binary literal
    like ``"1011"``) is returned as-is, so callers may pass either an encoded blob or an
    already-plain label safely. Decoding stops at the first NUL byte and DROPS
    non-printable control bytes (restoring the safety of the ``binary_text`` lens it replaced,
    which never leaked raw control chars into rendered strings).
    """
    text = as_text(bits)
    if not text or len(text) % 8 or text.strip("01"):
        return text
    # The bytes in one conversion, cut at the first NUL, printable ASCII kept — never leak
    # control chars.
    body = int(text, 2).to_bytes(len(text) // 8, "big").split(b"\0", 1)[0]
    return body.translate(None, _NOT_PRINTABLE_ASCII).decode("ascii")


_NOT_PRINTABLE_ASCII = bytes(b for b in range(256) if not 32 <= b <= 126)


def resolve_coordinate(head: list[Any], *, sandbox: str = "") -> list[tuple[float, float]]:
    """Decode a family-4 ring head's HOPS coordinate tokens → ``(lon, lat)`` coords.

    ``sandbox`` resolves the marker by LOGICAL FIELD through the decoder ring. Without it
    this matched ``Markers.COORDINATE`` — ``rf.3-1-3``, the FARM numbering — and so decoded
    the two farm profiles and NONE of the 469 registrar boundaries, whose coordinate is
    ``rf.3-1-1``. Measured: 565 ring rows, 556 of them invisible.

    The default keeps the farm marker so no existing caller changes behaviour, and every
    caller that knows its sandbox should pass it. That is the same blindness
    ``hops_geospatial_filament`` has, and the two have to be fixed together: widening the
    scan while this stayed narrow would offer four tools against geometry they cannot read.
    """
    markers = {Markers.COORDINATE}
    if sandbox:
        try:
            markers.add(_fr.marker(sandbox, "coordinate"))
        except KeyError:
            pass
    coords: list[tuple[float, float]] = []
    for i in range(len(head) - 1):
        if as_text(head[i]) in markers:
            decoded = decode_hops_coordinate_token(as_text(head[i + 1]))
            if decoded:
                coords.append((decoded["longitude"]["value"], decoded["latitude"]["value"]))
    return coords


def title_marker(sandbox: str, *, msn_id: str) -> str:
    """The marker that heads a TITLE cell in the numbering ``(msn_id, sandbox)`` speaks.

    A title is a FIELD, and which ``rf.3-1-N`` names a field is a fact about one anchor's
    numbering, never a constant: ``rf.3-1-2`` is the title in FARM and TAXONOMY numbering only.
    In REGISTRAR and ARCHETYPE it is ``msn_id`` (the title is ``rf.3-1-3``), and in SYSTEM it is
    ``coordinate`` (the title is ``rf.3-1-5``). :data:`Markers.TITLE` is the FARM spelling. The
    answer is read from the decoder ring (:func:`field_registry.marker`), not restated here.

    The numbering is the pair's CLAIM, or the sandbox NAME where the name alone answers
    (:func:`field_registry.name_answers_for`: ``registrar``, ``taxonomy``, ``agnet``, ...). It is
    never the name-keyed fallback for a name that cannot answer, above all ``system``, which names
    every instance's core sandbox and would read an unclaimed one as the host's SYSTEM numbering.
    This answers a WRITE, and a guessed numbering writes the wrong cell with no error: the rule
    :func:`field_registry.claimed_namespace` states for a decision an absent claim should stop.

    Resolved inside the pair's own instance scope and by the SANDBOX token, the way the archetype
    fold names a marker, so a request scoped to another instance cannot lend its claim and a blank
    ``msn_id`` borrows none.

    Raises ``ValueError``: ``title_numbering_unresolved`` when nothing says which numbering the
    pair speaks, ``title_undeclared`` when that numbering declares no ``title``.
    """
    msn, key = as_text(msn_id), as_text(sandbox)
    with use_instance(msn):
        claimed = _fr.claimed_namespace(msn, key) if msn else ""
        if not (claimed or _fr.name_answers_for(key)):
            raise ValueError(
                f"title_numbering_unresolved: no claim says which numbering ({msn!r}, {key!r}) "
                "speaks, and the sandbox name does not answer alone"
            )
        try:
            return _fr.marker(key, "title")
        except KeyError:
            numbering = claimed or _fr.namespace_for_sandbox(key, msn_id=msn)
            raise ValueError(
                f"title_undeclared: the {numbering} numbering declares no title"
            ) from None


def title_slots(raw: Any, *, sandbox: str, msn_id: str) -> tuple[int, ...]:
    """The head slots that hold ``raw``'s TITLE in the numbering ``(msn_id, sandbox)`` speaks.

    Each slot is the magnitude after the marker :func:`title_marker` names, found by the
    marker-only walk (odd head positions, as :func:`iter_marker_pairs`), in head order. A head
    that carries none answers ``()``. Every title writer asks this before it writes: the retitle
    (:func:`rewrite_title`, behind both workbench doors), ``RenameNode`` and ``MintNode``.

    A ROW CAN BE SPELLED IN ANOTHER NUMBERING THAN ITS DOCUMENT'S (2026-11-03,
    side-2026-11-03-0070). A document is numbered by its pair, and a row is spelled in the
    numbering whose markers wrote it. A read-only snapshot of the live store the same day held
    783 rows of three FARM-numbered documents spelled in REGISTRAR's markers: ``sources`` of a
    FARM-claimed client ``system`` (471 of its 474 rows), and agnet's ``member_ag_profiles``
    (181 of 181) and ``member_profiles`` (131 of 139). Their ``rf.3-1-2`` holds an msn id,
    REGISTRAR's ``msn_id``, and every reader of those documents reads it so. FARM reads
    ``rf.3-1-2`` as the title. The retitle answered 200 for all 783 through both workbench
    doors, and wrote the title blob over the msn id. The editor never offered it, because their
    lens is not ``binary_text``, but the route takes the request from any client.

    So a row is refused ``title_spelled_otherwise`` when its spelling shows through:

    * a title cell holds an ADDRESS (a dash-separated digit run: an msn id, a node, a HOPS
      token) that is not the row's own statement of its title, ``tail[0]``. A title that is an
      address and says so is still a title (the registrar's ``network_sources``: 2,320 rows); or
    * the row DEFINES a node (:func:`refs._is_definition_head`) with its title under another
      marker than this numbering's, and carries no title cell of this numbering at all: renaming
      it would leave the head's title as it was under a new tail. No live definition row did,
      the same day.

    The refusal names the row, the numbering, its pair and the markers, and never a cell's value.
    Which numbering a document's rows are spelled in, when it is not its pair's, is not decided
    here: this refuses the write rather than guess.

    Raises ``ValueError``: ``title_numbering_unresolved`` or ``title_undeclared`` from
    :func:`title_marker`, then ``title_spelled_otherwise``.
    """
    return _title_slots(raw, title_marker(sandbox, msn_id=msn_id), sandbox=sandbox, msn_id=msn_id)


def _title_slots(raw: Any, marker: str, *, sandbox: str, msn_id: str) -> tuple[int, ...]:
    """:func:`title_slots` under ``marker``, which :func:`title_marker` has resolved for the pair."""
    if not (isinstance(raw, (list, tuple)) and raw and isinstance(raw[0], (list, tuple))):
        return ()
    head = list(raw[0])
    slots = tuple(index for index, held, _ in iter_marker_slots(head) if held == marker)
    tail = raw[1] if len(raw) > 1 else None
    echo = as_text(tail[0]) if isinstance(tail, (list, tuple)) and tail and isinstance(tail[0], str) else None
    for slot in slots:
        value = as_text(head[slot])
        # "-" first: a title blob is all digits, and the regex walks back through every one of
        # them before it fails.
        if "-" in value and _MULTI_SEG_RE.fullmatch(value) and value != echo:
            raise _spelled_otherwise(head, marker, sandbox=sandbox, msn_id=msn_id)
    if not slots and len(head) >= 5 and _is_definition_head(head) and as_text(head[3]) != marker:
        raise _spelled_otherwise(head, marker, sandbox=sandbox, msn_id=msn_id, found=as_text(head[3]))
    return slots


def _spelled_otherwise(
    head: list[Any], marker: str, *, sandbox: str, msn_id: str, found: str = ""
) -> ValueError:
    """The ``title_spelled_otherwise`` refusal for the row ``head`` heads: an address in a title
    cell or, with ``found``, a definition whose title is after ``found``. It names the row, the
    numbering and its pair, and what every other numbering reads the markers as. It never names a
    cell's value."""
    msn, key = as_text(msn_id), as_text(sandbox)
    with use_instance(msn):
        numbering = (_fr.claimed_namespace(msn, key) if msn else "") or _fr.namespace_for_sandbox(
            key, msn_id=msn)
    reads = {ns: _fr.field_at_in(ns, found or marker) for ns in sorted(_fr.FIELD_ADDRESS)}
    row = as_text(head[0]) if head else ""
    pair = f"The {numbering} numbering of ({msn!r}, {key!r})"
    if not found:
        elsewhere: dict[str, list[str]] = {}
        for ns, field in reads.items():
            if ns != numbering and field and field != "title":
                elsewhere.setdefault(field, []).append(ns)
        readings = "; ".join(f"{field} in {', '.join(names)}" for field, names in sorted(elsewhere.items()))
        return ValueError(
            f"title_spelled_otherwise: row {row!r} holds an address in a title cell. {pair} reads "
            f"the title after {marker}, which other numberings read as {readings or 'nothing else'}. "
            "The row is spelled in another numbering, and a title written there would overwrite "
            "an address")
    titled = [ns for ns, field in reads.items() if ns != numbering and field == "title"]
    return ValueError(
        f"title_spelled_otherwise: row {row!r} defines its node with its title after {found}, the "
        f"title in {', '.join(titled) or 'no numbering'}. {pair} reads {found} as "
        f"{reads.get(numbering) or 'no field'}, and the title after {marker}, which the row does not "
        "carry. The row is spelled in another numbering, and a title written by this one would not "
        "be the row's own")


def rewrite_title(raw: Any, label: str, *, sandbox: str, msn_id: str) -> list[Any]:
    """Re-encode a datum row's title from plain ASCII, in lock-step, in the row's OWN numbering.

    A binary-title row is ``[head, [echo_label, …], …]`` where the head magnitude after the
    TITLE marker is the canonical 512-bit blob and the tail's first element echoes the plain
    text. Which marker that is depends on the numbering the row's document speaks, named by its
    ``(msn_id, sandbox)`` and resolved by :func:`title_marker`: ``rf.3-1-2`` in FARM and
    TAXONOMY, ``rf.3-1-3`` in REGISTRAR and ARCHETYPE, ``rf.3-1-5`` in SYSTEM. Return a NEW raw
    row with that blob re-encoded from ``label`` (via :func:`encode_label`) and the tail echo
    synced, **preserving** every other head slot, the rest of the tail (``tail[1:]``), and any
    trailing raw elements (a record sidecar). The marker is found by the canonical marker-only
    walk (odd head positions, as :func:`iter_marker_pairs`), so a TITLE token that happens to sit
    in a magnitude (data) slot is never mistaken for the marker.

    Single sources the retitle discipline previously copy-pasted in
    ``portal_datum_workbench_mutation_runtime._update_primary_value`` and
    the agro-ERP farm-profile editor's ``build``.

    THE NUMBERING IS REQUIRED (2026-11-03, side-2026-11-03-0049). This looked for ``rf.3-1-2``
    in every numbering. A retitle of ``registrar/address_nodes`` 4-2-1 therefore answered 200
    with its ``msn_id`` cell overwritten by the title blob, its real title untouched and its tail
    synced, and the editor's quick save sends that same request because the row carries the
    ``binary_text`` lens. A read-only snapshot of the live store the same day held
    49,166 REGISTRAR rows and 7 ARCHETYPE rows that end in a title blob (so the editor offers the
    quick retitle) and whose ``msn_id`` cell it would have written; none had been written yet.

    THE ROW'S SPELLING IS ASKED TOO (2026-11-03, side-2026-11-03-0070). A row can be spelled in
    another numbering than its document's. 783 live rows of three FARM-numbered documents are
    spelled in REGISTRAR's markers, and FARM's title marker heads their ``msn_id``. This answered
    200 on every one through both workbench doors and wrote the title blob over the msn id.
    The title cell now comes from :func:`title_slots`, which refuses such a row.

    Raises ``ValueError`` when ``raw`` is not a canonical binary-title row (a list head and a
    *list* tail: ``primary_value_unsupported_shape`` / ``not_a_title_row``), when the row's
    numbering is unknown or declares no title (``title_numbering_unresolved`` /
    ``title_undeclared``), when the head carries no marker for that numbering's title
    (``title_slot_missing``), when the row is spelled in another numbering
    (``title_spelled_otherwise``, :func:`title_slots`), or when ``label`` does not encode
    (``title_invalid``: >64 chars or non-ASCII). It never converts a record-shape (dict) tail or
    drops sidecar data.
    """
    if not (isinstance(raw, (list, tuple)) and raw and isinstance(raw[0], (list, tuple))):
        raise ValueError("primary_value_unsupported_shape")
    tail = raw[1] if len(raw) > 1 else None
    if not isinstance(tail, (list, tuple)):
        # Record-shape (dict) or tail-less row: not a plain binary-title row —
        # refuse rather than clobber its named magnitudes.
        raise ValueError("not_a_title_row")
    marker = title_marker(sandbox, msn_id=msn_id)
    head = list(raw[0])
    if not any(held == marker for _, held, _ in iter_marker_slots(head)):
        raise ValueError("title_slot_missing")
    # The FIRST title cell, and a refusal for a row spelled in another numbering (title_slots).
    title_index = _title_slots(raw, marker, sandbox=sandbox, msn_id=msn_id)[0]
    try:
        head[title_index] = encode_label(label)
    except (ValueError, UnicodeEncodeError) as exc:
        # encode_label raises ValueError (>64 chars) / UnicodeEncodeError (non-ASCII).
        raise ValueError(f"title_invalid: {exc}") from exc
    new_tail = [label, *list(tail)[1:]]
    return [head, new_tail, *list(raw)[2:]]


class NameIndex:
    """node_address → display name, built from a document's *definition* rows.

    A definition row's head is ``[addr, <node-ref marker>, <node_addr>, rf.3-1-2,
    <title blob>]`` (every prefix family, recognized by shape — txa ``4-2-*``, lcl
    ``4-2-*``, farm_profile ``7-*`` features, …). The index prefers the plain row
    tail label, falling back to the decoded title blob.
    """

    def __init__(self, document: Any | None):
        self._by_node: dict[str, str] = {}
        if document is None:
            return
        for row in getattr(document, "rows", ()) or ():
            head = _head(getattr(row, "raw", None))
            if head is None or not _is_definition_head(head):
                continue
            node = as_text(head[2])
            if not node:
                continue
            raw = row.raw
            label = ""
            if isinstance(raw, list) and len(raw) > 1 and isinstance(raw[1], list) and raw[1]:
                label = as_text(raw[1][0])
            if not label and len(head) >= 5:
                label = decode_label(head[4])
            self._by_node.setdefault(node, label)

    def resolve(self, node_addr: object) -> str:
        return self._by_node.get(as_text(node_addr), "")

    def __len__(self) -> int:
        return len(self._by_node)


#: What :func:`document_version` answers for no document: the version of nothing, of which only
#: ``None`` is.
_NO_DOCUMENT = object()


def is_stamped(document: Any) -> bool:
    """Whether ``document`` carries the version hash the store stamped on it
    (:func:`document_version`).

    A memo over documents keys on this beside the id, so that a document read through the
    per-sandbox door (stamped) and the same document read from the whole catalog (not stamped)
    keep an entry each. One page can consult both, and with one entry per id the two reads
    replaced each other at every switch: on the synthetic store, planting_map asked with and
    without its sandbox in turn rebuilt 4 name indexes and 4 projections a round (6.0 -> 12.7
    ms), and the almanac asked with no sandbox rebuilt an index twice in every request.
    """
    version_hash = getattr(document, "version_hash", "")
    return version_hash.__class__ is str and version_hash != ""


def document_version(document: Any) -> Any:
    """What a memo over ``document``'s rows keeps beside what it built from them, so that it
    answers a later caller only for those rows (:func:`is_version_of`).

    A document id does not name its rows. ``replace_authoritative_document`` keeps a document's
    id while its rows change, and until 2026-11-20 it was the door the datum workbench's DOV save
    and retitle took (``update_row_raw`` / ``update_primary_value``; they now write through
    ``replace_document_content``, which moves the id with the rows). The same-id doors remain
    for a caller that names the id, so the rule stands. Three memos keyed on the id alone went on
    answering the rows from before such a write until an eviction or a restart: measured through
    the real host on a synthetic store, 7 of the 10 pages that consult :func:`cached_index` and 5
    of the 6 that project a farm (side-2026-11-03-0011, 0024).

    * The **version hash** the store stamped on the document, when it carries one
      (:func:`is_stamped`). The store's per-sandbox door (``read_documents_by_sandbox``) stamps
      every document it reads with the hash it recorded for those rows
      (``AuthoritativeDatumDocument.version_hash``), so the id and the hash together name the
      rows: any object carrying both is answered, whichever process wrote them.
    * Otherwise a **weak reference to the object**: a document read from the whole catalog, an
      edited copy (``dataclasses.replace`` drops the hash, which is no ``__init__`` argument) or
      a hand-built one. Only that object is answered. A document is frozen, and the store's
      readers hand out a new object for a document they read after a write to it, made by this
      process or another (pinned by
      ``test_the_document_memos_answer_the_rows_a_same_id_replace_wrote``). ``id()`` alone
      would not do: CPython places a new object at the address of one just collected (measured
      200 of 200 for a document), while a weak reference to the collected one answers ``None``,
      never the newcomer.
    * :data:`_NO_DOCUMENT` for no document (a memo over an optional one).
    * ``None`` when the object takes no weak reference: such a document is not remembered.
    """
    if document is None:
        return _NO_DOCUMENT
    if is_stamped(document):
        return document.version_hash
    try:
        return weakref.ref(document)
    except TypeError:
        return None


def is_version_of(version: Any, document: Any) -> bool:
    """Whether ``document`` is of ``version`` (a :func:`document_version`): it carries that
    stamped hash, or it is that very object, or both are no document."""
    if version.__class__ is str:
        return version == getattr(document, "version_hash", None)
    if version is _NO_DOCUMENT:
        return document is None
    if version is None or document is None:
        return False
    return version() is document


#: The memo of :func:`cached_index`, for the process's lifetime: ``(document_id, stamped) ->
#: (version, NameIndex)``, ``stamped`` being :func:`is_stamped`. An entry answers only a
#: document of the version it was built from (:func:`document_version`). A document of another
#: version builds its own index and replaces the entry in place, so the memo holds at most one
#: stamped and one unstamped version of an id.
#: Bounded: an id nothing reads again (a document deleted, or re-minted under a new id as most
#: writers do) would otherwise stay for the portal's lifetime. FIFO eviction of the oldest
#: entry (dicts preserve insertion order).
_INDEX_CACHE: dict[tuple[str, bool], tuple[Any, NameIndex]] = {}
_INDEX_CACHE_MAX = 64
#: Held while a miss checks the bound, evicts and inserts; never on a hit. Unlocked, two
#: callers that missed at once chose the same victim and the second removal raised
#: ``KeyError``, an eviction whose iterator saw another caller change the memo raised
#: ``RuntimeError``, and the memo outgrew its bound (side-2026-11-03-0010; the portal serves
#: on 4 threads).
_INDEX_CACHE_LOCK = threading.Lock()


def cached_index(document: Any | None) -> NameIndex:
    """A :class:`NameIndex` for ``document``, memoized on its ``document_id`` (a stamped and an
    unstamped read apart) and answered only for the version of the document it was built from
    (:func:`document_version`)."""
    if document is None:
        return NameIndex(None)
    key = (as_text(getattr(document, "document_id", "")), is_stamped(document))
    entry = _INDEX_CACHE.get(key)
    if entry is not None and is_version_of(entry[0], document):
        return entry[1]
    index = NameIndex(document)
    version = document_version(document)
    if key[0] and version is not None:
        with _INDEX_CACHE_LOCK:
            # A key already held needs no room made: another caller stored it while this one
            # built, or it holds another version of the document, which this one replaces.
            if key not in _INDEX_CACHE and len(_INDEX_CACHE) >= _INDEX_CACHE_MAX:
                _INDEX_CACHE.pop(next(iter(_INDEX_CACHE)))
            _INDEX_CACHE[key] = (version, index)
    return index


def view_token_index(document: Any | None) -> dict[str, str]:
    """node_address → record-view token, from a document's :data:`Markers.VIEW` pairs.

    A node-definition row may carry a trailing ``rf.3-1-8`` pair whose magnitude is an
    ASCII token (``product`` / ``invoice`` / ``contract`` / ``contacts``) declaring that
    the node is an instance-container the ``local_domain`` tool can expand into a record
    table. The token is read off the same definition rows :class:`NameIndex` walks, by the
    canonical marker walk (so it is robust to extra head pairs and prefix family). Returns
    only the nodes that carry a VIEW token (empty dict when none / ``document is None``).
    """
    out: dict[str, str] = {}
    if document is None:
        return out
    for row in getattr(document, "rows", ()) or ():
        head = _head(getattr(row, "raw", None))
        if head is None or not _is_definition_head(head):
            continue
        node = as_text(head[2])
        if not node:
            continue
        for marker, magnitude in iter_marker_pairs(head):
            if marker == Markers.VIEW:
                token = decode_label(magnitude).strip()
                if token:
                    out[node] = token
                break
    return out


#: The node kinds :func:`node_kind_index` reports. ``unmarked`` is a real answer, not a
#: fallback — see that function's note on why it must never be read as ``type``.
NODE_KIND_TYPE = "type"
NODE_KIND_INSTANCE = "instance"
NODE_KIND_UNMARKED = "unmarked"

#: Which marker a node address rides on, and therefore what the node IS. A definition row
#: carries its own address on exactly one of these, and the choice is the distinction.
_KIND_BY_MARKER = {
    Markers.NODE_ID: NODE_KIND_TYPE,        # rf.3-1-1  — structural / definition node
    Markers.LCL_ID: NODE_KIND_INSTANCE,     # rf.3-1-5  — a record's own identity
    Markers.LCL_ID_MYC: NODE_KIND_TYPE,     # rf.3-1-13 — registrar's lcl vocabulary, all types
}


def kind_of_marker(marker: object) -> str:
    """``"type"`` / ``"instance"`` for a marker that carries a node's OWN address, else ``""``.

    The table above, asked one marker at a time. It exists because "which marker means a
    type HERE" is a question a WRITER has to answer too — :func:`~micyte.core.datum_ops.
    local_domain.domain_markers` picks a namespace's node marker by asking it — and a
    second copy of the mapping in the writer is how a written row ends up meaning something
    the reader disagrees with.
    """
    return _KIND_BY_MARKER.get(as_text(marker).lower(), "")


def node_kind_index(document: Any | None) -> dict[str, str]:
    """node_address → ``"type"`` | ``"instance"``, from which marker carries the address.

    The distinction is already in the corpus and has never been read. ``agro_write_runtime``
    mints a subtype container on :data:`Markers.NODE_ID` and the record under it on
    :data:`Markers.LCL_ID`; the registrar's ``lcl`` is a pure vocabulary and rides
    :data:`Markers.LCL_ID_MYC` throughout, so every node in it is a type. Live at the time
    of writing: farm A 65 type / 4 instance, farm B 19 / 3, registrar 65 / 0.

    It is what an editing surface needs in order to offer the right verb — "define a type
    here" against "create a record here" — so the tree has to carry it before anything can
    write from the tree.

    A node whose address rides neither marker is **absent from the map**, and the caller must
    read that as ``unmarked`` rather than as a type. Guessing "type" would let a generic
    create path mint records under a node nothing has established is a container; a node the
    corpus has not classified is one a human still has to look at. `parcel_1..3` in a farm's lcl are
    marked as types while the identically-shaped `field_1` is marked an instance, so the
    marking is known to be imperfect and the reader must not paper over it.

    Mirrors :func:`view_token_index`: same definition rows, same canonical marker walk.

    The other two SAMRAS structures answer honestly rather than emptily, which is worth
    knowing before reading a result:

    * **txa** carries every node on :data:`Markers.NODE_ID`, so a taxonomy reads as types
      throughout (4,084 of them). That is right — a taxon IS a definition — and it stays
      inert because txa carries no VIEW markers, so nothing there can take a record.
    * **msn** (``administrative`` / ``address_nodes``) carries its nodes on a marker that is
      neither, so it comes back EMPTY: a gazetteer address is not a type or a record in this
      sense, and saying nothing is the correct answer for it.
    """
    out: dict[str, str] = {}
    if document is None:
        return out
    for row in getattr(document, "rows", ()) or ():
        head = _head(getattr(row, "raw", None))
        if head is None or not _is_definition_head(head):
            continue
        node = as_text(head[2])
        if not node:
            continue
        for marker, magnitude in iter_marker_pairs(head):
            kind = _KIND_BY_MARKER.get(as_text(marker).lower())
            # The node's OWN address, not a reference it happens to carry to another node:
            # a row may cite other nodes further along its head, and those say nothing about
            # what this node is.
            if kind is not None and as_text(magnitude) == node:
                out[node] = kind
                break
    return out


#: Documents a node-reference scan skips by default. An lcl definition row carries its own node
#: address on a node-ref marker — that is what MAKES it a definition, not a reference to
#: something else — and the anchor holds bitstreams, not addresses.
#:
#: Derived from the reserved NAME SETS, never from one literal each. It was
#: ``{"lcl", "anchor"}``: it therefore did not skip ``anthology`` (every instance's own
#: anchor) and it stopped skipping the local domain the moment that document was renamed —
#: at which point every node's own definition row read as a citation of itself and every
#: delete refused with "1 row(s) cite nodes here".
_NOT_REFERENCES: frozenset[str] = frozenset(
    ANCHOR_DOCUMENT_NAMES | set(LOCAL_DOMAIN_DOCUMENT_NAMES))


def references_to_node(
    documents: Mapping[str, Any], node: str, *, exclude: Container[str] = _NOT_REFERENCES
) -> list[tuple[str, str]]:
    """``(document_name, datum_address)`` for every row that CITES ``node``, sorted.

    A node address in a magnitude slot behind a :data:`Markers.NODE_REF` marker is a reference:
    a contract naming its referent plot, a feature naming the object it draws, a record naming
    the node it is. Anything that would remove or empty a node has to know who is pointing at
    it first — ``agro_write_runtime._contracted_nodes`` is this question asked about one
    document, and this is the same question asked about the whole sandbox.

    Only markers the vocabulary declares node-carrying are followed, so a title babelette that
    happens to read like an address is never mistaken for a citation.
    """
    wanted = as_text(node)
    hits: list[tuple[str, str]] = []
    if not wanted:
        return hits
    for name, document in (documents or {}).items():
        if name in exclude or document is None:
            continue
        for row in getattr(document, "rows", ()) or ():
            head = _head(getattr(row, "raw", None))
            if head is None:
                continue
            if any(Markers.is_node_ref(marker) and as_text(magnitude) == wanted
                   for marker, magnitude in iter_marker_pairs(head)):
                hits.append((as_text(name), as_text(getattr(row, "datum_address", ""))))
    return sorted(hits)


def cited_cells(
    documents: Mapping[str, Any], nodes: Iterable[str], *, markers: Iterable[str],
    exclude: Container[str] = _NOT_REFERENCES, leading: bool = False,
) -> list[tuple[str, str, str]]:
    """``(document name, row address, node)`` for every cell under ``markers`` naming one of ``nodes``.

    :func:`references_to_node` asked of MANY nodes at once and of the markers the caller
    names, where that one asks the union every numbering spells a node reference by. The
    union is right for refusing — it errs toward "something cites this" — and wrong for
    deciding what a cell MEANS: a marker names a field, and the same marker in another
    numbering is another field. So a caller that means to act on a cell says which markers
    are its own.

    With ``leading``, only the FIRST cell of each row is read. A row that leads with a
    marker and a node names the node the row IS: that is a row's shape, whichever numbering
    the cells after it are spelled in (a record's row, `record_spec.RF_RECORD_ID`).
    """
    wanted = {as_text(node) for node in nodes} - {""}
    spelled = {as_text(marker).lower() for marker in markers} - {""}
    hits: set[tuple[str, str, str]] = set()
    if not wanted or not spelled:
        return []
    for name, document in (documents or {}).items():
        if name in exclude or document is None:
            continue
        for row in getattr(document, "rows", ()) or ():
            head = _head(getattr(row, "raw", None))
            if head is None:
                continue
            for marker, magnitude in iter_marker_pairs(head):
                if marker.lower() in spelled and as_text(magnitude) in wanted:
                    hits.add((as_text(name), as_text(getattr(row, "datum_address", "")),
                              as_text(magnitude)))
                if leading:
                    break
    return sorted(hits)


def rekeyed_references(
    documents: Mapping[str, Any], mapping: Mapping[str, str], *, markers: Iterable[str],
    exclude: Container[str] = _NOT_REFERENCES,
) -> dict[str, tuple[list[Any], list[tuple[str, str, str]]]]:
    """The rows of each document as they read once ``mapping`` has re-addressed its cells.

    ``{document name: (every row, [(row address, old, new), ...])}`` for the documents
    holding at least one cell under ``markers`` whose value is a key of ``mapping`` — a
    document nothing moved in is absent, so the caller writes only what changed. Nothing is
    stored here.

    The mapping is applied to every cell AT ONCE: one lookup per cell, on the value the
    cell held before. A re-key shifts a run of siblings together (2 becomes 1 while 3
    becomes 2), so applying it pair by pair would carry a cell through two moves and land
    it on the wrong node.

    WHICH documents may be rewritten is the caller's to decide, and it must not be
    "whichever cite the address": a cell equal to a moved address can be a node of another
    tree. Pass only documents known to be written against the tree that moved.
    """
    moved = {as_text(old): as_text(new) for old, new in (mapping or {}).items()
             if as_text(old) and as_text(old) != as_text(new)}
    spelled = {as_text(marker).lower() for marker in markers} - {""}
    out: dict[str, tuple[list[Any], list[tuple[str, str, str]]]] = {}
    if not moved or not spelled:
        return out
    for name, document in (documents or {}).items():
        if name in exclude or document is None:
            continue
        rows: list[Any] = []
        changes: list[tuple[str, str, str]] = []
        for row in getattr(document, "rows", ()) or ():
            raw = getattr(row, "raw", None)
            head = _head(raw)
            if head is not None:
                rewritten = list(head)
                cited: dict[str, str] = {}
                for index, marker, magnitude in iter_marker_slots(head):
                    if marker.lower() not in spelled:
                        continue
                    held = as_text(magnitude)
                    if held in moved:
                        rewritten[index] = moved[held]
                        cited[held] = moved[held]
                        changes.append((as_text(getattr(row, "datum_address", "")), held, moved[held]))
                if rewritten != list(head):
                    # A tail cell that ECHOES an address the head cited (a photograph row's
                    # tail is its slot) follows it, so head and tail stay in lock-step; any
                    # other tail cell is prose and is left exactly as written.
                    tail = [([cited.get(as_text(cell), cell) for cell in part]
                             if isinstance(part, list) else part) for part in list(raw[1:])]
                    row = dataclasses.replace(row, raw=[rewritten, *tail])
            rows.append(row)
        if changes:
            out[as_text(name)] = (rows, changes)
    return out


__all__ = [
    "NODE_KIND_INSTANCE",
    "NODE_KIND_TYPE",
    "NODE_KIND_UNMARKED",
    "Markers",
    "NameIndex",
    "cached_index",
    "cited_cells",
    "decode_label",
    "document_version",
    "encode_label",
    "is_stamped",
    "is_version_of",
    "iter_marker_pairs",
    "iter_marker_slots",
    "kind_of_marker",
    "marker_buckets",
    "node_kind_index",
    "references_to_node",
    "rekeyed_references",
    "resolve_coordinate",
    "rewrite_title",
    "title_marker",
    "title_slots",
    "view_token_index",
]
