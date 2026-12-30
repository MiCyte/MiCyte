#!/usr/bin/env python3
"""Carry the Hyphae Bus reference from a MiCyte/Hardware checkout, or check what was carried.

    scripts/carry_hbi_reference.py --from <checkout>            carry, at the checkout's HEAD
    scripts/carry_hbi_reference.py --from <checkout> --check    is what is here what its pins name?

The bus's standard, its reference and its vectors live in MiCyte/Hardware. The package
carries four things from there and edits none of them:

    reference/hbi.py              its body (from the line that begins the constants to the
                                  end) is the body of micyte/adapters/hbi/wire.py, under a
                                  header the package writes itself
    check_hbi.py                  that repository's own check
    reference/conversation.py     the conversation the check plays
    vectors/hbi.json              the vectors

The last three go to micyte/tests/unit/data/hbi/, with COPY.sha256: the commit they were
carried at, and the SHA-256 of each as that commit holds it. ``--check`` reads each file
back out of the checkout AT THAT COMMIT (never its working tree) and compares, so it holds
whatever the checkout has moved on to since. Where the checkout's head holds any of the four
differently it says which: what is here is still what its pins name, and there is a newer
one to carry.

Exits 0 when everything agrees and 1 naming what does not.
"""

from __future__ import annotations

import argparse
import hashlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MARKER = "# -- constants on the wire"
CARRIED = ("check_hbi.py", "reference/conversation.py", "vectors/hbi.json")
BODY = "reference/hbi.py#body"


def body_of(text: str) -> str:
    """A module's text from the line that begins the constants to its end."""
    lines = text.splitlines(keepends=True)
    start = next((i for i, line in enumerate(lines) if line.startswith(MARKER)), None)
    if start is None:
        raise SystemExit(f"no line begins {MARKER!r}")
    return "".join(lines[start:])


def sha(octets: bytes) -> str:
    return hashlib.sha256(octets).hexdigest()


def at(checkout: Path, commit: str, path: str) -> bytes:
    done = subprocess.run(["git", "-C", str(checkout), "show", f"{commit}:{path}"],
                          capture_output=True, check=False)
    if done.returncode:
        raise SystemExit(f"{checkout} holds no {path} at {commit}: "
                         f"{done.stderr.decode('utf-8', 'replace').strip()}")
    return done.stdout


def changed_since(checkout: Path, commit: str) -> list[str]:
    """Which of the four the checkout's head holds differently from that commit."""
    done = subprocess.run(["git", "-C", str(checkout), "diff", "--name-only", commit, "HEAD",
                           "--", *CARRIED, "reference/hbi.py"],
                          capture_output=True, text=True, check=True)
    return sorted(done.stdout.split())


def pins_of(data: Path) -> tuple[str, dict[str, str]]:
    """The commit COPY.sha256 names, and each path's pin."""
    commit, pins = "", {}
    for line in (data / "COPY.sha256").read_text(encoding="utf-8").splitlines():
        if line.startswith("# commit "):
            commit = line.split()[2]
        elif line and not line.startswith("#"):
            digest, path = line.split(None, 1)
            pins[path.strip()] = digest
    return commit, pins


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--from", dest="checkout", required=True, type=Path)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--tree", type=Path, default=ROOT, help="the package's repository")
    args = parser.parse_args(argv)
    data = args.tree / "micyte" / "tests" / "unit" / "data" / "hbi"
    wire = args.tree / "micyte" / "adapters" / "hbi" / "wire.py"

    if args.check:
        commit, pins = pins_of(data)
        wrong = []
        for path in CARRIED:
            theirs = at(args.checkout, commit, path)
            if sha(theirs) != pins.get(path):
                wrong.append(f"{path}: the pin is not that commit's file")
            if (data / path).read_bytes() != theirs:
                wrong.append(f"{path}: the carried file is not that commit's")
        theirs = body_of(at(args.checkout, commit, "reference/hbi.py").decode("utf-8"))
        if sha(theirs.encode("utf-8")) != pins.get(BODY):
            wrong.append(f"{BODY}: the pin is not that commit's body")
        if body_of(wire.read_text(encoding="utf-8")) != theirs:
            wrong.append(f"{wire.relative_to(args.tree)}: its body is not that commit's reference")
        for line in wrong:
            print(line)
        print(f"what is carried is MiCyte/Hardware's at {commit}" if not wrong
              else f"{len(wrong)} disagreement(s) with MiCyte/Hardware at {commit}")
        newer = changed_since(args.checkout, commit)
        if newer:
            print(f"that checkout has since changed {', '.join(newer)}: carry again to take them")
        return 1 if wrong else 0

    commit = subprocess.run(["git", "-C", str(args.checkout), "rev-parse", "HEAD"],
                            capture_output=True, text=True, check=True).stdout.strip()
    lines = [f"# commit {commit}",
             "# Carried from MiCyte/Hardware by scripts/carry_hbi_reference.py. Each line: the",
             "# SHA-256 of a file as that commit holds it, and its path in that repository.",
             "# `#body` is the file from the line that begins its constants to its end."]
    for path in CARRIED:
        theirs = at(args.checkout, commit, path)
        target = data / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(theirs)
        lines.append(f"{sha(theirs)}  {path}")
    theirs = body_of(at(args.checkout, commit, "reference/hbi.py").decode("utf-8"))
    lines.append(f"{sha(theirs.encode('utf-8'))}  {BODY}")
    mine = wire.read_text(encoding="utf-8")
    wire.write_text(mine[:len(mine) - len(body_of(mine))] + theirs, encoding="utf-8")
    (data / "COPY.sha256").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"carried from MiCyte/Hardware at {commit}: {len(CARRIED)} files and the body of the wire")
    return 0


if __name__ == "__main__":
    sys.exit(main())
