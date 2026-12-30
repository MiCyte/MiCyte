"""The bus adapter gives the answers in the hardware repository's vectors, octet for octet.

``micyte.adapters.hbi.wire`` is what crosses a Hyphae Bus, read and written. The bus's
standard, its reference and its vectors live in MiCyte/Hardware, where the boards are, and
a board's firmware is right when it gives the answers in those vectors. So is this adapter,
and by the same test: that repository's OWN check (``data/hbi/check_hbi.py``, carried
unedited with its vectors and the conversation it plays) is run here against the adapter.

Three things hold that together, and each is pinned:

* the check passes against the adapter, on every one of its checks;
* a fault planted in the adapter turns it red, so the check is reading the adapter and not
  something standing in for it;
* what was carried is what its pins name, and the adapter's wire module below its header
  is the reference's body, line for line.

And the adapter is an extra: without the ``cryptography`` library the module still imports,
reads and writes what is octets, and refuses to sign.
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import os
import re
import runpy
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from micyte.adapters.hbi import wire
from micyte.core.mpi import hardware

REPO_ROOT = Path(__file__).resolve().parents[3]
DATA = Path(__file__).resolve().parent / "data" / "hbi"
MARKER = "# -- constants on the wire"

needs_the_library = unittest.skipUnless(
    wire.available(), "a bus's keys need cryptography (micyte[keys])")


def run_the_check() -> tuple[int, str]:
    """Run the hardware repository's check with the adapter standing where it looks for
    its reference (``import hbi``), and the package's hardware tree where it looks for
    ``hardware``. Returns its exit status and what it printed: 0 when every check agrees,
    1 when one does not, 2 when the check could not finish."""
    names = ("hbi", "hardware", "conversation")
    kept = {name: sys.modules.get(name) for name in names}
    path = list(sys.path)
    sys.modules["hbi"], sys.modules["hardware"] = wire, hardware
    sys.modules.pop("conversation", None)
    said = io.StringIO()
    status = 0
    try:
        with contextlib.redirect_stdout(said):
            runpy.run_path(str(DATA / "check_hbi.py"), run_name="__main__")
    except SystemExit as stop:
        status = int(stop.code or 0)
    except Exception as stopped:      # the adapter would not even do what a vector asks
        status = 2
        said.write(f"the check could not finish: {stopped!r}")
    finally:
        sys.path[:] = path
        for name in names:
            if kept[name] is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = kept[name]
    return status, said.getvalue()


def pins() -> tuple[str, dict[str, str]]:
    commit, found = "", {}
    for line in (DATA / "COPY.sha256").read_text(encoding="utf-8").splitlines():
        if line.startswith("# commit "):
            commit = line.split()[2]
        elif line and not line.startswith("#"):
            digest, path = line.split(None, 1)
            found[path.strip()] = digest
    return commit, found


def body_of(text: str) -> str:
    lines = text.splitlines(keepends=True)
    start = next(i for i, line in enumerate(lines) if line.startswith(MARKER))
    return "".join(lines[start:])


@needs_the_library
class TheHardwareRepositorysOwnCheck(unittest.TestCase):
    def test_it_passes_against_the_adapter_on_every_check(self) -> None:
        status, said = run_the_check()
        self.assertEqual(status, 0, said[-2000:])
        counted = re.search(r"agrees with vectors/hbi\.json on all (\d+) checks", said)
        self.assertIsNotNone(counted, said[-500:])
        # A check cut short would still agree with itself: the count says it was whole.
        self.assertGreaterEqual(int(counted.group(1)), 900)

    def test_a_fault_planted_in_the_adapter_turns_it_red(self) -> None:
        """Each of these is one octet, or one rule, of the wire. The check reads the
        adapter, so each must be seen; were it reading anything else, none would be."""
        planted = {
            "the label every signature begins with": ("LABEL", b"micyte.hbi.v2\x00"),
            "the label a session's keys are made under": ("SESSION_LABEL", b"micyte.hbi\x00"),
            "the frame type": ("ETHERTYPE", 0x88B6),
            "what a sealed unit has room for": ("SEALED_MAX", wire.SEALED_MAX - 1),
            "the first octet of a board with no place": ("UNPLACED_OCTET", 0x0A),
        }
        for what, (name, value) in planted.items():
            with self.subTest(what), mock.patch.object(wire, name, value):
                status, said = run_the_check()
                self.assertNotEqual(status, 0, f"{what} was changed and the check still passed")
                self.assertTrue("disagree with vectors/hbi.json" in said
                                or "could not finish" in said, said[-300:])
        status, said = run_the_check()
        self.assertEqual(status, 0, "the adapter is as it was, and the check passes again")

    def test_a_rule_taken_out_of_the_adapter_turns_it_red(self) -> None:
        def anything(key, destination, source, sent, *, above=-1):   # nothing is checked
            return wire.Unit(sent.kind, sent.call, sent.part, sent.parts, b""), above + 1

        with mock.patch.object(wire, "open_sealed", anything):
            status, _said = run_the_check()
        self.assertNotEqual(status, 0)


class WhatWasCarried(unittest.TestCase):
    def test_each_file_is_the_one_its_pin_names(self) -> None:
        commit, found = pins()
        self.assertRegex(commit, r"^[0-9a-f]{40}$")
        carried = ("check_hbi.py", "reference/conversation.py", "vectors/hbi.json")
        self.assertEqual(sorted(found), sorted((*carried, "reference/hbi.py#body")))
        for path in carried:
            with self.subTest(path):
                self.assertEqual(hashlib.sha256((DATA / path).read_bytes()).hexdigest(), found[path])

    def test_the_wire_module_is_the_reference_below_its_header(self) -> None:
        _commit, found = pins()
        text = Path(wire.__file__).read_text(encoding="utf-8")
        self.assertEqual(hashlib.sha256(body_of(text).encode("utf-8")).hexdigest(),
                         found["reference/hbi.py#body"],
                         "micyte/adapters/hbi/wire.py is edited below its header; a change is "
                         "made in MiCyte/Hardware and carried (scripts/carry_hbi_reference.py)")
        header = text[:len(text) - len(body_of(text))]
        self.assertIn("from micyte.core.mpi import hardware", header)
        self.assertNotIn("import hardware\n", header.replace("from micyte.core.mpi import hardware\n", ""))

    def test_the_vectors_keys_are_said_to_be_published(self) -> None:
        self.assertIn("PUBLISHED", (DATA / "README.md").read_text(encoding="utf-8"))
        self.assertIn("PUBLISHED", wire.__doc__)


class WithoutTheLibrary(unittest.TestCase):
    def test_the_module_imports_reads_octets_and_refuses_to_sign(self) -> None:
        program = """
import sys
sys.modules["cryptography"] = None          # as on a machine without the extra
from micyte.adapters import hbi
from micyte.adapters.hbi import wire
assert not wire.available()
unit = wire.Unit(wire.BEAT, 0, 0, 1, bytes(7))
assert wire.unpack_unit(wire.pack_unit(unit)) == unit
assert wire.unplaced_address(bytes(8)).startswith("06:")
for refused in (lambda: wire.public_key(bytes(32)),
                lambda: wire.exchange_public(bytes(32)),
                lambda: wire.aead_seal(bytes(32), bytes(12), b"x", b""),
                lambda: wire.hkdf(b"", bytes(32), b"", 64)):
    try:
        refused()
    except wire.LibraryMissing as said:
        assert "micyte[keys]" in str(said), said
    else:
        raise SystemExit("something signed, exchanged or sealed without the library")
print("refused as it should")
"""
        # The caller's environment, whole: a suite that guards what its tests start does it
        # through there. The program finds the package from the directory it is run in.
        done = subprocess.run([sys.executable, "-c", program], cwd=REPO_ROOT, capture_output=True,
                              text=True, timeout=120, check=False,
                              env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
        self.assertEqual(done.returncode, 0, done.stderr[-1500:])
        self.assertIn("refused as it should", done.stdout)


if __name__ == "__main__":
    unittest.main()
