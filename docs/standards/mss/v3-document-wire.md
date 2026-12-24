# MSS v3 — the document wire (`mos.mss_binary_v3`)

A canonical datum set as one self-delimiting bit sequence. Addresses are not written: a
decoder derives every address from counts. It is the document's identity (its hash) and
what a browser decodes. The Python reference is `micyte.core.mss.document_codec`; the
vectors are [`vectors/v3-document.json`](vectors/v3-document.json).

## 1. The datum set

A **datum** has an address `L-G-K` (layer, value group, iteration; non-negative integers)
and exactly one of:

- **refs-only**: an ordered list of references to other datums (possibly empty), or
- **tuple-bearing**: an ordered, non-empty list of `(reference, kind, magnitude)` tuples.

and an optional **title** (text). A datum with no tuples is refs-only.

A set is **canonical** when:

1. every address is unique (I1);
2. its layers are exactly `0 .. N-1` (I2);
3. within each `(layer, value group)` the iterations are exactly `1 .. K`;
4. every reference names a datum in the set (I4), in a strictly lower layer (I5).

Value-group numbers are NOT renumbered: a value group is an address segment with meaning of
its own, and it is written explicitly (§3). A tuple-bearing datum's tuple count is written
explicitly too, and need not equal its value group.

An encoder MUST encode only a canonical set. A set that is not canonical is made canonical
by **reindexing**: sort by `(layer, value group, iteration)`; renumber the layers to
`0 .. N-1` in that order; renumber the iterations to `1 .. K` within each
`(layer, value group)`; rewrite every reference through the same map.

The **canonical order** is ascending `(layer, value group, iteration)`. Every list in the
stream that has one element per datum follows it.

## 2. Integers

- **Gamma.** `g(v)` for `v ≥ 0` is `k-1` zeros followed by the `k`-bit binary form of
  `v + 1`, where `k` is the bit length of `v + 1`. So `g(0) = 1`, `g(1) = 010`,
  `g(2) = 011`, `g(3) = 00100`. A decoder reads zeros up to the first `1`, then that many
  further bits. `g` has no upper bound: a magnitude may exceed 2^53, and a decoder MUST NOT
  round it.
- **Fixed.** A fixed field of width `w` is `w` bits, big-endian. Width 0 writes nothing.
- `bits(m)` is the width needed for values `0 .. m`: 1 when `m ≤ 0`, else the bit length
  of `m`.
- `refwidth(n)`, the width of a reference into a set of `n` candidates: 0 when `n ≤ 1`,
  else `bits(n - 1)`.

## 3. The stream

In order, with nothing between the parts:

| Part | Content |
|---|---|
| layer count | `g(N)` |
| groups per layer | for each layer `0 .. N-1`: `g(number of value groups in it)` |
| value-group numbers | for each group, layer-major and ascending: `g(value group)` |
| iteration counts | for each group, same order: `g(K)`, the datums in it |
| COBM | for each layer `1 .. N-1`: one bit per datum in all lower layers, in canonical order; `1` when some datum of this layer references it |
| stop table | `g(w)`, `g(c)`, then `c` fixed fields of width `w` |
| value stream | every datum's object, in canonical order, concatenated |

Layer 0 has no COBM: nothing lies below it.

**Active set.** A layer's active set is the datums its COBM marks, in canonical order. A
reference from a datum in layer `L` is written as its index in layer `L`'s active set, in a
fixed field of width `refwidth(size of the active set)`.

**Stop table.** With `n` datums there are `c = n - 1` stops (0 when `n ≤ 1`). Stop `i` is
the bit offset, within the value stream, at which object `i` ends (exclusive), for every
object but the last. `w = bits(the last stop)`, or `bits(0) = 1` when there are none.
Object `i` is the value stream from stop `i-1` (or 0) to stop `i` (or its end).

## 4. An object

| Field | Content |
|---|---|
| shape | 1 bit: `1` refs-only, `0` tuple-bearing |
| arity | `g(number of references or tuples)` |
| body | refs-only: `arity` references. Tuple-bearing: `arity` × (reference, `g(kind)`, `g(magnitude)`) |
| title | `g(title code)` |

**Magnitude kinds.** A token is written as a kind and a non-negative magnitude:

| Kind | Token | Magnitude |
|---|---|---|
| 0 | integer `i` | zigzag: `2i` when `i ≥ 0`, else `-2i - 1` |
| 1 | text `s` | the big-endian integer of the bytes `0x01` followed by `s` in UTF-8 |
| 2 | boolean | 1 for true, 0 for false |

The leading `0x01` byte keeps leading zero bytes and makes `""` (magnitude 1) distinct from
absent. Kinds are wire constants: a new kind may be appended, a number never reused.

**Title code.** 0 when the datum has no title; otherwise the kind-1 magnitude of the title.

## 5. Decoding

A decoder reads §3 in order. It derives each datum's address from the counts: for each
layer, for each of its groups in order, iterations `1 .. K`. It reads the COBMs to build each
layer's active set, slices the value stream by the stop table, and reads each object with
its layer's reference width.

A decoder MUST refuse, rather than return a partial or guessed result:

- a gamma code or fixed field cut off by the end of the stream;
- a COBM shorter than its layer requires;
- a stop table yielding a number of objects other than the datum count;
- an empty object;
- a set of zero datums whose value stream is not empty.

A set of zero datums is valid: `g(0)`, the stop table `g(1) g(0)`, and an empty value
stream, five bits in all: `10101` (the vector `empty`).

Bits left in an object after its title are not written by a conforming encoder; the
reference decoders do not inspect them.

## 6. Identity

The hash of a set is `sha256:` followed by the lowercase hex SHA-256 of the UTF-8 text
`mos.mss_binary_v3:` + the bitstream written as the characters `0` and `1`. The hash of a
document is the hash of its reindexed downward closure: its datums and everything they
reference, transitively, down to the rudimentary datums, so the rudi scaffold is always
carried.

## 7. The MYC1 container

A bitstream on disk or on the wire:

| Bytes | Content |
|---|---|
| 0–3 | `MYC1` |
| 4–7 | the bit length `N`, unsigned 32-bit big-endian |
| 8– | the bitstream packed most significant bit first, the last byte padded with zeros |

A decoder MUST refuse a container shorter than its declared bit length, and MUST ignore the
padding bits.
