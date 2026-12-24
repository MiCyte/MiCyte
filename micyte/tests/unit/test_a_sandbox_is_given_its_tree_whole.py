"""A sandbox is given its local domain whole: its glyphs, its tree, and an anchor that denotes it.

``micyte.engine.local_domain.provision``. A local domain is the tree a person organizes a
sandbox's documents in. Giving a sandbox one is three writes that must agree: a drawing for
each glyph the library holds, the tree itself, and the sandbox's anchor recompiled to denote
exactly the nodes the tree has.

    prepare_local_domain     resolves the three and writes none
    provision_local_domain   prepares, then writes them in that order

Held here, over a store this package makes and with no host:

* preparing writes nothing, and what it hands back is in the order the writes must land;
* the anchor it hands back denotes the tree's nodes, keeps every row it had, and is not the
  anchor it was handed;
* anything that cannot be resolved is refused before the first write;
* a store with no glyph library still gives a sandbox its whole tree, and says which
  drawings it had none of;
* a store with one gives the sandbox a copy of each drawing, filed under the tree node that
  wears it and saying where it came from;
* whose library that is, is the caller's to name: named, only that instance is asked;
* the library is never dressed from itself.
"""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from micyte.core import instance_baseline as baseline
from micyte.core import msl
from micyte.core.datum_documents import AuthoritativeDatumDocumentRow
from micyte.core.datum_ops import field_registry as fr
from micyte.core.datum_ops import local_domain as ld
from micyte.core.datum_ops.labels import encode_label_bits
from micyte.core.datum_ops.samras_deps import build_magnitude_bitstream, discover_samras_structures
from micyte.core.datum_semantics.engine import IDENTITY_POLICY_TOKEN
from micyte.core.document_naming import parse_canonical_document_id
from micyte.core.mss import content_addressed
from micyte.domains import system_tree
from micyte.engine import Engine, provision
from micyte.engine.local_domain import provision as local_domain

BASE = msl.load_base()
TENANT = system_tree.TENANT
HOME = provision.UNREGISTERED_MSN
#: A second instance. A fixture: no party holds it, and the store holds nothing of it.
OTHER = "3-2-3-17-99-1-1-1-1-1"
TREE = baseline.LCL_DOCUMENT
LIBRARY = local_domain.GLYPH_SANDBOX
DRAWN = ("circle", "document")
NO_LIBRARY = ("glyphs not in the library, seeded as empty slots: circle, disc, dot, ring, "
              "square, document, folder, anchor mark, log, link, code brackets")
NO_SOURCES = "no authority documents found; the sources branch is seeded empty"


def _structure(anchor, name: str = "lcl") -> str:
    return {s.name: s.bitstream for s in discover_samras_structures(anchor)}[name]


def _tree_document(sandbox: str):
    """How this test's caller builds a tree document from the seeded rows, as ``init`` does."""
    requirement = next(r for r in baseline.BASELINE_DOCUMENTS if r.name == TREE)

    def build(rows):
        return provision.sandbox_document(
            HOME, sandbox, baseline.provision_name(requirement), tuple(rows),
            role="local_domain", metadata={"archetype": requirement.archetype})
    return build


class _Home(unittest.TestCase):
    """A store made by ``init``. ``bare`` adds a sandbox that holds its anchor and no tree,
    which is how a host's sandbox stands before it is given one."""

    def setUp(self) -> None:
        env = mock.patch.dict(os.environ, {IDENTITY_POLICY_TOKEN: "mss_binary_v4"})
        env.start()
        self.addCleanup(env.stop)
        self.enterContext(fr.instance_namespaces_isolated())
        tmp = tempfile.TemporaryDirectory(prefix="micyte_tree_")
        self.addCleanup(tmp.cleanup)
        made = provision.init_store(Path(tmp.name) / "home.sqlite3", title="Home",
                                    draft_base=True, now=1000)
        self.store = Engine.open(made.path).store

    def bare(self, sandbox: str):
        anchor = provision.anchor_document(HOME, sandbox, BASE)
        self.store.replace_documents_efficient(tenant_id=TENANT, replacements=[(None, anchor)])
        # What a door that opens the store does: a sandbox made from the base is claimed.
        provision.claim_numbering(self.store)
        self.assertEqual(fr.claimed_namespace(HOME, sandbox), fr.MSL)
        return anchor

    def held(self) -> dict[str, list]:
        """Every document the store holds, by id, with its rows: for a before and after."""
        return {str(d.document_id): [row.raw for row in d.rows]
                for sandbox in self.store.sandbox_names(tenant_id=TENANT)
                for d in self.store.read_documents_by_sandbox(tenant_id=TENANT, sandbox=sandbox)}

    def names(self, sandbox: str) -> list[str]:
        return sorted(d.canonical_name for d in self.store.read_documents_by_sandbox(
            tenant_id=TENANT, sandbox=sandbox))

    def prepare(self, sandbox: str, anchor, **more):
        return local_domain.prepare_local_domain(
            self.store, msn=HOME, sandbox=sandbox, namespace=fr.MSL, anchor=anchor,
            build_document=_tree_document(sandbox), **more)

    def provide(self, sandbox: str, anchor, **more) -> dict:
        return local_domain.provision_local_domain(
            self.store, msn=HOME, sandbox=sandbox, namespace=fr.MSL, anchor=anchor,
            build_document=_tree_document(sandbox), **more)

    def library(self) -> dict[str, str]:
        """Make this store's glyph library, holding a drawing for each of ``DRAWN``.
        Returns ``{title: the slot it is filed under}``."""
        self.provide(LIBRARY, self.bare(LIBRARY))
        tree = self.store.read_authoritative_document(
            tenant_id=TENANT, document_id=self.store.document_id_for(
                tenant_id=TENANT, sandbox=LIBRARY, name=TREE))
        log = ld.read_log(tree)
        slots = {title: log.glyph_slot(title) for title in DRAWN}
        for title, slot in slots.items():
            drawing = provision.sandbox_document(HOME, LIBRARY, slot, (AuthoritativeDatumDocumentRow(
                datum_address="4-1-1",
                raw=[["4-1-1", BASE.marker("title"), encode_label_bits(f"a {title}")]]),),
                role="glyph")
            self.store.replace_documents_efficient(tenant_id=TENANT, replacements=[(None, drawing)])
        return slots


class Preparing(_Home):
    def test_it_resolves_the_three_writes_and_writes_none_of_them(self) -> None:
        anchor = self.bare("garden")
        before = self.held()
        prepared = self.prepare("garden", anchor)
        self.assertEqual(self.held(), before)
        self.assertEqual(self.names("garden"), ["anchor"])
        self.assertEqual([d.canonical_name for d in prepared.documents()], [TREE, "anchor"],
                         "the tree, then the anchor that denotes it")
        self.assertIs(prepared.documents()[0], prepared.log_document)
        self.assertIs(prepared.documents()[-1], prepared.anchor)
        self.assertEqual(prepared.replaces, anchor.document_id,
                         "the anchor write replaces the id the anchor was handed in under")

    def test_the_anchor_it_hands_back_denotes_the_tree_and_is_still_the_bases(self) -> None:
        anchor = self.bare("garden")
        prepared = self.prepare("garden", anchor)
        nodes = baseline.seeded_node_set(prepared.log_document.rows)
        self.assertGreater(len(nodes), 20)
        self.assertEqual(_structure(prepared.anchor), build_magnitude_bitstream(nodes))
        self.assertEqual(_structure(anchor), build_magnitude_bitstream(set()),
                         "the anchor it was handed is not changed under the caller")
        self.assertNotEqual(prepared.anchor.document_id, anchor.document_id)
        self.assertEqual(content_addressed(prepared.anchor).document_id, prepared.anchor.document_id)
        self.assertEqual(prepared.grounded, (), "the base already carries what a tree needs")
        self.assertEqual(len(prepared.anchor.rows), len(anchor.rows))
        self.assertTrue(msl.made_from(BASE, prepared.anchor),
                        "recompiled, it still says what it was made from and holds its rows")
        # Every other structure the anchor carries is as it was.
        for name in ("msn",):
            self.assertEqual(_structure(prepared.anchor, name), _structure(anchor, name), name)

    def test_the_tree_is_the_callers_document_holding_the_seed(self) -> None:
        prepared = self.prepare("garden", self.bare("garden"))
        tree = prepared.log_document
        parsed = parse_canonical_document_id(tree.document_id)
        self.assertEqual((parsed.msn_id, parsed.sandbox, parsed.name), (HOME, "garden", TREE))
        self.assertEqual(tuple(tree.rows), tuple(prepared.bundle.rows))
        self.assertEqual(tree.document_metadata["archetype"], "local_domain_log")
        log = ld.read_log(tree)
        self.assertTrue(log.canonical)
        own = next(row for row in tree.rows
                   if row.raw[0][2] == f"1-1-{ld.SANDBOX_IDENTITY_ORDINAL}")
        self.assertEqual(own.raw[1], ["Garden"], "the sandbox's own node is titled after it")
        cited = {cell for row in tree.rows for cell in row.raw[0]
                 if isinstance(cell, str) and cell.startswith(msl.MARKER_PREFIX)}
        self.assertEqual(cited, {BASE.marker("lcl_id"), BASE.marker("title")})

    def test_with_no_library_every_slot_is_seeded_and_it_says_what_it_had_no_drawing_of(self) -> None:
        prepared = self.prepare("garden", self.bare("garden"))
        self.assertEqual(prepared.glyph_documents, {})
        self.assertEqual(prepared.bundle.notes, (NO_LIBRARY, NO_SOURCES))
        log = ld.read_log(prepared.log_document)
        self.assertEqual([entry.label for entry in log.icons().values()], list(ld.CANONICAL_GLYPHS),
                         "the slot numbering is the same whether or not a drawing is here")
        self.assertEqual({kind: len(found) for kind, found in prepared.bundle.classes.items()},
                         {"archetypes": 0, "datum_types": 6, "events": 0})

    def test_the_seed_describes_the_anchor_that_will_be_stored(self) -> None:
        """The grounding comes first. What the anchor had to be given is in the anchor the
        classes are read off, so a tree is seeded from the anchor that will be stored and
        not from the one that was; and an anchor that cannot be grounded is refused before
        the seed is asked for anything."""
        anchor = self.bare("garden")
        given = AuthoritativeDatumDocumentRow(
            datum_address="2-1-15", raw=[["2-1-15", "1-1-2", "8"], ["probe-baciloid"]])
        said = ("2-1-15 probe-baciloid",)
        self.assertNotIn("probe-baciloid", self.prepare("garden", anchor).bundle.classes["datum_types"])
        with mock.patch.object(local_domain, "grounded_anchor_rows",
                               return_value=([*anchor.rows, given], said)):
            prepared = self.prepare("garden", anchor)
        self.assertEqual(prepared.grounded, said)
        self.assertIn("probe-baciloid", prepared.bundle.classes["datum_types"])
        self.assertIn("2-1-15", {str(row.datum_address) for row in prepared.anchor.rows})

        with mock.patch.object(local_domain, "grounded_anchor_rows",
                               side_effect=ValueError("no chain")), \
                mock.patch.object(local_domain, "seed_bundle",
                                  side_effect=LookupError("no seed")) as seed, \
                self.assertRaises(ValueError):
            self.prepare("garden", anchor)
        seed.assert_not_called()

    def test_what_cannot_be_resolved_is_refused_before_anything_is_written(self) -> None:
        anchor = self.bare("garden")
        before = self.held()

        def no_document(rows):
            raise RuntimeError("the caller cannot build it")

        for breaks, how in (
                ("grounding", lambda: mock.patch.object(
                    local_domain, "grounded_anchor_rows", side_effect=ValueError("no chain"))),
                ("the recompile", lambda: mock.patch.object(
                    local_domain, "recompiled_anchor", side_effect=ValueError("no structure")))):
            with self.subTest(breaks=breaks), how(), self.assertRaises(ValueError):
                self.provide("garden", anchor)
            self.assertEqual(self.held(), before, breaks)
        with self.assertRaises(RuntimeError):
            local_domain.provision_local_domain(
                self.store, msn=HOME, sandbox="garden", namespace=fr.MSL, anchor=anchor,
                build_document=no_document)
        with self.assertRaises(ValueError):
            local_domain.provision_local_domain(
                self.store, msn=HOME, sandbox="garden", namespace="no_such_numbering",
                anchor=anchor, build_document=_tree_document("garden"))
        self.assertEqual(self.held(), before)


class Providing(_Home):
    def test_the_tree_lands_and_then_the_anchor_that_denotes_it(self) -> None:
        anchor = self.bare("garden")
        calls = mock.Mock()
        adapter = type(self.store)
        with mock.patch.object(adapter, "create_document_rows", autospec=True,
                               side_effect=adapter.create_document_rows) as create, \
                mock.patch.object(adapter, "replace_documents_efficient", autospec=True,
                                  side_effect=adapter.replace_documents_efficient) as replace:
            calls.attach_mock(create, "create")
            calls.attach_mock(replace, "replace")
            said = self.provide("garden", anchor)
        made = []
        for door, _args, kwargs in calls.mock_calls:
            document = kwargs["document"] if door == "create" else kwargs["replacements"][0][1]
            made.append((door, document.canonical_name))
        self.assertEqual(made, [("create", TREE), ("replace", "anchor")])
        (prior, stored), *the_instances = replace.call_args.kwargs["replacements"]
        self.assertEqual(prior, anchor.document_id, "the anchor is replaced where it stood")
        # This store's instance keeps its own tree, so the sandbox is numbered there in the
        # same write: the instance's tree and the anchor that denotes it, and nothing more
        # (``test_an_instance_keeps_its_own_tree.py``).
        self.assertEqual(
            [parse_canonical_document_id(str(document.document_id)).sandbox + "/"
             + document.canonical_name for _prior, document in the_instances],
            [f"{system_tree.CORE_SANDBOX}/{TREE}", f"{system_tree.CORE_SANDBOX}/anchor"])
        self.assertEqual(said, {
            "ok": True, "written": [TREE], "glyphs": 0, "sources": 0,
            "classes": {"archetypes": 0, "datum_types": 6, "events": 0},
            "notes": [NO_LIBRARY, NO_SOURCES], "anchor": "anchor", "grounded": []})
        self.assertEqual(self.names("garden"), ["anchor", TREE])
        held = self.store.read_authoritative_document(
            tenant_id=TENANT, document_id=self.store.anchor_document_id(tenant_id=TENANT, sandbox="garden"))
        tree = self.store.read_authoritative_document(
            tenant_id=TENANT, document_id=self.store.document_id_for(
                tenant_id=TENANT, sandbox="garden", name=TREE))
        self.assertEqual(held.document_id, stored.document_id)
        self.assertEqual(_structure(held), build_magnitude_bitstream(baseline.seeded_node_set(tree.rows)))
        self.assertTrue(msl.made_from(BASE, held))

    def test_it_is_what_init_and_enrol_give_a_sandbox(self) -> None:
        """One provisioner: a sandbox dressed here and a sandbox born by ``enrol`` hold the
        same tree, and anchors that denote the same nodes."""
        self.provide("garden", self.bare("garden"))
        provision.enrol(self.store, sandbox="orchard", title="Orchard", manager=True, now=2000)

        def shape(sandbox: str):
            tree = self.store.read_authoritative_document(
                tenant_id=TENANT, document_id=self.store.document_id_for(
                    tenant_id=TENANT, sandbox=sandbox, name=TREE))
            anchor = self.store.read_authoritative_document(
                tenant_id=TENANT,
                document_id=self.store.anchor_document_id(tenant_id=TENANT, sandbox=sandbox))
            own = f"1-1-{ld.SANDBOX_IDENTITY_ORDINAL}"
            return ([row.raw for row in tree.rows if row.raw[0][2] != own],
                    dict(tree.document_metadata), _structure(anchor))

        self.assertEqual(shape("garden"), shape("orchard"))
        # The instance's own sandbox is given the same tree, and then one branch more: the
        # sandboxes, and a node beneath it for each thing the instance has given an address.
        system = self.store.read_authoritative_document(
            tenant_id=TENANT, document_id=self.store.document_id_for(
                tenant_id=TENANT, sandbox="system", name=TREE))
        log = ld.read_log(system)
        own = f"1-1-{ld.SANDBOX_IDENTITY_ORDINAL}"
        rows, metadata, _denoted = shape("garden")
        self.assertEqual([row.raw for row in system.rows
                          if row.raw[0][2] != own and not log.is_minted(str(row.raw[0][2]))], rows)
        self.assertEqual(dict(system.document_metadata), metadata)
        self.assertEqual(sorted(str(row.raw[0][2]) for row in system.rows
                                if log.is_minted(str(row.raw[0][2])))[:4],
                         ["1-4", "1-4-1", "1-4-2", "1-4-2-1"])
        self.assertEqual(ld.read_log(self.store.read_authoritative_document(
            tenant_id=TENANT, document_id=self.store.document_id_for(
                tenant_id=TENANT, sandbox="orchard", name=TREE))).sandbox_root, "")


class WithALibrary(_Home):
    def setUp(self) -> None:
        super().setUp()
        self.slots = self.library()

    def test_the_library_holds_what_was_drawn_and_is_read_by_title(self) -> None:
        held = local_domain.library_glyphs(self.store)
        self.assertEqual({title: d.canonical_name for title, d in held.items()}, self.slots)
        self.assertEqual(sorted(self.slots), sorted(DRAWN))

    def test_a_new_tree_is_given_a_copy_of_each_drawing_the_library_holds(self) -> None:
        anchor = self.bare("garden")
        library = local_domain.library_glyphs(self.store)
        prepared = self.prepare("garden", anchor)
        log = ld.read_log(prepared.log_document)
        self.assertEqual(sorted(prepared.glyph_documents),
                         sorted(log.glyph_slot(title) for title in DRAWN))
        for title in DRAWN:
            slot = log.glyph_slot(title)
            copy, drawing = prepared.glyph_documents[slot], library[title]
            parsed = parse_canonical_document_id(copy.document_id)
            with self.subTest(title=title):
                self.assertEqual((parsed.msn_id, parsed.sandbox, parsed.name), (HOME, "garden", slot),
                                 "filed in the new sandbox, under the tree node that wears it")
                self.assertEqual([row.raw for row in copy.rows], [row.raw for row in drawing.rows])
                self.assertEqual(copy.document_metadata["imported_from"],
                                 f"{LIBRARY}/{drawing.canonical_name}")
                self.assertNotEqual(copy.document_id, drawing.document_id)
        self.assertEqual([d.canonical_name for d in prepared.documents()],
                         [*prepared.glyph_documents, TREE, "anchor"],
                         "the drawings first, then the tree, then the anchor")
        self.assertEqual(prepared.bundle.notes, (
            "glyphs not in the library, seeded as empty slots: disc, dot, ring, square, folder, "
            "anchor mark, log, link, code brackets", NO_SOURCES))

    def test_provided_the_drawings_land_before_the_tree(self) -> None:
        anchor = self.bare("garden")
        adapter = type(self.store)
        with mock.patch.object(adapter, "create_document_rows", autospec=True,
                               side_effect=adapter.create_document_rows) as create:
            said = self.provide("garden", anchor)
        created = [call.kwargs["document"].canonical_name for call in create.call_args_list]
        self.assertEqual(created[-1], TREE)
        self.assertEqual(sorted(created[:-1]), sorted(self.slots.values()))
        self.assertEqual((said["written"], said["glyphs"]), (created, 2))
        self.assertEqual(self.names("garden"), sorted([*self.slots.values(), "anchor", TREE]))

    def test_an_owner_named_is_the_only_instance_asked(self) -> None:
        self.assertEqual(sorted(local_domain.library_glyphs(self.store, glyph_owner=HOME)),
                         sorted(DRAWN))
        self.assertEqual(local_domain.library_glyphs(self.store, glyph_owner=OTHER), {},
                         "an instance that holds no library has none, whatever the store holds")
        prepared = self.prepare("garden", self.bare("garden"), glyph_owner=OTHER)
        self.assertEqual(prepared.glyph_documents, {})
        self.assertEqual(prepared.bundle.notes[0], NO_LIBRARY)

    def test_the_library_is_not_dressed_from_itself(self) -> None:
        held = self.store.read_authoritative_document(
            tenant_id=TENANT, document_id=self.store.anchor_document_id(tenant_id=TENANT, sandbox=LIBRARY))
        for owner in ("", HOME):
            bundle = local_domain.seed_bundle(self.store, msn=HOME, sandbox=LIBRARY, namespace=fr.MSL,
                                              anchor=held, glyph_owner=owner)
            with self.subTest(owner=owner):
                self.assertEqual(bundle.glyph_documents, {})
                self.assertEqual(bundle.notes[0],
                                 "this IS the glyph library; its slots are filled by its own seed")
        # A sandbox of that name under ANOTHER instance than the owner is not the library.
        elsewhere = local_domain.seed_bundle(self.store, msn=OTHER, sandbox=LIBRARY, namespace=fr.MSL,
                                             anchor=held, glyph_owner=HOME)
        self.assertEqual(len(elsewhere.glyph_documents), len(DRAWN))

    def test_seated_in_a_store_that_holds_one_a_sandbox_is_born_with_its_drawings(self) -> None:
        seat = provision.enrol(self.store, sandbox="orchard", title="Orchard", manager=True, now=2000)
        module = provision.enrol(self.store, sandbox="orchard", title="Soil probe", now=2000)
        tree = system_tree.load(self.store, BASE).tree
        circle, document = (self.slots[title] for title in DRAWN)
        # What a sandbox is born with (its anchor, its tree, its drawings) is listed by its
        # own tree. The instance's tree gives an address to what a party is seated at.
        self.assertEqual([(n.path[-1], n.name, n.title) for n in tree.children(seat.node)],
                         [(1, "soil_probe", "Soil probe")])
        self.assertEqual(module.node, (*seat.node, 1))
        self.assertEqual(self.names("orchard"), sorted([circle, document, "anchor", TREE, "soil_probe"]))


if __name__ == "__main__":
    unittest.main()
