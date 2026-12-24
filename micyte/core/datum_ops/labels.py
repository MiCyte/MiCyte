"""Title-label codec for node-definition rows (512-bit ASCII babelette).

Lifted verbatim from ``ingest_agro_erp_product_profiles`` /
``promote_lcl_taxonomy`` so the manipulation library and the scripts share one
implementation: a node's human title is stored as the magnitude of an
``rf.3-1-2`` pair — ASCII, per-char 8-bit, right-zero-padded to 512 bits — with
the plaintext echoed in the row tail.
"""

from __future__ import annotations

from typing import Any

from . import field_registry as _fr

TITLE_BITS = 512  # niu-baciloid-256-64: 64 chars x 8-bit ASCII

# The reference-design markers used by agro_erp definition rows. Single-sourced from the
# field registry (the FARM/agro namespace) so the numbering lives in exactly one place.
RF_NODE_ID = _fr.marker_in(_fr.FARM, "txa_id")  # rf.3-1-1 — SAMRAS-babelette-txa_id
RF_LCL_ID = _fr.marker_in(_fr.FARM, "lcl_id")   # rf.3-1-5 — SAMRAS-babelette-lcl_id
RF_TITLE = _fr.marker_in(_fr.FARM, "title")     # rf.3-1-2 — title-babelette (512-bit ASCII)


def encode_label_bits(label: str, *, bits: int = TITLE_BITS) -> str:
    """ASCII → per-char 8-bit, right-zero-padded to ``bits`` (raises if too long)."""
    body = label.encode("ascii")
    raw = format(int.from_bytes(body, "big"), f"0{8 * len(body)}b") if body else ""
    if len(raw) > bits:
        raise ValueError(f"label {label!r} exceeds {bits} bits ({bits // 8} chars)")
    return raw.ljust(bits, "0")


def label_for_encoding(label: str) -> str:
    """≤64-char ASCII-safe label; drops a doubled flattened tail when over-length."""
    if len(label.encode("ascii", errors="strict")) <= TITLE_BITS // 8:
        return label
    head = label.rsplit("-", 1)[0]
    return head if len(head) <= TITLE_BITS // 8 else head[: TITLE_BITS // 8]


def retitled_raw(raw: Any, head: list[Any], title: str) -> list[Any]:
    """``raw`` retitled: under ``head``, whose title cells the caller has rewritten, with the tail's
    first element (the plain-text echo of the title) set to ``title``, and everything else kept.

    WHAT A RETITLE KEEPS (2026-11-03, side-2026-11-03-0079): the rest of the tail (``tail[1:]``)
    and every element after the tail (a record sidecar, ``raw[2:]``), as
    ``datum_resolve.rewrite_title`` keeps them. A row with no list tail is given ``[title]``. The
    workbook op ``RenameNode`` replaced the whole tail with ``[title]`` and dropped the sidecar,
    where the local-domain verbs' ``_retitled`` kept both; the two now write through this one rule. No
    definition row of a read-only snapshot of the live store the same day carried either (0 of
    13,198), so no live row comes out otherwise.
    """
    tail = raw[1] if len(raw) > 1 and isinstance(raw[1], list) else []
    return [list(head), [title, *tail[1:]], *raw[2:]]
