"""A file a sandbox keeps is read through the call door as its datums, and only read.

An entry's zip is a kept file. Offering the entry gives the file an address in the
instance's own tree: a source, and the one version a file has. A ``read`` there is decided
as any call is (the sender is seated, the gate grants the source) and answered with the
file's size and its octets, a piece a datum. Nobody writes one, the instance included.
"""

from __future__ import annotations

import contextlib
import hashlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from micyte.core.datum_ops import field_registry as fr
from micyte.core.datum_semantics.engine import IDENTITY_POLICY_TOKEN
from micyte.core.mpi import (
    DONE,
    NO_SUCH_DATUM,
    REFUSED,
    Call,
    Datum,
    Target,
    TupleEdit,
    encode_call,
    files,
    node,
)
from micyte.domains.system_tree import seats
from micyte.engine import Engine, marketplace, provision
from micyte.engine.calls import Sender
from micyte.engine.local_domain import keeping
from micyte.ports.datum_write_policy.contracts import DatumWriteGrant
from micyte.tests.unit.test_an_app_is_one_file_read_narrowly import VERSION, members, zipped

SANDBOX = "system"
SHELF = "1-3"
INSTANCE = Sender((1,))
_CLAIMS = contextlib.ExitStack()


def setUpModule() -> None:
    _CLAIMS.enter_context(fr.instance_namespaces_isolated())


def tearDownModule() -> None:
    _CLAIMS.close()


def an_app(version: str = "1.0.0", lines: int = 200) -> bytes:
    """An app's zip of several pieces: its script is text that does not pack small."""
    script = "".join("// " + hashlib.sha256(b"%d" % at).hexdigest() + "\n" for at in range(lines))
    return zipped(members(version={**VERSION, "version": version}, board_js=script.encode()))


def by_default(held, who):
    return seats.default_grants(held.tree, who, msn_id=held.msn_id)


class _Giver(unittest.TestCase):
    """A store made by ``init`` that keeps an entry and has offered it."""

    def setUp(self) -> None:
        env = mock.patch.dict(os.environ, {IDENTITY_POLICY_TOKEN: "mss_binary_v4"})
        env.start()
        self.addCleanup(env.stop)
        tmp = tempfile.TemporaryDirectory(prefix="micyte_kept_file_")
        self.addCleanup(tmp.cleanup)
        made = provision.init_store(Path(tmp.name) / "giver.sqlite3", title="Giver",
                                    draft_base=True, now=1000)
        self.msn = made.msn_id
        self.engine = Engine.open(made.path)
        self.store = self.engine.store
        self.blob = an_app()
        self.entry = marketplace.publish(self.store, sandbox_id=SANDBOX, title="Board",
                                         blob=self.blob, under=SHELF)
        self.offered = marketplace.offer(self.store, sandbox_id=SANDBOX, node=self.entry["node"])
        self.assertTrue(self.offered.get("ok"), self.offered)
        self.version = node(self.offered["at"])
        self.source = self.version[:-1]

    def ask(self, verb: str, at, select: str = "one", address: str = files.SIZE, count: int = 1,
            *, body=None, sender: Sender = INSTANCE, grants=by_default):
        return self.engine.call(Call(verb, Target(tuple(at), select, address, count), body=body),
                                sender=sender, grants=grants)

    def whole(self, at, **who) -> bytes:
        size = files.size_of(self.ask("read", at, **who).datums[0])
        count = -(-size // 1024)
        run = self.ask("read", at, "run", files.piece_address(1), count, **who)
        self.assertEqual(run.status, DONE)
        return files.bytes_of(size, run.datums)


class Offered(_Giver):
    def test_the_file_has_an_address_a_source_and_its_one_version(self) -> None:
        self.assertEqual(self.offered["hash"], "sha256:" + hashlib.sha256(self.blob).hexdigest())
        self.assertEqual((len(self.version), self.version[:2], self.version[-1]), (5, (1, 4), 1))
        self.assertEqual((self.offered["app_id"], self.offered["title"], self.offered["version"]),
                         ("board", "Board", "1.0.0"))

    def test_offering_again_mints_nothing(self) -> None:
        before = provision.system_tree.load(self.store, provision.msl.load_base()).tree
        again = marketplace.offer(self.store, sandbox_id=SANDBOX, node=self.entry["node"])
        self.assertEqual(again, self.offered)
        self.assertEqual(provision.system_tree.load(self.store, provision.msl.load_base()).tree,
                         before)

    def test_a_newer_version_of_the_app_is_another_file_at_another_source(self) -> None:
        newer = an_app("1.1.0")
        marketplace.publish(self.store, sandbox_id=SANDBOX, title="Board", blob=newer, under=SHELF)
        offered = marketplace.offer(self.store, sandbox_id=SANDBOX, node=self.entry["node"])
        there = node(offered["at"])
        self.assertNotEqual(there[:-1], self.source)
        self.assertEqual(there[-1], 1, "a file has one version")
        self.assertEqual(self.whole(there), newer)
        self.assertEqual(self.whole(self.version), self.blob, "the older address still answers")

    def test_what_is_not_an_entry_is_not_offered(self) -> None:
        out = marketplace.offer(self.store, sandbox_id=SANDBOX, node=SHELF)
        self.assertFalse(out.get("ok"))
        self.assertIn("denotes no kept file", out["error"])

    def test_an_instance_that_keeps_no_tree_has_no_address_to_give(self) -> None:
        with mock.patch.object(marketplace.system_tree, "load",
                               side_effect=marketplace.system_tree.NoSystemTree("none")):
            out = marketplace.offer(self.store, sandbox_id=SANDBOX, node=self.entry["node"])
        self.assertFalse(out.get("ok"))
        self.assertIn("keeps no tree of its own", out["error"])


class ReadThroughTheDoor(_Giver):
    def test_the_instance_reads_the_size_a_piece_and_a_run(self) -> None:
        size = self.ask("read", self.version)
        self.assertEqual((size.status, files.size_of(size.datums[0])), (DONE, len(self.blob)))
        self.assertGreater(len(self.blob), 3 * 1024, "several pieces, or this proves little")
        one = self.ask("read", self.version, "one", files.piece_address(2))
        self.assertEqual(files.octets_of(one.datums[0]), self.blob[1024:2048])
        self.assertEqual(self.whole(self.version), self.blob)

    def test_the_source_answers_the_file_as_it_stands(self) -> None:
        self.assertEqual(self.whole(self.source), self.blob)

    def test_a_frame_reads_it_as_a_call_object_does(self) -> None:
        call = Call("read", Target(self.version, "one", files.piece_address(1)))
        framed = self.engine.call_frame(encode_call(call), sender=INSTANCE, grants=by_default)
        self.assertEqual(framed, self.engine.call(call, sender=INSTANCE, grants=by_default))
        self.assertEqual(files.octets_of(framed.datums[0]), self.blob[:1024])

    def test_a_piece_past_the_last_is_no_such_datum(self) -> None:
        count = -(-len(self.blob) // 1024)
        self.assertEqual(self.ask("read", self.version, "one",
                                  files.piece_address(count + 1)).status, NO_SUCH_DATUM)
        self.assertEqual(self.ask("read", self.version, "run", files.piece_address(count),
                                  2).status, NO_SUCH_DATUM)

    def test_a_version_that_is_not_the_file_is_no_such_datum(self) -> None:
        filed = marketplace.read(self.store, sandbox_id=SANDBOX, node=self.entry["node"]).filed
        keeping.commit(self.store, [keeping.Fixed(self.msn, SANDBOX, filed, "sha256:" + "0" * 64)])
        other = (*self.source, 2)
        self.assertEqual(self.ask("read", other).status, NO_SUCH_DATUM)
        self.assertEqual(self.ask("read", self.version).status, DONE)

    def test_a_source_that_names_nothing_kept_is_no_such_datum(self) -> None:
        keeping.commit(self.store, [keeping.Fixed(self.msn, SANDBOX, "nothing_kept",
                                                  "sha256:" + "1" * 64)])
        tree = provision.system_tree.load(self.store, provision.msl.load_base()).tree
        named = next(each for each in tree.nodes if each.name == "nothing_kept")
        self.assertEqual(self.ask("read", named.path).status, NO_SUCH_DATUM)

    def test_rows_that_are_not_a_files_are_no_such_datum(self) -> None:
        with mock.patch.object(files, "datums_of", side_effect=files.NotAKeptFile("a hole")):
            self.assertEqual(self.ask("read", self.version).status, NO_SUCH_DATUM)


class OnlyRead(_Giver):
    def test_nobody_writes_edits_or_deletes_a_kept_file(self) -> None:
        piece = Datum(tuples=(("4-1-1", 1), ("4-1-1", 1)))
        last = -(-len(self.blob) // 1024)
        calls = {
            "write": dict(address=files.piece_address(last + 1), body=piece),
            "edit": dict(address=files.piece_address(1), body=TupleEdit(0, 9)),
            "delete": dict(address=files.piece_address(last)),
        }
        for at in (self.source, self.version):
            for verb, said in calls.items():
                with self.subTest(verb=verb, at=at):
                    self.assertEqual(self.ask(verb, at, "one", **said).status, REFUSED)
        self.assertEqual(self.whole(self.version), self.blob)


class WhoMayRead(_Giver):
    """The door asks the gate about a kept file's source as about any source."""

    def setUp(self) -> None:
        super().setUp()
        self.party = provision.enrol(self.store, sandbox="climate", title="Thermostat",
                                     manager=True, now=1001)
        self.seated = Sender(self.party.node)

    def test_a_party_seated_elsewhere_is_refused_by_default(self) -> None:
        self.assertEqual(self.ask("read", self.version, sender=self.seated).status, REFUSED)

    def test_a_party_the_host_grants_the_source_reads_it(self) -> None:
        def granted(held, who):
            return (DatumWriteGrant(
                actor_id=seats.actor_id(who, msn_id=held.msn_id),
                tool_ids=frozenset({seats.TOOL}), sandbox_ids=frozenset({SANDBOX}),
                document_kinds=frozenset({seats.source_kind(self.version)}),
                actions=frozenset({"read"})),)

        self.assertEqual(self.whole(self.version, sender=self.seated, grants=granted), self.blob)
        self.assertEqual(self.ask("delete", self.source, "one", files.piece_address(1),
                                  sender=self.seated, grants=granted).status, REFUSED)

    def test_a_sender_with_no_seat_is_refused(self) -> None:
        self.assertEqual(self.ask("read", self.version, sender=None).status, REFUSED)
        self.assertEqual(self.ask("read", self.version, sender=Sender((1, 4, 9))).status, REFUSED)


if __name__ == "__main__":
    unittest.main()
