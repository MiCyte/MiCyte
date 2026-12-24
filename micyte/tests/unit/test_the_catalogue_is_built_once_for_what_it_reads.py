"""The port register and the package catalogue are built once for what they read.

MEASURED 2026-11-03 (side-2026-11-03-0061): one warm client PIM Home render at the live
config's shape rebuilt `port_types()` 438 times and `catalogue()` 15 times, with 120
`build_package` calls. Every `PortBinding`, `PortFill` and `PortDeclaration` checks its port
id through `port_type()`, so each binding read and each package build rebuilt and
re-validated the register. Nothing either one reads had changed between two of those calls.

Each is now remembered. The risk is the usual one for a memo: a key that does not move
when what the answer is BUILT FROM moves. So these tests are in two groups:

* a warm call builds nothing (these fail on the code before the memo, which rebuilt on
  every call);
* everything the catalogue is built from that a running process can change moves the
  answer at the next call: a package a host registers, registers again at a new version
  or takes away; a tool leaving and rejoining the registry, or replaced under its own id;
  a re-read archetype lock; and a tool leaving the registry while a build is running.
  These held before the memo, and must still hold.

The register has no such input. `_bindable()` reads its own literals and the port modules'
operation constants: the build, which a running portal does not change without a restart.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from micyte.ports.external_call_policy import DeclaredCall
from micyte.ports.port_binding import PortBinding
from micyte.ports.port_catalog import contracts as port_catalog
from micyte.ports.tool_package import ToolPackage
from micyte.tools import _archetype_lock, _packages, _registry

#: A package id no build ships, for a test to register as a host would.
PROBE_ID = "zz_memo_probe_0061"


def _probe(version: str) -> ToolPackage:
    """A package a host could register: no tools and nothing to fill, an id and a version."""
    return ToolPackage(package_id=PROBE_ID, version=version, label="Memo probe",
                       summary="registered by a test, to see whether the next call sees it")


def _by_id(packages) -> dict[str, ToolPackage]:
    return {p.package_id: p for p in packages}


def _versions(packages) -> dict[str, str]:
    return {p.package_id: p.version for p in packages}


def _a_tool_whose_writes_only_it_declares():
    """``(package, tool, writes)``: a write a package has only because ONE of its tools
    declares it, so that tool leaving the registry takes the write out of the package."""
    for package in _packages.micyte_packages():
        for tool_id in package.tools:
            own = set(_registry.declared_writes(tool_id))
            siblings = {w for other in package.tools if other != tool_id
                        for w in _registry.declared_writes(other)}
            if own - siblings:
                return package.package_id, tool_id, own - siblings
    return None


def _a_document_hashed_from_the_lock(pinned: dict[str, str]):
    """``(package, archetype)``: every requirement of that archetype in that package leaves
    its hash to the lock. One that carries its own hash keeps it, and would prove nothing."""
    for package in _packages.micyte_packages():
        documents = [d for tool_id in package.tools
                     for d in _registry.requirements_for(tool_id).documents]
        for archetype in sorted({d.archetype for d in documents}):
            if archetype in pinned and not any(
                    d.archetype_hash for d in documents if d.archetype == archetype):
                return package.package_id, archetype
    return None


class _StandIn:
    """A tool registered under an id the registry already holds, which `register()` allows
    ("useful for tests"): the protocol's members, and writes of its own."""

    def __init__(self, tool, *, writes: tuple = ()) -> None:
        self.tool_id = tool.tool_id
        self.label = tool.label
        self.summary = tool.summary
        self.route = getattr(tool, "route", "")
        self.applies_to_archetype = tuple(getattr(tool, "applies_to_archetype", ()) or ())
        self.applies_to_source_kind = tuple(getattr(tool, "applies_to_source_kind", ()) or ())
        self.requires = getattr(tool, "requires", None)
        self.writes = writes

    def build_panel_payload(self, **_kwargs) -> dict:
        return {}


def _hashes(packages, package_id: str, archetype: str) -> set[str]:
    return {d.archetype_hash for d in _by_id(packages)[package_id].requires.documents
            if d.archetype == archetype}


class AWarmCallBuildsNothing(unittest.TestCase):
    """The memo's point. Each of these failed before it, when every call rebuilt."""

    def test_a_second_catalogue_call_answers_from_the_first_build(self) -> None:
        first = _packages.catalogue()
        with mock.patch.object(_packages, "build_package",
                               wraps=_packages.build_package) as built, \
                mock.patch.object(_packages, "_check_lineage",
                                  wraps=_packages._check_lineage) as judged:
            again = _packages.catalogue()
        self.assertTrue(again is first, "a warm call answered a catalogue built again")
        self.assertEqual(built.call_count, 0, "a warm call built packages again")
        self.assertEqual(judged.call_count, 0, "a warm call judged the lineage again")

    def test_a_second_micyte_packages_call_answers_from_the_first_build(self) -> None:
        first = _packages.micyte_packages()
        with mock.patch.object(_packages, "build_package",
                               wraps=_packages.build_package) as built:
            again = _packages.micyte_packages()
        self.assertTrue(again is first, "a warm call answered packages built again")
        self.assertEqual(built.call_count, 0, "a warm call built packages again")

    def test_the_port_register_is_built_once(self) -> None:
        first = port_catalog.port_types()
        with mock.patch.object(port_catalog, "_bindable",
                               wraps=port_catalog._bindable) as built:
            self.assertTrue(port_catalog.port_types() is first,
                            "a warm call answered a register built again")
            self.assertEqual(port_catalog.port_type("email_provider").port_id,
                             "email_provider")
            self.assertFalse(port_catalog.is_port_type("emial_provider"))
        self.assertEqual(built.call_count, 0, "a warm call built the register again")

    def test_a_binding_checks_its_port_without_building_the_register(self) -> None:
        """Where most of the 438 came from: each binding a read accepts names its port,
        and checking that port built the whole register."""
        port_catalog.port_types()
        with mock.patch.object(port_catalog, "_bindable",
                               wraps=port_catalog._bindable) as built:
            binding = PortBinding(
                binding_id="b_probe", port_id="ai_provider", adapter_id="claude",
                msn_id="3-2-3-17-91-1", sandbox_ids=("s",),
                calls=(DeclaredCall(service="anthropic", operation="messages.create"),))
        self.assertEqual(binding.port_id, "ai_provider")
        self.assertEqual(built.call_count, 0, "a binding's port check built the register")


class WhatTheCatalogueReadsMovesItsAnswer(unittest.TestCase):
    """Each input a running process can change, changed after a warm call."""

    def tearDown(self) -> None:
        _packages._HOST_PACKAGES.pop(PROBE_ID, None)

    def test_a_package_a_host_registers_after_a_warm_call_is_in_the_next(self) -> None:
        self.assertNotIn(PROBE_ID, _packages._HOST_PACKAGES)
        self.assertNotIn(PROBE_ID, _versions(_packages.catalogue()))
        _packages.register_host_package(PROBE_ID, lambda: _probe("1.0.0"))
        self.assertEqual(_versions(_packages.catalogue()).get(PROBE_ID), "1.0.0")
        # The host's, never MiCyte's: what the lock pins and the exporter publishes.
        self.assertNotIn(PROBE_ID, _versions(_packages.micyte_packages()))

    def test_a_package_registered_again_at_a_new_version_is_the_next_answer(self) -> None:
        """An upgrade, as a host makes one: the same id, a builder that says 1.1.0."""
        _packages.register_host_package(PROBE_ID, lambda: _probe("1.0.0"))
        self.assertEqual(_versions(_packages.catalogue()).get(PROBE_ID), "1.0.0")
        _packages.register_host_package(PROBE_ID, lambda: _probe("1.1.0"))
        self.assertEqual(_versions(_packages.catalogue()).get(PROBE_ID), "1.1.0")

    def test_a_package_taken_away_is_gone_from_the_next_answer(self) -> None:
        _packages.register_host_package(PROBE_ID, lambda: _probe("1.0.0"))
        self.assertIn(PROBE_ID, _versions(_packages.catalogue()))
        del _packages._HOST_PACKAGES[PROBE_ID]
        self.assertNotIn(PROBE_ID, _versions(_packages.catalogue()))

    def test_a_tool_that_leaves_and_rejoins_the_registry_moves_its_packages_writes(
            self) -> None:
        """`build_package` takes a package's writes FROM its tools. A test takes a tool
        straight out of the dict, with no `register()` call anything could count, so the
        answer has to follow the registry's entries themselves."""
        target = _a_tool_whose_writes_only_it_declares()
        self.assertIsNotNone(target, "no tool declares a write its siblings do not")
        package_id, tool_id, only_its = target
        original = list(_registry.TOOL_REGISTRY.items())
        self.assertTrue(only_its <= set(_by_id(_packages.micyte_packages())[package_id].writes))
        try:
            del _registry.TOOL_REGISTRY[tool_id]
            self.assertFalse(
                only_its & set(_by_id(_packages.micyte_packages())[package_id].writes))
            self.assertFalse(only_its & set(_by_id(_packages.catalogue())[package_id].writes))
            _registry.register(dict(original)[tool_id])
            self.assertTrue(
                only_its <= set(_by_id(_packages.micyte_packages())[package_id].writes))
            self.assertTrue(only_its <= set(_by_id(_packages.catalogue())[package_id].writes))
        finally:
            _registry.TOOL_REGISTRY.clear()
            _registry.TOOL_REGISTRY.update(original)

    def test_a_tool_replaced_under_its_own_id_moves_its_packages_writes(self) -> None:
        """The registry the same size, the same ids in the same order, and one entry a
        different object. A key that counted the registry, or listed its ids, would go on
        answering the writes of the tool that is no longer there."""
        target = _a_tool_whose_writes_only_it_declares()
        self.assertIsNotNone(target, "no tool declares a write its siblings do not")
        package_id, tool_id, only_its = target
        original = list(_registry.TOOL_REGISTRY.items())
        self.assertTrue(only_its <= set(_by_id(_packages.micyte_packages())[package_id].writes))
        try:
            _registry.register(_StandIn(dict(original)[tool_id], writes=()))
            self.assertEqual(list(_registry.TOOL_REGISTRY), [k for k, _v in original])
            self.assertFalse(
                only_its & set(_by_id(_packages.micyte_packages())[package_id].writes))
            self.assertFalse(only_its & set(_by_id(_packages.catalogue())[package_id].writes))
        finally:
            _registry.TOOL_REGISTRY.clear()
            _registry.TOOL_REGISTRY.update(original)
        self.assertTrue(only_its <= set(_by_id(_packages.micyte_packages())[package_id].writes))

    def test_a_reread_archetype_lock_moves_the_hash_a_requirement_carries(self) -> None:
        pinned = _archetype_lock.lock()
        target = _a_document_hashed_from_the_lock(pinned)
        self.assertIsNotNone(target, "no requirement takes its hash from the lock")
        package_id, archetype = target
        self.assertEqual(_hashes(_packages.micyte_packages(), package_id, archetype),
                         {pinned[archetype]})
        moved = {**pinned, archetype: "f" * 64}
        with mock.patch.object(_archetype_lock, "lock", return_value=moved):
            self.assertEqual(_hashes(_packages.micyte_packages(), package_id, archetype),
                             {"f" * 64})
            self.assertEqual(_hashes(_packages.catalogue(), package_id, archetype),
                             {"f" * 64})
        self.assertEqual(_hashes(_packages.micyte_packages(), package_id, archetype),
                         {pinned[archetype]})

    def test_a_tool_that_leaves_during_a_build_is_not_remembered_as_present(self) -> None:
        """A build that ran while the registry changed read some of it before and some
        after, and is the answer for neither. Remembered under what was read BEFORE it,
        it would be the answer once the registry was put back exactly as it was: the
        package without the writes of a tool the registry holds."""
        target = _a_tool_whose_writes_only_it_declares()
        self.assertIsNotNone(target, "no tool declares a write its siblings do not")
        package_id, tool_id, only_its = target
        original = list(_registry.TOOL_REGISTRY.items())
        real = _packages.build_package
        left: list[str] = []

        def build_and_remove(*args, **kwargs):
            if not left:
                left.append(tool_id)
                del _registry.TOOL_REGISTRY[tool_id]
            return real(*args, **kwargs)

        try:
            # Remembered without the tool, then put back exactly: so the next call is a
            # build that starts with the tool present.
            del _registry.TOOL_REGISTRY[tool_id]
            _packages.micyte_packages()
            _registry.TOOL_REGISTRY.clear()
            _registry.TOOL_REGISTRY.update(original)
            with mock.patch.object(_packages, "build_package", side_effect=build_and_remove):
                _packages.micyte_packages()
        finally:
            _registry.TOOL_REGISTRY.clear()
            _registry.TOOL_REGISTRY.update(original)
        self.assertEqual(left, [tool_id], "the build never ran, so this proved nothing")
        self.assertTrue(
            only_its <= set(_by_id(_packages.micyte_packages())[package_id].writes),
            "the build the registry changed under was remembered for the registry before it")


if __name__ == "__main__":
    unittest.main()
