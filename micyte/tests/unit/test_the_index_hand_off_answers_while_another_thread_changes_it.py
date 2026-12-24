"""A kept index build is handed on while another thread changes the kept builds.

side-2026-11-03-0019 keeps a whole build of a tenant's index projection that the write lock
kept from being persisted (`_UNPERSISTED_INDEX_BUILDS`, one per (store, tenant)) for the reads
queued behind it. `_hand_off_index_build` keeps or forgets one under that key's build lock
(`_index_build_lock`): the reads of ONE key are serialized, the reads of two keys are not, so a
process that reads two stores (or two tenants of one) can be in it twice at once. It passed
over the live dict twice: once to drop the keys whose store is gone, stat-ing each key's path
(an os.stat, which lets another thread run), and once to evict past the bound
(`next(iter(builds))`, and a switch can fall between the two calls). A pass over a dict that
another thread changed meanwhile raises "dictionary changed size during iteration"; a pick from
a dict another thread emptied raises StopIteration; and a pick made after other threads
changed the dict can take the build this call was just asked to keep.

Measured by side-2026-11-03-0019's second independent verifier, with no instrumentation
(`probes/p_handoff_race.py` in this branch's evidence): 4 threads, each keeping and forgetting
the build of its own existing store, raised RuntimeError 188 and 169 times in 200,000 calls at
a 1 us switch interval and 2 times at the default 5 ms; with snapshots of the keys, 0.

These tests do not wait for an interleaving. Inside one call of the real helper, on the real
dict, each runs what another thread's whole call does while this one is at one point of it,
through the name the helper calls at that point:

- at the stat of its dead-path pass (`Path(...).exists()`): another store's keep, and
  another's forget;
- at the pick of its bound loop (`next(...)`): the same two;
- after its bound check, before the pick (`len(...)`): another store's forget and another's
  keep, after which this call's build is the oldest kept and the bound already holds; and
  every other store's forget with another's eviction of this call's build, after which
  nothing is left to pick.

Each test also asserts that its point was reached, so a helper that stops statting, picking or
bounding fails here rather than passing. The rules held are `_remember_index`'s, as
side-2026-11-03-0026 gives them to the adapter's memos: every pass is over a snapshot of the
keys (``list(...)``), and the pick, from such a snapshot, never evicts what the call was just
asked to keep (``next(iter(list(...)), key)``).
"""

from __future__ import annotations

import builtins
import sys
import tempfile
import unittest
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from micyte.adapters.sql import datum_store as ds

TENANT = "fnd"
#: The store whose build the call under test keeps.
HELD = 2


class _Once:
    """``other``, run the first time the helper reaches the point it is installed at: what
    another thread's call does while this one is there. Later calls, the other callers' own
    among them, pass straight through."""

    def __init__(self, other: Callable[[], Any]) -> None:
        self.other = other
        self.reached = False

    def __call__(self) -> None:
        if not self.reached:
            self.reached = True
            self.other()


@contextmanager
def at_its_stat(once: _Once) -> Iterator[None]:
    """The helper's `Path`, whose `exists()` runs ``once`` before it stats."""

    class _Path(type(Path())):
        def exists(self, **kwargs: Any) -> bool:
            once()
            return super().exists(**kwargs)

    with mock.patch.object(ds, "Path", _Path):
        yield


@contextmanager
def at_its_pick(once: _Once) -> Iterator[None]:
    """The helper's `next`, which runs ``once`` with the iterator made and nothing taken."""

    def hooked_next(iterator: Any, *default: Any) -> Any:
        once()
        return builtins.next(iterator, *default)

    with mock.patch.object(ds, "next", hooked_next, create=True):
        yield


@contextmanager
def after_its_bound_check(once: _Once) -> Iterator[None]:
    """The helper's `len`, which runs ``once`` after it has counted the kept builds past their
    bound, before the loop's pick reads them."""

    def hooked_len(obj: Any) -> int:
        count = builtins.len(obj)
        if count > ds._GLOBAL_INDEX_CACHE_MAX:
            once()
        return count

    with mock.patch.object(ds, "len", hooked_len, create=True):
        yield


class AKeptBuildIsHandedOnWhileAnotherThreadChangesTheKeptBuilds(unittest.TestCase):
    def setUp(self) -> None:
        self.builds = ds._UNPERSISTED_INDEX_BUILDS
        saved = dict(self.builds)
        self.builds.clear()

        def restore() -> None:
            self.builds.clear()
            self.builds.update(saved)

        self.addCleanup(restore)
        tmp = tempfile.TemporaryDirectory(prefix="index_hand_off_")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.assertEqual(ds._GLOBAL_INDEX_CACHE_MAX, 2, "the cases below are drawn at bound 2")

    def key(self, n: int) -> tuple[str, str]:
        path = self.root / f"store{n}.sqlite3"
        path.touch()           # a store that exists: the dead-path rule drops nothing
        return (str(path.resolve()), TENANT)

    def kept(self, n: int) -> tuple[tuple[Any, int], tuple[list[Any], list[Any]]]:
        """What store ``n``'s read keeps: its build at (the tables' version, door version)."""
        return (((1_000 + n, 1, 1), n), ([["lv.archetype", f"sha256:{n}"]], [{"n": n}]))

    def keep(self, n: int) -> None:
        """Another read of store ``n``: the lock kept its build out, so it is kept."""
        ds._hand_off_index_build(self.key(n), *self.kept(n))

    def forget(self, n: int) -> None:
        """Another read of store ``n``: its build was persisted, so nothing is kept."""
        ds._hand_off_index_build(self.key(n), self.kept(n)[0], None)

    def hand_off_held(self, point: Callable[[_Once], Any], other: Callable[[], Any]) -> None:
        """Keep store HELD's build with ``other`` run at ``point`` of that call: the call must
        return, having reached ``point``."""
        once = _Once(other)
        raised = None
        with point(once):
            try:
                ds._hand_off_index_build(self.key(HELD), *self.kept(HELD))
            except Exception as exc:  # the outcome IS the assertion
                raised = f"{type(exc).__name__}: {exc}"
        self.assertIsNone(raised, "the hand-off raised")
        self.assertTrue(once.reached, f"the hand-off never reached {point.__name__}")

    def assertKept(self, *stores: int) -> None:
        self.assertEqual(self.builds, {self.key(n): self.kept(n) for n in stores})

    def test_held_at_its_stat_it_keeps_while_another_store_keeps(self) -> None:
        self.keep(0)
        self.hand_off_held(at_its_stat, lambda: self.keep(1))
        self.assertKept(1, HELD)

    def test_held_at_its_stat_it_keeps_while_another_store_forgets(self) -> None:
        self.keep(0)
        self.keep(1)
        self.hand_off_held(at_its_stat, lambda: self.forget(0))
        self.assertKept(1, HELD)

    def test_held_at_its_pick_it_keeps_while_another_store_keeps(self) -> None:
        self.keep(0)
        self.keep(1)
        self.hand_off_held(at_its_pick, lambda: self.keep(3))
        self.assertKept(HELD, 3)

    def test_held_at_its_pick_it_keeps_while_another_store_forgets(self) -> None:
        self.keep(0)
        self.keep(1)
        self.hand_off_held(at_its_pick, lambda: self.forget(0))
        self.assertKept(1, HELD)

    def test_held_after_its_bound_check_it_never_evicts_what_it_was_asked_to_keep(self) -> None:
        """Between its bound check and its pick, another store's read forgets and another's
        keeps (its own eviction takes store 1): this call's build is now the oldest kept, and
        the bound holds. Picked from the dict as it then is, the oldest was this call's own
        build, so the read queued behind it built again."""

        def others() -> None:
            self.forget(0)
            self.keep(3)

        self.keep(0)
        self.keep(1)
        self.hand_off_held(after_its_bound_check, others)
        self.assertKept(HELD, 3)

    def test_held_after_its_bound_check_it_returns_when_nothing_is_left_to_pick(self) -> None:
        """Between its bound check and its pick, every other store's read forgets, and another
        keeps two builds whose evictions take this call's: nothing is left to pick
        (`next(iter(builds))` raised StopIteration)."""

        def others() -> None:
            self.forget(0)
            self.forget(1)
            self.keep(3)
            self.keep(4)       # its eviction takes HELD's, the oldest
            self.forget(3)
            self.forget(4)

        self.keep(0)
        self.keep(1)
        self.hand_off_held(after_its_bound_check, others)
        self.assertKept()


if __name__ == "__main__":
    unittest.main()
