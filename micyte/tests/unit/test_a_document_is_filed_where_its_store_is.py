"""A document is put on a sandbox's tree where its store is: the document verbs, with no host.

``micyte.engine.documents.write``. A sandbox's tree keeps a branch of slots, and a document
is CALLED by its slot. The verbs here put a document on the tree, take one off a node, keep a
file, give a node its glyph and its writing, name the sandbox, ground a field in the anchor,
grow a vocabulary and pin a source. Each takes the STORE.

Held here, over a store this package makes and with no host. Each verb is called as the
instance calls it: its msn named, and the instance in scope.

* a document is created on a slot the tree mints for it: hanging nowhere, on a node, or under
  a group, which mints the node too. It is a blank of its kind's archetype, made before the
  tree names it, and after every write the anchor denotes exactly the tree's nodes;
* what is refused writes nothing;
* only a type groups documents, and a tree that lacks the structure it is born with is not
  written to: no verb mints that structure as a side effect of a write;
* a document is taken off a node and survives, and is hung on another; a node's glyph rides
  along either way, its document rides along when the glyph changes, and a node given a
  document or a file keeps the glyph it wears;
* a glyph is one the tree holds, or a drawing brought from the glyph library in the same
  write, and whose library that is, is the caller's to name, for every verb that brings one.
  What was brought is a copy: it is redrawn only when that is asked, and then in place,
  from another instance's library and from one the instance keeps itself;
* a tree is reworn for a door that commits it beside a document of its own: planned, and not
  written;
* the sandbox is named, and the channel beside it; what the tree already says writes
  nothing, and a change that is only planned is not written;
* a field is grounded in the anchor once, and only the anchor is rewritten; a plan grounds
  nothing, and a sandbox the registry has no numbering for is refused;
* which numbering a sandbox speaks is asked of its ANCHOR before the registry: one made from
  the base speaks the base's, in a process that made the store and in one that only opened
  it, so both spell a writing, a headed document and a field the same. A claim that
  contradicts such an anchor stops the write;
* a vocabulary is grown in one write, and only into an empty node;
* a document made elsewhere is filed: given a slot, and renamed to it. A name the code looks
  a document up by is not filed (the anchor, the tree, the document that keeps the
  seats), nor one that is an address, nor one a sources manifest pins by name. Whose
  manifests are read is the instance the caller names, whoever is in scope and with nobody in
  scope;
* a file is kept as a document of its own, among its kind, named for its sandbox and its slot
  and saying what it is, and read back byte for byte; many are kept in one write of the tree,
  all or none;
* another sandbox's document is pinned as a source at the version it has; where two
  instances hold one of that name, the pin says whose;
* a node is written on: its slot minted where it has none, its lines replaced where it has;
* a headed kind is offered where the sandbox's own classes hold its archetype; the document
  is about one node, and its first row says which, and which registrar entry where it names
  one. A kind whose head must name an entry is not made without one, and one whose head names
  none is given none; a business's people are filed under the business's own node, and
  nothing else is filed under a node that holds a document;
* a sandbox name two instances hold is refused until the msn says whose, and then only that
  instance's documents change, whoever is in scope;
* the rules of the tree's own verbs (``micyte.engine.local_domain.write``) that need a node
  denoting something: a node that holds a writing takes no children by a move; a node a
  document cites, and a slot a node denotes, are not deleted; a document written against the
  tree is re-cited when its node is re-addressed; a deleted file leaves the store, and the
  files after it are re-filed where their slots close up to.

``micyte.engine.registrar`` reads what the registrar says of an entry from the store; it is
held at the end.
"""

from __future__ import annotations

import ast
import dataclasses
import hashlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from micyte.core import archetypes as arc
from micyte.core import instance_baseline as baseline
from micyte.core import msl
from micyte.core.datum_documents import AuthoritativeDatumDocumentRow
from micyte.core.datum_ops import field_registry as fr
from micyte.core.datum_ops import glyph as gl
from micyte.core.datum_ops import local_domain as ld
from micyte.core.datum_ops.artifact import BOOLEAN_PARENT_LABEL, decode_artifact
from micyte.core.datum_ops.boolean_field import boolean_fields
from micyte.core.datum_ops.datum_resolve import node_kind_index
from micyte.core.datum_ops.labels import encode_label_bits
from micyte.core.datum_ops.samras_deps import build_magnitude_bitstream, discover_samras_structures
from micyte.core.datum_semantics.engine import IDENTITY_POLICY_TOKEN
from micyte.core.document_naming import parse_canonical_document_id
from micyte.core.instance_scope import use_instance
from micyte.domains import system_tree
from micyte.domains.registry import directory
from micyte.domains.system_tree.rows import SEATS_DOCUMENT
from micyte.engine import Engine, provision, registrar, write_kernel
from micyte.engine.documents import rename
from micyte.engine.documents import write as docs
from micyte.engine.local_domain import notes
from micyte.engine.local_domain import provision as local_domain
from micyte.engine.local_domain import write as tree_verbs
from micyte.host import instance_msn_and_sandboxes, sandboxes_worked_in
from micyte.tools import note_books

BASE = msl.load_base()
TENANT = system_tree.TENANT
HOME = provision.UNREGISTERED_MSN
#: A second instance. A fixture: no party holds it.
OTHER = "3-2-3-17-99-1-1-1-1-1"
SANDBOX = "system"
TREE = baseline.LCL_DOCUMENT
LIBRARY = local_domain.GLYPH_SANDBOX
#: Where the tree a store is born with keeps a person's own branches, its document slots, its
#: glyphs, its pins, the archetypes its classes hold, and the files of two kinds.
OBJECTS, DOCUMENTS, GLYPHS, SOURCES, ARCHETYPES = "1-3", "1-1-2", "1-1-1", "1-1-3", "1-2-1"
IMAGES, RECORDS, MEMOS = "1-1-4-1", "1-1-4-2", "1-1-4-4"
#: The first slot free on that tree: the anchor's and the tree's own come before it.
FIRST, SECOND = "1-1-2-3", "1-1-2-4"
TITLE = "rf." + fr.FIELD_ADDRESS[fr.MSL]["title"]
NODE = "rf." + fr.FIELD_ADDRESS[fr.MSL]["lcl_id"]
MSN = "rf." + fr.FIELD_ADDRESS[fr.MSL]["msn_id"]
#: Two headed kinds: a document whose first row names the node it is about. The first may
#: name a registrar entry too; the second names none, and is filed under a document of the first.
PROFILE, PEOPLE = "workmen_profile", "personnel_profile"
AMBIGUOUS = ("2 instances hold a sandbox named 'garden'; the write needs the msn_id to land "
             "in the right books")
NO_NUMBERING = ("no numbering is known for this sandbox — its anchor names no base, and none "
                "has been claimed for it")
#: Two entries of a registrar. Fixtures: nobody is registered at either.
BUSINESS, PERSON = "3-2-3-17-99-1-6-9-1", "3-2-3-17-99-1-6-9-2"


def _row(address: str, *cells: str, label: str | None = None) -> AuthoritativeDatumDocumentRow:
    raw = [[address, *cells]]
    if label is not None:
        raw.append([label])
    return AuthoritativeDatumDocumentRow(datum_address=address, raw=raw)


def _refused(sentence: str) -> dict:
    return {"ok": False, "error": sentence}


class _Home(unittest.TestCase):
    """A store made by ``init``: one instance, whose ``system`` sandbox was born with its tree."""

    def setUp(self) -> None:
        env = mock.patch.dict(os.environ, {IDENTITY_POLICY_TOKEN: "mss_binary_v4"})
        env.start()
        self.addCleanup(env.stop)
        self.enterContext(fr.instance_namespaces_isolated())
        tmp = tempfile.TemporaryDirectory(prefix="micyte_document_verbs_")
        self.addCleanup(tmp.cleanup)
        made = provision.init_store(Path(tmp.name) / "home.sqlite3", title="Home",
                                    draft_base=True, now=1000)
        self.store = Engine.open(made.path).store

    def call(self, verb, *, msn: str = HOME, sandbox: str = SANDBOX, scope: str = "", **named):
        """``verb`` as the instance calls it: its msn named, and the instance in scope."""
        with use_instance(scope or msn):
            return verb(self.store, sandbox_id=sandbox, msn_id=msn, **named)

    def live(self, *names: str, msn: str = HOME, sandbox: str = SANDBOX) -> dict:
        live, refused = write_kernel.load_live(
            self.store, ("anchor", TREE, *names), sandbox=sandbox, msn_id=msn)
        self.assertIsNone(refused)
        return live

    def log(self, **whose) -> ld.LocalDomainLog:
        return ld.read_log(self.live(**whose)[TREE])

    def document(self, name: str, *, msn: str = HOME, sandbox: str = SANDBOX):
        document_id = self.store.document_id_for(tenant_id=TENANT, sandbox=sandbox, name=name,
                                                 msn_id=msn)
        return (self.store.read_authoritative_document(tenant_id=TENANT, document_id=document_id)
                if document_id else None)

    def names(self, sandbox: str = SANDBOX, msn: str = HOME) -> list[str]:
        return sorted(d.canonical_name for d in self.store.read_documents_by_sandbox(
            tenant_id=TENANT, sandbox=sandbox, msn_id=msn))

    def of(self, msn: str) -> dict[str, list]:
        """Every document ``msn`` holds, by id, with its rows: for a before and after."""
        return {str(d.document_id): [row.raw for row in d.rows]
                for sandbox in self.store.sandbox_names(tenant_id=TENANT)
                if msn in self.store.sandbox_holders(tenant_id=TENANT, sandbox=sandbox)
                for d in self.store.read_documents_by_sandbox(
                    tenant_id=TENANT, sandbox=sandbox, msn_id=msn)}

    def held(self) -> dict:
        """Everything the store holds: each instance's documents, and every file kept."""
        return {"documents": {msn: self.of(msn) for msn in (HOME, OTHER)},
                "files": sorted(str(entry["document_id"]) for entry in
                                self.store.list_artifact_documents(tenant_id=TENANT))}

    def files(self, sandbox: str = SANDBOX, msn: str = HOME) -> dict[str, bytes]:
        """``{slot: bytes}`` for what one sandbox has filed, each read back from its rows."""
        filed = self.store.artifacts_filed_in(tenant_id=TENANT, msn_id=msn, sandbox=sandbox)
        return {slot: decode_artifact(row.raw[0] for row in self.store.read_artifact_document(
                    tenant_id=TENANT, document_id=entry["document_id"]).rows)
                for slot, entry in filed.items()}

    def keep(self, *documents) -> None:
        """Put fixture documents in the store, as a door that opens it would find them."""
        self.store.replace_documents_efficient(
            tenant_id=TENANT, replacements=[(None, document) for document in documents])
        provision.claim_numbering(self.store)

    def sandbox(self, name: str, msn: str = HOME) -> None:
        """Another sandbox of ``msn`` with its tree, as a host's stands once it is given one."""
        requirement = next(r for r in baseline.BASELINE_DOCUMENTS if r.name == TREE)
        anchor = provision.anchor_document(msn, name, BASE)
        self.keep(anchor)

        def build(rows):
            return provision.sandbox_document(
                msn, name, baseline.provision_name(requirement), tuple(rows),
                role="local_domain", metadata={"archetype": requirement.archetype})

        local_domain.provision_local_domain(self.store, msn=msn, sandbox=name, namespace=fr.MSL,
                                            anchor=anchor, build_document=build)

    def library(self, *, entry: str = arc.OPTIONAL_FILLER) -> None:
        """A sandbox of archetypes: the one a writing's rows are, and two headed kinds'. A
        profile's first row may name a registrar entry (or must: ``entry``), then names its
        node and its title; a person's names its node and its title and no entry."""
        self.keep(
            provision.anchor_document(HOME, arc.ARCHETYPE_SANDBOX, BASE),
            provision.sandbox_document(
                HOME, arc.ARCHETYPE_SANDBOX, note_books.NOTE_ARCHETYPE,
                (_row("4-2-1", TITLE, arc.REQUIRED_FILLER, TITLE, arc.OPTIONAL_FILLER,
                      label=note_books.NOTE_ARCHETYPE),),
                role=arc.ROLE_VALUE),
            provision.sandbox_document(
                HOME, arc.ARCHETYPE_SANDBOX, PROFILE,
                (_row("4-3-1", MSN, entry, NODE, arc.REQUIRED_FILLER,
                      TITLE, arc.REQUIRED_FILLER, label=PROFILE),),
                role=arc.ROLE_VALUE),
            provision.sandbox_document(
                HOME, arc.ARCHETYPE_SANDBOX, PEOPLE,
                (_row("4-2-1", NODE, arc.REQUIRED_FILLER, TITLE, arc.REQUIRED_FILLER,
                      label=PEOPLE),),
                role=arc.ROLE_VALUE))

    def without(self, *nodes: str) -> None:
        """The tree as it stands with ``nodes``, and what is under them, taken out: a tree
        that lacks part of the structure every tree is born with now."""
        tree = self.live()[TREE]
        requirement = next(r for r in baseline.BASELINE_DOCUMENTS if r.name == TREE)

        def gone(row) -> bool:
            defined = row.raw[0][2] if len(row.raw[0]) > 2 else ""
            return any(defined == node or defined.startswith(node + "-") for node in nodes)

        kept = tuple(row for row in tree.rows if not gone(row))
        self.assertLess(len(kept), len(tree.rows))
        self.store.replace_documents_efficient(tenant_id=TENANT, replacements=[(
            str(tree.document_id),
            provision.sandbox_document(HOME, SANDBOX, baseline.provision_name(requirement), kept,
                                       role="local_domain",
                                       metadata={"archetype": requirement.archetype}))])

    def define(self, label: str, under: str = OBJECTS, **whose) -> str:
        answer = self.call(tree_verbs.define_type, parent_node=under, label=label, **whose)
        self.assertTrue(answer["ok"], answer)
        return answer["node"]

    def empty_slot(self, title: str) -> str:
        """A slot on the documents listing with nothing written at it, minted the way the
        listing's own verb mints one. ``define_type`` is not the way in: a child is not
        defined on a listing."""
        from micyte.agro.doc_lib import LclBuilder

        live = self.live()
        log = self.log()
        builder = LclBuilder(list(live[TREE].rows))
        made = builder.mint_new_child(log.slot_root, title, builder.type_marker,
                                      icon=log.glyph_slot("document") or builder.default_glyph)
        with use_instance(HOME):
            tree_verbs._write(self.store, live, builder)
        return made

    def create(self, title: str, **named) -> dict:
        answer = self.call(docs.create_document, title=title, **named)
        self.assertTrue(answer["ok"], answer)
        return answer

    def assert_refused(self, sentence: str, verb, **named) -> None:
        held = self.held()
        self.assertEqual(self.call(verb, **named), _refused(sentence))
        self.assertEqual(self.held(), held, "what is refused writes nothing")

    def assert_the_anchor_denotes_the_tree(self, **whose) -> None:
        live = self.live(**whose)
        denoted = {s.name: s.bitstream for s in discover_samras_structures(live["anchor"])}["lcl"]
        self.assertEqual(denoted, build_magnitude_bitstream(set(node_kind_index(live[TREE]))))

    def definitions_of(self, node: str, **whose) -> int:
        """How many rows of the tree define ``node``: one, whatever was done to it."""
        return sum(1 for row in self.live(**whose)[TREE].rows
                   if len(row.raw[0]) > 2 and row.raw[0][2] == node)


class CreatingADocument(_Home):
    def test_a_document_that_hangs_nowhere_is_a_slot_and_a_blank_of_its_kind(self) -> None:
        tree_before = self.live()[TREE].document_id
        answer = self.call(docs.create_document, title="Shopping list")
        document = self.document(FIRST)
        self.assertEqual(answer, {"ok": True, "slot": FIRST, "title": "Shopping list",
                                  "kind": "text", "node": "", "under": "",
                                  "document_id": document.document_id})
        named = parse_canonical_document_id(str(document.document_id))
        self.assertEqual((named.msn_id, named.sandbox, named.name), (HOME, SANDBOX, FIRST),
                         "the document is called its slot")
        self.assertEqual([row.raw for row in document.rows], [[["4-1-1"]]])
        self.assertEqual(document.document_metadata, {"archetype": note_books.NOTE_ARCHETYPE})
        self.assertEqual(self.names(), [FIRST, "anchor", TREE, "seats"])
        log = self.log()
        self.assertEqual(log.slots()[FIRST].label, "Shopping list", "its title is the slot's")
        self.assertEqual(log.icon_of(FIRST), log.glyph_slot("document"))
        self.assertFalse(log.node_of_slot(FIRST), "nothing denotes it: it is unassigned")
        self.assertNotEqual(self.live()[TREE].document_id, tree_before)
        self.assert_the_anchor_denotes_the_tree()

    def test_a_document_on_a_node_is_what_the_node_denotes(self) -> None:
        tools = self.define("tools")
        answer = self.create("About tools", node=tools)
        self.assertEqual((answer["slot"], answer["node"], answer["under"]), (FIRST, tools, ""))
        log = self.log()
        self.assertEqual(log.denotation_of(tools), FIRST)
        self.assertEqual(log.node_of_slot(FIRST), tools)
        self.assertEqual(self.definitions_of(tools), 1, "a node has one definition row")
        self.assert_the_anchor_denotes_the_tree()

    def test_a_document_under_a_group_mints_the_node_that_denotes_it(self) -> None:
        plants = self.define("plants")
        first = self.create("Fern notes", under=plants)
        self.assertEqual((first["slot"], first["node"], first["under"]),
                         (FIRST, f"{plants}-1", plants))
        again = self.create("Fern notes", under=plants)
        self.assertEqual((again["slot"], again["node"]), (SECOND, f"{plants}-2"),
                         "two documents may share a title: each is a node and a slot of its own")
        log = self.log()
        self.assertEqual({node: (log.label_of(node), log.denotation_of(node))
                          for node in (first["node"], again["node"])},
                         {f"{plants}-1": ("fern_notes", FIRST),
                          f"{plants}-2": ("fern_notes_2", SECOND)})
        self.assertEqual([log.slots()[slot].label for slot in (FIRST, SECOND)],
                         ["Fern notes", "Fern notes"])
        self.assert_the_anchor_denotes_the_tree()

    def test_a_title_is_kept_as_written_and_is_not_blank_or_long(self) -> None:
        self.assertEqual(self.create("  Hand  Tools ")["title"], "Hand  Tools")
        self.assert_refused("a document needs a title — it is what the tree and the picker show",
                            docs.create_document, title="   ")
        long = self.call(docs.create_document, title="x" * (docs.TITLE_CHARS + 1))
        self.assertFalse(long["ok"])
        self.assertIn(f"a title holds at most {docs.TITLE_CHARS}", long["error"])

    def test_what_is_refused_writes_nothing(self) -> None:
        tools = self.define("tools")
        hammers = self.define("hammers", tools)
        plants = self.define("plants")
        self.create("About plants", node=plants)
        for named, sentence in (
            ({"node": hammers, "under": tools},
             "a document is created on a node or under one, not both"),
            ({"kind": "song"},
             "'song' is not a document kind here — this sandbox creates contacts, event_log, text"),
            ({"node": "1-9"}, "1-9 is not a defined lcl node"),
            ({"under": "1-9"}, "1-9 is not a defined lcl node"),
            ({"node": tools},
             f"{tools} has children, and a node with children takes no document. Add the "
             "document to one of them, or insert a group above it."),
            ({"node": plants},
             f"{plants} already denotes {FIRST}. Detach that first — a node denotes one thing, "
             "which is what keeps its definition row single."),
            ({"node": FIRST},
             f"{FIRST} is on the documents branch — a slot IS a document, so it cannot denote "
             "another one"),
            # A branch every tree is born with is not a slot, on the documents branch or off
            # it. Until 2026-12-09 each of these was refused in the slot's words above.
            *(({"node": branch},
               f"{branch} is part of this tree's structure, not a subject in it: a branch is "
               "where things are filed, and it is given no document")
              for branch in ("1", DOCUMENTS, GLYPHS, SOURCES, IMAGES, ARCHETYPES, OBJECTS)),
            ({"under": plants},
             f"{plants} denotes {FIRST}, and a node that holds a document groups nothing. "
             "Create this one beside it, under its parent."),
        ):
            with self.subTest(**named):
                self.assert_refused(sentence, docs.create_document, title="Another", **named)

    def test_only_a_type_groups_documents(self) -> None:
        container = self.call(tree_verbs.define_record_type, parent_node=OBJECTS,
                              label="Suppliers", fields="name\nphone")["node"]
        record = self.call(tree_verbs.create_instance, type_node=container,
                           fields={"name": "Acme Seeds", "phone": "1"})["node"]
        kind = node_kind_index(self.live()[TREE])[record]
        self.assertNotEqual(kind, "type", "a record is not a type")
        self.assert_refused(f"{record} is marked {kind!r}; only a type node groups others",
                            docs.create_document, title="Notes", under=record)

    def test_a_sandbox_that_is_not_named_or_not_held_is_refused(self) -> None:
        held = self.held()
        self.assertEqual(docs.create_document(self.store, sandbox_id="", title="x"),
                         _refused("no sandbox specified"))
        self.assertEqual(docs.create_document(self.store, sandbox_id="nowhere", title="x",
                                              msn_id=HOME),
                         _refused("nowhere.anchor not found"))
        self.assertEqual(self.held(), held)

    def test_the_document_is_made_before_the_tree_names_it(self) -> None:
        """A slot minted for a document that then could not be made would be a name in the
        tree with nothing behind it. So the store is asked first, and a name it already
        holds leaves the tree as it was."""
        self.keep(provision.sandbox_document(
            HOME, SANDBOX, FIRST, (_row("4-1-1", TITLE, encode_label_bits("in the way")),),
            role="fixture"))
        held = self.held()
        answer = self.call(docs.create_document, title="Shopping list")
        self.assertFalse(answer["ok"])
        self.assertTrue(answer["error"].startswith(f"{FIRST} could not be created: "), answer)
        self.assertEqual(self.held(), held)
        self.assertNotIn(FIRST, self.log().slots())


class TakingADocumentOffANodeAndHangingItOnAnother(_Home):
    def setUp(self) -> None:
        super().setUp()
        self.tools, self.plants = self.define("tools"), self.define("plants")
        self.create("About tools", node=self.tools)

    def test_a_detached_document_survives_and_is_hung_on_another_node(self) -> None:
        before = self.document(FIRST)
        self.assertEqual(self.call(docs.detach_document, node=self.tools),
                         {"ok": True, "node": self.tools, "slot": FIRST, "unassigned": True})
        log = self.log()
        self.assertEqual(log.denotation_of(self.tools), "")
        self.assertEqual(log.slots()[FIRST].label, "About tools", "the slot is still there")
        self.assertEqual(self.document(FIRST).document_id, before.document_id)
        self.assertEqual(self.call(docs.attach_document, node=self.plants, slot=FIRST),
                         {"ok": True, "node": self.plants, "slot": FIRST, "title": "About tools"})
        self.assertEqual(self.log().denotation_of(self.plants), FIRST)
        for node in (self.tools, self.plants):
            self.assertEqual(self.definitions_of(node), 1)
        self.assert_the_anchor_denotes_the_tree()

    def test_a_nodes_glyph_rides_along_and_its_document_when_the_glyph_changes(self) -> None:
        log = self.log()
        worn, other = log.glyph_slot("log"), log.glyph_slot("folder")
        self.assertEqual(self.call(docs.set_node_icon, node=self.tools, icon=worn),
                         {"ok": True, "node": self.tools, "icon": worn, "title": "log",
                          "imported": False})
        self.assertEqual(self.log().denotation_of(self.tools), FIRST,
                         "a glyph given to a node that holds a document leaves it holding it")
        self.assertTrue(self.call(docs.detach_document, node=self.tools)["ok"])
        self.assertEqual(self.log().icon_of(self.tools), worn)
        self.assertTrue(self.call(docs.attach_document, node=self.tools, slot=FIRST)["ok"])
        self.assertEqual(self.log().icon_of(self.tools), worn)
        self.assertTrue(self.call(docs.set_node_icon, node=self.tools, icon=other)["ok"])
        log = self.log()
        self.assertEqual((log.icon_of(self.tools), log.denotation_of(self.tools)), (other, FIRST))

    def test_a_node_given_a_document_or_a_file_keeps_the_glyph_it_wears(self) -> None:
        log = self.log()
        worn = log.glyph_slot("log")
        self.assertNotIn(worn, ("", log.default_glyph()), "a glyph a new node does not wear")
        self.keep(provision.sandbox_document(
            HOME, SANDBOX, "beds", (_row("4-1-1", TITLE, encode_label_bits("north bed")),),
            role="fixture"))
        for label, verb, named in (
            ("shed", docs.create_document, {"title": "About the shed"}),
            ("garden", docs.file_document, {"name": "beds", "title": "The beds"}),
            ("album", docs.file_artifact, {"name": "A photo", "blob": b"\x89PNG"}),
        ):
            with self.subTest(verb=verb.__name__):
                node = self.define(label)
                self.assertTrue(self.call(docs.set_node_icon, node=node, icon=worn)["ok"])
                answer = self.call(verb, node=node, **named)
                self.assertTrue(answer["ok"], answer)
                log = self.log()
                self.assertEqual((log.icon_of(node), log.denotation_of(node)),
                                 (worn, answer["slot"]))
                self.assertEqual(self.definitions_of(node), 1)

    def test_a_file_is_hung_on_a_node_as_a_document_is(self) -> None:
        slot = self.call(docs.file_artifact, name="A photo", blob=b"\x89PNG")["slot"]
        self.assertEqual(self.call(docs.attach_document, node=self.plants, slot=slot),
                         {"ok": True, "node": self.plants, "slot": slot, "title": "A photo"})
        log = self.log()
        self.assertEqual((log.denotation_of(self.plants), log.node_of_artifact(slot)),
                         (slot, self.plants))
        self.assertEqual(self.call(docs.detach_document, node=self.plants),
                         {"ok": True, "node": self.plants, "slot": slot, "unassigned": True})
        self.assertEqual(self.files(), {slot: b"\x89PNG"}, "the file is still kept")

    def test_what_is_refused_writes_nothing(self) -> None:
        hammers = self.define("hammers", self.plants)
        loose = self.create("Loose")["slot"]
        self.assertEqual(loose, SECOND)
        for verb, named, sentence in (
            (docs.attach_document, {"node": hammers, "slot": self.plants},
             f"'{self.plants}' is not a slot — a slot is a child of the documents branch "
             f"({DOCUMENTS}), the sources branch or an artifact kind, and its label is the "
             "document's title"),
            (docs.attach_document, {"node": hammers, "slot": FIRST},
             f"{FIRST} is already denoted by {self.tools}. A document hangs on one node; "
             "detach it there first."),
            (docs.attach_document, {"node": self.plants, "slot": loose},
             f"{self.plants} has children, and a node with children takes no document. Add "
             "the document to one of them, or insert a group above it."),
            # The two slots every tree is born with name the anchor and the tree itself. A
            # node that denoted one would be given a writing under that slot's address by its
            # next save. Until 2026-12-09 either was attached like any slot.
            (docs.attach_document, {"node": hammers, "slot": "1-1-2-1"},
             "1-1-2-1 is a RESERVED slot — it names the anchor, which keeps its own filename. "
             "A reserved slot is not attached to a node: the two documents every sandbox "
             "holds are found by name, and the slot only records which lcl id each one has."),
            (docs.attach_document, {"node": hammers, "slot": "1-1-2-2"},
             "1-1-2-2 is a RESERVED slot — it names this sandbox's local domain log, which "
             "keeps its own filename. A reserved slot is not attached to a node: the two "
             "documents every sandbox holds are found by name, and the slot only records "
             "which lcl id each one has."),
            (docs.detach_document, {"node": hammers},
             f"{hammers} denotes no document, so there is nothing to detach"),
        ):
            with self.subTest(verb=verb.__name__, **named):
                self.assert_refused(sentence, verb, **named)


class GivingANodeAGlyph(_Home):
    def setUp(self) -> None:
        super().setUp()
        self.tools = self.define("tools")

    def test_a_glyph_is_one_the_tree_holds(self) -> None:
        held = ", ".join(sorted(self.log().icons()))
        for named, sentence in (
            ({"node": self.tools, "icon": ""},
             f"every node wears a glyph — choose another rather than none (this sandbox holds "
             f"{held})"),
            ({"node": self.tools, "icon": OBJECTS},
             f"'{OBJECTS}' is not a glyph — a glyph is a child of {GLYPHS}, and this sandbox "
             f"holds {held}"),
            ({"node": "1-9", "icon": f"{GLYPHS}-2"}, "1-9 is not a defined lcl node"),
            ({"node": self.tools, "icon": "", "library": "Gear"},
             "the glyph library holds no drawing titled 'Gear'"),
        ):
            with self.subTest(**named):
                self.assert_refused(sentence, docs.set_node_icon, **named)

    def test_a_drawing_of_the_glyph_library_is_brought_in_the_write_that_wears_it(self) -> None:
        self.sandbox(LIBRARY)
        drawn = self.create("gear", sandbox=LIBRARY)["slot"]
        names = self.names()
        answer = self.call(docs.set_node_icon, node=self.tools, icon="", library="Gear")
        slot = answer["icon"]
        self.assertEqual(answer, {"ok": True, "node": self.tools, "icon": slot, "title": "gear",
                                  "imported": True})
        log = self.log()
        self.assertEqual(slot, log.glyph_slot("gear"))
        self.assertEqual(log.icon_of(slot), slot, "a glyph slot wears itself")
        self.assertEqual(log.icon_of(self.tools), slot)
        self.assertEqual(self.names(), sorted([*names, slot]),
                         "the drawing is this sandbox's own document now, called its slot")
        copy = self.document(slot)
        self.assertEqual(copy.document_metadata["imported_from"], f"{LIBRARY}/{drawn}")
        self.assertEqual([row.raw for row in copy.rows],
                         [row.raw for row in self.document(drawn, sandbox=LIBRARY).rows])
        self.assert_the_anchor_denotes_the_tree()

        plants = self.define("plants")
        held = self.names()
        self.assertEqual(self.call(docs.set_node_icon, node=plants, icon="", library="gear"),
                         {"ok": True, "node": plants, "icon": slot, "title": "gear",
                          "imported": False},
                         "a title the tree holds is worn from where it is")
        self.assertEqual(self.names(), held)

    def test_whose_glyph_library_it_is_is_the_callers_to_name(self) -> None:
        for msn, title in ((HOME, "gear"), (OTHER, "cog")):
            self.sandbox(LIBRARY, msn)
            self.create(title, sandbox=LIBRARY, msn=msn)
        nobody = "the glyph library holds no drawing titled 'cog'"
        self.assert_refused(nobody, docs.set_node_icon, node=self.tools, icon="", library="cog")
        self.assert_refused(nobody, docs.set_node_icon, node=self.tools, icon="", library="cog",
                            glyph_owner=HOME)
        answer = self.call(docs.set_node_icon, node=self.tools, icon="", library="cog",
                           glyph_owner=OTHER)
        self.assertEqual((answer["ok"], answer["title"], answer["imported"]), (True, "cog", True))
        copy = self.document(answer["icon"])
        self.assertEqual(parse_canonical_document_id(str(copy.document_id)).msn_id, HOME,
                         "brought from another's library, the copy is the sandbox owner's")
        self.assertNotIn(answer["icon"], self.names(LIBRARY, OTHER))

    def test_and_so_it_is_for_each_verb_that_brings_a_drawing(self) -> None:
        self.sandbox(LIBRARY)
        self.create("gear", sandbox=LIBRARY)
        self.sandbox(LIBRARY, OTHER)
        for title in ("cog", "sprocket", "wheel"):
            self.create(title, sandbox=LIBRARY, msn=OTHER)
        words = self.define("words")
        for verb, title, named in (
            (docs.name_sandbox, "cog", {"title": "Home Base", "glyph": "cog"}),
            (docs.bring_glyphs, "sprocket", {"titles": ["sprocket"]}),
            (docs.grow_vocabulary, "wheel",
             {"parent_node": words, "kinds": (("Wheels", "wheel", ()),)}),
        ):
            with self.subTest(verb=verb.__name__):
                nobody = f"the glyph library holds no drawing titled {title!r}"
                self.assert_refused(nobody, verb, **named)
                self.assert_refused(nobody, verb, glyph_owner=HOME, **named)
                answer = self.call(verb, glyph_owner=OTHER, **named)
                self.assertTrue(answer["ok"], answer)
                slot = self.log().glyph_slot(title)
                self.assertTrue(slot, "the tree holds the drawing now")
                self.assertEqual(
                    parse_canonical_document_id(str(self.document(slot).document_id)).msn_id,
                    HOME, "brought from another's library, the copy is the sandbox owner's")
        self.assertEqual(self.log().icon_of(f"{words}-1"), self.log().glyph_slot("wheel"))


class NamingTheSandbox(_Home):
    def test_the_sandbox_is_named_once_and_a_plan_is_not_written(self) -> None:
        held = self.held()
        self.assertEqual(self.call(docs.name_sandbox, title="Home Base", apply=False),
                         {"ok": True, "node": "1-1-5",
                          "changes": ["retitle 1-1-5 'System' -> 'Home Base'"], "written": False})
        self.assertEqual(self.held(), held)
        self.assertEqual(self.call(docs.name_sandbox, title="Home Base", glyph="log"),
                         {"ok": True, "node": "1-1-5",
                          "changes": ["retitle 1-1-5 'System' -> 'Home Base'", "1-1-5 wears 'log'"],
                          "written": True})
        log = self.log()
        self.assertEqual((log.label_of("1-1-5"), log.icon_of("1-1-5")),
                         ("Home Base", log.glyph_slot("log")))
        self.assertEqual(log.sandbox_node, "1-1-5")
        held = self.held()
        self.assertEqual(self.call(docs.name_sandbox, title="Home Base", glyph="log"),
                         {"ok": True, "node": "1-1-5", "changes": [], "written": False})
        self.assertEqual(self.held(), held, "what the tree already says writes nothing")

    def test_the_channel_it_publishes_is_named_beside_it(self) -> None:
        self.assertEqual(self.call(docs.name_sandbox, title="Front Door", channel=True),
                         {"ok": True, "node": "1-1-6", "changes": ["define 1-1-6 'Front Door'"],
                          "written": True})
        self.assertEqual(self.log().label_of("1-1-6"), "Front Door")
        self.assert_the_anchor_denotes_the_tree()

    def test_a_channel_is_not_named_before_its_sandbox(self) -> None:
        self.without("1-1-5")
        self.assertFalse(self.log().sandbox_node)
        self.assert_refused("a channel's node sits beside the sandbox's; name the sandbox first",
                            docs.name_sandbox, title="Front Door", channel=True)
        self.assertEqual(self.call(docs.name_sandbox, title="Home Base"),
                         {"ok": True, "node": "1-1-5", "changes": ["define 1-1-5 'Home Base'"],
                          "written": True})
        self.assertTrue(self.call(docs.name_sandbox, title="Front Door", channel=True)["ok"])
        log = self.log()
        self.assertEqual((log.label_of("1-1-5"), log.label_of("1-1-6")),
                         ("Home Base", "Front Door"))
        self.assert_the_anchor_denotes_the_tree()

    def test_a_face_the_tree_does_not_hold_is_brought_from_the_library_or_refused(self) -> None:
        self.assert_refused("the glyph library holds no drawing titled 'Star'",
                            docs.name_sandbox, title="Home Base", glyph="Star")
        self.sandbox(LIBRARY)
        self.create("star", sandbox=LIBRARY)
        answer = self.call(docs.name_sandbox, title="Front Door", glyph="Star", channel=True)
        self.assertEqual(answer["changes"], ["define 1-1-6 'Front Door'",
                                             "bring 'Star' from the glyph library"])
        log = self.log()
        self.assertEqual(log.icon_of("1-1-6"), log.glyph_slot("star"))
        self.assertIn(log.glyph_slot("star"), self.names())

    def test_a_blank_name_is_refused(self) -> None:
        self.assert_refused("a document needs a title — it is what the tree and the picker show",
                            docs.name_sandbox, title=" ")


class BringingGlyphsAndGrowingAVocabulary(_Home):
    def setUp(self) -> None:
        super().setUp()
        self.sandbox(LIBRARY)
        for title in ("leaf", "nut"):
            self.create(title, sandbox=LIBRARY)

    def test_a_title_the_tree_holds_keeps_its_slot_and_one_it_lacks_is_brought(self) -> None:
        held = self.held()
        document = self.log().glyph_slot("document")
        self.assertEqual(self.call(docs.bring_glyphs, titles=["document"]),
                         {"ok": True, "slots": {"document": document}, "changes": [],
                          "written": False})
        planned = self.call(docs.bring_glyphs, titles=["document", "Leaf", ""], apply=False)
        self.assertEqual((planned["written"], len(planned["changes"])), (False, 1))
        self.assertEqual(self.held(), held)
        answer = self.call(docs.bring_glyphs, titles=["document", "Leaf", ""])
        leaf = answer["slots"]["Leaf"]
        self.assertEqual(answer, {"ok": True, "slots": {"document": document, "Leaf": leaf},
                                  "changes": [f"bring 'Leaf' to {leaf}"], "written": True})
        log = self.log()
        self.assertEqual((log.glyph_slot("leaf"), log.icon_of(leaf)), (leaf, leaf))
        self.assertIn(leaf, self.names())
        self.assert_the_anchor_denotes_the_tree()
        held = self.held()
        self.assertEqual(self.call(docs.bring_glyphs, titles=["Leaf"]),
                         {"ok": True, "slots": {"Leaf": leaf}, "changes": [], "written": False},
                         "a drawing the tree holds is looked at again only when that is asked")
        self.assertEqual(self.held(), held)

    def test_a_title_the_library_does_not_hold_brings_nothing(self) -> None:
        self.assert_refused("the glyph library holds no drawing titled 'Nothing'",
                            docs.bring_glyphs, titles=["leaf", "Nothing"])

    def test_one_drawing_is_brought_once_however_its_title_is_spelt(self) -> None:
        """A title is compared as the library keys it, so three spellings are one drawing.
        Until 2026-12-09 each spelling brought it again: three slots, all labelled alike."""
        glyphs, names = self.log().glyphs(), self.names()
        planned = self.call(docs.bring_glyphs, titles=["Leaf", "leaf", " LEAF", "nut"],
                            apply=False)
        self.assertEqual(len(planned["changes"]), 2)
        answer = self.call(docs.bring_glyphs, titles=["Leaf", "leaf", " LEAF", "nut"])
        leaf, nut = answer["slots"]["Leaf"], answer["slots"]["nut"]
        self.assertEqual(answer, {
            "ok": True, "slots": {"Leaf": leaf, "leaf": leaf, "LEAF": leaf, "nut": nut},
            "changes": [f"bring 'Leaf' to {leaf}", f"bring 'nut' to {nut}"], "written": True})
        log = self.log()
        self.assertEqual(sorted(set(log.glyphs()) - set(glyphs)), sorted([leaf, nut]))
        self.assertEqual(sorted(set(self.names()) - set(names)), sorted([leaf, nut]))
        self.assertEqual((log.glyph_slot("LEAF"), log.glyph_slot("nut")), (leaf, nut))
        self.assert_the_anchor_denotes_the_tree()

    def test_a_vocabulary_is_grown_in_one_write_each_word_wearing_its_glyph(self) -> None:
        words = self.define("words")
        kinds = (("Hand", "nut", (("Hammers", "nut", ()), ("Saws", "leaf", ()))),
                 ("Power", "", ()))
        held = self.held()
        planned = self.call(docs.grow_vocabulary, parent_node=words, kinds=kinds, apply=False)
        self.assertFalse(planned["written"])
        self.assertEqual(self.held(), held)
        answer = self.call(docs.grow_vocabulary, parent_node=words, kinds=kinds)
        log = self.log()
        nut, leaf = log.glyph_slot("nut"), log.glyph_slot("leaf")
        self.assertEqual(answer, {"ok": True, "written": True, "brought": [nut, leaf],
                                  "nodes": {"Hand": f"{words}-1", "Hand/Hammers": f"{words}-1-1",
                                            "Hand/Saws": f"{words}-1-2", "Power": f"{words}-2"}})
        self.assertEqual({node: (log.label_of(node), log.icon_of(node))
                          for node in answer["nodes"].values()},
                         {f"{words}-1": ("Hand", nut), f"{words}-1-1": ("Hammers", nut),
                          f"{words}-1-2": ("Saws", leaf),
                          f"{words}-2": ("Power", log.default_glyph())},
                         "a word keeps its case, and one given no glyph wears the sandbox's own")
        self.assertEqual(sorted(name for name in self.names() if name in (nut, leaf)),
                         sorted([nut, leaf]), "a drawing two words wear is brought once")
        self.assert_the_anchor_denotes_the_tree()

    def test_a_vocabulary_is_grown_into_an_empty_node_from_words(self) -> None:
        words, empty = self.define("words"), self.define("empty")
        self.define("already", words)
        for parent, kinds, sentence in (
            (words, (("More", "", ()),),
             f"{words} already has children; a vocabulary is grown into an empty node, and what "
             "is there now is somebody's"),
            (empty, (("two words", "", ()),),
             "'two words' is not a word: letters, digits and _, starting with a letter"),
            (empty, (("Same", "", ()), ("same", "", ())), f"'same' is named twice under {empty}"),
            (empty, (("a", "Nothing", ()),), "the glyph library holds no drawing titled 'Nothing'"),
            ("1-9", (("a", "", ()),), "1-9 is not a defined lcl node"),
        ):
            with self.subTest(parent=parent, kinds=kinds):
                self.assert_refused(sentence, docs.grow_vocabulary, parent_node=parent,
                                    kinds=kinds)


class WhatTheLibraryDrawsAgain(_Home):
    """A drawing a tree brought is a COPY. When the library draws it again the copy changes
    only when that is asked, and then in place: the same slot, the library's rows.

    The library is another instance's, as a hoster's is to the instances it hosts: the tree
    brings from it by naming its owner."""

    #: Who keeps the library.
    KEEPER = OTHER

    def setUp(self) -> None:
        super().setUp()
        self.sandbox(LIBRARY, self.KEEPER)
        self.in_library = self.create("leaf", sandbox=LIBRARY, msn=self.KEEPER)["slot"]
        self.first = self.draw("M 10 10 L 200 200")
        self.leaf = self.bring()["slots"]["leaf"]

    def draw(self, path: str) -> gl.Glyph:
        """The library draws its leaf as ``path``: the rows the glyph codec writes."""
        glyph = gl.glyph_from_path_data([path])
        held = self.document(self.in_library, msn=self.KEEPER, sandbox=LIBRARY)
        self.store.replace_documents_efficient(tenant_id=TENANT, replacements=[(
            str(held.document_id),
            provision.sandbox_document(self.KEEPER, LIBRARY, self.in_library, tuple(
                AuthoritativeDatumDocumentRow(datum_address=str(raw[0][0]), raw=raw)
                for raw in gl.rows_of(glyph)), role="glyph"))])
        return glyph

    def bring(self, **named) -> dict:
        return self.call(docs.bring_glyphs, titles=["leaf"], glyph_owner=self.KEEPER, **named)

    def drawn(self) -> gl.Glyph:
        return gl.glyph_of(self.document(self.leaf).rows)

    def test_what_was_brought_is_what_the_library_drew(self) -> None:
        self.assertEqual(self.drawn(), self.first)
        self.assertEqual(self.log().label_of(self.leaf), "leaf")
        self.assertEqual(parse_canonical_document_id(
            str(self.document(self.leaf).document_id)).msn_id, HOME)

    def test_the_copy_is_redrawn_only_when_that_is_asked_and_then_in_place(self) -> None:
        second = self.draw("M 10 10 L 300 300 L 10 300 Z")
        self.assertNotEqual(second, self.first)
        held, tree = self.held(), self.live()[TREE].document_id
        slots = {"leaf": self.leaf}
        self.assertEqual(self.bring(),
                         {"ok": True, "slots": slots, "changes": [], "written": False})
        change = f"redraw 'leaf' at {self.leaf} as the library draws it"
        self.assertEqual(self.bring(refresh=True, apply=False),
                         {"ok": True, "slots": slots, "changes": [change], "written": False})
        self.assertEqual((self.held(), self.drawn()), (held, self.first))

        self.assertEqual(self.bring(refresh=True),
                         {"ok": True, "slots": slots, "changes": [change], "written": True})
        self.assertEqual(self.drawn(), second)
        self.assertEqual(self.live()[TREE].document_id, tree, "the drawing alone is rewritten")
        self.assertEqual(self.log().label_of(self.leaf), "leaf")
        self.assert_the_anchor_denotes_the_tree()
        held = self.held()
        self.assertEqual(self.bring(refresh=True),
                         {"ok": True, "slots": slots, "changes": [], "written": False})
        self.assertEqual(self.held(), held)


class WhatItsOwnLibraryDrawsAgain(WhatTheLibraryDrawsAgain):
    """The same, where the instance keeps the library itself.

    The library is a sandbox called ``glyph``, and ``glyph`` is also the name of the numbering
    a drawing is spelled in. Every sandbox of a store made here is numbered as the base is, so
    this instance holds a sandbox whose NAME is one numbering and whose rows are another's. A
    drawing is read as a drawing all the same: the codec names the numbering it means, and is
    answered for that numbering and not for the sandbox of that name."""

    KEEPER = HOME

    def test_the_library_is_numbered_as_the_base_is_and_a_drawing_as_a_drawing(self) -> None:
        self.assertEqual(fr.claimed_namespace(HOME, LIBRARY), fr.MSL)
        with use_instance(HOME):
            self.assertEqual(self.drawn(), self.first)


class GroundingAField(_Home):
    def test_a_yes_no_field_is_grounded_once_and_only_the_anchor_is_rewritten(self) -> None:
        self.assertNotIn("connected", boolean_fields(self.live()["anchor"], namespace=fr.MSL))
        held, tree = self.held(), self.live()[TREE].document_id
        planned = self.call(docs.ground_yes_no_fields, fields=["connected"], apply=False)
        self.assertEqual((planned["ok"], planned["written"], len(planned["changes"])),
                         (True, False, 1))
        self.assertEqual(self.held(), held)
        answer = self.call(docs.ground_yes_no_fields, fields=["connected"])
        self.assertEqual(answer, {"ok": True, "changes": planned["changes"], "written": True})
        self.assertTrue(answer["changes"][0].endswith("connected-babelette"), answer)
        live = self.live()
        self.assertIn("connected", boolean_fields(live["anchor"], namespace=fr.MSL))
        self.assertEqual(live[TREE].document_id, tree, "the tree was not rewritten")
        self.assertEqual(self.names(), ["anchor", TREE, "seats"])
        self.assert_the_anchor_denotes_the_tree()
        held = self.held()
        self.assertEqual(self.call(docs.ground_yes_no_fields, fields=["connected"]),
                         {"ok": True, "changes": [], "written": False})
        self.assertEqual(self.held(), held)

    def test_the_monogram_and_the_bio_are_grounded_once_each(self) -> None:
        for verb, babelette in ((docs.ground_monogram_field, "monogram-babelette"),
                                (docs.ground_bio_field, "bio-babelette")):
            with self.subTest(verb=verb.__name__):
                tree = self.live()[TREE].document_id
                answer = self.call(verb)
                self.assertEqual((answer["ok"], answer["written"]), (True, True))
                self.assertTrue(answer["changes"][-1].endswith(babelette), answer)
                self.assertEqual(self.live()[TREE].document_id, tree)
                held = self.held()
                self.assertEqual(self.call(verb), {"ok": True, "changes": [], "written": False})
                self.assertEqual(self.held(), held)

    def test_a_plan_grounds_nothing(self) -> None:
        for verb, named in ((docs.ground_color_fields, {"fields": ["brand_color"]}),
                            (docs.ground_monogram_field, {}), (docs.ground_bio_field, {})):
            with self.subTest(verb=verb.__name__):
                held = self.held()
                planned = self.call(verb, apply=False, **named)
                self.assertEqual((planned["ok"], planned["written"]), (True, False))
                self.assertTrue(planned["changes"], "it says what it would ground")
                self.assertEqual(self.held(), held)
                self.assertEqual(self.call(verb, **named),
                                 {"ok": True, "changes": planned["changes"], "written": True})

    def shed(self, **changed) -> None:
        """A sandbox whose anchor was put in the store with no claim made for it."""
        anchor = provision.anchor_document(HOME, "shed", BASE)
        self.store.replace_documents_efficient(tenant_id=TENANT, replacements=[
            (None, dataclasses.replace(anchor, **changed) if changed else anchor)])
        self.assertEqual(fr.claimed_namespace(HOME, "shed"), "")

    def test_a_sandbox_nobody_claimed_is_numbered_by_its_anchor(self) -> None:
        """The registry numbers a sandbox by a claim held in the process. An anchor made from
        the base says which numbering it is whoever claimed what, so the verb asks it first,
        and tells the registry what it said."""
        self.shed()
        answer = self.call(docs.ground_yes_no_fields, sandbox="shed", fields=["connected"])
        self.assertEqual((answer["ok"], answer["written"]), (True, True), answer)
        self.assertEqual(fr.claimed_namespace(HOME, "shed"), fr.MSL)
        live, refused = write_kernel.load_live(self.store, ("anchor",), sandbox="shed",
                                               msn_id=HOME)
        self.assertIsNone(refused)
        self.assertIn("connected", boolean_fields(live["anchor"], namespace=fr.MSL))

    def test_a_sandbox_the_registry_has_no_numbering_for_is_refused(self) -> None:
        """An anchor that names no base says nothing of its numbering, and the registry knows
        none for a sandbox of this name. The verb says so: it does not raise, and it claims
        nothing."""
        self.shed(document_metadata={})
        for verb, named in ((docs.ground_yes_no_fields, {"fields": ["connected"]}),
                            (docs.ground_color_fields, {"fields": ["primary_color"]}),
                            (docs.ground_monogram_field, {}), (docs.ground_bio_field, {})):
            with self.subTest(verb=verb.__name__):
                self.assert_refused(f"shed: {NO_NUMBERING}", verb, sandbox="shed", **named)
        self.assertEqual(fr.claimed_namespace(HOME, "shed"), "")

    def test_and_so_is_a_headed_document_there(self) -> None:
        self.assertEqual(
            docs._head_row(self.store, PROFILE, sandbox="shed", msn_id=HOME, title="x",
                           node=OBJECTS),
            (None, f"shed cannot spell a {PROFILE} head: {NO_NUMBERING}"))

    def test_words_are_refused_there_in_the_same_sentence_and_nothing_is_made(self) -> None:
        """Both verbs that write a line ask the sandbox's numbering. Until 2026-12-10 the
        registry's error went up through them as an exception, which names the instance; a
        node with no slot had been given one for the words first; and a writing that existed
        was refused as "rows that are not text_note", its rows folded by another numbering."""
        self.library()
        with fr.instance_namespaces_isolated():
            # While it is numbered: a tree, a node with no slot, and a node with a writing.
            self.sandbox("shed")
            tools = self.define("tools", sandbox="shed")
            crew = self.define("crew", sandbox="shed")
            written = self.call(docs.save_node_note, sandbox="shed", node=crew, text="a line")
            self.assertTrue(written["ok"], written)
            anchor = self.live(sandbox="shed")["anchor"]
            self.store.replace_documents_efficient(tenant_id=TENANT, replacements=[
                (str(anchor.document_id), dataclasses.replace(anchor, document_metadata={}))])
        self.assertEqual(fr.claimed_namespace(HOME, "shed"), "", "and now nobody knows it")
        held = self.held()
        for what, verb, named in (
            ("a node with no slot", docs.save_node_note, {"node": tools, "text": "a line"}),
            ("a node that holds a writing", docs.save_node_note, {"node": crew, "text": "more"}),
            ("the writing by its name", notes.save_note, {"name": written["name"], "text": "more"}),
        ):
            with self.subTest(what=what):
                answer = self.call(verb, sandbox="shed", **named)
                self.assertEqual(answer, _refused(f"shed: {NO_NUMBERING}"))
                self.assertNotIn(HOME, answer["error"])
        self.assertEqual(self.held(), held, "no slot is made, and no line is replaced")
        self.assertEqual(fr.claimed_namespace(HOME, "shed"), "")

    def test_every_numbering_keeps_the_field_a_line_is_carried_by(self) -> None:
        """So where a line is spelled, the one lookup that can fail is the sandbox's numbering,
        and the sentence for it is the true one."""
        for numbering in fr.FIELD_ADDRESS:
            with self.subTest(numbering=numbering):
                self.assertTrue(fr.marker_in(numbering, "title").startswith("rf."))

    def test_the_sentence_names_nobody(self) -> None:
        """The registry's own sentence names the instance the tree was loaded from. A caller
        that named no msn was told whose sandbox it had asked about."""
        self.shed(document_metadata={})
        answer = docs.ground_bio_field(self.store, sandbox_id="shed")
        self.assertEqual(answer, _refused(f"shed: {NO_NUMBERING}"))
        self.assertNotIn(HOME, answer["error"])

    def test_what_a_lookup_raised_is_said_as_a_sentence(self) -> None:
        """A ``KeyError`` printed is the repr of what it was raised with. Until 2026-12-09 a
        refusal carried it, quotation marks and all."""
        for raised, said in (
            (KeyError("field 'hue' is not defined for namespace 'msl'"),
             "field 'hue' is not defined for namespace 'msl'"),
            (KeyError("hue"), "its numbering keeps no field 'hue'"),
            (KeyError(), ""),
            (ValueError("the msl namespace gives 'hue' no address"),
             "the msl namespace gives 'hue' no address"),
        ):
            with self.subTest(raised=repr(raised)):
                self.assertEqual(docs._words_of(raised), said)

    def test_a_claim_that_contradicts_the_anchor_stops_the_write(self) -> None:
        """Two answers to which numbering a sandbox speaks do not average: read by either,
        every cell of the other is another field. Nothing is written until they agree."""
        self.shed()
        fr.register_instance_namespace(HOME, "shed", fr.FARM, source="this test")
        self.assert_refused(
            "shed's anchor is made from the MSL base, and this process holds another numbering "
            "for that sandbox; nothing is written until they agree",
            docs.ground_yes_no_fields, sandbox="shed", fields=["connected"])
        self.assertEqual(fr.claimed_namespace(HOME, "shed"), fr.FARM)

    def test_a_field_the_sandboxes_numbering_does_not_keep_is_refused(self) -> None:
        self.assert_refused("system: the msl namespace gives 'primary_color' no address",
                            docs.ground_color_fields, fields=["primary_color"])


class FilingADocumentMadeElsewhere(_Home):
    def setUp(self) -> None:
        super().setUp()
        self.rows = (_row("4-1-1", TITLE, encode_label_bits("north bed")),)
        self.keep(provision.sandbox_document(HOME, SANDBOX, "beds", self.rows, role="fixture"))

    def test_it_is_given_a_slot_and_renamed_to_it(self) -> None:
        tools = self.define("tools")
        answer = self.call(docs.file_document, name="beds", title="The beds", node=tools)
        self.assertEqual(answer, {"ok": True, "slot": FIRST, "title": "The beds", "node": tools,
                                  "renamed": True, "was": "beds"})
        self.assertEqual(self.names(), [FIRST, "anchor", TREE, "seats"])
        self.assertEqual([row.raw for row in self.document(FIRST).rows],
                         [row.raw for row in self.rows], "the same rows, under the slot's name")
        log = self.log()
        self.assertEqual((log.slots()[FIRST].label, log.denotation_of(tools)), ("The beds", FIRST))
        self.assert_the_anchor_denotes_the_tree()

    def test_a_name_the_code_looks_a_document_up_by_is_not_filed(self) -> None:
        """Filing renames a document to its slot. The anchor and the tree are found by their
        names, and so is the document that keeps the instance's seats: the door an MPI
        call is answered at reads it by that name."""
        for name in ("anchor", TREE, SEATS_DOCUMENT):
            with self.subTest(name=name):
                sentence = (f"{name!r} is a name the code looks documents up by, so filing it "
                            "would rename it out from under whatever declares it")
                self.assertEqual(docs.may_file(self.store, name=name, sandbox=SANDBOX,
                                               msn_id=HOME), sentence)
                self.assert_refused(sentence, docs.file_document, name=name, title="Filed")
        self.assertEqual(self.names(), ["anchor", "beds", TREE, "seats"])

    def test_a_name_that_is_an_address_or_no_name_or_no_document_is_not_filed(self) -> None:
        self.assertEqual(docs.may_file(self.store, name="beds", sandbox=SANDBOX, msn_id=HOME), "")
        self.assertEqual(docs.may_file(self.store, name="", sandbox=SANDBOX, msn_id=HOME),
                         "no document named")
        self.assertEqual(
            docs.may_file(self.store, name="1-2-3", sandbox=SANDBOX, msn_id=HOME),
            "'1-2-3' is already an address, and an address is a denotation — the registrar "
            "names each of its documents for the msn node it profiles")
        self.assertIn("is the archetype library",
                      docs.may_file(self.store, name="beds", sandbox=arc.ARCHETYPE_SANDBOX,
                                    msn_id=HOME))
        self.assert_refused("system holds no document named 'nothing'", docs.file_document,
                            name="nothing", title="Filed")
        self.assert_refused("a document needs a title — it is what the tree and the picker show",
                            docs.file_document, name="beds", title="")


    def test_a_document_another_pins_by_name_is_not_filed(self) -> None:
        """A sources manifest names what it reads BY NAME, so a rename the tree is happy with
        would leave the pin naming nothing."""
        self.keep(provision.sandbox_document(
            HOME, SANDBOX, "sources",
            (_row("4-1-1", TITLE, encode_label_bits("the beds"), label="beds"),), role="fixture"))
        sentence = ("system/sources pins 'beds' by name; re-point or retire that row before "
                    "filing this document")
        with use_instance(HOME):
            self.assertEqual(docs.may_file(self.store, name="beds", sandbox=SANDBOX, msn_id=HOME),
                             sentence)
        self.assert_refused(sentence, docs.file_document, name="beds", title="The beds")

    def test_a_manifest_kept_in_the_archetype_library_pins_nothing(self) -> None:
        """The pins read are those of every sandbox the instance works in. The archetype
        library is not one of them: it holds blank kinds every sandbox reads, and it is not
        read for pins. The same manifest in a sandbox the instance works in is."""
        manifest = (_row("4-1-1", TITLE, encode_label_bits("the beds"), label="beds"),)
        self.library()
        self.keep(provision.sandbox_document(HOME, arc.ARCHETYPE_SANDBOX, "sources", manifest,
                                             role="fixture"))
        self.assertIn(arc.ARCHETYPE_SANDBOX,
                      self.store.sandbox_names(tenant_id=TENANT, msn_id=HOME))
        self.assertEqual(docs.may_file(self.store, name="beds", sandbox=SANDBOX, msn_id=HOME), "")
        self.assertEqual(docs.may_file(self.store, name="beds", sandbox=SANDBOX), "",
                         "nor for a caller that names nobody")
        self.sandbox("garden")
        self.keep(provision.sandbox_document(HOME, "garden", "sources", manifest, role="fixture"))
        self.assertEqual(
            docs.may_file(self.store, name="beds", sandbox=SANDBOX, msn_id=HOME),
            "garden/sources pins 'beds' by name; re-point or retire that row before filing "
            "this document")

    def test_whose_manifests_are_read_is_the_instance_the_caller_names(self) -> None:
        """Two instances hold a sandbox of this name, and one of them pins the document.
        Asked for that instance, the answer is its own whoever is in scope, and with nobody
        in scope. Asked of whoever is in scope, the other instance's manifests were read,
        the pin went unseen, and the document was renamed out from under it."""
        self.sandbox(SANDBOX, OTHER)
        self.keep(provision.sandbox_document(
            HOME, SANDBOX, "sources",
            (_row("4-1-1", TITLE, encode_label_bits("the beds"), label="beds"),), role="fixture"))
        sentence = ("system/sources pins 'beds' by name; re-point or retire that row before "
                    "filing this document")
        held = self.held()
        for scope in (HOME, OTHER, ""):
            with self.subTest(scope=scope or "nobody"):
                def asked(verb, scope=scope, **named):
                    if not scope:
                        return verb(self.store, msn_id=HOME, **named)
                    with use_instance(scope):
                        return verb(self.store, msn_id=HOME, **named)

                self.assertEqual(asked(docs.may_file, name="beds", sandbox=SANDBOX), sentence)
                self.assertEqual(asked(docs.file_document, sandbox_id=SANDBOX, name="beds",
                                       title="The beds"), _refused(sentence))
                self.assertEqual(self.held(), held)

    def test_and_for_a_caller_that_names_nobody_it_is_the_instance_the_tree_was_read_from(
            self) -> None:
        """Only this instance holds a ``system``, so the tree read is its own whoever is in
        scope. The manifests read are that instance's too, and not those of the instance in
        scope, which keeps sandboxes of its own and pins nothing."""
        self.sandbox("garden", OTHER)
        self.keep(provision.sandbox_document(
            HOME, SANDBOX, "sources",
            (_row("4-1-1", TITLE, encode_label_bits("the beds"), label="beds"),), role="fixture"))
        held = self.held()
        sentence = ("system/sources pins 'beds' by name; re-point or retire that row before "
                    "filing this document")
        with use_instance(OTHER):
            answer = docs.file_document(self.store, sandbox_id=SANDBOX, name="beds",
                                        title="The beds")
            asked = docs.may_file(self.store, name="beds", sandbox=SANDBOX)
        self.assertEqual(answer, _refused(sentence))
        self.assertEqual(asked, sentence, "and the question, asked on its own, is answered "
                                          "for the one instance that holds the sandbox")
        self.assertEqual(docs.may_file(self.store, name="beds", sandbox=SANDBOX), sentence)
        self.assertEqual(self.held(), held)

    def test_among_several_that_hold_the_name_the_scope_says_whose(self) -> None:
        """A scope says which of several, and that is all it says: the pins read for a caller
        that names nobody are those of the instance in scope only where the name is shared."""
        self.sandbox(SANDBOX, OTHER)
        self.keep(provision.sandbox_document(
            HOME, SANDBOX, "sources",
            (_row("4-1-1", TITLE, encode_label_bits("the beds"), label="beds"),), role="fixture"))
        with use_instance(HOME):
            self.assertEqual(docs.may_file(self.store, name="beds", sandbox=SANDBOX),
                             "system/sources pins 'beds' by name; re-point or retire that row "
                             "before filing this document")
        with use_instance(OTHER):
            self.assertEqual(docs.may_file(self.store, name="beds", sandbox=SANDBOX), "")

    def test_where_the_scope_says_whose_it_is_that_instances_document_and_its_slots(self) -> None:
        """Two instances hold a sandbox of this name. The caller names nobody and the
        instance in scope says whose, as a page drawn for that instance asks.

        The documents listed are that instance's. Listed by the sandbox's NAME they were
        both instances': the slot this tree mints next read as taken, because the other
        instance had filed a document there, and with no such slot in the way the document
        renamed was whichever of the two the index listed last."""
        self.sandbox(SANDBOX, OTHER)
        theirs_rows = (_row("4-1-1", TITLE, encode_label_bits("south bed")),)
        self.keep(provision.sandbox_document(OTHER, SANDBOX, "beds", theirs_rows, role="fixture"),
                  provision.sandbox_document(OTHER, SANDBOX, FIRST, theirs_rows, role="fixture"))
        theirs = self.of(OTHER)
        with use_instance(HOME):
            answer = docs.file_document(self.store, sandbox_id=SANDBOX, name="beds",
                                        title="The beds")
        self.assertEqual(answer, {"ok": True, "slot": FIRST, "title": "The beds", "node": "",
                                  "renamed": True, "was": "beds"})
        self.assertEqual(self.names(), [FIRST, "anchor", TREE, "seats"])
        self.assertEqual([row.raw for row in self.document(FIRST).rows],
                         [row.raw for row in self.rows], "its own rows, under the slot's name")
        self.assertEqual(self.of(OTHER), theirs, "the other instance's books are as they were")
        self.assert_the_anchor_denotes_the_tree()

    def test_and_each_of_two_that_hold_the_name_files_its_own(self) -> None:
        """Both keep a document called ``beds``. Each, in scope and naming nobody, files its
        own: listed by the sandbox's name there was one ``beds`` for both of them."""
        self.sandbox(SANDBOX, OTHER)
        theirs_rows = (_row("4-1-1", TITLE, encode_label_bits("south bed")),)
        self.keep(provision.sandbox_document(OTHER, SANDBOX, "beds", theirs_rows, role="fixture"))
        for msn, rows in ((HOME, self.rows), (OTHER, theirs_rows)):
            with self.subTest(in_scope="the first" if msn == HOME else "the second"):
                with use_instance(msn):
                    answer = docs.file_document(self.store, sandbox_id=SANDBOX, name="beds",
                                                title="The beds")
                self.assertEqual(answer, {"ok": True, "slot": FIRST, "title": "The beds",
                                          "node": "", "renamed": True, "was": "beds"})
                filed = self.store.read_authoritative_document(
                    tenant_id=TENANT, document_id=self.store.document_id_for(
                        tenant_id=TENANT, msn_id=msn, sandbox=SANDBOX, name=FIRST))
                self.assertEqual([row.raw for row in filed.rows], [row.raw for row in rows])
        self.assertEqual(self.names(), [FIRST, "anchor", TREE, "seats"])

    def test_it_is_filed_for_the_instance_named_with_nobody_in_scope(self) -> None:
        self.sandbox(SANDBOX, OTHER)
        theirs = self.of(OTHER)
        self.assertEqual(docs.may_file(self.store, name="beds", sandbox=SANDBOX, msn_id=HOME), "")
        answer = docs.file_document(self.store, sandbox_id=SANDBOX, msn_id=HOME, name="beds",
                                    title="The beds")
        self.assertEqual(answer, {"ok": True, "slot": FIRST, "title": "The beds", "node": "",
                                  "renamed": True, "was": "beds"})
        self.assertEqual(self.names(), [FIRST, "anchor", TREE, "seats"])
        self.assertEqual(self.of(OTHER), theirs)

    def test_with_nobody_named_a_name_several_hold_is_refused_and_names_none_of_them(self) -> None:
        self.sandbox(SANDBOX, OTHER)
        answer = docs.may_file(self.store, name="beds", sandbox=SANDBOX)
        self.assertEqual(answer, "2 instances hold a sandbox named 'system'; the write needs "
                                 "the msn_id to land in the right books")
        for msn in (HOME, OTHER):
            self.assertNotIn(msn, answer, "it names neither of them")

    def test_it_is_not_filed_on_a_node_that_may_take_none(self) -> None:
        tools = self.define("tools")
        self.define("hammers", tools)
        self.assert_refused(
            f"{tools} has children, and a node with children takes no document. Add the "
            "document to one of them, or insert a group above it.",
            docs.file_document, name="beds", title="The beds", node=tools)
        self.assertIn("beds", self.names())


class KeepingAFile(_Home):
    BLOB = b"\x89PNG\r\n\x1a\n a picture, byte for byte \x00\xff"

    def test_a_file_is_a_document_named_for_its_sandbox_and_slot_and_reads_back(self) -> None:
        digest = hashlib.sha256(self.BLOB).hexdigest()
        names = self.names()
        answer = self.call(docs.file_artifact, name="A photo", blob=self.BLOB)
        slot = f"{IMAGES}-1"
        self.assertEqual(answer, {
            "ok": True, "slot": slot, "title": "A photo", "kind": "image", "node": "",
            "document_id": f"art.{HOME}.{SANDBOX}_{slot}.{digest}", "bytes": len(self.BLOB),
            "sha256": digest})
        self.assertEqual(self.files(), {slot: self.BLOB})
        self.assertEqual(self.names(), names, "a file is kept beside the sandbox's documents")
        kept = self.store.read_artifact_document(tenant_id=TENANT,
                                                 document_id=answer["document_id"])
        self.assertEqual(kept.document_metadata,
                         {"title": "A photo", "artifact_kind": "image", "bytes": len(self.BLOB),
                          "sha256": digest, "sandbox": SANDBOX}, "the file says what it is")
        log = self.log()
        self.assertEqual(log.artifacts()[slot].label, "A photo")
        self.assertEqual(log.icon_of(slot), log.glyph_slot("document"))
        self.assert_the_anchor_denotes_the_tree()

    def test_a_file_kept_on_a_node_is_what_the_node_denotes(self) -> None:
        tools = self.define("tools")
        answer = self.call(docs.file_artifact, name="A memo", blob=b"hello", kind="memo",
                           node=tools)
        self.assertEqual((answer["kind"], answer["node"], answer["slot"]),
                         ("memo", tools, f"{MEMOS}-1"), "a memo is kept among the memos")
        log = self.log()
        self.assertEqual((log.denotation_of(tools), log.node_of_artifact(answer["slot"])),
                         (answer["slot"], tools))

    def test_many_files_are_kept_in_one_write_of_the_tree(self) -> None:
        answer = self.call(docs.file_artifacts, items=[
            {"name": "One", "blob": b"1"}, {"name": "Two", "blob": b"22", "kind": "record"},
            {"name": "Three", "blob": b"333"}])
        self.assertEqual([(item["name"], item["slot"], item["bytes"]) for item in answer["slots"]],
                         [("One", f"{IMAGES}-1", 1), ("Two", f"{RECORDS}-1", 2),
                          ("Three", f"{IMAGES}-2", 3)])
        self.assertEqual(self.files(), {f"{IMAGES}-1": b"1", f"{IMAGES}-2": b"333",
                                        f"{RECORDS}-1": b"22"})
        self.assertEqual({slot: entry.label for slot, entry in self.log().artifacts().items()},
                         {f"{IMAGES}-1": "One", f"{IMAGES}-2": "Three", f"{RECORDS}-1": "Two"})
        self.assert_the_anchor_denotes_the_tree()

    def test_each_sandbox_of_an_instance_keeps_its_own_first_file(self) -> None:
        self.sandbox("garden")
        mine = self.call(docs.file_artifact, name="Here", blob=b"system's")
        theirs = self.call(docs.file_artifact, sandbox="garden", name="There", blob=b"garden's")
        self.assertEqual(mine["slot"], theirs["slot"], "each tree mints its first image there")
        self.assertNotEqual(mine["document_id"], theirs["document_id"])
        self.assertEqual(self.files(), {mine["slot"]: b"system's"})
        self.assertEqual(self.files("garden"), {theirs["slot"]: b"garden's"})

    def test_what_is_refused_keeps_nothing(self) -> None:
        tools = self.define("tools")
        self.define("hammers", tools)
        for named, sentence in (
            ({"name": "x", "blob": b""}, "an artifact needs bytes: nothing was uploaded"),
            ({"name": "x", "blob": b"1", "kind": "song"},
             "'song' is not an artifact kind — the branch holds image, record, video, memo"),
            ({"name": " ", "blob": b"1"},
             "a document needs a title — it is what the tree and the picker show"),
            ({"name": "x", "blob": b"1", "node": tools},
             f"{tools} has children, and a node with children takes no document. Add the "
             "document to one of them, or insert a group above it."),
        ):
            with self.subTest(**named):
                self.assert_refused(sentence, docs.file_artifact, **named)
        for items, sentence in (
            ([], "nothing to file"),
            ([{"name": "One", "blob": b"1"}, {"name": "Two", "blob": b""}],
             "item 2: an artifact needs bytes"),
            ([{"name": "One", "blob": b"1", "kind": "song"}],
             "item 1: 'song' is not an artifact kind"),
        ):
            with self.subTest(items=len(items)):
                self.assert_refused(sentence, docs.file_artifacts, items=items)
        self.assertEqual(self.files(), {})


class PinningASource(_Home):
    def setUp(self) -> None:
        super().setUp()
        self.sandbox("garden")
        self.keep(provision.sandbox_document(
            HOME, "garden", "beds", (_row("4-1-1", TITLE, encode_label_bits("north bed")),),
            role="fixture"))

    def version(self, msn: str = HOME) -> str:
        return parse_canonical_document_id(
            str(self.document("beds", sandbox="garden", msn=msn).document_id)).version_hash

    def test_another_sandboxes_document_is_pinned_at_the_version_it_has(self) -> None:
        answer = self.call(docs.declare_tree_source, declared_name="garden_beds")
        pin = f"{SOURCES}-1"
        self.assertEqual(answer, {
            "ok": True, "sandbox_id": SANDBOX, "declared_name": "garden_beds",
            "owner_sandbox": "garden", "owner_msn": HOME, "node": pin,
            "title": f"{HOME}.garden_beds", "pin": self.version(), "hashed": True,
            "document_id": self.document("beds", sandbox="garden").document_id})
        log = self.log()
        entry = log.sources()[pin]
        self.assertEqual((entry.label, entry.hash), (f"{HOME}.garden_beds", self.version()))
        self.assertEqual(log.icon_of(pin), log.glyph_slot("link"),
                         "a pin wears the link, where the tree holds no mark of its own for one")
        self.assertNotEqual(log.glyph_slot("link"), log.default_glyph())
        self.assert_the_anchor_denotes_the_tree()
        self.assert_refused(f"system already pins {HOME}.garden_beds; re-pin it rather than "
                            "declaring it twice", docs.declare_tree_source,
                            declared_name="garden_beds")
        tools = self.define("tools")
        self.assertTrue(self.call(docs.attach_document, node=tools, slot=pin)["ok"])
        self.assertEqual(self.log().denotation_of(tools), pin, "a node is pointed at a pin too")

    def test_a_name_that_says_no_sandbox_or_no_document_pins_nothing(self) -> None:
        for declared, sentence in (
            ("", "a source name is required, as <sandbox>_<document>"),
            ("nowhere_beds", "'nowhere_beds' does not name a sandbox this store holds — a source "
                             "is spelled <sandbox>_<document>"),
            ("garden_paths", "no instance holds a document called 'paths' in garden"),
            # The store's door reads a blank name as "any document", and every sandbox holds
            # one: nobody holds a document with no name.
            ("garden_", "no instance holds a document called '' in garden"),
        ):
            with self.subTest(declared=declared):
                self.assert_refused(sentence, docs.declare_tree_source, declared_name=declared)

    def test_where_two_instances_hold_one_of_that_name_the_pin_says_whose(self) -> None:
        self.sandbox("garden", OTHER)
        self.keep(provision.sandbox_document(
            OTHER, "garden", "beds", (_row("4-1-1", TITLE, encode_label_bits("south bed")),),
            role="fixture"))
        self.assertNotEqual(self.version(OTHER), self.version(HOME))
        self.assert_refused("2 instances hold garden/beds; name owner_msn so the pin says whose "
                            "document it means", docs.declare_tree_source,
                            declared_name="garden_beds")
        answer = self.call(docs.declare_tree_source, declared_name="garden_beds", owner_msn=OTHER)
        self.assertEqual((answer["ok"], answer["owner_msn"], answer["title"], answer["pin"]),
                         (True, OTHER, f"{OTHER}.garden_beds", self.version(OTHER)))
        self.assert_refused(f"{OTHER} holds no 'paths' in garden, so there is nothing to pin",
                            docs.declare_tree_source, declared_name="garden_paths",
                            owner_msn=OTHER)


class WritingOnANode(_Home):
    def setUp(self) -> None:
        super().setUp()
        self.library()
        self.tools, self.plants = self.define("tools"), self.define("plants")

    def text(self, slot: str, *, msn: str = HOME, sandbox: str = SANDBOX) -> str:
        """The lines of the writing at ``slot``, read as its instance reads them."""
        with use_instance(msn):
            archetype = arc.registry_for(self.store.read_documents_by_sandbox(
                tenant_id=TENANT, sandbox=arc.ARCHETYPE_SANDBOX)).get(note_books.NOTE_ARCHETYPE)
            return note_books.note_text(self.document(slot, msn=msn, sandbox=sandbox),
                                        sandbox=sandbox, archetype=archetype)

    def test_a_node_with_no_writing_is_given_its_slot_and_its_lines_then_replaced(self) -> None:
        first = self.call(docs.save_node_note, node=self.tools, text="a hammer\nand a saw")
        self.assertEqual((first["ok"], first["name"], first["lines"]), (True, FIRST, 2))
        log = self.log()
        self.assertEqual((log.denotation_of(self.tools), log.slots()[FIRST].label),
                         (FIRST, "tools"), "the slot is titled as the node is")
        self.assertEqual(self.text(FIRST), "a hammer\nand a saw")
        self.assertEqual(self.document(FIRST).document_metadata["archetype"],
                         note_books.NOTE_ARCHETYPE)
        again = self.call(docs.save_node_note, node=self.tools, text="only a chisel")
        self.assertEqual((again["name"], again["lines"]), (FIRST, 1))
        self.assertEqual(self.text(FIRST), "only a chisel", "the lines are replaced whole")
        self.assertEqual(sorted(self.log().slots()), ["1-1-2-1", "1-1-2-2", FIRST],
                         "a node keeps the slot it has")
        self.assert_the_anchor_denotes_the_tree()

    def test_a_slot_with_no_document_behind_it_is_given_one(self) -> None:
        """A node may denote a slot nothing was ever written at. The verb then creates the
        document, and says which node and which answer it wrote."""
        slot = self.empty_slot("empty")
        self.assertTrue(self.call(docs.attach_document, node=self.tools, slot=slot)["ok"])
        self.assertIsNone(self.document(slot))
        answer = self.call(docs.save_node_note, node=self.tools, text="first words")
        document = self.document(slot)
        self.assertEqual(answer, {"ok": True, "name": slot, "node": self.tools, "option": "",
                                  "document_id": document.document_id, "lines": 1})
        self.assertEqual(self.text(slot), "first words")
        self.assertEqual(document.document_metadata, {"archetype": note_books.NOTE_ARCHETYPE})

    def test_an_answer_is_a_writing_of_its_own_titled_for_the_node_and_the_option(self) -> None:
        self.assertEqual(self.call(docs.save_node_note, node=self.plants, text="do ferns like shade?"
                                   )["name"], FIRST)
        yes = self.call(docs.save_node_note, node=self.plants, text="they do", option="Yes")
        self.assertEqual(yes["name"], SECOND)
        self.assertEqual(self.log().slots()[SECOND].label, f"{self.plants} yes")
        again = self.call(docs.save_node_note, node=self.plants, text="they really do",
                          option="yes")
        self.assertEqual(again["name"], SECOND, "an option names one writing, however it is spelt")
        self.assertEqual((self.text(FIRST), self.text(SECOND)),
                         ("do ferns like shade?", "they really do"))
        self.assertEqual(self.log().denotation_of(self.plants), FIRST,
                         "the node denotes its own writing, not its answers")

    def test_what_is_refused_writes_nothing(self) -> None:
        for named, sentence in (
            ({"node": "", "text": "x"}, "a node note needs the node it is about"),
            ({"node": "1-9-9", "text": "x"}, "'1-9-9' is not a node this sandbox's lcl defines"),
            ({"node": self.tools, "text": "x", "option": "!!!"},
             "'!!!' has nothing storable in it — an option is named with letters and digits"),
        ):
            with self.subTest(**named):
                self.assert_refused(sentence, docs.save_node_note, **named)
        held = self.held()
        self.assertEqual(
            docs.save_node_note(self.store, sandbox_id="", node=self.tools, text="x"),
            _refused("no sandbox selected; a note has to be written in someone's shelf"))
        self.assertEqual(self.held(), held)

    def test_a_sandbox_one_instance_holds_needs_no_msn_and_one_two_hold_does(self) -> None:
        answer = docs.save_node_note(self.store, sandbox_id=SANDBOX, node=self.tools, text="mine")
        self.assertEqual((answer["ok"], answer["name"]), (True, FIRST))
        for msn in (HOME, OTHER):
            self.sandbox("garden", msn)
            self.define("beds", sandbox="garden", msn=msn)
        held = self.held()
        self.assertEqual(
            docs.save_node_note(self.store, sandbox_id="garden", node="1-3-1", text="whose?"),
            _refused(AMBIGUOUS), "the sentence every write verb gives, and it names nobody")
        self.assertEqual(self.held(), held)
        others = self.of(OTHER)
        written = self.call(docs.save_node_note, sandbox="garden", scope=OTHER, node="1-3-1",
                            text="north bed")
        self.assertEqual((written["ok"], written["name"]), (True, FIRST))
        self.assertEqual(self.of(OTHER), others, "the instance named, whoever is in scope")
        self.assertEqual(self.text(FIRST, sandbox="garden"), "north bed")

    def test_among_several_that_hold_the_name_the_scope_says_whose(self) -> None:
        """The store's own order, which every other write verb already followed: the msn
        named, else the one holder, else the instance in scope. Until 2026-12-09 this verb
        asked the store who held the name and never asked who was in scope."""
        for msn in (HOME, OTHER):
            self.sandbox("garden", msn)
            self.define("beds", sandbox="garden", msn=msn)
        mine = self.of(HOME)
        with use_instance(OTHER):
            written = docs.save_node_note(self.store, sandbox_id="garden", node="1-3-1",
                                          text="south bed")
        self.assertEqual((written["ok"], written["name"]), (True, FIRST))
        self.assertEqual(self.of(HOME), mine)
        self.assertEqual(self.text(FIRST, msn=OTHER, sandbox="garden"), "south bed")
        with use_instance(OTHER):
            # One holder: the scope says which among several, and never narrows.
            alone = docs.save_node_note(self.store, sandbox_id=SANDBOX, node=self.tools,
                                        text="a hammer")
        self.assertEqual((alone["ok"], alone["name"]), (True, FIRST))
        self.assertEqual(self.text(FIRST), "a hammer")

    def test_a_sandbox_nobody_holds_has_no_tree_to_write_in(self) -> None:
        held = self.held()
        for scope in ("", OTHER):
            with self.subTest(scope=scope), use_instance(scope or HOME):
                self.assertEqual(
                    docs.save_node_note(self.store, sandbox_id="nowhere", node="1-3-1",
                                        text="x"),
                    _refused("nowhere has no local domain, so it can hold no writing"))
        self.assertEqual(self.held(), held)

    def test_a_node_that_may_hold_no_writing_is_given_no_slot(self) -> None:
        hammers = self.define("hammers", self.tools)
        self.assertTrue(hammers)
        self.assert_refused(
            f"{self.tools} has children, and a node with children takes no document. Add the "
            "document to one of them, or insert a group above it.",
            docs.save_node_note, node=self.tools, text="a line")


class WritingOnANodeWhereTheStoreHoldsNoArchetypes(_Home):
    def test_the_text_is_refused_and_no_slot_is_made_for_it(self) -> None:
        """What a store made by ``init`` does today: it holds no library of archetypes, so no
        line can be checked against the one a writing's rows are. The text is refused, and
        nothing is made for it.

        Until 2026-12-09 the slot was minted and its blank document made BEFORE the text was
        judged, so the refusal left an empty document on the node. That was stated here "so
        that giving such a store its writing changes this test knowingly"; this is the
        refusal put right, and the store still has no library to write a line against."""
        tools = self.define("tools")
        for named in ({"text": "a line"}, {"text": "an answer", "option": "yes"}):
            with self.subTest(**named):
                self.assert_refused("this store has no text_note archetype; mint the library "
                                    "first", docs.save_node_note, node=tools, **named)
        log = self.log()
        self.assertEqual((log.denotation_of(tools), sorted(log.slots())),
                         ("", ["1-1-2-1", "1-1-2-2"]))


class WritingOnANodeALineTheArchetypeDoesNotTake(_Home):
    """A library whose ``text_note`` wants a row to name a node as well as a line: no line of
    a writing folds to a row it covers."""

    def setUp(self) -> None:
        super().setUp()
        self.keep(
            provision.anchor_document(HOME, arc.ARCHETYPE_SANDBOX, BASE),
            provision.sandbox_document(
                HOME, arc.ARCHETYPE_SANDBOX, note_books.NOTE_ARCHETYPE,
                (_row("4-2-1", TITLE, arc.REQUIRED_FILLER, NODE, arc.REQUIRED_FILLER,
                      label=note_books.NOTE_ARCHETYPE),),
                role=arc.ROLE_VALUE))
        self.tools = self.define("tools")

    def refused(self, **named) -> None:
        held = self.held()
        answer = self.call(docs.save_node_note, node=self.tools, **named)
        self.assertEqual((answer["ok"], set(answer)), (False, {"ok", "error"}), answer)
        self.assertTrue(answer["error"].startswith("line 1 would fold to "), answer)
        self.assertTrue(answer["error"].endswith(", which text_note does not cover"), answer)
        self.assertEqual(self.held(), held, "nothing is made for a text that is refused")

    def test_no_slot_is_made_for_a_node_that_has_none(self) -> None:
        self.refused(text="a line")
        self.refused(text="an answer", option="yes")
        self.assertEqual(sorted(self.log().slots()), ["1-1-2-1", "1-1-2-2"])

    def test_a_writing_with_no_lines_is_made_blank(self) -> None:
        """No line, so nothing to refuse: the node is given its slot and a blank document."""
        answer = self.call(docs.save_node_note, node=self.tools, text="")
        self.assertEqual((answer["ok"], answer["name"], answer["lines"]), (True, FIRST, 0))
        self.assertEqual(self.log().denotation_of(self.tools), FIRST)

    def test_a_slot_the_node_already_has_is_kept_and_its_lines_are_not_replaced(self) -> None:
        self.assertTrue(self.call(docs.save_node_note, node=self.tools, text="")["ok"])
        self.refused(text="a line")
        self.assertEqual(self.log().denotation_of(self.tools), FIRST)


class AStoreThisProcessDidNotMake(_Home):
    """The registry numbers a sandbox by a claim held in the PROCESS, and answers a pair
    nobody claimed for the sandbox's name. ``system`` is also the name of an older numbering,
    in which a title is kept at another address. The process that makes a store claims what
    it makes; one that opens the store afterwards holds no claim, and read by its name the
    sandbox had a line of a writing and the title of a profile written as a field the base
    does not keep there. Nothing raised, and the process that made the store could not read
    them back.

    Here the store is made as ``init`` makes it and every claim is then forgotten. Each verb
    asks the sandbox's ANCHOR first, so both processes spell a row the same."""

    def setUp(self) -> None:
        with fr.instance_namespaces_isolated():
            super().setUp()
            self.library()
            self.tools = self.define("tools")
            self.crew = self.define("crew")
            self.assertEqual(self.define(PROFILE, ARCHETYPES), f"{ARCHETYPES}-1")
        self.assertEqual(fr.claimed_namespace(HOME, SANDBOX), "", "this process claims nothing")

    def line(self, name: str) -> list:
        """The markers a writing's one line is spelled with."""
        return [row.raw[0][1] for row in self.document(name).rows]

    def as_its_maker_reads(self, name: str) -> str:
        with fr.instance_namespaces_isolated():
            provision.claim_numbering(self.store)
            with use_instance(HOME):
                archetype = arc.registry_for(self.store.read_documents_by_sandbox(
                    tenant_id=TENANT, sandbox=arc.ARCHETYPE_SANDBOX)).get(note_books.NOTE_ARCHETYPE)
                return note_books.note_text(self.document(name), sandbox=SANDBOX,
                                            archetype=archetype)

    def test_the_anchor_is_asked_and_the_registry_is_told(self) -> None:
        self.live()
        self.assertEqual(fr.claimed_namespace(HOME, SANDBOX), fr.MSL)

    def test_a_node_is_written_on_as_the_base_spells_a_line(self) -> None:
        answer = self.call(docs.save_node_note, node=self.tools, text="a hammer")
        self.assertTrue(answer["ok"], answer)
        self.assertEqual(self.line(answer["name"]), [TITLE])
        self.assertEqual(self.as_its_maker_reads(answer["name"]), "a hammer")

    def test_and_so_it_is_for_a_caller_that_names_nobody(self) -> None:
        answer = docs.save_node_note(self.store, sandbox_id=SANDBOX, node=self.tools,
                                     text="a hammer")
        self.assertTrue(answer["ok"], answer)
        self.assertEqual(self.line(answer["name"]), [TITLE])
        self.assertEqual(self.as_its_maker_reads(answer["name"]), "a hammer")

    def test_and_for_a_node_whose_slot_holds_nothing(self) -> None:
        """A node's first words mint its slot through ``create_document``, which loads the
        sandbox and so asks the anchor; words that replace a writing go to ``save_note``,
        which asks it too. A node that already denotes a slot with no document at it (the
        document was deleted, the slot stayed) is written on by this verb alone, and this verb
        loads no sandbox. It asks the anchor itself."""
        with fr.instance_namespaces_isolated():
            provision.claim_numbering(self.store)
            slot = self.call(docs.create_document, title="Tools", kind="text", node=self.tools)["slot"]
            self.assertEqual(self.store.delete_single_document_efficient(
                tenant_id=TENANT, document_id=self.store.document_id_for(
                    tenant_id=TENANT, sandbox=SANDBOX, name=slot, msn_id=HOME)), 1)
            self.assertEqual((self.log().slot_of(self.tools), self.document(slot)), (slot, None))
        self.assertEqual(fr.claimed_namespace(HOME, SANDBOX), "", "this process claims nothing")
        answer = self.call(docs.save_node_note, node=self.tools, text="a hammer")
        self.assertEqual((answer["ok"], answer["name"]), (True, slot), answer)
        self.assertEqual(self.line(slot), [TITLE])
        self.assertEqual(self.as_its_maker_reads(slot), "a hammer")
        self.assertEqual(fr.claimed_namespace(HOME, SANDBOX), fr.MSL)

    def test_a_writing_its_maker_wrote_is_replaced(self) -> None:
        """A writing is replaced only where its rows are a writing's, and they are read in
        the numbering of the instance that keeps it: once it is found its owner is known,
        whether or not the caller said whose."""
        with fr.instance_namespaces_isolated():
            provision.claim_numbering(self.store)
            name = self.call(docs.save_node_note, node=self.tools, text="a hammer")["name"]
        self.assertEqual(fr.claimed_namespace(HOME, SANDBOX), "")
        answer = notes.save_note(self.store, sandbox_id=SANDBOX, msn_id=HOME, name=name,
                                 text="a hammer\nand a saw")
        self.assertEqual((answer["ok"], answer.get("lines")), (True, 2), answer)
        self.assertEqual(self.as_its_maker_reads(name), "a hammer\nand a saw")
        answer = notes.save_note(self.store, sandbox_id=SANDBOX, name=name, text="only a chisel")
        self.assertEqual((answer["ok"], answer.get("lines")), (True, 1), answer)
        self.assertEqual(self.line(name), [TITLE])
        self.assertEqual(self.as_its_maker_reads(name), "only a chisel")

    def test_a_headed_document_is_headed_as_the_base_spells_it(self) -> None:
        answer = self.create("Pat Example", kind=PROFILE, under=self.crew)
        node = f"{self.crew}-1"
        self.assertEqual((answer["slot"], answer["node"]), (FIRST, node))
        self.assertEqual([row.raw for row in self.document(FIRST).rows],
                         [[["4-1-1"]],
                          [["4-2-1", NODE, node, TITLE, encode_label_bits("Pat Example")],
                           ["Pat Example"]]])


class AHeadedDocument(_Home):
    def setUp(self) -> None:
        super().setUp()
        self.crew = self.define("crew")

    def offer(self) -> None:
        self.assertEqual(self.define(PROFILE, ARCHETYPES), f"{ARCHETYPES}-1")

    def test_the_kind_is_offered_where_the_sandboxes_own_classes_hold_its_archetype(self) -> None:
        self.library()
        self.assert_refused(f"'{PROFILE}' is not a document kind here — this sandbox creates "
                            "contacts, event_log, text", docs.create_document, title="Pat",
                            kind=PROFILE, under=self.crew)
        self.offer()
        self.assertTrue(self.create("Pat", kind=PROFILE, under=self.crew)["ok"])

    def test_it_is_about_one_node_and_its_first_row_says_which(self) -> None:
        self.library()
        self.offer()
        self.assert_refused("a workmen profile is about one node of the tree. Create it on a "
                            "node, or under a group.", docs.create_document, title="Pat Example",
                            kind=PROFILE)
        answer = self.create("Pat Example", kind=PROFILE, under=self.crew)
        node = f"{self.crew}-1"
        self.assertEqual((answer["slot"], answer["node"], answer["kind"]), (FIRST, node, PROFILE))
        document = self.document(FIRST)
        self.assertEqual(document.document_metadata, {"archetype": PROFILE})
        self.assertEqual([row.raw for row in document.rows],
                         [[["4-1-1"]],
                          [["4-2-1", NODE, node, TITLE, encode_label_bits("Pat Example")],
                           ["Pat Example"]]])
        log = self.log()
        self.assertEqual((log.label_of(node), log.denotation_of(node)), ("pat_example", FIRST))
        self.assertTrue(ld.follows_the_tree(log, FIRST, document.document_metadata))
        on_a_node = self.define("sam", self.crew)
        self.assertEqual(self.create("Sam", kind=PROFILE, node=on_a_node)["node"], on_a_node)
        self.assertEqual(self.document(SECOND).rows[1].raw[0][1:3], [NODE, on_a_node])

    def test_a_kind_whose_head_must_name_an_entry_is_not_made_without_one(self) -> None:
        self.library(entry=arc.REQUIRED_FILLER)
        self.offer()
        self.assert_refused(f"a {PROFILE} names the registrar entry it is about; pick the entry "
                            "(or enter it in the registrar) first", docs.create_document,
                            title="Acme", kind=PROFILE, under=self.crew)

    def test_a_kind_whose_head_names_no_entry_is_given_none(self) -> None:
        self.library()
        self.offer()
        self.define(PEOPLE, ARCHETYPES)
        self.keep(*_registrar())
        self.assert_refused(f"a {PEOPLE} names no subject, so none can be given",
                            docs.create_document, title="Pat", kind=PEOPLE, under=self.crew,
                            subject=PERSON)
        self.assertTrue(self.create("Pat", kind=PEOPLE, under=self.crew)["ok"])

    def test_a_person_is_filed_under_their_business_and_nothing_else_is(self) -> None:
        """A node that holds a document groups nothing, with one exception the core states as
        data: a business's people are minted under the business's own node."""
        self.library()
        self.offer()
        self.define(PEOPLE, ARCHETYPES)
        business = self.create("Acme", kind=PROFILE, under=self.crew)["node"]
        person = self.create("Pat", kind=PEOPLE, under=business)
        self.assertEqual((person["node"], person["under"], person["slot"]),
                         (f"{business}-1", business, SECOND))
        self.assertEqual(self.document(SECOND).rows[1].raw[0][1:3], [NODE, f"{business}-1"])
        for kind in ("text", PROFILE):
            with self.subTest(kind=kind):
                self.assert_refused(
                    f"{business} denotes {FIRST}, and a node that holds a document groups "
                    "nothing. Create this one beside it, under its parent.",
                    docs.create_document, title="Another", kind=kind, under=business)

    def test_a_row_is_held_to_the_archetype_it_claims(self) -> None:
        """What the head row is checked with, and what a host's own writers check theirs
        with: the row as the sandbox's numbering spells it, against the archetype's shape."""
        self.library()
        registry = docs._library(self.store, tenant_id=TENANT)
        node, title = f"{self.crew}-1", encode_label_bits("Pat")
        head = _row("4-2-1", NODE, node, TITLE, title, label="Pat")
        self.assertEqual(docs._covered(registry, head, namespace=fr.MSL, wanted=PROFILE), "")
        bare = _row("4-1-1", TITLE, title, label="Pat")
        problem = docs._covered(registry, bare, namespace=fr.MSL, wanted=PROFILE)
        self.assertTrue(problem.startswith("row 4-1-1 folds to ")
                        and problem.endswith(f", which {PROFILE} does not cover"), problem)
        self.assertEqual(docs._covered(registry, head, namespace=fr.MSL, wanted="nothing_held"),
                         "this store has no 'nothing_held' archetype; mint the library first")

    def test_a_head_the_library_does_not_cover_is_refused_before_anything_is_made(self) -> None:
        self.offer()
        self.assert_refused(f"this store has no '{PROFILE}' archetype; mint the library first",
                            docs.create_document, title="Pat", kind=PROFILE, under=self.crew)

    def test_the_registrar_entry_it_names_is_one_the_registrar_holds_of_the_kind(self) -> None:
        self.library()
        self.offer()
        self.keep(*_registrar())
        for subject, sentence in (
            ("3-2-3-17-99-1-6-9-9",
             "3-2-3-17-99-1-6-9-9 is not an entry the registrar holds; enter it there first"),
            (PERSON, f"a workmen profile is about a legal entity, and the registrar holds "
                     f"{PERSON} as a natural one"),
        ):
            with self.subTest(subject=subject):
                self.assert_refused(sentence, docs.create_document, title="Acme", kind=PROFILE,
                                    under=self.crew, subject=subject)
        self.create("Acme", kind=PROFILE, under=self.crew, subject=BUSINESS)
        self.assertEqual(self.document(FIRST).rows[1].raw[0][1:7],
                         [MSN, BUSINESS, NODE, f"{self.crew}-1", TITLE, encode_label_bits("Acme")])


class ATreeRewornForAnotherWrite(_Home):
    """``reworn_tree``: a node given a glyph, PLANNED, for a door that commits the tree beside
    another document of its own."""

    def setUp(self) -> None:
        super().setUp()
        self.tools = self.define("tools")
        self.create("About tools", node=self.tools)

    def test_the_node_wears_the_glyph_and_keeps_its_document_and_nothing_is_written(self) -> None:
        held, tree = self.held(), self.live()[TREE]
        worn = self.log().glyph_slot("log")
        reworn = docs.reworn_tree(tree, self.tools, "log")
        log = ld.read_log(reworn)
        self.assertEqual((log.icon_of(self.tools), log.denotation_of(self.tools)), (worn, FIRST))
        self.assertEqual(sum(1 for row in reworn.rows
                             if len(row.raw[0]) > 2 and row.raw[0][2] == self.tools), 1)
        self.assertEqual(set(node_kind_index(reworn)), set(node_kind_index(tree)),
                         "the same nodes: the anchor that denotes the tree still does")
        self.assertEqual(self.held(), held, "planned: the caller commits it")
        self.assertIsNone(docs.reworn_tree(reworn, self.tools, "log"),
                          "a node that wears it already is not reworn")

    def test_a_glyph_the_tree_does_not_hold_or_a_node_it_does_not_define_plans_nothing(self) -> None:
        tree = self.live()[TREE]
        self.assertIsNone(docs.reworn_tree(tree, self.tools, "no such glyph"))
        self.assertIsNone(docs.reworn_tree(tree, "1-9", "log"))


class ATreeWithoutTheStructureItIsBornWith(_Home):
    """A tree from before the base structure. No verb mints the structure as a side effect of
    a write: each says what is missing, and writes nothing.

    It says what is MISSING and marks the answer (``lacks``). It does not say what to run:
    bringing an older tree up to the structure is not the same act on any two hosts, and a
    store made here is born with it. Until 2026-12-09 six of these sentences named one
    host's script, which no other store could act on. A host reads the mark and adds its
    own remedy at its own door."""

    def setUp(self) -> None:
        super().setUp()
        self.tools = self.define("tools")
        self.keep(provision.sandbox_document(
            HOME, SANDBOX, "beds", (_row("4-1-1", TITLE, encode_label_bits("north bed")),),
            role="fixture"))
        self.verbs = (
            (docs.create_document, {"title": "x"}),
            (docs.attach_document, {"node": self.tools, "slot": "1-1-2-1"}),
            (docs.detach_document, {"node": self.tools}),
            (docs.set_node_icon, {"node": self.tools, "icon": f"{GLYPHS}-2"}),
            (docs.name_sandbox, {"title": "Ours"}),
            (docs.bring_glyphs, {"titles": ["circle"]}),
            (docs.grow_vocabulary, {"parent_node": self.tools, "kinds": (("word", "", ()),)}),
            (docs.file_document, {"name": "beds", "title": "The beds"}),
            (docs.file_artifact, {"name": "x", "blob": b"1"}),
            (docs.file_artifacts, {"items": [{"name": "x", "blob": b"1"}]}),
            (docs.declare_tree_source, {"declared_name": "system_beds"}),
        )

    def assert_lacking(self, answer: dict, opening: str) -> None:
        """A refusal that says what the tree lacks, is marked so, and names nothing to run."""
        self.assertEqual((answer["ok"], set(answer)), (False, {"ok", "error", "lacks"}), answer)
        self.assertEqual(answer["lacks"], docs.BASE_STRUCTURE)
        self.assertTrue(answer["error"].startswith(opening), answer)
        for word in (".py", "Run ", "run "):
            self.assertNotIn(word, answer["error"])

    def refused_by_each(self, opening: str, verbs: tuple | None = None) -> None:
        held = self.held()
        for verb, named in verbs or self.verbs:
            with self.subTest(verb=verb.__name__):
                self.assert_lacking(self.call(verb, **named), opening)
        self.assertEqual(self.held(), held)

    def test_a_tree_with_no_documents_branch_is_not_written_to(self) -> None:
        self.without("1-1")
        self.assertFalse(self.log().meta_root)
        self.refused_by_each("this local domain has no 'documents' branch")

    def test_a_tree_missing_its_two_reserved_slots_is_not_written_to(self) -> None:
        self.without("1-1-2-1", "1-1-2-2")
        self.refused_by_each("the documents branch is missing its reserved slots "
                             "(1-1-2-1, 1-1-2-2)")

    def test_a_writing_is_not_filed_in_a_tree_with_no_documents_branch(self) -> None:
        self.library()
        self.without("1-1")
        held = self.held()
        self.assertEqual(
            self.call(docs.save_node_note, node=self.tools, text="a line"),
            {"ok": False, "lacks": docs.BASE_STRUCTURE,
             "error": "system's local domain has no 'documents' branch, so there is nowhere "
                      "to file a writing"})
        self.assertEqual(self.held(), held)

    def test_nor_in_one_missing_its_two_reserved_slots(self) -> None:
        """The verb that mints the slot says so, and its answer is handed on with its mark."""
        self.library()
        self.without("1-1-2-1", "1-1-2-2")
        held = self.held()
        self.assert_lacking(self.call(docs.save_node_note, node=self.tools, text="a line"),
                            "the documents branch is missing its reserved slots "
                            "(1-1-2-1, 1-1-2-2)")
        self.assertEqual(self.held(), held)

    def test_a_tree_with_no_glyph_branch_gives_nothing_a_glyph(self) -> None:
        self.without(GLYPHS)
        self.assertFalse(self.log().subdivided)
        self.refused_by_each(
            "this sandbox's local domain has no 'glyphs' branch, so there is nowhere for a "
            "glyph to live",
            ((docs.set_node_icon, {"node": self.tools, "icon": f"{GLYPHS}-2"}),
             (docs.name_sandbox, {"title": "Ours"}),
             (docs.bring_glyphs, {"titles": ["circle"]})))

    def test_a_tree_with_no_kinds_of_file_keeps_none(self) -> None:
        self.without(IMAGES)
        self.refused_by_each(
            "this tree has no 'image' kind under its artifacts branch — the base structure "
            "mints the four kinds, so a tree without them predates it",
            ((docs.file_artifact, {"name": "x", "blob": b"1"}),))
        self.refused_by_each(
            "this tree has no image kind under its artifacts branch",
            ((docs.file_artifacts, {"items": [{"name": "x", "blob": b"1"}]}),))

    def test_an_anchor_with_no_boolean_parent_keeps_no_file(self) -> None:
        anchor = self.live()["anchor"]
        self.assertTrue(any(len(row.raw) > 1 and row.raw[1] == [BOOLEAN_PARENT_LABEL]
                            for row in anchor.rows))
        rows = tuple(dataclasses.replace(row, raw=[row.raw[0], ["relabelled"]])
                     if len(row.raw) > 1 and row.raw[1] == [BOOLEAN_PARENT_LABEL] else row
                     for row in anchor.rows)
        self.store.replace_documents_efficient(tenant_id=TENANT, replacements=[
            (str(anchor.document_id), dataclasses.replace(anchor, rows=rows))])
        self.refused_by_each(
            "this sandbox's anchor declares no Boolean parent, which an artifact's header "
            "must reference",
            ((docs.file_artifact, {"name": "x", "blob": b"1"}),
             (docs.file_artifacts, {"items": [{"name": "x", "blob": b"1"}]})))

    def test_a_tree_with_no_sources_branch_pins_nothing(self) -> None:
        self.without(SOURCES)
        self.refused_by_each("system's tree has no sources branch to pin against",
                             ((docs.declare_tree_source, {"declared_name": "system_beds"}),))

    def test_no_other_refusal_is_marked(self) -> None:
        """The mark says one thing. A refusal for any other reason does not carry it."""
        for verb, named in (
            (docs.create_document, {"title": ""}),
            (docs.attach_document, {"node": self.tools, "slot": "9-9"}),
            (docs.detach_document, {"node": self.tools}),
            (docs.set_node_icon, {"node": self.tools, "icon": "9-9"}),
            (docs.name_sandbox, {"title": ""}),
            (docs.bring_glyphs, {"titles": ["no such drawing"]}),
            (docs.file_document, {"name": "nothing", "title": "x"}),
            (docs.file_artifact, {"name": "", "blob": b"1"}),
            (docs.declare_tree_source, {"declared_name": "nothing"}),
            (docs.save_node_note, {"node": "9-9", "text": "x"}),
        ):
            with self.subTest(verb=verb.__name__):
                answer = self.call(verb, **named)
                self.assertEqual((answer["ok"], set(answer)), (False, {"ok", "error"}), answer)


class NoVerbSaysWhatToRunOnAHost(unittest.TestCase):
    """A verb's sentence is read wherever the package runs. What brings a tree up to the
    structure, or gives a store its library, is a host's own act and has a host's own name:
    a sentence that named one could be acted on nowhere else. A docstring may say where a
    thing came from; what a verb ANSWERS may not."""

    ANSWERING = (docs, rename, tree_verbs, notes, write_kernel)

    def setUp(self) -> None:
        self.enterContext(fr.instance_namespaces_isolated())

    def said(self, module) -> list[str]:
        """Every string the module can answer with: its literals, less its docstrings."""
        tree = ast.parse(Path(module.__file__).read_text(encoding="utf-8"))
        documented = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
        docstrings = {id(node.body[0].value) for node in ast.walk(tree)
                      if isinstance(node, documented) and node.body
                      and isinstance(node.body[0], ast.Expr)
                      and isinstance(node.body[0].value, ast.Constant)}
        return [node.value for node in ast.walk(tree)
                if isinstance(node, ast.Constant) and isinstance(node.value, str)
                and id(node) not in docstrings]

    def test_no_sentence_names_a_script_or_a_path(self) -> None:
        """A file of code, or a place on some machine's disk. (Which host's, and by what
        name, is that host's own suite to hold: this one cannot know a host.)"""
        for module in self.ANSWERING:
            said = self.said(module)
            self.assertGreater(len(said), 20, "the module's sentences were read")
            for sentence in said:
                with self.subTest(module=module.__name__, sentence=sentence[:60]):
                    self.assertNotRegex(sentence, r"\w\.py\b|(?:^|\s)/\w+/\w|\w/\w+/\w")

    def test_the_rule_sees_a_sentence_inside_a_formatted_one(self) -> None:
        tree = ast.parse('def f(x):\n    """a docstring.py"""\n    return f"{x}: run a_script.py"\n')
        with tempfile.TemporaryDirectory(prefix="micyte_said_") as tmp:
            path = Path(tmp) / "m.py"
            path.write_text(ast.unparse(tree), encoding="utf-8")
            self.assertEqual(self.said(mock.Mock(__file__=str(path))), [": run a_script.py"])


class TheSandboxesAnInstanceWorksIn(_Home):
    """Every sandbox it holds, less the archetype library: one rule, which the reader of a
    tool and the writer that looks for a pin both ask. Each settles WHOSE in its own way
    (the instance in scope; the msn its caller named) and they must not differ on this."""

    def test_they_are_what_it_holds_less_the_library_or_the_active_one_alone(self) -> None:
        self.library()
        self.sandbox("garden")
        self.sandbox("garden", OTHER)
        nobody = "3-2-3-17-99-9-9-9-9-9"

        def worked_in(msn: str, active: str = "") -> list[str]:
            return sorted(sandboxes_worked_in(self.store, tenant_id=TENANT, msn_id=msn,
                                              active_sandbox=active))

        held = self.store.sandbox_names(tenant_id=TENANT, msn_id=HOME)
        self.assertIn(arc.ARCHETYPE_SANDBOX, held)
        self.assertEqual(worked_in(HOME), sorted(set(held) - {arc.ARCHETYPE_SANDBOX}))
        self.assertLessEqual({"garden", SANDBOX}, set(worked_in(HOME)))
        self.assertEqual(worked_in(HOME, "anything"), worked_in(HOME))
        self.assertEqual(worked_in(OTHER), ["garden"])
        self.assertEqual((worked_in(nobody), worked_in(nobody, " shed ")), ([], ["shed"]))

    def test_the_reader_and_the_writer_are_answered_alike(self) -> None:
        self.library()
        self.sandbox("garden")
        for scope in (HOME, OTHER):
            with self.subTest(scope=scope), use_instance(scope):
                msn, sandboxes = instance_msn_and_sandboxes(
                    self.store, tenant_id=TENANT, active_sandbox=SANDBOX)
                self.assertEqual(sandboxes, sandboxes_worked_in(
                    self.store, tenant_id=TENANT, msn_id=msn, active_sandbox=SANDBOX))
                self.assertNotIn(arc.ARCHETYPE_SANDBOX, sandboxes)


class WhoseSandbox(_Home):
    """A sandbox name two instances hold: ``garden``, each with its tree and a document."""

    def setUp(self) -> None:
        super().setUp()
        for msn in (HOME, OTHER):
            self.sandbox("garden", msn)
            self.keep(provision.sandbox_document(
                msn, "garden", "beds", (_row("4-1-1", TITLE, encode_label_bits("a bed")),),
                role="fixture"))
        self.verbs = (
            (docs.create_document, {"title": "x"}),
            (docs.attach_document, {"node": OBJECTS, "slot": "1-1-2-1"}),
            (docs.detach_document, {"node": OBJECTS}),
            (docs.set_node_icon, {"node": OBJECTS, "icon": f"{GLYPHS}-2"}),
            (docs.name_sandbox, {"title": "Ours"}),
            (docs.bring_glyphs, {"titles": ["circle"]}),
            (docs.ground_yes_no_fields, {"fields": ["connected"]}),
            (docs.ground_color_fields, {"fields": ["connected"]}),
            (docs.ground_monogram_field, {}),
            (docs.ground_bio_field, {}),
            (docs.grow_vocabulary, {"parent_node": OBJECTS, "kinds": (("word", "", ()),)}),
            (docs.file_document, {"name": "beds", "title": "The beds"}),
            (docs.file_artifact, {"name": "x", "blob": b"1"}),
            (docs.file_artifacts, {"items": [{"name": "x", "blob": b"1"}]}),
            (docs.declare_tree_source, {"declared_name": f"system_{SEATS_DOCUMENT}"}),
        )

    def test_every_verb_is_refused_until_the_msn_says_whose(self) -> None:
        self.assertEqual({verb.__name__ for verb, _named in self.verbs} | {
            "may_file", "reworn_tree", "save_node_note", "DOCUMENT_KINDS", "TITLE_CHARS"},
            set(docs.__all__), "every verb the module offers is asked")
        held = self.held()
        for verb, named in self.verbs:
            with self.subTest(verb=verb.__name__):
                self.assertEqual(verb(self.store, sandbox_id="garden", **named),
                                 _refused(AMBIGUOUS))
        self.assertEqual(self.held(), held)

    def test_named_only_that_instances_documents_change_whoever_is_in_scope(self) -> None:
        for verb, named in self.verbs:
            if verb in (docs.attach_document, docs.detach_document, docs.bring_glyphs,
                        docs.ground_color_fields):
                continue        # each is refused or writes nothing on a tree as it is born
            with self.subTest(verb=verb.__name__):
                mine, theirs = self.of(HOME), self.of(OTHER)
                files = self.files("garden", OTHER)
                answer = self.call(verb, sandbox="garden", msn=HOME, scope=OTHER, **named)
                self.assertTrue(answer["ok"], answer)
                self.assertEqual(self.of(OTHER), theirs)
                self.assertEqual(self.files("garden", OTHER), files)
                if verb not in (docs.file_artifact, docs.file_artifacts):
                    self.assertNotEqual(self.of(HOME), mine)
                self.assert_the_anchor_denotes_the_tree(sandbox="garden", msn=HOME)
        self.assertEqual(sorted(self.files("garden", HOME)), [f"{IMAGES}-1", f"{IMAGES}-2"])
        self.assertEqual(self.names("garden", OTHER), ["anchor", "beds", TREE])


class WhatTheTreesOwnVerbsDoForANodeThatDenotes(_Home):
    """``micyte.engine.local_domain.write``, over a tree whose nodes hold documents and files."""

    def setUp(self) -> None:
        super().setUp()
        self.library()
        self.assertEqual(self.define(PROFILE, ARCHETYPES), f"{ARCHETYPES}-1")
        self.tools, self.crew, self.shed = (self.define(label)
                                            for label in ("tools", "crew", "shed"))

    def delete(self, node: str, **more) -> dict:
        return self.call(tree_verbs.delete_node, node=node,
                         descendants=tree_verbs.DESCENDANTS_DELETE, **more)

    def test_a_node_that_holds_a_writing_takes_no_children_by_a_move(self) -> None:
        self.create("About tools", node=self.tools)
        self.assert_refused(
            f"{self.tools} holds a writing, and a node with a writing takes no children. Move "
            "the writing off it first, or insert a group above it.",
            tree_verbs.move_node, node=self.shed, new_parent=self.tools,
            descendants=tree_verbs.DESCENDANTS_FOLLOW)
        self.assertTrue(self.call(docs.detach_document, node=self.tools)["ok"])
        moved = self.call(tree_verbs.move_node, node=self.shed, new_parent=self.tools,
                          descendants=tree_verbs.DESCENDANTS_FOLLOW)
        self.assertTrue(moved["ok"], moved)

    def test_a_slot_a_node_denotes_is_not_deleted(self) -> None:
        self.create("About tools", node=self.tools)
        photo = self.call(docs.file_artifact, name="A photo", blob=b"\x89PNG", node=self.shed)
        for slot, node in ((FIRST, self.tools), (photo["slot"], self.shed)):
            with self.subTest(slot=slot):
                self.assert_refused(
                    f"{node} still denote document(s) or file(s) here. Detach them first, or "
                    "delete those nodes too.",
                    tree_verbs.delete_node, node=slot, descendants=tree_verbs.DESCENDANTS_DELETE)

    def test_a_node_a_document_cites_is_not_deleted(self) -> None:
        self.create("Pat Example", kind=PROFILE, under=self.crew)
        cited = f"{self.crew}-1"
        for node in (cited, self.crew):
            with self.subTest(node=node):
                self.assert_refused(
                    f"1 row(s) cite nodes here — {FIRST} 4-2-1 -> {cited}. Delete or move those "
                    "rows first.",
                    tree_verbs.delete_node, node=node, descendants=tree_verbs.DESCENDANTS_DELETE)

    def test_a_document_written_against_the_tree_is_re_cited_when_its_node_moves(self) -> None:
        self.create("Pat Example", kind=PROFILE, under=self.crew)
        self.create("About the shed", node=self.shed)
        was, now = f"{self.crew}-1", f"{self.tools}-1"
        answer = self.delete(self.tools)
        self.assertTrue(answer["ok"], answer)
        self.assertEqual(answer["writings"]["recited"], [f"{FIRST} 4-2-1: {was} -> {now}"])
        self.assertEqual(self.document(FIRST).rows[1].raw[0][1:3], [NODE, now],
                         "the row says the node's address as it is now")
        log = self.log()
        self.assertEqual({node: log.denotation_of(node) for node in (now, self.crew)},
                         {now: FIRST, self.crew: SECOND},
                         "crew closed up to where tools was, and shed to where crew was")
        self.assert_the_anchor_denotes_the_tree()

    def test_a_deleted_file_leaves_the_store_and_the_files_after_it_are_re_filed(self) -> None:
        first = self.call(docs.file_artifact, name="First", blob=b"the first")
        second = self.call(docs.file_artifact, name="Second", blob=b"the second", node=self.shed)
        third = self.call(docs.file_artifact, name="Third", blob=b"the third")
        self.assertEqual([f["slot"] for f in (first, second, third)],
                         [f"{IMAGES}-1", f"{IMAGES}-2", f"{IMAGES}-3"])
        self.assert_refused("type 'First' to confirm: this removes 1 node(s) and 1 file(s) "
                            "(First). It cannot be undone.",
                            tree_verbs.delete_node, node=first["slot"],
                            descendants=tree_verbs.DESCENDANTS_DELETE)
        answer = self.delete(first["slot"], confirm="First")
        self.assertTrue(answer["ok"], answer)
        self.assertEqual(answer["destroyed_files"], [first["slot"]])
        self.assertEqual(answer["writings"]["artifacts_deleted"], [first["slot"]])
        self.assertEqual(answer["writings"]["artifacts_renamed"],
                         [{"from": f"{IMAGES}-2", "to": f"{IMAGES}-1"},
                          {"from": f"{IMAGES}-3", "to": f"{IMAGES}-2"}])
        self.assertEqual(self.files(), {f"{IMAGES}-1": b"the second", f"{IMAGES}-2": b"the third"},
                         "each file is read at the address its slot closed up to")
        for gone in (first, second, third):
            self.assertIsNone(self.store.read_artifact_document(
                tenant_id=TENANT, document_id=gone["document_id"]),
                "no file is left under a name its slot no longer has")
        self.assertEqual(len(self.store.list_artifact_documents(tenant_id=TENANT)), 2)
        log = self.log()
        self.assertEqual({slot: entry.label for slot, entry in log.artifacts().items()},
                         {f"{IMAGES}-1": "Second", f"{IMAGES}-2": "Third"})
        self.assertEqual(log.denotation_of(self.shed), f"{IMAGES}-1",
                         "the node that held the second file holds it still")


def _registrar() -> tuple:
    """A registrar's documents saying of two entries what a headed document asks: a business
    by its ``legal_entity`` row, a person by their ``natural_entity`` row."""
    def mark(field: str) -> str:
        return fr.marker(fr.REGISTRAR, field)

    legal = _row("4-1-1", mark("msn_id"), BUSINESS, mark("title"),
                 encode_label_bits("Acme Fencing"), mark("lcl_id"), "", mark("dns"), "",
                 mark("email"), "", mark("nominal"), "(330) 555-0142", label="acme_fencing")
    natural = _row("4-1-1", mark("msn_id"), PERSON,
                   mark("ruiqi_id"), encode_label_bits("Pat"),
                   mark("ruiqi_id"), encode_label_bits("Example"),
                   mark("email"), encode_label_bits("pat@example.org"),
                   mark("nominal"), "330-555-0199", label="")
    return (provision.sandbox_document(HOME, directory.SANDBOX, "legal_entity", (legal,),
                                       role="fixture"),
            provision.sandbox_document(HOME, directory.SANDBOX, "natural_entity", (natural,),
                                       role="fixture"))


class WhatTheRegistrarSaysOfAnEntry(_Home):
    """``micyte.engine.registrar``: the store's half of ``directory.entity_facts``."""

    def test_a_store_with_no_registrar_says_nothing(self) -> None:
        self.assertEqual(registrar.fact_documents(self.store), [])
        self.assertEqual(registrar.entity_facts(self.store, [BUSINESS]), {})

    def test_the_documents_are_read_by_name_and_the_ones_held_are_handed_on(self) -> None:
        self.keep(*_registrar())
        self.assertEqual([d.canonical_name for d in registrar.fact_documents(self.store)],
                         ["legal_entity", "natural_entity"],
                         "in the order the directory names them; the card directory is not held")
        said = registrar.entity_facts(self.store, [BUSINESS, PERSON, "3-2-3-17-99-1-6-9-9"])
        self.assertEqual(sorted(said), [BUSINESS, PERSON], "an entry nobody entered is absent")
        self.assertEqual((said[BUSINESS]["kind"], said[BUSINESS]["title"], said[BUSINESS]["phone"]),
                         ("legal", "Acme Fencing", "(330) 555-0142"))
        self.assertEqual((said[PERSON]["kind"], said[PERSON]["title"]), ("natural", "Pat Example"))
        self.assertEqual(said, directory.entity_facts(registrar.fact_documents(self.store),
                                                      [BUSINESS, PERSON]))

    def test_no_entry_asked_for_reads_nothing(self) -> None:
        self.keep(*_registrar())
        with mock.patch.object(self.store, "read_authoritative_document") as read:
            for nobody in ([], None, ["", None]):
                self.assertEqual(registrar.entity_facts(self.store, nobody), {})
        read.assert_not_called()


if __name__ == "__main__":
    unittest.main()
