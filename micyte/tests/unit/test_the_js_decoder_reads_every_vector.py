"""The JavaScript MSS decoder reads every vector exactly as the Python reference does.

``docs/standards/mss/reference/mss.js`` is the second implementation of the v3 document wire,
and micyte.com serves a copy of it to browsers. Here node runs it over every vector in
``docs/standards/mss/vectors/v3-document.json`` — the bitstream and the MYC1 container — and
it must return the vector's datums, tokens and titles, and refuse every refusal.

It is the test that found the first disagreement: until 2026-11-25 the JavaScript refused an
empty document ("stop table yields 1 objects but metadata expects 0"), a fault the Python
reference had and fixed on 2026-09-23.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
STANDARD = REPO_ROOT / "docs" / "standards" / "mss"
DECODER = STANDARD / "reference" / "mss.js"
VECTORS = STANDARD / "vectors" / "v3-document.json"

#: Runs in node: decode every vector both ways and every refusal, print one JSON verdict.
PROGRAM = r"""
const fs = require("fs");
const MSS = require(process.argv[1]);
const data = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
function typed(token) {
  if (typeof token === "boolean") return { bool: token };
  if (typeof token === "bigint") return { int: token.toString() };
  return { text: token };
}
function shape(d) {
  const o = { address: d.address };
  if (d.tuples.length) {
    o.tuples = d.tuples.map(t => [t[0], t[1], String(t[2])]);
    o.tokens = MSS.datumTokens(d).map(p => [p[0], typed(p[1])]);
  } else o.refs = d.refs;
  o.title = d.title;
  return o;
}
function attempt(fn) {
  try { return { ok: fn().map(shape) }; } catch (e) { return { error: String(e.message || e) }; }
}
const out = { vectors: {}, refused: {} };
for (const v of data.vectors) {
  out.vectors[v.name] = {
    bitstream: attempt(() => MSS.decodeBitstream(v.bitstream)),
    container: attempt(() => MSS.decode(Buffer.from(v.container_hex, "hex"))),
  };
}
for (const r of data.refused) out.refused[r.name] = attempt(() => MSS.decodeBitstream(r.bitstream));
process.stdout.write(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which("node"), "node is not on this host")
class TheJavaScriptDecoderReadsEveryVector(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        result = subprocess.run(["node", "-e", PROGRAM, str(DECODER), str(VECTORS)],
                                capture_output=True, text=True, timeout=60, check=True)
        cls.got = json.loads(result.stdout)
        cls.data = json.loads(VECTORS.read_text(encoding="utf-8"))

    def test_every_vector_decodes_to_its_datums_from_the_bitstream_and_the_container(self) -> None:
        for vector in self.data["vectors"]:
            for form in ("bitstream", "container"):
                with self.subTest(vector=vector["name"], form=form):
                    self.assertEqual(self.got["vectors"][vector["name"]][form],
                                     {"ok": vector["datums"]})

    def test_every_refusal_is_refused(self) -> None:
        for case in self.data["refused"]:
            with self.subTest(case=case["name"]):
                self.assertIn("error", self.got["refused"][case["name"]])


if __name__ == "__main__":
    unittest.main()
