"""The UI payload contract is whole for the public package, and its machinery refuses.

``micyte/ui_contract`` declares every container kind a panel payload can name. A public
checkout holds the half it can see: every kind a builder under ``micyte/`` names is declared
BY THE PACKAGE (a kind the package builds may not live only in a host's declarations), every
key such a builder writes is declared for its kind, the viewscope's kinds are exactly its
containers, and ``docs/contracts/ui_payload_contract.md`` is what the declarations generate.
The renderers live with the host, so the other half is the host's ratchet.
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from micyte.core.datum_ops.viewscope import CONTAINERS as VIEWSCOPE_CONTAINERS
from micyte.ui_contract import COMMON, Kind, declare, declared, payloads_in, problems
from micyte.ui_contract.__main__ import PAGE, main, page
from micyte.ui_contract.scan import builder_sites

REPO_ROOT = Path(__file__).resolve().parents[3]


class TheContractIsWhole(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.kinds = declared()
        cls.sites = builder_sites(REPO_ROOT, ("micyte",), viewscope_containers=VIEWSCOPE_CONTAINERS)

    def test_the_scan_sees_the_packages_builders(self) -> None:
        self.assertGreater(len(self.sites), 200)
        self.assertEqual([f"{s.path}:{s.line}" for s in self.sites if not s.kinds], [])

    def test_every_kind_the_package_builds_is_declared_by_the_package(self) -> None:
        missing = sorted({f"{k!r} ({s.path}:{s.line})" for s in self.sites for k in s.kinds
                          if k not in self.kinds or self.kinds[k].owner != "micyte"})
        self.assertEqual(missing, [])

    def test_every_key_a_package_builder_writes_is_declared(self) -> None:
        undeclared = sorted({f"{k}.{key} ({s.path}:{s.line})" for s in self.sites for k in s.kinds
                             for key in s.keys if not self.kinds[k].allows(key)})
        self.assertEqual(undeclared, [])

    def test_every_builder_writes_its_kinds_required_keys(self) -> None:
        # `required` is what every builder writes; a new builder that leaves one out either
        # breaks the renderer's assumption or narrows the contract, and both are a decision.
        short = sorted({f"{k} lacks {sorted(self.kinds[k].required - s.keys)} ({s.path}:{s.line})"
                        for s in self.sites if not s.spreads for k in s.kinds
                        if self.kinds[k].required - s.keys})
        self.assertEqual(short, [])

    def test_the_viewscope_kinds_are_its_containers(self) -> None:
        declared_viewscopes = {n for n in self.kinds if n.startswith("viewscope_")}
        self.assertEqual(declared_viewscopes, {f"viewscope_{c}" for c in VIEWSCOPE_CONTAINERS})

    def test_the_page_is_what_the_declarations_generate(self) -> None:
        self.assertEqual(PAGE.read_text(encoding="utf-8"), page(),
                         "stale: run python -m micyte.ui_contract --write")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "page.md"
            self.assertEqual(main(["--check", "--out", str(out)]), 1)
            self.assertEqual(main(["--write", "--out", str(out)]), 0)
            self.assertEqual(main(["--check", "--out", str(out)]), 0)
            out.write_text(out.read_text(encoding="utf-8") + "edited\n", encoding="utf-8")
            self.assertEqual(main(["--check", "--out", str(out)]), 1)

    def test_the_public_page_carries_no_hosts_kind(self) -> None:
        hosted = [k.name for k in self.kinds.values() if k.owner != "micyte"]
        text = page()
        self.assertEqual([n for n in hosted if f"### {n}\n" in text], [])


class TheMachineryRefuses(unittest.TestCase):
    def test_a_payload_and_every_payload_inside_it_is_judged(self) -> None:
        kinds = {"box": Kind("box", "A box.", {"items": "The things in it."},
                             required=frozenset({"items"}))}
        good = {"container": "box", "schema": "s", "items": [], "title": "T"}
        self.assertEqual(problems(good, kinds=kinds), [])
        nested = {"container": "box", "schema": "s", "items": [
            {"container": "box", "schema": "s"},                       # missing required
            {"container": "crate", "schema": "s"},                     # undeclared kind
            {"container": "box", "items": [], "colour": "red"},        # no schema, stray key
        ]}
        found = problems(nested, kinds=kinds)
        self.assertEqual(len([p for p in found if "missing required 'items'" in p]), 1)
        self.assertEqual(len([p for p in found if "'crate' is not a declared kind" in p]), 1)
        self.assertEqual(len([p for p in found if "has no 'schema'" in p]), 1)
        self.assertEqual(len([p for p in found if "undeclared 'colour'" in p]), 1)
        self.assertEqual([path for path, _ in payloads_in(nested)],
                         ["$", "$.items[0]", "$.items[1]", "$.items[2]"])

    def test_a_kind_that_contradicts_itself_is_refused(self) -> None:
        with self.assertRaises(ValueError):
            Kind("k", "s", {}, required=frozenset({"nope"}))
        with self.assertRaises(ValueError):
            Kind("k", "s", {"a": "x"}, unwritten={"a": "y"})
        with self.assertRaises(ValueError):
            Kind("k", "s", {}, drawn_by="parent")
        with self.assertRaises(ValueError):
            Kind("k", "s", {"title": "shadows a common key"})
        self.assertIn("title", COMMON)

    def test_a_kind_is_declared_once(self) -> None:
        held = declared()["record_table"]
        declare(held)  # the same declaration again is a no-op
        with self.assertRaises(ValueError):
            declare(Kind("record_table", "something else", {}, owner="elsewhere"))


if __name__ == "__main__":
    unittest.main()
