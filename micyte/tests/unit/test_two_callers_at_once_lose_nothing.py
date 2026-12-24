"""Two callers at once: each is answered, and nothing either wrote is lost.

``micyte/engine/calls.py`` says: inside a process the door takes callers one at a time;
across processes the store refuses the writer that read first, and that caller is answered
*later* (``docs/standards/mpi/frame.md`` §6): the same call may be sent again.

Both happen on an ordinary day. A local host serves each request in a thread of its own, so
two modules that report in the same moment are two calls inside one process. A second
process is whoever else holds the store: another host, or a script of the keeper's own.
"""

from __future__ import annotations

import contextlib
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from micyte.core import msl
from micyte.core.datum_semantics.engine import IDENTITY_POLICY_TOKEN
from micyte.core.mpi import DONE, LATER, Call, Datum, Target, TupleEdit, encode_call
from micyte.domains.system_tree import seats
from micyte.engine import Engine, calls, provision
from micyte.engine.calls import Sender

BASE = msl.load_base()
BLANK = Datum(tuples=((BASE.field("instant"), ""), (BASE.field("temperature"), "")))
HALL = (1, 4, 3, 1)
ENTRIES = 32
REPO_ROOT = Path(__file__).resolve().parents[3]

#: What a second process does: one reading into the first blank entry, as the instance.
ELSEWHERE = """
import sys
from micyte.adapters.local_policy import LocalDoor
from micyte.core.mpi import Call, Target, TupleEdit
from micyte.engine import Engine
from micyte.engine.calls import Sender

said = Engine.open(sys.argv[1]).call(
    Call("edit", Target((1, 4, 3, 1), "cursor"), None, TupleEdit(1, 111)),
    sender=Sender((1,)), grants=LocalDoor.grants)
sys.exit(said.status)
"""


#: What this file's tests claim in the process's field registry, undone when it is done.
_CLAIMS = contextlib.ExitStack()


def setUpModule() -> None:
    """What a test tells the field registry is told to the process: a store made here says
    which numbering each of its sandboxes speaks. It is kept to this file's tests."""
    from micyte.core.datum_ops import field_registry

    _CLAIMS.enter_context(field_registry.instance_namespaces_isolated())


def tearDownModule() -> None:
    _CLAIMS.close()


def _grants(held, who):
    return seats.default_grants(held.tree, who, msn_id=held.msn_id)


class _Home(unittest.TestCase):
    def setUp(self) -> None:
        env = mock.patch.dict(os.environ, {IDENTITY_POLICY_TOKEN: "mss_binary_v4"})
        env.start()
        self.addCleanup(env.stop)
        tmp = tempfile.TemporaryDirectory(prefix="micyte_at_once_")
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "home.sqlite3"
        provision.init_store(self.db, title="Home", draft_base=True, now=1000)
        self.engine = Engine.open(self.db)
        provision.enrol(self.engine.store, sandbox="climate", title="Thermostat", manager=True)
        self.assertEqual(provision.enrol(self.engine.store, sandbox="climate", title="Hall").node, HALL)
        defined = Call("write", Target(None, "run", "4-2-1", ENTRIES), None, BLANK)
        self.assertEqual(self.engine.call(defined, sender=Sender(HALL), grants=_grants).status, DONE)

    def reading(self, value: int, *, frame: bool = False) -> int:
        call = Call("edit", Target(None, "cursor"), None, TupleEdit(1, value))
        if frame:
            return self.engine.call_frame(encode_call(call), sender=Sender(HALL), grants=_grants).status
        return self.engine.call(call, sender=Sender(HALL), grants=_grants).status

    def temperatures(self) -> list:
        read = Call("read", Target(None, "run", "4-2-1", ENTRIES))
        return [d.tuples[1][1] for d in self.engine.call(read, sender=Sender(HALL), grants=_grants).datums]


class InOneProcess(_Home):
    def test_readings_sent_in_the_same_moment_each_fill_an_entry_of_their_own(self) -> None:
        """Eight senders, three readings each, all started together. Every call is held
        open for a moment between its read and its write, so that without the door's lock
        each would have read the document the one before it was about to replace."""
        real = calls.apply

        def held_open(*args, **kwargs):
            outcome = real(*args, **kwargs)
            time.sleep(0.01)
            return outcome

        senders, each = 8, 3
        answers: list[int] = []
        failures: list[BaseException] = []
        together = threading.Barrier(senders)

        def report(sender: int) -> None:
            try:
                together.wait(timeout=30)
                for n in range(each):
                    answers.append(self.reading(1000 * (sender + 1) + n, frame=bool(sender % 2)))
            except BaseException as exc:  # a thread's failure is the test's
                failures.append(exc)

        with mock.patch.object(calls, "apply", side_effect=held_open):
            threads = [threading.Thread(target=report, args=(s,)) for s in range(senders)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=120)
        self.assertEqual(failures, [])
        self.assertFalse(any(thread.is_alive() for thread in threads))
        self.assertEqual(answers, [DONE] * (senders * each))
        sent = sorted(1000 * (s + 1) + n for s in range(senders) for n in range(each))
        filled = self.temperatures()
        self.assertEqual(sorted(filled[:len(sent)]), sent, "every reading has an entry of its own")
        self.assertEqual(filled[len(sent):], [""] * (ENTRIES - len(sent)))


class FromAnotherProcess(_Home):
    def elsewhere(self) -> None:
        done = subprocess.run([sys.executable, "-B", "-c", ELSEWHERE, str(self.db)],
                              capture_output=True, text=True, cwd=str(REPO_ROOT), timeout=120)
        self.assertEqual((done.returncode, done.stderr[-400:]), (DONE, ""))

    def overtaken(self, **how) -> int:
        """Send one reading, and let another process write the same document between this
        door's read and its write."""
        real, once = calls.apply, []

        def overtake(*args, **kwargs):
            outcome = real(*args, **kwargs)
            if not once:
                once.append(True)
                self.elsewhere()
            return outcome

        with mock.patch.object(calls, "apply", side_effect=overtake):
            said = self.reading(222, **how)
        self.assertEqual(once, [True], "the other process wrote while this call was open")
        return said

    def test_the_caller_that_read_first_is_answered_later_and_nothing_is_lost(self) -> None:
        for how in ({}, {"frame": True}):
            with self.subTest(**how):
                before = [value for value in self.temperatures() if value != ""]
                self.assertEqual(self.overtaken(**how), LATER)
                self.assertEqual([v for v in self.temperatures() if v != ""], [*before, 111],
                                 "what the other process wrote is there, and this call wrote nothing")
                self.assertEqual(self.reading(222, **how), DONE, "the same call, sent again")
                self.assertEqual([v for v in self.temperatures() if v != ""], [*before, 111, 222])

    def test_a_profile_stated_while_another_process_seats_a_party_is_answered_later(self) -> None:
        """A party's profile is kept in the seats document, which enrolling rewrites."""
        from micyte.core.mpi import Cite, Profile, check_of
        from micyte.domains.system_tree import minting

        node, held = provision.held_library(self.engine.store)
        mine = Profile(Cite((), node, check_of(held)), 0, "Hall, upstairs")
        real, once = minting.state_profile, []

        def overtake(*args, **kwargs):
            if not once:
                once.append(True)
                seated = subprocess.run(
                    [sys.executable, "-B", "-c",
                     "import sys\nfrom micyte.engine import Engine, provision\n"
                     "provision.enrol(Engine.open(sys.argv[1]).store, sandbox='climate', title='Porch')\n",
                     str(self.db)], capture_output=True, text=True, cwd=str(REPO_ROOT), timeout=120)
                self.assertEqual((seated.returncode, seated.stderr[-400:]), (0, ""))
            return real(*args, **kwargs)

        state = Call("write", Target(), None, mine)
        with mock.patch.object(minting, "state_profile", side_effect=overtake):
            said = self.engine.call(state, sender=Sender(HALL), grants=_grants).status
        self.assertEqual((said, once), (LATER, [True]))
        seats_now = [(p.title, p.profiled) for p in provision.parties(self.engine.store)]
        self.assertIn(("Porch", False), seats_now, "the party the other process seated is there")
        self.assertIn(("Hall", False), seats_now, "and this call stated nothing")
        self.assertEqual(self.engine.call(state, sender=Sender(HALL), grants=_grants).status, DONE)
        self.assertIn(("Hall, upstairs", True),
                      [(p.title, p.profiled) for p in provision.parties(self.engine.store)])


if __name__ == "__main__":
    unittest.main()
