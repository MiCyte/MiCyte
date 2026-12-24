"""A profile's website cell is read as a web address and nothing else (`micyte.core.web_address`).

The cell is its owner's text and every surface draws it as an ``href``. What these pin: a bare
host is ``https``; a host that merely STARTS with "http" is still a bare host (a member card
once linked ``httpbin.org`` relative to the page); every other scheme, a user part, whitespace
and a port that is not a number come back empty.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from micyte.core.web_address import website_url


class AWebsiteIsReadAsAWebAddress(unittest.TestCase):
    def test_each_reading(self) -> None:
        for raw, expected in (
                ("acme.example", "https://acme.example/"),
                ("httpbin.org", "https://httpbin.org/"),
                ("httpie.io/docs", "https://httpie.io/docs"),
                ("http://acme.example/a?b=1", "http://acme.example/a?b=1"),
                ("HTTPS://Acme.example", "https://Acme.example/"),
                ("javascript:alert(1)", ""), ("ftp://acme.example", ""),
                ("https://me@acme.example", ""), ("https://acme.example:x", ""),
                ("acme .example", ""), ("", ""), (None, "")):
            with self.subTest(raw=raw):
                self.assertEqual(website_url(raw), expected)


if __name__ == "__main__":
    unittest.main()
