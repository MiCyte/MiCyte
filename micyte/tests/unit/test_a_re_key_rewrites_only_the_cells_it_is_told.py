"""A re-key rewrites only the cells it is told to, all at once.

`datum_resolve.cited_cells` and `rekeyed_references` are what the tree editor asks when a
delete, a move or an insert re-addresses nodes; `local_domain.follows_the_tree` says which
documents may be rewritten. A marker names a FIELD, not which tree its value is in, so the
caller names the markers — and the documents — it means. What is held here:

* only cells under the named markers are found or rewritten, never a lookalike under
  another marker, a label, or the tree's own documents;
* the mapping is applied at once: when 2 becomes 1 and 3 becomes 2, a cell holding 2 ends
  at 1, not carried on;
* asked for the cell a row LEADS with, a row is found by the node it is and never by a
  node it mentions further along;
* a document nothing moved in is absent from the answer, so nothing rewrites it;
* a document follows only when it is filed on the tree AND of a tree-written archetype;
* a record's row, which leads with the record format's own marker and the node the record
  is, stands in a re-key's way in every numbering: where that marker is no local citation
  the rewrite does not reach it, in a document that follows the tree as in any other.
"""

from __future__ import annotations

import sys
import unittest
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from micyte.core.datum_ops import local_domain as ld
from micyte.core.datum_ops.datum_resolve import cited_cells, rekeyed_references
from micyte.engine.local_domain import write as tree_verbs

LOCAL = "rf.3-1-13"
OTHER = "rf.3-1-1"


@dataclass(frozen=True)
class Row:
    datum_address: str
    raw: Any


@dataclass(frozen=True)
class Doc:
    rows: tuple[Row, ...]


def doc(*cells: tuple[str, str]) -> Doc:
    """One row per (marker, value), each with a title cell after it."""
    return Doc(tuple(Row(f"4-1-{i}", [[f"4-1-{i}", marker, value], ["a title"]])
                     for i, (marker, value) in enumerate(cells, start=1)))


class CitedCells(unittest.TestCase):
    def test_only_the_named_markers_are_read(self) -> None:
        docs = {"profile": doc((LOCAL, "1-2-1"), (OTHER, "1-2-1")), "notes": doc((LOCAL, "1-2-9"))}
        self.assertEqual(cited_cells(docs, {"1-2-1", "1-2-9"}, markers={LOCAL}),
                         [("notes", "4-1-1", "1-2-9"), ("profile", "4-1-1", "1-2-1")])
        self.assertEqual(cited_cells(docs, {"1-2-1"}, markers={OTHER}),
                         [("profile", "4-1-2", "1-2-1")])

    def test_the_trees_own_documents_are_not_citers(self) -> None:
        docs = {"lcl_domain": doc((LOCAL, "1-2-1")), "anchor": doc((LOCAL, "1-2-1"))}
        self.assertEqual(cited_cells(docs, {"1-2-1"}, markers={LOCAL}), [])

    def test_asked_for_the_leading_cell_a_row_is_found_by_the_node_it_is(self) -> None:
        """A record's row leads with a marker and the node the record IS; the cells after it
        are its fields, spelled as the sandbox is numbered, and one of them may be on the
        same marker or hold what reads as an address."""
        docs = {"suppliers": Doc((
            Row("4-1-1", [["4-1-1", OTHER, "1-2-1", LOCAL, "1-2-9"], ["a title"]]),
            Row("4-1-2", [["4-1-2", LOCAL, "1-2-1", OTHER, "1-2-9"], ["a title"]]),
            Row("4-1-3", [["4-1-3", OTHER, "1-2-9", OTHER, "1-2-1"], ["a title"]])))}
        both = {"1-2-1", "1-2-9"}
        self.assertEqual(cited_cells(docs, both, markers={OTHER}, leading=True),
                         [("suppliers", "4-1-1", "1-2-1"), ("suppliers", "4-1-3", "1-2-9")])
        self.assertEqual(cited_cells(docs, both, markers={OTHER}),
                         [("suppliers", "4-1-1", "1-2-1"), ("suppliers", "4-1-2", "1-2-9"),
                          ("suppliers", "4-1-3", "1-2-1"), ("suppliers", "4-1-3", "1-2-9")])
        self.assertEqual(cited_cells(docs, both, markers={LOCAL}, leading=True),
                         [("suppliers", "4-1-2", "1-2-1")])
        self.assertEqual(cited_cells({"anchor": docs["suppliers"]}, both, markers={OTHER},
                                     leading=True), [], "the tree's own documents cite nothing")

    def test_nothing_asked_finds_nothing(self) -> None:
        docs = {"profile": doc((LOCAL, "1-2-1"))}
        self.assertEqual(cited_cells(docs, set(), markers={LOCAL}), [])
        self.assertEqual(cited_cells(docs, {"1-2-1"}, markers=set()), [])


class RekeyedReferences(unittest.TestCase):
    def test_a_run_of_siblings_moves_at_once(self) -> None:
        docs = {"profile": doc((LOCAL, "1-2-2"), (LOCAL, "1-2-3"))}
        out = rekeyed_references(docs, {"1-2-2": "1-2-1", "1-2-3": "1-2-2"}, markers={LOCAL})
        rows, changes = out["profile"]
        self.assertEqual([r.raw[0][2] for r in rows], ["1-2-1", "1-2-2"])
        self.assertEqual(changes, [("4-1-1", "1-2-2", "1-2-1"), ("4-1-2", "1-2-3", "1-2-2")])

    def test_another_marker_and_the_title_are_left_as_they_were(self) -> None:
        docs = {"profile": Doc((Row("4-1-1", [["4-1-1", OTHER, "1-2-2"], ["1-2-2"]]),))}
        self.assertEqual(rekeyed_references(docs, {"1-2-2": "1-2-1"}, markers={LOCAL}), {})

    def test_a_tail_echoing_the_cited_address_follows_it(self) -> None:
        """A photograph row's tail is its slot; a head re-addressed while its tail kept the
        old slot would read two addresses for one row."""
        docs = {"profile": Doc((Row("4-1-1", [["4-1-1", LOCAL, "1-2-2"], ["1-2-2"]]),
                                Row("4-1-2", [["4-1-2", LOCAL, "1-2-3"], ["1-2-2 was here"]])))}
        rows, _changes = rekeyed_references(docs, {"1-2-2": "1-2-1", "1-2-3": "1-2-2"},
                                            markers={LOCAL})["profile"]
        self.assertEqual(rows[0].raw, [["4-1-1", LOCAL, "1-2-1"], ["1-2-1"]])
        self.assertEqual(rows[1].raw[1], ["1-2-2 was here"], "prose is not an echo")

    def test_a_document_nothing_moved_in_is_absent(self) -> None:
        docs = {"moved": doc((LOCAL, "1-2-2")), "still": doc((LOCAL, "1-2-1"))}
        out = rekeyed_references(docs, {"1-2-2": "1-2-1"}, markers={LOCAL})
        self.assertEqual(sorted(out), ["moved"])

    def test_the_documents_are_not_changed_in_place(self) -> None:
        held = doc((LOCAL, "1-2-2"))
        rekeyed_references({"profile": held}, {"1-2-2": "1-2-1"}, markers={LOCAL})
        self.assertEqual(held.rows[0].raw[0][2], "1-2-2")

    def test_an_identity_mapping_moves_nothing(self) -> None:
        docs = {"profile": doc((LOCAL, "1-2-2"))}
        self.assertEqual(rekeyed_references(docs, {"1-2-2": "1-2-2"}, markers={LOCAL}), {})


class _Log:
    def __init__(self, *slots: str) -> None:
        self._slots = slots

    def slots(self) -> dict[str, Any]:
        return dict.fromkeys(self._slots)


@dataclass(frozen=True)
class Filed:
    """A document as the re-key reads one: its rows, and what it says it is."""
    rows: tuple[Row, ...]
    document_metadata: dict[str, str]


class ARecordsRowStandsInARekeysWay(unittest.TestCase):
    """``_recitation``, asked directly: ``(what is rewritten, the rows citing a node the
    caller named, the rows citing one re-addressed as a side effect)``.

    The sandbox is numbered by its NAME here (nobody is in scope and nothing is loaded):
    ``registrar`` spells a local citation by ``rf.3-1-13``, and ``agnet`` is numbered as a
    farm is, where the record marker is itself the local citation."""

    RECORD = tree_verbs.RF_INSTANCE
    MOVED = {"1-3-2-1": "1-3-1-1"}
    SLOT = "1-1-2-3"

    def asked(self, sandbox: str, documents: dict[str, Any], *slots: str):
        return tree_verbs._recitation(documents, _Log(*slots), sandbox_id=sandbox, msn_id="",
                                      mapping=self.MOVED)

    def row(self, *cells: str) -> Row:
        return Row("4-1-1", [["4-1-1", *cells], ["a title"]])

    def following(self, *cells: str) -> Filed:
        return Filed((self.row(*cells),), {"archetype": sorted(ld.TREE_WRITTEN_ARCHETYPES)[0]})

    def test_the_two_numberings_are_what_this_class_says_they_are(self) -> None:
        self.assertNotIn(self.RECORD, tree_verbs._local_markers({}, "registrar", ""))
        self.assertIn(self.RECORD, tree_verbs._local_markers({}, "agnet", ""))

    def test_where_the_marker_is_no_local_citation_the_row_is_named(self) -> None:
        documents = {"suppliers": Doc((self.row(self.RECORD, "1-3-2-1", "rf.3-1-3", "0101"),))}
        self.assertEqual(self.asked("registrar", documents),
                         ({}, [], ["suppliers 4-1-1 -> 1-3-2-1"]))

    def test_and_in_a_document_that_follows_the_tree_as_in_any_other(self) -> None:
        """The rewrite goes over the sandbox's own markers. It does not reach this cell, so
        following the tree spares the row nothing."""
        documents = {self.SLOT: self.following(self.RECORD, "1-3-2-1")}
        self.assertEqual(self.asked("registrar", documents, self.SLOT),
                         ({}, [], [f"{self.SLOT} 4-1-1 -> 1-3-2-1"]))

    def test_where_it_is_one_the_document_that_follows_is_rewritten_and_no_row_is_named(self) -> None:
        documents = {self.SLOT: self.following(self.RECORD, "1-3-2-1")}
        recited, named, side = self.asked("agnet", documents, self.SLOT)
        self.assertEqual((named, side), ([], []))
        rows, changes = recited[self.SLOT]
        self.assertEqual(changes, [("4-1-1", "1-3-2-1", "1-3-1-1")])
        self.assertEqual(rows[0].raw[0], ["4-1-1", self.RECORD, "1-3-1-1"])

    def test_a_node_named_further_along_a_row_is_not_the_node_the_row_is(self) -> None:
        """A record's fields follow its node, and a field may be kept on the same marker in
        another numbering. Only what the row LEADS with says which node it is."""
        documents = {"suppliers": Doc((self.row(self.RECORD, "1-3-9-9", self.RECORD, "1-3-2-1"),))}
        self.assertEqual(self.asked("registrar", documents), ({}, [], []))


class FollowsTheTree(unittest.TestCase):
    def test_filed_on_the_tree_and_written_against_it(self) -> None:
        log = _Log("1-1-2-3")
        for archetype in sorted(ld.TREE_WRITTEN_ARCHETYPES):
            with self.subTest(archetype=archetype):
                self.assertTrue(ld.follows_the_tree(log, "1-1-2-3", {"archetype": archetype}))

    def test_either_half_alone_is_not_enough(self) -> None:
        log = _Log("1-1-2-3")
        archetype = sorted(ld.TREE_WRITTEN_ARCHETYPES)[0]
        self.assertFalse(ld.follows_the_tree(log, "crew_table", {"archetype": archetype}))
        self.assertFalse(ld.follows_the_tree(log, "1-1-2-3", {"archetype": "note"}))
        self.assertFalse(ld.follows_the_tree(log, "1-1-2-3", {}))
        self.assertFalse(ld.follows_the_tree(log, "1-1-2-3", None))
        self.assertFalse(ld.follows_the_tree(None, "1-1-2-3", {"archetype": archetype}))

    def test_the_local_citations_are_the_five_fields(self) -> None:
        # `tag_ref` since 2026-11-29: a contact's tags are nodes of its tree. `service_type`
        # the same day: the kinds of work a business's person does are nodes of it too.
        self.assertEqual(ld.LOCAL_CITATION_FIELDS,
                         ("lcl_id", "status_ref", "lead_ref", "tag_ref", "service_type"))

    def test_a_business_and_its_people_are_written_against_the_tree(self) -> None:
        self.assertLessEqual({"workmen_profile", "personnel_profile"}, ld.TREE_WRITTEN_ARCHETYPES)


if __name__ == "__main__":
    unittest.main()
