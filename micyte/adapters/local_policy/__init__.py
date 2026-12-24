"""Who is calling, on one machine: a seat's token, kept beside the store.

An MPI call never says who sent it; its transport proves that
(``docs/standards/mpi/frame.md`` §1, §12). On a local host the proof is a token. A seat is
issued one when it is enrolled; the host keeps only its SHA-256, in a file beside the
store that the store's keeper alone can read (``<store>.seats.json``, mode 0600), and a
call that carries the token is the call of that seat.

    LocalDoor(store_file).issue(node)     a new token for the seat at ``node``
    LocalDoor(store_file).prove(token)    the :class:`~micyte.engine.calls.Sender`, or None
    LocalDoor(store_file).admit(node, public)       the seat's own key, by its public half
    LocalDoor(store_file).prove_signed(header, ...) the seat that signed a call, or None
    LocalDoor(store_file).holders()       which seats hold a token or a key
    LocalDoor(store_file).grants          the standard's default grants, and nothing more

The file is the host's, not a datum document: a document can be offered to another
instance, and how a seat is proved is not something an instance publishes.

A token is 32 random bytes, so its hash gives nothing away. It is shown once, to whoever
enrols the seat; issuing again replaces it. The instance itself has no token: whoever
holds the store calls as the instance, in process.

**A seat's own key.** A seat may instead prove itself by signing each call with its own
Ed25519 key (``micyte.core.mpi.seat_proof``): the method instances use with each other,
with the seat's node in place of an msn. The host keeps the public half it was given, a
generation and the highest counter it has accepted, in the same file. A call is the seat's
when it names the door's id, the seat's current generation and a counter above that
highest, and its signature checks against that public half: never against a key the call
carries. The counter is recorded before the call is performed, so a call that fails still
spends its number and no call is taken twice. Admitting a key again is a new generation;
the key before it stops proving the seat at once. A generation is never given twice at one
door, so a call signed under an earlier one is nothing, even with the same key admitted
again. The door's id is minted with the file and told to each seat with its key, so a
call signed for one host is nothing at another.

Checking a signature needs a verifier (``micyte.core.crypto.signature``;
``micyte.adapters.ed25519`` is one). Without one a signed call raises
``SignatureVerifierUnavailable``: the binding answers that nothing here can check it,
which is not the same as a signature that is wrong.

**The instance's own page.** A local host serves a page to a browser, and the browser is
not the process that holds the store. What the page asks for as the instance needs proof
that it is that process's own page, and being on the same machine is not proof: so is
every other program there. The host makes a key when it starts
(:class:`InstanceSession`), shows it once to whoever started it, and a request that
carries it is the instance's. The key is kept nowhere: only its hash, in memory, for as
long as the host runs. How a request carries it is the transport's to say
(``micyte.adapters.mpi_http``).

    InstanceSession().issue()        a new key, replacing any before it
    InstanceSession().prove(key)     the instance, as a sender, or None
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import threading
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from micyte.core.crypto.signature import require_verifier
from micyte.core.mpi import MpiFormatError, format_path, parse_path, seat_proof
from micyte.core.mpi.paths import kind_of
from micyte.core.mpi.paths import node as check_node
from micyte.domains.system_tree import seats
from micyte.engine.calls import Sender

SEATS_SCHEMA = "micyte.local.seats.v2"
#: Read as the current schema with no keys; written as the current one.
_EARLIER = ("micyte.local.seats.v1",)

#: One host process answers a store's calls; this keeps two of its threads from taking the
#: same counter, or from writing the file over each other.
_LOCK = threading.RLock()


@dataclass(frozen=True)
class Admitted:
    """What a seat is told when its key is admitted: the door it signs for and the
    generation of its key."""

    door: str
    generation: int


class SeatFileError(RuntimeError):
    """The seats file is not one this host wrote."""


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class LocalDoor:
    """The local host's answer to who is calling and what they may do."""

    def __init__(self, store_file: str | Path) -> None:
        self.store_file = Path(store_file)
        self.path = self.store_file.with_name(self.store_file.name + ".seats.json")

    # -- the file ------------------------------------------------------------------
    def _load(self) -> dict[str, Any]:
        """The whole file: ``door`` (``""`` until one is minted), ``seats`` (a node's token
        hash) and ``keys`` (a node's public key, generation and highest counter)."""
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {"door": "", "seats": {}, "keys": {}}
        except (OSError, ValueError) as exc:
            raise SeatFileError(f"{self.path} cannot be read: {exc}") from None
        held = data.get("seats") if isinstance(data, dict) else None
        if not isinstance(data, dict) or data.get("schema") not in (SEATS_SCHEMA, *_EARLIER) \
                or not isinstance(held, dict):
            raise SeatFileError(f"{self.path} is not a seats file ({SEATS_SCHEMA})")
        door = data.get("door", "")
        keys = data.get("keys", {})
        if not isinstance(door, str) or not isinstance(keys, dict):
            raise SeatFileError(f"{self.path} is not a seats file ({SEATS_SCHEMA})")
        kept: dict[str, dict[str, Any]] = {}
        for where, entry in keys.items():
            if not isinstance(entry, dict) or not isinstance(entry.get("key"), str) \
                    or any(isinstance(entry.get(n), bool) or not isinstance(entry.get(n), int)
                           or entry[n] < 0 for n in ("gen", "n")):
                raise SeatFileError(f"{self.path} keeps a key for {where!r} that this host "
                                    "did not write")
            kept[str(where)] = {"key": entry["key"], "gen": entry["gen"], "n": entry["n"]}
        if door:
            try:
                seat_proof.check_door(door)
            except MpiFormatError:
                raise SeatFileError(f"{self.path} names a door this host did not mint") from None
        return {"door": door, "seats": {str(w): str(d) for w, d in held.items()}, "keys": kept}

    def _read(self) -> dict[str, str]:
        return self._load()["seats"]

    def _store(self, whole: dict[str, Any]) -> None:
        text = json.dumps({"schema": SEATS_SCHEMA,
                           "door": whole["door"] or secrets.token_urlsafe(16),
                           "seats": dict(sorted(whole["seats"].items())),
                           "keys": dict(sorted(whole["keys"].items()))}, indent=1)
        scratch = self.path.with_name(f".{self.path.name}.{os.getpid()}")
        handle = os.open(scratch, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as out:
                out.write(text + "\n")
            os.replace(scratch, self.path)
        finally:
            scratch.unlink(missing_ok=True)

    # -- seats ---------------------------------------------------------------------
    def issue(self, where: Iterable[int]) -> str:
        """A new token for the seat at ``where``, replacing any it had. The token is
        returned once and is not kept."""
        path = check_node(tuple(where))
        if kind_of(path) not in ("sandbox", "source"):
            raise ValueError("a token is issued to a manager or a module; the instance "
                             "calls as itself, in process")
        token = secrets.token_urlsafe(32)
        at = format_path(path)
        with _LOCK:
            whole = self._load()
            whole["seats"][at] = _digest(token)
            # One way to prove a seat at a time: a new token ends its key.
            if at in whole["keys"]:
                whole["keys"][at]["key"] = ""
            self._store(whole)
        return token

    def revoke(self, where: Iterable[int]) -> bool:
        """The seat at ``where`` stops proving itself, by its token and by its key. Its
        key's generation and highest counter are kept, so a key admitted later is a new
        generation and nothing signed before is taken."""
        at = format_path(check_node(tuple(where)))
        with _LOCK:
            whole = self._load()
            dropped = whole["seats"].pop(at, None) is not None
            entry = whole["keys"].get(at)
            if entry is not None and entry["key"]:
                entry["key"] = ""
                dropped = True
            if dropped:
                self._store(whole)
        return dropped

    def holders(self) -> frozenset[str]:
        """The nodes that hold a token or a key, as text. Never the tokens: the host keeps
        none."""
        whole = self._load()
        return frozenset(whole["seats"]) | frozenset(
            where for where, entry in whole["keys"].items() if entry["key"])

    # -- a seat's own key ------------------------------------------------------------
    def door_id(self) -> str:
        """The id a seat signs for. Minted, and the file written, the first time it is asked
        for, if no seat was admitted before."""
        with _LOCK:
            whole = self._load()
            if not whole["door"]:
                self._store(whole)
                whole = self._load()
            return whole["door"]

    def admit(self, where: Iterable[int], public: bytes) -> Admitted:
        """The seat at ``where`` proves itself from now on by the key whose public half is
        ``public`` (32 bytes). The key before it, and any token, stop at once; the
        generation goes up by one and the counter starts again."""
        path = seat_proof.seat_of(where)
        text = seat_proof.public_text(bytes(public))
        at = format_path(path)
        with _LOCK:
            whole = self._load()
            earlier = whole["keys"].get(at, {"gen": 0})
            entry = {"key": text, "gen": int(earlier["gen"]) + 1, "n": 0}
            whole["keys"][at] = entry
            whole["seats"].pop(at, None)
            self._store(whole)
            return Admitted(door=self._load()["door"], generation=entry["gen"])

    def prove_signed(self, authorization: str, *, body: bytes, content_type: str,
                     verifier: Any = None) -> Sender | None:
        """The seat that signed this call, or ``None``. The counter is recorded before this
        returns the seat, so the same call proves nothing a second time. ``verifier`` is
        the port's (``require_verifier()``) unless one is handed in; with none installed this
        raises ``SignatureVerifierUnavailable``."""
        try:
            signed = seat_proof.parse(authorization)
        except MpiFormatError:
            return None
        if signed is None:
            return None
        check = verifier if verifier is not None else require_verifier()
        at = format_path(signed.seat)
        with _LOCK:
            whole = self._load()
            entry = whole["keys"].get(at)
            if not whole["door"] or entry is None or not entry["key"] \
                    or entry["gen"] != signed.generation or signed.counter <= entry["n"]:
                return None
            try:
                said = seat_proof.message(door=whole["door"], seat=signed.seat,
                                          generation=signed.generation, counter=signed.counter,
                                          content_type=content_type, body=body)
                pem = seat_proof.pem(seat_proof.public_key(entry["key"]))
            except MpiFormatError:
                return None
            if not check.verify(public_key_pem=pem, message=said, signature=signed.signature):
                return None
            entry["n"] = signed.counter
            self._store(whole)
        return Sender(signed.seat)

    def prove(self, token: str) -> Sender | None:
        """The seat ``token`` was issued to, or ``None``. Every entry is compared, in
        constant time, so how long a refusal takes says nothing about what is held."""
        if not isinstance(token, str) or not token:
            return None
        offered = _digest(token)
        found: str | None = None
        for where, digest in self._read().items():
            if hmac.compare_digest(offered, digest):
                found = where
        if found is None:
            return None
        try:
            return Sender(check_node(parse_path(found)))
        except MpiFormatError:
            raise SeatFileError(f"{self.path} names a seat {found!r} that is not a node") from None

    @staticmethod
    def grants(held: Any, who: tuple[int, ...]) -> Sequence[Any]:
        """What ``who`` may do on this host: the standard's default for its seat
        (``micyte.domains.system_tree.seats``)."""
        return seats.default_grants(held.tree, who, msn_id=held.msn_id)


class InstanceSession:
    """What proves that a request is the instance's own page (see the module's docstring).
    Until a key is issued nothing proves it."""

    def __init__(self) -> None:
        self._digest = ""

    @property
    def issued(self) -> bool:
        """Whether a key was ever issued: without one the page has nothing to carry."""
        return bool(self._digest)

    def issue(self) -> str:
        """A new key, returned once and not kept. A key issued before stops working."""
        key = secrets.token_urlsafe(32)
        self._digest = _digest(key)
        return key

    def prove(self, key: str) -> Sender | None:
        """The instance, when ``key`` is the one issued; else ``None``."""
        if not self._digest or not isinstance(key, str) or not key:
            return None
        if not hmac.compare_digest(_digest(key), self._digest):
            return None
        return Sender(seats.PRINCIPAL)

    @staticmethod
    def grants(held: Any, who: tuple[int, ...]) -> Sequence[Any]:
        """What ``who`` may do: the standard's default for its seat, as a seated party's
        calls are judged (:meth:`LocalDoor.grants`)."""
        return seats.default_grants(held.tree, who, msn_id=held.msn_id)


__all__ = ["SEATS_SCHEMA", "Admitted", "InstanceSession", "LocalDoor", "SeatFileError"]
