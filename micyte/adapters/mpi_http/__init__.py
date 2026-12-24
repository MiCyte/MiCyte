"""MPI over HTTP on one machine: the local host's transport binding.

MPI v0 specifies no binding; a binding says four things
(``docs/standards/mpi/frame.md`` §12). This one says:

1. **Who the sender is.** ``Authorization: Bearer <token>``: the token of a seat
   (``micyte.adapters.local_policy``); or ``Authorization: MPI-Seat …``: the call signed
   by the seat's own key (``micyte.core.mpi.seat_proof``), checked against the public
   half the host admitted. A request that proves no seat is answered ``401`` and reaches
   no call; a signed one at a host that cannot check a signature is answered ``503``,
   because that is not the same as a signature that is wrong. The instance itself does
   not call over HTTP.
2. **Which answer belongs to which call.** The response to the request.
3. **How a long frame is carried.** As the request's body, whole; at most 64 KiB.
4. **A bus with no keys.** Not this binding: every sender here is keyed. A manager relays
   for the modules beneath it with the call's actor field.

A call is posted in either spelling and answered in the same one:

    Content-Type: application/json           the JSON spelling; a JSON answer
    Content-Type: application/octet-stream   a packed frame; a packed answer

**Loopback only.** A host MUST NOT take calls from beyond itself over this binding, and
four refusals hold it to that. Each is answered ``403``, before a token is looked at:

- a request from an address that is not the loopback interface;
- a request a proxy passed on (it carries a header a proxy adds), because the address such
  a request arrives from is the proxy's and says nothing about where it began;
- a request whose ``Host`` does not name this machine, which is what a page on another
  site sends after it has re-pointed its own name at the loopback address;
- a request a browser sends from another origin.

``answer`` is the whole binding as one function of the request's parts, so a host built on
any framework serves it, and it can be tested with none.

**The instance's own page.** The page a local host serves asks for named actions
(``rename_node``, ``create_document``; ``micyte.engine.actions``) as the instance.
``answer_action`` is that binding, and it says the same four things:

1. **Who the sender is.** The instance, when the request carries the key the host made
   when it started (``micyte.adapters.local_policy.InstanceSession``) as the password of
   ``Authorization: Basic``; the user name is not read. A request without it is answered
   ``401`` with a challenge and reaches no action: a browser then asks for the key once and
   sends it with each later request.
2. **Which answer belongs to which action.** The response to the request.
3. **How a long body is carried.** Whole; at most 12 MiB, because a file a page keeps
   travels in the body.
4. **A bus with no keys.** Not this binding.

The same four refusals come first, before the key is looked at. An action is posted as
JSON and is answered in JSON, refusals included, because a page reads the answer.

Why a password a browser asks for, and not a cookie or a key in the page's address: a
browser keeps what it was given for one origin, and an origin includes the port. A cookie
is kept for an address whatever the port, so every other program serving a page on this
machine's loopback address would be sent it. And a browser sends what it was given with
any request to that origin, wherever the request was written, which is why the fourth
refusal and the JSON type are checked first: a page from another site cannot post JSON
here, and says where it is from when it tries.
"""

from __future__ import annotations

import base64
import ipaddress
import json
import logging
import urllib.parse
from collections.abc import Iterable
from typing import Any

from micyte.core.crypto.signature import SignatureVerifierUnavailable
from micyte.core.mpi import (
    DONE,
    LATER,
    MALFORMED,
    REFUSED,
    UNKNOWN_BASE,
    UNKNOWN_NODE,
    Answer,
    MpiFormatError,
    answer_to_json,
    call_from_json,
    encode_answer,
    pack,
    seat_proof,
    unpack,
)

#: Where a host answers MPI calls.
MPI_ROUTE = "/__instance/mpi"

JSON_TYPE = "application/json"
FRAME_TYPE = "application/octet-stream"
BODY_MAX = 64 * 1024
#: The most one action's body may be: a file a page keeps travels in it.
ACTION_BODY_MAX = 12 * 1024 * 1024

#: Headers a proxy adds to a request it passes on.
FORWARDING_HEADERS = frozenset({"forwarded", "via", "x-forwarded-for", "x-forwarded-host",
                                "x-forwarded-proto", "x-real-ip"})

Response = tuple[int, str, bytes]


def _plain(status: int, text: str) -> Response:
    return status, "text/plain; charset=utf-8", (text + "\n").encode("utf-8")


def _loopback(peer: str) -> bool:
    try:
        return ipaddress.ip_address(str(peer or "").strip()).is_loopback
    except ValueError:
        return False


def passed_on(header_names: Iterable[str]) -> bool:
    """Whether a request carrying these header names was passed on by a proxy."""
    return any(str(name).strip().lower() in FORWARDING_HEADERS for name in header_names)


#: What a request is answered when its ``Host`` does not name this machine.
NOT_THIS_MACHINE = "this host is called as localhost or a loopback address"


def names_this_machine(host: str) -> bool:
    """Whether a ``Host`` header names this machine: ``localhost`` or a loopback address,
    with or without a port."""
    try:
        name = urllib.parse.urlsplit(f"//{str(host or '').strip()}").hostname or ""
    except ValueError:
        return False
    return name == "localhost" or _loopback(name)


def from_elsewhere(*, peer: str, host: str, forwarded: bool, origin: str = "",
                   what: str = "this") -> str:
    """Why a request is not one this machine sent itself, as a sentence; ``""`` when it
    is. The four refusals of this module's docstring, in their order. None of the first
    three has a default: a host that left one out would answer what this binding refuses.
    ``what`` names what was asked for, in the first sentence."""
    if not _loopback(peer) or forwarded:
        return f"{what} is answered on this machine only"
    if not names_this_machine(host):
        return NOT_THIS_MACHINE
    if origin and origin not in (f"http://{host}", f"https://{host}"):
        return "a page from another origin does not call this instance"
    return ""


def basic_password(authorization: str) -> str:
    """The password of an ``Authorization: Basic …`` header, or ``""``. The user name is
    whatever the browser was given and is not read."""
    scheme, _, packed = str(authorization or "").strip().partition(" ")
    if scheme.lower() != "basic":
        return ""
    try:
        said = base64.b64decode(packed.strip(), validate=True).decode("utf-8")
    except (ValueError, UnicodeDecodeError):
        return ""
    return said.partition(":")[2]


def bearer(authorization: str) -> str:
    """The token of an ``Authorization: Bearer …`` header, or ``""``."""
    scheme, _, token = str(authorization or "").strip().partition(" ")
    return token.strip() if scheme.lower() == "bearer" else ""


def _proved(door: Any, *, authorization: str, body: bytes, content_type: str) -> Any:
    """The seat a request proves, by its token or by its signature, or ``None``. A header
    that names the signed scheme is judged as that and nothing else."""
    scheme = str(authorization or "").strip().partition(" ")[0].lower()
    if scheme == seat_proof.AUTH_SCHEME.lower():
        prove_signed = getattr(door, "prove_signed", None)
        if prove_signed is None:
            return None
        return prove_signed(authorization, body=body, content_type=content_type)
    return door.prove(bearer(authorization))


def answer(engine: Any, door: Any, *, body: bytes, content_type: str, authorization: str,
           peer: str, host: str, forwarded: bool, origin: str = "") -> Response:
    """The response to one posted call: ``(status, content type, body)``.

    ``door`` proves the sender and gives the grants (``prove(token)``, ``grants``).
    ``peer`` is the address the request came from; ``host`` and ``origin`` are the
    request's headers of those names; ``forwarded`` is :func:`passed_on` of the request's
    header names. ``host`` and ``forwarded`` have no default: a host that left one out
    would answer what this binding refuses."""
    elsewhere = from_elsewhere(peer=peer, host=host, forwarded=forwarded, origin=origin,
                               what="MPI")
    if elsewhere:
        return _plain(403, elsewhere)
    kind = str(content_type or "").split(";", 1)[0].strip().lower()
    if kind not in (JSON_TYPE, FRAME_TYPE):
        return _plain(415, f"post a call as {JSON_TYPE} or a packed frame as {FRAME_TYPE}")
    if len(body) > BODY_MAX:
        return _plain(413, f"a call is at most {BODY_MAX} bytes here")
    try:
        sender = _proved(door, authorization=authorization, body=body, content_type=kind)
    except SignatureVerifierUnavailable:
        return _plain(503, "this host cannot check a seat's signature")
    if sender is None:
        return _plain(401, "no seat is proved by this request")

    if kind == JSON_TYPE:
        try:
            call = call_from_json(body.decode("utf-8"))
        except (MpiFormatError, UnicodeDecodeError):
            said = Answer(MALFORMED)
        else:
            said = engine.call(call, sender=sender, grants=door.grants)
        return 200, JSON_TYPE, json.dumps(answer_to_json(said)).encode("utf-8")
    try:
        bits = unpack(body)
    except MpiFormatError:
        said = Answer(MALFORMED)
    else:
        said = engine.call_frame(bits, sender=sender, grants=door.grants)
    return 200, FRAME_TYPE, pack(encode_answer(said))


def _said(status: int, sentence: str) -> Response:
    return status, JSON_TYPE, json.dumps({"ok": False, "error": sentence}).encode("utf-8")


#: What a browser is asked for when a request does not carry the instance's key.
CHALLENGE = 'Basic realm="MiCyte: the key this host printed when it started", charset="UTF-8"'
#: What a page is told then.
NO_KEY = ("this page has not been given the instance's key, so it only reads. When the "
          "browser asks, the password is the key the host printed when it started")
#: And when the host made no key at all.
NO_KEY_MADE = "this host was started without a key for its page, so the page only reads"

#: The response status for each thing the door says of an action that was not performed.
_NOT_PERFORMED = {REFUSED: 403, UNKNOWN_NODE: 404, UNKNOWN_BASE: 409, MALFORMED: 400, LATER: 409}


def answer_action(engine: Any, session: Any, *, action: str, body: bytes, content_type: str,
                  authorization: str, peer: str, host: str, forwarded: bool,
                  origin: str = "", glyph_owner: str = "") -> Response:
    """The response to one named action a page posted: ``(status, content type, body)``.

    ``session`` proves the instance and gives the grants (``prove(key)``, ``grants``);
    ``authorization`` is the request's header of that name. ``peer``, ``host``,
    ``forwarded`` and ``origin`` are as :func:`answer` takes them. An action that was
    performed is answered with the verb's own answer: ``200`` when it says ``ok``, ``400``
    when it says why not. A host sends :data:`CHALLENGE` with a ``401``."""
    from micyte.engine import actions
    from micyte.engine.calls import UNWRITABLE

    elsewhere = from_elsewhere(peer=peer, host=host, forwarded=forwarded, origin=origin,
                               what="an action")
    if elsewhere:
        return _said(403, elsewhere)
    if actions.get(action) is None:
        # Said before the key is asked for: which actions are performed here is no secret,
        # and a browser must not ask its user for a key over something no key would do.
        return _said(404, f"this host does not perform {action}")
    if str(content_type or "").split(";", 1)[0].strip().lower() != JSON_TYPE:
        return _said(415, f"post an action as {JSON_TYPE}")
    if len(body) > ACTION_BODY_MAX:
        return _said(413, f"an action is at most {ACTION_BODY_MAX} bytes here")
    sender = session.prove(basic_password(authorization))
    if sender is None:
        return _said(401, NO_KEY if getattr(session, "issued", True) else NO_KEY_MADE)
    try:
        posted = json.loads(body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        posted = None
    if not isinstance(posted, dict):
        return _said(400, "an action is posted as one JSON object")
    try:
        said = engine.act(action, posted, sender=sender, grants=session.grants,
                          glyph_owner=glyph_owner)
    except Exception as exc:
        # Whatever a verb raises is answered in the page's own terms; the page is the
        # instance's, so the reason is its to read. The host's log keeps where it came from.
        logging.getLogger(__name__).exception("the action %s could not be performed", action)
        return _said(500, f"{action} could not be performed ({type(exc).__name__}: {exc})")
    if said.status == DONE:
        answered = said.answer if isinstance(said.answer, dict) else {"ok": False,
                                                                      "error": "no answer"}
        return (200 if answered.get("ok") else 400), JSON_TYPE, json.dumps(
            answered, default=str).encode("utf-8")
    if said.status == UNWRITABLE:
        return _said(409, said.said)
    return _said(_NOT_PERFORMED.get(said.status, 400),
                 said.said or "the instance does not grant this")


__all__ = ["ACTION_BODY_MAX", "BODY_MAX", "CHALLENGE", "FORWARDING_HEADERS", "FRAME_TYPE",
           "JSON_TYPE", "MPI_ROUTE", "NO_KEY", "NO_KEY_MADE", "NOT_THIS_MACHINE", "answer", "answer_action",
           "basic_password", "bearer", "from_elsewhere", "names_this_machine", "passed_on"]
