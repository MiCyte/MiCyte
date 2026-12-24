"""An entry one instance offers is taken by another, and nothing a giver says is believed.

The taker is handed something that sends a call and returns its answer. It reads the
file's size, then its pieces, and keeps the bytes only when they are the size the file
said and the version it was told. A giver can lie in a handful of ways; each is below,
and none of them writes anything on the taker.
"""

from __future__ import annotations

import contextlib
import dataclasses
import hashlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from micyte.core.datum_ops import field_registry as fr
from micyte.core.datum_ops.artifact import encode_artifact
from micyte.core.datum_semantics.engine import IDENTITY_POLICY_TOKEN
from micyte.core.mpi import (
    DONE,
    NO_SUCH_DATUM,
    REFUSED,
    Answer,
    Datum,
    check_call,
    files,
    node,
)
from micyte.core.mpi.apply import apply
from micyte.domains.system_tree import seats
from micyte.engine import Engine, marketplace, provision
from micyte.engine.calls import Sender
from micyte.engine.documents import write as documents
from micyte.engine.local_domain import keeping
from micyte.engine.local_domain import write as tree_verbs
from micyte.tests.unit.test_a_kept_file_is_read_through_the_door import an_app
from micyte.ui import app_archive

SANDBOX = "system"
SHELF = "1-3"
TENANT = marketplace.TENANT
_CLAIMS = contextlib.ExitStack()


def setUpModule() -> None:
    _CLAIMS.enter_context(fr.instance_namespaces_isolated())


def tearDownModule() -> None:
    _CLAIMS.close()


class _Two(unittest.TestCase):
    """Two stores made by ``init``: a giver that has offered an entry, and a taker."""

    def setUp(self) -> None:
        env = mock.patch.dict(os.environ, {IDENTITY_POLICY_TOKEN: "mss_binary_v4"})
        env.start()
        self.addCleanup(env.stop)
        tmp = tempfile.TemporaryDirectory(prefix="micyte_taking_")
        self.addCleanup(tmp.cleanup)
        made = {name: provision.init_store(Path(tmp.name) / f"{name}.sqlite3",
                                           title=name.title(), draft_base=True, now=1000)
                for name in ("giver", "taker")}
        self.giver = Engine.open(made["giver"].path)
        self.giver_msn = made["giver"].msn_id
        self.taker = Engine.open(made["taker"].path).store
        self.taker_msn = made["taker"].msn_id
        self.blob = an_app()
        entry = marketplace.publish(self.giver.store, sandbox_id=SANDBOX, title="Board",
                                    blob=self.blob, under=SHELF)
        self.offered = marketplace.offer(self.giver.store, sandbox_id=SANDBOX,
                                         node=entry["node"])
        self.at = node(self.offered["at"])
        self.asked: list = []

    def honest(self, call):
        """The giver's door, asked as the giver itself: who may read is the door's test."""
        self.asked.append(call.target)
        return self.giver.call(call, sender=Sender((1,)), grants=lambda held, who: (
            seats.default_grants(held.tree, who, msn_id=held.msn_id)))

    def take(self, read=None, **more) -> dict:
        more.setdefault("under", SHELF)
        more.setdefault("hash", self.offered["hash"])
        return marketplace.take(self.taker, read=read or self.honest, at=self.at,
                                sandbox_id=SANDBOX, title="Board", **more)

    def held(self) -> dict:
        held = self.taker.read_documents_by_sandbox(
            tenant_id=TENANT, sandbox=SANDBOX, msn_id=self.taker_msn)
        return {str(d.document_id): [row.raw for row in d.rows] for d in held} | {
            slot: found["document_id"] for slot, found in self.taker.artifacts_filed_in(
                tenant_id=TENANT, msn_id=self.taker_msn, sandbox=SANDBOX).items()}


class Taken(_Two):
    def test_the_takers_entry_is_the_givers_app(self) -> None:
        out = self.take()
        self.assertTrue(out.get("ok"), out)
        self.assertEqual((out["app_id"], out["version"], out["taken_at"]),
                         ("board", "1.0.0", self.offered["at"]))
        entry = marketplace.read(self.taker, sandbox_id=SANDBOX, node=out["node"])
        self.assertEqual((entry.blob, entry.title, entry.app_id), (self.blob, "Board", "board"))

    def test_it_is_read_as_the_size_one_piece_then_runs(self) -> None:
        """No piece width is assumed: the first piece says it. A run is two or more, so a
        last piece left on its own is asked for as one."""
        pieces = -(-len(self.blob) // 1024)
        self.assertGreaterEqual(pieces, 6)
        with mock.patch.object(marketplace, "RUN", pieces - 2):
            self.assertTrue(self.take().get("ok"))
        self.assertEqual([(t.select, t.address, t.count) for t in self.asked],
                         [("one", "2-1-1", 1), ("one", "5-1-1", 1),
                          ("run", "5-1-2", pieces - 2), ("one", f"5-1-{pieces}", 1)])

    def test_taking_what_is_already_kept_writes_nothing(self) -> None:
        self.take()
        before = self.held()
        again = self.take()
        self.assertEqual((again["ok"], again["unchanged"]), (True, True))
        self.assertEqual(self.held(), before)

    def test_an_empty_file_is_fetched_without_asking_for_a_piece(self) -> None:
        def read(call):
            self.asked.append(call.target)
            return Answer(DONE, None, None, (Datum(tuples=(("1-1-3", 0),)),))

        empty = "sha256:e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
        self.assertEqual(marketplace.fetch(read, at=self.at, hash=empty), b"")
        self.assertEqual(len(self.asked), 1)


class AGiverThatLies(_Two):
    def refused(self, read, said: str, **more) -> None:
        before = self.held()
        out = self.take(read, **more)
        self.assertFalse(out.get("ok"), out)
        self.assertIn(said, out["error"])
        self.assertEqual(self.held(), before, "nothing is written on the taker")

    def answering(self, change):
        """The honest giver, with ``change(target, answer)`` applied to what it answers."""
        def read(call):
            return change(call.target, self.honest(call))
        return read

    def test_it_refuses(self) -> None:
        self.refused(lambda call: Answer(REFUSED), "was not answered")

    def test_it_answers_with_a_status_that_is_not_done(self) -> None:
        self.refused(self.answering(lambda target, answer: (
            dataclasses.replace(answer, status=NO_SUCH_DATUM))), "was not answered")

    def test_it_says_the_file_is_larger_than_an_app_may_be(self) -> None:
        huge = Datum(tuples=(("1-1-3", app_archive.MAX_PACKED + 1),))
        self.refused(self.answering(lambda target, answer: (
            dataclasses.replace(answer, datums=(huge,)) if target.address == files.SIZE
            else answer)), "at most is fetched")
        self.assertEqual(len(self.asked), 1, "no piece was asked for")

    def test_it_says_a_size_that_is_not_a_number(self) -> None:
        odd = Datum(tuples=(("1-1-3", "many"),))
        self.refused(lambda call: Answer(DONE, None, None, (odd,)), "is not a kept file")

    def test_it_changes_one_octet(self) -> None:
        def flip(target, answer):
            if target.address != "5-1-1":
                return answer
            (ref, piece), width = answer.datums[0].tuples
            return dataclasses.replace(answer, datums=(Datum(tuples=((ref, piece ^ 1), width)),))

        self.refused(self.answering(flip), "is not the version asked for")

    def test_it_answers_another_file_whole(self) -> None:
        self.refused(self.honest, "is not the version asked for", hash="sha256:" + "0" * 64)

    def test_it_stops_before_the_last_piece(self) -> None:
        self.refused(self.answering(lambda target, answer: (
            Answer(NO_SUCH_DATUM) if target.select == "run" else answer)),
            "did not answer its pieces from 2")

    def test_it_answers_fewer_pieces_than_it_was_asked_for(self) -> None:
        self.refused(self.answering(lambda target, answer: (
            dataclasses.replace(answer, datums=answer.datums[:-1]) if target.select == "run"
            else answer)), "did not answer its pieces")

    def test_it_answers_no_first_piece(self) -> None:
        self.refused(self.answering(lambda target, answer: (
            Answer(NO_SUCH_DATUM) if target.address == "5-1-1" else answer)),
            "did not answer its first piece")

    def test_it_answers_a_piece_that_is_not_octets(self) -> None:
        wide = Datum(tuples=(("4-1-1", 1 << 64), ("4-1-1", 2)))
        self.refused(self.answering(lambda target, answer: (
            dataclasses.replace(answer, datums=(wide,)) if target.address == "5-1-1"
            else answer)), "is not a kept file")

    def test_it_says_a_smaller_size_than_it_holds(self) -> None:
        small = Datum(tuples=(("1-1-3", 1500),))
        self.refused(self.answering(lambda target, answer: (
            dataclasses.replace(answer, datums=(small,)) if target.address == files.SIZE
            else answer)), "is not a kept file")

    def test_it_offers_a_file_that_is_not_an_app(self) -> None:
        photograph = b"\x89PNG" + bytes(range(256)) * 9
        made = tree_verbs.define_type(self.giver.store, sandbox_id=SANDBOX, parent_node=SHELF,
                                      label="porch")
        kept = documents.file_artifact(self.giver.store, sandbox_id=SANDBOX, name="The porch",
                                       blob=photograph, kind="image", node=made["node"])
        filed = next(found["name"] for slot, found in self.giver.store.artifacts_filed_in(
            tenant_id=TENANT, msn_id=self.giver_msn, sandbox=SANDBOX).items()
            if slot == kept["slot"])
        digest = "sha256:" + kept["sha256"]
        keeping.commit(self.giver.store, [keeping.Fixed(self.giver_msn, SANDBOX, filed, digest)])
        tree = provision.system_tree.load(self.giver.store, provision.msl.load_base()).tree
        self.at = next(each.path for each in tree.nodes if each.hash == digest)
        self.assertEqual(marketplace.fetch(self.honest, at=self.at, hash=digest), photograph)
        self.refused(self.honest, "not an app's archive", hash=digest)


class AnyPieceWidth(unittest.TestCase):
    """The reader assumes no piece width: the first piece says it. A giver that keeps its
    files in narrower or wider pieces is read the same way."""

    def test_a_file_kept_in_other_pieces_is_fetched_whole(self) -> None:
        blob = bytes((11 * at) % 256 for at in range(5000))
        wanted = "sha256:" + hashlib.sha256(blob).hexdigest()
        for width in (100, 1024, 1500):
            datums = files.datums_of(encode_artifact(blob, boolean_parent="1-1-3", chunk=width))

            def read(call, datums=datums):
                return apply(datums, check_call(call)).answer

            with self.subTest(width=width):
                self.assertEqual(marketplace.fetch(read, at=(1, 4, 1, 1, 1), hash=wanted), blob)


if __name__ == "__main__":
    unittest.main()
