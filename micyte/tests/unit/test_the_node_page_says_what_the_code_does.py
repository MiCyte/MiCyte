"""The page a person runs a principal node from says what the code does.

``docs/wiki/94a-a-principal-node-on-a-raspberry-pi.md`` is followed by somebody with a
board on a bench and nothing else to go by. Every command it shows is read by the real
command line here, so a flag that was renamed or a command that was dropped fails this
before it fails them. What the page says the node prints is made by the node.

It cannot hold the page's steps for the Pi itself (a port's address, a service): no Pi is
here, and the page says so.
"""

from __future__ import annotations

import contextlib
import io
import re
import shlex
import unittest
from pathlib import Path

from micyte.adapters.hbi import store, wire
from micyte.adapters.hbi.__main__ import parser

REPO_ROOT = Path(__file__).resolve().parents[3]
PAGE = REPO_ROOT / "docs" / "wiki" / "94a-a-principal-node-on-a-raspberry-pi.md"
OTHER = REPO_ROOT / "docs" / "wiki" / "94-the-local-network.md"


def commands(text: str, module: str) -> list[list[str]]:
    """Every ``python -m <module> ...`` line of the page's code blocks, as its arguments."""
    found = []
    for block in re.findall(r"```bash\n(.*?)```", text, flags=re.S):
        for line in block.replace("\\\n", " ").splitlines():
            words = shlex.split(line, comments=True)
            if words[:3] == ["python", "-m", module]:
                found.append(words[3:])
    return found


class TheNodePage(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.text = PAGE.read_text(encoding="utf-8")

    def test_every_command_it_shows_is_one_the_command_line_reads(self) -> None:
        shown = commands(self.text, "micyte.adapters.hbi")
        self.assertGreaterEqual(len(shown), 9, "the page shows the node's commands")
        for argv in shown:
            with self.subTest(" ".join(argv)):
                said = io.StringIO()
                try:
                    with contextlib.redirect_stderr(said):
                        parser().parse_args(argv)
                except SystemExit:
                    self.fail(said.getvalue())

    def test_it_shows_every_command_there_is(self) -> None:
        asked = parser()
        (subcommands,) = [action for action in asked._actions if getattr(action, "choices", None)]
        shown = {argv[0] for argv in commands(self.text, "micyte.adapters.hbi")}
        named = set(re.findall(r"`([a-z]+)(?: --[a-z]+)?`", self.text))
        self.assertEqual(set(subcommands.choices) - shown - named, set(),
                         "a command the page neither shows nor names")

    def test_the_commands_of_the_other_page_are_that_pages(self) -> None:
        """A seat and a home are made with page 94's commands. The page shows them with
        the flags that page documents, so the two cannot drift apart unseen."""
        other = OTHER.read_text(encoding="utf-8")
        for argv in commands(self.text, "micyte.ui"):
            for flag in (word for word in argv if word.startswith("--")):
                with self.subTest(flag):
                    self.assertIn(flag, other)

    def test_its_numbers_are_the_codes(self) -> None:
        self.assertIn(f"{store.MOST_CALLS:,} calls or {store.MOST_OCTETS // 2**20} MiB", self.text)
        self.assertIn(f"every {self._spelled(wire.HELLO_EVERY)} seconds", self.text)
        self.assertIn("`CAP_NET_RAW`", self.text)
        address = wire.hardware.station_address((1, 5, 1))
        self.assertIn(f"for example\n`{address}`", self.text)
        self.assertEqual(self.text.count(f"address {address}"), 2,
                         "the address is set in the commands and in the unit, and is the node's")

    @staticmethod
    def _spelled(number: int) -> str:
        return {5: "five", 10: "ten"}[number]

    def test_it_says_plainly_what_has_never_been_run(self) -> None:
        self.assertIn("No board has been built", self.text)
        self.assertIn("never run on a Raspberry Pi", self.text)
        self.assertIn("> Status: how-to", self.text)


if __name__ == "__main__":
    unittest.main()
