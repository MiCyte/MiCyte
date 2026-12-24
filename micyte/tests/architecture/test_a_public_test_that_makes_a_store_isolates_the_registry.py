"""A public test that tells the field registry something leaves the registry as it found it.

Which numbering a sandbox speaks is a claim held in the PROCESS (``field_registry``), and a
test process runs many files. A store made by ``init`` claims each sandbox it numbers, a
party seated by ``enrol`` claims its own, a local host claims what it opens, and a write verb
claims a sandbox whose anchor is made from the base. Every such store is the same instance
(an instance nobody registered has one msn), so a claim one file leaves behind is a claim
about the next file's store: a test that expects a sandbox to be unclaimed, or claims it for
another numbering, then passes or fails by the order the files ran in.

The rule, read off the source of every test file here:

    a file that calls a door which leads to a claim isolates the registry for all of its
    tests: every test class enters ``field_registry.instance_namespaces_isolated()`` in its
    own set-up or a base's, or the module does in ``setUpModule``.

What this reads is the source. A door reached through a name it does not list (a command
line, a helper in another module) is not seen; the doors listed are the ones this suite
calls, and the last test says which those are.
"""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parents[1]

#: The calls that lead to a claim: the registry's own two, the three of ``engine.provision``
#: that make or open a store, the local host, and the making of an anchor from the base
#: (which a write verb then reads, and claims for).
DOORS = frozenset({"register_instance_namespace", "declare_instance_namespace", "init_store",
                   "enrol", "claim_numbering", "create_local_app", "anchor_document"})
ISOLATION = "instance_namespaces_isolated"
SET_UPS = frozenset({"setUp", "setUpClass", "asyncSetUp"})
_FUNCTION = (ast.FunctionDef, ast.AsyncFunctionDef)


def _called(node: ast.AST) -> set[str]:
    """The last name of everything ``node`` calls: ``f(...)`` and ``a.b.f(...)`` are ``f``."""
    names = set()
    for call in ast.walk(node):
        if isinstance(call, ast.Call):
            func = call.func
            names.add(func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", ""))
    return names


def doors_called(source: str) -> list[str]:
    return sorted(_called(ast.parse(source)) & DOORS)


def unisolated(source: str) -> list[str]:
    """The test classes of ``source`` that run with the registry as the last file left it,
    in a file that calls a door. ``[]`` for a file that calls none."""
    tree = ast.parse(source)
    if not (_called(tree) & DOORS):
        return []
    if any(isinstance(node, _FUNCTION) and node.name == "setUpModule"
           and ISOLATION in _called(node) for node in tree.body):
        return []
    classes = {node.name: node for node in tree.body if isinstance(node, ast.ClassDef)}

    def bases(cls: ast.ClassDef) -> list[str]:
        return [b.id if isinstance(b, ast.Name) else getattr(b, "attr", "") for b in cls.bases]

    def is_a_test_case(cls: ast.ClassDef, seen: tuple = ()) -> bool:
        return any(b == "TestCase" or (b in classes and b not in seen
                                       and is_a_test_case(classes[b], (*seen, cls.name)))
                   for b in bases(cls))

    def isolated(cls: ast.ClassDef, seen: tuple = ()) -> bool:
        own = any(isinstance(f, _FUNCTION) and f.name in SET_UPS and ISOLATION in _called(f)
                  for f in cls.body)
        return own or any(b in classes and b not in seen
                          and isolated(classes[b], (*seen, cls.name)) for b in bases(cls))

    def has_tests(cls: ast.ClassDef, seen: tuple = ()) -> bool:
        own = any(isinstance(f, _FUNCTION) and f.name.startswith("test") for f in cls.body)
        return own or any(b in classes and b not in seen
                          and has_tests(classes[b], (*seen, cls.name)) for b in bases(cls))

    return sorted(name for name, cls in classes.items()
                  if is_a_test_case(cls) and has_tests(cls) and not isolated(cls))


def _files() -> list[Path]:
    return sorted(TESTS.rglob("test_*.py"))


_DOOR = "from micyte.engine import provision\n\n"
_CASE = "import unittest\n" + _DOOR
_MAKES = "        provision.init_store(self.path)\n"


class TheReader(unittest.TestCase):
    """The rule is only as good as what it reads. Each way of isolating is seen, and each
    way of not."""

    def test_a_class_that_makes_a_store_and_isolates_nothing_is_named(self) -> None:
        source = _CASE + ("class Made(unittest.TestCase):\n    def setUp(self):\n" + _MAKES +
                          "    def test_it(self):\n        pass\n")
        self.assertEqual(unisolated(source), ["Made"])

    def test_isolating_inside_one_test_does_not_isolate_the_class(self) -> None:
        source = _CASE + (
            "class Made(unittest.TestCase):\n    def test_it(self):\n"
            "        with fr.instance_namespaces_isolated():\n    " + _MAKES)
        self.assertEqual(unisolated(source), ["Made"])

    def test_every_class_of_a_file_that_calls_a_door_is_held_to_it(self) -> None:
        source = _CASE + (
            "class Made(unittest.TestCase):\n    def setUp(self):\n"
            "        self.enterContext(fr.instance_namespaces_isolated())\n" + _MAKES +
            "    def test_it(self):\n        pass\n\n"
            "class Beside(unittest.TestCase):\n    def test_it(self):\n        pass\n")
        self.assertEqual(unisolated(source), ["Beside"],
                         "it runs after a store was made, in the registry that store left")

    def test_a_set_up_that_isolates_covers_the_class_and_those_made_from_it(self) -> None:
        source = _CASE + (
            "class _Home(unittest.TestCase):\n    def setUp(self):\n"
            "        self.enterContext(fr.instance_namespaces_isolated())\n" + _MAKES + "\n"
            "class Made(_Home):\n    def test_it(self):\n        pass\n\n"
            "class _Mixed:\n    def setUp(self):\n"
            "        with field_registry.instance_namespaces_isolated():\n            pass\n\n"
            "class Other(_Mixed, unittest.TestCase):\n    def test_it(self):\n        pass\n")
        self.assertEqual(unisolated(source), [])

    def test_a_module_that_isolates_covers_every_class(self) -> None:
        source = _CASE + (
            "def setUpModule():\n    _CLAIMS.enter_context(fr.instance_namespaces_isolated())\n\n"
            "class Made(unittest.TestCase):\n    def test_it(self):\n" + _MAKES)
        self.assertEqual(unisolated(source), [])
        elsewhere = source.replace("def setUpModule", "def set_up_the_module")
        self.assertEqual(unisolated(elsewhere), ["Made"], "only the hook a runner calls")

    def test_a_file_that_calls_no_door_is_held_to_nothing(self) -> None:
        source = ("import unittest\n\nclass Pure(unittest.TestCase):\n"
                  "    def test_it(self):\n        self.assertTrue(True)\n")
        self.assertEqual((doors_called(source), unisolated(source)), ([], []))

    def test_each_door_is_seen_however_it_is_reached(self) -> None:
        for door in sorted(DOORS):
            for call in (f"{door}(x)", f"provision.{door}(x)", f"a.b.{door}(x)"):
                with self.subTest(call=call):
                    source = ("import unittest\n\nclass Made(unittest.TestCase):\n"
                              f"    def test_it(self):\n        {call}\n")
                    self.assertEqual((doors_called(source), unisolated(source)),
                                     ([door], ["Made"]))

    def test_a_class_with_no_test_of_its_own_or_inherited_is_not_a_test(self) -> None:
        source = _CASE + (
            "class _Home(unittest.TestCase):\n    def setUp(self):\n" + _MAKES + "\n"
            "class _Plain:\n    def helper(self):\n        pass\n")
        self.assertEqual(unisolated(source), [])
        self.assertEqual(
            unisolated(source + "\nclass Made(_Home):\n    def test_it(self):\n        pass\n"),
            ["Made"])
        self.assertEqual(
            unisolated(source + "\nclass _Tests(unittest.TestCase):\n    def test_it(self):\n"
                                "        pass\n\nclass Inherits(_Tests):\n    pass\n"),
            ["Inherits", "_Tests"], "a class that inherits its tests runs them")


class EveryPublicTestFile(unittest.TestCase):
    def test_a_file_that_calls_a_door_isolates_the_registry_for_all_its_tests(self) -> None:
        left = {str(path.relative_to(TESTS)): classes for path in _files()
                if (classes := unisolated(path.read_text(encoding="utf-8")))}
        self.assertEqual(left, {}, (
            "these test classes run with whatever the last file told the field registry, or "
            "leave what they tell it to the next: enter "
            "field_registry.instance_namespaces_isolated() in setUp, or in setUpModule"))

    def test_the_doors_listed_are_ones_this_suite_calls(self) -> None:
        """A door nobody calls any more is a name the rule looks for and never finds; and if
        NO file called a door the rule above would hold of anything."""
        called: dict[str, int] = {}
        for path in _files():
            for door in doors_called(path.read_text(encoding="utf-8")):
                called[door] = called.get(door, 0) + 1
        self.assertEqual(sorted(called), sorted(DOORS))
        self.assertGreaterEqual(called["init_store"], 10, "the files that make a store")
        self.assertIn(Path(__file__), _files(), "this file is read too")


if __name__ == "__main__":
    unittest.main()
