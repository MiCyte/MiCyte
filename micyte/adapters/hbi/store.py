"""What a principal node keeps where a power cut does not reach: one file.

``hyphae-bus.md`` §12 says what that is: its bus key; how many times it has started; for
each placed board its serial, its key, its node and its home; each home's copy; the last
call it performed for each station; and every call it has accepted, until its instance
has answered it. A session is not here, and nothing of one is ever written.

A SQLite file that its owner alone can read. It holds the bus key, and whoever holds that
can speak as the principal node to every board of the bus (§15). It is made once, by
:meth:`Store.make`, and never over a file that is there.

Two processes open it: the node, which alone speaks on the bus, and a person's commands.
A command changes nothing the node holds in memory. It leaves an **order** (place this
board, retire that one, take this copy of a home, keep this file) and the node performs
it, so everything the bus depends on has one writer. What the node shows a person (the
boards that are waiting, who holds a session, why the instance is not answering) is
written here for a command to read: the node's view as of its last change, not a record.

A call's rows and the call itself are written in one transaction, so a power cut leaves a
home's copy and the queue agreeing: a call is performed and kept, or neither.

A home's copy is replaced only while no call is kept for that home. The kept calls were
performed on the copy that is here, so a new copy beside them would be a copy the queue
does not belong to.
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from micyte.core.mpi import format_path, parse_path
from micyte.core.mpi.call import Address

from . import wire
from .home import Home

SCHEMA = 1

#: The most calls, and the most octets of calls, kept for the instance. Past either a
#: device's call is answered *full* and nothing of it is kept (§12).
MOST_CALLS = 100_000
MOST_OCTETS = 64 * 1024 * 1024


class StoreError(ValueError):
    """Not a principal node's store, or one that cannot be made where it was asked."""


@dataclass(frozen=True)
class Placed:
    """A board that has a place: what a person chose it by, and where it was put."""

    serial: bytes
    key: bytes
    node: tuple[int, ...]
    home: tuple[int, ...] | None
    kind: int = wire.OTHER
    firmware: tuple[int, int, int] = (0, 0, 0)
    shown: str = ""


@dataclass(frozen=True)
class Kept:
    """A call accepted from a device and owed to the instance. ``said`` is the status the
    device was answered from the home's copy, or ``None`` for a call the node could not
    decide (one that names the node itself)."""

    id: int
    home: tuple[int, ...]
    station: tuple[int, ...]
    number: int
    digest: bytes
    call: str
    said: int | None


@dataclass(frozen=True)
class Remembered:
    """The last call performed for a station: its number, the SHA-256 of its frame, the
    answer that was given, and the kept call that answer still waits on (0: none)."""

    number: int
    digest: bytes
    answer: bytes
    owed: int = 0


@dataclass(frozen=True)
class Order:
    id: int
    what: str
    body: dict[str, Any]


def _text(path: Iterable[int] | None) -> str:
    return "" if path is None else format_path(tuple(path))


def _path(text: str) -> tuple[int, ...] | None:
    return parse_path(text) if text else None


class Store:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        if not self.path.is_file():
            raise StoreError(f"{self.path} is not there; a node's store is made once, by init")
        self._db = sqlite3.connect(str(self.path), check_same_thread=False, isolation_level=None,
                                   timeout=10.0)
        self._lock = threading.RLock()
        try:
            found = self._db.execute("SELECT value FROM meta WHERE key = 'schema'").fetchone()
        except sqlite3.DatabaseError:
            found = None
        if found is None or found[0] != str(SCHEMA):
            self._db.close()
            raise StoreError(f"{self.path} is not a principal node's store (schema {SCHEMA})")

    # -- made once ----------------------------------------------------------------------
    @classmethod
    def make(cls, path: str | Path, *, node: Iterable[int], seed: bytes) -> Store:
        """A new store for the principal node at ``node`` (``1-5-n``), holding ``seed``,
        its bus key. For its owner alone, and never over a file that is there."""
        where = tuple(node)
        if wire.hardware.kind_of(where) != "network":
            raise StoreError("a principal node is a network's node, 1-5-n")
        if len(seed) != wire.KEY_OCTETS:
            raise StoreError(f"a bus key is made from {wire.KEY_OCTETS} octets")
        target = Path(path)
        try:
            os.close(os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
        except FileExistsError:
            raise StoreError(f"{target} is already there; a store is never made over a file") from None
        except OSError as exc:
            raise StoreError(f"{target}: {exc.strerror or exc}") from None
        db = sqlite3.connect(str(target), isolation_level=None)
        try:
            db.execute("PRAGMA journal_mode=DELETE")
            db.executescript("""
                BEGIN;
                CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE secret (name TEXT PRIMARY KEY, value BLOB NOT NULL);
                CREATE TABLE boards (serial BLOB PRIMARY KEY, key BLOB NOT NULL,
                    node TEXT NOT NULL UNIQUE, home TEXT NOT NULL DEFAULT '',
                    kind INTEGER NOT NULL DEFAULT 0, firmware TEXT NOT NULL DEFAULT '0.0.0',
                    shown TEXT NOT NULL DEFAULT '');
                CREATE TABLE homes (home TEXT PRIMARY KEY, anchor TEXT NOT NULL);
                CREATE TABLE faults (home TEXT PRIMARY KEY, why TEXT NOT NULL);
                CREATE TABLE home_rows (home TEXT NOT NULL, layer INTEGER NOT NULL,
                    grp INTEGER NOT NULL, iteration INTEGER NOT NULL, raw TEXT NOT NULL,
                    PRIMARY KEY (home, layer, grp, iteration));
                CREATE TABLE performed (station TEXT PRIMARY KEY, number INTEGER NOT NULL,
                    digest BLOB NOT NULL, answer BLOB NOT NULL, owed INTEGER NOT NULL DEFAULT 0);
                CREATE TABLE calls (id INTEGER PRIMARY KEY AUTOINCREMENT, home TEXT NOT NULL,
                    station TEXT NOT NULL, number INTEGER NOT NULL, digest BLOB NOT NULL,
                    call TEXT NOT NULL, said INTEGER);
                CREATE TABLE files (digest BLOB PRIMARY KEY, home TEXT NOT NULL,
                    size INTEGER NOT NULL, path TEXT NOT NULL);
                CREATE TABLE waiting (serial BLOB NOT NULL, key BLOB NOT NULL,
                    kind INTEGER NOT NULL, firmware TEXT NOT NULL, behind TEXT NOT NULL,
                    PRIMARY KEY (serial, key));
                CREATE TABLE orders (id INTEGER PRIMARY KEY AUTOINCREMENT, what TEXT NOT NULL,
                    body TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'asked',
                    said TEXT NOT NULL DEFAULT '');
                COMMIT;
            """)
            db.execute("INSERT INTO meta VALUES ('schema', ?)", (str(SCHEMA),))
            db.execute("INSERT INTO meta VALUES ('node', ?)", (_text(where),))
            db.execute("INSERT INTO meta VALUES ('start', '0')")
            db.execute("INSERT INTO meta VALUES ('counter', '0')")
            db.execute("INSERT INTO secret VALUES ('bus key', ?)", (bytes(seed),))
        finally:
            db.close()
        return cls(target)

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def _meta(self, key: str) -> str:
        with self._lock:
            row = self._db.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return row[0] if row else ""

    def _write(self, statements: Iterable[tuple[str, tuple]]) -> None:
        """Every statement, or none of them."""
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                for sql, values in statements:
                    self._db.execute(sql, values)
                self._db.execute("COMMIT")
            except BaseException:
                self._db.execute("ROLLBACK")
                raise

    # -- the bus's own ------------------------------------------------------------------
    @property
    def node(self) -> tuple[int, ...]:
        return parse_path(self._meta("node"))

    @property
    def seed(self) -> bytes:
        with self._lock:
            return bytes(self._db.execute(
                "SELECT value FROM secret WHERE name = 'bus key'").fetchone()[0])

    @property
    def start(self) -> int:
        return int(self._meta("start"))

    def begin(self) -> int:
        """Count one more start and write it, before anything is sent. The count for
        groups only ever rises because of this one write (§12)."""
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                start = int(self._db.execute(
                    "SELECT value FROM meta WHERE key = 'start'").fetchone()[0]) + 1
                self._db.execute("UPDATE meta SET value = ? WHERE key = 'start'", (str(start),))
                self._db.execute("DELETE FROM waiting")
                self._db.execute("UPDATE boards SET shown = ''")
                self._db.execute("COMMIT")
            except BaseException:
                self._db.execute("ROLLBACK")
                raise
        return start

    def next_counter(self, now_microseconds: int) -> int:
        """The counter the node's seat signs its next call with: the time, or one more
        than the last it used when that is higher. Kept here because the first build's
        board keeps no clock through a power cut (§17), and a counter must not go back."""
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                last = int(self._db.execute(
                    "SELECT value FROM meta WHERE key = 'counter'").fetchone()[0])
                counter = max(last + 1, int(now_microseconds))
                self._db.execute("UPDATE meta SET value = ? WHERE key = 'counter'", (str(counter),))
                self._db.execute("COMMIT")
            except BaseException:
                self._db.execute("ROLLBACK")
                raise
        return counter

    # -- boards -------------------------------------------------------------------------
    @staticmethod
    def _placed(row: tuple) -> Placed:
        major, minor, patch = (int(part) for part in row[5].split("."))
        return Placed(bytes(row[0]), bytes(row[1]), parse_path(row[2]), _path(row[3]),
                      row[4], (major, minor, patch), row[6])

    def boards(self) -> list[Placed]:
        with self._lock:
            rows = self._db.execute("SELECT serial, key, node, home, kind, firmware, shown "
                                    "FROM boards ORDER BY node").fetchall()
        return [self._placed(row) for row in rows]

    def place(self, board: Placed) -> None:
        """Keep a board's place. A serial that had one is given this one in its stead, and
        what was remembered of the station that stood at that node is forgotten: another
        board is there now."""
        self._write([
            ("DELETE FROM boards WHERE serial = ?", (board.serial,)),
            ("INSERT INTO boards (serial, key, node, home, kind, firmware) VALUES (?, ?, ?, ?, ?, ?)",
             (board.serial, board.key, _text(board.node), _text(board.home), board.kind,
              ".".join(map(str, board.firmware)))),
            ("DELETE FROM performed WHERE station = ?", (_text(board.node),)),
        ])

    def retire(self, serial: bytes) -> None:
        with self._lock:
            row = self._db.execute("SELECT node FROM boards WHERE serial = ?", (serial,)).fetchone()
        if row is None:
            raise StoreError("no board of that serial has a place here")
        self._write([("DELETE FROM boards WHERE serial = ?", (serial,)),
                     ("DELETE FROM performed WHERE station = ?", (row[0],))])

    def show(self, node: Iterable[int], shown: str) -> None:
        self._write([("UPDATE boards SET shown = ? WHERE node = ? AND shown != ?",
                      (shown, _text(node), shown))])

    # -- homes --------------------------------------------------------------------------
    def home(self, path: Iterable[int]) -> Home | None:
        where = _text(path)
        with self._lock:
            found = self._db.execute("SELECT anchor FROM homes WHERE home = ?", (where,)).fetchone()
            if found is None:
                return None
            rows = self._db.execute("SELECT layer, grp, iteration, raw FROM home_rows "
                                    "WHERE home = ?", (where,)).fetchall()
        return Home(tuple(path),
                    {(layer, group, iteration): json.loads(raw)
                     for layer, group, iteration, raw in rows},
                    frozenset(tuple(address) for address in json.loads(found[0])))

    def keep_home(self, home: Home) -> None:
        """Take a copy of a home in place of the one held, if one is. Refused while a
        call is kept for that home: those calls were performed on the copy held. The home
        is in fault no longer: a person has put the pair right."""
        where = _text(home.path)
        statements: list[tuple[str, tuple]] = [
            ("DELETE FROM home_rows WHERE home = ?", (where,)),
            ("INSERT INTO homes (home, anchor) VALUES (?, ?) ON CONFLICT (home) DO UPDATE "
             "SET anchor = excluded.anchor", (where, json.dumps(sorted(home.anchor)))),
            ("DELETE FROM faults WHERE home = ?", (where,)),
        ]
        statements += [
            ("INSERT INTO home_rows VALUES (?, ?, ?, ?, ?)",
             (where, *address, json.dumps(raw, ensure_ascii=False, separators=(",", ":"))))
            for address, raw in home.rows.items()]
        with self._lock:
            kept = self.owed(home.path)
            if kept:
                raise StoreError(
                    f"{kept} call(s) are kept for {where}, performed on the copy held. Let "
                    "them be passed on, or set them aside, before a new copy is given")
            self._write(statements)

    def homes(self) -> list[tuple[tuple[int, ...], int, str]]:
        """Each home kept: its path, how many rows its copy holds, and its fault if any."""
        with self._lock:
            rows = self._db.execute(
                "SELECT h.home, (SELECT count(*) FROM home_rows r WHERE r.home = h.home), "
                "coalesce((SELECT why FROM faults f WHERE f.home = h.home), '') "
                "FROM homes h ORDER BY h.home").fetchall()
        return [(parse_path(home), count, fault) for home, count, fault in rows]

    def fault(self, path: Iterable[int]) -> str:
        """Why the home at ``path`` is in fault, or ``""`` when it is not."""
        with self._lock:
            row = self._db.execute("SELECT why FROM faults WHERE home = ?",
                                   (_text(path),)).fetchone()
        return row[0] if row else ""

    def set_fault(self, path: Iterable[int], why: str) -> None:
        """Show the home at ``path`` as faulted. ``why`` is never empty: an empty one
        would read as no fault."""
        self._write([("INSERT OR REPLACE INTO faults VALUES (?, ?)",
                      (_text(path), why or "out of step with the instance"))])

    # -- calls --------------------------------------------------------------------------
    def remembered(self, station: Iterable[int]) -> Remembered | None:
        with self._lock:
            row = self._db.execute("SELECT number, digest, answer, owed FROM performed "
                                   "WHERE station = ?", (_text(station),)).fetchone()
        return Remembered(row[0], bytes(row[1]), bytes(row[2]), row[3]) if row else None

    def full(self, octets: int) -> bool:
        with self._lock:
            count, size = self._db.execute(
                "SELECT count(*), coalesce(sum(length(call)), 0) FROM calls").fetchone()
        return count >= MOST_CALLS or size + octets > MOST_OCTETS

    def accept(self, station: Iterable[int], number: int, digest: bytes, answer: bytes, *,
               home: Iterable[int] | None = None, changed: Mapping[Address, Any] | None = None,
               call: str | None = None, said: int | None = None) -> int:
        """One call, taken whole: the rows it changed in its home's copy, the call kept
        for the instance (when ``call`` is given), and what was answered, remembered so
        that the same call is answered the same way again and performed once. Returns the
        kept call's id, or 0 when nothing was kept."""
        where, who = _text(home), _text(station)
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                for address, raw in (changed or {}).items():
                    if raw is None:
                        self._db.execute(
                            "DELETE FROM home_rows WHERE home = ? AND layer = ? AND grp = ? "
                            "AND iteration = ?", (where, *address))
                    else:
                        self._db.execute(
                            "INSERT OR REPLACE INTO home_rows VALUES (?, ?, ?, ?, ?)",
                            (where, *address,
                             json.dumps(raw, ensure_ascii=False, separators=(",", ":"))))
                kept = 0
                if call is not None:
                    kept = self._db.execute(
                        "INSERT INTO calls (home, station, number, digest, call, said) "
                        "VALUES (?, ?, ?, ?, ?, ?)",
                        (where, who, number, digest, call, said)).lastrowid
                self._db.execute(
                    "INSERT OR REPLACE INTO performed VALUES (?, ?, ?, ?, ?)",
                    (who, number, digest, answer, kept if said is None else 0))
                self._db.execute("COMMIT")
            except BaseException:
                self._db.execute("ROLLBACK")
                raise
        return kept

    def first_owed(self) -> Kept | None:
        """The call kept longest whose home is not in fault: the next one to pass on."""
        with self._lock:
            row = self._db.execute(
                "SELECT c.id, c.home, c.station, c.number, c.digest, c.call, c.said FROM calls c "
                "WHERE c.home NOT IN (SELECT home FROM faults) ORDER BY c.id LIMIT 1").fetchone()
        return None if row is None else self._kept(row)

    @staticmethod
    def _kept(row: tuple) -> Kept:
        return Kept(row[0], parse_path(row[1]), parse_path(row[2]), row[3], bytes(row[4]),
                    row[5], row[6])

    def owed(self, home: Iterable[int] | None = None) -> int:
        """How many calls are kept for the instance: for one home, or in all."""
        with self._lock:
            if home is None:
                return self._db.execute("SELECT count(*) FROM calls").fetchone()[0]
            return self._db.execute("SELECT count(*) FROM calls WHERE home = ?",
                                    (_text(home),)).fetchone()[0]

    def kept_for(self, home: Iterable[int]) -> list[Kept]:
        """Every call kept for one home, in the order it was taken."""
        with self._lock:
            rows = self._db.execute(
                "SELECT id, home, station, number, digest, call, said FROM calls "
                "WHERE home = ? ORDER BY id", (_text(home),)).fetchall()
        return [self._kept(row) for row in rows]

    def set_aside(self, kept: Iterable[Kept]) -> None:
        """Take calls out of the queue: a person has them in a file and will judge them.
        A station whose last call was one of them is answered afresh when it sends it
        again, instead of being told *later* for a call nobody is going to pass on."""
        statements: list[tuple[str, tuple]] = []
        for one in kept:
            statements.append(("DELETE FROM calls WHERE id = ?", (one.id,)))
            statements.append(("DELETE FROM performed WHERE station = ? AND owed = ?",
                               (_text(one.station), one.id)))
        self._write(statements)

    def settle(self, kept: Kept, answer: bytes | None = None) -> None:
        """The instance has answered a kept call. For one the node could not decide,
        ``answer`` is the instance's, and it becomes what that call is answered with when
        its station sends it again (if it is still the last call of that station)."""
        statements: list[tuple[str, tuple]] = [("DELETE FROM calls WHERE id = ?", (kept.id,))]
        if answer is not None:
            statements.append(("UPDATE performed SET answer = ?, owed = 0 WHERE station = ? "
                               "AND owed = ?", (answer, _text(kept.station), kept.id)))
        self._write(statements)

    # -- files --------------------------------------------------------------------------
    def keep_file(self, digest: bytes, home: Iterable[int], size: int, path: str) -> None:
        self._write([("INSERT OR REPLACE INTO files VALUES (?, ?, ?, ?)",
                      (digest, _text(home), size, path))])

    def file(self, digest: bytes) -> tuple[tuple[int, ...], int, str] | None:
        with self._lock:
            row = self._db.execute("SELECT home, size, path FROM files WHERE digest = ?",
                                   (digest,)).fetchone()
        return (parse_path(row[0]), row[1], row[2]) if row else None

    # -- what the node shows, and what it is asked --------------------------------------
    def show_waiting(self, hellos: Iterable[wire.Hello]) -> None:
        statements: list[tuple[str, tuple]] = [("DELETE FROM waiting", ())]
        statements += [("INSERT OR REPLACE INTO waiting VALUES (?, ?, ?, ?, ?)",
                        (hello.serial, hello.key, hello.station_kind,
                         ".".join(map(str, hello.firmware)), hello.behind))
                       for hello in hellos]
        self._write(statements)

    def waiting(self) -> list[tuple[bytes, bytes, int, str, str]]:
        with self._lock:
            rows = self._db.execute("SELECT serial, key, kind, firmware, behind FROM waiting "
                                    "ORDER BY serial, key").fetchall()
        return [(bytes(serial), bytes(key), kind, firmware, behind)
                for serial, key, kind, firmware, behind in rows]

    def order(self, what: str, body: Mapping[str, Any]) -> int:
        with self._lock:
            return self._db.execute("INSERT INTO orders (what, body) VALUES (?, ?)",
                                    (what, json.dumps(dict(body)))).lastrowid

    def orders(self) -> list[Order]:
        with self._lock:
            rows = self._db.execute("SELECT id, what, body FROM orders WHERE state = 'asked' "
                                    "ORDER BY id").fetchall()
        return [Order(row[0], row[1], json.loads(row[2])) for row in rows]

    def ordered(self, order: Order, *, done: bool, said: str = "") -> None:
        self._write([("UPDATE orders SET state = ?, said = ? WHERE id = ?",
                      ("done" if done else "refused", said, order.id))])

    def order_state(self, order_id: int) -> tuple[str, str]:
        with self._lock:
            row = self._db.execute("SELECT state, said FROM orders WHERE id = ?",
                                   (order_id,)).fetchone()
        return (row[0], row[1]) if row else ("", "")

    def say(self, about: str, text: str) -> None:
        """One line the node shows about itself (``about``: ``instance``, ``bus``)."""
        if self._meta("says " + about) != text:
            self._write([("INSERT OR REPLACE INTO meta VALUES (?, ?)", ("says " + about, text))])

    def said(self, about: str) -> str:
        return self._meta("says " + about)


__all__ = ["MOST_CALLS", "MOST_OCTETS", "SCHEMA", "Kept", "Order", "Placed", "Remembered",
           "Store", "StoreError"]
