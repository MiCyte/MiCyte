"""A kept file's rows are datums a call can say (``micyte.core.mpi.files``).

A file a sandbox keeps is a document whose rows are the file. A call reads a document's
datums, so a kept file needs no grammar of its own on the wire: its size is one number on
one reference, and each piece is an integer and its width. This holds the mapping both
ways, and that what it makes is a datum both spellings of an answer carry.
"""

from __future__ import annotations

import unittest

from micyte.core.datum_ops.artifact import CHUNK_BYTES, encode_artifact
from micyte.core.mpi import (
    DONE,
    Answer,
    Datum,
    Target,
    answer_from_json,
    answer_to_json,
    decode_answer,
    encode_answer,
    files,
)
from micyte.core.mpi.call import check_datum
from micyte.core.mpi.files import NotAKeptFile

PARENT = "1-1-3"


def stored(blob: bytes) -> list[tuple[str, list]]:
    """A file's rows as a store hands them back: its numbers are kept as text."""
    return [(address, [str(cell) if at in (1, 2) else cell for at, cell in enumerate(cells)])
            for address, cells in encode_artifact(blob, boolean_parent=PARENT)]


def a_file(size: int) -> bytes:
    """``size`` octets with a zero wherever a piece begins or ends, where an integer
    would forget one."""
    blob = bytearray((7 * at + 3) % 251 for at in range(size))
    for at in range(0, size, CHUNK_BYTES):
        blob[at] = 0
        blob[min(size - 1, at + CHUNK_BYTES - 1)] = 0
    return bytes(blob)


def pieces(datums: dict) -> list[Datum]:
    return [datum for where, datum in sorted(datums.items()) if where[:2] == files.PIECES]


class AFileIsItsDatums(unittest.TestCase):
    SIZES = (0, 1, 2, CHUNK_BYTES - 1, CHUNK_BYTES, CHUNK_BYTES + 1, 2 * CHUNK_BYTES, 5000)

    def test_the_datums_say_the_file_octet_for_octet(self) -> None:
        for size in self.SIZES:
            blob = a_file(size)
            with self.subTest(size=size):
                datums = files.datums_of(stored(blob))
                self.assertEqual(files.size_of(datums[(2, 1, 1)]), size)
                self.assertEqual(len(pieces(datums)), -(-size // CHUNK_BYTES))
                self.assertEqual(files.bytes_of(size, pieces(datums)), blob)

    def test_a_file_of_zeros_keeps_every_octet(self) -> None:
        blob = b"\0" * (CHUNK_BYTES + 3)
        datums = files.datums_of(stored(blob))
        self.assertEqual([datum.tuples[0][1] for datum in pieces(datums)], [0, 0])
        self.assertEqual(files.bytes_of(len(blob), pieces(datums)), blob)

    def test_each_is_a_datum_a_call_can_carry_in_both_spellings(self) -> None:
        datums = files.datums_of(stored(a_file(CHUNK_BYTES + 9)))
        for where, datum in datums.items():
            with self.subTest(at=where):
                self.assertEqual(check_datum(datum, below=where[0]), datum)
        run = tuple(pieces(datums))
        answer = Answer(DONE, Target(None, "run", files.piece_address(1), len(run)), None, run)
        self.assertEqual(answer_from_json(answer_to_json(answer)), answer)
        self.assertEqual(decode_answer(encode_answer(answer)), answer)

    def test_the_header_is_the_chain_the_file_declares(self) -> None:
        datums = files.datums_of(stored(b"abc"))
        self.assertEqual(datums[(2, 1, 1)], Datum(tuples=((PARENT, 3),)))
        self.assertEqual(datums[(3, 1, 1)], Datum(tuples=(("2-1-1", 1),)))
        self.assertEqual(datums[(4, 1, 1)], Datum(tuples=(("3-1-1", 0),)))
        self.assertEqual(datums[(5, 1, 1)],
                         Datum(tuples=(("4-1-1", int.from_bytes(b"abc", "big")), ("4-1-1", 3))))
        self.assertEqual(files.piece_address(7), "5-1-7")


class WhatIsNotAKeptFile(unittest.TestCase):
    def refused(self, said: str, function, *args) -> None:
        with self.assertRaises(NotAKeptFile) as caught:
            function(*args)
        self.assertIn(said, str(caught.exception))

    def test_rows_of_another_shape(self) -> None:
        self.refused("has 3 cells", files.datums_of, [("5-1-1", ["4-1-1", 1, "2"])])
        self.refused("is not a whole number", files.datums_of, [("2-1-1", [PARENT, "many"])])
        self.refused("is not a whole number", files.datums_of, [("2-1-1", [PARENT, True])])
        self.refused("is below zero", files.datums_of, [("2-1-1", [PARENT, "-1"])])

    def test_a_piece_that_is_not_octets(self) -> None:
        kind, magnitude = encode_artifact(b"\x01\x02", boolean_parent=PARENT)[-1][1][1:3]
        self.refused("does not fit the 1 octet(s) it says", files.datums_of,
                     [("5-1-1", ["4-1-1", kind, magnitude, 1])])
        self.refused("a piece is one octet or more", files.datums_of,
                     [("5-1-1", ["4-1-1", kind, magnitude, 0])])
        text_kind = 2
        self.refused("5-1-1", files.datums_of, [("5-1-1", ["4-1-1", text_kind, "0", 1])])

    def test_datums_that_do_not_say_a_file(self) -> None:
        one, two = (Datum(tuples=(("4-1-1", 7), ("4-1-1", 1))),
                    Datum(tuples=(("4-1-1", 8), ("4-1-1", 1))))
        self.assertEqual(files.bytes_of(2, [one, two]), b"\x07\x08")
        self.refused("hold 1 octets and the file says 2", files.bytes_of, 2, [one])
        self.refused("hold 2 octets and the file says 1", files.bytes_of, 1, [one, two])
        self.refused("two values on one reference", files.octets_of,
                     Datum(tuples=(("4-1-1", 7),)))
        self.refused("are on one reference", files.octets_of,
                     Datum(tuples=(("4-1-1", 7), ("3-1-1", 1))))
        self.refused("does not fit", files.octets_of,
                     Datum(tuples=(("4-1-1", 256), ("4-1-1", 1))))
        self.refused("is not a whole number", files.octets_of,
                     Datum(tuples=(("4-1-1", True), ("4-1-1", 1))))
        self.refused("is below zero", files.octets_of,
                     Datum(tuples=(("4-1-1", -1), ("4-1-1", 1))))
        self.refused("one reference and one number", files.size_of, one)
        self.refused("is not a whole number", files.size_of, Datum(tuples=((PARENT, "x"),)))


if __name__ == "__main__":
    unittest.main()
