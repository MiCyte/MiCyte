"""The store adapter's three memos answer while another thread changes them, and a door whose
write committed returns.

side-2026-11-03-0026. `datum_store` keeps three module-level memos: the catalog (bound 2), the
index projection (bound 2) and one sandbox's documents (bound 32). Each `_remember_*` helper
passed over its memo's dict twice: once to drop the keys whose store is gone, stat-ing each
key's path (an os.stat, which lets another thread run), and once to evict past the bound
(`next(iter(memo))`). `_forget_sandboxes`, which every door calls after its commit, passed over
the sandbox memo to find its tenant's keys. The doors pop the catalog and index keys with no
lock, and the portal serves on 4 threads. A pass over a dict that another thread changed
meanwhile raises "dictionary changed size during iteration" (or "... keys changed ..."), so:

- a read that had its answer raised instead of returning it;
- a door whose write had COMMITTED raised from its forget. Its caller saw a failure, and a retry
  was refused: "already exists" for a create, "document_id not in the store" for an append,
  which had re-keyed the document.

Measured at f73caf2a and 0d89b4f3, with no instrumentation, 4 threads (evidence
adapter-memo-iteration-2026-11-03): the sandbox helpers raised 1,462 times in 80,000 calls
at the default switch interval (10,940 at 1 us), and the index and catalog helpers 105 and
92 times in 200,000 calls against a door's pop of their one live-shaped key.

The tests do not wait for an interleaving. Each holds one caller at one bytecode instruction
of the real helper, on the real memo dict, through `sys.monitoring` INSTRUCTION events on the
helper's code object, while a second caller runs:

- at the `Path(...).exists()` call of a remember's dead-path pass (the stat), while another
  caller remembers a new key, and while a door forgets;
- at the `next(...)` call of a remember's bound loop, the same two; and before its pick, while
  doors' forgets empty the memo (the pick then had nothing to take: StopIteration), for each
  of the three memos;
- at a back-edge of `_forget_sandboxes`'s pass (its loop calls nothing: the eval breaker on a
  back-edge is where CPython switches threads), while a reader remembers and while a second
  door forgets;
- through the doors on a temp store: a create, an append, a replace and a delete held in their
  forget while a reader remembers must return, with the write in the store; a sandbox, index
  and catalog read held in their remember while a door commits must answer.

The interleaving is asserted, not assumed: the second caller must have FINISHED while the first
was still held, and the first must have been let go by the test, not by the deadlock bound, or
the test fails. So a run too starved to interleave (a loaded host) fails loudly instead of
passing at the defect. When the held caller was released after a fixed 0.5 s whatever the
second had done, 4 to 7 of the 22 failures at f73caf2a passed with that window at 0 s (6 runs),
and up to 7 with a sibling thread holding the GIL through the window (3 runs).

The instruction offsets are found with `dis` from the helper itself, so a helper that changes
shape keeps its tests; one that loses a step fails its "held" assertion rather than passing.
"""

from __future__ import annotations

import dis
import os
import sqlite3
import sys
import tempfile
import threading
import unittest
from collections.abc import Callable
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from micyte.adapters.sql import SqliteSystemDatumStoreAdapter
from micyte.adapters.sql import datum_store as ds
from micyte.core.datum_documents import AuthoritativeDatumDocument, AuthoritativeDatumDocumentRow
from micyte.core.mss.datum_identity import compute_mss_hash
from micyte.ports.datum_store import AuthoritativeDatumDocumentRequest

#: Only reached if a caller deadlocks. The test then fails instead of hanging the run.
_DEADLOCK = 10.0
#: The longest the second caller is given to finish while the first is held. The wait ends as
#: soon as it finishes (its whole call takes well under a millisecond on a fixture store); one
#: that has not finished by then fails the test, because the interleaving did not happen.
_WINDOW = _DEADLOCK

HELD, OTHER = "held-caller", "other-caller"
TENANT = "fnd"
MSN = "3-2-3"          # synthetic: a public test names no live msn
SANDBOX = "probe"


# --- one caller held at one instruction ------------------------------------------------------

class _Hold:
    def __init__(self, code: Any, offsets: list[int]) -> None:
        self.code = code
        self.offsets = frozenset(offsets)
        self.armed = True
        self.holding = threading.Event()
        self.release = threading.Event()
        #: True when the test let the held caller go; False when the deadlock bound did.
        self.released_by_the_test = False


_HOLDS: dict[str, _Hold] = {}


def _on_instruction(code: Any, offset: int) -> None:
    hold = _HOLDS.get(threading.current_thread().name)
    if hold is not None and hold.armed and code is hold.code and offset in hold.offsets:
        hold.armed = False
        hold.holding.set()
        hold.released_by_the_test = hold.release.wait(_DEADLOCK)
    # None, never sys.monitoring.DISABLE: that would switch the offset off for every thread.


_HELPERS = (ds._remember_catalog, ds._remember_index, ds._remember_sandbox, ds._forget_sandboxes)
_TOOL: list[int] = []


def setUpModule() -> None:
    mon = sys.monitoring
    tool = next((t for t in (3, 4, 2, 0, 5, 1) if mon.get_tool(t) is None), None)
    if tool is None:
        raise RuntimeError("no free sys.monitoring tool id to hold a caller with")
    mon.use_tool_id(tool, "adapter-memo-holds")
    mon.register_callback(tool, mon.events.INSTRUCTION, _on_instruction)
    for helper in _HELPERS:
        mon.set_local_events(tool, helper.__code__, mon.events.INSTRUCTION)
    _TOOL.append(tool)


def tearDownModule() -> None:
    mon = sys.monitoring
    tool = _TOOL.pop()
    for helper in _HELPERS:
        mon.set_local_events(tool, helper.__code__, 0)
    mon.register_callback(tool, mon.events.INSTRUCTION, None)
    mon.free_tool_id(tool)


def _call_offset(instructions: list, start: int) -> int:
    """The CALL that consumes the callable loaded at ``instructions[start]``, past any call
    nested in its arguments (``next(iter(list(memo)), key)``)."""
    depth = 0
    for x in instructions[start + 1:]:
        if x.opname == "LOAD_GLOBAL" and x.argval in ("next", "iter", "list", "tuple", "len"):
            depth += 1
        elif x.opname == "LOAD_ATTR" and x.arg is not None and x.arg & 1:
            depth += 1
        elif x.opname.startswith("CALL"):
            if depth == 0:
                return x.offset
            depth -= 1
    raise AssertionError("no CALL consumes the callable")


def stat_calls(fn: Callable) -> list[int]:
    """Where a remember stats a key: the CALL of `Path(...).exists()`."""
    ins = list(dis.get_instructions(fn))
    return [_call_offset(ins, i) for i, x in enumerate(ins)
            if x.opname == "LOAD_ATTR" and x.argval == "exists"]


def next_calls(fn: Callable) -> list[int]:
    """Where a remember's bound loop takes the oldest key: the CALL of `next(...)`."""
    ins = list(dis.get_instructions(fn))
    return [_call_offset(ins, i) for i, x in enumerate(ins)
            if x.opname == "LOAD_GLOBAL" and x.argval == "next"]


def pick_starts(fn: Callable) -> list[int]:
    """Where a remember's bound loop starts to take the oldest key: its `next` is loaded, its
    bound already checked, nothing of the memo read yet."""
    return [x.offset for x in dis.get_instructions(fn)
            if x.opname == "LOAD_GLOBAL" and x.argval == "next"]


def back_edges(fn: Callable) -> list[int]:
    """The back-edges of the helper's first loop (its comprehension)."""
    ins = list(dis.get_instructions(fn))
    first = next(x for x in ins if x.opname == "FOR_ITER")
    return [x.offset for x in ins if x.opname == "JUMP_BACKWARD" and x.argval == first.offset]


class _Caller:
    def __init__(self, name: str, fn: Callable[[], Any], hold: _Hold | None = None) -> None:
        self.outcome: tuple[str, Any] | None = None
        if hold is not None:
            _HOLDS[name] = hold

        def body() -> None:
            try:
                self.outcome = ("returned", fn())
            except Exception as exc:  # the outcome IS the assertion
                self.outcome = ("raised", f"{type(exc).__name__}: {exc}")
            finally:
                _HOLDS.pop(name, None)

        self.thread = threading.Thread(target=body, name=name, daemon=True)
        self.thread.start()

    def join(self, timeout: float = _DEADLOCK) -> None:
        self.thread.join(timeout)


def release_once_the_other_finished(test: unittest.TestCase, hold: _Hold, held: _Caller,
                                    other: _Caller, where: str) -> None:
    """Let the held caller go once ``other`` has finished; fail unless ``other`` finished while
    the held caller was still held.

    The test is about what the held caller does with what ``other`` changed. A run in which
    ``other`` was too starved to change it in time would otherwise pass at the defect, so the
    interleaving is asserted. The wait ends as soon as ``other`` finishes. Both callers are
    joined before anything is asserted, so a failure here leaves no caller held."""
    other.join(_WINDOW)
    finished = other.outcome is not None
    hold.release.set()
    held.join()
    other.join()
    test.assertFalse(held.thread.is_alive() or other.thread.is_alive(), "a caller deadlocked")
    test.assertTrue(finished, f"the other caller had not finished {_WINDOW} s after it started "
                    f"while the held caller was held in {where}: the interleaving this test is "
                    "about did not happen")
    test.assertTrue(hold.released_by_the_test, f"the held caller was let go in {where} by the "
                    f"{_DEADLOCK} s bound, not by the test: the other may have finished after it")


def held_while(test: unittest.TestCase, fn: Callable[[], Any], helper: Callable,
               offsets: list[int], other: Callable[[], Any]) -> tuple[_Caller, _Caller]:
    """Run ``fn`` held at ``offsets`` of ``helper``; run ``other`` to its end meanwhile (asserted:
    `release_once_the_other_finished`); release; return both callers, joined."""
    test.assertTrue(offsets, f"{helper.__name__} has no such step")
    hold = _Hold(helper.__code__, offsets)
    held = _Caller(HELD, fn, hold)
    if not hold.holding.wait(_DEADLOCK):
        held.join()
        test.fail(f"{helper.__name__} was never held at {sorted(offsets)}: {held.outcome}")
    second = _Caller(OTHER, other)
    release_once_the_other_finished(test, hold, held, second, helper.__name__)
    return held, second


# --- the memos ------------------------------------------------------------------------------

STAMP = (1, 1)


class _Memo:
    """One memo: its dict, its remember, its bound, and the doors' way of forgetting a key."""

    def __init__(self, label: str, root: Path) -> None:
        self.label = label
        self.root = root
        if label == "sandbox":
            self.memo, self.bound = ds._GLOBAL_SANDBOX_CACHE, ds._GLOBAL_SANDBOX_CACHE_MAX
            self.helper = ds._remember_sandbox
        elif label == "index":
            self.memo, self.bound = ds._GLOBAL_INDEX_CACHE, ds._GLOBAL_INDEX_CACHE_MAX
            self.helper = ds._remember_index
        else:
            self.memo, self.bound = ds._GLOBAL_CATALOG_CACHE, ds._GLOBAL_CATALOG_CACHE_MAX
            self.helper = ds._remember_catalog

    def path(self, n: int) -> str:
        path = self.root / f"store{n}.sqlite3"
        path.touch()           # a store that exists: the dead-path rule drops nothing
        return str(path.resolve())

    def key(self, n: int) -> tuple:
        if self.label == "sandbox":   # one store, one tenant, many sandboxes: the live shape
            return (self.path(0), TENANT, f"sandbox{n:03d}", "", 0)
        return (self.path(n), TENANT)

    def remember(self, n: int) -> Callable[[], Any]:
        key, value = self.key(n), f"answer {n}"
        return lambda: self.helper(key, STAMP, value)

    def door_forgets(self, n: int) -> Callable[[], Any]:
        """What a door does after its commit: `_forget_sandboxes`, or the doors' own
        `memo.pop(key, None)` of the catalog and index keys."""
        key = self.key(n)
        if self.label == "sandbox":
            return lambda: ds._forget_sandboxes(key[0], key[1])
        return lambda: self.memo.pop(key, None)

    def doors_empty(self, *ns: int) -> Callable[[], Any]:
        """The doors forget every key ``ns`` names. The sandbox memo's keys are one store's
        tenant, so one door's `_forget_sandboxes` drops them all. The catalog and index memos
        hold one key per store, so each store's door pops its own."""
        if self.label == "sandbox":
            return self.door_forgets(ns[0])
        forgets = [self.door_forgets(n) for n in ns]

        def doors() -> None:
            for forget in forgets:
                forget()

        return doors

    def fill(self, count: int) -> list:
        self.memo.clear()
        for n in range(count):
            self.helper(self.key(n), STAMP, f"answer {n}")
        assert len(self.memo) == count, (self.label, len(self.memo), count)
        return list(self.memo)


class _SavesTheMemos(unittest.TestCase):
    def setUp(self) -> None:
        memos = (ds._GLOBAL_CATALOG_CACHE, ds._GLOBAL_INDEX_CACHE, ds._GLOBAL_SANDBOX_CACHE)
        saved = [dict(memo) for memo in memos]
        for memo in memos:
            memo.clear()

        def restore() -> None:
            for memo, kept in zip(memos, saved, strict=True):
                memo.clear()
                memo.update(kept)

        self.addCleanup(restore)
        tmp = tempfile.TemporaryDirectory(prefix="adapter_memo_holds_")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def assertReturned(self, caller: _Caller, what: str) -> Any:
        self.assertIsNotNone(caller.outcome, f"{what} never finished")
        self.assertEqual(caller.outcome[0], "returned", f"{what}: {caller.outcome[1]}")
        return caller.outcome[1]


class TheRememberHelpersAnswerWhileTheMemoChanges(_SavesTheMemos):
    LABELS = ("catalog", "index", "sandbox")

    def _fill_for_a_pass(self, memo: _Memo) -> list:
        # the catalog and index hold the live store's ONE key; the sandbox memo several
        return memo.fill(1 if memo.label != "sandbox" else 8)

    def test_a_remember_held_at_its_stat_answers_while_another_remembers(self) -> None:
        for label in self.LABELS:
            with self.subTest(memo=label):
                memo = _Memo(label, self.root)
                self._fill_for_a_pass(memo)
                held, other = held_while(self, memo.remember(100), memo.helper,
                                         stat_calls(memo.helper), memo.remember(101))
                self.assertReturned(held, f"{label}: the held remember")
                self.assertReturned(other, f"{label}: the other remember")
                self.assertEqual(memo.memo.get(memo.key(100)), (STAMP, "answer 100"))
                self.assertEqual(memo.memo.get(memo.key(101)), (STAMP, "answer 101"))
                self.assertLessEqual(len(memo.memo), memo.bound)

    def test_a_remember_held_at_its_stat_answers_while_a_door_forgets(self) -> None:
        for label in self.LABELS:
            with self.subTest(memo=label):
                memo = _Memo(label, self.root)
                self._fill_for_a_pass(memo)
                held, door = held_while(self, memo.remember(100), memo.helper,
                                        stat_calls(memo.helper), memo.door_forgets(0))
                self.assertReturned(held, f"{label}: the held remember")
                self.assertReturned(door, f"{label}: the door's forget")
                self.assertNotIn(memo.key(0), memo.memo)
                self.assertEqual(memo.memo.get(memo.key(100)), (STAMP, "answer 100"))

    def test_a_remember_held_in_its_bound_loop_answers_while_another_remembers(self) -> None:
        for label in self.LABELS:
            with self.subTest(memo=label):
                memo = _Memo(label, self.root)
                memo.fill(memo.bound)
                held, other = held_while(self, memo.remember(100), memo.helper,
                                         next_calls(memo.helper), memo.remember(101))
                self.assertReturned(held, f"{label}: the held remember")
                self.assertReturned(other, f"{label}: the other remember")
                self.assertIn(memo.key(101), memo.memo)
                self.assertLessEqual(len(memo.memo), memo.bound)

    def test_a_remember_held_in_its_bound_loop_answers_while_a_door_forgets(self) -> None:
        for label in self.LABELS:
            with self.subTest(memo=label):
                memo = _Memo(label, self.root)
                memo.fill(memo.bound)
                held, door = held_while(self, memo.remember(100), memo.helper,
                                        next_calls(memo.helper), memo.door_forgets(1))
                self.assertReturned(held, f"{label}: the held remember")
                self.assertReturned(door, f"{label}: the door's forget")
                self.assertNotIn(memo.key(1), memo.memo)
                self.assertLessEqual(len(memo.memo), memo.bound)

    def test_a_remember_held_before_its_pick_answers_while_doors_empty_the_memo(self) -> None:
        """Between its bound check and its pick, the doors' forgets can empty the memo: the
        pick has nothing left to take (`next(iter(memo))` raised StopIteration), so it takes the
        caller's own key, which ends the loop. Each memo has its own pick, so each is held."""
        for label in self.LABELS:
            with self.subTest(memo=label):
                memo = _Memo(label, self.root)
                memo.fill(memo.bound)
                held, doors = held_while(self, memo.remember(100), memo.helper,
                                         pick_starts(memo.helper),
                                         memo.doors_empty(*range(memo.bound), 100))
                self.assertReturned(held, f"{label}: the held remember")
                self.assertReturned(doors, f"{label}: the doors' forgets")
                self.assertEqual(len(memo.memo), 0)


class TheForgetADoorMakesAfterItsCommitAnswersWhileTheMemoChanges(_SavesTheMemos):
    def test_a_forget_held_in_its_pass_answers_while_a_reader_remembers(self) -> None:
        memo = _Memo("sandbox", self.root)
        filled = memo.fill(8)
        forget = memo.door_forgets(0)
        held, reader = held_while(self, forget, ds._forget_sandboxes,
                                  back_edges(ds._forget_sandboxes), memo.remember(100))
        self.assertReturned(held, "the door's forget")
        self.assertReturned(reader, "the reader's remember")
        self.assertEqual([key for key in filled if key in memo.memo], [])

    def test_a_forget_held_in_its_pass_answers_while_another_door_forgets(self) -> None:
        memo = _Memo("sandbox", self.root)
        memo.fill(8)
        held, door = held_while(self, memo.door_forgets(0), ds._forget_sandboxes,
                                back_edges(ds._forget_sandboxes), memo.door_forgets(0))
        self.assertReturned(held, "the held door's forget")
        self.assertReturned(door, "the other door's forget")
        self.assertEqual(len(memo.memo), 0)


# --- through the doors, on a temp store ------------------------------------------------------

def _row(iteration: int, node: str, title: str) -> AuthoritativeDatumDocumentRow:
    address = f"4-2-{iteration}"
    return AuthoritativeDatumDocumentRow(
        datum_address=address, raw=[[address, "rf.3-1-2", node, "rf.3-1-3", title], [title]])


def document(
    name: str, rows: tuple[AuthoritativeDatumDocumentRow, ...],
) -> AuthoritativeDatumDocument:
    def build(version: str) -> AuthoritativeDatumDocument:
        return AuthoritativeDatumDocument(
            document_id=f"lv.{MSN}.{SANDBOX}.{name}.{version}",
            source_kind="sandbox_source", document_name=f"{name}.json",
            relative_path=f"{SANDBOX}/{name}.json", canonical_name=name,
            tool_id=SANDBOX, is_anchor=False, rows=rows, document_metadata={},
        )

    return build(compute_mss_hash(build("0" * 64))["version_hash"].removeprefix("sha256:"))


class ADoorWhoseWriteCommittedReturnsWhileAReaderRemembers(_SavesTheMemos):
    def setUp(self) -> None:
        super().setUp()
        self.db = self.root / "authority.sqlite3"
        self.store = SqliteSystemDatumStoreAdapter(self.db)
        self.tally = document("tally", (_row(1, "3-2-3-17-1", "first"),
                                        _row(2, "3-2-3-17-2", "second")))
        self.spare = document("spare", (_row(1, "3-2-3-17-3", "kept aside"),))
        self.store.replace_documents_efficient(
            tenant_id=TENANT, replacements=[(None, self.tally), (None, self.spare)])
        # three remembered sandboxes of this store: what the door's forget passes over
        for budget in (0, 1_000_000):
            self.store.read_documents_by_sandbox(
                tenant_id=TENANT, sandbox=SANDBOX, max_payload_bytes=budget)
        self.store.read_documents_by_sandbox(tenant_id=TENANT, sandbox="elsewhere")
        self.assertEqual(len(ds._GLOBAL_SANDBOX_CACHE), 3)

    def stored(self) -> tuple[int, list[str]]:
        """The door version and the documents' ids, through a fresh read-only connection."""
        connection = sqlite3.connect(f"file:{self.db}?mode=ro", uri=True)
        try:
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            ids = sorted(row[0] for row in connection.execute(
                "SELECT document_id FROM documents WHERE tenant_id = ?", (TENANT,)))
        finally:
            connection.close()
        return version, ids

    def held_in_its_forget(self, door: Callable[[], Any]) -> tuple[_Caller, _Caller, tuple]:
        """``door`` held in `_forget_sandboxes` after its commit while another request's
        reader remembers a sandbox it had not read (a new payload budget)."""
        reader = SqliteSystemDatumStoreAdapter(self.db)
        version_before, _ = self.stored()
        hold = _Hold(ds._forget_sandboxes.__code__, back_edges(ds._forget_sandboxes))
        held = _Caller(HELD, door, hold)
        if not hold.holding.wait(_DEADLOCK):
            held.join()
            self.fail(f"the door was never held in its forget: {held.outcome}")
        try:
            while_held = self.stored()
            self.assertEqual(while_held[0], version_before + 1, "the door had not committed")
        except BaseException:
            hold.release.set()     # a failed premise leaves no door held into the next test
            held.join()
            raise
        second = _Caller(OTHER, lambda: reader.read_documents_by_sandbox(
            tenant_id=TENANT, sandbox=SANDBOX, max_payload_bytes=2_000_000))
        release_once_the_other_finished(self, hold, held, second, "_forget_sandboxes")
        return held, second, while_held

    def test_a_create_returns_what_it_created(self) -> None:
        journal = document("journal", (_row(1, "3-2-3-17-4", "opened"),))
        door, reader, while_held = self.held_in_its_forget(
            lambda: self.store.create_document_rows(tenant_id=TENANT, document=journal))
        self.assertIn(journal.document_id, while_held[1])
        answer = self.assertReturned(door, "the create")
        self.assertEqual(answer["document_id"], journal.document_id)
        self.assertEqual(len(self.assertReturned(reader, "the reader")), 3)

    def test_an_append_returns_the_id_it_appended_under(self) -> None:
        door, reader, while_held = self.held_in_its_forget(
            lambda: self.store.append_document_rows(
                tenant_id=TENANT, document_id=self.tally.document_id,
                rows=[_row(3, "3-2-3-17-6", "appended")]))
        self.assertNotIn(self.tally.document_id, while_held[1])
        answer = self.assertReturned(door, "the append")
        self.assertEqual(answer["prior_document_id"], self.tally.document_id)
        self.assertIn(answer["document_id"], self.stored()[1])
        self.assertReturned(reader, "the reader")

    def test_a_replace_returns(self) -> None:
        tally_two = document("tally", (*self.tally.rows, _row(3, "3-2-3-17-5", "replaced in")))
        door, reader, while_held = self.held_in_its_forget(
            lambda: self.store.replace_documents_efficient(
                tenant_id=TENANT, replacements=[(self.tally.document_id, tally_two)]))
        self.assertIn(tally_two.document_id, while_held[1])
        self.assertReturned(door, "the replace")
        self.assertReturned(reader, "the reader")

    def test_a_delete_returns_what_it_removed(self) -> None:
        door, reader, while_held = self.held_in_its_forget(
            lambda: self.store.delete_single_document_efficient(
                tenant_id=TENANT, document_id=self.spare.document_id))
        self.assertNotIn(self.spare.document_id, while_held[1])
        self.assertGreater(self.assertReturned(door, "the delete"), 0)
        self.assertReturned(reader, "the reader")


class AReadHeldInItsRememberAnswersWhileADoorCommits(_SavesTheMemos):
    """The memo holds this store's entry under a stamp the store has moved past (its main
    file's mtime moved, as another process's checkpointed write moves it), so the read misses
    and remembers; it is held at its stat while a door commits and forgets."""

    def setUp(self) -> None:
        super().setUp()
        self.db = self.root / "authority.sqlite3"
        self.store = SqliteSystemDatumStoreAdapter(self.db)
        self.store.replace_documents_efficient(tenant_id=TENANT, replacements=[
            (None, document("tally", (_row(1, "3-2-3-17-1", "first"),)))])

    def read_held_while_a_door_commits(self, read: Callable[[], Any], helper: Callable) -> Any:
        read()
        st = os.stat(self.db)
        os.utime(self.db, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000_000))
        journal = document("journal", (_row(1, "3-2-3-17-4", "opened"),))
        writer = SqliteSystemDatumStoreAdapter(self.db)    # another request's adapter
        held, door = held_while(
            self, read, helper, stat_calls(helper),
            lambda: writer.create_document_rows(tenant_id=TENANT, document=journal))
        self.assertReturned(door, "the door")
        return self.assertReturned(held, f"the read held in {helper.__name__}")

    def test_a_sandbox_read_answers(self) -> None:
        answer = self.read_held_while_a_door_commits(
            lambda: self.store.read_documents_by_sandbox(tenant_id=TENANT, sandbox=SANDBOX),
            ds._remember_sandbox)
        self.assertEqual([d.canonical_name for d in answer], ["tally"])

    def test_an_index_read_answers(self) -> None:
        request = AuthoritativeDatumDocumentRequest(tenant_id=TENANT)
        answer = self.read_held_while_a_door_commits(
            lambda: self.store.read_document_index(request), ds._remember_index)
        self.assertEqual(len(answer.documents), 1)

    def test_a_catalog_read_answers(self) -> None:
        request = AuthoritativeDatumDocumentRequest(tenant_id=TENANT)
        answer = self.read_held_while_a_door_commits(
            lambda: self.store.read_authoritative_datum_documents(request), ds._remember_catalog)
        self.assertEqual(len(answer.documents), 1)


if __name__ == "__main__":
    unittest.main()
