"""Lineage: a specific application kept as a descendant of a core one (2026-10-19, D1)."""

from __future__ import annotations

import unittest

from micyte.ports.tool_package import ToolPackage, ToolPackageError
from micyte.tools._packages import _check_lineage, catalogue
from micyte.tools._packages_manifest import declaration_digest, package_from_dict, package_to_dict


def _pkg(package_id: str, **kw) -> ToolPackage:
    return ToolPackage(package_id=package_id, version="1.0.0", label=package_id.title(),
                       summary="a package", **kw)


class TheField(unittest.TestCase):
    def test_a_package_cannot_descend_from_itself(self) -> None:
        with self.assertRaises(ToolPackageError):
            _pkg("almanac", descends_from="almanac")

    def test_an_empty_lineage_is_not_a_declaration_and_does_not_move_the_digest(self) -> None:
        """The six packages that carry no lineage keep the digests their installed copies
        compare against; the field joining the contract must not read as a change."""
        plain = _pkg("oveure")
        self.assertEqual(plain.descends_from, "")
        payload_keys = set(package_to_dict(plain))
        self.assertIn("descends_from", payload_keys)   # the manifest carries it
        # the digest is over everything but the exclusions — and an EMPTY lineage
        import dataclasses
        import hashlib
        import json

        from micyte.tools._packages_manifest import EXCLUDED_FROM_DIGEST
        p = dataclasses.asdict(plain)
        for k in EXCLUDED_FROM_DIGEST:
            p.pop(k, None)
        p.pop("descends_from")
        expected = "sha256:" + hashlib.sha256(
            json.dumps(p, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()
        self.assertEqual(declaration_digest(plain), expected)

    def test_a_set_lineage_is_declared_and_digested(self) -> None:
        self.assertNotEqual(declaration_digest(_pkg("almanac")),
                            declaration_digest(_pkg("almanac", descends_from="oveure")))

    def test_the_manifest_round_trips_the_lineage(self) -> None:
        back = package_from_dict(package_to_dict(_pkg("almanac", descends_from="oveure")))
        self.assertEqual(back.descends_from, "oveure")


class TheCatalogueRule(unittest.TestCase):
    def test_a_core_must_be_in_the_catalogue(self) -> None:
        with self.assertRaises(ToolPackageError) as cm:
            _check_lineage((_pkg("almanac", descends_from="oveure"),))
        self.assertIn("does not hold", str(cm.exception))

    def test_lineage_is_one_hop(self) -> None:
        with self.assertRaises(ToolPackageError) as cm:
            _check_lineage((_pkg("oveure"), _pkg("almanac", descends_from="oveure"),
                            _pkg("orchard", descends_from="almanac")))
        self.assertIn("one hop", str(cm.exception))

    def test_a_well_formed_lineage_passes_and_the_live_catalogue_does(self) -> None:
        _check_lineage((_pkg("oveure"), _pkg("almanac", descends_from="oveure")))
        catalogue()   # raises if the build's own declarations break the rule


if __name__ == "__main__":
    unittest.main()
