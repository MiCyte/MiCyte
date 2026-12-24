"""A taker's side of the open binding: post a read, get its answer.

    client = OpenClient("https://host.example/…", authorize=authorize)
    client.frame(call)      as a packed frame
    client.call(call)       as JSON
    client.read(call)       a packed frame's answer, or None when the host gave none

``read`` is what :func:`micyte.engine.marketplace.take` is handed: a host that is not
there, or answers something that is not an answer, is a call that was not answered, and
``said`` keeps why. ``frame`` and ``call`` raise instead. The standard library only.

**Every send is authorized first.** ``authorize(operation)`` is called with the call's verb
before anything leaves this process, and a refusal there (it raises) is a call that was
never sent. It is the egress question of ``micyte.ports.external_call_policy``: whoever
builds a client says what may be sent and to whom; the client holds no default.

**It carries nothing of its instance.** No token, no cookie, no name: the open binding asks
who nobody is. So the address may be any host's, over ``https``; plain ``http`` is taken
only for this machine's own loopback address, where a test serves one.

**What a host answers is bounded and not followed.** A redirect is not followed: the
address a taker was given is the one it asks. The request goes straight to the host,
through no proxy the environment names. An answer longer than ``most`` bytes is not read
to its end and is no answer: one run of an app's pieces is far below it.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable

from micyte.adapters.mpi_http import FRAME_TYPE, JSON_TYPE
from micyte.adapters.mpi_http.client import TransportError, _NoRedirect, on_this_machine
from micyte.core.mpi import (
    Answer,
    Call,
    MpiFormatError,
    answer_from_json,
    call_to_json,
    decode_answer,
    encode_call,
    pack,
    unpack,
)

#: The most of one answer a client reads.
ANSWER_MAX = 4 * 1024 * 1024


def reachable(url: str) -> bool:
    """Whether ``url`` is an address this client sends to: ``https`` anywhere, or ``http``
    on this machine's loopback address."""
    try:
        parts = urllib.parse.urlsplit(url)
        host = parts.hostname or ""
    except ValueError:
        return False
    if parts.username or parts.password or not host:
        return False
    return parts.scheme == "https" or (parts.scheme == "http" and on_this_machine(url))


class OpenClient:
    def __init__(self, url: str, *, authorize: Callable[[str], None], timeout: float = 10.0,
                 most: int = ANSWER_MAX) -> None:
        if not callable(authorize):
            raise TypeError("OpenClient requires an authorize(operation) callable")
        if not reachable(url):
            raise TransportError(f"{url} is not an https address (or this machine's own); "
                                 "a call is not sent there")
        self.url = url
        self._authorize = authorize
        self.timeout = timeout
        self.most = int(most)
        self.sent = b""
        self.received = b""
        #: Why the last :meth:`read` gave no answer; empty when it gave one.
        self.said = ""

    def _post(self, operation: str, body: bytes, content_type: str) -> bytes:
        self._authorize(operation)
        request = urllib.request.Request(self.url, data=body, method="POST",
                                         headers={"Content-Type": content_type})
        # No proxy the environment names, and no redirect: see the module's docstring.
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
        self.sent, self.received = body, b""
        try:
            with opener.open(request, timeout=self.timeout) as response:
                received = response.read(self.most + 1)
        except urllib.error.HTTPError as exc:
            said = exc.read(512).decode("utf-8", "replace").strip()
            raise TransportError(f"{exc.code}: {said or exc.reason}") from None
        except (urllib.error.URLError, OSError) as exc:
            raise TransportError(f"{self.url}: {getattr(exc, 'reason', exc)}") from None
        if len(received) > self.most:
            raise TransportError(f"{self.url} answered more than {self.most} bytes")
        self.received = received
        return received

    def frame(self, call: Call) -> Answer:
        """Send ``call`` as a packed frame that writes its own table."""
        return decode_answer(unpack(self._post(call.verb, pack(encode_call(call)), FRAME_TYPE)))

    def call(self, call: Call) -> Answer:
        """Send ``call`` in the JSON spelling."""
        body = json.dumps(call_to_json(call)).encode("utf-8")
        return answer_from_json(self._post(call.verb, body, JSON_TYPE).decode("utf-8"))

    def read(self, call: Call) -> Answer | None:
        """The answer to ``call``, or ``None`` when the host gave none: it was not there,
        refused the request, or answered what is not an answer. ``said`` keeps why."""
        self.said = ""
        try:
            return self.frame(call)
        except (TransportError, MpiFormatError, UnicodeDecodeError) as exc:
            self.said = str(exc)
            return None


__all__ = ["ANSWER_MAX", "OpenClient", "TransportError", "reachable"]
