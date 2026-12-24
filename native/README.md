# native/ — the MSS core in Rust

MSS is the format a datum is written in. This workspace implements it once, in Rust, for
every client that reads or writes a datum: the Python package (through `micyte_native`), the
browser shell and micyte.com (through WebAssembly), and the Mobile app, which runs the same
WebAssembly in its web view.

The Python implementation in `micyte/core/mss/` stays the reference. The vectors in
`docs/standards/mss/vectors/` are the contract: every function this core gains passes the
same vectors the reference passes, read from the same files. micyte works without this core;
when `micyte_native` is importable the package uses it, and `MICYTE_MSS_NATIVE=0` forces the
reference.

## Layout

| Crate | What it is | Built as |
|---|---|---|
| `mss` | The format and nothing else: bit I/O, Elias-gamma, the v3 document codec, the v4 transport, the MYC1 container, packed bytes, the canonical hash input | a Rust library |
| `mss-python` | Python bindings with the reference's signatures | the `micyte-native` wheel, imported as `micyte_native` |
| `mss-wasm` | JavaScript bindings | a `.wasm` module and its small ES module |

Each crate has one job. The bindings hold no format logic, so a defect is fixed once.

## The `mss` crate

| Module | What it owns |
|---|---|
| `natural` | non-negative integers of any size (a magnitude has no upper bound), and signed ones |
| `bits` | bitstreams, held packed eight bits to a byte; Elias-gamma, fixed-width fields, reference widths |
| `magnitude` | a token as a kind and a magnitude; a title as one integer |
| `json` | the values a v4 row holds, and their canonical JSON, spelled exactly as Python's `json.dumps(sort_keys=True, separators=(",", ":"), ensure_ascii=False)` writes it (a float as `repr` writes it) |
| `v3` | the v3 document wire: encode, decode, reindex, the document hash |
| `v4` | the v4 transport: a document's rows, encoded and decoded exactly |
| `container` | the packed bytes a store keeps, and the MYC1 container |
| `hash` | `sha256:` over the policy, a colon and the bitstream |

Its one dependency is `sha2`. The format's identity is text: the hash is taken over a
bitstream written as the characters `0` and `1`, and the reference hands one back as a
string. The core holds a stream packed (`bits::Bits`) and spells it as text only where a
caller asks for text; the hash spells it a chunk at a time and never whole. Each codec has a
text entry point (`v4::encode_rows`) and a packed one (`v4::encode_rows_bits`).

**Two kinds of error.** A *refusal* is an input the format refuses; the reference refuses it
too, and the vectors list them. *Unsupported* is an input this core does not represent,
where the reference may still answer; a binding hands such an input to the reference, so
the two never give different answers. The core declines:

- an address segment, count or iteration past 2^64 − 1 (the reference's integers have no
  size; no store holds one that large);
- a bitstream holding a character other than `0` or `1`;
- a JSON integer longer than 4,300 digits (Python's own default conversion limit) and
  nesting deeper than 512;
- a lone UTF-16 surrogate in a JSON string (a Rust string cannot hold one; the reference
  cannot encode one either);
- an object with a repeated key (a Python dict cannot hold one);
- a refs-only object declaring more than 2^20 references that cost no bits each.

Every other input reads as the reference reads it, including what it tolerates: bits after
a v4 stream's last row are ignored, and a stop table pointing backwards or past the end
slices as Python slices.

## Tests

`cargo test -p mss` runs four suites:

- `tests/vectors.rs` reads `docs/standards/mss/vectors/` — the files the reference
  generates — and passes every vector, every refusal (decoding and encoding) and every
  canonical JSON spelling (338 values, 300 of them doubles drawn from fixed bit patterns).
- `tests/properties.rs`: encoding then decoding is the identity, over 2,000 seeded datum
  sets and 2,000 seeded row lists; a renumbered set hashes as its canonical form.
- `tests/robustness.rs`: no input makes a decoder panic. Every vector is cut at every
  length, has every bit flipped and gains bits; 20,000 seeded random streams and byte
  strings follow. A coverage-guided fuzzer (`cargo-fuzz`) needs a nightly toolchain; this
  suite stands in for it on the pinned stable one.
- unit tests beside the code.

## The Python binding

`mss-python` builds `micyte_native`, which offers the reference's functions over the same
values: `encode_rows`, `decode_rows`, `encode_document`, `decode_document`, `hash_of`,
`pack_bits` and `unpack_bits`, with `__version__` and `FORMAT_VERSION`. It raises
`micyte_native.Declined` for anything it will not answer: a refusal (`"refused: …"`) or an
input beyond the core (`"unsupported: …"`).

**A store's functions never spell the stream.** A store keeps a document's stream packed
(`pack_bits`: zero bits, a sentinel `1`, the stream). `encode_rows_packed(rows)` answers with
what it writes: the packed bytes, the length in bits and the hash. `decode_rows_packed(packed)`
reads the bytes back, and `packed_hash(packed)` hashes them. The hash is defined over the
characters `0` and `1`, so these spell the stream into the digest a chunk at a time and never
hash the bytes; nothing else in them is text. `transport.encode_rows` returns those fields
(`EncodedTransport.packed`, `bit_count`, `hash`) and spells `bitstream` only when it is read.
`native.py` uses a build only when it has every function the package calls; an older build of
the same version is ignored whole.

**`SOURCE` names a build.** It is the git tree of `native/` the build was made from, set by
whoever builds it (`MICYTE_NATIVE_SOURCE=$(git rev-parse HEAD:native) maturin build …`;
empty when unset). Every commit of a release shares the version, so the version cannot say
which commit's core a wheel is. A host that builds the core beside a checkout compares
`SOURCE` to that checkout's tree instead. The hosted service works this way:

- its health gate builds the gated tree's wheel and runs the whole suite with it first on
  the path, and the differential test fails unless it finds that build
  (`MICYTE_NATIVE_EXPECTED_SOURCE`);
- its deploy installs the wheel the gate tested, or builds the deployed commit's;
- on any failure it removes the core, so the reference answers.

`micyte/core/mss/native.py` decides whether the package uses it. The core is used when it
imports, its `FORMAT_VERSION` is 4 and its `__version__` is the package's own (a wheel left
from another release is ignored); `MICYTE_MSS_NATIVE=0` forces the reference. `transport`
and `document_codec` call the core first and hand whatever it declines to the reference, so
every answer and every error the package gives is the reference's. `native.status()` says
which is in use and how many calls were handed back.

Two checks hold the binding to the reference:

- `micyte/tests/unit/test_the_native_codec_agrees_with_the_reference.py` compares the two
  on every vector, on 3,000 seeded row lists and 1,000 datum sets, and on cut, flipped and
  random streams, type for type (`1`, `True` and `1.0` differ). It skips where the wheel is
  not installed; `MICYTE_NATIVE_REQUIRED=1`, which CI sets after building the wheel, makes
  that a failure.
- A sweep over a whole store: every document encoded and decoded both ways, compared on
  the streams, the rows, the hash and the packed bytes, and timed. The hosted service runs
  it over a copy of its store before it uses a new core.

Measured on 2026-11-26 over a copy of a hosted store (3,968 documents, 177,175 rows, 692
million bits), every document identical:

| | reference | core | core against JSON |
|---|---|---|---|
| encode | 4.39 s | 1.33 s (3.3x faster) | 1.95x `json.dumps` |
| decode | 2.97 s | 0.78 s (3.8x faster) | 1.29x `json.loads` |

The 2026-11-25 baseline put the reference at 7.5x `json.dumps` to encode and 4.8x
`json.loads` to decode.

The store's own path, measured on 2026-11-26 over a later copy (4,154 documents), before and
after the packed functions. Every one of the 4,151 stored streams was reproduced exactly:
bytes, length and hash.

| | through text | packed |
|---|---|---|
| a write: the stream, its bytes and its hash | 2.60 s | 1.55 s (1.7x faster) |
| a read: the bytes back to rows | 1.43 s | 0.78 s (1.8x faster) |

## Versions

- `mss`: its major.minor is the MSS format line it implements (format 4 is `4.x`).
- `micyte-native` carries `micyte`'s own version and is released with it.
- The toolchain is pinned in `rust-toolchain.toml` to an exact release, and `Cargo.lock` is
  committed, so a build is the build that was tested. Raise either one on purpose, in its
  own change.

`micyte/tests/unit/test_the_native_core_is_laid_out_once.py` holds these numbers together.

## Building

You need [rustup](https://rustup.rs). It reads `rust-toolchain.toml` and installs the pinned
release with rustfmt, clippy and the WebAssembly target. A native build also needs a C
linker (`cc`); on a machine without one, the `ziglang` Python package provides it
(`maturin build --zig`).

    cd native
    rustup toolchain install          # the pinned release
    cargo test --workspace            # the format's tests
    cargo build -p mss-wasm --target wasm32-unknown-unknown --release

The Python wheel is built with [maturin](https://www.maturin.rs) from `mss-python/`:

    cd native/mss-python
    maturin build --release           # add --zig where there is no C toolchain

The wheel targets the stable Python ABI from 3.13 (`abi3`), so one wheel serves every later
Python.

## Checks

Continuous integration runs, in `native/`:

    cargo fmt --all --check
    cargo clippy --workspace --all-targets --locked -- -D warnings
    cargo test --workspace --locked
    cargo build -p mss-wasm --target wasm32-unknown-unknown --release --locked

Unsafe code is forbidden in every crate (`[workspace.lints]`). The binding's Rust test target
is off: an extension module never links libpython, so it is tested from Python, against the
reference.

## Phases

The core is filled in phases, each released before the next:

1. The toolchain and this skeleton. **Done.**
2. Vectors for every function the core will own. **Done.**
3. `mss`: the decoders, then the encoders, with property and robustness tests. **Done.**
4. The Python binding, with a differential check over a whole store. **Done.**
5. The hosted service uses it. **Done.**
6. WebAssembly in the browser and on micyte.com. **Held.** Measured on 2026-11-26, a module
   that decodes the container, v3 and v4 and takes the hash is 82 KB gzipped, against the
   6 KB of `mss.js` it would replace; the pages that load it need `'wasm-unsafe-eval'`;
   and the shell has nothing to decode, because its payloads arrive as JSON. It pays once a
   browser decodes enough MSS for speed to matter. `mss-wasm` stays in the workspace and CI
   still builds it.
7. Mobile loads the same module. Waits on 6.

Nothing is published to PyPI or crates.io. Wheels and the WebAssembly bundle are attached to
the MiCyte release on GitHub.
