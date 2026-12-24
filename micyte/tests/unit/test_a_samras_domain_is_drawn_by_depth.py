"""A SAMRAS domain, drawn by depth: the structure, and every profile the sandbox holds for a node.

TASK-2026-11-19-003. The operator, 2026-11-19, on the TXA domain: the isolated sandbox "keeps
rudimentary entries in a singular datum doc for scientific title, common name, TXA_id etc. then
in other separate datum docs profiles are constructed by type, so like plantae profiles then
denote the information that is not contained already for nodes."

What these pin:

* the face is the structure's nodes, compact, with titles from the defining document;
* a profile document is FOUND by its rows leading with ``txa_id`` — a type nobody named in code
  (``cultivar_entry``) and a document that declares no archetype both appear;
* the local domain and a second title sheet are never read as profiles, though their rows lead
  with the same marker (in the taxonomy sandbox ``rf.3-1-1`` is ``txa_id`` everywhere);
* a slot (``lcl_id``) reads as the slot's title;
* only a document that DEFINES a structure gets the face.
"""

from __future__ import annotations

import unittest

from micyte.core.datum_documents import AuthoritativeDatumDocument, AuthoritativeDatumDocumentRow
from micyte.core.datum_ops.samras_deps import build_magnitude_bitstream
from micyte.tools._samras_domain import build_samras_domain, profile_documents

SANDBOX = "taxonomy"


def _bits(text: str, width: int = 512) -> str:
    return "".join(format(ord(c), "08b") for c in text).ljust(width, "0")


def _doc(name: str, rows: list, metadata: dict | None = None) -> AuthoritativeDatumDocument:
    return AuthoritativeDatumDocument(
        document_id=f"lv.3-2-3.{SANDBOX}.{name}." + "a" * 64,
        source_kind="sandbox_source",
        document_name=f"{name}.json",
        relative_path="x",
        canonical_name=name,
        document_metadata=metadata,
        rows=tuple(AuthoritativeDatumDocumentRow(datum_address=r[0][0], raw=r) for r in rows),
    )


def _titled(addr: str, node: str, title: str) -> list:
    return [[addr, "rf.3-1-1", node, "rf.3-1-2", _bits(title)], [title]]


def _world() -> dict[str, AuthoritativeDatumDocument]:
    magnitude = build_magnitude_bitstream({"1-1", "1-2", "1-1-1", "1-1-2"})
    anchor = _doc("anchor", [[["1-1-1", "0-0-5", magnitude], ["txa-SAMRAS"]]])
    txa = _doc("txa", [_titled("4-2-1", "1", "cytota"), _titled("4-2-2", "1-1", "plantae"),
                       _titled("4-2-3", "1-2", "fungi"), _titled("4-2-4", "1-1-1", "ocimum")])
    registry = _doc("txa_registry", [_titled("4-2-1", "1", "cytota"),
                                     _titled("4-2-2", "1-1", "plantae")],
                    {"note": "a second title sheet"})
    local = _doc("lcl_domain", [_titled("4-3-1", "1", "local_domain"),
                                _titled("4-3-2", "1-1-4-1", "photo_of_basil")],
                 {"archetype": "local_domain_log"})
    crops = _doc("1-1-2-3", [
        [["4-1-1"]],
        [["4-3-1", "rf.3-1-1", "1-1-1", "rf.3-1-2", _bits("ocimum_basilicum"),
          "rf.3-1-5", "1-1-4-1"], ["ocimum_basilicum"]],
        # a taxon the structure does not denote: counted, not placed
        [["4-3-2", "rf.3-1-1", "9-9", "rf.3-1-2", _bits("nowhere")], ["nowhere"]],
    ], {"archetype": "plantae_entry", "collection": "Crops"})
    cultivars = _doc("cultivars", [
        [["4-3-1", "rf.3-1-1", "1-1-1", "rf.3-1-2", _bits("genovese"),
          "rf.3-1-7", _bits("large leaf", 128)], ["genovese"]],
    ], {"archetype": "cultivar_entry"})
    seasons = _doc("seasons", [
        [["4-3-1", "rf.3-1-1", "1-2", "rf.3-1-5", "1-1-4-1", "rf.3-1-7", _bits("12", 136)],
         ["fungi.substrate"]],
    ], {"derivation": "a seed"})
    glyph = _doc("1-1-1-1", [[["5-1-1", "rf.4-1-1", "0-0"], ["point"]]], {"archetype": "svg_glyph"})
    return {d.canonical_name: d for d in (anchor, txa, registry, local, crops, cultivars, seasons, glyph)}


class TheFaceIsTheStructure(unittest.TestCase):
    def setUp(self) -> None:
        self.world = _world()
        self.docs = list(self.world.values())
        self.face = build_samras_domain(self.docs, sandbox=SANDBOX, document=self.world["txa"])

    def test_nodes_are_compact_and_titled_by_the_defining_document(self) -> None:
        self.assertEqual(self.face["container"], "samras_domain")
        self.assertEqual(self.face["structure"], "txa")
        self.assertEqual(self.face["nodes"], [
            ["1", "cytota", 2], ["1-1", "plantae", 2], ["1-1-1", "ocimum", 0],
            ["1-1-2", "", 0], ["1-2", "fungi", 0]])
        self.assertEqual(self.face["roots"], ["1"])
        self.assertEqual((self.face["denoted_count"], self.face["defined_count"]), (5, 4))

    def test_a_node_no_row_defines_is_listed(self) -> None:
        """What a surface asks before it offers to retitle a node: is there a row to rewrite."""
        self.assertEqual(self.face["undefined"], ["1-1-2"])

    def test_a_node_defined_without_a_title_is_not_listed(self) -> None:
        """An empty title cannot stand for "undefined": a row may define its node and title
        nothing. Both nodes read "" in the face, and only one of them has no row."""
        rows = [list(row.raw) for row in self.world["txa"].rows]
        rows.append([["4-1-1", "rf.3-1-1", "1-1-2"], [""]])
        txa = _doc("txa", rows)
        docs = [txa if d.canonical_name == "txa" else d for d in self.docs]

        face = build_samras_domain(docs, sandbox=SANDBOX, document=txa)

        self.assertIn(["1-1-2", "", 0], face["nodes"])
        self.assertEqual(face["undefined"], [])
        self.assertEqual((face["denoted_count"], face["defined_count"]), (5, 5))

    def test_the_face_does_not_say_who_may_edit(self) -> None:
        """The builder draws the same structure for a surface that only reads. Whether a
        title may be edited is said by the surface that is able to write it."""
        self.assertNotIn("can_edit", self.face)

    def test_profiles_are_found_by_the_id_their_rows_lead_with(self) -> None:
        self.assertEqual([(t["label"], t["entries"], t["placed"]) for t in self.face["types"]],
                         [("Crops", 2, 1), ("Cultivars", 1, 1), ("Seasons", 1, 1)])
        basil = self.face["profiles"]["1-1-1"]
        self.assertEqual([p["type"] for p in basil], ["Crops", "Cultivars"])
        self.assertEqual(self.face["profiled_count"], 2)

    def test_a_type_nobody_named_in_code_appears(self) -> None:
        cultivar = next(p for p in self.face["profiles"]["1-1-1"] if p["type"] == "Cultivars")
        self.assertEqual(cultivar["label"], "genovese")
        self.assertIn({"label": "nominal", "value": "large leaf"}, cultivar["fields"])

    def test_a_slot_reads_as_its_title(self) -> None:
        crop = next(p for p in self.face["profiles"]["1-1-1"] if p["type"] == "Crops")
        self.assertEqual(crop["fields"], [{"label": "title", "value": "ocimum_basilicum"},
                                          {"label": "lcl id", "value": "photo_of_basil"}])

    def test_the_local_domain_and_a_title_sheet_are_never_profiles(self) -> None:
        found = profile_documents(self.docs, sandbox=SANDBOX, structure="txa",
                                  anchor=self.world["anchor"], defining=self.world["txa"])
        self.assertEqual([d.canonical_name for d in found], ["1-1-2-3", "cultivars", "seasons"])


class OnlyADefiningDocumentGetsTheFace(unittest.TestCase):
    def test_every_other_document_answers_none(self) -> None:
        world = _world()
        docs = list(world.values())
        for name in ("lcl_domain", "txa_registry", "1-1-2-3", "anchor", "1-1-1-1"):
            with self.subTest(name=name):
                self.assertIsNone(build_samras_domain(docs, sandbox=SANDBOX, document=world[name]))


if __name__ == "__main__":
    unittest.main()
