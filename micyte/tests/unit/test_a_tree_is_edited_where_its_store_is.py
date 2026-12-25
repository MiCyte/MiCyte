"""A sandbox's tree is edited where its store is: the local-domain verbs, with no host.

``micyte.engine.local_domain.write``. A local domain is the tree a person organizes a
sandbox's documents in. The verbs that edit it take the STORE: define a type, declare a
record type and keep records under it, rename a node, insert one above another, move one,
delete one.

Held here, over a store this package makes and with no host. Each verb is called as the
instance calls it: its msn named, and the instance in scope.

* a type is minted under a type, once for a label unless the caller says it is an identity;
  after every write the anchor denotes exactly the tree's nodes, and each document keeps the
  name it had;
* what is refused writes nothing: a parent the tree does not define, a blank label, no
  sandbox, a sandbox the store does not hold;
* a sandbox name two instances hold is refused until the msn says whose, and then only that
  instance's tree changes, whoever is in scope: every verb, and the writings that follow a
  re-key;
* a rename changes the title and nothing else, and planned it is not written; a blank one is
  refused;
* a node inserted above another takes its address, and the branch re-keys beneath it; none is
  inserted above the root, a branch of the base structure or an entry of a listing;
* a move and a delete are told what becomes of the branch beneath, and have no default; the
  later siblings close up; a move to the parent a node has moves nothing, a topic is not
  filed among the documents, and the only root, the base's branches and a glyph a node
  still wears are not deleted;
* a record type is declared in data; a record is made, saved and deleted under it, the
  delete asks for the record's own title back, and a type that still holds a record stays;
  a record takes no child, only a record is saved as one, and a record type is deleted as
  one and only from the end of its parent's children. A record is spelled as the sandbox it
  is kept in is numbered, whoever is in scope and though the caller named no instance; a
  re-key that would re-address a record's node is refused and names the record's row;
* a document filed on a slot follows the slot: renamed when the slot closes up, destroyed
  and named when the slot is deleted;
* a writing that is a node's address follows the node, whoever is in scope and though the
  caller named no instance; one that could not be rewritten is said, and is not counted.
"""

from __future__ import annotations

import dataclasses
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
from micyte.core.datum_ops import local_domain as ld
from micyte.core.datum_ops.datum_resolve import decode_label, node_kind_index
from micyte.core.datum_ops.labels import encode_label_bits
from micyte.core.datum_ops.record_spec import record_rows, specs_for
from micyte.core.datum_ops.samras_deps import build_magnitude_bitstream, discover_samras_structures
from micyte.core.datum_semantics.engine import IDENTITY_POLICY_TOKEN
from micyte.core.instance_scope import use_instance
from micyte.domains import system_tree
from micyte.engine import Engine, provision, write_kernel
from micyte.engine.local_domain import provision as local_domain
from micyte.engine.local_domain import write
from micyte.ports.datum_store import AuthoritativeDatumDocumentRequest
from micyte.tools import note_books

BASE = msl.load_base()
TENANT = system_tree.TENANT
HOME = provision.UNREGISTERED_MSN
#: A second instance. A fixture: no party holds it.
OTHER = "3-2-3-17-99-1-1-1-1-1"
SANDBOX = "system"
TREE = baseline.LCL_DOCUMENT
#: Where the tree a store is born with keeps a person's own branches, and its document slots.
OBJECTS, DOCUMENTS = "1-3", "1-1-2"
TITLE = "rf." + fr.FIELD_ADDRESS[fr.MSL]["title"]


def _row(address: str, *cells: str, label: str = "") -> AuthoritativeDatumDocumentRow:
    raw = [[address, *cells]]
    if label:
        raw.append([label])
    return AuthoritativeDatumDocumentRow(datum_address=address, raw=raw)


def _writing(name: str, *lines: str, msn: str = HOME, sandbox: str = SANDBOX):
    return provision.sandbox_document(
        msn, sandbox, name,
        tuple(_row(f"4-1-{i}", TITLE, encode_label_bits(text)) for i, text in enumerate(lines, start=1)),
        role="fixture")


def _note_library() -> tuple:
    """A sandbox of archetypes holding the one a writing's rows are."""
    return (
        provision.anchor_document(HOME, arc.ARCHETYPE_SANDBOX, BASE),
        provision.sandbox_document(
            HOME, arc.ARCHETYPE_SANDBOX, note_books.NOTE_ARCHETYPE,
            (_row("4-2-1", TITLE, arc.REQUIRED_FILLER, TITLE, arc.OPTIONAL_FILLER,
                  label=note_books.NOTE_ARCHETYPE),),
            role=arc.ROLE_VALUE),
    )


def _denoted(anchor) -> str:
    return {s.name: s.bitstream for s in discover_samras_structures(anchor)}["lcl"]


def _by_ordinal(node: str) -> list[int]:
    return [int(part) for part in node.split("-")]


class _Home(unittest.TestCase):
    """A store made by ``init``: one instance, whose ``system`` sandbox was born with its tree."""

    def setUp(self) -> None:
        env = mock.patch.dict(os.environ, {IDENTITY_POLICY_TOKEN: "mss_binary_v4"})
        env.start()
        self.addCleanup(env.stop)
        self.enterContext(fr.instance_namespaces_isolated())
        tmp = tempfile.TemporaryDirectory(prefix="micyte_tree_verbs_")
        self.addCleanup(tmp.cleanup)
        made = provision.init_store(Path(tmp.name) / "home.sqlite3", title="Home",
                                    draft_base=True, now=1000)
        self.engine = Engine.open(made.path)
        self.store = self.engine.store

    def call(self, verb, *, msn: str = HOME, sandbox: str = SANDBOX, **named):
        """``verb`` as the instance calls it: its msn named, and the instance in scope."""
        with use_instance(msn):
            return verb(self.store, sandbox_id=sandbox, msn_id=msn, **named)

    def live(self, *names: str, msn: str = HOME, sandbox: str = SANDBOX) -> dict:
        live, refused = write_kernel.load_live(
            self.store, ("anchor", TREE, *names), sandbox=sandbox, msn_id=msn)
        self.assertIsNone(refused)
        return live

    def nodes(self, under: str = OBJECTS, **whose) -> dict[str, str]:
        """``{node: title}`` for ``under`` and everything beneath it, in tree order."""
        tree = self.live(**whose)[TREE]
        return {node: write_kernel.node_label(tree, node)
                for node in sorted(node_kind_index(tree), key=_by_ordinal)
                if node == under or node.startswith(under + "-")}

    def assert_the_anchor_denotes_the_tree(self, **whose) -> None:
        live = self.live(**whose)
        self.assertEqual(_denoted(live["anchor"]),
                         build_magnitude_bitstream(set(node_kind_index(live[TREE]))))

    def held(self) -> dict[str, list]:
        """Every document the store holds, by id, with its rows: for a before and after."""
        return {str(d.document_id): [row.raw for row in d.rows]
                for sandbox in self.store.sandbox_names(tenant_id=TENANT)
                for msn in (HOME, OTHER)
                for d in self.store.read_documents_by_sandbox(
                    tenant_id=TENANT, sandbox=sandbox, msn_id=msn)}

    def names(self, sandbox: str = SANDBOX) -> list[str]:
        return sorted(d.canonical_name for d in self.store.read_documents_by_sandbox(
            tenant_id=TENANT, sandbox=sandbox))

    def define(self, label: str, under: str = OBJECTS, **more) -> str:
        answer = self.call(write.define_type, parent_node=under, label=label, **more)
        self.assertTrue(answer["ok"], answer)
        return answer["node"]

    def slot(self, title: str, *, msn: str = HOME, sandbox: str = SANDBOX) -> str:
        """An unassigned slot on the documents listing, minted the way the listing's own
        verb mints one (``micyte.engine.documents.write.create_document``), with no
        document on it yet: that is each fixture's to give it. ``define_type`` is not the
        way in: a child is not defined on a listing."""
        from micyte.agro.doc_lib import LclBuilder

        live = self.live(msn=msn, sandbox=sandbox)
        log = ld.read_log(live[TREE])
        builder = LclBuilder(list(live[TREE].rows))
        made = builder.mint_new_child(log.slot_root, title, builder.type_marker,
                                      icon=log.glyph_slot("document") or builder.default_glyph)
        with use_instance(msn):
            write._write(self.store, live, builder)
        return made

    def workshop(self) -> None:
        """``tools`` holding ``hammers`` and ``saws``, then ``plants``, then ``seeds``."""
        self.assertEqual(self.define("tools"), "1-3-1")
        self.assertEqual(self.define("hammers", "1-3-1"), "1-3-1-1")
        self.assertEqual(self.define("saws", "1-3-1"), "1-3-1-2")
        self.assertEqual(self.define("plants"), "1-3-2")
        self.assertEqual(self.define("seeds"), "1-3-3")


class AChildGoesWhereAChildIsRead(_Home):
    """A child is read by where it hangs (``LocalDomainLog.takes_no_child``): under the
    root it is a branch beside the structure, under meta one of the things a sandbox keeps
    about itself, in a listing an entry nothing made. The three verbs that define a child
    ask the one rule, and each refusal says where such a child goes."""

    NOWHERE = (("1", "1 is the root of this tree and holds its structure; a branch of your own "
                     "is a child of objects (1-3)"),
               ("1-1", "1-1 is meta, which keeps what the sandbox says about itself at fixed "
                       "places; a child here would be read as one of them. A node of your own "
                       "is a child of objects (1-3)"),
               ("1-1-1", "1-1-1 is on the glyphs listing (1-1-1), which is filled by its own verb "
                         "(a glyph is brought from the library); a child defined here would be "
                         "read as an entry nothing made"),
               (DOCUMENTS, "1-1-2 is on the documents listing (1-1-2), which is filled by its own "
                           "verb (a document is created or attached); a child defined here "
                           "would be read as an entry nothing made"),
               ("1-1-3", "1-1-3 is on the sources listing (1-1-3), which is filled by its own verb "
                         "(a source is pinned); a child defined here would be read as an entry "
                         "nothing made"),
               ("1-1-4", "1-1-4 is on the artifacts listing (1-1-4), which is filled by its own verb "
                         "(a file is filed); a child defined here would be read as an entry "
                         "nothing made"),
               ("1-1-5", "1-1-5 names the sandbox itself and holds nothing beneath it; a node of "
                         "your own is a child of objects (1-3)"))

    def verbs(self, parent: str):
        return (("define_type", lambda: self.call(write.define_type, parent_node=parent, label="kid")),
                ("define_type, unique", lambda: self.call(write.define_type, parent_node=parent,
                                                           label="kid", unique=True)),
                ("define_record_type", lambda: self.call(write.define_record_type, parent_node=parent,
                                                         label="suppliers", fields="name")),
                ("create_instance", lambda: self.call(write.create_instance, type_node=parent,
                                                      fields={"name": "Acme Seeds"})))

    def test_no_verb_defines_a_child_in_the_structure(self) -> None:
        held = self.held()
        log = ld.read_log(self.live()[TREE])
        self.assertEqual([log.label_of(node) for node, _ in self.NOWHERE],
                         ["local_domain", "meta", "glyphs", "documents", "sources", "artifacts", "System"],
                         "the fixture: these are the places the sentences name")
        for parent, said in self.NOWHERE:
            for name, verb in self.verbs(parent):
                with self.subTest(parent=parent, verb=name):
                    self.assertEqual(verb(), {"ok": False, "error": said})
        self.assertEqual(self.held(), held, "a refused child changed the store")

    def test_nor_on_an_entry_of_a_listing(self) -> None:
        slot = self.slot("Field notes")
        held = self.held()
        for parent in ("1-1-4-1", slot):
            for name, verb in self.verbs(parent):
                with self.subTest(parent=parent, verb=name):
                    answer = verb()
                    self.assertFalse(answer["ok"], answer)
                    self.assertIn("a child defined here would be read as an entry nothing made",
                                  answer["error"])
        self.assertEqual(self.held(), held)

    def test_a_child_is_defined_under_objects_classes_and_a_branch_of_ones_own(self) -> None:
        self.assertEqual(self.define("tools"), "1-3-1")
        self.assertEqual(self.define("hammers", "1-3-1"), "1-3-1-1")
        made = self.call(write.define_type, parent_node="1-2", label="makers")
        self.assertTrue(made["ok"], made)
        self.assertEqual(ld.parent_of(made["node"]), "1-2")
        record = self.call(write.define_record_type, parent_node="1-3-1", label="suppliers",
                           fields="name")
        self.assertTrue(record["ok"], record)
        entry = self.call(write.create_instance, type_node=record["node"],
                          fields={"name": "Acme Seeds"})
        self.assertTrue(entry["ok"], entry)
        self.assert_the_anchor_denotes_the_tree()

    def test_the_card_offers_a_child_exactly_where_the_verb_would_define_one(self) -> None:
        """The card's Child and the verb read the one rule, so a person is not offered a
        button that is then refused, nor refused where no button was."""
        from micyte.tools.lcl_editor import LclEditorViewer

        def offered(node: str) -> tuple[bool, bool]:
            """Whether the card at ``node`` offers a child, and a record type to declare."""
            with use_instance(HOME):
                payload = LclEditorViewer().build_panel_payload(
                    engine=self.engine, sandbox_id=SANDBOX, document_id="", datum_address="",
                    extra_query={"lcl_node": node})
            self.assertEqual(payload["card"]["node"], node)
            return (bool(payload["card"]["can_child"]),
                    "Declare a record type under" in str(payload.get("panes", "")))

        self.define("tools")
        log = ld.read_log(self.live()[TREE])
        offers = 0
        for node in sorted(log.entries, key=_by_ordinal):
            child, record_type = offered(node)
            answer = self.call(write.define_type, parent_node=node, label="probe kid")
            with self.subTest(node=node):
                self.assertEqual(child, bool(answer["ok"]), answer)
                self.assertLessEqual(record_type, child,
                                     "declaring a record type defines a child")
                if log.takes_no_child(node):
                    self.assertEqual(answer, {"ok": False, "error": log.takes_no_child(node)})
                elif answer["ok"]:
                    offers += 1
                    removed = self.call(write.delete_node, node=answer["node"],
                                        descendants="delete", confirm="probe_kid")
                    self.assertTrue(removed["ok"], removed)
                else:
                    self.assertIn("only a type node can take", answer["error"])
        self.assertGreaterEqual(offers, 3, "classes, objects and the branch made here")
        refused = sorted((node for node in log.entries if log.takes_no_child(node)), key=_by_ordinal)
        self.assertEqual(refused[:3], ["1", "1-1", "1-1-1"])
        self.assertNotIn("1-2", refused)
        self.assertNotIn(OBJECTS, refused)
        self.assertNotIn("1-3-1", refused)


class TheStructureIsFoundByItsNames(_Home):
    def test_no_part_of_the_structure_is_renamed(self) -> None:
        """Renamed, the root would leave a tree with no structure, and every rule that
        protects one would stop being applied to it."""
        held = self.held()
        log = ld.read_log(self.live()[TREE])
        named = sorted(log.named_structure(), key=_by_ordinal)
        self.assertEqual(named[:7], ["1", "1-1", "1-1-1", DOCUMENTS, "1-1-3", "1-1-4", "1-1-4-1"])
        self.assertTrue({"1-2", OBJECTS, "1-4"} <= set(named))
        for node in named:
            for label in ("renamed", log.label_of(node)):
                with self.subTest(node=node, label=label):
                    answer = self.call(write.rename_node, node=node, label=label)
                    self.assertFalse(answer["ok"], answer)
                    self.assertIn("not renamed", answer["error"])
        self.assertEqual(self.held(), held)
        self.assertTrue(ld.read_log(self.live()[TREE]).canonical)

    def test_the_sandboxs_own_name_and_a_persons_nodes_are(self) -> None:
        retitled = self.call(write.rename_node, node="1-1-5", label="Home Base")
        self.assertEqual((retitled["ok"], retitled["label"]), (True, "Home Base"))
        self.define("tools")
        self.assertEqual(self.call(write.rename_node, node="1-3-1", label="Hand tools")["label"],
                         "hand_tools")


class TheCardOffersARenameAndAMoveWhereTheVerbsWouldMakeOne(_Home):
    """A node's card draws its name as one to type over, and a Move, only where the verb
    behind each would do it: for every node of the instance's own tree (which has the
    sandboxes branch) and of a party's sandbox's (which is shaped as a hosted one is)."""

    PARTYS = "climate"

    def setUp(self) -> None:
        super().setUp()
        provision.enrol(self.store, sandbox=self.PARTYS, title="Thermostat", manager=True)
        for sandbox in (SANDBOX, self.PARTYS):
            for label, under in (("tools", OBJECTS), ("plants", OBJECTS), ("hammers", "1-3-1")):
                made = self.call(write.define_type, sandbox=sandbox, parent_node=under, label=label)
                self.assertTrue(made["ok"], made)
            self.slot("Field notes", sandbox=sandbox)

    def card(self, sandbox: str, node: str) -> dict:
        from micyte.tools.lcl_editor import LclEditorViewer

        with use_instance(HOME):
            payload = LclEditorViewer().build_panel_payload(
                engine=self.engine, sandbox_id=sandbox, document_id="", datum_address="",
                extra_query={"lcl_node": node})
        self.assertEqual(payload["card"]["node"], node)
        return payload["card"]

    def every_node(self):
        for sandbox in (SANDBOX, self.PARTYS):
            log = ld.read_log(self.live(sandbox=sandbox)[TREE])
            for node in sorted(log.entries, key=_by_ordinal):
                yield sandbox, log, node

    def test_a_name_can_be_typed_over_exactly_where_the_verb_would_rename(self) -> None:
        renamed, kept = [], []
        for sandbox, log, node in self.every_node():
            offered = self.card(sandbox, node)["can_rename"]
            answer = self.call(write.rename_node, sandbox=sandbox, node=node, label="Probe name")
            with self.subTest(sandbox=sandbox, node=node):
                self.assertIs(offered, bool(answer["ok"]), answer)
                self.assertIs(offered, not log.keeps_its_name(node))
            if answer["ok"]:
                self.assertTrue(answer["renamed"], answer)
                renamed.append((sandbox, node))
                back = self.call(write.rename_node, sandbox=sandbox, node=node,
                                 label=answer["was"])
                self.assertTrue(back["ok"], back)
            else:
                kept.append((sandbox, node))
        # Each of the three kinds that keep a name was met, and each kind a person names.
        for node in ("1", "1-1", OBJECTS, "1-1-2-1", "1-4", "1-4-1", "1-4-3"):
            self.assertIn((SANDBOX, node), kept)
        self.assertIn((self.PARTYS, "1"), kept)
        self.assertNotIn((self.PARTYS, "1-4"), kept, "a party's sandbox has no such branch")
        for node in ("1-1-5", "1-3-1", "1-3-1-1", "1-1-1-1"):
            self.assertIn((SANDBOX, node), renamed)
            self.assertIn((self.PARTYS, node), renamed)
        slots = [node for sandbox, node in renamed
                 if sandbox == SANDBOX and node.startswith("1-1-2-")]
        self.assertTrue(slots, "a document a person made is retitled on its card")

    def test_a_group_is_offered_above_exactly_where_the_verb_would_insert_one(self) -> None:
        inserted, refused = [], []
        # From the last address to the first: a group above a node re-addresses that node
        # and what is beneath it, every one of which has been asked by then.
        every = list(self.every_node())
        for count, (sandbox, log, node) in enumerate(reversed(every)):
            offered = self.card(sandbox, node)["can_insert"]
            answer = self.call(write.insert_node, sandbox=sandbox, node=node,
                               label=f"probe group {count}")
            with self.subTest(sandbox=sandbox, node=node):
                self.assertIs(offered, bool(answer["ok"]), answer)
                self.assertIs(offered, not log.takes_no_group_above(node))
            (inserted if answer["ok"] else refused).append((sandbox, node))
        for sandbox in (SANDBOX, self.PARTYS):
            # The root, the structure, an entry of a listing (a glyph, a document, a kind).
            for node in ("1", "1-1", OBJECTS, "1-2", "1-1-1-1", "1-1-2-1", "1-1-5", "1-2-1"):
                self.assertIn((sandbox, node), refused)
            for node in ("1-3-1", "1-3-1-1", "1-3-2"):
                self.assertIn((sandbox, node), inserted)
        self.assertIn((SANDBOX, "1-4"), refused)
        self.assertIn((SANDBOX, "1-4-3"), refused)

    def test_a_move_is_offered_exactly_where_the_verb_would_make_one(self) -> None:
        """``parents`` is the one list the control beside the name and the Move button
        read; where it is empty the page draws no Move. So a node listed nowhere is one
        the verb moves nowhere, and a node listed somewhere is one the verb moves to the
        first place listed."""
        place = "1-3-2"
        every = list(self.every_node())
        nowhere = 0
        for sandbox, _log, node in every:
            if node == place or self.card(sandbox, node)["parents"]:
                continue
            nowhere += 1
            held = self.held()
            for target in (place, ""):
                for descendants in ("follow", "promote"):
                    answer = self.call(write.move_node, sandbox=sandbox, node=node,
                                       new_parent=target, descendants=descendants)
                    with self.subTest(sandbox=sandbox, node=node, target=target):
                        self.assertFalse(answer["ok"] and answer.get("moved", True), answer)
            self.assertEqual(self.held(), held)
        self.assertGreater(nowhere, 20)
        # The control for that: the place is one the card offers a node of a person's own.
        for sandbox in (SANDBOX, self.PARTYS):
            offered = [choice["value"] for choice in self.card(sandbox, "1-3-1-1")["parents"]]
            self.assertIn(place, offered)
            self.assertIn("", offered, "the top level is offered to a node beneath it")
        # Then every node that is listed somewhere is moved there, from the last address
        # to the first: a move closes up the later children of the parent it leaves and
        # lands after the children its new parent has, so no node still to be asked has
        # been re-addressed by then.
        somewhere = 0
        for sandbox, _log, node in reversed(every):
            offered = [choice["value"] for choice in self.card(sandbox, node)["parents"]]
            if not offered:
                continue
            somewhere += 1
            moved = self.call(write.move_node, sandbox=sandbox, node=node, new_parent=offered[0],
                              descendants="follow")
            with self.subTest(sandbox=sandbox, node=node, to=offered[0]):
                self.assertTrue(moved["ok"] and moved.get("moved", True), moved)
                self.assertNotEqual(moved["new_node"], node)
        self.assertGreater(somewhere, 20)
        for sandbox in (SANDBOX, self.PARTYS):
            self.assert_the_anchor_denotes_the_tree(sandbox=sandbox)


class TheSandboxesBranchIsTheInstancesToMint(_Home):
    """The system sandbox's tree has one branch more, ``1-4``, and beneath it the instance
    mints: an address there is given out once and kept, because other parties hold it
    (``docs/standards/mpi/system-tree.md`` §4). Every verb of a tree refuses there, by name."""

    MINTED = ("1-4", "1-4-1", "1-4-2", "1-4-2-1", "1-4-2-1-1")

    def setUp(self) -> None:
        super().setUp()
        self.define("tools")
        self.branch = self.live()[TREE]

    def test_the_branch_is_there_and_read_as_any_node_is(self) -> None:
        log = ld.read_log(self.branch)
        self.assertEqual((log.sandbox_root, log.canonical), ("1-4", True))
        self.assertEqual([(node, log.label_of(node)) for node in self.MINTED], [
            ("1-4", "sandboxes"), ("1-4-1", "System"), ("1-4-2", "Library"),
            ("1-4-2-1", "MSL base"), ("1-4-2-1-1", "base 0")])
        self.assertTrue(all(log.is_minted(node) for node in self.MINTED))
        self.assertFalse(any(log.is_minted(node) for node in ("1", "1-1", "1-3", "1-3-1", "1-41")))
        self.assert_the_anchor_denotes_the_tree()
        # Another sandbox's tree has no such branch: there the fourth place is its owner's.
        other = ld.read_log(self.live(sandbox="garden")[TREE]) if "garden" in self.store.sandbox_names(
            tenant_id=TENANT) else None
        self.assertIsNone(other)

    def test_the_card_offers_none_of_them_there(self) -> None:
        """A node's card is what a person is offered. Where every verb refuses, the card
        offers none: no child, no group above, no delete, no parent to move under, no
        glyph, no document, no writing to save and no record type to declare. A control
        that can only be refused is a promise the page does not keep."""
        from micyte.tools.lcl_editor import LclEditorViewer

        def panel(node: str) -> dict:
            with use_instance(HOME):
                return LclEditorViewer().build_panel_payload(
                    engine=self.engine, sandbox_id=SANDBOX, document_id="", datum_address="",
                    extra_query={"lcl_node": node})

        flags = ("can_child", "can_insert", "can_delete", "can_icon", "can_document",
                 "can_document_under")
        for node in self.MINTED:
            with self.subTest(node=node):
                payload = panel(node)
                card = payload["card"]
                self.assertEqual(card["node"], node)
                self.assertEqual({flag: bool(card[flag]) for flag in flags},
                                 dict.fromkeys(flags, False))
                self.assertEqual(card["parents"], [])
                self.assertEqual(card["note"]["save"], {}, "no writing is saved there")
                self.assertEqual(payload.get("panes", []), [], "no record type is declared there")
        # The control: on a branch of the person's own, the same card offers each of them.
        payload = panel("1-3-1")
        card = payload["card"]
        self.assertEqual((card["node"], card["label"]), ("1-3-1", "tools"))
        self.assertEqual({flag: bool(card[flag]) for flag in flags}, dict.fromkeys(flags, True))
        self.assertTrue(card["note"]["save"]["route"])
        self.assertIn("Declare a record type under tools", str(payload["panes"]))
        # ...and no other node is offered a place beneath the branch.
        self.assertFalse([choice for choice in card["parents"]
                          if str(choice["value"]).startswith("1-4")])

    def test_every_verb_refuses_there(self) -> None:
        from micyte.engine.documents import write as docs

        slot = self.slot("Field notes")
        held = self.held()
        for node in self.MINTED:
            tried = {
                "define_type": lambda n=node: self.call(write.define_type, parent_node=n, label="kid"),
                "define_record_type": lambda n=node: self.call(
                    write.define_record_type, parent_node=n, label="suppliers", fields="name"),
                "create_instance": lambda n=node: self.call(
                    write.create_instance, type_node=n, fields={"name": "x"}),
                "insert_node": lambda n=node: self.call(write.insert_node, node=n, label="above"),
                "rename_node": lambda n=node: self.call(write.rename_node, node=n, label="renamed"),
                "move_node": lambda n=node: self.call(
                    write.move_node, node=n, new_parent=OBJECTS, descendants="follow"),
                "move_node, under it": lambda n=node: self.call(
                    write.move_node, node="1-3-1", new_parent=n, descendants="follow"),
                "delete_node": lambda n=node: self.call(
                    write.delete_node, node=n, descendants="delete",
                    confirm=ld.read_log(self.branch).label_of(n)),
                "delete_node, promote": lambda n=node: self.call(
                    write.delete_node, node=n, descendants="promote",
                    confirm=ld.read_log(self.branch).label_of(n)),
                "set_node_icon": lambda n=node: self.call(docs.set_node_icon, node=n, icon="1-1-1-2"),
                "set_node_icon, none": lambda n=node: self.call(docs.set_node_icon, node=n, icon=""),
                "create_document, on it": lambda n=node: self.call(
                    docs.create_document, title="Notes", kind="text", node=n),
                "create_document, under it": lambda n=node: self.call(
                    docs.create_document, title="Notes", kind="text", under=n),
                "attach_document": lambda n=node: self.call(docs.attach_document, node=n, slot=slot),
            }
            for name, verb in tried.items():
                with self.subTest(node=node, verb=name):
                    answer = verb()
                    self.assertFalse(answer.get("ok"), answer)
                    self.assertIn(f"{node} is on this instance's sandboxes branch",
                                  answer["error"], name)
        self.assertEqual(self.held(), held, "a refused verb changed the store")
        self.assert_the_anchor_denotes_the_tree()

    def test_the_rest_of_the_tree_is_its_owners_as_it_was(self) -> None:
        self.assertEqual(self.define("saws", "1-3-1"), "1-3-1-1")
        moved = self.call(write.move_node, node="1-3-1-1", new_parent=OBJECTS, descendants="follow")
        self.assertEqual((moved["ok"], moved["new_node"]), (True, "1-3-2"))
        gone = self.call(write.delete_node, node="1-3-2", descendants="delete", confirm="saws")
        self.assertTrue(gone["ok"], gone)
        log = ld.read_log(self.live()[TREE])
        self.assertEqual([node for node in self.MINTED if node in log.entries], list(self.MINTED),
                         "and nothing beneath the branch moved with it")
        self.assert_the_anchor_denotes_the_tree()

    def test_a_tree_with_a_fourth_branch_of_its_owners_is_not_a_system_tree(self) -> None:
        """The branch is found by its place AND its name. A tree whose root holds a fourth
        child called something else (one live tree does) keeps it as its owner's."""
        from micyte.agro.doc_lib import LclBuilder

        rows = [row for row in self.branch.rows
                if not (ld.read_log(self.branch).is_minted(str(_defined(row))))]
        builder = LclBuilder(rows)
        builder.define("1-4", "season_stages")
        log = ld.read_log(type("Rows", (), {"rows": tuple([*rows, *builder.overlay.values()])})())
        self.assertEqual((log.sandbox_root, log.canonical), ("", True))
        self.assertFalse(log.is_minted("1-4"))
        self.assertEqual(log.label_of("1-4"), "season_stages")


def _defined(row) -> str:
    """The node a definition row defines, or ``""``."""
    head = row.raw[0] if row.raw else []
    return str(head[2]) if len(head) > 2 and str(row.datum_address).startswith("4-") else ""


class DefiningAType(_Home):
    def test_the_tree_a_store_is_born_with_has_a_branch_for_a_persons_own(self) -> None:
        self.assertEqual(self.nodes(), {OBJECTS: "objects"})
        self.assertEqual(self.names(), ["anchor", TREE, "seats"])
        self.assert_the_anchor_denotes_the_tree()

    def test_a_type_is_minted_under_a_type_and_the_anchor_denotes_it(self) -> None:
        before = self.live()
        answer = self.call(write.define_type, parent_node=OBJECTS, label="Hand Tools")
        self.assertEqual(answer, {"ok": True, "node": "1-3-1", "label": "hand_tools", "created": True})
        self.assertEqual(self.nodes(), {OBJECTS: "objects", "1-3-1": "hand_tools"})
        self.assert_the_anchor_denotes_the_tree()
        after = self.live()
        for name in ("anchor", TREE):
            with self.subTest(document=name):
                self.assertNotEqual(after[name].document_id, before[name].document_id,
                                    "its rows changed, so the id its content gives did")
                self.assertEqual(after[name].canonical_name, before[name].canonical_name)
        self.assertEqual(self.names(), ["anchor", TREE, "seats"], "nothing was added beside them")

    def test_a_label_already_there_is_returned_and_an_identity_is_minted_beside_it(self) -> None:
        self.define("tools")
        held = self.held()
        again = self.call(write.define_type, parent_node=OBJECTS, label="Tools")
        self.assertEqual(again, {"ok": True, "node": "1-3-1", "label": "tools", "created": False})
        self.assertEqual(self.held(), held, "a word already in the vocabulary writes nothing")
        other = self.call(write.define_type, parent_node=OBJECTS, label="tools", unique=True)
        self.assertEqual(other, {"ok": True, "node": "1-3-2", "label": "tools_2", "created": True})
        self.assertEqual(self.nodes(), {OBJECTS: "objects", "1-3-1": "tools", "1-3-2": "tools_2"})
        self.assert_the_anchor_denotes_the_tree()

    def test_a_name_the_store_cannot_hold_is_refused_in_a_sentence(self) -> None:
        """A title is kept eight bits a character. An accented letter reached the encoder and
        the verb raised ``UnicodeEncodeError`` (the page showed it; the route answered 500)."""
        self.define("tools")
        held = self.held()
        for verb, said in ((write.define_type, {"parent_node": OBJECTS, "label": "Caf\u00e9"}),
                           (write.define_root_type, {"label": "R\u00e2teaux"}),
                           (write.rename_node, {"node": "1-3-1", "label": "outils \u00e0 main"})):
            with self.subTest(verb=verb.__name__):
                answer = self.call(verb, **said)
                self.assertFalse(answer.get("ok"), answer)
                self.assertIn("plain letters", str(answer.get("error")), answer)
                self.assertEqual(self.held(), held, "a refused name writes nothing")

    def test_the_same_label_under_another_parent_is_another_node(self) -> None:
        self.define("tools")
        self.define("spares")
        self.assertEqual(self.define("blades", "1-3-1"), "1-3-1-1")
        self.assertEqual(self.define("blades", "1-3-2"), "1-3-2-1")
        self.assert_the_anchor_denotes_the_tree()

    def test_at_the_top_of_a_tree_that_keeps_one_root_it_is_filed_with_a_persons_own(self) -> None:
        answer = self.call(write.define_root_type, label="Plants")
        self.assertEqual(answer, {"ok": True, "node": "1-3-1", "label": "plants", "created": True,
                                  "under": OBJECTS})
        self.assertEqual([n for n in node_kind_index(self.live()[TREE]) if "-" not in n], ["1"],
                         "the tree still has its one root")
        self.assert_the_anchor_denotes_the_tree()

    def test_what_is_refused_writes_nothing(self) -> None:
        held = self.held()
        for named, says in (
            ({"parent_node": "1-9", "label": "tools"}, "1-9 is not a defined lcl node"),
            ({"parent_node": OBJECTS, "label": "  "}, "a type needs a label"),
            ({"parent_node": "", "label": "tools"}, "define_type needs a node"),
        ):
            with self.subTest(named=named):
                self.assertEqual(self.call(write.define_type, **named), {"ok": False, "error": says})
        self.assertEqual(self.call(write.define_type, sandbox="", parent_node=OBJECTS, label="tools"),
                         {"ok": False, "error": "no sandbox specified"})
        nowhere = self.call(write.define_type, sandbox="orchard", parent_node=OBJECTS, label="tools")
        self.assertFalse(nowhere["ok"])
        self.assertIn("orchard", nowhere["error"])
        self.assertEqual(self.held(), held)

    def test_a_verb_is_handed_the_store_and_reaches_no_file(self) -> None:
        """The store here is asked through its doors only. A verb that opened the file
        beneath it would be a second way in, on a path a store is not obliged to have."""
        source = Path(write.__file__).read_text(encoding="utf-8")
        for reach in ("open_mos_store", "db_file", "_connect", "sqlite3"):
            self.assertNotIn(reach, source)


class WhoseTreeItIs(_Home):
    """Two instances each hold a sandbox of one name, each with its own tree."""

    def setUp(self) -> None:
        super().setUp()
        requirement = next(r for r in baseline.BASELINE_DOCUMENTS if r.name == TREE)
        for msn in (HOME, OTHER):
            anchor = provision.anchor_document(msn, "garden", BASE)
            self.store.replace_documents_efficient(tenant_id=TENANT, replacements=[(None, anchor)])
            fr.register_instance_namespace(msn, "garden", fr.MSL, source="this test")

            def build(rows, msn=msn):
                return provision.sandbox_document(
                    msn, "garden", baseline.provision_name(requirement), tuple(rows),
                    role="local_domain", metadata={"archetype": requirement.archetype})
            with use_instance(msn):
                answer = local_domain.provision_local_domain(
                    self.store, msn=msn, sandbox="garden", namespace=fr.MSL, anchor=anchor,
                    build_document=build)
            self.assertTrue(answer["ok"], answer)

    def test_a_name_two_instances_hold_is_refused_until_the_msn_says_whose(self) -> None:
        held = self.held()
        answer = write.define_type(self.store, sandbox_id="garden", parent_node=OBJECTS, label="beds")
        self.assertFalse(answer["ok"])
        self.assertIn("2 instances", answer["error"])
        for msn in (HOME, OTHER):
            self.assertNotIn(msn, answer["error"], "it names neither of them")
        self.assertEqual(self.held(), held)

    def test_named_only_that_instances_tree_changes(self) -> None:
        theirs = self.live(msn=HOME, sandbox="garden")
        answer = self.call(write.define_type, msn=OTHER, sandbox="garden", parent_node=OBJECTS,
                           label="beds")
        self.assertEqual(answer["node"], "1-3-1")
        self.assertEqual(self.nodes(msn=OTHER, sandbox="garden"), {OBJECTS: "objects", "1-3-1": "beds"})
        self.assertEqual(self.nodes(msn=HOME, sandbox="garden"), {OBJECTS: "objects"})
        untouched = self.live(msn=HOME, sandbox="garden")
        for name in ("anchor", TREE):
            self.assertEqual(untouched[name].document_id, theirs[name].document_id, name)
        self.assert_the_anchor_denotes_the_tree(msn=OTHER, sandbox="garden")
        self.assert_the_anchor_denotes_the_tree(msn=HOME, sandbox="garden")

    def gardens(self) -> dict[str, dict[str, list]]:
        """Each instance's ``garden``: every document by id, with its rows."""
        return {msn: {str(d.document_id): [row.raw for row in d.rows]
                      for d in self.store.read_documents_by_sandbox(
                          tenant_id=TENANT, sandbox="garden", msn_id=msn)}
                for msn in (HOME, OTHER)}

    def test_the_msn_a_verb_is_handed_says_whose_whoever_is_in_scope(self) -> None:
        """Every verb, called for one instance while ANOTHER is in scope: how a host's operator
        edits a tree that is not their own. A verb that asked the store for the sandbox by its
        name alone would be answered with the tree of whoever is in scope."""
        before = self.gardens()

        def for_home(verb, **named) -> dict:
            with use_instance(OTHER):
                answer = verb(self.store, sandbox_id="garden", msn_id=HOME, **named)
            self.assertTrue(answer["ok"], (verb.__name__, answer))
            self.assertEqual(self.gardens()[OTHER], before[OTHER], verb.__name__)
            return answer

        for_home(write.define_type, parent_node=OBJECTS, label="beds")
        for_home(write.define_type, parent_node="1-3-1", label="north")
        for_home(write.define_root_type, label="sheds")
        for_home(write.rename_node, node="1-3-1", label="plots")
        for_home(write.insert_node, node="1-3-1", label="grounds")
        self.assertEqual(self.nodes(msn=HOME, sandbox="garden"), {
            OBJECTS: "objects", "1-3-1": "grounds", "1-3-1-1": "plots", "1-3-1-1-1": "north",
            "1-3-2": "sheds"})
        for_home(write.move_node, node="1-3-1-1-1", new_parent="1-3-2", descendants="follow")
        for_home(write.delete_node, node="1-3-2-1", descendants="delete")
        container = for_home(write.define_record_type, parent_node=OBJECTS, label="Suppliers",
                             fields="name\nphone")["node"]
        record = for_home(write.create_instance, type_node=container,
                          fields={"name": "Acme Seeds", "phone": "1"})["node"]
        for_home(write.save_instance, node=record, fields={"name": "Acme Seeds", "phone": "2"})
        for_home(write.delete_instance, node=record, confirm="Acme Seeds")
        for_home(write.delete_type, node=container, confirm="suppliers")
        self.assertEqual(self.nodes(msn=HOME, sandbox="garden"), {
            OBJECTS: "objects", "1-3-1": "grounds", "1-3-1-1": "plots", "1-3-2": "sheds"})
        self.assertEqual(self.nodes(msn=OTHER, sandbox="garden"), {OBJECTS: "objects"})
        self.assert_the_anchor_denotes_the_tree(msn=HOME, sandbox="garden")

    def test_a_re_key_follows_the_named_instances_writings_and_no_others(self) -> None:
        for msn in (HOME, OTHER):
            for label in ("First notes", "Second notes"):
                self.slot(label, msn=msn, sandbox="garden")
            self.store.replace_documents_efficient(tenant_id=TENANT, replacements=[
                (None, _writing("1-1-2-3", "the first", msn=msn, sandbox="garden")),
                (None, _writing("1-1-2-4", "the second", msn=msn, sandbox="garden"))])
        before = self.gardens()

        def writings(msn: str) -> list[str]:
            return sorted(d.canonical_name for d in self.store.read_documents_by_sandbox(
                tenant_id=TENANT, sandbox="garden", msn_id=msn) if ld.is_node_address(d.canonical_name))

        self.assertEqual((writings(HOME), writings(OTHER)), (["1-1-2-3", "1-1-2-4"],) * 2)
        with use_instance(OTHER):
            answer = write.delete_node(self.store, sandbox_id="garden", msn_id=HOME, node="1-1-2-3",
                                       descendants="delete", confirm="First notes")
        self.assertTrue(answer["ok"], answer)
        self.assertEqual(answer["writings"]["deleted"], ["1-1-2-3"])
        self.assertEqual(answer["writings"]["renamed"], [{"from": "1-1-2-4", "to": "1-1-2-3"}])
        self.assertEqual(answer["writings"]["failures"], [])
        self.assertEqual(writings(HOME), ["1-1-2-3"], "its second writing closed up into the first's address")
        self.assertEqual(self.gardens()[OTHER], before[OTHER], "the other instance's writings are as they were")


class Renaming(_Home):
    def test_a_rename_changes_the_title_and_nothing_else(self) -> None:
        self.workshop()
        before = self.live()
        answer = self.call(write.rename_node, node="1-3-1-1", label="Claw Hammers")
        self.assertEqual(answer, {"ok": True, "node": "1-3-1-1", "label": "claw_hammers",
                                  "was": "hammers", "renamed": True})
        self.assertEqual(self.nodes("1-3-1"), {"1-3-1": "tools", "1-3-1-1": "claw_hammers",
                                               "1-3-1-2": "saws"})
        after = self.live()
        self.assertEqual(after["anchor"].document_id, before["anchor"].document_id,
                         "the address is the identity: the anchor did not move")
        self.assertNotEqual(after[TREE].document_id, before[TREE].document_id)

    def test_the_name_it_has_writes_nothing(self) -> None:
        self.workshop()
        held = self.held()
        answer = self.call(write.rename_node, node="1-3-1-1", label="hammers")
        self.assertTrue(answer["ok"])
        self.assertFalse(answer["renamed"])
        self.assertEqual(self.held(), held)

    def test_a_siblings_name_a_reserved_slot_and_a_node_that_is_not_there_are_refused(self) -> None:
        self.workshop()
        held = self.held()
        sibling = self.call(write.rename_node, node="1-3-1-1", label="saws")
        self.assertFalse(sibling["ok"])
        self.assertIn("1-3-1-2 is already called 'saws' under 1-3-1", sibling["error"])
        reserved = self.call(write.rename_node, node="1-1-2-1", label="mine")
        self.assertFalse(reserved["ok"])
        self.assertIn("1-1-2-1 is a RESERVED slot", reserved["error"])
        self.assertIn("A reserved slot is not retitled", reserved["error"])
        self.assertEqual(self.call(write.rename_node, node="1-3-9", label="x"),
                         {"ok": False, "error": "1-3-9 is not a defined lcl node"})
        self.assertEqual(self.held(), held)

    def test_a_blank_label_is_refused_in_the_words_of_what_it_names(self) -> None:
        self.workshop()
        slot = self.slot("Field notes")
        held = self.held()
        for label in ("", "   "):
            self.assertEqual(self.call(write.rename_node, node="1-3-1", label=label),
                             {"ok": False, "error": "a node needs a label"})
            self.assertEqual(
                self.call(write.rename_node, node=slot, label=label),
                {"ok": False, "error": "a document needs a title — it is what the tree and the picker show"})
        self.assertEqual(self.held(), held)

    def test_planned_it_is_not_written(self) -> None:
        self.workshop()
        held = self.held()
        live, planned, answer = self.call(write.retitled_tree, node="1-3-2", label="Herbs")
        self.assertEqual((answer["ok"], answer["label"], answer["was"]), (True, "herbs", "plants"))
        self.assertEqual(write_kernel.node_label(planned, "1-3-2"), "herbs")
        self.assertEqual(write_kernel.node_label(live[TREE], "1-3-2"), "plants")
        self.assertEqual(self.held(), held, "the caller commits it beside its own document")

    def test_a_slots_title_is_kept_as_written_and_several_are_planned_as_one_tree(self) -> None:
        first = self.slot("First notes")
        second = self.slot("Second notes")
        self.assertEqual((first, second), ("1-1-2-3", "1-1-2-4"))
        retitled = self.call(write.rename_node, node=first, label="Notes on the Orchard")
        self.assertEqual(retitled["label"], "Notes on the Orchard", "a title is prose, not a token")
        held = self.held()
        _live, planned, answer = self.call(
            write.retitled_slots, titles={first: "Orchard", second: "Second Notes, revised"})
        self.assertEqual(answer, {"ok": True, "renamed": [first, second]})
        self.assertEqual([write_kernel.node_label(planned, n) for n in (first, second)],
                         ["Orchard", "Second Notes, revised"])
        self.assertEqual(self.held(), held)
        refused = self.call(write.retitled_slots, titles={"1-3": "not a slot"})[2]
        self.assertEqual(refused, {"ok": False, "error": "1-3 is not a document's slot on this tree"})


class Reshaping(_Home):
    def test_a_node_inserted_above_another_takes_its_address(self) -> None:
        self.workshop()
        answer = self.call(write.insert_node, node="1-3-1", label="Workshop")
        self.assertEqual((answer["ok"], answer["node"], answer["label"], answer["first_child"],
                          answer["moved"]), (True, "1-3-1", "workshop", "1-3-1-1", 3))
        self.assertEqual(self.nodes(), {
            OBJECTS: "objects", "1-3-1": "workshop", "1-3-1-1": "tools", "1-3-1-1-1": "hammers",
            "1-3-1-1-2": "saws", "1-3-2": "plants", "1-3-3": "seeds"})
        self.assert_the_anchor_denotes_the_tree()

    def test_an_insert_needs_a_label_and_a_place_in_a_persons_own_tree(self) -> None:
        self.workshop()
        slot = self.slot("Field notes")
        held = self.held()
        for named, said in (
            ({"node": "1-3-1", "label": ""}, "the inserted node needs a label"),
            ({"node": "1", "label": "above"}, "1 is the root of this tree"),
            ({"node": DOCUMENTS, "label": "above"},
             "1-1-2 (documents) is part of the local domain's base structure and takes no group above it"),
            ({"node": slot, "label": "above"},
             f"{slot} is an entry of the 'documents' branch, which is a listing, not a tree"),
        ):
            answer = self.call(write.insert_node, **named)
            self.assertFalse(answer["ok"], named)
            self.assertIn(said, answer["error"])
        self.assertEqual(self.held(), held)

    def test_a_move_to_the_parent_a_node_has_moves_nothing(self) -> None:
        self.workshop()
        held = self.held()
        for descendants in ("follow", "promote"):
            self.assertEqual(
                self.call(write.move_node, node="1-3-1-1", new_parent="1-3-1", descendants=descendants),
                {"ok": True, "node": "1-3-1-1", "new_node": "1-3-1-1", "moved": False})
        self.assertEqual(self.held(), held)

    def test_a_topic_is_not_filed_among_the_documents(self) -> None:
        self.workshop()
        held = self.held()
        answer = self.call(write.move_node, node="1-3-1", new_parent=DOCUMENTS, descendants="follow")
        self.assertEqual(answer, {"ok": False, "error": (
            "1-1-2 holds this sandbox's documents, and 1-3-1 is not one. Add a document there, "
            "or move this somewhere in the tree.")})
        self.assertEqual(self.held(), held)

    def test_the_only_root_and_a_branch_of_the_base_structure_are_not_deleted(self) -> None:
        self.workshop()
        held = self.held()
        for descendants in ("delete", "promote"):
            root = self.call(write.delete_node, node="1", descendants=descendants, confirm="local_domain")
            self.assertFalse(root["ok"])
            self.assertIn("1 is this tree's only root", root["error"])
            branch = self.call(write.delete_node, node=DOCUMENTS, descendants=descendants,
                               confirm="documents")
            self.assertFalse(branch["ok"])
            self.assertIn("1-1-2 is part of the documents branch", branch["error"])
        self.assertEqual(self.held(), held)

    def test_a_glyph_a_node_still_wears_is_not_deleted(self) -> None:
        log = ld.read_log(self.live()[TREE])
        glyph = next(node for node, entry in log.glyphs().items() if entry.label == "link")
        self.assertEqual(sorted(node for node, entry in log.entries.items()
                                if entry.icon == glyph and node != glyph), ["1-1-3"],
                         "the tree a store is born with: its sources branch wears this one")
        held = self.held()
        answer = self.call(write.delete_node, node=glyph, descendants="delete", confirm="link")
        self.assertFalse(answer["ok"], answer)
        self.assertIn("1-1-3 still wear a glyph deleted here. Give them another glyph first",
                      answer["error"])
        self.assertEqual(self.held(), held)

    def test_a_move_is_told_what_becomes_of_the_branch(self) -> None:
        self.workshop()
        held = self.held()
        unsaid = self.call(write.move_node, node="1-3-1", new_parent="1-3-3")
        self.assertFalse(unsaid["ok"])
        self.assertIn("move_node needs `descendants`", unsaid["error"])
        self.assertEqual(self.held(), held)

    def test_moved_with_its_branch_the_later_siblings_close_up(self) -> None:
        self.workshop()
        answer = self.call(write.move_node, node="1-3-1", new_parent="1-3-3", descendants="follow")
        self.assertTrue(answer["ok"], answer)
        self.assertEqual((answer["new_node"], answer["moved"], answer["promoted"]), ("1-3-2-1", 3, 0),
                         "its new parent closed up from 1-3-3 to 1-3-2 as it left")
        self.assertEqual(self.nodes(), {
            OBJECTS: "objects", "1-3-1": "plants", "1-3-2": "seeds", "1-3-2-1": "tools",
            "1-3-2-1-1": "hammers", "1-3-2-1-2": "saws"})
        self.assert_the_anchor_denotes_the_tree()

    def test_moved_alone_its_children_are_lifted_into_its_place(self) -> None:
        self.workshop()
        answer = self.call(write.move_node, node="1-3-1", new_parent="1-3-3", descendants="promote")
        self.assertTrue(answer["ok"], answer)
        self.assertEqual(answer["promoted"], 2)
        titles = sorted(self.nodes().values())
        self.assertEqual(titles, ["hammers", "objects", "plants", "saws", "seeds", "tools"],
                         "every node is still there")
        tree = self.nodes()
        tools = next(node for node, title in tree.items() if title == "tools")
        seeds = next(node for node, title in tree.items() if title == "seeds")
        self.assertEqual(tools.rpartition("-")[0], seeds, "tools is under seeds")
        for child in ("hammers", "saws"):
            node = next(n for n, title in tree.items() if title == child)
            self.assertEqual(node.rpartition("-")[0], OBJECTS, f"{child} was lifted to where tools was")
        self.assert_the_anchor_denotes_the_tree()

    def test_a_node_is_not_moved_under_itself(self) -> None:
        self.workshop()
        held = self.held()
        answer = self.call(write.move_node, node="1-3-1", new_parent="1-3-1-1", descendants="follow")
        self.assertFalse(answer["ok"])
        self.assertEqual(self.held(), held)

    def test_a_delete_is_told_what_becomes_of_the_branch(self) -> None:
        self.workshop()
        held = self.held()
        unsaid = self.call(write.delete_node, node="1-3-1")
        self.assertFalse(unsaid["ok"])
        self.assertIn("delete_node needs `descendants`", unsaid["error"])
        self.assertEqual(self.held(), held)

    def test_a_delete_that_takes_more_than_the_node_asks_for_its_name_back(self) -> None:
        self.workshop()
        held = self.held()
        unconfirmed = self.call(write.delete_node, node="1-3-1", descendants="delete")
        self.assertEqual(unconfirmed, {"ok": False, "error": (
            "type 'tools' to confirm: this removes 3 node(s). It cannot be undone.")})
        self.assertEqual(self.call(write.delete_node, node="1-3-1", descendants="delete",
                                   confirm="plants"), unconfirmed)
        self.assertEqual(self.held(), held)
        answer = self.call(write.delete_node, node="1-3-1", descendants="delete", confirm=" Tools ")
        self.assertTrue(answer["ok"], answer)
        self.assertEqual(answer["removed"], ["1-3-1", "1-3-1-1", "1-3-1-2"])
        self.assertEqual(self.nodes(), {OBJECTS: "objects", "1-3-1": "plants", "1-3-2": "seeds"},
                         "the later siblings closed up")
        self.assert_the_anchor_denotes_the_tree()

    def test_deleted_alone_its_children_are_lifted_into_its_place(self) -> None:
        self.workshop()
        answer = self.call(write.delete_node, node="1-3-1", descendants="promote", confirm="tools")
        self.assertTrue(answer["ok"], answer)
        self.assertEqual(answer["removed"], ["1-3-1"])
        self.assertEqual(sorted(self.nodes().values()), ["hammers", "objects", "plants", "saws", "seeds"])
        self.assertEqual({n.rpartition("-")[0] for n in self.nodes() if n != OBJECTS}, {OBJECTS},
                         "all of them children of the branch now")
        self.assert_the_anchor_denotes_the_tree()

    def test_a_reserved_slot_is_neither_moved_nor_deleted(self) -> None:
        self.workshop()
        held = self.held()
        for answer in (
            self.call(write.move_node, node="1-1-2-1", new_parent="1-3-1", descendants="follow"),
            self.call(write.delete_node, node="1-1-2-2", descendants="delete", confirm="local_domain"),
        ):
            self.assertFalse(answer["ok"], answer)
        self.assertEqual(self.held(), held)


class AMoveKeepsTheBaseStructure(_Home):
    """The base structure a tree is born with stays where it is, whatever a move names.

    A tree made by ``init`` is canonical: ONE root, the person's own branches under
    ``objects`` (2026-09-08). The move verb's rules were written when the structure was
    the meta root and its two branches, and read every later node of it as "the documents
    branch". So it refused the top of ``objects`` named by its address, let "(top level)"
    make a second root beside the structure, and let a document's slot, the reserved pair
    and a glyph be filed under ``objects``, the root or another branch of the structure.
    The anchor's slot, once moved, left a sandbox that could take no document again, and no
    move could bring it back. Each case is one a person could ask for from the node card.
    """

    def setUp(self) -> None:
        super().setUp()
        from micyte.engine.documents import write as documents

        self.workshop()
        made = self.call(documents.create_document, title="Heating notes", kind="text")
        self.assertTrue(made["ok"], made)
        self.slot = made["slot"]

    def roots(self) -> list[str]:
        return sorted(node for node in node_kind_index(self.live()[TREE]) if "-" not in node)

    def assert_the_structure_holds(self) -> None:
        tree = self.live()[TREE]
        self.assertEqual(self.roots(), ["1"])
        self.assertTrue(ld.read_log(tree).reserved_pair_present())
        self.assert_the_anchor_denotes_the_tree()
        from micyte.engine.documents import write as documents

        again = self.call(documents.create_document, title="After", kind="text")
        self.assertTrue(again["ok"], again)

    def refused(self, node: str, new_parent: str, said: str) -> None:
        held = self.held()
        answer = self.call(write.move_node, node=node, new_parent=new_parent, descendants="follow")
        self.assertEqual(answer, {"ok": False, "error": said})
        self.assertEqual(self.held(), held)

    def test_the_top_level_of_a_canonical_tree_is_the_top_of_objects(self) -> None:
        answer = self.call(write.move_node, node="1-3-1-1", new_parent="", descendants="follow")
        self.assertTrue(answer["ok"], answer)
        self.assertEqual((answer["new_node"], answer["new_parent"]), ("1-3-4", OBJECTS))
        self.assertEqual(self.nodes()["1-3-4"], "hammers")
        self.assert_the_structure_holds()

    def test_objects_named_by_its_address_is_the_same_place(self) -> None:
        answer = self.call(write.move_node, node="1-3-1-2", new_parent=OBJECTS, descendants="follow")
        self.assertEqual((answer["ok"], answer["new_node"]), (True, "1-3-4"))
        held = self.held()
        # A node already at the top does not move, whichever way the top is named.
        for parent in ("", OBJECTS):
            for descendants in ("follow", "promote"):
                self.assertEqual(
                    self.call(write.move_node, node="1-3-1", new_parent=parent,
                              descendants=descendants),
                    {"ok": True, "node": "1-3-1", "new_node": "1-3-1", "moved": False})
        self.assertEqual(self.held(), held)
        self.assert_the_structure_holds()

    def test_a_document_or_a_glyph_stays_on_its_branch(self) -> None:
        def document(slot: str) -> str:
            return (f"{slot} is a document on the {DOCUMENTS} branch. Detach it from whatever "
                    "denotes it instead — a document is filed there, not organised into the tree.")

        glyph = ("1-1-1-1 is a glyph on the 1-1-1 branch. A glyph is filed there, not "
                 "organised into the tree.")
        for node, said in ((self.slot, document(self.slot)), ("1-1-2-1", document("1-1-2-1")),
                           ("1-1-2-2", document("1-1-2-2")), ("1-1-1-1", glyph)):
            for parent in ("", OBJECTS, "1-3-1", "1", "1-1", "1-1-3", "1-2",
                           "1-1-1" if node != "1-1-1-1" else DOCUMENTS):
                with self.subTest(node=node, parent=parent):
                    self.refused(node, parent, said)
        # ...and one named to the branch it is on stays there.
        for node in (self.slot, "1-1-1-1"):
            self.assertFalse(self.call(write.move_node, node=node, new_parent=ld.parent_of(node),
                                       descendants="follow")["moved"])
        self.assert_the_structure_holds()

    def test_nothing_is_moved_under_a_document_or_a_glyph(self) -> None:
        for parent, what in ((self.slot, "document"), ("1-1-2-1", "document"),
                             ("1-1-2-2", "document"), ("1-1-1-1", "glyph")):
            with self.subTest(parent=parent):
                self.refused("1-3-2", parent, f"{parent} is a {what}, and a {what} takes no "
                                              "children. Move this somewhere in the tree.")

    def test_nothing_is_moved_under_the_base_structure_but_objects(self) -> None:
        for parent in ("1", "1-1", "1-1-3", "1-1-4", "1-1-4-1", "1-1-5", "1-2", "1-2-1"):
            with self.subTest(parent=parent):
                self.refused("1-3-2", parent, (
                    f"{parent} is part of this tree's base structure, and nothing is moved "
                    "under it. Move 1-3-2 to the top level, or under a node of your own."))
        self.refused("1-3-2", DOCUMENTS, (
            "1-1-2 holds this sandbox's documents, and 1-3-2 is not one. Add a document there, "
            "or move this somewhere in the tree."))
        self.refused("1-3-2", "1-1-1", ("1-1-1 holds this sandbox's glyphs, and 1-3-2 is not "
                                        "one. Move this somewhere in the tree."))

    def test_the_structure_itself_is_not_moved(self) -> None:
        for node in ("1", "1-1-1", "1-1-3", "1-1-4", "1-1-5", "1-2", "1-2-1", OBJECTS):
            for parent in ("1-3-1", ""):
                with self.subTest(node=node, parent=parent):
                    self.refused(node, parent, f"{node} is part of this tree's base structure, "
                                               "and the structure is not moved.")
        for node in ("1-1", DOCUMENTS):
            with self.subTest(node=node):
                self.refused(node, "1-3-1", (
                    f"{node} is part of the documents branch. Moving it into the tree would "
                    "file every document under a topic, and the branch is where they are filed."))

    def test_a_move_among_a_persons_own_branches_is_as_it_was(self) -> None:
        answer = self.call(write.move_node, node="1-3-3", new_parent="1-3-2", descendants="follow")
        self.assertEqual((answer["ok"], answer["new_node"]), (True, "1-3-2-1"))
        answer = self.call(write.move_node, node="1-3-1", new_parent="1-3-2", descendants="promote")
        self.assertEqual((answer["ok"], answer["promoted"]), (True, 2))
        self.assertEqual(sorted(self.nodes().values()),
                         ["hammers", "objects", "plants", "saws", "seeds", "tools"])
        self.assert_the_structure_holds()

    def test_the_card_offers_the_top_level_only_to_a_node_that_is_not_there(self) -> None:
        from micyte.tools.lcl_editor import LclEditorViewer

        def offered(node: str) -> list[str]:
            with use_instance(HOME):
                payload = LclEditorViewer().build_panel_payload(
                    engine=self.engine, sandbox_id=SANDBOX, document_id="",
                    datum_address="", extra_query={"lcl_node": node})
            self.assertIn("card", payload, payload.get("error") or sorted(payload))
            return [option["value"] for option in payload["card"]["parents"]]

        self.assertNotIn("", offered("1-3-1"))         # already at the top of objects
        self.assertIn("", offered("1-3-1-1"))          # one level down
        self.assertNotIn(OBJECTS, offered("1-3-1-1"))  # the top is offered as "(top level)"


class Records(_Home):
    def suppliers(self) -> str:
        answer = self.call(write.define_record_type, parent_node=OBJECTS, label="Suppliers",
                           fields="name\nphone")
        self.assertEqual(answer, {"ok": True, "token": "suppliers", "node": "1-3-1", "created": True,
                                  "document": "suppliers", "fields": ["name", "phone"]})
        return answer["node"]

    def records(self) -> list[tuple[str, dict[str, str]]]:
        live = self.live("record_spec", "suppliers")
        with use_instance(HOME):
            spec = specs_for(live, sandbox_id=SANDBOX, msn_id=HOME)["suppliers"]
            return [(node, values) for _address, node, values in record_rows(live["suppliers"], spec)]

    def test_a_record_type_is_declared_in_data(self) -> None:
        self.suppliers()
        self.assertEqual(self.names(), ["anchor", TREE, "record_spec", "seats"],
                         "the declaration is a document of the sandbox")
        self.assertEqual(self.nodes(), {OBJECTS: "objects", "1-3-1": "suppliers"})
        self.assert_the_anchor_denotes_the_tree()

    def test_a_record_is_made_under_it_and_the_tree_gains_its_node(self) -> None:
        container = self.suppliers()
        answer = self.call(write.create_instance, type_node=container,
                           fields={"name": "Acme Seeds", "phone": "555-0100"})
        self.assertEqual(answer, {"ok": True, "node": "1-3-1-1", "label": "acme_seeds",
                                  "view": "suppliers", "adopted": False, "document": "suppliers",
                                  "datum_address": "4-1-1"})
        self.assertEqual(self.records(), [("1-3-1-1", {"name": "Acme Seeds", "phone": "555-0100"})])
        self.assertEqual(self.names(), ["anchor", TREE, "record_spec", "seats", "suppliers"])
        self.assert_the_anchor_denotes_the_tree()
        [row] = [r for r in self.live("suppliers")["suppliers"].rows if r.datum_address == "4-1-1"]
        self.assertIn(TITLE, row.raw[0], "its title is at the address this sandbox's base gives one")

    def test_a_record_is_spelled_as_its_sandbox_is_numbered_whoever_asks(self) -> None:
        """A declared field is kept on the marker the sandbox's numbering gives a title, and
        which numbering that is, is a fact about the sandbox the tree was loaded from. Asked
        of whoever is in scope, or of nobody, this sandbox was read by its NAME, and a record
        was written as an older numbering spells a title: a field the base keeps elsewhere."""
        ways = (("its own instance in scope", HOME, HOME), ("another in scope", HOME, OTHER),
                ("nobody named and nobody in scope", "", ""))
        for index, (way, named_msn, scope) in enumerate(ways, start=1):
            with self.subTest(asked=way):
                def ask(verb, named_msn=named_msn, scope=scope, **named) -> dict:
                    whose = {"msn_id": named_msn} if named_msn else {}
                    if not scope:
                        return verb(self.store, sandbox_id=SANDBOX, **whose, **named)
                    with use_instance(scope):
                        return verb(self.store, sandbox_id=SANDBOX, **whose, **named)

                made = ask(write.define_record_type, parent_node=OBJECTS,
                           label=f"Suppliers {index}", fields="name\nphone")
                self.assertTrue(made["ok"], made)
                kept = made["document"]

                def spelled(kept=kept) -> list[list[str]]:
                    """The markers of each record row: its node's, then one a field."""
                    return [row.raw[0][1::2] for row in self.live(kept)[kept].rows
                            if len(row.raw[0]) > 1]

                record = ask(write.create_instance, type_node=made["node"],
                             fields={"name": "Acme Seeds", "phone": "1"})
                self.assertTrue(record["ok"], record)
                self.assertEqual(spelled(), [[write.RF_INSTANCE, TITLE, TITLE]])
                saved = ask(write.save_instance, node=record["node"],
                            fields={"name": "Acme Seeds", "phone": "2"})
                self.assertEqual((saved["ok"], saved.get("changed")), (True, ["phone"]), saved)
                self.assertEqual(spelled(), [[write.RF_INSTANCE, TITLE, TITLE]])
                gone = ask(write.delete_instance, node=record["node"], confirm="Acme Seeds")
                self.assertTrue(gone["ok"], gone)
                self.assertEqual(spelled(), [])
        self.assert_the_anchor_denotes_the_tree()

    def test_a_rekey_that_would_readdress_a_records_node_is_refused_and_names_its_row(self) -> None:
        """A record's row names the node the record IS, by the record format's own marker.
        A move or a delete closes the later branches up, which re-addresses the nodes under
        them, and a record's row does not follow: its document is not one that follows the
        tree. So the re-key is refused and names the rows, whoever asks.

        Where a sandbox is numbered as a farm is, that marker is also how the numbering spells
        a local citation, and the refusal was always made. Here it is not, and until
        2026-12-09 the re-key was performed: the row went on naming the address its node had
        had, so the record was nobody's, or the record of whichever node moved into it."""
        self.assertEqual((self.define("plants"), self.define("tools")), ("1-3-1", "1-3-2"))
        container = self.call(write.define_record_type, parent_node=OBJECTS, label="Suppliers",
                              fields="name\nphone")["node"]
        self.assertEqual(container, "1-3-3")
        for name in ("Acme Seeds", "Borage Bros"):
            self.call(write.create_instance, type_node=container, fields={"name": name, "phone": "1"})
        self.assertEqual([node for node, _values in self.records()], ["1-3-3-1", "1-3-3-2"])
        held = self.held()
        strands = ("2 row(s) cite nodes this would re-address — suppliers 4-1-1 -> 1-3-3-1; "
                   "suppliers 4-1-2 -> 1-3-3-2. Delete or move those rows first.")
        rekeys = (
            ("a branch before it, moved away", write.move_node,
             {"node": "1-3-1", "new_parent": "1-3-2", "descendants": "follow"}),
            ("a branch before it, deleted", write.delete_node,
             {"node": "1-3-1", "descendants": "delete"}),
            ("a branch before it, deleted and its children kept", write.delete_node,
             {"node": "1-3-1", "descendants": "promote"}),
        )
        for what, verb, named in rekeys:
            with self.subTest(what, asked="its own instance in scope"):
                self.assertEqual(self.call(verb, **named), {"ok": False, "error": strands})
                self.assertEqual(self.held(), held)
            with self.subTest(what, asked="nobody named and nobody in scope"):
                self.assertEqual(verb(self.store, sandbox_id=SANDBOX, **named),
                                 {"ok": False, "error": strands})
                self.assertEqual(self.held(), held)
        # A branch AFTER the records re-addresses none of them, and is moved.
        self.assertEqual(self.define("seeds"), "1-3-4")
        self.assertTrue(self.call(write.move_node, node="1-3-4", new_parent="1-3-2",
                                  descendants="follow")["ok"])
        # The records gone, the branch before them moves, and the type closes up after it.
        for node, title in (("1-3-3-2", "Borage Bros"), ("1-3-3-1", "Acme Seeds")):
            self.assertTrue(self.call(write.delete_instance, node=node, confirm=title)["ok"])
        self.assertTrue(self.call(write.move_node, node="1-3-1", new_parent="1-3-2",
                                  descendants="follow")["ok"])
        self.assertEqual(self.nodes(), {
            OBJECTS: "objects", "1-3-1": "tools", "1-3-1-1": "seeds", "1-3-1-2": "plants",
            "1-3-2": "suppliers"})
        made = self.call(write.create_instance, type_node="1-3-2", fields={"name": "Acme Seeds", "phone": "2"})
        self.assertEqual((made["ok"], made["node"]), (True, "1-3-2-1"), made)
        self.assertEqual(self.records(), [("1-3-2-1", {"name": "Acme Seeds", "phone": "2"})])
        self.assert_the_anchor_denotes_the_tree()

    def test_a_type_that_is_not_a_container_takes_no_record(self) -> None:
        plain = self.define("tools")
        held = self.held()
        self.assertEqual(self.call(write.create_instance, type_node=plain, fields={"name": "x"}), {
            "ok": False, "error": "1-3-1 carries no view marker, so it is not an instance container"})
        self.assertEqual(self.held(), held)

    def test_a_record_is_saved_whole_and_a_field_it_has_not_is_refused(self) -> None:
        container = self.suppliers()
        self.call(write.create_instance, type_node=container, fields={"name": "Acme Seeds", "phone": "1"})
        saved = self.call(write.save_instance, node="1-3-1-1",
                          fields={"name": "Acme Seed Co", "phone": "555-0199"})
        self.assertEqual((saved["ok"], saved["changed"]), (True, ["name", "phone"]))
        self.assertEqual(self.records(), [("1-3-1-1", {"name": "Acme Seed Co", "phone": "555-0199"})])
        held = self.held()
        self.assertEqual(self.call(write.save_instance, node="1-3-1-1",
                                   fields={"name": "Acme", "colour": "red"}),
                         {"ok": False, "error": "suppliers record has no field(s) colour"})
        self.assertEqual(self.held(), held)

    def test_a_record_is_not_made_or_saved_without_the_field_that_names_it(self) -> None:
        """A type a person declares makes its first field the title and marks none required.
        Until 2026-12-09 a record made with the title left out raised ``KeyError``, and one
        made with a title of nothing a node can be called by got a node labelled with
        nothing."""
        container = self.suppliers()
        held = self.held()
        for fields, sentence in (
            ({"phone": "555-0100"}, "suppliers record needs name"),
            ({"name": "", "phone": "555-0100"}, "suppliers record needs name"),
            ({"name": "   "}, "suppliers record needs name"),
            ({}, "suppliers record needs name"),
            ({"name": "!!!"},
             "suppliers name needs a letter or a digit to name the record's node"),
            ({"name": "- -", "phone": "1"},
             "suppliers name needs a letter or a digit to name the record's node"),
            # A character a field does not keep is refused as that, before the node is
            # named (2026-12-19; a title of letters and one such character used to raise).
            ({"name": "— —", "phone": "1"},
             "suppliers record's name holds a character a record field does not keep: it "
             "keeps unaccented letters, digits, spaces and the punctuation of a plain "
             "keyboard, on one line"),
        ):
            with self.subTest(fields=fields):
                self.assertEqual(
                    self.call(write.create_instance, type_node=container, fields=fields),
                    {"ok": False, "error": sentence})
                self.assertEqual(self.held(), held, "what is refused writes nothing")
        self.assertEqual(self.nodes(), {OBJECTS: "objects", "1-3-1": "suppliers"})

        made = self.call(write.create_instance, type_node=container, fields={"name": "Acme"})
        self.assertEqual((made["ok"], made["node"], made["label"]), (True, "1-3-1-1", "acme"),
                         "the title alone is a record")
        held = self.held()
        for fields in ({"phone": "2"}, {"name": "", "phone": "2"}, {"name": " "}):
            with self.subTest(saved=fields):
                self.assertEqual(self.call(write.save_instance, node="1-3-1-1", fields=fields),
                                 {"ok": False, "error": "suppliers record needs name"})
                self.assertEqual(self.held(), held)

    def test_a_type_whose_title_is_no_field_of_it_makes_no_record(self) -> None:
        """A declaration made by hand may name a title its fields do not include. The verb
        says so; it raised ``KeyError`` on the lookup."""
        container = self.suppliers()
        with use_instance(HOME):
            spec = specs_for(self.live("record_spec"), sandbox_id=SANDBOX,
                             msn_id=HOME)["suppliers"]
        self.assertEqual(spec.title_field, "name")
        held = self.held()
        with mock.patch.object(write, "specs_for", return_value={
                "suppliers": dataclasses.replace(spec, title_field="nonesuch")}):
            self.assertEqual(
                self.call(write.create_instance, type_node=container, fields={"name": "Acme"}),
                {"ok": False,
                 "error": "suppliers declares no field that names a record, so none can be made"})
        self.assertEqual(self.held(), held)

    def test_a_delete_asks_for_the_records_own_title_and_the_last_node_goes_with_its_row(self) -> None:
        container = self.suppliers()
        for name in ("Acme Seeds", "Borage Bros"):
            self.call(write.create_instance, type_node=container, fields={"name": name, "phone": "1"})
        held = self.held()
        for confirm in ("", "Acme Seeds"):
            self.assertEqual(self.call(write.delete_instance, node="1-3-1-2", confirm=confirm), {
                "ok": False, "error": "type 'Borage Bros' to confirm deleting this record"})
        self.assertEqual(self.held(), held)
        gone = self.call(write.delete_instance, node="1-3-1-2", confirm="borage bros")
        self.assertEqual((gone["ok"], gone["node_removed"]), (True, True))
        self.assertEqual(self.records(), [("1-3-1-1", {"name": "Acme Seeds", "phone": "1"})])
        self.assertEqual(self.nodes(), {OBJECTS: "objects", "1-3-1": "suppliers", "1-3-1-1": "acme_seeds"})
        self.assert_the_anchor_denotes_the_tree()

    def test_a_record_that_is_not_the_last_leaves_its_node_and_says_so(self) -> None:
        container = self.suppliers()
        for name in ("Acme Seeds", "Borage Bros"):
            self.call(write.create_instance, type_node=container, fields={"name": name, "phone": "1"})
        gone = self.call(write.delete_instance, node="1-3-1-1", confirm="Acme Seeds")
        self.assertEqual((gone["ok"], gone["node_removed"]), (True, False))
        self.assertIn("1-3-1-1 is not the last child of 1-3-1, so the node was kept", gone["note"])
        self.assertEqual(self.records(), [("1-3-1-2", {"name": "Borage Bros", "phone": "1"})])
        self.assertEqual(sorted(self.nodes()), [OBJECTS, "1-3-1", "1-3-1-1", "1-3-1-2"])
        self.assert_the_anchor_denotes_the_tree()
        again = self.call(write.create_instance, type_node=container,
                          fields={"name": "Acme Seeds", "phone": "2"})
        self.assertEqual((again["node"], again["adopted"]), ("1-3-1-1", True),
                         "entered again, the record takes the node it left")

    def test_a_record_takes_no_child_and_only_a_record_is_saved_as_one(self) -> None:
        container = self.suppliers()
        self.call(write.create_instance, type_node=container, fields={"name": "Acme Seeds", "phone": "1"})
        self.assertEqual(self.define("tools"), "1-3-2")
        held = self.held()
        self.assertEqual(
            self.call(write.move_node, node="1-3-2", new_parent="1-3-1-1", descendants="follow"),
            {"ok": False, "error": "1-3-1-1 is marked 'instance'; only a type node can take a child"})
        self.assertEqual(
            self.call(write.save_instance, node="1-3-2", fields={"name": "x", "phone": "1"}),
            {"ok": False, "error": "1-3-2 is marked 'type'; only a record can be saved"})
        self.assertEqual(self.held(), held)

    def test_a_record_type_is_deleted_as_one_and_only_from_the_end(self) -> None:
        container = self.suppliers()
        self.assertEqual(self.define("tools"), "1-3-2")
        held = self.held()
        plain = self.call(write.delete_node, node=container, descendants="delete", confirm="suppliers")
        self.assertFalse(plain["ok"])
        self.assertIn("1-3-1 is a record type (suppliers), and its declaration goes when it does",
                      plain["error"])
        self.assertIn("Delete it as a type", plain["error"])
        interior = self.call(write.delete_type, node=container, confirm="suppliers")
        self.assertFalse(interior["ok"])
        self.assertIn("1-3-1 is not the last child of 1-3 (1 after it: 1-3-2)", interior["error"])
        self.assertEqual(self.held(), held)

    def test_a_type_that_still_holds_a_record_stays_and_an_empty_one_goes(self) -> None:
        container = self.suppliers()
        self.call(write.create_instance, type_node=container, fields={"name": "Acme Seeds", "phone": "1"})
        held = self.held()
        kept = self.call(write.delete_type, node=container, confirm="suppliers")
        self.assertFalse(kept["ok"])
        self.assertIn("1-3-1 still holds 1 node(s)", kept["error"])
        self.assertIn("Delete those first.", kept["error"])
        self.assertEqual(self.held(), held)
        self.call(write.delete_instance, node="1-3-1-1", confirm="Acme Seeds")
        unconfirmed = self.call(write.delete_type, node=container)
        self.assertFalse(unconfirmed["ok"])
        self.assertIn("suppliers", unconfirmed["error"])
        gone = self.call(write.delete_type, node=container, confirm="suppliers")
        self.assertTrue(gone["ok"], gone)
        self.assertEqual(self.nodes(), {OBJECTS: "objects"})
        self.assert_the_anchor_denotes_the_tree()


class ADeleteAmongTenSlots(_Home):
    """Ten slots with a writing on each, two of them saying the same thing. Deleting an
    early one closes the rest up, each writing renamed to the address one before it.

    The renames are listed by the text of the names (``1-1-2-10`` before ``1-1-2-9``), so the
    first one listed lands on a name whose writing has yet to move. Until 2026-12-09 it was
    written in that order: the writing it landed on was filed again at the end of the order,
    and where the two said the same thing one of them was gone, with nothing reported."""

    def setUp(self) -> None:
        super().setUp()
        self.slots = [self.slot(f"note {n}") for n in range(1, 11)]
        self.assertEqual(self.slots, [f"1-1-2-{n}" for n in range(3, 13)])
        self.said = {slot: ("the same" if slot in ("1-1-2-9", "1-1-2-10") else f"said at {slot}")
                     for slot in self.slots}
        self.store.replace_documents_efficient(tenant_id=TENANT, replacements=[
            (None, document) for document in (
                *_note_library(), *(_writing(slot, text) for slot, text in self.said.items()))])
        provision.claim_numbering(self.store)

    def writings(self) -> list[tuple[str, str]]:
        """``(name, what it says)`` for each writing, in the order the index holds them."""
        index = self.store.read_document_index(AuthoritativeDatumDocumentRequest(tenant_id=TENANT))
        out = []
        for entry in index.documents:
            document = self.store.read_authoritative_document(
                tenant_id=TENANT, document_id=entry.document_id)
            if document.tool_id == SANDBOX and ld.is_node_address(document.canonical_name):
                out.append((document.canonical_name,
                            decode_label(document.rows[0].raw[0][2])))
        return out

    def test_the_fixture_is_ten_writings_two_alike_listed_so_that_one_lands_first(self) -> None:
        self.assertEqual(self.writings(), list(self.said.items()))
        self.assertEqual(sorted(self.slots[1:])[0], "1-1-2-10",
                         "the first rename listed lands on 1-1-2-9, which is still held")

    def test_every_writing_after_the_deleted_one_closes_up_and_none_is_gone(self) -> None:
        answer = self.call(write.delete_node, node=self.slots[0], descendants="delete",
                           confirm="note 1")
        self.assertTrue(answer["ok"], answer)
        self.assertEqual(answer["writings"]["failures"], [])
        self.assertEqual(answer["writings"]["deleted"], [self.slots[0]])
        self.assertEqual(len(answer["writings"]["renamed"]), 9)
        was = list(self.said.items())[1:]
        self.assertEqual(self.writings(),
                         [(self.slots[i], text) for i, (_slot, text) in enumerate(was)],
                         "each is one address up, in the place it had, saying what it said")
        slots = ld.read_log(self.live()[TREE]).slots()
        self.assertEqual(sorted(set(slots) - {"1-1-2-1", "1-1-2-2"}, key=_by_ordinal),
                         self.slots[:9], "and every slot left has its writing")
        self.assert_the_anchor_denotes_the_tree()

    def test_and_so_it_is_at_each_slot_a_delete_can_start_from(self) -> None:
        for index in (1, 5, 6, 7, 8):
            with self.subTest(deleted=self.slots[index]):
                self.setUp()
                answer = self.call(write.delete_node, node=self.slots[index],
                                   descendants="delete", confirm=f"note {index + 1}")
                self.assertTrue(answer["ok"], answer)
                self.assertEqual(answer["writings"]["failures"], [])
                kept = [text for slot, text in self.said.items() if slot != self.slots[index]]
                self.assertEqual(self.writings(), list(zip(self.slots[:9], kept, strict=True)))
                self.doCleanups()


class WhatIsFiledOnASlotFollowsIt(_Home):
    """Two document slots, a writing filed on each, and the archetype a writing's rows are."""

    def setUp(self) -> None:
        super().setUp()
        self.workshop()
        self.first = self.slot("First notes")
        self.second = self.slot("Second notes")
        self.assertEqual((self.first, self.second), ("1-1-2-3", "1-1-2-4"))
        self.store.replace_documents_efficient(tenant_id=TENANT, replacements=[
            (None, document) for document in (
                *_note_library(), _writing(self.first, "about the hammers", "and more"),
                _writing(self.second, "1-3-1-1"))])
        provision.claim_numbering(self.store)

    def texts(self) -> dict[str, str]:
        with use_instance(HOME):
            archetype = arc.registry_for(self.store.read_documents_by_sandbox(
                tenant_id=TENANT, sandbox=arc.ARCHETYPE_SANDBOX)).get(note_books.NOTE_ARCHETYPE)
            return {d.canonical_name: note_books.note_text(d, sandbox=SANDBOX, archetype=archetype)
                    for d in self.store.read_documents_by_sandbox(tenant_id=TENANT, sandbox=SANDBOX)
                    if ld.is_node_address(d.canonical_name)}

    def test_the_fixture_reads_as_two_writings(self) -> None:
        self.assertEqual(self.texts(), {self.first: "about the hammers\nand more", self.second: "1-3-1-1"})

    def test_a_slot_that_holds_a_writing_is_not_deleted_until_its_title_is_typed(self) -> None:
        held = self.held()
        answer = self.call(write.delete_node, node=self.first, descendants="delete")
        self.assertEqual(answer, {"ok": False, "error": (
            "type 'First notes' to confirm: this removes 1 node(s) and 1 writing(s) (1-1-2-3). "
            "It cannot be undone.")})
        self.assertEqual(self.held(), held)

    def test_the_deleted_slots_writing_is_destroyed_and_named_and_the_next_is_renamed(self) -> None:
        answer = self.call(write.delete_node, node=self.first, descendants="delete",
                           confirm="First notes")
        self.assertTrue(answer["ok"], answer)
        self.assertEqual(answer["destroyed_writings"], [self.first])
        self.assertEqual(answer["writings"]["deleted"], [self.first])
        self.assertEqual(answer["writings"]["renamed"], [{"from": self.second, "to": self.first}])
        self.assertEqual(answer["writings"]["failures"], [])
        self.assertEqual(self.texts(), {self.first: "1-3-1-1"},
                         "the second slot closed up into the first's address, and its writing with it")
        slots = ld.read_log(self.live()[TREE]).slots()
        self.assertEqual({node: entry.label for node, entry in slots.items()}, {
            "1-1-2-1": "anchor", "1-1-2-2": "local_domain", "1-1-2-3": "Second notes"})
        self.assert_the_anchor_denotes_the_tree()

    def test_a_writing_that_is_a_nodes_address_follows_the_node(self) -> None:
        answer = self.call(write.insert_node, node="1-3-1-1", label="striking")
        self.assertTrue(answer["ok"], answer)
        self.assertEqual(answer["writings"]["rereferenced"], [f"{self.second}: 1-3-1-1 -> 1-3-1-1-1"])
        self.assertEqual(answer["writings"]["failures"], [])
        self.assertEqual(self.texts(), {self.first: "about the hammers\nand more",
                                        self.second: "1-3-1-1-1"},
                         "the reference moved with hammers; the prose was left as written")
        self.assertEqual(self.nodes("1-3-1"), {"1-3-1": "tools", "1-3-1-1": "striking",
                                               "1-3-1-1-1": "hammers", "1-3-1-2": "saws"})

    def test_it_follows_whoever_is_in_scope(self) -> None:
        """The verb is told whose sandbox it is and reads its writings as that instance does.
        Read as anyone else reads them, no writing here is an address and none would follow."""
        alone = write.insert_node(self.store, sandbox_id=SANDBOX, msn_id=HOME, node="1-3-1-1",
                                  label="striking")
        self.assertTrue(alone["ok"], alone)
        self.assertEqual(alone["writings"]["rereferenced"], [f"{self.second}: 1-3-1-1 -> 1-3-1-1-1"])
        with use_instance(OTHER):
            beside = write.insert_node(self.store, sandbox_id=SANDBOX, msn_id=HOME, node="1-3-1-1-1",
                                       label="heavy")
        self.assertTrue(beside["ok"], beside)
        self.assertEqual(beside["writings"]["rereferenced"],
                         [f"{self.second}: 1-3-1-1-1 -> 1-3-1-1-1-1"])
        self.assertEqual([alone["writings"]["failures"], beside["writings"]["failures"]], [[], []])
        self.assertEqual(self.texts(), {self.first: "about the hammers\nand more",
                                        self.second: "1-3-1-1-1-1"})
        self.assertEqual(self.nodes("1-3-1"), {
            "1-3-1": "tools", "1-3-1-1": "striking", "1-3-1-1-1": "heavy", "1-3-1-1-1-1": "hammers",
            "1-3-1-2": "saws"})

    def test_the_caller_naming_no_instance_it_is_still_the_sandboxs_own_that_follows(self) -> None:
        """The re-key itself, as a caller holding the loaded tree calls it: no msn, nobody in
        scope. Whose writings follow is read off the tree."""
        live = self.live()
        answer = write._restructure(
            self.store, live, sandbox_id=SANDBOX, msn_id="",
            mapping={"1-3-1-1": "1-3-1-2", "1-3-1-2": "1-3-1-1"}, dropped=set(),
            node_set=set(node_kind_index(live[TREE])))
        self.assertEqual(answer["rereferenced"], [f"{self.second}: 1-3-1-1 -> 1-3-1-2"])
        self.assertEqual(answer["failures"], [])
        self.assertEqual(self.texts()[self.second], "1-3-1-2")
        self.assertEqual(self.nodes("1-3-1"), {"1-3-1": "tools", "1-3-1-1": "saws", "1-3-1-2": "hammers"})
        self.assert_the_anchor_denotes_the_tree()

    def test_a_reference_that_could_not_be_rewritten_is_said_and_not_counted(self) -> None:
        """A document on a slot whose first row reads as an address and whose second is not a
        writing's row: the writer refuses to replace it, and the re-key says so."""
        third = self.slot("Third notes")
        other_field = "rf." + fr.FIELD_ADDRESS[fr.MSL]["name"]
        mixed = provision.sandbox_document(
            HOME, SANDBOX, third,
            (_row("4-1-1", TITLE, encode_label_bits("1-3-1-2")),
             _row("4-1-2", other_field, encode_label_bits("not a line"))), role="fixture")
        self.store.replace_documents_efficient(tenant_id=TENANT, replacements=[(None, mixed)])
        self.assertEqual(self.texts()[third], "1-3-1-2", "it reads as the address of saws")

        def rows() -> list:
            [document] = [d for d in self.store.read_documents_by_sandbox(tenant_id=TENANT, sandbox=SANDBOX)
                          if d.canonical_name == third]
            return [row.raw for row in document.rows]

        before = rows()
        answer = self.call(write.insert_node, node="1-3-1-2", label="cutting")
        self.assertTrue(answer["ok"], answer)
        self.assertEqual(answer["writings"]["rereferenced"], [])
        [said] = answer["writings"]["failures"]
        self.assertTrue(said.startswith(f"{third} still says 1-3-1-2, which is 1-3-1-2-1 now: "), said)
        self.assertIn(f"holds rows that are not {note_books.NOTE_ARCHETYPE}", said)
        self.assertEqual(rows(), before, "and it was left as it was written")

    def test_a_re_key_that_moves_no_address_a_writing_says_rewrites_none(self) -> None:
        before = self.texts()
        answer = self.call(write.insert_node, node="1-3-2", label="living")
        self.assertTrue(answer["ok"], answer)
        self.assertEqual(answer["writings"]["rereferenced"], [])
        self.assertEqual(self.texts(), before)


if __name__ == "__main__":
    unittest.main()
