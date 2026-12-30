"""A channel may hold a tree of taxa and nothing else: the ``taxa`` tab kind.

A sandbox that holds the ``txa`` tree declares a channel whose one tab is the tree, drawn by
the Almanac's browser from the Almanac's own dataset. Such a channel has no members tab, so
it has no roster and nothing to join; the only profiles it serves are the ones a taxon
carries, and the only photographs its artifact route answers for are the ones those profiles
name.

What these hold:

* a channel of one taxa tab is a whole declaration and reads back as its spec; an unknown
  kind is still refused;
* the tab's section is the dataset as `taxonomy_browser.build_dataset` gave it, with one
  address per photograph a profile names and the store has filed, and no other;
* `shown_artifacts` is exactly the profiles' slots, so no other file of the sandbox is served;
* a sandbox that is not the one the Almanac reads says so, and so does a tree that cannot be
  read, without failing the session.

Synthetic instances only: county 9 is a fixture.
"""

from __future__ import annotations

import contextlib
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from micyte.adapters.sql import open_mos_store
from micyte.agro.doc_lib import _make_new_doc, _row
from micyte.channels import CHANNEL_REGISTRY
from micyte.channels import declared as dc
from micyte.channels import get as get_channel
from micyte.channels.declared import (
    CHANNEL_PROFILE,
    MEMBERS,
    TAB_KINDS,
    TAXA,
    ChannelSpec,
    TabSpec,
    build_session,
    channel_profile_rows,
    read_channel_profile,
    register_declared,
    shown_artifacts,
)
from micyte.core.datum_ops import field_registry as fr
from micyte.tools import taxonomy_browser as tb

TENANT = "fnd"
MSN = "3-2-3-9-1"

_CLAIMS = contextlib.ExitStack()


def setUpModule() -> None:
    _CLAIMS.enter_context(fr.instance_namespaces_isolated())


def tearDownModule() -> None:
    _CLAIMS.close()


def spec(**over) -> ChannelSpec:
    fields = dict(channel_id="taxa_test", label="Taxonomy", access="open",
                  channel_type="subject_network", summary="Every taxon the registry holds.",
                  tabs=(TabSpec("taxa", TAXA, "Taxa"),))
    fields.update(over)
    return ChannelSpec(**fields)


#: What the Almanac would hand back: three taxa, two with a profile, one profile's slot
#: never filed.
DATASET = {
    "schema": tb.SCHEMA, "count": 3, "roots": ["1"],
    "nodes": [{"id": "1", "p": "", "d": 0, "name": "Dog", "rank": "genus", "rs": "inferred",
               "c": 2, "x": 1, "xn": "Canis Canidae"},
              {"id": "1-1", "p": "1", "d": 1, "name": "Grey wolf", "rank": "species",
               "rs": "inferred", "c": 0, "xr": "1", "xn": "Canis Canidae.lupus"},
              {"id": "1-2", "p": "1", "d": 1, "name": "Coyote", "rank": "species",
               "rs": "inferred", "c": 0, "xr": "1"}],
    "profiles": {"1-1": {"animalia": {"name": "Grey wolf", "lcl_id": "1-1-4-1-7",
                                      "collection": "1-1-2-4"}},
                 "1-2": {"animalia": {"name": "Coyote", "lcl_id": "1-1-4-1-8",
                                      "collection": "1-1-2-4"}}},
}
FILED = {"1-1-4-1-7": {"document_id": "art.x.7", "version_hash": "sha256:" + "ab" * 32},
         "1-1-4-1-2": {"document_id": "art.x.2", "version_hash": "sha256:" + "cd" * 32}}


class ADeclarationOfOneTaxaTab(unittest.TestCase):
    def test_it_is_whole_and_names_no_subject(self) -> None:
        self.assertEqual(spec().problems(), [])
        self.assertIs(TAB_KINDS[TAXA], False)

    def test_it_reads_back_as_its_spec_in_each_numbering(self) -> None:
        for namespace in (fr.REGISTRAR, fr.TAXONOMY):
            with self.subTest(namespace=namespace):
                rows = [_row(a, r) for a, r in channel_profile_rows(spec(), msn_id=MSN,
                                                                     namespace=namespace)]
                held = _make_new_doc(CHANNEL_PROFILE, rows, metadata={}, sandbox=tb.SANDBOX,
                                     msn_id=MSN)[0]
                self.assertEqual(read_channel_profile(held, namespace=namespace), (spec(), []))

    def test_it_may_name_the_node_whose_glyph_its_button_wears(self) -> None:
        self.assertEqual(spec(tabs=(TabSpec("taxa", TAXA, "Taxa", "1-1-1-4"),)).problems(), [])

    def test_an_unknown_kind_is_still_refused(self) -> None:
        said = " ".join(spec(tabs=(TabSpec("tree", "tree", "Tree"),)).problems())
        self.assertIn("expected one of", said)

    def test_it_has_no_members_tab_so_it_holds_no_roster(self) -> None:
        self.assertFalse(any(tab.kind == MEMBERS for tab in spec().tabs))


class _Declared(unittest.TestCase):
    sandbox = tb.SANDBOX

    def setUp(self) -> None:
        tmp = self.enterContext(TemporaryDirectory())
        self.db = Path(tmp) / "mos.sqlite3"
        self.store = open_mos_store(self.db)
        self.enterContext(mock.patch.dict(CHANNEL_REGISTRY))
        self.enterContext(mock.patch.dict(fr.NAMESPACE_BY_SANDBOX))
        fr.register_instance_namespace(MSN, self.sandbox, fr.TAXONOMY, source="this test")
        rows = [_row(a, r) for a, r in channel_profile_rows(spec(), msn_id=MSN,
                                                             namespace=fr.TAXONOMY)]
        self.store.create_document_rows(tenant_id=TENANT, document=_make_new_doc(
            CHANNEL_PROFILE, rows, metadata={}, sandbox=self.sandbox, msn_id=MSN)[0])
        self.assertEqual(register_declared(self.db), [f"{self.sandbox}: registered 'taxa_test'"])
        self.channel = get_channel("taxa_test")
        self.enterContext(mock.patch.object(dc._World, "filed", lambda world: dict(FILED)))
        dc._SESSIONS.clear()
        dc._SHOWN.clear()

    def session(self) -> dict:
        return build_session(self.channel, self.db, query={})


class TheSectionIsTheAlmanacsDataset(_Declared):
    def setUp(self) -> None:
        super().setUp()
        self.built = self.enterContext(mock.patch.object(
            tb, "build_dataset", return_value={**DATASET, "nodes": list(DATASET["nodes"])}))

    def test_the_tab_carries_the_dataset_as_it_was_built(self) -> None:
        section = self.session()["sections"]["taxa"]
        self.assertEqual(section["kind"], TAXA)
        self.assertEqual(section["label"], "Taxa")
        self.assertEqual(section["dataset"], DATASET)

    def test_the_dataset_is_asked_for_the_channels_own_host(self) -> None:
        self.session()
        self.assertEqual(self.built.call_args.kwargs["msn"], MSN)

    def test_a_photograph_has_an_address_only_where_a_profile_names_it_and_it_is_filed(self) -> None:
        photos = self.session()["sections"]["taxa"]["photos"]
        # 1-1-4-1-7: named and filed. 1-1-4-1-8: named, never filed. 1-1-4-1-2: filed, unnamed.
        self.assertEqual(list(photos), ["1-1-4-1-7"])
        self.assertTrue(photos["1-1-4-1-7"].startswith("/__channel/taxa_test/artifact/1-1-4-1-7"))

    def test_the_session_is_a_declared_one_with_one_tab_and_no_error(self) -> None:
        payload = self.session()
        self.assertNotIn("error", payload)
        self.assertEqual(payload["active_tab"], "taxa")
        self.assertEqual(payload["channel"]["tabs"], ["taxa"])
        self.assertEqual(payload["channel"]["access"], "open")
        self.assertNotIn("finder", payload)                 # the search over members: none

    def test_the_session_has_the_keys_the_viewer_is_handed(self) -> None:
        # The browser test of this tab draws a session written out by hand
        # (fnd_app/tests/e2e/test_the_view_attached_where_taxa_interbreed.py); these are the
        # keys it copies, so a key renamed here fails here and not silently there.
        payload = self.session()
        self.assertEqual(sorted(payload), ["active_tab", "channel", "container", "icons",
                                           "schema", "search", "sections"])
        self.assertEqual(payload["container"], "channel_session")
        self.assertEqual(payload["schema"], "mycite.v2.channel.declared.session.v1")
        self.assertEqual(payload["channel"], {
            "channel_id": "taxa_test", "label": "Taxonomy", "access": "open",
            "summary": "Every taxon the registry holds.", "channel_type": "subject_network",
            "tabs": ["taxa"],
            "tab_specs": [{"id": "taxa", "kind": "taxa", "label": "Taxa", "subject": ""}]})
        self.assertEqual(sorted(payload["sections"]["taxa"]), ["dataset", "kind", "label", "photos"])

    def test_a_tree_that_cannot_be_read_says_so(self) -> None:
        self.built.side_effect = LookupError("the taxonomy datum is unavailable")
        section = self.session()["sections"]["taxa"]
        self.assertEqual(section["note"], "the taxonomy datum is unavailable")
        self.assertNotIn("dataset", section)


class OnlyTheProfilesPhotographsAreServed(_Declared):
    def test_shown_is_exactly_the_slots_the_profiles_name(self) -> None:
        profiles = {taxon: profile["animalia"] for taxon, profile in DATASET["profiles"].items()}
        with mock.patch.object(tb, "taxon_profiles", return_value=profiles) as asked:
            self.assertEqual(shown_artifacts(self.channel, self.db),
                             frozenset({"1-1-4-1-7", "1-1-4-1-8"}))
        self.assertEqual(asked.call_args.kwargs["msn"], MSN)

    def test_with_no_profile_nothing_is_served(self) -> None:
        with mock.patch.object(tb, "taxon_profiles", return_value={}):
            self.assertEqual(shown_artifacts(self.channel, self.db), frozenset())


class ASandboxThatIsNotTheTaxonomy(_Declared):
    sandbox = "test_channel"

    def test_its_taxa_tab_says_it_has_no_tree_and_builds_nothing(self) -> None:
        with mock.patch.object(tb, "build_dataset") as built:
            section = self.session()["sections"]["taxa"]
        built.assert_not_called()
        self.assertEqual(section["note"], "test_channel holds no taxa to draw.")

    def test_and_serves_no_photograph(self) -> None:
        with mock.patch.object(tb, "taxon_profiles") as asked:
            self.assertEqual(shown_artifacts(self.channel, self.db), frozenset())
        asked.assert_not_called()


class WhatTheTreeSaysToAReaderThatDrawsNothing(unittest.TestCase):
    """`taxonomy_browser.outline`: the dataset in words, for a page with no script."""

    DATA = {
        "count": 7,
        "nodes": [{"id": "1", "name": "Dog", "xn": "Canis Canidae", "x": 1},
                  {"id": "1-1", "name": "Grey wolf", "sci": "canis_lupus",
                   "xn": "Canis Canidae.lupus"},
                  {"id": "1-2", "name": "Domestic dog", "sci": "canis_familiaris"},
                  {"id": "1-2-1", "name": "Alpine"},
                  {"id": "1-2-1-1", "name": "Saint Bernard"},
                  {"id": "1-2-2", "name": "Akita"},
                  {"id": "2", "name": "Fox", "x": 1}],
        "profiles": {"1-1": {}, "1-2-1-1": {}},
        "attached": {"2": [], "1": [{"of": "", "g": "", "ids": ["1-2", "1-1", "9-9"]},
                                    {"of": "1-2", "g": "1-2-1", "ids": ["1-2-1-1"]},
                                    {"of": "1-2", "g": "", "ids": ["1-2-2"]},
                                    {"of": "1-2", "g": "1-2-9", "ids": []}],
                     "7": [{"of": "", "g": "", "ids": ["1-1"]}]},
    }

    def test_it_counts_and_names_each_group_with_the_parts_of_its_view(self) -> None:
        said = tb.outline(self.DATA)
        self.assertEqual((said["count"], said["profiles"]), (7, 2))
        self.assertEqual([group["name"] for group in said["groups"]], ["Dog", "Fox"])
        dog = said["groups"][0]
        self.assertEqual((dog["id"], dog["written"]), ("1", "Canis Canidae"))
        self.assertEqual(dog["parts"], [
            {"title": "", "of": "", "taxa": [
                {"id": "1-2", "name": "Domestic dog", "written": "canis_familiaris"},
                {"id": "1-1", "name": "Grey wolf", "written": "Canis Canidae.lupus"}]},
            {"title": "Alpine", "of": "Domestic dog", "taxa": [
                {"id": "1-2-1-1", "name": "Saint Bernard", "written": ""}]},
            {"title": "", "of": "Domestic dog", "taxa": [
                {"id": "1-2-2", "name": "Akita", "written": ""}]}])

    def test_a_taxon_the_dataset_does_not_hold_is_not_named(self) -> None:
        said = tb.outline(self.DATA)
        self.assertNotIn("7", [group["id"] for group in said["groups"]])   # a group not in nodes
        self.assertNotIn("9-9", [taxon["id"] for group in said["groups"]
                                 for part in group["parts"] for taxon in part["taxa"]])

    def test_a_dataset_with_nothing_marked_has_no_group(self) -> None:
        self.assertEqual(tb.outline({"nodes": [{"id": "1", "name": "Dog"}], "profiles": {}}),
                         {"count": 1, "profiles": 0, "groups": []})


if __name__ == "__main__":
    unittest.main()
