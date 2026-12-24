"""A call has two spellings, bits and JSON, and both are read into one call.

A module sends bits; a browser, an app's front end and a script send JSON. The party that
answers must not be able to tell which arrived, or there are two interfaces and the smaller
one is the one nobody tests. Every vector is therefore read from both spellings and the
results compared as text (Python holds ``True`` equal to ``1``; the standard does not).
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from micyte.core.mpi import (
    Answer,
    Call,
    Datum,
    MpiFormatError,
    Target,
    TupleEdit,
    answer_from_json,
    answer_to_json,
    call_from_json,
    call_to_json,
    decode,
    decode_answer,
    decode_call,
    encode_answer,
    encode_call,
    pack,
    read_head,
    unpack,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
VECTORS = REPO_ROOT / "docs" / "standards" / "mpi" / "vectors"


def _load(name: str) -> dict:
    return json.loads((VECTORS / name).read_text(encoding="utf-8"))


def _text(spelled: dict) -> str:
    return json.dumps(spelled, sort_keys=True, ensure_ascii=False)


class EveryFrameSaysItsCall(unittest.TestCase):
    def setUp(self) -> None:
        self.frames = _load("frames.json")

    def test_every_frame_decodes_to_its_call_from_bits_and_from_bytes(self) -> None:
        for entry in self.frames["frames"]:
            with self.subTest(frame=entry["name"]):
                active = entry.get("active_set")
                self.assertEqual(_text(call_to_json(decode_call(entry["bits"], active))),
                                 _text(entry["call"]))
                packed = bytes.fromhex(entry["packed_hex"])
                self.assertEqual(unpack(packed), entry["bits"])
                self.assertEqual(pack(entry["bits"]), packed)
                self.assertEqual(len(entry["bits"]), entry["bit_length"])
                self.assertEqual(len(packed), entry["byte_length"])
                self.assertEqual(len(packed), (len(entry["bits"]) + 8) // 8)
                self.assertEqual("".join(bits for _, bits in entry["fields"]), entry["bits"])
                self.assertIsInstance(decode(entry["bits"], active), Call)

    def test_every_answer_decodes_to_what_it_says(self) -> None:
        for entry in self.frames["answers"]:
            with self.subTest(answer=entry["name"]):
                answer = decode_answer(entry["bits"])
                self.assertEqual(_text(answer_to_json(answer)), _text(entry["answer"]))
                self.assertEqual(encode_answer(answer), entry["bits"])
                self.assertEqual(unpack(bytes.fromhex(entry["packed_hex"])), entry["bits"])
                self.assertEqual("".join(bits for _, bits in entry["fields"]), entry["bits"])
                self.assertIsInstance(decode(entry["bits"]), Answer)

    def test_a_frame_that_indexes_the_stored_set_is_refused_without_one(self) -> None:
        indexed = [entry for entry in self.frames["frames"] if "active_set" in entry]
        self.assertGreaterEqual(len(indexed), 3)
        for entry in indexed:
            with self.subTest(frame=entry["name"]), self.assertRaises(MpiFormatError):
                decode_call(entry["bits"])

    def test_the_receivers_set_decides_what_an_index_means(self) -> None:
        by_name = {entry["name"]: entry for entry in self.frames["frames"]}
        one, other = by_name["reading-at-cursor"], by_name["reading-at-cursor-other-set"]
        self.assertEqual(one["bits"], other["bits"])
        self.assertNotEqual(one["active_set"], other["active_set"])
        self.assertNotEqual(_text(one["call"]), _text(other["call"]))

    def test_the_receiver_can_find_the_document_before_it_reads_the_body(self) -> None:
        # The head alone names the node and the datum; the active set may then be looked up.
        entry = next(e for e in self.frames["frames"] if e["name"] == "reading-at-address")
        head = read_head(entry["bits"])
        self.assertEqual((head.verb, head.target.select, head.target.address),
                         ("edit", "one", "4-2-2160"))
        asked = []

        def lookup(seen):
            asked.append(seen.target.address)
            return entry["active_set"]

        self.assertEqual(_text(call_to_json(decode_call(entry["bits"], lookup))),
                         _text(entry["call"]))
        self.assertEqual(asked, ["4-2-2160"])

    def test_a_wrong_active_set_is_the_receivers_fault_not_the_frames(self) -> None:
        entry = next(e for e in self.frames["frames"] if e["name"] == "reading-at-address")
        with self.assertRaises(ValueError) as caught:
            decode_call(entry["bits"], ["3-1-2", "3-1-1"])          # not in canonical order
        self.assertNotIsInstance(caught.exception, MpiFormatError)


class EveryJsonSaysItsCall(unittest.TestCase):
    def setUp(self) -> None:
        self.calls = _load("calls.json")

    def test_every_call_reads_the_same_from_json_and_from_its_frame(self) -> None:
        for entry in self.calls["calls"]:
            with self.subTest(call=entry["name"]):
                from_json = call_from_json(entry["json"])
                from_text = call_from_json(json.dumps(entry["json"]))
                from_bits = decode_call(entry["bits"])
                for read in (from_json, from_text, from_bits):
                    self.assertEqual(_text(call_to_json(read)), _text(entry["json"]))
                self.assertEqual(encode_call(from_json), entry["bits"])
                self.assertEqual(pack(entry["bits"]).hex(), entry["packed_hex"])

    def test_every_answer_reads_the_same_from_json_and_from_its_frame(self) -> None:
        for entry in self.calls["answers"]:
            with self.subTest(answer=entry["name"]):
                from_json = answer_from_json(entry["json"])
                self.assertEqual(_text(answer_to_json(from_json)), _text(entry["json"]))
                self.assertEqual(_text(answer_to_json(decode_answer(entry["bits"]))),
                                 _text(entry["json"]))
                self.assertEqual(encode_answer(from_json), entry["bits"])

    def test_every_other_spelling_is_read_as_the_call_it_names(self) -> None:
        by_name = {entry["name"]: entry["json"] for entry in self.calls["calls"]}
        self.assertGreaterEqual(len(self.calls["also_read"]), 3)
        for entry in self.calls["also_read"]:
            with self.subTest(spelling=entry["name"]):
                self.assertNotEqual(_text(entry["json"]), _text(by_name[entry["read_as"]]))
                self.assertEqual(_text(call_to_json(call_from_json(entry["json"]))),
                                 _text(by_name[entry["read_as"]]))

    def test_the_two_files_hold_one_call_under_each_name(self) -> None:
        # frames.json writes some frames against the receiver's table and calls.json writes
        # every frame with its own: two frames, and under each name one call.
        frames = {entry["name"]: entry for entry in _load("frames.json")["frames"]}
        differing = 0
        for entry in self.calls["calls"]:
            with self.subTest(call=entry["name"]):
                self.assertEqual(_text(frames[entry["name"]]["call"]), _text(entry["json"]))
                differing += frames[entry["name"]]["bits"] != entry["bits"]
        self.assertGreaterEqual(differing, 3)


class AValueKeepsItsKind(unittest.TestCase):
    """``True == 1`` in Python. In a call they are a boolean and an integer."""

    def _edit(self, value: object) -> Call:
        return Call("edit", Target(None, "one", "4-2-1"), None, TupleEdit(0, value))

    def test_a_boolean_is_not_the_integer_it_equals(self) -> None:
        for boolean, integer in ((True, 1), (False, 0)):
            with self.subTest(boolean=boolean):
                self.assertNotEqual(encode_call(self._edit(boolean)),
                                    encode_call(self._edit(integer)))
                back = decode_call(encode_call(self._edit(boolean))).body.value
                self.assertIs(back, boolean)
                back = decode_call(encode_call(self._edit(integer))).body.value
                self.assertIs(type(back), int)

    def test_text_that_looks_like_a_number_stays_text(self) -> None:
        for text in ("5", "007", "-1", "true", ""):
            with self.subTest(text=text):
                back = decode_call(encode_call(self._edit(text))).body.value
                self.assertEqual((back, type(back)), (text, str))
                spelled = call_to_json(self._edit(text))
                self.assertEqual(call_from_json(json.dumps(spelled)).body.value, text)

    def test_an_integer_past_what_json_numbers_hold_is_not_rounded(self) -> None:
        for value in (2 ** 53, -(2 ** 53), 2 ** 200 + 1, -(2 ** 64) - 1):
            with self.subTest(value=value):
                spelled = call_to_json(self._edit(value))
                self.assertEqual(spelled["body"]["value"], {"int": str(value)})
                self.assertEqual(call_from_json(json.dumps(spelled)).body.value, value)
                self.assertEqual(decode_call(encode_call(self._edit(value))).body.value, value)
        self.assertEqual(call_to_json(self._edit(2 ** 53 - 1))["body"]["value"], 2 ** 53 - 1)

    def test_a_datum_read_back_is_the_datum_written(self) -> None:
        datum = Datum(tuples=(("3-1-1", True), ("3-1-1", 1), ("3-1-2", "1")), title="1")
        call = Call("write", Target((1, 4, 5, 3), "one", "4-3-1"), None, datum)
        back = decode_call(encode_call(call))
        self.assertEqual([(ref, value, type(value)) for ref, value in back.body.tuples],
                         [("3-1-1", True, bool), ("3-1-1", 1, int), ("3-1-2", "1", str)])
        self.assertEqual(back.target.node, (1, 4, 5, 3))


if __name__ == "__main__":
    unittest.main()
