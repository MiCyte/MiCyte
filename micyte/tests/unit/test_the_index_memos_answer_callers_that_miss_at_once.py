"""Two bounded index memos answer every caller that misses at once, and keep their bound.

`datum_resolve.cached_index` (64 entries; the consumption, offering, product and record
views read it) and `_node_names.name_index_for` (4 entries; every surface that names an
address reads it) evicted in two steps. The eviction chose the oldest entry
(`next(iter(memo))`) and then removed it (`memo.pop(victim)`), and nothing held the memo in
between. The portal serves on one worker with 4 threads (side-2026-11-03-0010). Measured on
cached_index before the fix, over 400,000 calls (4 threads x 5000 calls x 20 rounds, 100
documents): 117 KeyError, 411 "RuntimeError: dictionary changed size during iteration", and
the memo at 77 entries against its bound of 64.

The tests do not wait for an interleaving to happen. The memo below can hold a caller at one
step of a miss, so each test places two callers exactly:

- **choose and remove.** The first caller is held after it chose its victim and before it
  removed it, and the second runs its whole miss. Unlocked, the second removes the same
  victim, and the first caller's removal raises KeyError.
- **take while another changes the memo.** The first caller has made its iterator over the
  memo and is held before it takes the oldest key. The second changes the memo once.
  Unlocked, the first caller raises RuntimeError.
- **check and insert.** The memo has room for one entry. The first caller found the room
  and is held before its insert, and the second runs its whole miss. Unlocked, both insert
  and the memo outgrows its bound. A lock taken only around the eviction passes the first two
  tests and fails this one. That is the lesson of the registry memo's verifier (4ea4e8ee):
  pin the insert as well as the removal.
- **the same key twice.** Two callers missed one key. The first stores it while the second
  is still building. The second must not evict another entry to store a key already there.
- **a hit.** A caller whose key is in the memo answers while a miss is held in its eviction.
  The lock is for the miss path only.

Evidence: agentic evidence/index-cache-race-2026-11-03.
"""

from __future__ import annotations

import hashlib
import sys
import threading
import types
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from micyte.core.datum_ops import datum_resolve as dr
from micyte.tools import _node_names as nn

#: How long the second caller is given while the first is held. Unlocked, its whole miss
#: takes well under a millisecond. Locked, it waits on the lock for the whole window.
_CHANCE = 0.5
#: Only reached if a caller deadlocks. The test then fails instead of hanging the run.
_DEADLOCK = 10.0

FIRST, SECOND, READER = "first-caller", "second-caller", "reader"


class _Hold:
    """One caller held once at one step, until the test releases it."""

    def __init__(self, step: str) -> None:
        self.step = step
        self.armed = True
        self.holding = threading.Event()
        self.release = threading.Event()

    def at(self, step: str) -> None:
        if self.armed and self.step == step:
            self.armed = False
            self.holding.set()
            self.release.wait(_DEADLOCK)


class _HoldingMemo(dict):
    """The memo, with a hook at each step of a miss. A caller (named by its thread) that the
    test gave a hold is held once, at its hold's step:

    ``take``     an iterator over the memo exists and nothing has been taken from it yet;
    ``remove``   the entry to remove is chosen and is still in the memo;
    ``insert``   the caller is about to store its entry;
    ``changed``  the caller's first store or removal has just happened.
    """

    def __init__(self) -> None:
        super().__init__()
        self.holds: dict[str, _Hold] = {}

    def hold(self, caller: str, step: str) -> _Hold:
        self.holds[caller] = _Hold(step)
        return self.holds[caller]

    def at(self, step: str) -> None:
        hold = self.holds.get(threading.current_thread().name)
        if hold is not None:
            hold.at(step)

    def keys_in_order(self) -> list:
        return list(dict.keys(self))

    def __iter__(self):
        return _HeldIterator(self, super().__iter__())

    def pop(self, *args):
        self.at("remove")
        value = super().pop(*args)
        self.at("changed")
        return value

    def popitem(self, *args):
        self.at("remove")
        item = super().popitem(*args)
        self.at("changed")
        return item

    def __delitem__(self, key) -> None:
        self.at("remove")
        super().__delitem__(key)
        self.at("changed")

    def __setitem__(self, key, value) -> None:
        self.at("insert")
        super().__setitem__(key, value)
        self.at("changed")


class _HeldIterator:
    def __init__(self, memo: _HoldingMemo, keys) -> None:
        self._memo, self._keys = memo, keys

    def __iter__(self):
        return self

    def __next__(self):
        self._memo.at("take")
        return next(self._keys)


def _thread(name: str, call, arg, answers: dict, raised: dict) -> threading.Thread:
    def run() -> None:
        try:
            answers[name] = call(arg)
        except Exception as exc:  # the assertions name it
            raised[name] = exc

    return threading.Thread(target=run, name=name, daemon=True)


class _TwoCallers:
    """The placements, written once for both memos. A subclass fills its memo, calls it,
    builds a key while held, and says what each caller should have been answered."""

    memo: _HoldingMemo
    bound: int

    def fill(self, count: int) -> list:
        """Fill the memo with ``count`` entries, the last named ``filled-last``; their keys,
        oldest first."""
        raise NotImplementedError

    def call(self, key: str):
        raise NotImplementedError

    def held_in_its_build(self, key: str, hold: _Hold):
        """Call for ``key`` from a caller that is held while it builds."""
        raise NotImplementedError

    def assert_answered(self, answer, key: str) -> None:
        raise NotImplementedError

    def race(self, first_step: str, second_step: str | None = None):
        """The first caller misses "one" and is held at ``first_step``. The second misses
        "two" and is given ``_CHANCE`` (held at ``second_step``, if one is given). Then the
        first is released, then the second."""
        answers: dict = {}
        raised: dict = {}
        first_hold = self.memo.hold(FIRST, first_step)
        second_hold = self.memo.hold(SECOND, second_step) if second_step else None
        first = _thread(FIRST, self.call, "one", answers, raised)
        second = _thread(SECOND, self.call, "two", answers, raised)
        first.start()
        self.assertTrue(first_hold.holding.wait(_DEADLOCK),
                        f"premise: the first caller reached the step '{first_step}' of a miss")
        second.start()
        if second_hold is not None:
            second_hold.holding.wait(_CHANCE)
        else:
            second.join(_CHANCE)
        first_hold.release.set()
        first.join(_DEADLOCK)
        if second_hold is not None:
            second_hold.release.set()
        second.join(_DEADLOCK)
        self.assertFalse(first.is_alive() or second.is_alive(), "a caller never returned")
        self.assertEqual(raised, {}, "a caller raised")
        self.assert_answered(answers[FIRST], "one")
        self.assert_answered(answers[SECOND], "two")
        self.assertLessEqual(len(self.memo), self.bound, "the memo outgrew its bound")

    def test_a_caller_held_between_choosing_and_removing_its_victim_still_answers(self):
        self.fill(self.bound)
        self.race("remove")

    def test_a_caller_held_with_its_iterator_over_the_memo_still_answers(self):
        self.fill(self.bound)
        self.race("take", "changed")

    def test_two_callers_that_found_room_for_one_leave_the_memo_at_its_bound(self):
        self.fill(self.bound - 1)
        self.race("insert")

    def test_a_second_miss_of_a_key_just_stored_evicts_nothing(self):
        filled = self.fill(self.bound)
        hold = _Hold("build")
        answers: dict = {}
        raised: dict = {}
        second = _thread(SECOND, lambda key: self.held_in_its_build(key, hold), "one",
                         answers, raised)
        first = _thread(FIRST, self.call, "one", answers, raised)
        second.start()
        self.assertTrue(hold.holding.wait(_DEADLOCK),
                        "premise: the second caller missed and is held in its build")
        first.start()
        first.join(_DEADLOCK)
        stored = self.memo.keys_in_order()
        hold.release.set()
        second.join(_DEADLOCK)
        self.assertFalse(first.is_alive() or second.is_alive(), "a caller never returned")
        self.assertEqual(raised, {}, "a caller raised")
        self.assert_answered(answers[FIRST], "one")
        self.assert_answered(answers[SECOND], "one")
        self.assertEqual(stored[:-1], filled[1:],
                         "premise: the first caller evicted the oldest entry to store its key")
        # The second caller found the key stored, and evicted nothing to store it again.
        self.assertEqual(self.memo.keys_in_order(), stored,
                         "an entry was evicted for a key the memo already held")

    def test_a_hit_is_not_held_behind_a_miss(self):
        filled = self.fill(self.bound)
        first_hold = self.memo.hold(FIRST, "remove")
        answers: dict = {}
        raised: dict = {}
        first = _thread(FIRST, self.call, "one", answers, raised)
        reader = _thread(READER, self.call, "filled-last", answers, raised)
        first.start()
        self.assertTrue(first_hold.holding.wait(_DEADLOCK),
                        "premise: the first caller is held in its eviction")
        self.assertNotEqual(filled[-1], filled[0], "premise: the reader's key is not the victim")
        reader.start()
        reader.join(_CHANCE)
        answered_while_held = not reader.is_alive()
        first_hold.release.set()
        first.join(_DEADLOCK)
        reader.join(_DEADLOCK)
        self.assertEqual(raised, {}, "a caller raised")
        self.assertTrue(answered_while_held, "a hit waited for a miss's eviction")
        self.assert_answered(answers[READER], "filled-last")


# --- datum_resolve.cached_index ------------------------------------------------------


class _Document:
    """A document whose one definition row names node ``1-1``. Given a hold, it holds the
    caller named SECOND when that caller reads its rows, which is the first thing a build
    does."""

    def __init__(self, name: str, hold: _Hold | None = None) -> None:
        digest = hashlib.sha256(name.encode("ascii")).hexdigest()
        self.document_id = f"lv.x.example.{name.replace('-', '_')}.{digest}"
        self.label = f"label of {name}"
        head = ["4-2-1", dr.Markers.NODE_ID, "1-1", dr.Markers.TITLE, dr.encode_label("x")]
        self._rows = (types.SimpleNamespace(raw=[head, [self.label]]),)
        self._hold = hold

    @property
    def rows(self):
        if self._hold is not None and threading.current_thread().name == SECOND:
            self._hold.at("build")
        return self._rows


class CachedIndexAnswersCallersThatMissAtOnce(_TwoCallers, unittest.TestCase):
    bound = dr._INDEX_CACHE_MAX

    def setUp(self) -> None:
        self.memo = _HoldingMemo()
        patcher = mock.patch.object(dr, "_INDEX_CACHE", self.memo)
        patcher.start()
        self.addCleanup(patcher.stop)
        names = ["one", "two", "filled-last", *(f"filled-{n}" for n in range(self.bound))]
        self.documents = {name: _Document(name) for name in names}
        self.assertEqual(dr.NameIndex(self.documents["one"]).resolve("1-1"), "label of one",
                         "premise: the row is a definition row the index reads")

    def fill(self, count: int) -> list:
        for n in range(count):
            self.call("filled-last" if n == count - 1 else f"filled-{n}")
        self.assertEqual(len(self.memo), count, "premise: the memo holds what was filled")
        return self.memo.keys_in_order()

    def call(self, key: str):
        return dr.cached_index(self.documents[key])

    def held_in_its_build(self, key: str, hold: _Hold):
        twin = _Document(key, hold)
        assert twin.document_id == self.documents[key].document_id, "premise: one key"
        return dr.cached_index(twin)

    def assert_answered(self, answer, key: str) -> None:
        self.assertEqual(answer.resolve("1-1"), f"label of {key}", f"{key} was answered wrongly")


# --- _node_names.name_index_for ------------------------------------------------------


class _Store:
    """A store at one version. The build is replaced below, so nothing is read from it."""

    def memo_stamp(self):
        return (1, 0)


class NameIndexAnswersCallersThatMissAtOnce(_TwoCallers, unittest.TestCase):
    bound = nn._INDEX_CACHE_MAX

    def setUp(self) -> None:
        self.memo = _HoldingMemo()
        self.store = _Store()
        self.build_holds: dict[str, _Hold] = {}
        for patcher in (mock.patch.object(nn, "_INDEX_CACHE", self.memo),
                        mock.patch.object(nn, "build_name_index", self.build)):
            patcher.start()
            self.addCleanup(patcher.stop)

    def build(self, store, *, tenant_id, sandbox, registry, msn_id=""):
        hold = self.build_holds.get(sandbox)
        if hold is not None and threading.current_thread().name == SECOND:
            hold.at("build")
        return types.SimpleNamespace(built_for=sandbox)

    def fill(self, count: int) -> list:
        for n in range(count):
            self.call("filled-last" if n == count - 1 else f"filled-{n}")
        self.assertEqual(len(self.memo), count, "premise: the memo holds what was filled")
        return self.memo.keys_in_order()

    def call(self, key: str):
        return nn.name_index_for(self.store, tenant_id="tenant", sandbox=key, registry=None)

    def held_in_its_build(self, key: str, hold: _Hold):
        self.build_holds[key] = hold
        return self.call(key)

    def assert_answered(self, answer, key: str) -> None:
        self.assertEqual(answer.built_for, key, f"{key} was answered wrongly")


if __name__ == "__main__":
    unittest.main()
