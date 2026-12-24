"""What a seat signs when it proves itself by its own key, and how a request carries it.

``docs/standards/mpi/frame.md`` §12. An MPI call never says who sent it; the binding proves
that. A seat may prove itself with a token, or with a signature made by its own Ed25519
key: the method instances already use with each other, with the seat's node in place of
an instance's msn. The host checks a signature against the public half it recorded when it
admitted the key, never against a key the request carries: a request that carried its own
key would be vouching for itself.

The signed message is seven lines, each ``name:value``::

    micyte.mpi.seat.v1
    door:<the door's id>          which host this call is for
    seat:<the seat's node>        who signs, by its lcl_id (1-4-2-1)
    gen:<the key's generation>    which of the seat's keys
    n:<counter>                   above every number the door has accepted from this seat
    type:<content type>           the call's spelling
    body:<SHA-256 of the body>    the call itself

The door's id is a random value the host mints and tells a seat with its key, so a call
signed for one host is nothing at another. The counter takes the place of a clock: a device
may have none, and a manager may forward a queue of calls long after they were signed. The
body's hash ties the signature to this call and no other.

The request carries it in one header::

    Authorization: MPI-Seat seat=1-4-2-1, gen=1, n=17, sig=<the signature, base64url>

Pure: no key, no clock, no file. Checking is the host's (``micyte.adapters.local_policy``),
signing the seat's (``micyte.adapters.ed25519``).
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import re
from collections.abc import Iterable
from dataclasses import dataclass

from .paths import MpiFormatError, format_path, kind_of, parse_path
from .paths import node as check_node

#: The first line of every signed message, and the version of this format.
SCHEME = "micyte.mpi.seat.v1"

#: The ``Authorization`` scheme a signed request names.
AUTH_SCHEME = "MPI-Seat"

#: An Ed25519 signature is 64 bytes; a public key 32.
SIGNATURE_BYTES = 64
PUBLIC_KEY_BYTES = 32

#: A counter and a generation are whole numbers a JSON number and a 64-bit field both hold.
COUNTER_MAX = 2**53 - 1

_DOOR = re.compile(r"[A-Za-z0-9_-]{16,64}")
_PARAM = re.compile(r"\s*([a-z]+)\s*=\s*([^,\s]+)\s*")


@dataclass(frozen=True)
class SignedBy:
    """What an ``MPI-Seat`` header says: the seat, its key's generation, the counter and
    the signature. Saying it proves nothing until the host checks it."""

    seat: tuple[int, ...]
    generation: int
    counter: int
    signature: bytes


def _whole(value: object, what: str, *, least: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not least <= value <= COUNTER_MAX:
        raise MpiFormatError(f"{what} is a whole number from {least} to {COUNTER_MAX}")
    return value


def seat_of(where: Iterable[int]) -> tuple[int, ...]:
    """A node a seat may sign as: a sandbox (a manager) or a source (a module). The
    instance signs nothing here: whoever holds the store calls as the instance."""
    path = check_node(tuple(where))
    if kind_of(path) not in ("sandbox", "source"):
        raise MpiFormatError("a seat that signs is a manager or a module, seated at a "
                             "sandbox or a source node")
    return path


def check_door(door: str) -> str:
    if not isinstance(door, str) or not _DOOR.fullmatch(door):
        raise MpiFormatError("a door's id is 16 to 64 letters, digits, '-' or '_'")
    return door


def message(*, door: str, seat: Iterable[int], generation: int, counter: int,
            content_type: str, body: bytes) -> bytes:
    """The bytes a seat signs for one call (see the module's docstring)."""
    kind = str(content_type or "").split(";", 1)[0].strip().lower()
    if not kind or "\n" in kind:
        raise MpiFormatError("a signed call names its content type")
    if not isinstance(body, (bytes, bytearray)):
        raise MpiFormatError("a signed call's body is bytes")
    lines = (SCHEME,
             f"door:{check_door(door)}",
             f"seat:{format_path(seat_of(seat))}",
             f"gen:{_whole(generation, 'a generation', least=1)}",
             f"n:{_whole(counter, 'a counter', least=1)}",
             f"type:{kind}",
             f"body:{hashlib.sha256(bytes(body)).hexdigest()}")
    return "\n".join(lines).encode("ascii")


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _unb64(text: str) -> bytes:
    if not re.fullmatch(r"[A-Za-z0-9_-]*", text):
        raise MpiFormatError("a signature is base64url")
    try:
        return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    except (binascii.Error, ValueError):
        raise MpiFormatError("a signature is base64url") from None


def header(signed: SignedBy) -> str:
    """The ``Authorization`` header's value for ``signed``."""
    if len(signed.signature) != SIGNATURE_BYTES:
        raise MpiFormatError(f"an Ed25519 signature is {SIGNATURE_BYTES} bytes")
    return (f"{AUTH_SCHEME} seat={format_path(seat_of(signed.seat))}, "
            f"gen={_whole(signed.generation, 'a generation', least=1)}, "
            f"n={_whole(signed.counter, 'a counter', least=1)}, sig={_b64(signed.signature)}")


def parse(authorization: str) -> SignedBy | None:
    """What an ``MPI-Seat`` header says, or ``None`` when the header names another scheme.
    A header that names this scheme and says it wrongly is an :class:`MpiFormatError`."""
    scheme, _, rest = str(authorization or "").strip().partition(" ")
    if scheme.lower() != AUTH_SCHEME.lower():
        return None
    said: dict[str, str] = {}
    for part in rest.split(","):
        found = _PARAM.fullmatch(part)
        if found is None or found.group(1) in said:
            raise MpiFormatError("an MPI-Seat header is seat=, gen=, n= and sig=, each once")
        said[found.group(1)] = found.group(2)
    if set(said) != {"seat", "gen", "n", "sig"}:
        raise MpiFormatError("an MPI-Seat header is seat=, gen=, n= and sig=, each once")
    numbers = {}
    for name in ("gen", "n"):
        if not re.fullmatch(r"[1-9][0-9]{0,15}", said[name]):
            raise MpiFormatError(f"{name}= is a whole number from 1")
        numbers[name] = _whole(int(said[name]), name, least=1)
    signature = _unb64(said["sig"])
    if len(signature) != SIGNATURE_BYTES:
        raise MpiFormatError(f"an Ed25519 signature is {SIGNATURE_BYTES} bytes")
    return SignedBy(seat=seat_of(parse_path(said["seat"])), generation=numbers["gen"],
                    counter=numbers["n"], signature=signature)


def public_key(text: str) -> bytes:
    """A seat's public key as a host records it: 32 bytes, written base64url."""
    raw = _unb64(str(text or "").strip())
    if len(raw) != PUBLIC_KEY_BYTES:
        raise MpiFormatError(f"an Ed25519 public key is {PUBLIC_KEY_BYTES} bytes")
    return raw


def public_text(raw: bytes) -> str:
    if len(raw) != PUBLIC_KEY_BYTES:
        raise MpiFormatError(f"an Ed25519 public key is {PUBLIC_KEY_BYTES} bytes")
    return _b64(bytes(raw))


#: The DER before an Ed25519 public key's 32 bytes in a SubjectPublicKeyInfo (RFC 8410).
_SPKI_PREFIX = bytes.fromhex("302a300506032b6570032100")


def pem(raw: bytes) -> str:
    """The PEM of a raw Ed25519 public key, as ``micyte.core.crypto.signature`` takes it."""
    if len(raw) != PUBLIC_KEY_BYTES:
        raise MpiFormatError(f"an Ed25519 public key is {PUBLIC_KEY_BYTES} bytes")
    body = base64.encodebytes(_SPKI_PREFIX + bytes(raw)).decode("ascii").strip()
    return f"-----BEGIN PUBLIC KEY-----\n{body}\n-----END PUBLIC KEY-----\n"


__all__ = ["AUTH_SCHEME", "COUNTER_MAX", "PUBLIC_KEY_BYTES", "SCHEME", "SIGNATURE_BYTES",
           "SignedBy", "check_door", "header", "message", "parse", "pem", "public_key",
           "public_text", "seat_of"]
