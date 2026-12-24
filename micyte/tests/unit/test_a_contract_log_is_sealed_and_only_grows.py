"""A contract's message log: every entry sealed, placed by a number inside the seal, and
only ever added to (`micyte.core.contract_log`).

The cipher here is a stand-in that a test can break on purpose. What it stands for — the
host's AEAD — is the host's; what this module owns is the shape around it: what is sealed,
how an entry is placed, and what a reader is shown when something will not open.
"""

from __future__ import annotations

import base64
import unittest

from micyte.core import contract_log as cl


def _seal(plain: bytes) -> str:
    return base64.b64encode(b"K" + plain).decode("ascii")


def _open(envelope: str, _author: str, _stamp: str) -> bytes:
    raw = base64.b64decode(envelope)
    if not raw.startswith(b"K"):
        raise ValueError("wrong key")
    return raw[1:]


def _row(address: str, author: str, seq: int, kind: str, body: str = "",
         stamp: str = "t") -> tuple[str, str, str, list[str]]:
    return (address, stamp, author, cl.lines_of(_seal(cl.payload(seq, kind, body))))


class AnEntryIsSealedWhole(unittest.TestCase):
    def test_the_place_kind_and_body_round_trip(self) -> None:
        self.assertEqual(cl.read_payload(cl.payload(7, cl.MESSAGE, "a: b")), (7, "m", "a: b"))

    def test_a_long_envelope_is_lines_a_title_holds(self) -> None:
        lines = cl.lines_of(_seal(cl.payload(1, cl.MESSAGE, "x" * 2048)))
        self.assertTrue(all(len(line) <= cl.LINE_CHARS for line in lines))
        self.assertEqual(_open(cl.sealed_of(lines), "", "")[-2048:], b"x" * 2048)

    def test_a_message_is_held_to_its_budget_in_bytes(self) -> None:
        self.assertEqual(cl.refusal("é" * 1024), "")
        self.assertIn("2048", cl.refusal("é" * 1025))
        self.assertTrue(cl.refusal("   "))
        with self.assertRaises(cl.ContractLogError):
            cl.payload(1, cl.MESSAGE, "x" * 2049)

    def test_no_place_zero_and_no_unknown_kind(self) -> None:
        with self.assertRaises(cl.ContractLogError):
            cl.payload(0, cl.MESSAGE, "hi")
        with self.assertRaises(cl.ContractLogError):
            cl.payload(1, "q", "hi")
        with self.assertRaises(cl.ContractLogError):
            cl.read_payload(b"m:no place")

    def test_lines_that_are_not_base64_are_refused(self) -> None:
        with self.assertRaises(cl.ContractLogError):
            cl.lines_of("not base64!")
        with self.assertRaises(cl.ContractLogError):
            cl.sealed_of(["abc"])


class ALogIsReadInItsSealedOrder(unittest.TestCase):
    def test_order_is_the_sealed_place_not_the_row_address(self) -> None:
        rows = [_row("4-12-1", "b", 2, cl.MESSAGE, "second"),
                _row("4-5-1", "a", 1, cl.MESSAGE, "first")]
        entries, problems = cl.open_entries(rows, _open)
        self.assertEqual([e.body for e in entries], ["first", "second"])
        self.assertEqual(problems, [])

    def test_an_entry_that_will_not_open_is_named_never_blank(self) -> None:
        bad = ("4-5-9", "t", "b", cl.lines_of(base64.b64encode(b"Zforged").decode()))
        entries, problems = cl.open_entries([_row("4-5-1", "a", 1, cl.MESSAGE, "hi"), bad], _open)
        self.assertEqual([e.body for e in entries], ["hi"])
        self.assertEqual(len(problems), 1)
        self.assertTrue(problems[0].startswith("4-5-9"))

    def test_a_second_entry_at_one_place_is_a_problem(self) -> None:
        rows = [_row("4-5-1", "a", 1, cl.MESSAGE, "one"), _row("4-5-2", "b", 1, cl.MESSAGE, "two")]
        entries, problems = cl.open_entries(rows, _open)
        self.assertEqual([e.body for e in entries], ["one"])
        self.assertIn("a second entry 1", problems[0])


class AReaderSeesTheirOwnCopy(unittest.TestCase):
    def _entries(self, *rows):
        entries, problems = cl.open_entries(list(rows), _open)
        self.assertEqual(problems, [])
        return entries

    def test_unread_counts_the_other_partys_messages_after_the_marker(self) -> None:
        entries = self._entries(_row("1", "a", 1, cl.MESSAGE, "hi"),
                                _row("2", "b", 2, cl.MESSAGE, "hello"),
                                _row("3", "b", 3, cl.MESSAGE, "there"),
                                _row("4", "a", 4, cl.READ, "2"))
        messages, unread, closed = cl.conversation(entries, reader="a")
        self.assertEqual(len(messages), 3)
        self.assertEqual(unread, 1)
        self.assertFalse(closed)
        _m, unread_b, _c = cl.conversation(entries, reader="b")
        self.assertEqual(unread_b, 1, "a's marker is not b's")

    def test_a_withdrawn_message_stays_listed_without_its_text(self) -> None:
        entries = self._entries(_row("1", "b", 1, cl.MESSAGE, "oops"),
                                _row("2", "a", 2, cl.WITHDRAWN, "1"))
        messages, unread, _closed = cl.conversation(entries, reader="a")
        self.assertEqual([(m.text, m.withdrawn) for m in messages], [("", True)])
        self.assertEqual(unread, 0)

    def test_a_closed_account_is_said(self) -> None:
        entries = self._entries(_row("1", "b", 1, cl.MESSAGE, "bye"), _row("2", "b", 2, cl.CLOSED))
        messages, _unread, closed = cl.conversation(entries, reader="a")
        self.assertTrue(closed)
        self.assertEqual([m.text for m in messages], ["bye"])


if __name__ == "__main__":
    unittest.main()
