"""Take and restore a snapshot of a WAL-mode store, through SQLite rather than the filesystem.

The capability half of what `fnd_app/scripts/_authority_backup.py` documents at length.
It lived there alone until 2026-08-26, which put it out of reach of the one caller that
needed it most: :mod:`micyte.adapters.sql.datum_workbook_apply` is in the public package
and cannot import from `fnd_app`, so it used ``shutil.copy2`` — for the backup AND for
both restore arms.

## Why `copy2` cannot back this store up

In WAL mode the main database file is only brought up to date at a checkpoint. Committed
transactions live in the ``-wal`` sidecar until then, and ``copy2`` copies the main file
alone, so a copy taken while the WAL is hot silently omits every transaction since the
last checkpoint. The result is not visibly broken — ``PRAGMA integrity_check`` returns
``ok``, because every page that IS present is internally consistent, and the tables are
simply not there.

## Why the RESTORE was worse than the backup

A bad backup fails when you try to use it. A bad restore fails while you are already
using it, and this one is reached only on a path where an apply has ALREADY failed:

    except Exception as exc:
        shutil.copy2(backup_path, authority_db)      # <- the recovery

Copying a file over a live WAL-mode database leaves the newer ``-wal`` and ``-shm``
sidecars sitting beside the older main file it just wrote. SQLite opens that pair and
replays the WAL on top — frames written against a different page history — and what comes
out is neither the backup nor the state before the restore. `copy2` is also not atomic, so
it can tear pages rather than merely omitting them.

The applier's own module docstring is what makes this load-bearing. It states the
non-atomicity of a multi-document cascade and then names the mitigation: *"the mandatory
pre-write backup + post-write verify + restore-on-failure"*. The entire safety story for
a partially-applied migration is the restore, and the restore was the one call that could
not perform it.

## What replaces it

``VACUUM INTO`` for the snapshot: it reads through a single read transaction, WAL
included, and writes a complete defragmented database. It works from a read-only
connection, so it is safe against a live store without stopping the portal.

``Connection.backup`` for the restore: page-by-page through the SQLite engine, which
takes the proper locks and leaves the destination's WAL coherent instead of stale beside
it. A ``wal_checkpoint(TRUNCATE)`` afterwards empties the sidecar so nothing from the
abandoned attempt can be replayed.

Both raise rather than falling back to a file copy. A silently-degraded copy is the exact
failure this module exists to prevent, so a caller that cannot get a good one should stop
before it starts writing.
"""

from __future__ import annotations

import os
import sqlite3
from contextlib import closing, suppress
from pathlib import Path

from ._sqlite import sqlite_uri

__all__ = [
    "RestoredButVersionNotRaised",
    "SnapshotError",
    "consistent_copy",
    "restore_from_snapshot",
]


class SnapshotError(RuntimeError):
    """A snapshot could not be taken, or could not be proved good."""


class RestoredButVersionNotRaised(SnapshotError):
    """The restore put the snapshot's pages back, and only the door version could not be
    raised past ``held``, the largest value the store held before the restore (``cause`` is
    the SQLite error). The store holds the snapshot's rows, so a caller that reports the
    restore reports a restore. What it does not hold is a version past the restore: a memo
    filled before the restore can answer for the restored store once later doors bring the
    version back to the value it carries, with only the main file's mtime to tell them
    apart, until the processes that read the store restart."""

    def __init__(self, live: Path, snapshot: Path, held: int, cause: BaseException) -> None:
        self.live, self.snapshot, self.held, self.cause = live, snapshot, held, cause
        super().__init__(
            f"{live} is restored from {snapshot}, but its door version was not raised past "
            f"{held} ({cause}): only the main file's mtime tells a memo filled before the "
            "restore from the restored store, so restart the processes that read it")


def _table_names(conn: sqlite3.Connection) -> set[str]:
    return {r[0] for r in conn.execute(
        "select name from sqlite_master where type='table'")}


def consistent_copy(db: Path, dest: Path) -> Path:
    """Copy `db` to `dest` as a transactionally consistent snapshot. NO naming rule.

    Retention is a deployment policy and lives with the deployment:
    `fnd_app.scripts._authority_backup.backup_authority_store` wraps this with the one
    rule that a RETAINED backup's filename must carry a stamp the retention ranker can
    read. A caller that wants a WAL-safe copy without wanting a retained backup wants
    this, which is a different job and says so.
    """
    db = Path(db)
    dest = Path(dest)
    if dest.exists():
        raise FileExistsError(
            f"{dest} already exists; VACUUM INTO will not overwrite a snapshot.")
    dest.parent.mkdir(parents=True, exist_ok=True)

    source = sqlite3.connect(sqlite_uri(db), uri=True)
    try:
        expected = _table_names(source)
        # Bound, never spliced into the SQL, as the operator scripts' backups are
        # (fnd_app/tests/architecture/test_a_scripts_backup_lands_where_it_says.py holds both).
        # Absolute: on this uri=True connection SQLite reads a target that begins file: as a
        # URI, so a relative file:rel/... went to rel/. The path's own bytes, cast to TEXT: a
        # str under a directory whose name is not UTF-8 cannot be encoded (the format this
        # replaced raised UnicodeEncodeError there), and SQLite refuses a BLOB filename.
        source.execute("VACUUM INTO CAST(? AS TEXT)", (os.fsencode(dest.absolute()),))
    finally:
        source.close()

    # On a store whose text is UTF-16 SQLite takes the name through UTF-16, which cannot hold
    # a byte that is not UTF-8: the copy went under the name with U+FFFD in that byte's place,
    # or nowhere. The check below would open, and so create, an empty file at `dest`.
    if not dest.is_file():
        raise SnapshotError(f"snapshot did not land at {dest}; refusing to call it good.")

    # A snapshot nobody opened is a snapshot nobody knows is good. This is the check that
    # `copy2` passes while missing every table, so it asserts the TABLE SET too and not
    # just the integrity verdict.
    check = sqlite3.connect(sqlite_uri(dest, "immutable=1"), uri=True)
    try:
        verdict = check.execute("PRAGMA integrity_check").fetchone()[0]
        got = _table_names(check)
    finally:
        check.close()
    if verdict != "ok":
        raise SnapshotError(f"snapshot {dest} failed integrity_check: {verdict}")
    if got != expected:
        raise SnapshotError(
            f"snapshot {dest} is missing {sorted(expected - got)}; refusing to call it good.")
    return dest


def restore_from_snapshot(snapshot: Path, live: Path) -> None:
    """Put `snapshot`'s contents back into `live`, through SQLite.

    Never a file copy. See the module docstring: overwriting the main file leaves the
    newer `-wal` beside the older pages it just wrote, and SQLite replays it.

    The destination keeps its identity — same file, same inode, same journal mode — so
    open handles and the sidecars stay coherent. The TRUNCATE checkpoint at the end
    empties the WAL, which is what guarantees no frame from the abandoned attempt can be
    replayed on top of the restored pages.

    The store's DOOR VERSION (``PRAGMA user_version``: every door raises it inside its own
    commit, and every memo of the store is stamped with it beside the main file's mtime;
    :func:`.datum_store._door_version`) comes back with the snapshot's header, where it stood
    before the doors this restore undoes. The next door commit, in any process, then raised
    it to a value a memo filled during those doors carries, and only the mtime told the two
    stores apart. So the restore leaves it past every value the store held before it and
    past the snapshot's: read while the backup holds the store's write lock (a door that was
    committing when the restore began is counted; a rollback-journal store cannot be read
    then, and the version read before the backup stands), and raised in the write transaction
    right after the backup's, before the checkpoint. The checkpoint can take long: while a
    reader holds a snapshot of the store from before the restore, it waits for that reader,
    up to the busy timeout (5 s). Raised before it, the version is past the restore for every
    reader during that wait, and stays past it if the checkpoint fails or the process dies
    in it; raised after it, the store would read the snapshot's version for the whole wait,
    and keep it then. A door waiting
    for the lock can commit between the backup's commit and the raise; the version it
    commits is one the store held, until the raise lands past it. If the raise fails, the
    checkpoint still runs and :class:`RestoredButVersionNotRaised` says the store is
    restored and its version is not.
    """
    from .datum_store import _door_version, _raise_door_version  # what the door version is

    snapshot = Path(snapshot)
    live = Path(live)
    if not snapshot.exists():
        raise SnapshotError(f"snapshot missing, cannot restore: {snapshot}")

    source = sqlite3.connect(sqlite_uri(snapshot), uri=True)
    try:
        target = sqlite3.connect(str(live))
        try:
            held = [_door_version(target)]

            def read_while_the_backup_holds_the_lock(status: int, remaining: int, total: int) -> None:
                # A step that leaves pages to copy keeps the store's write lock until the last
                # step commits, so no door commits between this read and the restore. A WAL
                # store is read without waiting for that lock; a rollback-journal store is
                # locked whole while the backup writes it, so the read fails at once (with the
                # busy timeout it waited 5 s on every restore, then failed) and the version
                # read before the backup stands.
                if status == sqlite3.SQLITE_OK and len(held) == 1:
                    with suppress(sqlite3.Error), closing(
                            sqlite3.connect(sqlite_uri(live), uri=True, timeout=0)) as probe:
                        held.append(_door_version(probe))

            pages = int(source.execute("PRAGMA page_count").fetchone()[0])
            # Two steps, so that read runs between them (a one-page store has only one).
            source.backup(target, pages=max(1, pages - 1),
                          progress=read_while_the_backup_holds_the_lock)
            try:
                target.execute("BEGIN IMMEDIATE")
                target.execute(f"PRAGMA user_version = {max(*held, _door_version(target))}")
                _raise_door_version(target)
                target.commit()
            except sqlite3.Error as exc:
                target.rollback()
                raise RestoredButVersionNotRaised(live, snapshot, max(held), exc) from exc
            finally:
                # Whether or not the version moved: the checkpoint empties the WAL and moves
                # the main file's mtime, the stamp's other half.
                target.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                target.commit()
        finally:
            target.close()
    finally:
        source.close()
