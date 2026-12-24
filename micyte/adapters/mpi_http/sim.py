"""A simulated thermometer: the worked example of ``docs/standards/mpi/frame.md`` §11,
sent to a host that is running.

    python -m micyte.adapters.mpi_http.sim --card thermometer.card

It says what a module says in its whole life, and prints each frame as the bytes it sent:

1. its **profile**: who it is, and which library version it speaks;
2. its **log**: a run of blank entries, each a moment and a temperature;
3. **readings**, each into the first blank entry, without naming an address.

The card is the seat card ``python -m micyte.ui enrol`` wrote: the module's node, its
token, the library it cites. The token is read from the card and never from the command
line. ``--json`` sends the same calls in the JSON spelling.

Where a moment and a temperature sit is read from the base this package ships, which is
the library the card must cite: a real module has those two addresses compiled in.

What it may send is stated before it sends anything: the seat its card names may read,
write and edit over MPI, through that card, and nothing else. Each call is judged against
that by ``micyte.ports.external_call_policy`` before it leaves this process.
"""

from __future__ import annotations

import argparse
import math
import sys
import time

from micyte.core import msl
from micyte.core.mpi import (
    DONE,
    FULL_OR_OCCUPIED,
    STATUS_NAMES,
    Answer,
    Call,
    Datum,
    Profile,
    Target,
    check_of,
)
from micyte.core.mpi.call import parse_address

from .card import CardError, card_authorizer, credential, read_card
from .client import Client, TransportError

#: Where the module keeps its log in its own document: layer 4, two values an entry.
LOG = "4-2"

#: What a thermometer says: it never deletes.
VERBS = frozenset({"read", "write", "edit"})


def _said(answer: Answer) -> str:
    name = STATUS_NAMES[answer.status] if answer.status < len(STATUS_NAMES) else "?"
    return f"{answer.status} {name}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m micyte.adapters.mpi_http.sim",
                                     description="A simulated thermometer, calling a local host.")
    parser.add_argument("--card", required=True, help="the seat card enrol wrote")
    parser.add_argument("--url", default="http://127.0.0.1:6200", help="the local host")
    parser.add_argument("--title", default="Thermometer")
    parser.add_argument("--entries", type=int, default=4320,
                        help="blank entries in the log (a month at one every ten minutes)")
    parser.add_argument("--readings", type=int, default=6, help="readings to send")
    parser.add_argument("--start", type=int, default=0, help="the first reading's moment "
                        "(seconds since 1970 UTC); now when absent")
    parser.add_argument("--step", type=int, default=600, help="seconds between readings")
    parser.add_argument("--json", action="store_true", help="send the JSON spelling")
    args = parser.parse_args(argv)
    if args.entries < 2 or args.readings < 0:
        parser.error("--entries is 2 or more, --readings 0 or more")

    try:
        card = read_card(args.card)
    except CardError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    base = msl.load_base()
    if check_of(msl.version_hash(base)) != card.library.check:
        print("the card cites another library version than the base this simulator ships; "
              "it would name the wrong fields", file=sys.stderr)
        return 2
    moment, temperature = base.field("instant"), base.field("temperature")
    table = sorted((moment, temperature), key=parse_address)
    blank = Datum(tuples=((moment, ""), (temperature, "")))
    try:
        client = Client(args.url, credential(card), authorize=card_authorizer(card, VERBS))
    except TransportError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    def send(name: str, call: Call, *, indexed: bool = False) -> Answer:
        if args.json:
            answer = client.call(call)
        else:
            answer = client.frame(call, active_set=table if indexed else None)
        shown = client.sent.decode("utf-8") if args.json else client.sent.hex()
        if len(shown) > 72:
            shown = shown[:69] + "..."
        print(f"{name:<22} {len(client.sent):>4} B  {shown:<72}  {_said(answer)}")
        return answer

    failed = 0
    try:
        failed += send("profile", Call("write", Target(), None,
                                       Profile(card.library, 0, args.title))).status != DONE
        defined = send("define-log", Call("write", Target(None, "run", f"{LOG}-1", args.entries),
                                          None, blank))
        if defined.status == FULL_OR_OCCUPIED:
            print("                       (the log is already there; carrying on)")
        elif defined.status != DONE:
            failed += 1
        first = send("read-cursor", Call("read", Target(None, "cursor")))
        start = args.start or int(time.time())
        sent = 0
        for i in range(args.readings):
            kelvin = 29315 + round(150 * math.sin(i / 3))
            answer = send("reading-at-cursor", Call(
                "edit", Target(None, "cursor"), None,
                Datum(tuples=((moment, start + i * args.step), (temperature, kelvin)))),
                indexed=True)
            if answer.status == FULL_OR_OCCUPIED:
                print("                       (the log is full; a module writes its next run)")
                break
            failed += answer.status != DONE
            sent += 1
        if sent and first.status == DONE and first.target is not None:
            show = min(sent, 3)
            where = Target(None, "run", first.target.address, show) if show > 1 \
                else Target(None, "one", first.target.address)
            back = send("read-back", Call("read", where))
            for offset, datum in enumerate(back.datums):
                layer, group, iteration = parse_address(first.target.address)
                (_, at), (_, value) = datum.tuples
                print(f"                       {layer}-{group}-{iteration + offset}: "
                      f"moment {at}, {value / 100:.2f} K")
    except TransportError as exc:
        print(f"no answer to the call: {exc}", file=sys.stderr)
        return 2
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
