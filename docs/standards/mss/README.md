# MSS — the specification

MSS (Mycelium Schema Standardisation) is how a MiCyte datum document becomes one bit
sequence. This directory is its specification: what a conforming encoder writes and a
conforming decoder reads, with test vectors any implementation can be checked against.

**Version.** Two formats are specified and both are stable: `mos.mss_binary_v3` (the document
wire) and `mos.mss_binary_v4` (the transport). A format is never changed in place: a change
to what an encoder writes is a new format with a new suffix, so a hash made under one keeps
its meaning. This text was first published with MiCyte 0.7.0.

| File | What it specifies |
|---|---|
| [`v3-document-wire.md`](v3-document-wire.md) | `mos.mss_binary_v3`: a canonical datum set as one bitstream. The document's identity, and what a browser decodes. |
| [`v4-transport.md`](v4-transport.md) | `mos.mss_binary_v4`: a document's stored rows as one bitstream that decodes back to the rows exactly. |
| [`vectors/v3-document.json`](vectors/v3-document.json) | v3 vectors: datum sets, their bitstreams, MYC1 containers, hashes, decoded tokens, inputs a decoder must refuse, and datum sets an encoder must refuse. |
| [`vectors/v4-transport.json`](vectors/v4-transport.json) | v4 vectors: rows, their bitstreams, the packed bytes the store keeps, and hashes; streams a decoder must refuse, rows an encoder must refuse, and what a decoder reads although no encoder writes it. |
| [`vectors/primitives.json`](vectors/primitives.json) | The pieces both formats are built from, a section each: Elias-gamma, fixed-width fields, token magnitudes and title codes, token-table entries, the packed form, the hash input, and canonical JSON (338 spellings, every float layout); with what each must refuse. An implementation can be checked a function at a time. |
| [`reference/mss.js`](reference/mss.js) | The JavaScript reference decoder for v3 (and the `.mss` envelope). |
| [`kind.md`](kind.md) | **Draft 0.** What a datum is, read from what it refers down to: the walk, the signature of a kind, and the form. It changes no format and no stored bit. |
| [`vectors/kinds.json`](vectors/kinds.json) | Vectors for the draft: sets of rows and what each datum in them reads as. |

The local network standard, MPI ([`../mpi/README.md`](../mpi/README.md)), builds its frames
from these same pieces: the gamma code, the fixed field, the reference width, the integer and
boolean magnitudes, and the packed form.

## The implementations, and what holds them together

The **Python reference** is `micyte.core.mss`: `document_codec` (v3) and `transport` (v4).
The vectors are GENERATED from it (`python -m micyte.core.mss.vectors --write`), and
`--check` — run by the health gate and by
`micyte/tests/unit/test_the_mss_vectors_are_the_reference.py` — fails when a committed vector
differs from what the build makes. Where this text and the Python disagree, the vectors say
which one the code does, and the disagreement is a defect to fix in one or the other.

The **JavaScript reference** is [`reference/mss.js`](reference/mss.js), run under node over
every v3 vector and every refusal by
`micyte/tests/unit/test_the_js_decoder_reads_every_vector.py`. micyte.com serves it as
`js/mss.js`, vendored byte for byte under one header line, and the site's drift gate fails
the moment the served copy differs.

A new implementation conforms when it decodes every vector's `bitstream` (for v3 also its
`container_hex`, for v4 also its `packed_hex`) to exactly the vector's `datums` or `rows`,
and refuses every entry under `refused`.

## Conventions in this text

- **MUST**, **MUST NOT** and **MAY** are requirements on an implementation.
- `g(v)` is the Elias-gamma code of `v + 1` (defined in v3 §2), so `g(0)` is `1`.
- A *fixed field of width w* is `w` bits, big-endian, unsigned. Width 0 means the field is
  absent and its only possible value, 0, is implied.
- Bit strings are written most significant bit first.
