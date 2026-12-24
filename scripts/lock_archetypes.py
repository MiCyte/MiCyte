#!/usr/bin/env python3
"""Write ``micyte/tools/_archetypes.lock.json``: the archetype library this build is
developed against, as ``{archetype name: document hash}``.

An archetype is a datum document and its id carries its content hash, so the library
already versions itself; this file pins WHICH versions the packages in this build were
written for. ``micyte/tools/_packages.py`` fills every document requirement's
``archetype_hash`` from it (operator decision D4, 2026-09-17), and an instance whose
library holds a different hash is refused an install or update of that package —
``micyte.ports.tool_package.unmet_requirements`` — before the difference can break it.

Read-only against the store; the only write is the lockfile. Re-run it deliberately when
the library changes (a re-mint), and the packages' pins move with it in the same commit
— which is the point: a package and the archetypes it expects change together, on the
record, or the test that compares them fails.

    python scripts/lock_archetypes.py --db PATH [--out micyte/tools/_archetypes.lock.json]
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
import time
import urllib.parse
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = REPO_ROOT / "micyte" / "tools" / "_archetypes.lock.json"
SANDBOX = "archetype"


def _sqlite_uri(db_file: str | Path, query: str = "mode=ro") -> str:
    """``db_file`` as an SQLite ``file:`` URI carrying ``query``, its path percent-encoded.

    SQLite ends a URI's path at its first ``?`` or ``#`` and decodes every ``%HH`` in it, so
    a path written into the URI as it stands names another file under a directory named
    with one of them. A NUL byte is refused, as ``sqlite3.connect`` refuses a path holding
    one: its escape, ``%00``, would end the path there and open the file named before it.
    This is ``micyte.adapters.sql._sqlite.sqlite_uri`` in the standard library: the script
    imports nothing from the repository at module level, and
    ``test_a_scripts_sqlite_uri_escapes_its_path`` holds the two to the same URIs and this
    one to the refusal."""
    raw = os.fsencode(db_file)
    if 0 in raw:  # 0 is the NUL byte: an int is found by memchr
        raise ValueError(f"embedded null byte in a store path: {db_file!r}")
    authority = "//" if raw.startswith(b"/") else ""
    return f"file:{authority}{urllib.parse.quote(raw, safe='/')}?{query}"


def read_library(db: Path, *, tenant: str) -> dict[str, str]:
    with sqlite3.connect(_sqlite_uri(db), uri=True) as cx:
        rows = cx.execute(
            "SELECT name, document_id FROM documents WHERE tenant_id=? AND sandbox=? "
            "AND is_anchor=0 ORDER BY name", (tenant, SANDBOX)).fetchall()
    return {str(name): str(document_id).rsplit(".", 1)[-1] for name, document_id in rows}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--db", required=True, type=Path)
    parser.add_argument("--tenant", default="fnd")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(argv)
    if not args.db.exists():
        print(f"no store at {args.db}", file=sys.stderr)
        return 2
    library = read_library(args.db, tenant=args.tenant)
    if not library:
        print("the store holds no archetype library; nothing to lock", file=sys.stderr)
        return 1
    payload = {
        "schema": "micyte.archetypes.lock.v1",
        "taken_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "sandbox": SANDBOX,
        "count": len(library),
        "archetypes": dict(sorted(library.items())),
    }
    args.out.write_text(json.dumps(payload, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    print(f"{len(library)} archetypes locked into {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
