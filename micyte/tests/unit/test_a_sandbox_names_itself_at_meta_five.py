"""A sandbox's own node is meta's fifth child, its channel's the sixth (2026-11-24).

The operator: *"under meta have a 5th node for the sandbox, denoting a datum with the
sandbox's title, glyph, `1-1-5`. Make that canonical so that less code is needed to build
things 'One-Off' and are more deterministic by looking for expected conventions of datum
structure like this. Similarly have `1-1-6` be the node for a channel."* And: *"the hover
should show a lens of the nominal human-readable snake text by simply showing the same text
but eliminating underscores for spaces and capitalizing each word."*

What these hold:

* a seeded tree that names itself has the node at meta's fifth ordinal, found by ORDINAL,
  titled as given (not slugged) and wearing its glyph; a channel's sits at the sixth, and
  asking for the channel's node on a tree with none answers the sandbox's;
* a channel's node without the sandbox's is refused, and a tree that names nothing has
  neither;
* both are branch roots: neither is mistaken for a document, a source or an artifact;
* a node defined twice is refused, not silently given a second definition row;
* the lens: underscores to spaces, each word's first letter capitalised, the rest kept.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from micyte.agro.doc_lib import LclBuilder
from micyte.core import instance_baseline as baseline
from micyte.core.datum_ops import local_domain as ld
from micyte.core.datum_ops import local_domain_convention as ldc

EVERY_GLYPH = frozenset({*ld.CANONICAL_GLYPHS, *ld.STRUCTURAL_GLYPHS.values(),
                         *ldc.CLASS_GLYPHS.values()})


def _log(**named):
    return ld.read_log(SimpleNamespace(rows=tuple(baseline.seeded_local_domain_rows(
        "farm", wear_from=EVERY_GLYPH, **named))))


def _worn(log, node: str) -> str:
    return str(log.entries[log.icon_of(node)].label) if log.icon_of(node) else ""


class TheSandboxsOwnNode(unittest.TestCase):
    def test_it_is_meta_five_titled_and_dressed(self) -> None:
        log = _log(identity=("HandyWork", ld.DEFAULT_GLYPH))
        node = f"{log.meta_root}-{ld.SANDBOX_IDENTITY_ORDINAL}"
        self.assertEqual(log.sandbox_node, node)
        self.assertEqual(log.identity().node, node)
        self.assertEqual(log.identity().label, "HandyWork", "a title, not the slug handywork")
        self.assertEqual(_worn(log, node), ld.DEFAULT_GLYPH)
        self.assertEqual(log.channel_node, "")
        self.assertEqual(log.identity(channel=True).node, node,
                         "a tree publishing no channel answers for the sandbox")
        self.assertTrue(log.is_identity(node))

    def test_a_channels_node_is_meta_six(self) -> None:
        log = _log(identity=("HandyWork", ld.DEFAULT_GLYPH),
                   channel=("HandyWork Open", ld.DEFAULT_GLYPH))
        node = f"{log.meta_root}-{ld.CHANNEL_IDENTITY_ORDINAL}"
        self.assertEqual((log.channel_node, log.identity(channel=True).label),
                         (node, "HandyWork Open"))
        self.assertTrue(log.is_identity(node))
        self.assertEqual(log.identity().node, log.sandbox_node)

    def test_a_channel_needs_the_sandbox_beside_it(self) -> None:
        with self.assertRaises(ValueError):
            _log(channel=("Open", ld.DEFAULT_GLYPH))

    def test_a_tree_that_names_nothing_has_neither(self) -> None:
        log = _log()
        self.assertEqual((log.sandbox_node, log.channel_node), ("", ""))
        self.assertIsNone(log.identity())
        self.assertFalse(log.is_identity(""))

    def test_they_are_branch_roots_not_documents(self) -> None:
        log = _log(identity=("Farm", ld.DEFAULT_GLYPH), channel=("Farm", ld.DEFAULT_GLYPH))
        for node in (log.sandbox_node, log.channel_node):
            self.assertIn(node, log.branch_roots())
            self.assertFalse(log.is_document_node(node))
            self.assertTrue(log.is_structural(node))


class ANodeIsDefinedOnce(unittest.TestCase):
    def test_a_second_definition_is_refused(self) -> None:
        log = _log(identity=("Farm", ld.DEFAULT_GLYPH))
        builder = LclBuilder(baseline.seeded_local_domain_rows(
            "farm", wear_from=EVERY_GLYPH, identity=("Farm", ld.DEFAULT_GLYPH)))
        with self.assertRaises(ValueError):
            builder.define(log.sandbox_node, "Another")


class TheLens(unittest.TestCase):
    def test_a_label_as_a_person_reads_it(self) -> None:
        for label, read in (("lawn_care", "Lawn Care"), ("pressure_washing", "Pressure Washing"),
                            ("HVAC", "HVAC"), ("job", "Job"), ("house_siding", "House Siding"),
                            ("a__b", "A B"), ("_x_", "X"), ("", "")):
            with self.subTest(label=label):
                self.assertEqual(ld.lens(label), read)


if __name__ == "__main__":
    unittest.main()
