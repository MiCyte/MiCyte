"""A pin that is behind its document is an update on offer, never a fault.

A document one sandbox offers stays its owner's to edit. A reader pins the version it
took — in a row of its ``sources`` manifest, or on its local domain's sources branch —
and that pin moves only when the reader takes the update. So when the owner edits, the
one thing that changes for the reader is that it is TOLD:

* a behind pin resolves ``stale``, carries ``has_update``, and is counted under
  ``updates`` — apart from the open conditions (``missing``, ``unverifiable``), which
  are rows that describe no checkable document;
* ``versions=True`` says so without hashing anything: a datum-document pin is compared
  with the version the document's own id carries, so a surface drawn on every request
  can afford to say it;
* a pin written on the tree NAMES ITS OWNER, and is compared with that owner's document
  — two instances may each hold a sandbox of the same name and a document of the same
  name in it;
* a writer that takes the update finds the document by the reader's rule
  (:func:`source_locator`), or it moves the pin to a different document than the one
  the reader was told about.

Fixture instances only.
"""

from __future__ import annotations

import dataclasses
import unittest

from micyte.agro.doc_lib import _finalize, _make_new_doc, _row
from micyte.core import instance_baseline as baseline
from micyte.core.sources import (
    FRESH,
    MISSING,
    ORIGIN_EXTERNAL,
    ORIGIN_INTERNAL,
    ORIGIN_OWN,
    PINNED_IN_LOG,
    SOURCE_OPEN,
    SOURCE_UPDATES,
    STALE,
    UNVERIFIABLE,
    local_domain_pins,
    origin_of,
    resolve_sources,
    source_locator,
)

READER = "3-2-3-17-99-1-1-1-1-1"
OWNER = "3-2-3-17-99-1-1-1-1-2"
SANDBOX = "test_farm"
BEHIND = "0" * 64


def _doc(msn: str, sandbox: str, name: str, rows: list):
    return _make_new_doc(name, rows, metadata={}, sandbox=sandbox, msn_id=msn)[0]


def _version(document) -> str:
    return str(document.document_id).rsplit(".", 1)[-1]


def _offered(msn: str = OWNER, words: str = "the owner's"):
    return _doc(msn, "library", "anchor", [_row("1-1-1", [["1-1-1", "0-0-3", "01"], [words]])])


def _log(digest: str):
    """The reader's local domain, pinning ``<OWNER>/library/anchor`` on its sources branch."""
    rows = baseline.seeded_local_domain_rows(
        "farm", sources=((f"{OWNER}.library_anchor", digest),))
    return _doc(READER, SANDBOX, "lcl_domain", list(rows))


def _manifest(*pins: tuple[str, str]):
    """The reader's manifest: one row per ``(declared name, pinned hash)``."""
    rows = [_row("4-9-1", [["4-9-1", "rf.3-1-3", "sources"], ["sources"]])]
    for index, (declared, digest) in enumerate(pins, start=1):
        address = f"4-1-{index}"
        cells = [address, "rf.3-1-3", declared]
        if digest:
            cells += ["rf.3-1-12", f"sha256:{digest}"]
        rows.append(_row(address, [[*cells, "rf.3-1-14", "datum_document"], [declared]]))
    return _doc(READER, SANDBOX, "sources", rows)


class ABehindPinIsAnUpdate(unittest.TestCase):
    def test_the_vocabulary_keeps_an_update_apart_from_an_open_condition(self) -> None:
        self.assertEqual(SOURCE_UPDATES, (STALE,))
        self.assertEqual(set(SOURCE_OPEN), {MISSING, UNVERIFIABLE})

    def test_a_behind_manifest_row_is_counted_as_an_update_and_nothing_else(self) -> None:
        held = _doc(READER, "library", "lexicon",
                    [_row("1-1-1", [["1-1-1", "0-0-3", "01"], ["a word"]])])
        documents = [held, _manifest(
            ("library_lexicon", BEHIND), ("library_gone", BEHIND), ("library_lexicon", ""))]
        out = resolve_sources(documents, sandbox=SANDBOX, msn=READER, verify=True)

        self.assertEqual([r.status for r in out.sources], [STALE, MISSING, UNVERIFIABLE])
        [update] = out.updates
        self.assertTrue(update.has_update)
        self.assertIn("update is available", update.detail)
        self.assertEqual([r.status for r in out.open_conditions], [MISSING, UNVERIFIABLE])
        self.assertFalse(any(r.has_update for r in out.open_conditions))
        self.assertEqual(out.coverage()["updates"], 1)
        self.assertFalse(hasattr(out, "faults"), "a behind pin was never a fault")

    def test_the_owner_editing_is_what_raises_it_and_the_pin_does_not_move(self) -> None:
        offered = _offered()
        log = _log(_version(offered))
        before = resolve_sources([offered, log], sandbox=SANDBOX, msn=READER, versions=True)
        self.assertEqual([r.status for r in before.sources], [FRESH])
        self.assertEqual(before.updates, ())

        edited, _ = _finalize(dataclasses.replace(offered, rows=(*offered.rows, _row(
            "1-1-2", [["1-1-2", "0-0-3", "02"], ["one more"]]))), "anchor")
        after = resolve_sources([edited, log], sandbox=SANDBOX, msn=READER, versions=True)

        [update] = after.updates
        self.assertEqual(update.row.recorded_hash, _version(offered),
                         "the pin is the record of the version the reader took")
        self.assertEqual((update.row.pinned_in, update.row.slot), (PINNED_IN_LOG, "1-1-3-1"))
        self.assertIn(_version(edited)[:8], update.detail)

    def test_versions_is_what_tells_and_it_is_off_unless_asked_for(self) -> None:
        documents = [_offered(), _log(BEHIND)]
        declared = resolve_sources(documents, sandbox=SANDBOX, msn=READER)
        self.assertEqual(declared.updates, (),
                         "declared and present is all an unverified read claims")
        self.assertEqual(
            len(resolve_sources(documents, sandbox=SANDBOX, msn=READER, versions=True).updates),
            1)


class ALogPinNamesItsOwner(unittest.TestCase):
    def test_it_is_compared_with_the_owners_document_not_a_namesake(self) -> None:
        offered = _offered()
        own = _offered(READER, "the reader's own")
        log = _log(_version(own))
        # Keyed on (sandbox, name) alone, whichever is listed last would answer.
        for documents in ([own, offered, log], [offered, own, log]):
            with self.subTest(last=str(documents[1].document_id).split(".")[1]):
                out = resolve_sources(documents, sandbox=SANDBOX, msn=READER, versions=True)
                [resolved] = out.sources
                self.assertTrue(resolved.has_update)
                self.assertIn(_version(offered)[:8], resolved.detail)

    def test_a_writer_finds_the_same_document_the_reader_judged(self) -> None:
        offered = _offered()
        own = _offered(READER, "the reader's own")
        log = _log(BEHIND)
        [pin] = local_domain_pins(log, sandboxes={"library", SANDBOX})
        for documents in ([own, offered, log], [offered, own, log]):
            with self.subTest(last=str(documents[1].document_id).split(".")[1]):
                found = source_locator(documents)(pin, SANDBOX)
                self.assertEqual(str(found.document_id), str(offered.document_id))

    def test_another_instances_document_is_external_whatever_its_sandbox_is_called(self) -> None:
        [pin] = local_domain_pins(_log(BEHIND), sandboxes={"library", SANDBOX})
        here = ("library", SANDBOX)
        self.assertEqual(
            origin_of(pin, sandbox=SANDBOX, instance_sandboxes=here, msn=READER),
            ORIGIN_EXTERNAL)
        self.assertEqual(
            origin_of(pin, sandbox=SANDBOX, instance_sandboxes=here, msn=OWNER),
            ORIGIN_INTERNAL, "the owner reading its own instance's document")
        self.assertEqual(
            origin_of(pin, sandbox="library", instance_sandboxes=here, msn=OWNER),
            ORIGIN_OWN)
        self.assertEqual(
            origin_of(pin, sandbox=SANDBOX, instance_sandboxes=here), ORIGIN_INTERNAL,
            "without the asker's instance, the name is all there is to go on")


if __name__ == "__main__":
    unittest.main()
