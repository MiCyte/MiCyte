"""A channel is what its sandbox DECLARES, and the register reads the declaration.

Before this, a channel existed only as a Python class registered at import, so a sandbox
built to support a public channel was not one until somebody wrote code for it. A sandbox now
declares its channel in one document, ``channel_profile``, written in the sandbox's own field
numbering; :func:`micyte.channels.declared.register_declared` reads every declaration in a
store into the one register every channel surface reads.

What these hold:

* the rows a spec writes read back as the same spec, in whichever numbering the sandbox has;
* what the format cannot hold is refused before a row is written: an unknown tab kind, a
  subject on a kind that takes none or none on a kind that needs one, a classes tab with no
  members tab to filter, a label longer than a title cell, two tabs of one id;
* registering is re-runnable: a declaration is registered, a changed one replaced, a removed
  one taken out; a sandbox a channel CLASS serves is left to the class, an id a class holds is
  refused, and a sandbox whose numbering nothing claims is reported, not guessed.

Synthetic instances only: county 9 is a fixture.
"""

from __future__ import annotations

import contextlib
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from micyte.adapters.sql import open_mos_store
from micyte.agro.doc_lib import _make_new_doc, _row
from micyte.channels import CHANNEL_REGISTRY
from micyte.channels import get as get_channel
from micyte.channels.declared import (
    CHANNEL_PROFILE,
    CLASSES,
    MEMBERS,
    PLACES,
    SOON,
    ChannelSpec,
    DeclaredChannel,
    TabSpec,
    channel_profile_rows,
    declared_sandboxes,
    read_channel_profile,
    register_declared,
)
from micyte.core.datum_ops import field_registry as fr

TENANT = "fnd"
MSN = "3-2-3-9-1"
SANDBOX = "test_channel"


#: What this file's tests claim in the process's field registry, undone when it is done.
_CLAIMS = contextlib.ExitStack()


def setUpModule() -> None:
    """What a test tells the field registry is told to the process: a store made here says
    which numbering each of its sandboxes speaks. It is kept to this file's tests."""
    from micyte.core.datum_ops import field_registry

    _CLAIMS.enter_context(field_registry.instance_namespaces_isolated())


def tearDownModule() -> None:
    _CLAIMS.close()


def spec(**over) -> ChannelSpec:
    fields = dict(channel_id="trades", label="Trades", access="open",
                  channel_type="community_network", summary="Trades near you.",
                  tabs=(TabSpec("map", PLACES, "Map"), TabSpec("jobs", CLASSES, "Jobs", "1-2-9"),
                        TabSpec("profiles", MEMBERS, "Profiles", "1-3-1"),
                        TabSpec("contracting", SOON, "Contracting")))
    fields.update(over)
    return ChannelSpec(**fields)


def document(the_spec: ChannelSpec, *, namespace: str, sandbox: str = SANDBOX):
    rows = [_row(a, r) for a, r in channel_profile_rows(the_spec, msn_id=MSN, namespace=namespace)]
    return _make_new_doc(CHANNEL_PROFILE, rows, metadata={}, sandbox=sandbox, msn_id=MSN)[0]


class TheDeclarationReadsBackAsItsSpec(unittest.TestCase):
    def test_in_each_numbering(self) -> None:
        for namespace in (fr.REGISTRAR, fr.FARM):
            with self.subTest(namespace=namespace):
                self.assertEqual(read_channel_profile(document(spec(), namespace=namespace),
                                                      namespace=namespace), (spec(), []))

    def test_read_in_another_numbering_it_names_no_channel(self) -> None:
        # The reader is handed the numbering its sandbox claims; rows spelled in another
        # read as no spec, with the reason, never as a channel with shifted fields.
        got, problems = read_channel_profile(document(spec(), namespace=fr.REGISTRAR),
                                             namespace=fr.FARM)
        self.assertIsNone(got)
        self.assertTrue(problems)

    def test_tabs_read_in_address_order(self) -> None:
        many = spec(tabs=tuple(TabSpec(f"t{i}", SOON, f"Tab {i}") for i in range(1, 12)))
        held = document(many, namespace=fr.REGISTRAR)
        # However a store hands the rows back (here reversed), tab 4-2-10 follows 4-2-9.
        got, _ = read_channel_profile(SimpleNamespace(rows=list(reversed(held.rows))),
                                      namespace=fr.REGISTRAR)
        self.assertEqual([t.id for t in got.tabs], [f"t{i}" for i in range(1, 12)])

    def test_an_older_binary_spelling_of_a_token_reads_as_the_token(self) -> None:
        held = document(spec(), namespace=fr.REGISTRAR)
        binary = "".join(f"{b:08b}" for b in b"open")
        rows = [r if r.datum_address != "4-1-1" else
                SimpleNamespace(datum_address="4-1-1", raw=[[r.raw[0][0], r.raw[0][1], binary],
                                                            r.raw[1]])
                for r in held.rows]
        got, _ = read_channel_profile(SimpleNamespace(rows=rows), namespace=fr.REGISTRAR)
        self.assertEqual(got.access, "open")


class WhatTheFormatCannotHoldIsRefused(unittest.TestCase):
    def problems(self, **over) -> str:
        return " ".join(spec(**over).problems())

    def test_a_whole_spec_has_none(self) -> None:
        self.assertEqual(spec().problems(), [])

    def test_a_map_or_a_tab_to_come_may_name_the_node_it_wears(self) -> None:
        # 2026-11-24: a tab's button wears the glyph of the node it names. A map and a tab
        # still to come have no subject on the tree, so each may name a glyph to wear.
        self.assertEqual(spec(tabs=(TabSpec("map", PLACES, "Map", "1-1-1-4"),
                                    TabSpec("profiles", MEMBERS, "Profiles", "1-3-1"),
                                    TabSpec("later", SOON, "Later", "1-1-1-5"))).problems(), [])

    def test_each_refusal_names_itself(self) -> None:
        cases = {
            "expected one of": dict(tabs=(TabSpec("gallery", "gallery", "Gallery"),)),
            "names no subject node": dict(tabs=(TabSpec("profiles", MEMBERS, "Profiles"),)),
            "filters a members tab": dict(tabs=(TabSpec("jobs", CLASSES, "Jobs", "1-2-9"),)),
            "at most 64": dict(summary="x" * 65),
            "used once": dict(tabs=(TabSpec("soon", SOON, "A"), TabSpec("soon", SOON, "B"))),
            "at least one tab": dict(tabs=()),
        }
        for words, over in cases.items():
            with self.subTest(words=words):
                self.assertIn(words, self.problems(**over))

    def test_a_label_that_fits_a_title_cell_is_written(self) -> None:
        the_spec = spec(summary="x" * 64)
        self.assertEqual(the_spec.problems(), [])
        self.assertTrue(channel_profile_rows(the_spec, msn_id=MSN, namespace=fr.REGISTRAR))


class _Store(unittest.TestCase):
    def setUp(self) -> None:
        tmp = self.enterContext(TemporaryDirectory())
        self.db = Path(tmp) / "mos.sqlite3"
        self.store = open_mos_store(self.db)
        self.enterContext(mock.patch.dict(CHANNEL_REGISTRY))
        self.enterContext(mock.patch.dict(fr.NAMESPACE_BY_SANDBOX))
        fr.register_instance_namespace(MSN, SANDBOX, fr.REGISTRAR, source="this test")

    def put(self, the_spec: ChannelSpec, *, sandbox: str = SANDBOX) -> None:
        held = self.store.document_id_for(tenant_id=TENANT, msn_id=MSN, sandbox=sandbox,
                                          name=CHANNEL_PROFILE)
        new = document(the_spec, namespace=fr.REGISTRAR, sandbox=sandbox)
        if held:
            self.store.replace_single_document_efficient(
                tenant_id=TENANT, prior_document_id=held, updated_document=new)
        else:
            self.store.create_document_rows(tenant_id=TENANT, document=new)


class RegisteringIsRerunnable(_Store):
    def test_a_declaration_is_registered_with_what_governs_it(self) -> None:
        self.put(spec())
        self.assertEqual(declared_sandboxes(self.db), [(MSN, SANDBOX)])
        self.assertEqual(register_declared(self.db, governed_by={SANDBOX: "trades_app"}),
                         [f"{SANDBOX}: registered 'trades'"])
        channel = get_channel("trades")
        self.assertIsInstance(channel, DeclaredChannel)
        self.assertEqual((channel.sandbox, channel.host_msn, channel.governed_by),
                         (SANDBOX, MSN, ("trades_app", "")))
        self.assertEqual(channel.tabs, ("map", "jobs", "profiles", "contracting"))
        self.assertEqual(channel.tab_specs[1], {"id": "jobs", "kind": "classes", "label": "Jobs",
                                                "subject": "1-2-9"})

    def test_a_changed_declaration_is_replaced(self) -> None:
        self.put(spec())
        register_declared(self.db)
        self.put(spec(label="Trades of the county"))
        register_declared(self.db)
        self.assertEqual(get_channel("trades").label, "Trades of the county")

    def test_a_removed_declaration_leaves_the_register(self) -> None:
        self.put(spec())
        register_declared(self.db)
        empty = self._empty_store(Path(self.enterContext(TemporaryDirectory())) / "mos.sqlite3")
        self.assertEqual(register_declared(empty),
                         [f"{SANDBOX}: 'trades' no longer declared; removed"])
        self.assertIsNone(get_channel("trades"))

    def _empty_store(self, path: Path) -> Path:
        """A store holding one document and no declaration."""
        open_mos_store(path).create_document_rows(
            tenant_id=TENANT, document=_make_new_doc("anchor", [_row("0-0-1", [["0-0-1"], ["x"]])],
                                                     metadata={}, sandbox="other", msn_id=MSN)[0])
        return path


class TheRegisterRefusesWhatItCannotRead(_Store):
    def test_a_sandbox_a_class_serves_is_left_to_the_class(self) -> None:
        CHANNEL_REGISTRY["classed"] = SimpleNamespace(channel_id="classed", sandbox=SANDBOX)
        self.put(spec())
        self.assertEqual(register_declared(self.db), [])
        self.assertIsNone(get_channel("trades"))

    def test_an_id_a_class_holds_is_refused(self) -> None:
        CHANNEL_REGISTRY["trades"] = SimpleNamespace(channel_id="trades", sandbox="elsewhere")
        self.put(spec())
        self.assertEqual(register_declared(self.db),
                         [f"{SANDBOX}: channel id 'trades' belongs to a class; not registered"])
        self.assertNotIsInstance(get_channel("trades"), DeclaredChannel)

    def test_a_sandbox_whose_numbering_nothing_claims_is_reported(self) -> None:
        self.put(spec(), sandbox="unclaimed_channel")
        self.assertEqual(register_declared(self.db),
                         ["unclaimed_channel: no field numbering is claimed for it; not registered"])

    def test_a_malformed_declaration_is_reported_by_its_problem(self) -> None:
        rows = [_row(a, r) for a, r in channel_profile_rows(spec(), msn_id=MSN,
                                                             namespace=fr.REGISTRAR)
                if not a.startswith("4-2-")]
        self.store.create_document_rows(tenant_id=TENANT, document=_make_new_doc(
            CHANNEL_PROFILE, rows, metadata={}, sandbox=SANDBOX, msn_id=MSN)[0])
        (said,) = register_declared(self.db)
        self.assertIn("at least one tab", said)


if __name__ == "__main__":
    unittest.main()
