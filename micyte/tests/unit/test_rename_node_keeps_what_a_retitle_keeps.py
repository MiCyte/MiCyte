"""`RenameNode` keeps what every other retitle keeps: the rest of the tail and any sidecar.

A retitle changes a row's title and nothing else. `datum_resolve.rewrite_title` (the workbench's
retitle) and the local-domain verbs' `_retitled` (the domain card's inline rename) both rewrite the tail's
first element, the plain-text echo of the title, and keep the rest of the tail (``tail[1:]``) and
every element after the tail (a record sidecar, ``raw[2:]``). Until 2026-11-03
(side-2026-11-03-0079) the workbook op `RenameNode` replaced the whole tail with ``[new_title]``
and dropped the sidecar. No live definition row carried either that day (0 of 13,198 on a
read-only snapshot), so no live row comes out differently; the FARM and TAXONOMY shapes the store
holds come out byte for byte as before (`test_rename_node_writes_its_rows_own_title`).

`RenameNode` and `_retitled` now write the row through one rule, `labels.retitled_raw`.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from micyte.core.datum_documents import (
    AuthoritativeDatumDocument,
    AuthoritativeDatumDocumentRow,
)
from micyte.core.datum_ops import RenameNode, Workbook, labels
from micyte.core.datum_ops import field_registry as fr
from micyte.core.datum_ops.datum_resolve import encode_label
from micyte.core.document_naming import format_canonical_document_id

HOST = "3-2-3-99-2"
OLD, NEW = "old_name", "new_name"
SIDECAR = {"slug": "old_name", "kind": "a sidecar a reader reads"}


def _renamed(sandbox: str, raw: list) -> list:
    name = "lcl_domain"
    sheet = AuthoritativeDatumDocument(
        document_id=format_canonical_document_id(
            prefix="lv", msn_id=HOST, sandbox=sandbox, name=name, version_hash="0" * 64),
        source_kind="sandbox_source", document_name=f"{name}.json",
        relative_path=f"{sandbox}/{name}.json", canonical_name=name, tool_id=sandbox,
        rows=(AuthoritativeDatumDocumentRow(datum_address=raw[0][0], raw=raw),))
    delta = RenameNode(name, str(raw[0][2]), NEW).apply(Workbook(sandbox=sandbox, sheets={name: sheet}))
    [row] = delta.touched_sheets[name].rows
    return row.raw


class RenameNodeKeepsTheRestOfTheRow(unittest.TestCase):
    #: A FARM row (``agnet``'s name answers for FARM) and a REGISTRAR row (``registrar``'s does).
    HEADS = {
        "agnet": ["4-2-1", labels.RF_NODE_ID, "1-1", labels.RF_TITLE, encode_label(OLD)],
        "registrar": ["4-2-1", fr.marker(fr.REGISTRAR, "lcl_id"), "1-1",
                      fr.marker(fr.REGISTRAR, "title"), encode_label(OLD)],
    }

    def setUp(self) -> None:
        self.enterContext(fr.instance_namespaces_isolated({}))

    def test_the_rest_of_the_tail_and_the_sidecar_are_kept(self) -> None:
        for sandbox, head in self.HEADS.items():
            renamed_head = [*head[:4], encode_label(NEW)]
            cases = {
                "a second tail element": ([head, [OLD, "an echo"]], [renamed_head, [NEW, "an echo"]]),
                "a sidecar": ([head, [OLD], SIDECAR], [renamed_head, [NEW], SIDECAR]),
                "both, and two sidecars": ([head, [OLD, "an echo", 7], SIDECAR, ["more"]],
                                           [renamed_head, [NEW, "an echo", 7], SIDECAR, ["more"]]),
            }
            for case, (raw, expected) in cases.items():
                with self.subTest(sandbox=sandbox, case=case):
                    self.assertEqual(_renamed(sandbox, raw), expected)

    def test_the_shapes_the_store_holds_come_out_as_before(self) -> None:
        # Every live definition row is [head, [title]] or a head alone (2026-11-03 snapshot):
        # the tail becomes [new title], as it always did.
        for sandbox, head in self.HEADS.items():
            renamed_head = [*head[:4], encode_label(NEW)]
            for case, raw in {"a one-element tail": [head, [OLD]], "no tail": [head],
                              "an empty tail": [head, []]}.items():
                with self.subTest(sandbox=sandbox, case=case):
                    self.assertEqual(_renamed(sandbox, raw), [renamed_head, [NEW]])


if __name__ == "__main__":
    unittest.main()
