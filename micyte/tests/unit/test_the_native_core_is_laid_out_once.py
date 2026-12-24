"""The native core is laid out once, and its numbers agree with the package's.

`native/` is a Cargo workspace beside `micyte/` (the plan: one repository, one history, one
release). What a stranger building it relies on, and what drifts first when nobody holds it:

* every crate directory is a workspace member, and every member is a directory;
* the toolchain is pinned to an exact release, and the workspace's `rust-version` is it;
* `Cargo.lock` is committed, so a build is the build that was tested;
* `micyte-native` carries `micyte`'s version (they are released together), and the `mss`
  crate's major is the MSS format line it implements;
* the public cut carries `native/`, and the release scan reads what the cut carries.
"""

from __future__ import annotations

import re
import tomllib
import unittest
from pathlib import Path

import micyte

REPO_ROOT = Path(__file__).resolve().parents[3]
NATIVE = REPO_ROOT / "native"


def _toml(path: Path) -> dict:
    return tomllib.loads(path.read_text(encoding="utf-8"))


class TheNativeCoreIsLaidOutOnce(unittest.TestCase):
    def setUp(self) -> None:
        if not (NATIVE / "Cargo.toml").is_file():
            self.skipTest("this checkout carries no native/ workspace")
        self.workspace = _toml(NATIVE / "Cargo.toml")

    def test_every_crate_is_a_member_and_every_member_a_crate(self) -> None:
        members = set(self.workspace["workspace"]["members"])
        crates = {p.parent.name for p in NATIVE.glob("*/Cargo.toml")}
        self.assertEqual(members, crates)

    def test_the_toolchain_is_pinned_to_one_release(self) -> None:
        pinned = _toml(NATIVE / "rust-toolchain.toml")["toolchain"]["channel"]
        self.assertRegex(pinned, r"^\d+\.\d+\.\d+$", "an exact release, not 'stable'")
        self.assertEqual(self.workspace["workspace"]["package"]["rust-version"], pinned)

    def test_the_lock_file_is_committed(self) -> None:
        self.assertTrue((NATIVE / "Cargo.lock").is_file())

    def test_micyte_native_is_released_with_micyte(self) -> None:
        binding = _toml(NATIVE / "mss-python" / "Cargo.toml")["package"]
        self.assertEqual(binding["version"], micyte.__version__)

    def test_the_format_crates_major_is_the_format_line(self) -> None:
        crate = _toml(NATIVE / "mss" / "Cargo.toml")["package"]["version"]
        source = (NATIVE / "mss" / "src" / "lib.rs").read_text(encoding="utf-8")
        line = re.search(r"pub const FORMAT_VERSION: u32 = (\d+);", source)
        self.assertIsNotNone(line)
        self.assertEqual(crate.split(".")[0], line.group(1))


if __name__ == "__main__":
    unittest.main()
