"""``python -m micyte.adapters.manager --card <its card> --to <the instance>``: a manager.

Answers its modules on this machine at ``POST /__instance/mpi`` (``--port``, default 6300),
keeps their calls in a queue beside its card (``<card>.queue.sqlite3``, or ``--queue``) and
forwards them to the instance's door at ``--to`` (default ``http://127.0.0.1:6200``), in the
order they came, trying again with a growing wait while the instance is not there. See
``micyte.adapters.manager``. The standard library only: no web framework is needed.

What it may forward is stated before it forwards anything: the seat its card names may
send the four verbs over MPI, for its modules, and nothing else.
"""

from __future__ import annotations

import argparse
import http.server
import sys
import threading
from pathlib import Path

from micyte.adapters.mpi_http import MPI_ROUTE, passed_on
from micyte.adapters.mpi_http.card import CardError, card_authorizer, read_card
from micyte.adapters.mpi_http.client import TransportError
from micyte.core.mpi import VERBS, MpiFormatError

from . import Manager, Queue


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m micyte.adapters.manager",
                                     description=__doc__.splitlines()[0])
    parser.add_argument("--card", required=True, type=Path, help="the manager's seat card")
    parser.add_argument("--to", default="http://127.0.0.1:6200", help="the instance's host")
    parser.add_argument("--port", type=int, default=6300, help="where its modules reach it")
    parser.add_argument("--queue", type=Path, help="the queue's file (default: beside the card)")
    args = parser.parse_args(argv)
    try:
        card = read_card(args.card)
        queue = Queue(args.queue or args.card.with_name(args.card.name + ".queue.sqlite3"))
        manager = Manager(card.node, queue, args.to,
                          authorize=card_authorizer(card, VERBS))
    except (CardError, MpiFormatError, TransportError, ValueError, OSError) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 1

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self) -> None:  # the standard library's name
            if self.path.split("?", 1)[0] != MPI_ROUTE:
                self.send_error(404)
                return
            length = self.headers.get("Content-Length")
            if length is None:
                self.send_error(411)
                return
            size = int(length) if length.isdigit() else -1
            if size < 0 or size > 64 * 1024:
                self.send_error(413)
                return
            status, kind, out = manager.answer(
                body=self.rfile.read(size), content_type=self.headers.get("Content-Type", ""),
                authorization=self.headers.get("Authorization", ""),
                peer=self.client_address[0], host=self.headers.get("Host", ""),
                forwarded=passed_on(self.headers.keys()), origin=self.headers.get("Origin", ""))
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)

        def log_message(self, *args: object) -> None:
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    stop = threading.Event()
    forwarder = threading.Thread(target=manager.keep_forwarding, args=(stop,), daemon=True)
    forwarder.start()
    port = server.server_address[1]
    print(f"the manager at {'-'.join(map(str, card.node))} takes its modules' calls at "
          f"http://127.0.0.1:{port}{MPI_ROUTE} and forwards them to {args.to}", flush=True)
    print(f"  {queue.waiting()} call(s) waiting in {queue.path}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        server.server_close()
        forwarder.join(timeout=5)
        queue.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
