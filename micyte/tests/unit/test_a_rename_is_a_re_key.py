"""A rename is a re-key: the same rows under another name, and the hash does not move.

``micyte.engine.documents.rename``. A document's name is part of its id and no part of its
hash, so renaming it writes the same rows under another id and every pin that names the
document by its hash goes on reading it.

    plan_rename        decides one rename, and proves the hash did not move
    rename_documents   re-keys several documents in one pass through the store's door

Held here, over a store this package makes and with no host:

* a renamed document is the same document: its rows, its hash, one name in the index and
  the place the old name had;
* the hash is recomputed and compared, and a rename that would move it is refused;
* an anchor keeps its name, a name must be given, and a root's name is nobody else's;
* the name a document already has is no write;
* a batch lands whole or not at all: a name a document that is not moving holds, or one
  name for two documents, refuses every rename in it;
* a name the batch itself frees is free, whichever of the two renames is listed first;
* the ORDER a batch is written in is this module's and not the caller's: a rename is written
  once no document of the batch still holds the name it lands on, so a document is never
  written over one that has yet to move, and each keeps the place it had;
* the instance is part of the address: another instance's document of that name, in its
  sandbox of the same name, is no collision and is not touched.
"""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from micyte.core import msl
from micyte.core.datum_documents import AuthoritativeDatumDocumentRow
from micyte.core.datum_ops import field_registry as fr
from micyte.core.datum_ops.datum_resolve import decode_label
from micyte.core.datum_ops.labels import encode_label_bits
from micyte.core.datum_semantics.engine import IDENTITY_POLICY_TOKEN
from micyte.core.document_naming import parse_canonical_document_id
from micyte.domains import system_tree
from micyte.engine import Engine, provision
from micyte.engine.documents import rename
from micyte.ports.datum_store import AuthoritativeDatumDocumentRequest

BASE = msl.load_base()
TENANT = system_tree.TENANT
HOME = provision.UNREGISTERED_MSN
#: A second instance. A fixture: no party holds it.
OTHER = "3-2-3-17-99-1-1-1-1-1"
SANDBOX = "garden"


def _line(index: int, text: str) -> AuthoritativeDatumDocumentRow:
    address = f"4-1-{index}"
    return AuthoritativeDatumDocumentRow(datum_address=address, raw=[
        [address, "rf." + fr.address(fr.MSL, "title"), encode_label_bits(text)]])


def _document(msn: str, name: str, *lines: str):
    return provision.sandbox_document(
        msn, SANDBOX, name, tuple(_line(i, text) for i, text in enumerate(lines, start=1)),
        role="fixture")


class _Garden(unittest.TestCase):
    """A store made by ``init``, and a sandbox of one name that two instances each hold."""

    def setUp(self) -> None:
        env = mock.patch.dict(os.environ, {IDENTITY_POLICY_TOKEN: "mss_binary_v4"})
        env.start()
        self.addCleanup(env.stop)
        self.enterContext(fr.instance_namespaces_isolated())
        tmp = tempfile.TemporaryDirectory(prefix="micyte_rename_")
        self.addCleanup(tmp.cleanup)
        made = provision.init_store(Path(tmp.name) / "home.sqlite3", title="Home",
                                    draft_base=True, now=1000)
        self.store = Engine.open(made.path).store
        self.store.replace_documents_efficient(tenant_id=TENANT, replacements=[
            (None, document) for document in (
                provision.anchor_document(HOME, SANDBOX, BASE),
                _document(HOME, "1-7", "seven"),
                _document(HOME, "1-8", "eight"),
                _document(HOME, "beds", "carrots", "leeks"),
                _document(HOME, "rows", "north"),
                provision.anchor_document(OTHER, SANDBOX, BASE),
                _document(OTHER, "beds", "theirs"),
                _document(OTHER, "herbs", "mint"),
            )])
        self.assertEqual(self.names(), ["anchor", "1-7", "1-8", "beds", "rows"])
        self.assertEqual(self.names(OTHER), ["anchor", "beds", "herbs"])

    def id_of(self, name: str, msn: str = HOME) -> str:
        return self.store.document_id_for(
            tenant_id=TENANT, sandbox=SANDBOX, name=name, msn_id=msn)

    def names(self, msn: str = HOME) -> list[str]:
        """One instance's names in the sandbox, in the order the index holds them."""
        index = self.store.read_document_index(AuthoritativeDatumDocumentRequest(tenant_id=TENANT))
        parsed = [parse_canonical_document_id(d.document_id) for d in index.documents]
        return [p.name for p in parsed if (p.msn_id, p.sandbox) == (msn, SANDBOX)]

    def lines(self, name: str, msn: str = HOME) -> list[str]:
        document = self.store.read_authoritative_document(
            tenant_id=TENANT, document_id=self.id_of(name, msn))
        return [decode_label(row.raw[0][2]) for row in document.rows]

    def everything(self) -> list[str]:
        index = self.store.read_document_index(AuthoritativeDatumDocumentRequest(tenant_id=TENANT))
        return [d.document_id for d in index.documents]

    def rename(self, *renames: tuple[str, str]) -> list[dict[str, str]]:
        return rename.rename_documents(self.store, tenant_id=TENANT, renames=list(renames))


class ARenamedDocumentIsTheSameDocument(_Garden):
    def test_it_holds_the_same_rows_under_the_same_hash_in_the_same_place(self) -> None:
        was = self.id_of("beds")
        held = self.store.read_authoritative_document(tenant_id=TENANT, document_id=was)
        theirs = self.id_of("beds", OTHER)

        [outcome] = self.rename((was, "Field Notes"))

        parsed = parse_canonical_document_id(was)
        now = f"lv.{HOME}.{SANDBOX}.field_notes.{parsed.version_hash}"
        self.assertEqual(outcome, {
            "from": "beds", "to": "field_notes", "document_id": now,
            "prior_document_id": was, "version_hash": parsed.version_hash,
            "status": "renamed"})
        self.assertEqual(self.id_of("field_notes"), now)
        self.assertEqual(self.id_of("beds"), "", "the old name is nobody's")
        self.assertEqual(self.names(), ["anchor", "1-7", "1-8", "field_notes", "rows"])
        renamed = self.store.read_authoritative_document(tenant_id=TENANT, document_id=now)
        self.assertEqual([row.raw for row in renamed.rows], [row.raw for row in held.rows])
        self.assertEqual(renamed.canonical_name, "field_notes")
        self.assertEqual(renamed.document_metadata, held.document_metadata)
        self.assertIsNone(self.store.read_authoritative_document(
            tenant_id=TENANT, document_id=was, allow_catalog_fallback=False))
        # The other instance's document of that name, in its sandbox of that name.
        self.assertEqual(self.id_of("beds", OTHER), theirs)
        self.assertEqual(self.lines("beds", OTHER), ["theirs"])

    def test_the_plan_is_the_document_with_its_naming_fields_moved_and_nothing_else(self) -> None:
        held = self.store.read_authoritative_document(
            tenant_id=TENANT, document_id=self.id_of("beds"))
        renamed, new_id, name, parsed = rename.plan_rename(held, new_name="plots")
        self.assertEqual((name, parsed.name, parsed.sandbox, parsed.msn_id),
                         ("plots", "beds", SANDBOX, HOME))
        self.assertEqual(new_id, f"lv.{HOME}.{SANDBOX}.plots.{parsed.version_hash}")
        self.assertEqual(renamed.document_id, new_id)
        self.assertEqual((renamed.canonical_name, renamed.document_name), ("plots", "plots"))
        for kept in ("rows", "source_kind", "relative_path", "tool_id", "document_metadata",
                     "is_anchor", "anchor_rows", "source_authority", "warnings"):
            with self.subTest(kept=kept):
                self.assertEqual(getattr(renamed, kept), getattr(held, kept))

    def test_the_hash_is_recomputed_and_a_rename_that_would_move_it_is_refused(self) -> None:
        before = self.everything()
        moved = {"version_hash": "sha256:" + "f" * 64}
        with mock.patch.object(rename, "compute_mss_hash", return_value=moved) as hashed:
            with self.assertRaisesRegex(ValueError, "^rename_would_move_hash: "):
                self.rename((self.id_of("beds"), "plots"))
        self.assertEqual(hashed.call_count, 1)
        [(asked,), _] = hashed.call_args
        self.assertEqual(asked.canonical_name, "plots", "what is hashed is the renamed document")
        self.assertEqual(self.everything(), before)


class WhatMayNotBeRenamedOrLandedOn(_Garden):
    def refused(self, token: str, *renames: tuple[str, str]) -> None:
        before = self.everything()
        with self.assertRaises(ValueError) as raised:
            self.rename(*renames)
        self.assertTrue(str(raised.exception).startswith(token), str(raised.exception))
        self.assertEqual(self.everything(), before, "and nothing was written")

    def test_an_anchor_keeps_its_name(self) -> None:
        self.refused("anchor_rename_forbidden", (self.id_of("anchor"), "root"))

    def test_a_name_must_be_given(self) -> None:
        for name in ("", "   "):
            with self.subTest(name=name):
                self.refused("new_name_required", (self.id_of("beds"), name))

    def test_a_roots_name_is_nobody_elses(self) -> None:
        self.assertEqual(rename.RESERVED_DOCUMENT_NAMES, {"anchor", "anthology"})
        # "!!!" holds nothing a name can keep, and a name with nothing in it is the root's.
        for name in ("anchor", "Anthology", " ANCHOR ", "!!!"):
            with self.subTest(name=name):
                self.refused("new_name_reserved", (self.id_of("beds"), name))

    def test_a_document_the_store_does_not_hold_is_refused_by_its_id(self) -> None:
        absent = f"lv.{HOME}.{SANDBOX}.nothing.{'a' * 64}"
        self.refused(f"document_not_found: {absent}", (absent, "something"))

    def test_an_id_that_is_not_canonical_is_refused(self) -> None:
        loose = SimpleNamespace(document_id="beds.json", is_anchor=False)
        with self.assertRaisesRegex(ValueError, "^document_id_not_canonical: "):
            rename.plan_rename(loose, new_name="plots")

    def test_a_name_a_document_that_is_not_moving_holds_refuses_the_whole_batch(self) -> None:
        self.refused("name_taken_in_sandbox: rows",
                     (self.id_of("1-7"), "1-6"), (self.id_of("beds"), "rows"))

    def test_two_documents_may_not_land_on_one_name(self) -> None:
        self.refused("name_taken_in_sandbox: plots",
                     (self.id_of("beds"), "plots"), (self.id_of("rows"), "Plots"))

    def test_one_document_is_not_renamed_twice_in_a_batch(self) -> None:
        """The door checks that every prior exists before it writes any, and both do: listed
        twice, a document was written under both names."""
        beds = self.id_of("beds")
        for second in ("lots", "plots", "beds"):
            with self.subTest(second=second):
                self.refused(f"document_listed_twice: {beds}", (beds, "plots"),
                             (self.id_of("rows"), "lines"), (beds, second))


class WhatIsNoCollision(_Garden):
    def test_the_name_a_document_already_has_is_no_write(self) -> None:
        was = self.id_of("beds")
        with mock.patch.object(self.store, "replace_documents_efficient") as door:
            outcomes = self.rename((was, "Beds"))
        self.assertEqual(outcomes, [
            {"from": "beds", "to": "beds", "document_id": was, "status": "unchanged"}])
        door.assert_not_called()

    def test_no_renames_asks_the_store_nothing(self) -> None:
        self.assertEqual(rename.rename_documents(object(), tenant_id=TENANT, renames=[]), [])

    def test_a_name_the_batch_frees_is_free_when_the_vacating_rename_is_first(self) -> None:
        outcomes = self.rename((self.id_of("1-7"), "1-6"), (self.id_of("1-8"), "1-7"))
        self.assertEqual([(o["from"], o["to"], o["status"]) for o in outcomes],
                         [("1-7", "1-6", "renamed"), ("1-8", "1-7", "renamed")])
        self.assertEqual(self.names(), ["anchor", "1-6", "1-7", "beds", "rows"],
                         "each keeps the place it had")
        self.assertEqual((self.lines("1-6"), self.lines("1-7")), (["seven"], ["eight"]))

    def test_and_when_the_rename_that_lands_on_it_is_first(self) -> None:
        """What a batch is checked against is the end state it plans, not what is on disk
        when each step is reached: an insert pushes every later slot one down, and the
        first of those renames lands on a name the second has yet to leave."""
        outcomes = self.rename((self.id_of("1-7"), "1-8"), (self.id_of("1-8"), "1-9"))
        self.assertEqual([(o["from"], o["to"], o["status"]) for o in outcomes],
                         [("1-7", "1-8", "renamed"), ("1-8", "1-9", "renamed")],
                         "the answer lists the renames as they were given")
        self.assertEqual(self.names(), ["anchor", "1-8", "1-9", "beds", "rows"],
                         "each keeps the place it had, whichever was listed first")
        self.assertEqual((self.lines("1-8"), self.lines("1-9")), (["seven"], ["eight"]))

    def test_two_documents_may_trade_names(self) -> None:
        self.rename((self.id_of("beds"), "rows"), (self.id_of("rows"), "beds"))
        self.assertEqual(sorted(self.names()), ["1-7", "1-8", "anchor", "beds", "rows"])
        self.assertEqual((self.lines("beds"), self.lines("rows")),
                         (["north"], ["carrots", "leeks"]))

class TheOrderABatchIsWrittenIn(_Garden):
    """The store's door applies a batch one pair at a time, and gives a name's place in the
    index to the document that lands on it. So a rename written while another document of
    the batch still held that name took that document's place from it, and re-filed it at
    the end of the order when its own turn came. Where the two held the SAME rows it was
    worse: a document's id is its name and its hash, so the first was written over the id
    the second still had, and the second's own rename then removed it. One document was
    gone, and the answer said both were renamed.

    The tree's verbs hand a batch in the TEXT order of the names (``1-10`` before ``1-9``),
    so every delete of an early slot of ten or more reached that turn. Until 2026-12-09."""

    def setUp(self) -> None:
        super().setUp()
        # Two more, and they say the same thing: as two blank writings do.
        self.store.replace_documents_efficient(tenant_id=TENANT, replacements=[
            (None, _document(HOME, "1-9", "the same")),
            (None, _document(HOME, "1-10", "the same"))])
        self.assertEqual(self.names(), ["anchor", "1-7", "1-8", "beds", "rows", "1-9", "1-10"])
        self.assertEqual(self.id_of("1-9").rsplit(".", 1)[1], self.id_of("1-10").rsplit(".", 1)[1],
                         "the fixture: one hash under two names")

    def handed(self, *renames: tuple[str, str]) -> list[str]:
        """The names the store's door was handed, in the order it was handed them."""
        door = self.store.replace_documents_efficient
        with mock.patch.object(self.store, "replace_documents_efficient", wraps=door) as seen:
            self.outcomes = self.rename(*renames)
        [call] = seen.call_args_list
        return [parse_canonical_document_id(document.document_id).name
                for _prior, document in call.kwargs["replacements"]]

    def shift_up(self) -> tuple[tuple[str, str], ...]:
        """Every slot one up, as a delete of ``1-6`` leaves them: listed as the tree's verbs
        list them, by the text of the name each document has."""
        moves = {"1-7": "1-6", "1-8": "1-7", "1-9": "1-8", "1-10": "1-9"}
        return tuple((self.id_of(old), new) for old, new in sorted(moves.items()))

    def test_a_shift_listed_in_text_order_loses_nothing_and_moves_nothing(self) -> None:
        self.assertEqual(sorted({"1-7", "1-8", "1-9", "1-10"})[0], "1-10",
                         "the fixture: the first rename listed lands on a name still held")
        before = len(self.everything())
        self.assertEqual(self.handed(*self.shift_up()), ["1-6", "1-7", "1-8", "1-9"],
                         "each is written once the name it lands on has been left")
        self.assertEqual([(o["from"], o["to"], o["status"]) for o in self.outcomes],
                         [("1-10", "1-9", "renamed"), ("1-7", "1-6", "renamed"),
                          ("1-8", "1-7", "renamed"), ("1-9", "1-8", "renamed")],
                         "and the answer lists them as they were given")
        self.assertEqual(self.names(), ["anchor", "1-6", "1-7", "beds", "rows", "1-8", "1-9"],
                         "each keeps the place it had")
        self.assertEqual(len(self.everything()), before, "no document is gone")
        self.assertEqual([self.lines(name) for name in ("1-6", "1-7", "1-8", "1-9")],
                         [["seven"], ["eight"], ["the same"], ["the same"]])

    def test_and_so_does_a_shift_the_other_way(self) -> None:
        moves = {"1-7": "1-8", "1-8": "1-9", "1-9": "1-10", "1-10": "1-11"}
        before = len(self.everything())
        self.assertEqual(
            self.handed(*((self.id_of(old), new) for old, new in moves.items())),
            ["1-11", "1-10", "1-9", "1-8"])
        self.assertEqual(self.names(), ["anchor", "1-8", "1-9", "beds", "rows", "1-10", "1-11"])
        self.assertEqual(len(self.everything()), before)
        self.assertEqual([self.lines(name) for name in ("1-8", "1-9", "1-10", "1-11")],
                         [["seven"], ["eight"], ["the same"], ["the same"]])

    def test_renames_that_wait_on_nothing_are_written_as_they_were_given(self) -> None:
        self.assertEqual(self.handed((self.id_of("rows"), "lines"), (self.id_of("beds"), "plots"),
                                     (self.id_of("1-8"), "1-5")),
                         ["lines", "plots", "1-5"])

    def test_a_batch_whose_order_already_works_is_handed_over_as_it_was_given(self) -> None:
        """Each time, the first rename in the caller's order that can go: one that follows
        the rename it waits on is not moved behind others that wait on nothing."""
        self.assertEqual(self.handed((self.id_of("1-7"), "1-6"), (self.id_of("1-8"), "1-7"),
                                     (self.id_of("rows"), "lines"), (self.id_of("1-9"), "1-8")),
                         ["1-6", "1-7", "lines", "1-8"])

    def test_one_that_waits_goes_as_soon_as_the_name_is_left_and_no_later(self) -> None:
        self.assertEqual(self.handed((self.id_of("1-8"), "1-7"), (self.id_of("rows"), "lines"),
                                     (self.id_of("1-7"), "1-6"), (self.id_of("beds"), "plots")),
                         ["lines", "1-6", "1-7", "plots"])

    def test_two_that_hold_the_same_rows_may_trade_names_and_both_remain(self) -> None:
        """A ring: each lands on a name another of the batch holds, so none can go first. The
        two here have one hash, so each BECOMES the id the other has, and each is written in
        place over it. Written as a rename, the second removed what the first had written."""
        before = self.everything()
        self.assertEqual(self.handed((self.id_of("1-9"), "1-10"), (self.id_of("1-10"), "1-9")),
                         ["1-10", "1-9"])
        self.assertEqual(self.everything(), before, "the same ids, in the same places")
        self.assertEqual((self.lines("1-9"), self.lines("1-10")), (["the same"], ["the same"]))

    def test_three_may_go_round_two_of_them_alike_and_all_three_remain(self) -> None:
        before = len(self.everything())
        self.rename((self.id_of("1-8"), "1-9"), (self.id_of("1-9"), "1-10"),
                    (self.id_of("1-10"), "1-8"))
        self.assertEqual(len(self.everything()), before, "no document is gone")
        self.assertEqual(sorted(self.names()),
                         sorted(["anchor", "1-7", "1-8", "1-9", "1-10", "beds", "rows"]))
        self.assertEqual([self.lines(name) for name in ("1-8", "1-9", "1-10")],
                         [["the same"], ["eight"], ["the same"]])

    def test_in_a_ring_of_documents_that_differ_one_is_filed_again_at_the_end(self) -> None:
        """What is NOT held: the door gives a name's place to the document that lands on it,
        so the document a ring is opened over loses its place and is filed after everything
        else. Nothing is lost, and no verb of the tree asks for a ring. Stated so that a
        door which can keep the place changes this test knowingly."""
        before = len(self.everything())
        self.rename((self.id_of("1-7"), "beds"), (self.id_of("beds"), "1-7"))
        self.assertEqual(len(self.everything()), before)
        self.assertEqual((self.lines("beds"), self.lines("1-7")),
                         (["seven"], ["carrots", "leeks"]))
        self.assertEqual(self.names(), ["anchor", "beds", "1-8", "rows", "1-9", "1-10", "1-7"])


class WhatIsNoCollisionAcrossInstances(_Garden):
    def test_another_instances_document_of_that_name_is_not_in_the_way(self) -> None:
        theirs = self.id_of("herbs", OTHER)
        [outcome] = self.rename((self.id_of("rows"), "herbs"))
        self.assertEqual(outcome["status"], "renamed")
        self.assertEqual(self.lines("herbs"), ["north"])
        self.assertEqual(self.id_of("herbs", OTHER), theirs)
        self.assertEqual(self.lines("herbs", OTHER), ["mint"])
        # ... and its own instance's is.
        with self.assertRaisesRegex(ValueError, "^name_taken_in_sandbox: herbs$"):
            self.rename((self.id_of("beds"), "herbs"))

    def test_the_sandbox_and_the_instance_of_a_document_are_read_from_its_id(self) -> None:
        named = SimpleNamespace(document_id=self.id_of("beds", OTHER))
        self.assertEqual((rename.document_msn_of(named), rename.document_sandbox_of(named)),
                         (OTHER, SANDBOX))
        loose = SimpleNamespace(document_id="beds.json")
        self.assertEqual((rename.document_msn_of(loose), rename.document_sandbox_of(loose)),
                         ("", ""))


if __name__ == "__main__":
    unittest.main()
