"""An MPI decoder reads a frame or refuses it. It never guesses, and it never falls over.

A frame arrives from a device on a wire, so every bit of it is somebody else's. Three things
follow, and each is held here:

- what the specification says a reader refuses, it refuses (the vectors' ``refused`` lists);
- no frame is the beginning of another, so a frame cut short by its transport, or one with
  bits added, is refused and not read as a shorter call;
- a forged count costs the reader nothing, and no input at all makes the decoder raise
  anything but its own refusal;
- what is read is a call that can be written again in both spellings, so an integer longer
  than its reader writes in decimal is refused where it is read.
"""

from __future__ import annotations

import json
import random
import sys
import unittest
from pathlib import Path

from micyte.core.mpi import (
    PARTS_MAX,
    Answer,
    Call,
    Datum,
    MpiFormatError,
    Target,
    TupleEdit,
    answer_to_json,
    call_from_json,
    call_to_json,
    decode,
    decode_path,
    encode_answer,
    encode_call,
    node,
    pack,
    parse_path,
    under,
    unpack,
)
from micyte.core.mpi.paths import g

REPO_ROOT = Path(__file__).resolve().parents[3]
VECTORS = REPO_ROOT / "docs" / "standards" / "mpi" / "vectors"

#: The active set a refused frame is decoded against: the worked example's log.
LOG = ["3-1-1", "3-1-2"]


def _load(name: str) -> dict:
    return json.loads((VECTORS / name).read_text(encoding="utf-8"))


class EveryRefusalIsRefused(unittest.TestCase):
    def test_every_refused_frame(self) -> None:
        refused = _load("frames.json")["refused"]
        self.assertGreaterEqual(len(refused), 30)
        for case in refused:
            with self.subTest(case=case["name"]), self.assertRaises(MpiFormatError):
                decode(case["bits"], LOG)

    def test_every_refused_call(self) -> None:
        refused = _load("calls.json")["refused"]
        self.assertGreaterEqual(len(refused), 30)
        for case in refused:
            with self.subTest(case=case["name"]), self.assertRaises(MpiFormatError):
                call_from_json(case["json"] if "json" in case else case["text"])

    def test_every_refused_path_and_address(self) -> None:
        paths = _load("paths.json")
        for case in paths["text_refused"]:
            with self.subTest(text=case["name"]), self.assertRaises(MpiFormatError):
                parse_path(case["text"])
        for case in paths["bits_refused"]:
            with self.subTest(bits=case["name"]), self.assertRaises(MpiFormatError):
                decode_path(case["bits"])
        for case in paths["system_tree_refused"]:
            with self.subTest(path=case["name"]), self.assertRaises(MpiFormatError):
                node(case["path"])
        for case in paths["under_refused"]:
            with self.subTest(address=case["name"]), self.assertRaises(MpiFormatError):
                under(case["under"], case["address"])

    def test_a_zero_is_not_an_ordinal_in_either_spelling(self) -> None:
        # Text refuses it. Bits cannot spell it: the shortest code an ordinal has, a single
        # `1`, is already the ordinal 1.
        with self.assertRaises(MpiFormatError):
            parse_path("1-0")
        for count in (1, 2, 5):
            with self.subTest(count=count):
                self.assertEqual(decode_path(g(count) + "1" * count), (1,) * count)


class NoFrameIsTheBeginningOfAnother(unittest.TestCase):
    """Cut anywhere, or given one more bit, a frame is refused. A transport that drops the
    tail of a packed frame therefore cannot turn an edit into a shorter, valid one."""

    def _frames(self):
        data = _load("frames.json")
        for entry in (*data["frames"], *data["answers"]):
            yield entry["name"], entry["bits"], entry.get("active_set")

    def test_every_cut_and_every_extension_of_every_vector_is_refused(self) -> None:
        checked = 0
        for name, bits, active in self._frames():
            for other in (*(bits[:cut] for cut in range(len(bits))), bits + "0", bits + "1"):
                with self.subTest(frame=name, length=len(other)), \
                        self.assertRaises(MpiFormatError):
                    decode(other, active)
                checked += 1
        self.assertGreater(checked, 3000)

    def test_a_packed_frame_that_lost_its_last_byte_is_refused(self) -> None:
        for name, bits, active in self._frames():
            packed = pack(bits)
            if len(packed) < 2:
                continue
            with self.subTest(frame=name):
                shorter = unpack(packed[:-1])
                self.assertEqual(shorter, bits[:-8])
                with self.assertRaises(MpiFormatError):
                    decode(shorter, active)


class ThePackedFormIsMssPackedForm(unittest.TestCase):
    def test_zero_bytes_in_front_are_not_part_of_the_frame(self) -> None:
        bits = _load("frames.json")["frames"][5]["bits"]
        packed = pack(bits)
        self.assertEqual(unpack(b"\x00\x00" + packed), bits)
        self.assertEqual(unpack(bytearray(packed)), bits)

    def test_bytes_with_no_sentinel_are_refused(self) -> None:
        for raw in (b"", b"\x00", b"\x00\x00\x00"):
            with self.subTest(raw=raw), self.assertRaises(MpiFormatError):
                unpack(raw)
        with self.assertRaises(MpiFormatError):
            pack("10 1")

    def test_it_is_the_form_the_mss_reference_packs(self) -> None:
        from micyte.core.mss.transport import pack_bits, unpack_bits

        for entry in _load("frames.json")["frames"]:
            with self.subTest(frame=entry["name"]):
                self.assertEqual(pack_bits(entry["bits"]).hex(), entry["packed_hex"])
                self.assertEqual(unpack_bits(bytes.fromhex(entry["packed_hex"])), entry["bits"])


class TheDecoderNeverFallsOver(unittest.TestCase):
    """Whatever the bits, the decoder returns a call it would itself write, or raises
    ``MpiFormatError``. Any other exception is a way to stop an instance with one frame."""

    def _read(self, bits: str) -> None:
        try:
            said = decode(bits, LOG)
        except MpiFormatError:
            return
        if isinstance(said, Call):
            again = decode(encode_call(said), LOG)
            self.assertEqual(json.dumps(call_to_json(again), sort_keys=True),
                             json.dumps(call_to_json(said), sort_keys=True))
        else:
            self.assertIsInstance(said, Answer)
            again = decode(encode_answer(said))
            self.assertEqual(json.dumps(answer_to_json(again), sort_keys=True),
                             json.dumps(answer_to_json(said), sort_keys=True))

    def test_every_single_bit_flip_of_every_vector(self) -> None:
        data = _load("frames.json")
        flipped = 0
        for entry in (*data["frames"], *data["answers"]):
            bits = entry["bits"]
            for at in range(len(bits)):
                other = bits[:at] + ("1" if bits[at] == "0" else "0") + bits[at + 1:]
                with self.subTest(frame=entry["name"], bit=at):
                    self._read(other)
                flipped += 1
        self.assertGreater(flipped, 3000)

    def _noise(self, rng: random.Random, most: int) -> str:
        # `random()` and `getrandbits()` are the two calls whose sequence Python promises
        # not to change between versions, so the same frames are tried everywhere.
        length = int(rng.random() * (most + 1))
        return format(rng.getrandbits(length), f"0{length}b") if length else ""

    def test_twenty_thousand_frames_of_noise(self) -> None:
        rng = random.Random(20261209)
        read = 0
        for _ in range(20_000):
            # Most of them start as a v0 frame, so the noise reaches the bodies.
            bits = ("1" if rng.random() < 0.9 else "") + self._noise(rng, 160)
            try:
                decode(bits, LOG)
            except MpiFormatError:
                pass
            else:
                read += 1
            self._read(bits)
        # 23 are read with this seed (2026-12-09).
        self.assertGreater(read, 10, "the noise never formed a frame, so it tested nothing")

    def test_the_head_of_one_vector_and_the_tail_of_noise(self) -> None:
        # Noise alone seldom gets past a head. A real head with a noisy body does.
        data = _load("frames.json")
        heads = [entry["bits"] for entry in (*data["frames"], *data["answers"])]
        rng = random.Random(1209)
        read = 0
        for _ in range(20_000):
            whole = heads[int(rng.random() * len(heads))]
            bits = whole[:int(rng.random() * (len(whole) + 1))] + self._noise(rng, 60)
            try:
                decode(bits, LOG)
            except MpiFormatError:
                pass
            else:
                read += 1
            self._read(bits)
        # 158 are read with this seed (2026-12-09), across every verb and the answers.
        self.assertGreater(read, 100, "few spliced frames were read, so this tested little")

    def test_a_forged_count_is_refused_before_anything_is_built(self) -> None:
        refused = {case["name"]: case["bits"] for case in _load("frames.json")["refused"]}
        for name in ("count-above-the-limit", "more-ordinals-than-bits", "too-many-references",
                     "text-longer-than-the-frame", "answer-run-longer-than-the-frame"):
            with self.subTest(case=name), self.assertRaises(MpiFormatError):
                decode(refused[name], LOG)
        # A count of 2^32 - 1 references at no bits each, in fourteen bytes.
        many = ("1" + "001" + "0" + "0" + "10" + "00110" + "1" + "1"       # write 5-0-1
                + "1" + "010" + "00101" + "011" + "1"                      # a table of one
                + "1" + "0" * 31 + "1" + "0" * 32 + "0")                   # refs-only, 2^32 - 1
        with self.assertRaises(MpiFormatError):
            decode(many, LOG)

    def test_a_table_holds_no_more_addresses_than_the_limit(self) -> None:
        """65,535 addresses are read; 65,536 are refused, and for that reason."""
        head = "1" + "001" + "0" + "0" + "10" + g(1) + g(1) + g(0)        # write 1-1-1
        nothing = "1" + g(0) + "0"                                       # refs-only, no title

        def table(size: int) -> str:
            return "1" + g(size) + "".join(g(0) + g(0) + g(k) for k in range(size))

        call = decode(head + table(PARTS_MAX) + nothing)
        self.assertEqual(call.body.references(), ())
        with self.assertRaises(MpiFormatError) as refusal:
            decode(head + table(PARTS_MAX + 1) + nothing)
        self.assertIn(f"at most {PARTS_MAX} addresses", str(refusal.exception))


class AnIntegerLongerThanItsReaderWrites(unittest.TestCase):
    """A frame puts no bound on an integer value (§8), and Python writes one in decimal
    only up to a length its host sets: 4,300 digits unless that is changed. Until
    2026-12-28 a longer one was read into a call that had no JSON spelling and that no row
    could keep, and the door raised in the middle of its write: a ``500`` from one frame
    by any seated sender, and a bus node that stopped. It is refused where a call is read.

    The bound is the process's and other modules move it
    (``test_artifact_magnitude_ceiling`` says how that was learned), so it is set here
    and not assumed."""

    DIGITS = 4300

    def setUp(self) -> None:
        kept = sys.get_int_max_str_digits()
        self.addCleanup(sys.set_int_max_str_digits, kept)
        sys.set_int_max_str_digits(self.DIGITS)

    def said(self, value: int, *, as_an_edit: bool = False) -> tuple[str, str]:
        """A call carrying ``value``, as its frame's bits and as its JSON. Written with
        the bound lifted: a writer that keeps it cannot say such a number at all."""
        sys.set_int_max_str_digits(0)
        try:
            call = Call("edit", Target(None, "one", "4-2-1"), None, TupleEdit(1, value)) \
                if as_an_edit else Call("write", Target(None, "one", "4-2-1"), None,
                                        Datum(tuples=(("3-1-1", value), ("3-1-2", ""))))
            return encode_call(call), json.dumps(call_to_json(call))
        finally:
            sys.set_int_max_str_digits(self.DIGITS)

    def test_the_longest_integer_that_is_written_is_read_in_both_spellings(self) -> None:
        for value in (10 ** (self.DIGITS - 1), -(10 ** (self.DIGITS - 1))):
            bits, text = self.said(value)
            self.assertEqual(decode(bits).body.tuples[0][1], value)
            self.assertEqual(call_from_json(text).body.tuples[0][1], value)

    def test_one_digit_more_is_refused_in_both_spellings(self) -> None:
        for what, value, as_an_edit in (("a datum's value", 10 ** self.DIGITS, False),
                                        ("below zero", -(10 ** self.DIGITS), False),
                                        ("one tuple's new value", 10 ** self.DIGITS, True),
                                        ("far longer", 1 << 200_000, False)):
            bits, text = self.said(value, as_an_edit=as_an_edit)
            with self.subTest(what, spelling="bits"), self.assertRaises(MpiFormatError):
                decode(bits)
            with self.subTest(what, spelling="JSON"), self.assertRaises(MpiFormatError):
                call_from_json(text)

    def test_and_no_call_is_written_with_one(self) -> None:
        sys.set_int_max_str_digits(0)
        try:
            call = Call("write", Target(None, "one", "4-2-1"), None,
                        Datum(tuples=(("3-1-1", 10 ** self.DIGITS), ("3-1-2", ""))))
        finally:
            sys.set_int_max_str_digits(self.DIGITS)
        with self.assertRaises(MpiFormatError):
            encode_call(call)
        with self.assertRaises(MpiFormatError):
            call_to_json(call)


if __name__ == "__main__":
    unittest.main()
