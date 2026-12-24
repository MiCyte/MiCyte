"""The codec speed-ups of 2026-11-25 change no output, including on malformed input.

Each primitive below was rewritten for speed: the gamma code (a table for small values,
leading zeros found in C), the fixed-width field, the packed form, the transport hash (fed a
megabyte at a time), and the title-label codec (one integer conversion instead of one per
character). The old implementation of each is kept HERE, as the oracle, and the new one must
say exactly what it said — the same string, the same value, the same exception — over edge
cases and a seeded spread. Measured against a 3,961-document store before landing: every
bitstream, hash, packed form, decoded row and label identical.
"""

from __future__ import annotations

import hashlib
import random
import unittest

from micyte.core.datum_ops.datum_resolve import decode_label
from micyte.core.datum_ops.labels import encode_label_bits
from micyte.core.mss.document_codec import MssFormatError, _fixed_encode, _g_decode, _g_encode
from micyte.core.mss.transport import MSS_TRANSPORT_POLICY, pack_bits, transport_hash, unpack_bits

# --- the old implementations, verbatim --------------------------------------------------------

def old_g_encode(value: int) -> str:
    if value < 0:
        raise MssFormatError("cannot encode a negative integer")
    payload = bin(value + 1)[2:]
    return "0" * (len(payload) - 1) + payload


def old_g_decode(bits: str, cursor: int) -> tuple[int, int]:
    zeros = 0
    i = cursor
    n = len(bits)
    while i < n and bits[i] == "0":
        zeros += 1
        i += 1
    width = zeros + 1
    if i + width > n:
        raise MssFormatError("truncated gamma integer")
    return int(bits[i:i + width], 2) - 1, i + width


def old_fixed_encode(value: int, width: int) -> str:
    if width == 0:
        if value != 0:
            raise MssFormatError("non-zero value in a zero-width field")
        return ""
    if value < 0 or value >= (1 << width):
        raise MssFormatError(f"value {value} does not fit in {width} bits")
    return format(value, f"0{width}b")


def old_pack_bits(bitstream: str) -> bytes:
    return int("1" + bitstream, 2).to_bytes((len(bitstream) + 8) // 8, "big")


def old_transport_hash(bitstream: str) -> str:
    return "sha256:" + hashlib.sha256(f"{MSS_TRANSPORT_POLICY}:{bitstream}".encode()).hexdigest()


def old_encode_label_bits(label: str, *, bits: int = 512) -> str:
    raw = "".join(format(b, "08b") for b in label.encode("ascii"))
    if len(raw) > bits:
        raise ValueError(f"label {label!r} exceeds {bits} bits ({bits // 8} chars)")
    return raw.ljust(bits, "0")


def old_decode_label(text: str) -> str:
    if not text or len(text) % 8 or set(text) - {"0", "1"}:
        return text
    out: list[str] = []
    for i in range(0, len(text), 8):
        byte = int(text[i:i + 8], 2)
        if byte == 0:
            break
        if 32 <= byte <= 126:
            out.append(chr(byte))
    return "".join(out)


def outcome(fn, *args, **kwargs):
    try:
        return ("ok", fn(*args, **kwargs))
    except Exception as exc:  # the TYPE and message are part of what must not change
        return ("raised", type(exc).__name__, str(exc))


SEED = random.Random(20261125)


class TheGammaCodeIsUnchanged(unittest.TestCase):
    def test_encode_across_the_table_edge_and_beyond(self) -> None:
        values = [0, 1, 2, 4094, 4095, 4096, 4097, 2**20, 2**64 + 3, -1, True, False]
        values += [SEED.randrange(0, 2**16) for _ in range(500)]
        for value in values:
            with self.subTest(value=value):
                self.assertEqual(outcome(_g_encode, value), outcome(old_g_encode, value))

    def test_decode_including_malformed_streams(self) -> None:
        streams = ["1", "010", "011", "00111", "0", "00", "001", "", "0x1", "02101", "0 1",
                   "0001000", "1" * 9, "0" * 30 + "1" + "0" * 30,
                   "".join(old_g_encode(SEED.randrange(0, 9000)) for _ in range(300))]
        for bits in streams:
            for cursor in range(0, min(len(bits), 40) + 1):
                with self.subTest(bits=bits[:20], cursor=cursor):
                    self.assertEqual(outcome(_g_decode, bits, cursor),
                                     outcome(old_g_decode, bits, cursor))

    def test_fixed_width_fields(self) -> None:
        for width in (0, 1, 7, 64, 65, 80):
            for value in (0, 1, 2**width - 1 if width else 0, 2**width, -1):
                with self.subTest(width=width, value=value):
                    self.assertEqual(outcome(_fixed_encode, value, width),
                                     outcome(old_fixed_encode, value, width))


class ThePackedFormAndTheHashAreUnchanged(unittest.TestCase):
    def test_pack_round_trip_and_bytes(self) -> None:
        streams = ["", "0", "1", "00000000", "1" * 8, "0" * 9, "10" * 1000]
        streams += ["".join(SEED.choice("01") for _ in range(SEED.randrange(0, 3000)))
                    for _ in range(50)]
        for bits in streams:
            with self.subTest(n=len(bits)):
                self.assertEqual(pack_bits(bits), old_pack_bits(bits))
                self.assertEqual(unpack_bits(pack_bits(bits)), bits)

    def test_the_hash_across_chunk_boundaries(self) -> None:
        chunk = 1 << 20
        for n in (0, 1, chunk - 1, chunk, chunk + 1, 2 * chunk + 5):
            bits = "".join(SEED.choice("01") for _ in range(min(n, 64))) * (n // 64 + 1)
            bits = bits[:n]
            with self.subTest(n=n):
                self.assertEqual(transport_hash(bits), old_transport_hash(bits))
        self.assertEqual(transport_hash("é1"), old_transport_hash("é1"))  # any text, not only bits


class TheLabelCodecIsUnchanged(unittest.TestCase):
    def test_encode(self) -> None:
        labels = ["", "a", "Plumbing", "x" * 64, "x" * 65, "tab\there", "café", "~ !"]
        for label in labels:
            with self.subTest(label=label):
                self.assertEqual(outcome(encode_label_bits, label),
                                 outcome(old_encode_label_bits, label))
                self.assertEqual(outcome(encode_label_bits, label, bits=16),
                                 outcome(old_encode_label_bits, label, bits=16))

    def test_decode_including_nul_control_bytes_and_plain_text(self) -> None:
        def bits_of(data: bytes) -> str:
            return "".join(format(b, "08b") for b in data)

        cases = ["", "1011", "Plain label", "0101010", "0102" * 4, bits_of(b"Roof"),
                 bits_of(b"Ro\x00of"), bits_of(b"\x00abc"), bits_of(b"a\x07b\x1bc\x7f\xffd"),
                 bits_of(b"Gutters").ljust(512, "0"), "0" * 512, "1" * 512]
        cases += [bits_of(bytes(SEED.randrange(256) for _ in range(SEED.randrange(1, 70))))
                  for _ in range(300)]
        for text in cases:
            with self.subTest(text=text[:24]):
                self.assertEqual(decode_label(text), old_decode_label(text))


if __name__ == "__main__":
    unittest.main()
