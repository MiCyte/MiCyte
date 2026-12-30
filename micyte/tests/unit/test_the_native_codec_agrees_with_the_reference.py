"""The Rust core returns exactly what the Python reference returns, or hands the call to it.

``micyte_native`` (``native/``) is an accelerator: the package uses it when it is installed
and asks the reference for whatever it declines (``micyte/core/mss/native.py``). That is only
safe if every answer the core gives is the reference's answer, type for type, so this file
compares the two directly: on every vector, on seeded rows and datum sets the vectors do not
spell out, and on cut, flipped and random streams.

Where the wheel is not installed the comparison cannot run, and the tests say so by skipping.
``MICYTE_NATIVE_REQUIRED=1`` (set by the CI job that builds the wheel) turns that skip into a
failure, so a build that lost the core cannot pass for one that compared it.

A core left behind by another release is in the same place as no core: the package ignores
it whole, so there is nothing of this release to compare and the tests skip, saying which
release they found. That is every machine between a version moving and that version's core
being installed. ``TheSwitch`` holds that such a core is ignored.
"""

from __future__ import annotations

import json
import os
import random
import subprocess
import sys
import unittest
from pathlib import Path

import micyte
from micyte.core.mss import document_codec as doc
from micyte.core.mss import native
from micyte.core.mss import transport as tr
from micyte.core.mss.transport import canonical_json

try:
    import micyte_native
except ImportError:
    micyte_native = None

REPO_ROOT = Path(__file__).resolve().parents[3]
VECTORS = REPO_ROOT / "docs" / "standards" / "mss" / "vectors"
REQUIRED = os.environ.get("MICYTE_NATIVE_REQUIRED") == "1"


def _load(name: str) -> dict:
    return json.loads((VECTORS / name).read_text(encoding="utf-8"))


def _typed(value: object) -> object:
    """A value with every scalar's type written beside it: Python calls ``1 == True ==
    1.0``, and a codec that returned one for another would pass a plain ``==``."""
    if isinstance(value, list):
        return ["list", [_typed(v) for v in value]]
    if isinstance(value, tuple):
        return ["tuple", [_typed(v) for v in value]]
    if isinstance(value, dict):
        return ["dict", [[k, _typed(v)] for k, v in value.items()]]
    if isinstance(value, float) and value != value:
        return ["float", "nan"]
    return [type(value).__name__, value]


def _outcome(call, *args) -> tuple[str, object]:
    try:
        return "ok", call(*args)
    except Exception as exc:  # the reference's own refusal, whatever its type
        return "raised", type(exc).__name__


#: The functions the package needs that the importable core lacks: an older build of this
#: version, which `native.py` ignores whole (empty when there is no core at all).
LACKS = [n for n in native.REQUIRED if micyte_native and not callable(getattr(micyte_native, n, None))]



def _of_another_release() -> str:
    """Why the importable core is not this release's, as a sentence; ``""`` when it is,
    and when there is none. Read from what the core says of itself, not from what the
    switch decided, so a switch that ignored this release's own core is still caught."""
    if micyte_native is None:
        return ""
    line = getattr(micyte_native, "FORMAT_VERSION", None)
    if line != native.FORMAT_LINE:
        return f"the installed core implements format {line}, not {native.FORMAT_LINE}"
    version = getattr(micyte_native, "__version__", None)
    if version != micyte.__version__:
        return f"the installed core is {version} and this package is {micyte.__version__}"
    return ""


#: Empty unless the importable core was left behind by another release.
OF_ANOTHER_RELEASE = _of_another_release()

#: The environment a child process inspects the switch in: the core as installed, whatever
#: this run's own MICYTE_MSS_NATIVE says.
AS_INSTALLED = {k: v for k, v in os.environ.items() if k != "MICYTE_MSS_NATIVE"}


class _NeedsTheCore(unittest.TestCase):
    def setUp(self) -> None:
        if micyte_native is None:
            if REQUIRED:
                self.fail("MICYTE_NATIVE_REQUIRED=1 but micyte_native is not importable")
            self.skipTest("micyte_native is not installed: nothing to compare")
        if LACKS:
            if REQUIRED:
                self.fail(f"MICYTE_NATIVE_REQUIRED=1 but the core is an older build, without {LACKS}")
            self.skipTest(f"the installed core is an older build, without {LACKS}")
        if OF_ANOTHER_RELEASE:
            if REQUIRED:
                self.fail(f"MICYTE_NATIVE_REQUIRED=1 but {OF_ANOTHER_RELEASE}")
            self.skipTest(f"{OF_ANOTHER_RELEASE}: the package ignores it, so nothing of "
                          "this release is here to compare")


def _rows(rng: random.Random) -> list[tuple[str, object]]:
    """Rows of every shape, token and title slot, references local and foreign, the
    spellings the reference tolerates (" 1-0-1", "01-0-2") and values the core declines."""
    scalars = [None, True, False, 0, -1, 7, 2 ** 70, -(2 ** 65), 0.1, -0.0, 1e15, 1e16, 1e-4, 1e-5, "", "x",
               "0101", "Café 🌱", "rf.5-1-2", "a\nb", "\x01"]
    out: list[tuple[str, object]] = []
    seen: set[tuple[int, int, int]] = set()
    for _ in range(rng.randrange(10)):
        coords = (rng.randrange(4), rng.randrange(3), 1 + rng.randrange(5))
        if coords in seen:
            continue
        seen.add(coords)
        address = "{}-{}-{}".format(*coords)
        if rng.random() < 0.05:
            address = " " + address
        lower = [a for a, _ in out]

        def value(depth: int = 0) -> object:
            pick = rng.random()
            if depth > 2 or pick < 0.6:
                return rng.choice(scalars)
            if pick < 0.75:
                return [value(depth + 1) for _ in range(rng.randrange(3))]
            if pick < 0.85:
                return tuple(value(depth + 1) for _ in range(rng.randrange(3)))
            return {rng.choice(["a", "b", "é", "😀", ""]): value(depth + 1) for _ in range(rng.randrange(3))}

        head: list[object] = [address] if rng.random() < 0.8 else []
        for _ in range(rng.randrange(5)):
            if lower and rng.random() < 0.3:
                target = rng.choice(lower).strip()
                head.append(("rf." if rng.random() < 0.5 else "") + target)
            else:
                head.append(value(1))
        title = rng.choice([None, [], ["t"], "bare", {"k": 1}, ("x",)])
        raw: object = [head] if title is None else [head, title]
        if rng.random() < 0.1:
            raw = value()
        out.append((address, raw))
    return out


class TheCoreEncodesAndDecodesAsTheReferenceDoes(_NeedsTheCore):
    def test_every_vector(self) -> None:
        for vector in _load("v4-transport.json")["vectors"]:
            rows = [(a, r) for a, r in vector["rows"]]
            with self.subTest(v4=vector["name"]):
                self.assertEqual(micyte_native.encode_rows(rows), vector["bitstream"])
                self.assertEqual(_typed(micyte_native.decode_rows(vector["bitstream"])),
                                 _typed(tr._decode_rows_reference(vector["bitstream"])))
                self.assertEqual(micyte_native.pack_bits(vector["bitstream"]).hex(), vector["packed_hex"])
                self.assertEqual(micyte_native.hash_of(tr.MSS_TRANSPORT_POLICY, vector["bitstream"]),
                                 vector["hash"])
        for vector in _load("v3-document.json")["vectors"]:
            with self.subTest(v3=vector["name"]):
                reference = doc._decode_document_reference(vector["bitstream"])
                self.assertEqual(doc.decode_document(vector["bitstream"]) if native.NATIVE else
                                 reference, reference)
                self.assertEqual(doc.encode_document(reference).bitstream, vector["bitstream"])

    def test_every_canonical_json_spelling_travels_as_a_token(self) -> None:
        # A float, an escape or a key order the core spelled differently would change the
        # string table, and so the stream and the hash.
        for case in _load("primitives.json")["canonical_json"]:
            rows = [("1-1-1", [["1-1-1", json.loads(case["text"])], {"k": json.loads(case["text"])}])]
            with self.subTest(text=case["text"]):
                bits = tr._encode_pairs_reference(rows).bitstream
                self.assertEqual(micyte_native.encode_rows(rows), bits)
                self.assertEqual(_typed(micyte_native.decode_rows(bits)), _typed(tr._decode_rows_reference(bits)))

    def test_seeded_rows_give_the_same_stream_and_the_same_rows_back(self) -> None:
        rng = random.Random(20261126)
        declined = 0
        for case in range(3000):
            rows = _rows(rng)
            expected = _outcome(lambda r: tr._encode_pairs_reference(r).bitstream, rows)
            try:
                got = ("ok", micyte_native.encode_rows(rows))
            except micyte_native.Declined as exc:
                declined += 1
                if str(exc).startswith("refused"):
                    with self.subTest(case=case):
                        self.assertEqual(expected[0], "raised", f"the core refused what the reference encodes: {exc}")
                continue
            with self.subTest(case=case):
                self.assertEqual(got, expected, rows)
                bits = got[1]
                self.assertEqual(_typed(micyte_native.decode_rows(bits)), _typed(tr._decode_rows_reference(bits)))
        self.assertLess(declined, 300, "the core declined more than a tenth of ordinary rows")

    def test_a_datum_set_gives_the_same_stream_and_datums(self) -> None:
        rng = random.Random(3)
        for case in range(1000):
            datums: list[doc.MssDatum] = []
            for layer in range(1 + rng.randrange(3)):
                lower = [d.address for d in datums]
                for it in range(1, 2 + rng.randrange(3)):
                    title = rng.choice([None, "", "gold", "日本"])
                    if lower and rng.random() < 0.6:
                        tuples = tuple(doc.MssTuple(rng.choice(lower), rng.randrange(3), rng.randrange(2 ** 70))
                                       for _ in range(1 + rng.randrange(3)))
                        datums.append(doc.MssDatum(layer, 1, it, tuples=tuples, title=title))
                    else:
                        refs = tuple(rng.choice(lower) for _ in range(rng.randrange(3))) if lower else ()
                        datums.append(doc.MssDatum(layer, 0, it, refs=refs, title=title))
            with self.subTest(case=case):
                reference = doc._encode_document_reference(datums).bitstream
                self.assertEqual(micyte_native.encode_document(
                    [(d.layer, d.value_group, d.iteration, list(d.refs),
                      [(t.ref, t.kind, t.magnitude) for t in d.tuples], d.title) for d in datums]), reference)
                self.assertEqual(doc.decode_document(reference), doc._decode_document_reference(reference))


def _stored(bits: str) -> tuple[bytes, int, str]:
    """What a store keeps of a stream, by the reference: its packed bytes, its length and its hash."""
    return tr.pack_bits(bits), len(bits), tr.transport_hash(bits)


def _read_packed(packed: bytes) -> object:
    return tr._decode_rows_reference(tr.unpack_bits(packed))


class TheCoreKeepsAStreamPackedAsTheReferenceDoes(_NeedsTheCore):
    """The packed functions a store calls: never spelled as text, and still the reference's
    bytes, length, hash and rows."""

    def test_every_vector(self) -> None:
        for vector in _load("v4-transport.json")["vectors"]:
            rows = [(a, r) for a, r in vector["rows"]]
            stored = bytes.fromhex(vector["packed_hex"])
            with self.subTest(v4=vector["name"]):
                self.assertEqual(micyte_native.encode_rows_packed(rows),
                                 (stored, len(vector["bitstream"]), vector["hash"]))
                self.assertEqual(_typed(micyte_native.decode_rows_packed(stored)), _typed(_read_packed(stored)))
                self.assertEqual(micyte_native.packed_hash(stored), vector["hash"])

    def test_seeded_rows_give_the_same_bytes_length_hash_and_rows(self) -> None:
        rng = random.Random(20261127)
        declined = 0
        for case in range(3000):
            rows = _rows(rng)
            expected = _outcome(lambda r: _stored(tr._encode_pairs_reference(r).bitstream), rows)
            try:
                got = ("ok", micyte_native.encode_rows_packed(rows))
            except micyte_native.Declined as exc:
                declined += 1
                if str(exc).startswith("refused"):
                    with self.subTest(case=case):
                        self.assertEqual(expected[0], "raised", f"the core refused what the reference encodes: {exc}")
                continue
            with self.subTest(case=case):
                self.assertEqual(got, expected, rows)
                self.assertEqual(_typed(micyte_native.decode_rows_packed(got[1][0])),
                                 _typed(_read_packed(got[1][0])))
        self.assertLess(declined, 300, "the core declined more than a tenth of ordinary rows")

    def test_a_stream_past_several_hash_chunks_ending_inside_a_byte(self) -> None:
        # The core hashes 65,536 characters at a time; a stored document reaches 52.7M bits.
        # Measured, not searched for: this stream is 3 chunks and some, and ends mid-byte.
        rows = [("1-1-1", "x" * 30_000), ("1-1-2", list(range(500)))]
        bits = tr._encode_pairs_reference(rows).bitstream
        self.assertGreater(len(bits), 3 * 65_536)
        self.assertTrue(len(bits) % 8, "pick another length: this one ends on a byte")
        self.assertEqual(micyte_native.encode_rows_packed(rows), _stored(bits))
        self.assertEqual(micyte_native.packed_hash(tr.pack_bits(bits)), tr.transport_hash(bits))

    def test_cut_flipped_padded_and_random_bytes(self) -> None:
        stored = [bytes.fromhex(v["packed_hex"]) for v in _load("v4-transport.json")["vectors"]]
        rng = random.Random(11)
        candidates = [b[:cut] for b in stored for cut in range(len(b))]
        candidates += [bytes(x ^ (1 << bit) if i == j else x for i, x in enumerate(b))
                       for b in stored for j in range(min(len(b), 40)) for bit in range(8)]
        candidates += [b"\x00" + b for b in stored] + [b"\x00\x00", b"\x00"]
        candidates += [bytes(rng.randrange(256) for _ in range(rng.randrange(40))) for _ in range(2000)]
        for i, packed in enumerate(candidates):
            reference = _outcome(_read_packed, packed)
            try:
                got = micyte_native.decode_rows_packed(packed)
            except micyte_native.Declined as exc:
                if str(exc).startswith("refused"):
                    with self.subTest(i=i, packed=packed.hex()):
                        self.assertEqual(reference[0], "raised", f"the core refused what the reference reads: {exc}")
                continue
            with self.subTest(i=i, packed=packed.hex()):
                self.assertEqual(reference[0], "ok", "the core read what the reference refuses")
                self.assertEqual(_typed(got), _typed(reference[1]))
                self.assertEqual(micyte_native.packed_hash(packed), tr.transport_hash(tr.unpack_bits(packed)))


class TheCoreRefusesOnlyWhatTheReferenceRefuses(_NeedsTheCore):
    def test_cut_flipped_and_random_streams(self) -> None:
        streams = [v["bitstream"] for v in _load("v4-transport.json")["vectors"]]
        rng = random.Random(9)
        candidates = [s[:cut] for s in streams for cut in range(len(s))]
        candidates += ["".join("1" if (b == "0") == (i == j) else "0" for i, b in enumerate(s))
                       for s in streams for j in range(min(len(s), 200))]
        candidates += ["".join(rng.choice("0001") for _ in range(rng.randrange(200))) for _ in range(3000)]
        for i, bits in enumerate(candidates):
            reference = _outcome(tr._decode_rows_reference, bits)
            try:
                got = micyte_native.decode_rows(bits)
            except micyte_native.Declined as exc:
                if str(exc).startswith("refused"):
                    with self.subTest(i=i, bits=bits):
                        self.assertEqual(reference[0], "raised", f"the core refused what the reference reads: {exc}")
                continue
            with self.subTest(i=i, bits=bits):
                self.assertEqual(reference[0], "ok", "the core read what the reference refuses")
                self.assertEqual(_typed(got), _typed(reference[1]))

    def test_what_the_core_declines_the_reference_answers(self) -> None:
        huge = "1-0-" + "9" * 30
        rows = [(huge, [[huge, "x"]])]
        with self.assertRaises(micyte_native.Declined):
            micyte_native.encode_rows(rows)
        self.assertEqual(tr.encode_rows(rows).bitstream, tr._encode_pairs_reference(rows).bitstream)
        odd = [("1-1-1", [["1-1-1", {1, 2}]])]  # a set: canonical JSON has no spelling for it
        self.assertEqual(_outcome(tr.encode_rows, odd), _outcome(tr._encode_pairs_reference, odd))
        self.assertEqual(_outcome(tr.decode_rows, "0102"), _outcome(tr._decode_rows_reference, "0102"))


class TheSwitch(unittest.TestCase):
    def _status(self, **env: str) -> dict:
        code = "import json; from micyte.core.mss import native; print(json.dumps(native.status()))"
        run = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True,
                             env={**AS_INSTALLED, **env})
        return json.loads(run.stdout)

    def test_zero_keeps_the_reference_and_says_so(self) -> None:
        status = self._status(MICYTE_MSS_NATIVE="0")
        self.assertEqual((status["active"], status["reason"]), (False, "off: MICYTE_MSS_NATIVE=0"))

    def test_a_wheel_from_another_release_is_ignored(self) -> None:
        if micyte_native is None:
            self.skipTest("micyte_native is not installed")
        code = ("import micyte_native, json; micyte_native.__version__ = '0.0.1'; "
                "from micyte.core.mss import native; print(json.dumps(native.status()))")
        run = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True,
                             env=AS_INSTALLED)
        status = json.loads(run.stdout)
        self.assertFalse(status["active"])
        self.assertIn("0.0.1", status["reason"])

    def test_a_build_without_the_packed_functions_is_ignored_whole(self) -> None:
        # Same version, an earlier source: half a core would count every packed call as a
        # decline; the rule is the whole core or none of it.
        if micyte_native is None:
            self.skipTest("micyte_native is not installed")
        if OF_ANOTHER_RELEASE:
            # The version is asked before the functions are, so a core of another release
            # never reaches this rule.
            self.skipTest(f"{OF_ANOTHER_RELEASE}: it is ignored for that, before its "
                          "functions are counted")
        code = ("import micyte_native, json; micyte_native.__dict__.pop('encode_rows_packed', None); "
                "from micyte.core.mss import native; print(json.dumps(native.status()))")
        run = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True,
                             env=AS_INSTALLED)
        status = json.loads(run.stdout)
        self.assertFalse(status["active"])
        self.assertIn("encode_rows_packed", status["reason"])

    def test_the_core_compared_is_the_build_the_caller_expects(self) -> None:
        # Two commits of one release share a version, so an installed wheel from an earlier
        # commit would pass every check above. A caller that built this tree's core says
        # which source it expects (the health gate does), and finding another fails.
        expected = os.environ.get("MICYTE_NATIVE_EXPECTED_SOURCE")
        if not expected:
            self.skipTest("no MICYTE_NATIVE_EXPECTED_SOURCE: nothing to hold the build to")
        self.assertIsNotNone(micyte_native, "a source is expected but no core is importable")
        self.assertEqual(micyte_native.SOURCE, expected)
        self.assertEqual(native.status()["source"] if native.NATIVE else expected, expected)

    def test_on_by_default_when_installed(self) -> None:
        if micyte_native is None or LACKS:
            self.skipTest("no current micyte_native is installed")
        if OF_ANOTHER_RELEASE:
            self.skipTest(f"no current micyte_native is installed: {OF_ANOTHER_RELEASE}")
        self.assertEqual(self._status(MICYTE_MSS_NATIVE="")["reason"], "on")

    def test_a_core_left_by_another_release_is_ignored_as_it_stands(self) -> None:
        # ``test_a_wheel_from_another_release_is_ignored`` holds the rule by changing a
        # core's version in a child. This holds it for a core that really is another
        # release's, where one is installed.
        if not OF_ANOTHER_RELEASE:
            self.skipTest("no core of another release is installed")
        status = self._status(MICYTE_MSS_NATIVE="")
        self.assertFalse(status["active"])
        self.assertTrue(status["reason"].startswith("ignored: "), status["reason"])


if __name__ == "__main__":
    unittest.main()
