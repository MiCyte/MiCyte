"""A seat's own key, and the check of what it signs: Ed25519, through ``cryptography``.

``micyte.core.mpi.seat_proof`` says what a seat signs and how a request carries it. This
fills the two halves that need a curve: the seat's side (:class:`SeatKey`,
:class:`SeatSigner`) and the host's (:class:`Ed25519Verifier`, the
``micyte.core.crypto.signature`` port).

**An extra, not a dependency.** The package installs on two libraries, and this one needs a
third: ``pip install "micyte[keys]"``, as the local host's web framework is ``micyte[ui]``.
The library is imported inside each function. Without it nothing here can sign or check:
:func:`available` says so, a :class:`SeatKey` cannot be made, and a host that has installed
no verifier refuses every signed call (the port fails closed). A seat's token still works.

**The key is the seat's.** A host keeps only the public half. Where the private half is
made is the seat's business: a device makes its own and hands over only the public half;
the local host can make one for a seat card, which then carries it as it carries a token,
for its owner alone. Nothing here writes a key anywhere or logs one.
"""

from __future__ import annotations

import base64
import binascii
import secrets
import threading
import time
from collections.abc import Iterable

from micyte.core.crypto.signature import (
    SignatureVerifierUnavailable,
    install_verifier,
)
from micyte.core.mpi import MpiFormatError, seat_proof

SUITE = "ed25519"
SEED_BYTES = 32

def available() -> bool:
    """Whether this process can sign and check: the library is importable."""
    try:
        from cryptography.hazmat.primitives.asymmetric import ed25519  # noqa: F401
    except ImportError:
        return False
    return True


def _library():
    try:
        from cryptography.hazmat.primitives.asymmetric import ed25519
    except ImportError:
        raise SignatureVerifierUnavailable(
            'a seat\'s key needs the cryptography library: pip install "micyte[keys]"') from None
    return ed25519


class Ed25519Verifier:
    """The ``micyte.core.crypto.signature`` port, filled. Every failure is ``False``."""

    suite = SUITE

    def verify(self, *, public_key_pem: str, message: bytes, signature: bytes) -> bool:
        try:
            from cryptography.exceptions import InvalidSignature
            from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
            from cryptography.hazmat.primitives.serialization import load_pem_public_key
        except ImportError:
            raise SignatureVerifierUnavailable(
                'checking a signature needs the cryptography library: '
                'pip install "micyte[keys]"') from None
        try:
            key = load_pem_public_key(str(public_key_pem or "").encode("ascii"))
        except (ValueError, TypeError, UnicodeEncodeError):
            return False
        if not isinstance(key, Ed25519PublicKey):
            return False
        try:
            key.verify(bytes(signature), bytes(message))
        except (InvalidSignature, TypeError, ValueError):
            return False
        return True


def install() -> bool:
    """Make :class:`Ed25519Verifier` the process's verifier, when the library is there.
    Returns whether it was installed; without the library nothing is, and a signed call is
    refused as the port says."""
    if not available():
        return False
    install_verifier(Ed25519Verifier())
    return True


class SeatKey:
    """A seat's private key. Made from 32 random bytes, or from the seed a card carries."""

    def __init__(self, seed: bytes) -> None:
        if not isinstance(seed, (bytes, bytearray)) or len(seed) != SEED_BYTES:
            raise ValueError(f"a seat's key is made from {SEED_BYTES} bytes")
        self._private = _library().Ed25519PrivateKey.from_private_bytes(bytes(seed))
        self._seed = bytes(seed)

    @classmethod
    def make(cls) -> SeatKey:
        return cls(secrets.token_bytes(SEED_BYTES))

    @classmethod
    def from_text(cls, text: str) -> SeatKey:
        """The key a card writes as :meth:`seed_text`."""
        value = str(text or "").strip()
        try:
            seed = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
        except (binascii.Error, ValueError):
            raise ValueError("a seat's key is written base64url") from None
        return cls(seed)

    def seed_text(self) -> str:
        """The seed, for a card written for the seat's owner alone. Never logged."""
        return base64.urlsafe_b64encode(self._seed).decode("ascii").rstrip("=")

    def public(self) -> bytes:
        from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

        return self._private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)

    def public_text(self) -> str:
        return seat_proof.public_text(self.public())

    def sign(self, message: bytes) -> bytes:
        return self._private.sign(bytes(message))

    def __repr__(self) -> str:
        return f"SeatKey(public={self.public_text()})"


class SeatSigner:
    """What a seat sends to prove itself on each call: the ``Authorization`` header's value.

    ``door`` and ``generation`` are what the host said when it admitted the key. The counter
    is the time in microseconds, or one more than the last this signer used when that is
    higher: it rises across restarts without being kept anywhere, which is all the host asks
    of it. A seat whose clock may run backwards keeps its own counter and passes it.
    """

    def __init__(self, key: SeatKey, *, door: str, seat: Iterable[int], generation: int) -> None:
        self._key = key
        self.door = seat_proof.check_door(door)
        self.seat = seat_proof.seat_of(seat)
        if isinstance(generation, bool) or not isinstance(generation, int) or generation < 1:
            raise MpiFormatError("a generation is a whole number from 1")
        self.generation = generation
        self._last = 0
        self._lock = threading.Lock()

    def next_counter(self) -> int:
        with self._lock:
            self._last = max(self._last + 1, time.time_ns() // 1000)
            return self._last

    def authorization(self, content_type: str, body: bytes, *, counter: int | None = None) -> str:
        number = self.next_counter() if counter is None else counter
        signature = self._key.sign(seat_proof.message(
            door=self.door, seat=self.seat, generation=self.generation, counter=number,
            content_type=content_type, body=body))
        return seat_proof.header(seat_proof.SignedBy(
            seat=self.seat, generation=self.generation, counter=number, signature=signature))


__all__ = ["SEED_BYTES", "SUITE", "Ed25519Verifier", "SeatKey", "SeatSigner", "available",
           "install"]
