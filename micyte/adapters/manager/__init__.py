"""A manager: the party that stands between its modules and the instance, and keeps their
calls until the instance takes them.

The operator, 2026-12-10: "a mobile or web instance should rely on a physical manager node
that queues information or sends it automatically. This is also the case for a local laptop
instance."

A manager is seated at its sandbox (``docs/standards/mpi/system-tree.md`` §7) and holds its
own seat card. Its modules send their calls to it, at the same route they would use at the
instance (``POST /__instance/mpi``), so a module does not know which of the two it reaches.
The manager:

1. **takes** a call signed by a module seated below it (``micyte.core.mpi.seat_proof``):
   the module's seat must lie beneath the manager's sandbox and its counter must be above
   the last the manager took from it. The manager does not check the signature. The
   instance does, against the public half it admitted, so a manager is never trusted for
   who sent a call;
2. **keeps** it in a queue, a SQLite file beside its card that only its owner can read,
   first in first out, across restarts, up to a bound in calls and in bytes;
3. **forwards** the calls in the order it took them, each exactly as the module signed
   it. A call the instance answered is done, whatever its MPI status, and so is one the
   instance would not believe (``401``: a spent counter or a key since replaced). A call
   that cannot be delivered (the instance is not there, answers ``503``, or answers
   *later*) stops the queue there, and the queue is tried again later. Nothing is
   skipped, because a module's counters must arrive in the order they were signed;
4. **answers** the module: the instance's own answer when the instance takes the call at
   once; otherwise *later* (status 7: not now, the same call may be sent again). A module
   that sends the same call again (the same seat and counter) is not queued twice. Until
   the instance has answered it is told *later* again; after, it is given the instance's
   answer. A module that reads its answers learns what happened, and one that does not
   loses nothing.

On one machine for now: the intake has the loopback binding's four refusals
(``micyte.adapters.mpi_http``), and the forwarder sends to this machine only. A manager on
a network that its devices reach is the ESP32 demo's to build, with its own review.
"""

from __future__ import annotations

import os
import sqlite3
import threading
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

from micyte.adapters.mpi_http import (
    BODY_MAX,
    FRAME_TYPE,
    JSON_TYPE,
    MPI_ROUTE,
    Response,
    from_elsewhere,
)
from micyte.adapters.mpi_http.client import TransportError, _NoRedirect, on_this_machine
from micyte.core.mpi import (
    LATER,
    Answer,
    MpiFormatError,
    answer_from_json,
    answer_to_json,
    decode_answer,
    encode_answer,
    pack,
    seat_proof,
    unpack,
)
from micyte.domains.system_tree import seats

QUEUE_SCHEMA = 1

#: The most calls, and the most bytes of calls, a queue keeps waiting. A module is answered
#: *later* past either, and nothing it sent is kept.
MOST_CALLS = 100_000
MOST_BYTES = 64 * 1024 * 1024

#: How many answered calls are kept, so that a module sending one again is given its answer.
KEPT_ANSWERS = 10_000

#: Waits between tries of a queue that could not be delivered: they double to the last.
WAITS = (1.0, 2.0, 4.0, 8.0, 15.0, 30.0, 60.0)

WAITING, ANSWERED, NOT_PROVED = "waiting", "answered", "not proved"

#: What a manager's forwarder sends over, as the egress policy names it.
SERVICE, BINDING = "mpi", "manager"


@dataclass(frozen=True)
class Kept:
    """One call in the queue, as the module sent it, and what became of it."""

    id: int
    seat: tuple[int, ...]
    counter: int
    content_type: str
    body: bytes
    authorization: str
    state: str
    status: int = 0
    answer_type: str = ""
    answer: bytes = b""


class Queue:
    """The manager's calls, kept in a SQLite file that only its owner can read."""

    def __init__(self, path: str | Path, *, most_calls: int = MOST_CALLS,
                 most_bytes: int = MOST_BYTES, kept_answers: int = KEPT_ANSWERS) -> None:
        self.path = Path(path)
        self.most_calls, self.most_bytes, self.kept_answers = most_calls, most_bytes, kept_answers
        if not self.path.exists():
            # Made for its owner alone before anything is written into it.
            os.close(os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
        self._db = sqlite3.connect(str(self.path), check_same_thread=False, isolation_level=None)
        self._lock = threading.RLock()
        with self._lock:
            self._db.execute("PRAGMA journal_mode=DELETE")
            self._db.execute(
                "CREATE TABLE IF NOT EXISTS calls (id INTEGER PRIMARY KEY AUTOINCREMENT, "
                "seat TEXT NOT NULL, counter INTEGER NOT NULL, content_type TEXT NOT NULL, "
                "body BLOB NOT NULL, authorization TEXT NOT NULL, state TEXT NOT NULL, "
                "status INTEGER NOT NULL DEFAULT 0, answer_type TEXT NOT NULL DEFAULT '', "
                "answer BLOB NOT NULL DEFAULT x'', UNIQUE (seat, counter))")
            self._db.execute("CREATE TABLE IF NOT EXISTS taken (seat TEXT PRIMARY KEY, "
                             "counter INTEGER NOT NULL)")
            self._db.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT)")
            found = self._db.execute("SELECT value FROM meta WHERE key = 'schema'").fetchone()
            if found is None:
                self._db.execute("INSERT INTO meta VALUES ('schema', ?)", (str(QUEUE_SCHEMA),))
            elif found[0] != str(QUEUE_SCHEMA):
                raise ValueError(f"{self.path} is a queue of another schema ({found[0]})")

    def close(self) -> None:
        with self._lock:
            self._db.close()

    @staticmethod
    def _kept(row: tuple) -> Kept:
        return Kept(id=row[0], seat=seat_proof.seat_of(map(int, row[1].split("-"))),
                    counter=row[2], content_type=row[3], body=bytes(row[4]),
                    authorization=row[5], state=row[6], status=row[7], answer_type=row[8],
                    answer=bytes(row[9]))

    _COLUMNS = ("id, seat, counter, content_type, body, authorization, state, status, "
                "answer_type, answer")

    def find(self, seat: Iterable[int], counter: int) -> Kept | None:
        with self._lock:
            row = self._db.execute(f"SELECT {self._COLUMNS} FROM calls WHERE seat = ? AND "
                                   "counter = ?", ("-".join(map(str, seat)), counter)).fetchone()
        return self._kept(row) if row else None

    def take(self, signed: seat_proof.SignedBy, *, content_type: str, body: bytes,
             authorization: str) -> tuple[str, Kept | None]:
        """``("taken", kept)``, ``("again", kept)`` for a call already taken, ``("spent",
        None)`` for a counter not above the last taken from that seat, or ``("full",
        None)``."""
        where = "-".join(map(str, signed.seat))
        with self._lock:
            before = self.find(signed.seat, signed.counter)
            if before is not None:
                return "again", before
            last = self._db.execute("SELECT counter FROM taken WHERE seat = ?", (where,)).fetchone()
            if last is not None and signed.counter <= last[0]:
                return "spent", None
            count, size = self._db.execute(
                "SELECT count(*), coalesce(sum(length(body)), 0) FROM calls WHERE state = ?",
                (WAITING,)).fetchone()
            if count >= self.most_calls or size + len(body) > self.most_bytes:
                return "full", None
            self._db.execute("BEGIN IMMEDIATE")
            try:
                self._db.execute(
                    "INSERT INTO calls (seat, counter, content_type, body, authorization, state) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (where, signed.counter, content_type, bytes(body), authorization, WAITING))
                self._db.execute("INSERT INTO taken VALUES (?, ?) ON CONFLICT (seat) DO UPDATE "
                                 "SET counter = excluded.counter", (where, signed.counter))
                self._db.execute("COMMIT")
            except BaseException:
                self._db.execute("ROLLBACK")
                raise
            return "taken", self.find(signed.seat, signed.counter) or None

    def first_waiting(self) -> Kept | None:
        with self._lock:
            row = self._db.execute(f"SELECT {self._COLUMNS} FROM calls WHERE state = ? "
                                   "ORDER BY id LIMIT 1", (WAITING,)).fetchone()
        return self._kept(row) if row else None

    def waiting(self) -> int:
        with self._lock:
            return self._db.execute("SELECT count(*) FROM calls WHERE state = ?",
                                    (WAITING,)).fetchone()[0]

    def settle(self, kept: Kept, *, state: str, status: int, answer_type: str,
               answer: bytes) -> None:
        with self._lock:
            self._db.execute("UPDATE calls SET state = ?, status = ?, answer_type = ?, "
                             "answer = ?, body = x'' WHERE id = ? AND state = ?",
                             (state, status, answer_type, bytes(answer), kept.id, WAITING))
            # Answers are kept for a call sent again; the oldest go first.
            self._db.execute("DELETE FROM calls WHERE state != ? AND id NOT IN (SELECT id FROM "
                             "calls WHERE state != ? ORDER BY id DESC LIMIT ?)",
                             (WAITING, WAITING, self.kept_answers))


def _later(content_type: str) -> Response:
    if content_type == JSON_TYPE:
        import json

        return 200, JSON_TYPE, json.dumps(answer_to_json(Answer(LATER))).encode("utf-8")
    return 200, FRAME_TYPE, pack(encode_answer(Answer(LATER)))


def _plain(status: int, text: str) -> Response:
    return status, "text/plain; charset=utf-8", (text + "\n").encode("utf-8")


def _status_of(content_type: str, body: bytes) -> int | None:
    """The MPI status of an instance's answer, or ``None`` when it is not one."""
    try:
        if content_type == JSON_TYPE:
            return answer_from_json(body.decode("utf-8")).status
        return decode_answer(unpack(body)).status
    except (MpiFormatError, UnicodeDecodeError, ValueError):
        return None


class Manager:
    """A manager seated at ``seat`` (its sandbox), keeping its modules' calls in ``queue``
    and forwarding them to the instance's door at ``to``.

    ``authorize(operation)`` is the egress question (``micyte.ports.external_call_policy``),
    asked before each call is forwarded. ``post`` is the transport, for a test or a host
    with its own: ``post(url, content_type, body, authorization) -> (status, content type,
    body)``, raising :class:`TransportError` when nothing answered."""

    def __init__(self, seat: Iterable[int], queue: Queue, to: str, *,
                 authorize: Callable[[str], None], timeout: float = 10.0,
                 post: Callable[..., Response] | None = None) -> None:
        if not callable(authorize):
            raise TypeError("Manager requires an authorize(operation) callable")
        path = seat_proof.seat_of(seat)
        if len(path) != 3:
            raise MpiFormatError("a manager is seated at its sandbox (1-4-s)")
        if not on_this_machine(to):
            raise TransportError(f"{to} is not this machine; a manager forwards to an instance "
                                 "on this machine only")
        self.seat, self.queue, self.timeout = path, queue, timeout
        self.url = to.rstrip("/") + MPI_ROUTE
        self._authorize = authorize
        self._post = post
        self._forwarding = threading.Lock()
        self.tries = 0
        self.said = ""

    # -- forwarding ---------------------------------------------------------------------
    def _send(self, kept: Kept) -> Response:
        """One kept call, exactly as the module signed it, to the instance's door. The
        egress question is asked first; no proxy the environment names; no redirect."""
        self._authorize(self._verb(kept))
        self.tries += 1
        if self._post is not None:
            return self._post(self.url, kept.content_type, kept.body, kept.authorization)
        request = urllib.request.Request(self.url, data=kept.body, method="POST", headers={
            "Content-Type": kept.content_type, "Authorization": kept.authorization})
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
        try:
            with opener.open(request, timeout=self.timeout) as response:
                return (response.status, response.headers.get_content_type(),
                        response.read(4 * BODY_MAX + 1))
        except urllib.error.HTTPError as exc:
            return exc.code, exc.headers.get_content_type(), exc.read(512)
        except (urllib.error.URLError, OSError) as exc:
            raise TransportError(f"{self.url}: {getattr(exc, 'reason', exc)}") from None

    def _verb(self, kept: Kept) -> str:
        from micyte.core.mpi import call_from_json, read_head

        try:
            if kept.content_type == JSON_TYPE:
                return call_from_json(kept.body.decode("utf-8")).verb
            return read_head(unpack(kept.body)).verb
        except (MpiFormatError, UnicodeDecodeError, ValueError):
            return "read"

    def forward(self, *, until: int | None = None, wait: bool = True) -> int:
        """Send the waiting calls in order, up to and including the one numbered ``until``
        (all of them when it is ``None``). Returns how many were settled; stops at the first
        that cannot be delivered, and says why in ``said``. With ``wait`` false it does
        nothing while another forward is under way."""
        settled = 0
        if not self._forwarding.acquire(blocking=wait):
            return 0
        try:
            while True:
                kept = self.queue.first_waiting()
                if kept is None or (until is not None and kept.id > until):
                    self.said = ""
                    return settled
                try:
                    status, kind, said = self._send(kept)
                except TransportError as exc:
                    self.said = str(exc)
                    return settled
                if status == 401:
                    self.queue.settle(kept, state=NOT_PROVED, status=status, answer_type=kind,
                                      answer=said)
                elif status == 200 and _status_of(kind, said) not in (None, LATER):
                    self.queue.settle(kept, state=ANSWERED, status=status, answer_type=kind,
                                      answer=said)
                elif status in (403, 411, 413, 415):
                    # The instance will never take this call as it stands: sending it again
                    # would stop every call behind it for good.
                    self.queue.settle(kept, state=ANSWERED, status=status, answer_type=kind,
                                      answer=said)
                else:
                    self.said = f"the instance answered {status}; the queue waits"
                    return settled
                settled += 1
        finally:
            self._forwarding.release()

    def keep_forwarding(self, stop: threading.Event) -> None:
        """Forward until ``stop`` is set, waiting longer after each try that could not be
        delivered and starting again at the shortest once one is."""
        step = 0
        while not stop.is_set():
            try:
                self.forward()
            except Exception as exc:  # a refusal to send is said, and tried again later
                self.said = f"not forwarded: {exc}"
            if self.queue.waiting() and self.said:
                stop.wait(WAITS[min(step, len(WAITS) - 1)])
                step += 1
            else:
                step = 0
                stop.wait(WAITS[0])

    # -- the intake ---------------------------------------------------------------------
    def answer(self, *, body: bytes, content_type: str, authorization: str, peer: str,
               host: str, forwarded: bool, origin: str = "") -> Response:
        """The response to one call a module posts to the manager."""
        elsewhere = from_elsewhere(peer=peer, host=host, forwarded=forwarded, origin=origin,
                                   what="a manager")
        if elsewhere:
            return _plain(403, elsewhere)
        kind = str(content_type or "").split(";", 1)[0].strip().lower()
        if kind not in (JSON_TYPE, FRAME_TYPE):
            return _plain(415, f"post a call as {JSON_TYPE} or a packed frame as {FRAME_TYPE}")
        if len(body) > BODY_MAX:
            return _plain(413, f"a call is at most {BODY_MAX} bytes here")
        try:
            signed = seat_proof.parse(authorization)
        except MpiFormatError:
            signed = None
        if signed is None:
            return _plain(401, "a manager takes only calls its modules sign")
        if not seats.below(self.seat, signed.seat):
            return _plain(401, "this manager does not carry that seat's calls")
        outcome, kept = self.queue.take(signed, content_type=kind, body=body,
                                        authorization=authorization)
        if outcome == "spent":
            return _plain(401, "a call with that counter was taken before")
        if outcome == "full":
            return _later(kind)
        if outcome == "taken" and kept is not None:
            try:
                self.forward(until=kept.id, wait=False)
            except Exception as exc:  # the call is kept; a refusal here is said
                self.said = str(exc)
            kept = self.queue.find(signed.seat, signed.counter)
        if kept is None or kept.state == WAITING:
            return _later(kind)
        return kept.status, kept.answer_type, kept.answer


__all__ = ["ANSWERED", "BINDING", "KEPT_ANSWERS", "MOST_BYTES", "MOST_CALLS", "NOT_PROVED",
           "QUEUE_SCHEMA", "SERVICE", "WAITING", "WAITS", "Kept", "Manager", "Queue"]
