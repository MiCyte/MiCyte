"""``python -m micyte.ui.lenses --check | --write``: the browser's lens runner carries the
declarations Python runs.

``v2_portal_lens.js`` holds ``lenses.json`` between its two DECLARATIONS markers, so the
page needs no request to learn its lenses and a static copy (micyte.com's) works alone.
``--write`` regenerates that block from the JSON file; ``--check`` (and the public suite)
fails when the block and the file differ.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from micyte.state_machine.lens import declarations_document

from . import STATIC_DIR

SCRIPT = STATIC_DIR / "v2_portal_lens.js"
BEGIN = "  // BEGIN DECLARATIONS\n"
END = "  // END DECLARATIONS\n"


def block(document: dict[str, Any]) -> str:
    """The declarations as the script carries them: one lens a line."""
    lenses = ",\n".join("    " + json.dumps(lens, ensure_ascii=False, separators=(", ", ": "))
                        for lens in document["lenses"])
    return (f"  // Generated from micyte/state_machine/lens/lenses.json by "
            f"`python -m micyte.ui.lenses --write`. Do not edit.\n"
            f"  var DECLARATIONS = {{\"schema\": {json.dumps(document['schema'])}, \"lenses\": [\n"
            f"{lenses}\n  ]}};\n")


def rendered(script: str, document: dict[str, Any]) -> str:
    """``script`` with its declarations block replaced by ``document``'s."""
    head, begin, rest = script.partition(BEGIN)
    _, end, tail = rest.partition(END)
    if not begin or not end:
        raise ValueError(f"{SCRIPT.name} has lost its DECLARATIONS markers")
    return head + BEGIN + block(document) + END + tail


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m micyte.ui.lenses", description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="fail when the script's block is stale")
    mode.add_argument("--write", action="store_true", help="regenerate the script's block")
    args = parser.parse_args(argv)
    current = SCRIPT.read_text(encoding="utf-8")
    wanted = rendered(current, declarations_document())
    if args.write:
        if wanted != current:
            SCRIPT.write_text(wanted, encoding="utf-8")
        print(f"{SCRIPT.name}: {'written' if wanted != current else 'already current'}")
        return 0
    if wanted != current:
        print(f"{SCRIPT.name} carries stale declarations: run python -m micyte.ui.lenses --write",
              file=sys.stderr)
        return 1
    print(f"{SCRIPT.name}: current")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
