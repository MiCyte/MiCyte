"""``python -m micyte.core.mpi demo``: the worked example of the specification.

Prints what a thermometer says in its whole life (its profile once, its log once a month,
then readings), each frame with its size, its packed bytes and the call it says. The frames
are the ones the test vectors hold (``docs/standards/mpi/vectors/frames.json``), made by the
same list, so this cannot say something the vectors do not.

Nothing is sent and nothing is stored: this package is the codec, and holds no instance.
"""

from __future__ import annotations

import argparse
import json
import sys

from .call import call_to_json
from .frame import call_fields, pack
from .vectors import conversation


def demo(*, fields: bool = False) -> int:
    print("MPI v0: what a thermometer says in its whole life (every address is invented)\n")
    for case in conversation():
        parts = call_fields(case.call, active_set=case.active_set)
        bits = "".join(part for _, part in parts)
        packed = pack(bits)
        print(f"{case.name}: {len(bits)} bits, {len(packed)} bytes  {packed.hex()}")
        print(f"  {case.note}")
        print(f"  {json.dumps(call_to_json(case.call), ensure_ascii=False)}")
        if case.active_set is not None:
            print(f"  read with the receiver's active set {list(case.active_set)}")
        if fields:
            for label, part in parts:
                print(f"    {part}  {label}")
        print()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m micyte.core.mpi",
                                     description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    show = commands.add_parser("demo", help="print the thermometer's frames")
    show.add_argument("--fields", action="store_true", help="each frame field by field")
    args = parser.parse_args(argv)
    return demo(fields=args.fields)


if __name__ == "__main__":
    sys.exit(main())
