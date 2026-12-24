"""On one machine a seat is proved by a token, and the host keeps only the token's hash.

``micyte.adapters.local_policy`` and the seat card (``micyte.adapters.mpi_http.card``).
What is held: the seats file and a card are their owner's alone; the file never holds a
token; a token issued again replaces the one before; a token proves the seat it was issued
to and nothing else; and what a seat may do on this host is the standard's default.
"""

from __future__ import annotations

import hashlib
import json
import stat
import tempfile
import unittest
from pathlib import Path

from micyte.adapters.local_policy import SEATS_SCHEMA, LocalDoor, SeatFileError
from micyte.adapters.mpi_http.card import CARD_SCHEMA, CardError, SeatCard, read_card, write_card
from micyte.core.mpi import Cite
from micyte.domains.system_tree import minting, seats
from micyte.engine.calls import Sender


class _Dir(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="micyte_seats_")
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.door = LocalDoor(self.dir / "home.sqlite3")


class TheSeatsFile(_Dir):
    def test_it_sits_beside_the_store_for_its_owner_alone(self) -> None:
        self.door.issue((1, 4, 3, 2))
        self.assertEqual(self.door.path, self.dir / "home.sqlite3.seats.json")
        self.assertEqual(stat.S_IMODE(self.door.path.stat().st_mode), 0o600)
        self.assertEqual([p.name for p in self.dir.iterdir()], ["home.sqlite3.seats.json"],
                         "nothing is left beside it")

    def test_it_holds_the_hash_and_never_the_token(self) -> None:
        token = self.door.issue((1, 4, 3, 2))
        text = self.door.path.read_text(encoding="utf-8")
        self.assertNotIn(token, text)
        held = json.loads(text)
        self.assertEqual(held, {
            "schema": SEATS_SCHEMA, "door": held["door"], "keys": {},
            "seats": {"1-4-3-2": hashlib.sha256(token.encode()).hexdigest()}})
        self.assertGreaterEqual(len(held["door"]), 16, "the door's id: random, minted with the file")
        self.assertGreaterEqual(len(token), 43, "32 random bytes")

    def test_a_token_proves_the_seat_it_was_issued_to(self) -> None:
        thermostat, hall = self.door.issue((1, 4, 3)), self.door.issue((1, 4, 3, 2))
        self.assertEqual(self.door.prove(thermostat), Sender((1, 4, 3)))
        self.assertEqual(self.door.prove(hall), Sender((1, 4, 3, 2)))
        for nothing in ("", hall[:-1], hall + "x", hall.upper(), "1-4-3-2", None, 7,
                        hashlib.sha256(hall.encode()).hexdigest()):
            self.assertIsNone(self.door.prove(nothing), nothing)

    def test_issued_again_the_old_token_proves_nothing(self) -> None:
        old = self.door.issue((1, 4, 3, 2))
        new = self.door.issue((1, 4, 3, 2))
        self.assertNotEqual(old, new)
        self.assertIsNone(self.door.prove(old))
        self.assertEqual(self.door.prove(new), Sender((1, 4, 3, 2)))

    def test_revoked_it_proves_nothing_and_the_others_still_do(self) -> None:
        thermostat, hall = self.door.issue((1, 4, 3)), self.door.issue((1, 4, 3, 2))
        self.assertTrue(self.door.revoke((1, 4, 3, 2)))
        self.assertFalse(self.door.revoke((1, 4, 3, 2)))
        self.assertIsNone(self.door.prove(hall))
        self.assertEqual(self.door.prove(thermostat), Sender((1, 4, 3)))

    def test_the_instance_and_a_version_are_issued_none(self) -> None:
        # ...nor a path that is no sandbox's or source's: the branch, another branch.
        for where in ((1,), (1, 4, 2, 1, 1), (1, 4), (1, 3), (1, 3, 2), (2, 4, 3)):
            with self.assertRaises(ValueError):
                self.door.issue(where)
        self.assertFalse(self.door.path.exists())

    def test_with_no_file_nobody_is_proved(self) -> None:
        self.assertIsNone(self.door.prove("anything"))

    def test_a_file_this_host_did_not_write_is_refused_not_read_as_empty(self) -> None:
        for text in ("not json", "[]", json.dumps({"schema": "other", "seats": {}}),
                     json.dumps({"schema": SEATS_SCHEMA, "seats": []})):
            self.door.path.write_text(text, encoding="utf-8")
            with self.assertRaises(SeatFileError):
                self.door.prove("anything")
            with self.assertRaises(SeatFileError):
                self.door.issue((1, 4, 3))

    def test_what_a_seat_may_do_here_is_the_standards_default(self) -> None:
        tree = minting.new_tree(title="Home", at=1)
        tree, climate = minting.mint(tree, (1,), title="Climate", name="climate")
        tree, hall = minting.mint(tree, climate.path, title="Hall", name="hall")
        tree = minting.seat(tree, hall.path, at=2)

        class Held:
            msn_id = "0-0"

        Held.tree = tree
        self.assertEqual(self.door.grants(Held, hall.path),
                         seats.default_grants(tree, hall.path, msn_id="0-0"))
        self.assertEqual(self.door.grants(Held, climate.path), ())


class TheCard(_Dir):
    CARD = SeatCard(node=(1, 4, 3, 2), token="t0ken", library=Cite((), (1, 4, 2, 1, 1), 0xD6C99B8B),
                    rank="module", sandbox="climate", document="hall")

    def test_it_is_written_for_its_owner_alone_and_reads_back(self) -> None:
        path = write_card(self.dir / "hall.card", self.CARD)
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.assertEqual(read_card(path), self.CARD)
        self.assertEqual(json.loads(path.read_text())["library"],
                         {"node": "1-4-2-1-1", "check": "d6c99b8b"})

    def test_a_library_another_instance_keeps_is_named_by_its_msn(self) -> None:
        far = SeatCard(node=(1, 4, 3), token="t", library=Cite((3, 2, 3), (1, 4, 2, 1, 1), 5))
        path = write_card(self.dir / "far.card", far)
        self.assertEqual(json.loads(path.read_text())["library"]["msn"], "3-2-3")
        self.assertEqual(read_card(path), far)

    def test_it_is_never_written_over_a_file(self) -> None:
        path = self.dir / "hall.card"
        path.write_text("something of the owner's", encoding="utf-8")
        with self.assertRaises(CardError):
            write_card(path, self.CARD)
        self.assertEqual(path.read_text(encoding="utf-8"), "something of the owner's")
        with self.assertRaises(CardError):
            write_card(self.dir / "no_such_dir" / "hall.card", self.CARD)

    def test_what_is_not_a_whole_card_is_refused(self) -> None:
        whole = json.loads(write_card(self.dir / "hall.card", self.CARD).read_text())
        self.assertEqual(whole["schema"], CARD_SCHEMA)
        broken = []
        for change in ({"schema": "other"}, {"token": ""}, {"token": 5}, {"node": "1-0-2"},
                       {"node": ""}, {"library": {"node": "1-4-2-1", "check": "d6c99b8b"}},
                       {"library": {"node": "1-4-2-1-1", "check": "xyz"}}, {"library": None}):
            broken.append(json.dumps({**whole, **change}))
        missing = dict(whole)
        del missing["node"]
        for text in (*broken, json.dumps(missing), "not json", "[]"):
            path = self.dir / "broken.card"
            path.write_text(text, encoding="utf-8")
            with self.assertRaises(CardError, msg=text):
                read_card(path)
        with self.assertRaises(CardError):
            read_card(self.dir / "absent.card")


if __name__ == "__main__":
    unittest.main()
