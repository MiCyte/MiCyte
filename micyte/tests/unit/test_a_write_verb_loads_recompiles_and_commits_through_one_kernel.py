"""What every write verb does around its own rows is written once (`micyte.engine.write_kernel`).

A verb that changes a sandbox reads its documents, changes some rows, and commits. The rows
are the verb's. These are the rules for the rest, each of which was once learned by a verb
that broke it:

* **the load** reads ONE sandbox, keyed by short name. No sandbox is assumed. A name several
  instances hold is refused until the msn says whose, never merged. The anchor answers to
  ``anchor`` whatever it is called, and the local domain to both of its names. A document
  the verb needs and the sandbox lacks is refused by name.
* **the numbering** a sandbox speaks is asked of its ANCHOR before the field registry. The
  registry answers from claims held in the process; an anchor made from the base says which
  numbering it is by what it holds, so the load tells the registry, and a claim that
  contradicts it stops the write. Any other sandbox is the registry's to answer, asked for
  the instance the documents were loaded from: never for whoever is in scope.
* **the anchor** is recompiled by finding the magnitude's row BY ITS LABEL, only that row
  moves, and the result keeps the document's own name. An anchor with no such row is refused.
* **the commit** is one transaction for every document of the write: all of them or none.
* **what a tree can spare** is what leaves an anchor that denotes exactly the nodes kept:
  the last of its siblings, never one with a later sibling or with children that stay.
* **the title the tree gives a node** is its definition row's own, in whichever family the
  row lives in.
* **the typed confirmation** is trimmed and case-insensitive, asks for the first name that is
  not blank, and asks for the SIZE of a selection of several.

The store is one the package makes itself (``init``), so the anchor is the base's: its
local-domain magnitude sits at ``1-1-4``, beside two other magnitudes the recompile must
leave alone. No instance's documents are read and no party's msn is named.
"""

from __future__ import annotations

import contextlib
import dataclasses
import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from micyte.adapters.sql.datum_store import AmbiguousSandboxError
from micyte.agro.doc_lib import _finalize, _make_new_doc
from micyte.core import msl
from micyte.core.datum_documents import AuthoritativeDatumDocumentRow
from micyte.core.datum_ops import field_registry as fr
from micyte.core.datum_ops.labels import encode_label_bits
from micyte.core.datum_ops.samras_deps import discover_samras_structures
from micyte.core.document_naming import parse_canonical_document_id
from micyte.core.instance_scope import use_instance
from micyte.core.mss.invariants import InvariantRefused
from micyte.core.structures.samras.codec import decode_canonical_bitstream
from micyte.core.structures.samras.validation import InvalidSamrasStructure
from micyte.engine import Engine, provision, write_kernel
from micyte.ports.datum_store import AuthoritativeDatumDocumentRequest

TENANT = "fnd"
HOME = provision.UNREGISTERED_MSN
#: A second instance kept in the same store. A fixture: no party holds it.
OTHER = "3-2-3-17-99-1-1-1-1-1"
TITLE = "rf.3-1-3"
MAGNITUDE = "1-1-4"          # where the base keeps the local domain's magnitude


#: What this file's tests claim in the process's field registry, undone when it is done.
_CLAIMS = contextlib.ExitStack()


def setUpModule() -> None:
    """What a test tells the field registry is told to the process: a store made here says
    which numbering each of its sandboxes speaks. It is kept to this file's tests."""
    from micyte.core.datum_ops import field_registry

    _CLAIMS.enter_context(field_registry.instance_namespaces_isolated())


def tearDownModule() -> None:
    _CLAIMS.close()


def _titled(index: int, title: str) -> AuthoritativeDatumDocumentRow:
    address = f"4-1-{index}"
    return AuthoritativeDatumDocumentRow(
        datum_address=address, raw=[[address, TITLE, encode_label_bits(title)]])


def _document(name: str, *titles: str, sandbox: str, msn: str = HOME):
    """A document of ``sandbox`` holding one titled row for each of ``titles``."""
    document, _ = _make_new_doc(name, [_titled(i, t) for i, t in enumerate(titles, 1)],
                                metadata={}, sandbox=sandbox, msn_id=msn)
    return document


def _renamed(document, name: str, *, sandbox: str, msn: str = HOME):
    """``document``'s rows as a document of another name, sandbox or instance."""
    moved = dataclasses.replace(document, document_id=(
        f"lv.{msn}.{sandbox}.{name}.{'0' * 64}"), canonical_name=name, tool_id=sandbox,
        document_name=name)
    return _finalize(moved, name)[0]


def _bits(anchor) -> dict[str, str]:
    """Each SAMRAS magnitude an anchor carries, by the structure it denotes."""
    return {ref.name: ref.bitstream for ref in discover_samras_structures(anchor)}


def _nodes(anchor) -> set[str]:
    return set(decode_canonical_bitstream(_bits(anchor)["lcl"]).addresses)


class _Home(unittest.TestCase):
    """A store made by ``init``, with one sandbox (``climate``) a manager was seated in.
    The sandbox is born with its anchor and its local domain, and holds nothing else."""

    def setUp(self) -> None:
        self._env = mock.patch.dict(os.environ, {"MOS_CANONICAL_HASH": "mss_binary_v4"})
        self._env.start()
        self.addCleanup(self._env.stop)
        self.enterContext(fr.instance_namespaces_isolated())
        self._dir = TemporaryDirectory(prefix="write_kernel_")
        self.addCleanup(self._dir.cleanup)
        made = provision.init_store(Path(self._dir.name) / "home.sqlite3", title="Home",
                                    draft_base=True, now=1000)
        self.engine = Engine.open(made.path)
        self.store = self.engine.store
        provision.enrol(self.store, sandbox="climate", title="Thermostat", manager=True, now=1000)

    def add(self, *documents) -> None:
        """Put each document in the store: in place of the one its sandbox holds under that
        name (a sandbox is born with its tree), or as a new one."""
        held = self.held()

        def prior(document):
            parsed = parse_canonical_document_id(document.document_id)
            return held.get(f"{parsed.msn_id}.{parsed.sandbox}.{parsed.name}")

        self.store.replace_documents_efficient(
            tenant_id=TENANT, replacements=[(prior(d), d) for d in documents])

    def anchor(self, sandbox: str = "climate"):
        live, refused = write_kernel.load_live(self.store, ("anchor",), sandbox=sandbox, msn_id=HOME)
        self.assertIsNone(refused)
        return live["anchor"]

    def held(self) -> dict[str, str]:
        """Every document the store holds, as ``sandbox.name -> id``, for a before and after."""
        index = self.store.read_document_index(AuthoritativeDatumDocumentRequest(tenant_id=TENANT))
        out = {}
        for entry in index.documents:
            parsed = parse_canonical_document_id(entry.document_id)
            out[f"{parsed.msn_id}.{parsed.sandbox}.{parsed.name}"] = entry.document_id
        return out


class TheLoad(_Home):
    def test_a_sandbox_is_read_by_short_name_and_only_that_sandbox(self) -> None:
        self.add(_document("lcl_domain", "climate", sandbox="climate"),
                 _document("beds", "north bed", sandbox="climate"))
        live, refused = write_kernel.load_live(
            self.store, ("anchor", "lcl_domain", "beds"), sandbox="climate")
        self.assertIsNone(refused)
        self.assertEqual(sorted(live), ["anchor", "beds", "lcl", "lcl_domain"])
        for name in ("anchor", "lcl_domain", "beds"):
            parsed = parse_canonical_document_id(live[name].document_id)
            self.assertEqual((parsed.msn_id, parsed.sandbox, parsed.name), (HOME, "climate", name))

    def test_no_sandbox_is_assumed(self) -> None:
        for blank in ("", None):
            with self.subTest(sandbox=blank):
                self.assertEqual(write_kernel.load_live(self.store, ("anchor",), sandbox=blank),
                                 (None, {"ok": False, "error": "no sandbox specified"}))

    def test_a_document_the_verb_needs_and_the_sandbox_lacks_is_refused_by_name(self) -> None:
        live, refused = write_kernel.load_live(
            self.store, ("anchor", "beds"), sandbox="climate")
        self.assertIsNone(live)
        self.assertEqual(refused, {"ok": False, "error": "climate.beds not found"})
        # ... and a verb that needs nothing is handed what there is: the two documents a
        # sandbox is born with, the tree under both of its names.
        live, refused = write_kernel.load_live(self.store, (), sandbox="climate")
        self.assertEqual((sorted(live), refused), (["anchor", "lcl", "lcl_domain"], None))

    def test_a_sandbox_nobody_holds_has_nothing_to_need(self) -> None:
        self.assertEqual(write_kernel.load_live(self.store, ("anchor",), sandbox="nowhere"),
                         (None, {"ok": False, "error": "nowhere.anchor not found"}))
        self.assertEqual(write_kernel.load_live(self.store, (), sandbox="nowhere"), ({}, None))

    def test_the_anchor_answers_to_anchor_whatever_it_is_called(self) -> None:
        self.add(_renamed(self.anchor(), "anthology", sandbox="den"))
        live, refused = write_kernel.load_live(self.store, ("anchor",), sandbox="den")
        self.assertIsNone(refused)
        self.assertEqual(sorted(live), ["anchor", "anthology"])
        self.assertIs(live["anchor"], live["anthology"])
        self.assertEqual(parse_canonical_document_id(live["anchor"].document_id).name, "anthology")

    def test_the_local_domain_answers_to_both_of_its_names(self) -> None:
        self.add(_document("lcl_domain", "climate", sandbox="climate"),
                 _renamed(self.anchor(), "anchor", sandbox="garden"),
                 _document("lcl", "garden", sandbox="garden"))
        for sandbox, stored in (("climate", "lcl_domain"), ("garden", "lcl")):
            for asked in ("lcl_domain", "lcl"):
                with self.subTest(sandbox=sandbox, asked=asked):
                    live, refused = write_kernel.load_live(self.store, (asked,), sandbox=sandbox)
                    self.assertIsNone(refused)
                    self.assertIs(live["lcl"], live["lcl_domain"])
                    self.assertEqual(
                        parse_canonical_document_id(live[asked].document_id).name, stored)

    def test_a_name_several_instances_hold_is_refused_until_the_msn_says_whose(self) -> None:
        self.add(_renamed(self.anchor(), "anchor", sandbox="climate", msn=OTHER),
                 _document("beds", "their bed", sandbox="climate", msn=OTHER))
        live, refused = write_kernel.load_live(self.store, ("anchor",), sandbox="climate")
        self.assertIsNone(live)
        self.assertEqual(refused, {"ok": False, "error": (
            "2 instances hold a sandbox named 'climate'; the write needs the msn_id to land "
            "in the right books")})
        for msn, names in ((HOME, ["anchor", "lcl", "lcl_domain"]), (OTHER, ["anchor", "beds"])):
            with self.subTest(msn=msn):
                live, refused = write_kernel.load_live(
                    self.store, ("anchor",), sandbox="climate", msn_id=f" {msn} ")
                self.assertIsNone(refused)
                self.assertEqual(sorted(live), names)
                self.assertEqual({parse_canonical_document_id(d.document_id).msn_id
                                  for d in live.values()}, {msn})
        # A name only one of them holds needs no msn.
        live, refused = write_kernel.load_live(self.store, ("anchor",), sandbox="system")
        self.assertIsNone(refused)
        self.assertEqual(parse_canonical_document_id(live["anchor"].document_id).msn_id, HOME)


class TheNumberingASandboxSpeaks(_Home):
    """The store is made as ``init`` makes it, and then every claim the making left in the
    process is forgotten: what a process that only opened the store knows of it."""

    def setUp(self) -> None:
        with fr.instance_namespaces_isolated():
            super().setUp()
        self.assertEqual(fr.claimed_namespace(HOME, "climate"), "")

    def unsaid(self, sandbox: str, msn: str = HOME):
        """An anchor of ``sandbox`` that holds the base's rows and names no base."""
        return dataclasses.replace(provision.anchor_document(msn, sandbox, msl.load_base()),
                                   document_metadata={})

    def test_the_load_tells_the_registry_what_an_anchor_made_from_the_base_says(self) -> None:
        live, refused = write_kernel.load_live(self.store, ("anchor",), sandbox="climate")
        self.assertIsNone(refused)
        self.assertEqual(fr.claimed_namespace(HOME, "climate"), fr.MSL)
        self.assertEqual(fr.claimed_namespace(HOME, "system"), "", "only the sandbox it read")
        self.assertEqual(write_kernel.numbering_of(live, sandbox="climate"), fr.MSL)

    def test_an_anchor_that_names_no_base_is_left_to_the_registry(self) -> None:
        self.add(self.unsaid("den"), self.unsaid("registrar"))
        for sandbox in ("den", "registrar"):
            live, refused = write_kernel.load_live(self.store, ("anchor",), sandbox=sandbox)
            self.assertIsNone(refused)
            self.assertEqual(fr.claimed_namespace(HOME, sandbox), "", sandbox)
        live, _ = write_kernel.load_live(self.store, ("anchor",), sandbox="registrar")
        self.assertEqual(write_kernel.numbering_of(live, sandbox="registrar"), fr.REGISTRAR,
                         "the registry answers for a name it knows")
        live, _ = write_kernel.load_live(self.store, ("anchor",), sandbox="den")
        with self.assertRaises(KeyError):
            write_kernel.numbering_of(live, sandbox="den")

    def test_an_anchor_is_not_believed_on_its_word(self) -> None:
        """Which base an anchor was made from is a sentence in its metadata, and a sentence
        can be written on anything. Only an anchor that also HOLDS that base's rows claims
        its pair. One that names the base and spells a row of it otherwise, and one that
        names another base, are left to the registry, as an anchor that names none is."""
        base = msl.load_base()
        made = provision.anchor_document(HOME, "den", base)
        rows = list(made.rows)
        rows[0] = AuthoritativeDatumDocumentRow(
            datum_address=rows[0].datum_address, raw=[list(rows[0].raw[0]), ["another word"]])
        respelled = _finalize(dataclasses.replace(made, rows=tuple(rows)), "anchor")[0]
        another = dataclasses.replace(
            provision.anchor_document(HOME, "attic", base),
            document_metadata={msl.MADE_FROM: {"hash": "sha256:" + "0" * 64}})
        self.assertEqual(msl.said_base(respelled), msl.said_base(made), "it names the same base")
        self.assertTrue(msl.said_base(another), "it names a base")
        self.assertEqual((msl.made_from(base, made), msl.made_from(base, respelled),
                          msl.made_from(base, another)), (True, False, False))
        self.add(respelled, another)
        for sandbox in ("den", "attic"):
            with self.subTest(sandbox=sandbox):
                live, refused = write_kernel.load_live(self.store, ("anchor",), sandbox=sandbox)
                self.assertIsNone(refused)
                self.assertEqual(fr.claimed_namespace(HOME, sandbox), "")
                self.assertEqual(
                    write_kernel.agree_with_anchor(self.store, sandbox=sandbox, msn_id=HOME), "")
                self.assertEqual(fr.claimed_namespace(HOME, sandbox), "")
                with self.assertRaises(KeyError):
                    write_kernel.numbering_of(live, sandbox=sandbox)

    def test_a_claim_that_contradicts_the_anchor_stops_the_write(self) -> None:
        fr.register_instance_namespace(HOME, "climate", fr.FARM, source="this test")
        self.assertEqual(
            write_kernel.load_live(self.store, ("anchor",), sandbox="climate"),
            (None, {"ok": False, "error": (
                "climate's anchor is made from the MSL base, and this process holds another "
                "numbering for that sandbox; nothing is written until they agree")}))
        self.assertEqual(fr.claimed_namespace(HOME, "climate"), fr.FARM)

    def test_the_registry_is_asked_for_the_instance_the_documents_were_loaded_from(self) -> None:
        """Two instances hold a sandbox of one name and number it differently. The numbering
        is the one of the instance whose documents were read: the msn the caller named, or
        the one the documents carry when the caller named none. It is never the numbering
        of whoever is in scope."""
        self.add(self.unsaid("garden"), self.unsaid("garden", OTHER))
        fr.register_instance_namespace(HOME, "garden", fr.FARM, source="this test")
        fr.register_instance_namespace(OTHER, "garden", fr.REGISTRAR, source="this test")
        for msn, numbering in ((HOME, fr.FARM), (OTHER, fr.REGISTRAR)):
            for scope in (HOME, OTHER, ""):
                with self.subTest(msn=msn, scope=scope or "nobody"):
                    live, refused = write_kernel.load_live(self.store, ("anchor",),
                                                           sandbox="garden", msn_id=msn)
                    self.assertIsNone(refused)
                    if scope:
                        with use_instance(scope):
                            said = (write_kernel.numbering_of(live, sandbox="garden"),
                                    write_kernel.numbering_of(live, sandbox="garden", msn_id=msn))
                    else:
                        said = (write_kernel.numbering_of(live, sandbox="garden"),
                                write_kernel.numbering_of(live, sandbox="garden", msn_id=msn))
                    self.assertEqual(said, (numbering, numbering))

    def test_a_sandbox_with_no_tree_is_owned_by_whoever_its_anchor_says(self) -> None:
        self.add(self.unsaid("garden", OTHER))
        live, refused = write_kernel.load_live(self.store, ("anchor",), sandbox="garden")
        self.assertIsNone(refused)
        self.assertEqual(sorted(live), ["anchor"])
        self.assertEqual(write_kernel.owner_msn(live), OTHER)
        self.assertEqual(write_kernel.owner_msn({}), "", "nothing loaded names no owner")

    def test_a_verb_that_loads_no_sandbox_makes_the_same_agreement(self) -> None:
        self.assertEqual(
            write_kernel.agree_with_anchor(self.store, sandbox="climate", msn_id=HOME), "")
        self.assertEqual(fr.claimed_namespace(HOME, "climate"), fr.MSL)
        # ... and asks the store nothing where the process already holds a claim, where no
        # instance is named, and where the sandbox has no anchor.
        nothing = _Asked()
        self.assertEqual(
            write_kernel.agree_with_anchor(nothing, sandbox="climate", msn_id=HOME), "")
        self.assertEqual(write_kernel.agree_with_anchor(nothing, sandbox="system", msn_id=""), "")
        self.assertEqual(nothing.asked, [])
        self.assertEqual(
            write_kernel.agree_with_anchor(self.store, sandbox="nowhere", msn_id=HOME), "")
        self.assertEqual(fr.claimed_namespace(HOME, "nowhere"), "")
        fr.register_instance_namespace(OTHER, "climate", fr.FARM, source="this test")
        self.add(_renamed(self.anchor(), "anchor", sandbox="climate", msn=OTHER))
        self.assertEqual(
            write_kernel.agree_with_anchor(self.store, sandbox="climate", msn_id=OTHER), "",
            "a pair the process holds a claim for is not read again here: the load reads it")


class _Asked:
    """A store that answers the two questions the load asks, as it is told to."""

    def __init__(self, documents=(), *, refuses: str = "", index=()) -> None:
        self.documents, self.refuses, self.index = documents, refuses, index
        self.asked: list[tuple] = []

    def read_documents_by_sandbox(self, *, tenant_id: str, sandbox: str, msn_id: str = ""):
        self.asked.append((tenant_id, sandbox, msn_id))
        if self.refuses:
            raise AmbiguousSandboxError(self.refuses)
        return self.documents

    def read_document_index(self, request):
        self.asked.append(("index", request.tenant_id))
        return SimpleNamespace(documents=self.index)


def _named(msn: str, sandbox: str, name: str) -> SimpleNamespace:
    return SimpleNamespace(document_id=f"lv.{msn}.{sandbox}.{name}.{'a' * 64}")


class TheLoadOverAStoreThatAnswersOtherwise(unittest.TestCase):
    """The load does not lean on the store's door to have refused or filtered for it."""

    REFUSED = ("{n} instances hold a sandbox named 'climate'; the write needs the msn_id to "
               "land in the right books")

    def test_it_asks_for_one_sandbox_of_one_instance(self) -> None:
        store = _Asked((_named(HOME, "climate", "anchor"),))
        write_kernel.load_live(store, ("anchor",), sandbox="climate", msn_id=HOME)
        self.assertEqual(store.asked, [(TENANT, "climate", HOME)])

    def test_the_stores_own_count_is_the_one_said(self) -> None:
        store = _Asked(refuses="sandbox 'climate' is held by 3 instances; say which")
        self.assertEqual(write_kernel.load_live(store, ("anchor",), sandbox="climate"),
                         (None, {"ok": False, "error": self.REFUSED.format(n=3)}))
        self.assertEqual(store.asked, [(TENANT, "climate", "")], "the index was not needed")

    def test_a_refusal_that_names_no_count_is_counted_from_the_index(self) -> None:
        store = _Asked(refuses="say which", index=(
            _named(HOME, "climate", "anchor"), _named(HOME, "climate", "beds"),
            _named(OTHER, "climate", "anchor"), _named("3-2-3-17-99-1-1-1-1-2", "garden", "anchor")))
        self.assertEqual(write_kernel.load_live(store, ("anchor",), sandbox="climate"),
                         (None, {"ok": False, "error": self.REFUSED.format(n=2)}))
        self.assertEqual(store.asked, [(TENANT, "climate", ""), ("index", TENANT)])

    def test_two_instances_documents_handed_back_together_are_refused_not_merged(self) -> None:
        store = _Asked((_named(HOME, "climate", "anchor"), _named(OTHER, "climate", "anchor")))
        self.assertEqual(write_kernel.load_live(store, ("anchor",), sandbox="climate"),
                         (None, {"ok": False, "error": self.REFUSED.format(n=2)}))

    def test_a_document_of_another_sandbox_or_another_instance_is_left_out(self) -> None:
        mine, theirs = _named(HOME, "climate", "anchor"), _named(OTHER, "climate", "beds")
        elsewhere = _named(HOME, "garden", "notes")
        live, refused = write_kernel.load_live(
            _Asked((mine, theirs, elsewhere)), ("anchor",), sandbox="climate", msn_id=HOME)
        self.assertIsNone(refused)
        self.assertEqual(live, {"anchor": mine})


class WhoseItIsAndWhatItIsCalled(_Home):
    def test_the_owner_is_the_msn_named_or_the_one_the_local_domain_carries(self) -> None:
        self.add(_document("lcl_domain", "climate", sandbox="climate"))
        live, _ = write_kernel.load_live(self.store, ("lcl_domain",), sandbox="climate")
        self.assertEqual(write_kernel.owner_msn(live), HOME)
        self.assertEqual(write_kernel.owner_msn(live, "  "), HOME)
        self.assertEqual(write_kernel.owner_msn(live, f" {OTHER} "), OTHER, "a named msn is taken")

    def test_an_id_that_is_not_canonical_names_no_owner(self) -> None:
        for odd in ("lcl_domain", "a.b.c.d", "lv.not-an-msn.climate.lcl_domain.zz"):
            with self.subTest(document_id=odd):
                live = {"lcl_domain": SimpleNamespace(document_id=odd)}
                self.assertEqual(write_kernel.owner_msn(live), "")

    def test_a_document_keeps_the_name_it_carries(self) -> None:
        self.add(_renamed(self.anchor(), "anthology", sandbox="den"))
        self.assertEqual(write_kernel.own_name(self.anchor()), "anchor")
        self.assertEqual(write_kernel.own_name(self.anchor("den")), "anthology")

    def test_the_next_ordinal_is_one_past_the_highest_the_family_has_used(self) -> None:
        rows = [SimpleNamespace(datum_address=a) for a in (
            "4-2-1", "4-2-7", "4-2-3", "4-3-9", "4-20-40", "5-0-3-1", "4-2-x", "4-2-")]
        self.assertEqual(write_kernel.next_idx(rows, "4-2-"), 7, "a gap is not refilled")
        self.assertEqual(write_kernel.next_idx(rows, "4-3-"), 9)
        self.assertEqual(write_kernel.next_idx(rows, "5-0-"), 3, "a deeper address counts by its next part")
        self.assertEqual(write_kernel.next_idx(rows, "6-0-"), 0)
        self.assertEqual(write_kernel.next_idx([], "4-2-"), 0)


class TheAnchorIsRecompiledForTheTreeTheWriteLeaves(_Home):
    NODES = {"1", "1-1", "1-2", "2"}

    def test_only_the_local_domains_magnitude_moves(self) -> None:
        before = self.anchor()
        self.assertNotEqual(_nodes(before), self.NODES)
        after, version = write_kernel.recompiled_anchor(before, self.NODES)
        self.assertEqual(_nodes(after), self.NODES)
        was, now = _bits(before), _bits(after)
        self.assertEqual({name: now[name] for name in now if name != "lcl"},
                         {name: was[name] for name in was if name != "lcl"},
                         "the magnitudes beside it are the ones they were")
        self.assertEqual(sorted(was), ["lcl", "msn"], "the base carries two")
        changed = [(a.datum_address, b.datum_address) for a, b in zip(before.rows, after.rows, strict=True)
                   if a.raw != b.raw]
        self.assertEqual(changed, [(MAGNITUDE, MAGNITUDE)], "one row, found by its label")
        head, tail = next(r.raw for r in after.rows if r.datum_address == MAGNITUDE)
        self.assertEqual((head[0], head[1], tail), (MAGNITUDE, "0-0-5", ["lcl-SAMRAS"]))
        # The document is the same one under a new version.
        parsed = parse_canonical_document_id(after.document_id)
        self.assertEqual((parsed.msn_id, parsed.sandbox, parsed.name, parsed.version_hash),
                         (HOME, "climate", "anchor", version))
        self.assertNotEqual(after.document_id, before.document_id)

    def test_an_anchor_keeps_its_own_name(self) -> None:
        self.add(_renamed(self.anchor(), "anthology", sandbox="den"))
        after, version = write_kernel.recompiled_anchor(self.anchor("den"), self.NODES)
        parsed = parse_canonical_document_id(after.document_id)
        self.assertEqual((parsed.sandbox, parsed.name, parsed.version_hash),
                         ("den", "anthology", version))

    def test_an_anchor_with_no_such_magnitude_is_refused_not_returned_unchanged(self) -> None:
        anchor = self.anchor()
        bare = dataclasses.replace(anchor, rows=tuple(
            r for r in anchor.rows if r.datum_address != MAGNITUDE))
        with self.assertRaises(InvalidSamrasStructure) as caught:
            write_kernel.recompiled_anchor(bare, self.NODES)
        self.assertIn("lcl-SAMRAS", str(caught.exception))

    def test_a_tree_that_is_not_one_is_refused(self) -> None:
        with self.assertRaises(InvalidSamrasStructure):
            write_kernel.recompiled_anchor(self.anchor(), {"1", "1-2"})   # 1-1 is missing

    def test_the_store_holds_what_was_recompiled_under_the_id_it_was_given(self) -> None:
        live, _ = write_kernel.load_live(self.store, ("anchor",), sandbox="climate")
        after, version = write_kernel.recompiled_anchor(live["anchor"], self.NODES)
        write_kernel.persist(self.store, live, [("anchor", after, version, True)])
        self.assertEqual(self.store.anchor_document_id(
            tenant_id=TENANT, sandbox="climate", msn_id=HOME), after.document_id)
        self.assertEqual(_nodes(self.anchor()), self.NODES)


class TheCommitIsOneTransaction(_Home):
    def setUp(self) -> None:
        super().setUp()
        self.add(_document("lcl_domain", "climate", sandbox="climate"))
        self.live, _ = write_kernel.load_live(
            self.store, ("anchor", "lcl_domain"), sandbox="climate")
        self.new_anchor, self.anchor_version = write_kernel.recompiled_anchor(
            self.live["anchor"], {"1", "1-1"})
        self.new_domain = _document("lcl_domain", "climate", "first bed", sandbox="climate")
        self.beds = _document("beds", "north bed", sandbox="climate")

    def updates(self, *more):
        return [("lcl_domain", self.new_domain, "", False),
                ("anchor", self.new_anchor, self.anchor_version, True), *more]

    def test_every_document_of_the_write_is_held_afterwards(self) -> None:
        before = self.held()
        write_kernel.persist(self.store, self.live, self.updates(("beds", self.beds, "", False)))
        after = self.held()
        self.assertEqual(
            {name: doc_id for name, doc_id in after.items() if before.get(name) != doc_id},
            {f"{HOME}.climate.lcl_domain": self.new_domain.document_id,
             f"{HOME}.climate.anchor": self.new_anchor.document_id,
             f"{HOME}.climate.beds": self.beds.document_id})
        self.assertEqual(sorted(set(after) - set(before)), [f"{HOME}.climate.beds"],
                         "a key the load did not hold is a NEW document; the others were replaced")
        self.assertEqual(len(after), len(before) + 1, "nothing is held twice")

    def test_it_is_one_call_to_the_stores_door(self) -> None:
        store = mock.Mock()
        write_kernel.persist(store, self.live, self.updates(("beds", self.beds, "", False)))
        store.replace_documents_efficient.assert_called_once_with(tenant_id=TENANT, replacements=[
            (self.live["lcl_domain"].document_id, self.new_domain),
            (self.live["anchor"].document_id, self.new_anchor),
            (None, self.beds)])
        # Before the door, one read: whether the sandbox's instance keeps a tree of its own
        # that this write would mean something for (``local_domain.keeping``). After the
        # door, nothing: no second writer of the index.
        self.assertEqual([name for name, _args, _kwargs in store.method_calls],
                         ["document_id_for", "replace_documents_efficient"])

    def test_a_write_the_store_refuses_leaves_none_of_its_documents(self) -> None:
        # A row whose head names another address than its own: the store holds no such row.
        unholdable, _ = _make_new_doc("beds", [AuthoritativeDatumDocumentRow(
            datum_address="4-1-1", raw=[["4-1-2", TITLE, encode_label_bits("north bed")]])],
            metadata={}, sandbox="climate", msn_id=HOME)
        before = self.held()
        with self.assertRaises(InvariantRefused):
            write_kernel.persist(self.store, self.live,
                                 self.updates(("beds", unholdable, "", False)))
        self.assertEqual(self.held(), before, "the two good documents were not written either")

    def test_the_anchor_is_replaced_under_the_id_it_has_whatever_it_is_called(self) -> None:
        """The key ``anchor`` is the load's alias. The document under it may be an
        ``anthology``, and it is that document the write replaces."""
        self.add(_renamed(self.live["anchor"], "anthology", sandbox="den"))
        live, _ = write_kernel.load_live(self.store, ("anchor",), sandbox="den")
        after, version = write_kernel.recompiled_anchor(live["anchor"], {"1"})
        write_kernel.persist(self.store, live, [("anchor", after, version, True)])
        held = self.held()
        self.assertEqual(held[f"{HOME}.den.anthology"], after.document_id)
        self.assertNotIn(f"{HOME}.den.anchor", held)


class WhatATreeCanSpare(_Home):
    """``hard_delete_safe``. A verb asks it before it drops a node, and retires the node
    instead when the answer is no."""

    TREE = frozenset({"1", "1-1", "1-2", "1-2-1", "1-2-2", "2"})

    def test_the_last_of_its_siblings_can_go(self) -> None:
        for drop in (set(), {"2"}, {"1-2-2"}, {"1-2-1", "1-2-2"}, {"1-2", "1-2-1", "1-2-2"},
                     set(self.TREE)):
            with self.subTest(drop=sorted(drop)):
                self.assertTrue(write_kernel.hard_delete_safe(set(self.TREE), drop))

    def test_one_with_a_later_sibling_cannot(self) -> None:
        for drop in ({"1-1"}, {"1-2-1"}, {"1", "1-1", "1-2", "1-2-1", "1-2-2"}):
            with self.subTest(drop=sorted(drop)):
                self.assertFalse(write_kernel.hard_delete_safe(set(self.TREE), drop))

    def test_one_whose_children_stay_cannot(self) -> None:
        self.assertFalse(write_kernel.hard_delete_safe(set(self.TREE), {"1-2"}))
        self.assertFalse(write_kernel.hard_delete_safe({"1", "1-1"}, {"1"}))

    def test_an_address_that_is_not_ordinals_is_never_safe(self) -> None:
        self.assertFalse(write_kernel.hard_delete_safe({"1", "1-x"}, set()))
        self.assertFalse(write_kernel.hard_delete_safe({"1", "x"}, {"1"}))

    def test_what_it_calls_safe_leaves_an_anchor_that_denotes_exactly_what_is_kept(self) -> None:
        """Every subset of a small tree, dropped. Safe exactly when the anchor recompiles
        for what is left AND denotes those nodes and no other. A gap in the ordinals is
        refused by the recompile; a node kept under a parent that went is not, and the
        magnitude then denotes the parent again, a node no row defines."""
        anchor = self.anchor()
        nodes = sorted(self.TREE)
        refused = widened = safe = 0
        for mask in range(1 << len(nodes)):
            drop = {node for bit, node in enumerate(nodes) if mask >> bit & 1}
            kept = set(self.TREE) - drop
            try:
                denoted = _nodes(write_kernel.recompiled_anchor(anchor, kept)[0])
            except InvalidSamrasStructure:
                denoted = None
            with self.subTest(drop=sorted(drop)):
                self.assertEqual(write_kernel.hard_delete_safe(set(self.TREE), drop), denoted == kept)
            refused += denoted is None
            widened += denoted is not None and denoted != kept
            safe += denoted == kept
        self.assertEqual(refused + widened + safe, 64)
        self.assertGreater(refused, 0, "the tree has a drop the recompile refuses")
        self.assertGreater(widened, 0, "and one it accepts by denoting a node that went")
        self.assertGreater(safe, 1)


class TheTitleTheTreeGivesANode(_Home):
    """``node_label``. A destructive verb asks for the name the surface shows, and for a
    node of the tree that is this."""

    def tree(self):
        live, refused = write_kernel.load_live(self.store, ("lcl_domain",), sandbox="climate",
                                               msn_id=HOME)
        self.assertIsNone(refused)
        return live["lcl_domain"]

    def test_it_is_the_definition_rows_own_title(self) -> None:
        tree = self.tree()
        self.assertEqual(write_kernel.node_label(tree, "1"), "local_domain")
        self.assertEqual(write_kernel.node_label(tree, "1-3"), "objects")

    def test_a_node_that_denotes_a_document_is_read_in_its_own_family(self) -> None:
        tree = self.tree()
        [row] = [r for r in tree.rows if isinstance(r.raw[0], list) and len(r.raw[0]) > 2
                 and r.raw[0][2] == "1-1-2-1"]
        self.assertTrue(row.datum_address.startswith("4-3-"), row.datum_address)
        self.assertEqual(write_kernel.node_label(tree, "1-1-2-1"), "anchor")

    def test_a_node_the_tree_does_not_define_has_none_and_neither_has_no_tree(self) -> None:
        self.assertEqual(write_kernel.node_label(self.tree(), "9-9"), "")
        self.assertEqual(write_kernel.node_label(None, "1"), "")

    def test_it_is_trimmed_and_a_row_with_no_tail_has_none(self) -> None:
        rows = [
            AuthoritativeDatumDocumentRow(datum_address="4-2-1", raw=[
                ["4-2-1", "rf.3-1-1", "1", TITLE, encode_label_bits("beds")], ["  Beds  "]]),
            AuthoritativeDatumDocumentRow(datum_address="4-2-2", raw=[
                ["4-2-2", "rf.3-1-1", "2", TITLE, encode_label_bits("paths")]]),
            # Not a definition row: a row of another layer that happens to name a node.
            AuthoritativeDatumDocumentRow(datum_address="3-1-1", raw=[
                ["3-1-1", "rf.3-1-1", "3", TITLE, encode_label_bits("x")], ["not a title"]]),
        ]
        document, _ = _make_new_doc("lcl_domain", rows, metadata={}, sandbox="plot", msn_id=HOME)
        self.assertEqual(write_kernel.node_label(document, "1"), "Beds")
        self.assertEqual(write_kernel.node_label(document, "2"), "")
        self.assertEqual(write_kernel.node_label(document, "3"), "")


class TheTypedConfirmation(unittest.TestCase):
    def test_what_is_asked_for_is_the_first_name_that_is_not_blank(self) -> None:
        self.assertEqual(write_kernel.expected_confirmation("North bed", "bed_1", "1-2"), "North bed")
        self.assertEqual(write_kernel.expected_confirmation("", "  ", None, "bed_1", "1-2"), "bed_1")
        self.assertEqual(write_kernel.expected_confirmation(None, "", " 1-2 "), "1-2")
        self.assertEqual(write_kernel.expected_confirmation("", None), "")
        self.assertEqual(write_kernel.expected_confirmation(), "")
        self.assertEqual(write_kernel.expected_confirmation(0, 7), "7", "a count is a name too")

    def test_what_was_typed_is_compared_trimmed_and_without_case(self) -> None:
        for typed in ("North bed", "  north BED ", "NORTH BED"):
            with self.subTest(typed=typed):
                self.assertTrue(write_kernel.confirmation_ok(typed, "North bed"))
        for typed in ("North", "North bed 2", "Northbed", "", None, "delete"):
            with self.subTest(typed=typed):
                self.assertFalse(write_kernel.confirmation_ok(typed, "North bed"))
        self.assertTrue(write_kernel.confirmation_ok("3 PLOTS", " 3 plots "))

    def test_a_selection_of_several_asks_for_its_size(self) -> None:
        self.assertEqual(write_kernel.selection_confirmation(["a", "b", "c"], noun="plot"), "3 plots")
        self.assertEqual(write_kernel.selection_confirmation(["a", ""], noun="bed"), "2 beds")
        self.assertEqual(write_kernel.selection_confirmation(["North bed"], noun="plot"), "North bed",
                         "one thing has a name, and is asked for by it")
        self.assertEqual(write_kernel.selection_confirmation([""], noun="plot"), "1 plot")
        self.assertEqual(write_kernel.selection_confirmation([], noun="plot"), "0 plots")


class ARefusal(unittest.TestCase):
    def test_it_says_nothing_was_written_and_why(self) -> None:
        self.assertEqual(write_kernel.refusal("no such node"), {"ok": False, "error": "no such node"})

    def test_a_name_several_hold_is_refused_in_one_sentence_whoever_counted(self) -> None:
        self.assertEqual(write_kernel.several_hold("garden", 3), {"ok": False, "error": (
            "3 instances hold a sandbox named 'garden'; the write needs the msn_id to land in "
            "the right books")})


class WhoseASandboxIsBeforeItIsLoaded(_Home):
    """``owner_of``, for a verb that must know whose sandbox it was handed before it loads
    one: the msn named; else the one instance that holds the name; else, among several, the
    instance in scope. It is the store's own order, which the load gets by reading."""

    def two_hold(self) -> None:
        self.add(_renamed(self.anchor(), "anchor", sandbox="climate", msn=OTHER),
                 _document("beds", "their bed", sandbox="climate", msn=OTHER))

    def owner(self, sandbox: str = "climate", named: str = "", scope: str = "") -> str:
        with use_instance(scope) if scope else contextlib.nullcontext():
            return write_kernel.owner_of(self.store, sandbox=sandbox, msn_id=named)

    def test_the_msn_named_is_the_owner_whoever_holds_it_or_is_in_scope(self) -> None:
        self.two_hold()
        for scope in ("", HOME, OTHER):
            with self.subTest(scope=scope):
                self.assertEqual(self.owner(named=f" {OTHER} ", scope=scope), OTHER)
                self.assertEqual(self.owner("nowhere", named=OTHER, scope=scope), OTHER,
                                 "what is named is not looked up: the load says what it holds")

    def test_the_one_holder_owns_it_whoever_is_in_scope(self) -> None:
        for scope in ("", HOME, OTHER):
            with self.subTest(scope=scope):
                self.assertEqual(self.owner(scope=scope), HOME,
                                 "a scope says which among several, and never narrows")

    def test_among_several_it_is_the_instance_in_scope_and_nobody_without_one(self) -> None:
        self.two_hold()
        self.assertEqual(self.owner(), "")
        for msn in (HOME, OTHER):
            with self.subTest(scope=msn):
                self.assertEqual(self.owner(scope=msn), msn)

    def test_a_sandbox_nobody_holds_is_nobodys(self) -> None:
        for scope in ("", OTHER):
            with self.subTest(scope=scope):
                self.assertEqual(self.owner("nowhere", scope=scope), "")

    def test_it_is_the_instance_the_load_reads_asked_every_way(self) -> None:
        self.two_hold()
        asked = 0
        for sandbox in ("climate", "system"):
            for named in ("", HOME, OTHER):
                for scope in ("", HOME, OTHER):
                    with self.subTest(sandbox=sandbox, named=named, scope=scope), \
                            use_instance(scope) if scope else contextlib.nullcontext():
                        owner = write_kernel.owner_of(self.store, sandbox=sandbox, msn_id=named)
                        live, refused = write_kernel.load_live(
                            self.store, ("anchor",), sandbox=sandbox, msn_id=named)
                        asked += 1
                        if live is not None:
                            self.assertEqual(owner, parse_canonical_document_id(
                                live["anchor"].document_id).msn_id)
                        elif owner:
                            self.assertEqual((owner, sandbox), (OTHER, "system"),
                                             "named, and holding no sandbox of that name")
                            self.assertEqual(refused["error"], "system.anchor not found")
                        else:
                            self.assertEqual(refused, write_kernel.several_hold(sandbox, 2))
        self.assertEqual(asked, 18)


if __name__ == "__main__":
    unittest.main()
