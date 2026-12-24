"""datum_resolve primitives — decode_label edge cases + bounded cached_index.

Pins the consolidation-spine behavior surfaced by the 2026-06-16 review:

* ``decode_label`` returns "" for an empty / all-zero (NUL-terminated) babelette and
  DROPS non-printable control bytes — this is the INTENDED behavior (an unset weight
  decodes to "" → 0.0, not the old binary_text lens "{N} bits" sentinel that
  ``_parse_weight`` mis-parsed as a numeric weight). A clean ASCII babelette round-trips;
  non-binary or non-byte-aligned input is returned verbatim.
* ``_INDEX_CACHE`` is bounded (FIFO eviction) so superseded content-hash document_ids do
  not accumulate unboundedly over the portal's process lifetime.
* ``rewrite_title`` writes the title cell of the row's OWN numbering — the marker its
  document's ``(msn, sandbox)`` names ``title`` — and never another field's cell.
"""

from __future__ import annotations

import contextlib
import sys
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from micyte.core.datum_ops import datum_resolve
from micyte.core.datum_ops import field_registry as fr
from micyte.core.datum_ops.datum_resolve import (
    Markers,
    cached_index,
    decode_label,
    encode_label,
    rewrite_title,
    title_marker,
)
from micyte.core.instance_scope import use_instance

#: Two synthetic instances (no party's msn), claimed the way the portal's boot replay claims an
#: instance's sandboxes: CLIENT's core ``system`` speaks REGISTRAR -- the live shape of every
#: client instance -- and HOST's speaks SYSTEM, the host's own numbering; ``books`` is a
#: FARM-claimed instance sandbox. Every other sandbox below is one whose NAME answers alone.
CLIENT = "3-2-3-99-1"
HOST = "3-2-3-99-2"
CLAIMS = {(CLIENT, "system"): fr.REGISTRAR, (HOST, "system"): fr.SYSTEM, (CLIENT, "books"): fr.FARM}
#: The numbering the first cases below were always about: in FARM, rf.3-1-2 IS the title.
IN_FARM = {"sandbox": "agnet", "msn_id": HOST}
#: A HOPS-shaped coordinate token: what SYSTEM numbering keeps after rf.3-1-2.
COORDINATE = "0-0-0-507-822-0-0-0"


#: What this file's tests claim in the process's field registry, undone when it is done.
_CLAIMS = contextlib.ExitStack()


def setUpModule() -> None:
    """What a test tells the field registry is told to the process: a store made here says
    which numbering each of its sandboxes speaks. It is kept to this file's tests."""
    from micyte.core.datum_ops import field_registry

    _CLAIMS.enter_context(field_registry.instance_namespaces_isolated())


def tearDownModule() -> None:
    _CLAIMS.close()


def _bits(text: str) -> str:
    return "".join(format(b, "08b") for b in text.encode("ascii"))


def _title_head(node: str = "1", *, addr: str = "4-2-1") -> list:
    """A FARM/TAXONOMY definition head: [addr, NODE_ID, node, TITLE, <blob>]."""
    return [addr, Markers.NODE_ID, node, Markers.TITLE, encode_label("brassica")]


def _changed(before: list, after: list) -> list[int]:
    """The head slots a retitle rewrote (the head never changes length)."""
    assert len(before) == len(after), (before, after)
    return [i for i, (a, b) in enumerate(zip(before, after, strict=True)) if a != b]


class _Claimed(unittest.TestCase):
    """The claim tiers hold exactly :data:`CLAIMS` for each test, and are restored after it."""

    def setUp(self) -> None:
        self.enterContext(fr.instance_namespaces_isolated(CLAIMS))


class TestDecodeLabel(unittest.TestCase):
    def test_clean_ascii_roundtrips(self) -> None:
        self.assertEqual(decode_label(encode_label("25 lbs")), "25 lbs")
        self.assertEqual(decode_label(_bits("brassica")), "brassica")

    def test_empty_and_all_zero_decode_to_empty(self) -> None:
        # An unset weight (all-zero / NUL-terminated blob) is "", NOT the old
        # BinaryTextLens "{N} bits" sentinel that _parse_weight mis-read as a number.
        self.assertEqual(decode_label(""), "")
        self.assertEqual(decode_label("0" * 512), "")
        self.assertEqual(decode_label("0" * 136), "")

    def test_control_bytes_are_dropped_not_sentineled(self) -> None:
        # "AB" then a TAB (0x09) control byte: printable kept, control dropped.
        blob = _bits("AB") + format(9, "08b")
        self.assertEqual(decode_label(blob), "AB")

    def test_non_binary_or_unaligned_returned_verbatim(self) -> None:
        self.assertEqual(decode_label("25 lbs"), "25 lbs")   # not all 0/1
        self.assertEqual(decode_label("0101010"), "0101010")  # len % 8 != 0


class TestCachedIndexBounded(unittest.TestCase):
    def test_cache_is_bounded(self) -> None:
        class _Doc:
            def __init__(self, did: str) -> None:
                self.document_id = did
                self.rows: tuple = ()

        datum_resolve._INDEX_CACHE.clear()
        try:
            for i in range(datum_resolve._INDEX_CACHE_MAX * 2):
                cached_index(_Doc(f"lv.x.example_family_farm.doc.{i:064d}"))
            self.assertLessEqual(
                len(datum_resolve._INDEX_CACHE), datum_resolve._INDEX_CACHE_MAX
            )
        finally:
            datum_resolve._INDEX_CACHE.clear()


class TestTitleMarker(_Claimed):
    """Which marker heads a row's title cell is a fact about the row's NUMBERING -- its document's
    ``(msn, sandbox)`` -- never a constant: ``rf.3-1-2`` is the title only in FARM and TAXONOMY.
    It is ``msn_id`` in REGISTRAR and ARCHETYPE and ``coordinate`` in SYSTEM."""

    def test_each_numbering_names_its_own_title(self) -> None:
        cases = {
            ("agnet", HOST): "rf.3-1-2",       # FARM, by name
            ("books", CLIENT): "rf.3-1-2",     # FARM, by claim
            ("taxonomy", HOST): "rf.3-1-2",    # TAXONOMY
            ("registrar", HOST): "rf.3-1-3",   # REGISTRAR, by name
            ("system", CLIENT): "rf.3-1-3",    # a client instance's core: REGISTRAR, by claim
            ("archetype", HOST): "rf.3-1-3",   # ARCHETYPE: the registrar block below 3-1-28
            ("system", HOST): "rf.3-1-5",      # SYSTEM, by claim
            ("glyph", HOST): "rf.3-1-3",       # GLYPH
        }
        for (sandbox, msn), expected in cases.items():
            with self.subTest(sandbox=sandbox, msn=msn):
                self.assertEqual(title_marker(sandbox, msn_id=msn), expected)

    def test_a_claim_only_the_registered_tier_holds_names_the_same_title(self) -> None:
        # This class seeds the DECLARED tier, and that is not where most claims live: the portal's
        # boot replay writes an instance's `sandbox_namespaces` into the REGISTERED tier
        # (register_instance_namespace), and on 2026-11-03, 22 of the 25 pairs claimed on live
        # were held there alone. A title_marker that read only the declared tier passed every
        # other test here (side-2026-11-03-0071). Each claim above, held only in the registered
        # tier, names the same title cell; before it is registered, it names none.
        titles = {fr.REGISTRAR: "rf.3-1-3", fr.SYSTEM: "rf.3-1-5", fr.FARM: "rf.3-1-2"}
        with fr.instance_namespaces_isolated({}):
            for (msn, sandbox), numbering in CLAIMS.items():
                with self.assertRaises(ValueError) as ctx:
                    title_marker(sandbox, msn_id=msn)
                self.assertTrue(str(ctx.exception).startswith("title_numbering_unresolved:"),
                                str(ctx.exception))
                self.assertEqual(
                    fr.register_instance_namespace(msn, sandbox, numbering), "registered")
            self.assertEqual(fr.declared_instance_namespaces(), {})
            for (msn, sandbox), numbering in CLAIMS.items():
                with self.subTest(sandbox=sandbox, msn=msn, numbering=numbering):
                    self.assertEqual(title_marker(sandbox, msn_id=msn), titles[numbering])

    def test_a_pair_nothing_claims_is_refused_not_read_as_the_hosts_numbering(self) -> None:
        # `system` names every instance's core sandbox, so the name alone answers for none of
        # them. The name-keyed fallback would read an unclaimed one as SYSTEM, and a retitle
        # would then write rf.3-1-5's cell: `identification` in REGISTRAR, `lcl_id` in FARM.
        for sandbox, msn in (("system", "3-2-3-99-3"), ("pim", CLIENT), ("no_such_sandbox", HOST),
                             ("", HOST), ("system", "")):
            with self.subTest(sandbox=sandbox, msn=msn):
                with self.assertRaises(ValueError) as ctx:
                    title_marker(sandbox, msn_id=msn)
                self.assertTrue(str(ctx.exception).startswith("title_numbering_unresolved:"),
                                str(ctx.exception))

    def test_the_documents_own_pair_answers_inside_another_instances_scope(self) -> None:
        # A request can be scoped to an instance other than the document's. The answer is the
        # DOCUMENT's pair, and a blank msn borrows no instance's claim.
        with use_instance(CLIENT):
            self.assertEqual(title_marker("system", msn_id=HOST), "rf.3-1-5")
            with self.assertRaises(ValueError) as ctx:
                title_marker("system", msn_id="")
            self.assertTrue(str(ctx.exception).startswith("title_numbering_unresolved:"))
        with use_instance(HOST):
            self.assertEqual(title_marker("system", msn_id=CLIENT), "rf.3-1-3")

    def test_a_numbering_that_declares_no_title_is_refused(self) -> None:
        untitled = {name: addr for name, addr in fr.FIELD_ADDRESS[fr.GLYPH].items() if name != "title"}
        with mock.patch.dict(fr.FIELD_ADDRESS, {fr.GLYPH: untitled}):
            with self.assertRaises(ValueError) as marker_ctx:
                title_marker("glyph", msn_id=HOST)
            with self.assertRaises(ValueError) as rewrite_ctx:
                rewrite_title([["4-1-1", "rf.3-1-13", "1-1"], ["x"]], "kale", sandbox="glyph", msn_id=HOST)
        for ctx in (marker_ctx, rewrite_ctx):
            self.assertTrue(str(ctx.exception).startswith("title_undeclared:"), str(ctx.exception))


class TestRewriteTitle(_Claimed):
    """The shared lock-step retitle codec (single-sources the two write paths)."""

    def test_reencodes_head_and_syncs_tail(self) -> None:
        raw = [_title_head(), ["brassica"]]
        new_raw = rewrite_title(raw, "kale", **IN_FARM)
        head, tail = new_raw[0], new_raw[1]
        self.assertEqual(head[4], encode_label("kale"))
        self.assertEqual(decode_label(head[4]), "kale")
        self.assertEqual(tail, ["kale"])
        # other head slots are untouched
        self.assertEqual(head[:4], _title_head()[:4])

    def test_preserves_tail_siblings_and_raw_sidecar(self) -> None:
        # Regression: the prior [head, [label]] rebuild dropped tail[1:] and raw[2:].
        raw = [_title_head(), ["brassica", "aux_echo"], {"meta": "x"}]
        new_raw = rewrite_title(raw, "kale", **IN_FARM)
        self.assertEqual(new_raw[1], ["kale", "aux_echo"])  # tail sibling kept
        self.assertEqual(new_raw[2], {"meta": "x"})          # sidecar kept
        self.assertEqual(len(new_raw), 3)

    def test_marker_only_walk_ignores_title_token_in_magnitude_slot(self) -> None:
        # A magnitude (even slot) literally equal to the TITLE marker must NOT be
        # mistaken for the marker; only the real odd-slot marker drives the rewrite.
        head = ["4-2-1", Markers.NODE_ID, Markers.TITLE, Markers.TITLE, encode_label("brassica")]
        new_raw = rewrite_title([head, ["brassica"]], "kale", **IN_FARM)
        self.assertEqual(new_raw[0][2], Markers.TITLE)        # data slot untouched
        self.assertEqual(decode_label(new_raw[0][4]), "kale")  # real title slot rewritten

    def test_refuses_record_dict_tail(self) -> None:
        # A record-shape (dict-tail) row must be refused, never converted to a list.
        raw = [_title_head(), {"weight": "10"}]
        with self.assertRaises(ValueError) as ctx:
            rewrite_title(raw, "kale", **IN_FARM)
        self.assertEqual(str(ctx.exception), "not_a_title_row")

    def test_refuses_row_without_title_marker(self) -> None:
        raw = [["4-2-1", Markers.NODE_ID, "1"], ["x"]]
        with self.assertRaises(ValueError) as ctx:
            rewrite_title(raw, "kale", **IN_FARM)
        self.assertEqual(str(ctx.exception), "title_slot_missing")

    def test_over_long_label_is_title_invalid(self) -> None:
        with self.assertRaises(ValueError) as ctx:
            rewrite_title([_title_head(), ["brassica"]], "x" * 65, **IN_FARM)
        self.assertIn("title_invalid", str(ctx.exception))

    # --- the row's own numbering (side-2026-11-03-0049) ---------------------------------------

    def test_registrar_numbering_rewrites_its_title_and_never_its_msn_id(self) -> None:
        # registrar/address_nodes 4-2-1 as the 0027 investigation retitled it through the route
        # (W6): msn_id after rf.3-1-2, the title after rf.3-1-3. ARCHETYPE numbers both alike.
        head = ["4-2-1", "rf.3-1-2", "3-2-3-17", "rf.3-1-3", encode_label("demo_state")]
        for sandbox, msn in (("registrar", HOST), ("system", CLIENT), ("archetype", HOST)):
            with self.subTest(sandbox=sandbox, msn=msn):
                new_raw = rewrite_title([list(head), ["demo_state"]], "zz_retitled_place",
                                        sandbox=sandbox, msn_id=msn)
                self.assertEqual(new_raw[0][2], "3-2-3-17", "the msn_id cell was written")
                self.assertEqual(_changed(head, new_raw[0]), [4])
                self.assertEqual(decode_label(new_raw[0][4]), "zz_retitled_place")
                self.assertEqual(new_raw[1], ["zz_retitled_place"])

    def test_system_numbering_rewrites_its_title_and_never_its_coordinate(self) -> None:
        # rf.3-1-2 is coordinate in SYSTEM; the title is rf.3-1-5 (the host's msn_profile row
        # carries rf.3-1-3 msn_id, rf.3-1-5 title, rf.3-1-8 dns).
        for head in (
            ["4-3-1", "rf.3-1-2", COORDINATE, "rf.3-1-5", encode_label("brassica")],
            ["4-3-1", "rf.3-1-3", HOST, "rf.3-1-5", encode_label("brassica"), "rf.3-1-8", "example.org"],
        ):
            with self.subTest(head=head[1::2]):
                new_raw = rewrite_title([list(head), ["brassica"]], "kale", sandbox="system", msn_id=HOST)
                self.assertEqual(new_raw[0][2], head[2], "a cell other than the title was written")
                self.assertEqual(_changed(head, new_raw[0]), [4])
                self.assertEqual(decode_label(new_raw[0][4]), "kale")
                self.assertEqual(new_raw[1], ["kale"])

    def test_a_system_row_without_its_title_marker_is_refused(self) -> None:
        # rf.3-1-1 and rf.3-1-2 are utc and coordinate in SYSTEM numbering: this row has no title
        # to rewrite, whatever its rf.3-1-2 cell happens to hold.
        with self.assertRaises(ValueError) as ctx:
            rewrite_title([_title_head(), ["brassica"]], "kale", sandbox="system", msn_id=HOST)
        self.assertEqual(str(ctx.exception), "title_slot_missing")

    def test_farm_and_taxonomy_retitles_are_unchanged(self) -> None:
        # rf.3-1-2 IS the title in these two, so every byte is what the retitle always wrote.
        raw = [_title_head(), ["brassica", "aux_echo"], {"meta": "x"}]
        expected = [[*_title_head()[:4], encode_label("kale")], ["kale", "aux_echo"], {"meta": "x"}]
        for sandbox, msn in (("agnet", HOST), ("grantor", HOST), ("books", CLIENT), ("taxonomy", HOST)):
            with self.subTest(sandbox=sandbox, msn=msn):
                self.assertEqual(rewrite_title(raw, "kale", sandbox=sandbox, msn_id=msn), expected)

    def test_a_magnitude_spelling_the_title_marker_is_not_the_marker_in_any_numbering(self) -> None:
        head = ["4-2-1", "rf.3-1-2", "rf.3-1-3", "rf.3-1-3", encode_label("demo_state")]
        new_raw = rewrite_title([list(head), ["demo_state"]], "kale", sandbox="registrar", msn_id=HOST)
        self.assertEqual(_changed(head, new_raw[0]), [4])

    def test_only_the_cell_its_numbering_names_title_moves(self) -> None:
        # Every numbering, with every marker it defines in one head: exactly one cell moves, the
        # one after the marker that numbering names `title`.
        for namespace in sorted(fr.NAMESPACES):
            sandbox = f"numbered_{namespace}"
            with self.subTest(namespace=namespace), fr.instance_namespaces_isolated({(CLIENT, sandbox): namespace}):
                markers = sorted({fr.marker(namespace, name) for name in fr.fields(namespace)})
                head = ["4-1-1"]
                for index, marker in enumerate(markers):
                    head += [marker, f"cell_{index}"]
                new_raw = rewrite_title([list(head), ["old"]], "kale", sandbox=sandbox, msn_id=CLIENT)
                self.assertEqual(_changed(head, new_raw[0]), [head.index(fr.marker(namespace, "title")) + 1])


if __name__ == "__main__":
    unittest.main()
