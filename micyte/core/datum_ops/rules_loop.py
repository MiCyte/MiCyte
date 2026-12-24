"""The MOS-rule check loop, run after every manipulation op and before finalize.

Four checks, separated into HARD (abort the plan) vs advisory (record, continue):

* **Row shape** — every row must be ``well_formed`` per
  :func:`datum_rules.classify_row` (HARD); soft issues like
  ``value_group_pair_mismatch`` are advisory.
* **SAMRAS magnitudes** — every ``0-0-5``-rooted magnitude must decode as a
  canonical bitstream (HARD). (Whether it matches the *current* node set is only
  asserted at finalize, after :class:`RecompileMagnitude`, since intermediate
  steps legitimately carry a stale-but-valid magnitude.)
* **Reference existence** — every cross-document edge must resolve to a defined
  node, or the ``"0"`` no-reference sentinel (HARD) — the integrity the intra-doc
  engine cannot see.
* **Definition markers** — a definition row's node id and title markers must be the
  ones its sheet's numbering names (HARD), or the check says in an advisory that the
  numbering could not be named.

Row-family contiguity is recorded as advisory (the store persists regardless; only
the intra-doc reorder engine requires it).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from micyte.core.datum_rules import classify_row
from micyte.core.structures.samras.codec import decode_canonical_bitstream
from micyte.core.structures.samras.validation import InvalidSamrasStructure

from .node_ops import definition_markers
from .ops import Workbook
from .refs import _head, _is_definition_head, build_reference_index, markers_for_workbook
from .samras_deps import SAMRAS_ROOT_REF


@dataclass
class StepReport:
    hard: list[str] = field(default_factory=list)
    advisory: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.hard


def _magnitude_rows(doc):
    for row in doc.rows:
        raw = row.raw
        if isinstance(raw, list) and raw and isinstance(raw[0], list) and len(raw[0]) >= 3:
            if str(raw[0][1]) == SAMRAS_ROOT_REF:
                yield row


def check_step(workbook: Workbook) -> StepReport:
    report = StepReport()

    # 1. row shape
    for name in workbook.names():
        for row in workbook.sheet(name).rows:
            shape = classify_row(row.datum_address, row.raw)
            if not shape.well_formed:
                report.hard.append(f"{name}:{row.datum_address} malformed ({list(shape.issues)})")
            elif shape.issues:
                report.advisory.append(f"{name}:{row.datum_address} {list(shape.issues)}")

    # 2. SAMRAS magnitudes decode canonically
    for name in workbook.names():
        for row in _magnitude_rows(workbook.sheet(name)):
            bits = str(row.raw[0][2])
            try:
                decode_canonical_bitstream(bits)
            except InvalidSamrasStructure as exc:
                report.hard.append(f"{name}:{row.datum_address} SAMRAS not canonical: {exc}")

    # 3. cross-document reference existence
    #
    # Resolves against this sandbox's own definitions PLUS workbook.external_nodes
    # — the nodes it is declared to reference in another sandbox. Cross-sandbox
    # references are part of the model (a farm's product rows are keyed to taxon
    # nodes owned by the `taxonomy` sandbox), so checking a lone sandbox's
    # definitions reports them all as dangling and aborts the plan.
    # THE MARKERS ARE THIS NAMESPACE'S, resolved once and reported when they are not.
    # Until 2026-09-01 this used the UNION of three namespaces' node-ref markers for every
    # document, and `rf.3-1-1` is `txa_id` in `farm`/`taxonomy` but `coordinate` in
    # `registrar`/`archetype` and `utc` in `system`. Measured across the live store: 162,249
    # dangling references reported out of 163,643 edges — 99.1% false, 162,102 of them
    # coordinates and timestamps. On a HARD check that `datum_workbook_apply` turns into a
    # refusal, that was a live write blocker for every registrar and agnet workbook.
    markers, blind = markers_for_workbook(workbook)
    if blind:
        # ADVISORY, not silent. A fallback run still checks references — it just also
        # flags literals, so its hard failures cannot be trusted without knowing that.
        report.advisory.append(
            f"reference check ran on the UNION of namespace markers ({blind}); "
            "literals typed as coordinates or timestamps may be reported as dangling"
        )
    index = build_reference_index(workbook, markers)
    defined = index.defined_nodes() | set(workbook.external_nodes)
    for edge in index.edges:
        target = edge.target_node_addr
        if target == "0":
            continue
        if target not in defined:
            report.hard.append(
                f"{edge.src_sheet}:{edge.src_row} dangling ref → {target} (marker {edge.marker})"
            )

    # 4. a definition row's markers are its sheet's numbering's
    #
    # A row is recognised as a definition by the UNION of three numberings' node id markers
    # (refs._is_definition_head), and in REGISTRAR and ARCHETYPE numbering FARM's node id and
    # title markers are the coordinate and the msn id; GLYPH names neither. So until 2026-11-03 a
    # row in FARM's markers planned clean in those sheets: the row the workbook mint wrote into
    # every sheet before side-2026-11-03-0076, and nothing here would have said so
    # (side-2026-11-03-0147). The numbering is the one the sheet's own canonical id names, as for
    # every title writer. On a read-only snapshot of the live store the same day, none of 13,198
    # definition rows in 69 documents breaks the rule. A sheet whose numbering nothing names is
    # not judged, and that is said, once per reason, rather than passed in silence.
    unchecked: dict[str, list[str]] = {}
    for name in workbook.names():
        doc = workbook.sheet(name)
        sheet_markers = None
        for row in doc.rows:
            head = _head(row.raw)
            if head is None or not _is_definition_head(head):
                continue
            if sheet_markers is None:
                try:
                    sheet_markers = definition_markers(doc)
                except ValueError as exc:
                    unchecked.setdefault(str(exc), []).append(name)
                    break
            finding = sheet_markers.otherwise(head)
            if finding:
                report.hard.append(f"{name}:{row.datum_address} {finding}")
    for reason, names in unchecked.items():
        report.advisory.append(
            f"definition_marker_otherwise not checked in {', '.join(names)}, whose numbering is not "
            f"named: {reason}")

    return report
