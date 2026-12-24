"""A store keeps a document's stream packed, and the transport hands it over packed.

`encode_rows` answers with what a store writes (`packed`, `bit_count`, `datum_count`, `hash`);
the `0`/`1` text is spelled only when somebody reads `bitstream`. `decode_rows_packed` reads the
stored bytes back. Both run on the Rust core when it is installed and on the reference
otherwise, and must agree with the reference's own `pack_bits`, `transport_hash` and
`decode_rows` either way — so every test here runs twice: in a class as installed, and in its
twin `...WithoutTheCore`, which switches the core off.
"""

from __future__ import annotations

import json
import random
import unittest
from pathlib import Path
from unittest import mock

from micyte.core.mss import native
from micyte.core.mss import transport as tr
from micyte.core.mss.document_codec import MssFormatError

VECTORS = Path(__file__).resolve().parents[3] / "docs" / "standards" / "mss" / "vectors"
V4 = json.loads((VECTORS / "v4-transport.json").read_text(encoding="utf-8"))
PACKED = json.loads((VECTORS / "primitives.json").read_text(encoding="utf-8"))["packed"]


def _rows(rng: random.Random) -> list[tuple[str, object]]:
    values = [None, True, 0, -7, 2 ** 70, 1.5, "", "gold", "日本", [1, "a"], {"k": [None, 2]}]
    return [(f"1-1-{i}", rng.choice(values)) for i in range(1, 2 + rng.randrange(12))]


class _WithoutTheCore(unittest.TestCase):
    """The same tests with the core switched off: the reference answers everything."""

    def setUp(self) -> None:
        self.enterContext(mock.patch.object(native, "NATIVE", None))


class _AnEncoding:
    def test_the_four_fields_are_the_references(self) -> None:
        rng = random.Random(5)
        for case in range(300):
            rows = _rows(rng)
            encoded = tr.encode_rows(rows)
            text = tr._encode_pairs_reference(rows).bitstream
            with self.subTest(case=case, native=native.NATIVE is not None):
                self.assertEqual((encoded.packed, encoded.bit_count, encoded.datum_count, encoded.hash),
                                 (tr.pack_bits(text), len(text), len(rows), tr.transport_hash(text)))
                self.assertEqual(encoded.bitstream, text)

    def test_every_vector(self) -> None:
        for vector in V4["vectors"]:
            encoded = tr.encode_rows([(a, r) for a, r in vector["rows"]])
            with self.subTest(vector=vector["name"]):
                self.assertEqual(encoded.packed.hex(), vector["packed_hex"])
                self.assertEqual(encoded.bit_count, len(vector["bitstream"]))
                self.assertEqual(encoded.hash, vector["hash"])


class _TheStoredBytes:
    def test_every_vector_decodes_and_hashes_from_its_bytes(self) -> None:
        for vector in V4["vectors"]:
            packed = bytes.fromhex(vector["packed_hex"])
            with self.subTest(vector=vector["name"]):
                self.assertEqual(tr.decode_rows_packed(packed), tr._decode_rows_reference(vector["bitstream"]))
                self.assertEqual(tr.decode_rows_packed(memoryview(packed)), tr.decode_rows_packed(packed))
                self.assertEqual(tr.packed_hash(packed), vector["hash"])
                self.assertEqual(tr.packed_bit_count(packed), len(vector["bitstream"]))

    def test_the_bit_count_is_the_sentinels_not_the_bytes(self) -> None:
        # Trailing zeros are stream; leading zero bytes are not.
        for case in PACKED:
            packed = bytes.fromhex(case["packed_hex"])
            with self.subTest(bits=case["bits"]):
                self.assertEqual(tr.packed_bit_count(packed), len(case["bits"]))
                self.assertEqual(tr.packed_bit_count(b"\x00" + packed), len(case["bits"]))

    def test_bytes_without_a_sentinel_are_refused_as_the_reference_refuses(self) -> None:
        for packed in (b"", b"\x00", b"\x00\x00"):
            with self.subTest(packed=packed):
                for call in (tr.decode_rows_packed, tr.packed_hash, tr.packed_bit_count):
                    with self.assertRaises(MssFormatError):
                        call(packed)

    def test_a_refused_stream_is_the_references_refusal(self) -> None:
        for case in V4["refused"]:
            with self.subTest(case=case["name"]):
                with self.assertRaises(MssFormatError):
                    tr.decode_rows_packed(tr.pack_bits(case["bitstream"]))

    def test_text_and_bytes_do_not_cross(self) -> None:
        # A caller's error, not a stream the core declined: the count a health check reads
        # stays where it was.
        packed = bytes.fromhex(V4["vectors"][0]["packed_hex"])
        declined = native.status()["declined"]
        with self.assertRaises(TypeError):
            tr.decode_rows(packed)
        self.assertEqual(native.status()["declined"], declined)
        for wrong in (V4["vectors"][0]["bitstream"], 3, None):
            for call in (tr.decode_rows_packed, tr.packed_hash, tr.packed_bit_count):
                with self.subTest(call=call.__name__, wrong=wrong), self.assertRaises(TypeError):
                    call(wrong)
        self.assertEqual(native.status()["declined"], declined)


class AnEncodingIsWhatAStoreWrites(_AnEncoding, unittest.TestCase):
    pass


class AnEncodingIsWhatAStoreWritesWithoutTheCore(_AnEncoding, _WithoutTheCore):
    pass


class TheStoredBytesReadBack(_TheStoredBytes, unittest.TestCase):
    pass


class TheStoredBytesReadBackWithoutTheCore(_TheStoredBytes, _WithoutTheCore):
    pass


@unittest.skipIf(native.NATIVE is None, "the core is not on in this process")
class TheCoreAnswersItself(unittest.TestCase):
    """Every comparison above would still agree if the transport mis-called the binding and
    sent every call to the reference; this holds that the core answered the vectors itself."""

    def test_no_vector_is_declined(self) -> None:
        declined = native.status()["declined"]
        for vector in V4["vectors"]:
            packed = bytes.fromhex(vector["packed_hex"])
            tr.encode_rows([(a, r) for a, r in vector["rows"]])
            tr.decode_rows_packed(packed)
            tr.packed_hash(packed)
        self.assertEqual(native.status()["declined"], declined)


class OnlyBitsArePacked(unittest.TestCase):
    """2026-12-04 (review): ``int(text, 2)`` took whitespace, ``_``, a sign and Unicode
    digits, so text that was not a bitstream packed to bytes that said nothing was wrong."""

    def test_a_clean_stream_round_trips(self) -> None:
        for bits in ("", "0", "1", "0001", "1" * 9, "01" * 37):
            with self.subTest(bits=bits):
                self.assertEqual(tr.unpack_bits(tr.pack_bits(bits)), bits)

    def test_anything_else_is_refused(self) -> None:
        for text in ("1_1", " 101", "101\n", "+101", "-1", "0b11", "012", "1\u0661", "1 0"):
            with self.subTest(text=text):
                with self.assertRaises(MssFormatError):
                    tr.pack_bits(text)


if __name__ == "__main__":
    unittest.main()
