"""MPI for anybody: the open binding of a channel.

An open channel is read by parties its instance has never met. MPI v0 specifies no
binding; a binding says four things (``docs/standards/mpi/frame.md`` §12). This one says:

1. **Who the sender is.** Nobody is asked, and nobody is believed. Every request is
   answered as ONE seat: the party the instance seated in the channel's sandbox to stand
   for the public (``micyte.engine.provision.enrol``). The host names that seat; no
   request can. It is on the instance's tree like any other party, so the instance sees
   it there, and retiring it closes the channel.
2. **Which answer belongs to which call.** The response to the request.
3. **How a long frame is carried.** As the request's body, whole; at most 64 KiB.
4. **A bus with no keys.** This is one. So what crosses it is only what the instance has
   offered to everybody, and nothing is written through it.

**Read, and only what is offered.** A call that is not a ``read`` is answered *refused*
here, before the door is asked. A read goes through the call door
(``micyte.engine.calls``) like any other, as the public's seat, and the grants the door is
handed are not the seat's defaults: they are
:func:`micyte.engine.marketplace.open_grants`, which grants reading the files the seat's
sandbox has offered and nothing else. The sandbox's tree, its anchor, its documents, the
seat's own document, every node and every other sandbox are refused, and an answer does
not say which of them exist. A host does not hand this binding grants of its own: a host
that wants the public to read more writes a binding that says so.

**One run of pieces at a time.** A read names at most :data:`RUN_MAX` datums, which is the
run a taker asks for (``micyte.engine.marketplace.RUN``). A longer one is refused before
the door is asked: a request of a few bytes does not buy a whole file in one answer.

A call is posted in either spelling and answered in the same one:

    Content-Type: application/json           the JSON spelling; a JSON answer
    Content-Type: application/octet-stream   a packed frame; a packed answer

:func:`answer` is the whole binding as one function of the request's parts, so a host built
on any framework serves it, and it can be tested with none. It looks at no address, no
``Host`` and no ``Origin``: it is for anybody. It also sends nothing that lets a page on
another site read the answer in a browser; a host that adds such a header has decided that
for itself.

**What a host owes it.** How often one address may ask is the host's to limit. Each read of
a file re-reads the file, so a host that serves this to the internet puts a limit in front
of it.

    public_seat(engine, sandbox)                       the seat a sandbox keeps for the public
    answer(engine, seat=…, body=…, content_type=…)     the response to one posted call
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from typing import Any

from micyte.adapters.mpi_http import BODY_MAX, FRAME_TYPE, JSON_TYPE, Response
from micyte.core import msl
from micyte.core.mpi import (
    MALFORMED,
    REFUSED,
    Answer,
    MpiFormatError,
    answer_to_json,
    call_from_json,
    encode_answer,
    pack,
    read_head,
    unpack,
)
from micyte.domains import system_tree
from micyte.domains.system_tree import resolve as _resolving
from micyte.domains.system_tree.tree import ROOT, SystemTreeError
from micyte.engine import marketplace
from micyte.engine.calls import Sender

#: The document a channel's public seat is seated at, unless the host names another.
PUBLIC = "public"
#: The most datums one read names here.
RUN_MAX = marketplace.RUN


def public_seat(engine: Any, sandbox: str, *, name: str = PUBLIC,
                msn_id: str = "") -> tuple[int, ...] | None:
    """The seat ``sandbox`` keeps for the public: the party seated at its document called
    ``name``, while that seat is live. ``None`` when there is none, which is a channel
    that is not open."""
    try:
        tree = system_tree.load(engine.store, msl.load_base(), msn_id=msn_id).tree
    except (system_tree.NoSystemTree, SystemTreeError):
        return None
    # Each is found by name, so each is live: a retired sandbox or document is not found.
    box = _resolving.named(tree, ROOT, str(sandbox or ""))
    source = _resolving.named(tree, box.path, str(name or "")) if box is not None else None
    if source is None or tree.seat(source.path) is None:
        return None
    return tuple(source.path)


def _plain(status: int, text: str) -> Response:
    return status, "text/plain; charset=utf-8", (text + "\n").encode("utf-8")


def _asked_as_the_public_may(verb: str, target: Any) -> bool:
    """Whether a call is one this binding puts to the door at all: a read of no more than
    one run. What it may read is the door's to decide."""
    return verb == "read" and int(getattr(target, "count", 1) or 1) <= RUN_MAX


def answer(engine: Any, *, seat: Iterable[int], body: bytes, content_type: str) -> Response:
    """The response to one posted call: ``(status, content type, body)``.

    ``seat`` is the public's seat in the channel the request was sent to, as the host
    found it (:func:`public_seat`). It has no default: a host that left it out would be
    answering as somebody."""
    kind = str(content_type or "").split(";", 1)[0].strip().lower()
    if kind not in (JSON_TYPE, FRAME_TYPE):
        return _plain(415, f"post a call as {JSON_TYPE} or a packed frame as {FRAME_TYPE}")
    if len(body) > BODY_MAX:
        return _plain(413, f"a call is at most {BODY_MAX} bytes here")
    sender = Sender(tuple(seat))

    def offered(held: Any, who: tuple[int, ...]) -> tuple[Any, ...]:
        return marketplace.open_grants(engine.store, held, who)

    if kind == JSON_TYPE:
        try:
            call = call_from_json(body.decode("utf-8"))
        except (MpiFormatError, UnicodeDecodeError):
            said = Answer(MALFORMED)
        else:
            said = (engine.call(call, sender=sender, grants=offered)
                    if _asked_as_the_public_may(call.verb, call.target) else Answer(REFUSED))
        return 200, JSON_TYPE, json.dumps(answer_to_json(said)).encode("utf-8")
    try:
        bits = unpack(body)
        head = read_head(bits)
    except MpiFormatError:
        said = Answer(MALFORMED)
    else:
        said = (engine.call_frame(bits, sender=sender, grants=offered)
                if _asked_as_the_public_may(head.verb, head.target) else Answer(REFUSED))
    return 200, FRAME_TYPE, pack(encode_answer(said))


__all__ = ["BODY_MAX", "FRAME_TYPE", "JSON_TYPE", "PUBLIC", "RUN_MAX", "Response", "answer",
           "public_seat"]
