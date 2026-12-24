"""Write or check the contract's page.

    python -m micyte.ui_contract --check     # exit 1 when the page differs from the declarations
    python -m micyte.ui_contract --write

A host documents its own kinds the same way, on its own page::

    python -m micyte.ui_contract --check --declarations <module> --owner <name> --out <page>
"""

from __future__ import annotations

import argparse
import importlib
import sys
from pathlib import Path

from .contract import COMMON, declared, render_markdown

PAGE = Path(__file__).resolve().parents[2] / "docs" / "contracts" / "ui_payload_contract.md"
INTRO = """\
- Doc type: `contract`
- Normativity: `canonical`
- Lifecycle: `active`

What each panel payload carries from Python to the browser. A payload's `container` names its
kind; the browser draws it with the renderer registered under that name
(`window.__MYCITE_V2_CONTAINER_RENDERERS[container]`). The declarations are
`micyte/ui_contract/kinds.py`; this page is generated from them, and the tests hold the
builders and the renderers to them (`micyte/ui_contract/__init__.py` lists the ratchets)."""


def page(owner: str = "micyte") -> str:
    kinds = [k for k in declared().values() if k.owner == owner]
    if owner == "micyte":
        return render_markdown(kinds, title="The UI payload contract", intro=INTRO, common=COMMON)
    return render_markdown(kinds, title=f"The UI payload contract: {owner}'s own kinds",
                           intro=f"The container kinds only {owner} builds, held to the same "
                                 "contract as the package's (`docs/contracts/"
                                 "ui_payload_contract.md`, whose common keys apply here too).")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--check", action="store_true")
    parser.add_argument("--declarations", help="a host module whose import declares its kinds")
    parser.add_argument("--owner", default="micyte")
    parser.add_argument("--out", type=Path, default=PAGE)
    args = parser.parse_args(argv)
    if args.declarations:
        importlib.import_module(args.declarations)
    text = page(args.owner)
    if args.write:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
        print(f"wrote {args.out}")
        return 0
    if (args.out.read_text(encoding="utf-8") if args.out.exists() else "") != text:
        print(f"STALE: {args.out} differs from the declarations; run --write")
        return 1
    print(f"current: {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
