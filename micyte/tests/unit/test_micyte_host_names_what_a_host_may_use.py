"""`micyte.host` is the table of what a host may use beyond the public modules.

A host that imported from `micyte.tools._viewscope` made a private module a contract nobody
had written down. The table writes it down; these tests hold it to what it says.
"""

from __future__ import annotations

import importlib
import unittest
from unittest import mock

import micyte.host as host


class TheTableIsWhatItSays(unittest.TestCase):
    def test_every_name_is_the_owning_modules_own_object(self) -> None:
        for name in host.__all__:
            module, own = host.owner(name)
            with self.subTest(name=name):
                self.assertIs(getattr(host, name), getattr(importlib.import_module(module), own))

    def test_every_name_is_public_in_spelling(self) -> None:
        self.assertEqual([n for n in host.__all__ if n.startswith("_")], [])
        self.assertEqual(host.__all__, sorted(set(host.__all__)))

    def test_a_name_the_table_lacks_is_refused(self) -> None:
        with self.assertRaises(AttributeError):
            host.not_a_helper  # noqa: B018
        with self.assertRaises(ImportError):
            exec("from micyte.host import not_a_helper", {})

    def test_a_patch_of_the_owning_module_is_seen_by_a_later_import(self) -> None:
        # Hosts import inside functions so that a test patching the owner reaches them;
        # a table that copied its names at import would break every such test silently.
        module, own = host.owner("read_document")
        sentinel = object()
        with mock.patch(f"{module}.{own}", sentinel):
            namespace: dict = {}
            exec("from micyte.host import read_document", namespace)
            self.assertIs(namespace["read_document"], sentinel)
        self.assertIsNot(host.read_document, sentinel)

    def test_dir_lists_the_table(self) -> None:
        self.assertEqual(sorted(dir(host)), sorted([*host.__all__, "owner"]))


if __name__ == "__main__":
    unittest.main()
