# MSS v4 — the document transport (`mos.mss_binary_v4`)

A document's stored rows as one bit sequence that decodes back to the rows EXACTLY. v3
(the identity) keeps only a document's own downward closure; a store of record needs every
row as it was written, including references outside the document, text tokens, typed values
and the shape of each title slot. v4 keeps v3's machinery (derived addresses, COBM active
sets, the stop table, gamma integers) and adds a table of distinct strings and typed tokens.
The Python reference is `micyte.core.mss.transport`; the vectors are
[`vectors/v4-transport.json`](vectors/v4-transport.json).

`g`, fixed fields, `bits` and `refwidth` are as in [v3 §2](v3-document-wire.md#2-integers).

## 1. Rows

A row is `(address, raw)`. The address MUST be `L-G-K` (three non-negative integers); two
rows MUST NOT share an address. Those are the only refusals: every `raw` is encodable.

`raw` is read as one of three shapes:

| Shape | When | Read as |
|---|---|---|
| 0 addressed head | `raw` is a list of 1 or 2 items, `raw[0]` a list whose first item equals the row's address | tokens `raw[0][1:]`, title slot `raw[1]` |
| 1 headless head | the same, but `raw[0]` does not begin with the address (an `art.` row) | tokens `raw[0]`, title slot `raw[1]` |
| 2 opaque | anything else | its canonical JSON, whole |

**Canonical JSON** is JSON with object keys sorted, no whitespace (`,` and `:`
separators), and non-ASCII characters written as themselves (not escaped).

## 2. Tokens

Each token of a head is written as a tag and a payload:

| Tag | Token | Payload |
|---|---|---|
| 0 | a string naming an address the document holds in a STRICTLY LOWER layer | its index in the layer's active set, `refwidth(active set)` bits |
| 1 | the same address prefixed `rf.` | as tag 0 |
| 2 | any other string | its index in the string table, `refwidth(table)` bits |
| 3 | an integer (not a boolean) | `g(zigzag(i))` |
| 4 | a boolean | 1 bit |
| 5 | null | nothing |
| 6 | a list, object or float | its canonical JSON's index in the string table |

A string naming an address at the same or a higher layer, or one the document does not
hold, is tag 2: the reader gets the same token back either way.

**Title slot**, written after the tokens of shapes 0 and 1:

| Code | Slot | Payload |
|---|---|---|
| 0 | absent (`raw` has one item) | — |
| 1 | `[]` | — |
| 2 | `[s]`, `s` a string | `s`'s table index |
| 3 | a bare string `s` | `s`'s table index |
| 4 | anything else | its canonical JSON's table index |

## 3. The stream

| Part | Content |
|---|---|
| layer count | `g(number of distinct layers)`; 0 is an empty document |
| structure | for each layer, ascending: `g(Δlayer)`, `g(groups)`; for each group, ascending: `g(Δgroup)`, `g(K)`; for each iteration, ascending: `g(Δiteration)` |
| COBM | for each layer after the first: one bit per row of all earlier layers, in canonical order; `1` when some row of this layer refers to it by tag 0 or 1 |
| string table | `g(F)`, then `F` entries |
| stop table | as v3: `g(w)`, `g(c)`, `c` fixed fields of width `w` |
| value stream | every row's object, in canonical order |

**Deltas.** The first number of each run is written as itself; each following number as
`number - previous - 1`. The original layer, group and iteration numbers are therefore in
the stream, gaps included: no reindexing, and a gap survives.

**Canonical order** is ascending `(layer, group, iteration)`.

**String table.** Every distinct string the rows need (tag-2 tokens, tag-6 and shape-2
canonical JSON, title strings), sorted by Unicode code point. (Python's string order. A
language that compares UTF-16 code units, as JavaScript's default sort does, orders
characters above U+FFFF differently, and MUST sort by code point instead.) An entry is
`g(form) g(n)` and a body:

| Form | When | Body |
|---|---|---|
| 1 | the string is non-empty and every character is `0` or `1` | its `n` characters, one bit each |
| 0 | otherwise | its UTF-8, `n` bytes, 8 bits each |

## 4. An object

`g(shape)`, then:

- shape 0 or 1: `g(number of tokens)`, each token as `g(tag)` and its payload, then
  `g(title code)` and its payload;
- shape 2: the canonical JSON's table index.

## 5. Decoding

A decoder reads §3 in order, rebuilds each address from the structure, the active sets from
the COBMs, and each row from its object: shape 0 puts the address back at the head of
`raw[0]`; tag 1 puts `rf.` back; tag 6, shape 2 and title code 4 parse their canonical JSON.
It MUST refuse an unknown shape, tag, title code or table form, a truncated field, a string
entry that is not UTF-8, and a stop table that disagrees with the row count.

Bits after the last row are not written by a conforming encoder, and this section does not
ask a decoder to refuse them: the reference reads up to the last row and ignores the rest
(the vectors under `tolerated`). An implementation returns the same rows. The packed form
(§6) makes the bit count exact, so in a store such bits mean the bytes were altered.

## 6. The packed form

The store keeps a v4 bitstream as bytes: the bitstream with a `1` bit put in front, read as
an unsigned big-endian integer, written in `⌈(N + 1) / 8⌉` bytes for `N` bits. The leading
`1` is what makes the bit count exact: leading zeros of the stream survive, and no length
field is needed. A reader MUST refuse packed bytes whose integer value is 0 (no sentinel).
Each vector's `packed_hex` is this form.

## 7. Identity

`sha256:` followed by the lowercase hex SHA-256 of the UTF-8 text `mos.mss_binary_v4:` + the
bitstream written as the characters `0` and `1`.
