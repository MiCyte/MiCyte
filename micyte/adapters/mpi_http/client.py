"""A party's side of MPI over HTTP: post a call, read its answer.

    client = Client("http://127.0.0.1:6200", token, authorize=authorize)
    client = Client("http://127.0.0.1:6200", signer, authorize=authorize)

``token`` is a seat's token, or a signer (``micyte.adapters.ed25519.SeatSigner``: anything
with ``authorization(content_type, body)``) that signs each call with the seat's own key.
The signature is made after the call is authorized and over the very bytes sent.
    client.frame(call)      as a packed frame (what a module sends)
    client.call(call)       as JSON (what a script sends)

Both return the :class:`~micyte.core.mpi.Answer`. ``sent`` and ``received`` hold the last
exchange's bytes, for a caller that wants to show them. The standard library only.

**Every send is authorized first.** ``authorize(operation)`` is called with the call's verb
before anything leaves this process, and a refusal there (it raises) is a call that was
never sent. It is the egress question of ``micyte.ports.external_call_policy``: whoever
builds a client says who is calling and what they may send; the client holds no default.

**The token goes to this machine and nowhere else.** The binding is for one machine, so a
URL that names another host is refused before anything is sent; the request goes straight
to the host, through no proxy the environment names; and a redirect is not followed. Each
of those would otherwise carry the token off the machine.
"""

from __future__ import annotations

import ipaddress
import json
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Sequence
from typing import Any

from micyte.core.mpi import (
    Answer,
    Call,
    answer_from_json,
    call_to_json,
    decode_answer,
    encode_call,
    pack,
    unpack,
)

from . import FRAME_TYPE, JSON_TYPE, MPI_ROUTE


class TransportError(RuntimeError):
    """The host did not answer the call: it refused the request, or was not there."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: object, **kwargs: object) -> None:
        return None


def on_this_machine(url: str) -> bool:
    """Whether ``url`` is an http(s) address of the loopback interface."""
    try:
        parts = urllib.parse.urlsplit(url)
        host = parts.hostname or ""
    except ValueError:
        return False
    if parts.scheme not in ("http", "https"):
        return False
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


class Client:
    def __init__(self, url: str, token: Any, *, authorize: Callable[[str], None],
                 timeout: float = 10.0) -> None:
        if not callable(authorize):
            raise TypeError("Client requires an authorize(operation) callable")
        if not on_this_machine(url):
            raise TransportError(f"{url} is not this machine; a seat's token is sent only to "
                                 "a host on the loopback address")
        self.url = url.rstrip("/") + MPI_ROUTE
        self._token = token
        self._authorize = authorize
        self.timeout = timeout
        self.sent = b""
        self.received = b""

    def _post(self, operation: str, body: bytes, content_type: str) -> bytes:
        self._authorize(operation)
        signs = getattr(self._token, "authorization", None)
        said = signs(content_type, body) if callable(signs) else f"Bearer {self._token}"
        request = urllib.request.Request(
            self.url, data=body, method="POST",
            headers={"Content-Type": content_type, "Authorization": said})
        # No proxy the environment names, and no redirect: see the module's docstring.
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
        self.sent, self.received = body, b""
        try:
            with opener.open(request, timeout=self.timeout) as response:
                self.received = response.read()
        except urllib.error.HTTPError as exc:
            said = exc.read().decode("utf-8", "replace").strip()
            raise TransportError(f"{exc.code}: {said or exc.reason}") from None
        except (urllib.error.URLError, OSError) as exc:
            raise TransportError(f"{self.url}: {getattr(exc, 'reason', exc)}") from None
        return self.received

    def frame(self, call: Call, *, active_set: Sequence[str] | None = None) -> Answer:
        """Send ``call`` as a packed frame. With ``active_set`` the frame writes no table
        and indexes that one: the active set of its layer in the document the host holds,
        which a party that defined the document knows."""
        return decode_answer(unpack(self._post(
            call.verb, pack(encode_call(call, active_set=active_set)), FRAME_TYPE)))

    def call(self, call: Call) -> Answer:
        """Send ``call`` in the JSON spelling."""
        body = json.dumps(call_to_json(call)).encode("utf-8")
        return answer_from_json(self._post(call.verb, body, JSON_TYPE).decode("utf-8"))


__all__ = ["Client", "TransportError", "on_this_machine"]
