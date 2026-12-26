# A datum's kind, read from its chain

> **Draft 0.** This page states a reading of rows that are already stored. It changes no
> format, no bit and no hash of [`v3-document-wire.md`](v3-document-wire.md) or
> [`v4-transport.md`](v4-transport.md). The reading itself may still change, and a
> signature made under draft 0 is kept by nothing.

A datum is its references and a magnitude beside each. A unit is a rudiment and a
magnitude; a quantity is a unit and a magnitude; a field is a quantity left open; a record
is values, each beside the field it is a value of. So what a value is can be read by walking
down from it. This page says how, so that two implementations read the same kind from the
same rows.

The reference is [`micyte/core/mss/kind.py`](../../../micyte/core/mss/kind.py). The vectors
are [`vectors/kinds.json`](vectors/kinds.json), generated from it.

## 1. What is read

| Read | From |
|---|---|
| a row's head | its address, then its strands |
| a strand | a reference and the magnitude beside it; or, in a row whose first reference is `~`, a reference alone |
| a reference | a plain address, followed in the document the row is in; or `rf.` and an address, followed in the anchor of the document's sandbox |

A row's label is never read. An address is followed and then dropped.

## 2. The rudiments

Layer 0 is the same in every anthology, and a rudiment is known by its place.

| `0-0-k` | Dimension | As |
|---|---|---|
| 1 | time | position |
| 2 | time | unit |
| 3 | space | position |
| 4 | space | unit |
| 5 | nominal | position |
| 6 | nominal | unit |
| 7 | mass | position |
| 8 | mass | unit |
| 9 and up | a unit of its own, with none of the four dimensions | unit |

The reference names five of those for a person to read: 9 `gold`, 10 `photon`, 11 `json`,
12 `octet`, 13 `hydrogen`. Each is a thing that carries a quantity
([`../mpi/grounding.md`](../mpi/grounding.md)). A name is never hashed: a rudiment is its
place.

A reference to `0-0-0` is a reference to nothing and makes no strand. Any other address in
layer 0 that is not `0-0-k` with `k` at least 1 is unresolved (§5).

## 3. The walk

The kind of the datum at an address is:

- a **rudiment**, if the address is in layer 0;
- otherwise its **strands**, in the order its row names them, each the kind of what the
  strand refers to and the strand's magnitude (or none).

## 4. Whose magnitude is whose

A magnitude belongs to the datum whose row holds it. Two hashes are made from the walk, and
they differ only in which magnitudes they keep.

**The signature** is the kind of thing a datum is. It keeps every magnitude beneath the
datum and leaves out the datum's own:

- a strand of the datum asked about contributes the kind beneath it, in full, and no magnitude;
- a strand further down contributes the kind beneath it, in full, and its magnitude;
- a strand that is a reference alone contributes the signature form of what it refers to,
  with that datum's own magnitudes left out in turn; and of several such strands in one row
  that contribute the same thing, one is kept.

So two values of one field share a signature, as do two records of the same fields, two
tables of such records whatever each holds, and the ids of two trees however far each has
grown. A field of 64 bytes and a field of 32 do not.

**The form** is the datum's dimensions. It is the signature with every magnitude left out.
A count of seconds and a count of hours share a form. So do positions counted from two
epochs.

Each is the SHA-256, in hexadecimal, of this value written as JSON with no spaces:

| Kind | Written |
|---|---|
| a rudiment | `["r", k]` |
| an unresolved reference | `["?"]` |
| a datum | `["d", [strand, …]]` |
| a strand with a magnitude that is kept | `[kind, "magnitude"]` |
| a strand with a magnitude that is left out | `[kind, null]` |
| a strand that is a reference alone | `[kind]` |

A magnitude is written as the row holds it, as a string.

## 5. What leads nowhere

A reference is **unresolved** when it is not an address, when no row is at that address in
the rows handed in, when following it returns to a datum already being read, or when it
names a place in layer 0 that holds no rudiment. An unresolved reference stays in the kind
and in both hashes. It is never read as a rudiment, and reading never fails on one.

## 6. What a kind does not say

- **Which frame.** The ids of one tree and of another are one kind. Which tree a value is an
  id in is answered by the structure the anchor holds, and is no part of the kind.
- **Which field.** Two fields grounded on the same quantity are one kind. In the base at
  draft 0 a title and a name are ([`../mpi/msl.md`](../mpi/msl.md)). The vectors list them.
- **How it is shown.** A temperature's kind says vibrations of hydrogen in a second. Whether
  it is drawn in kelvin or in degrees Celsius is a lens's.
- **What a name says.** Nothing here reads one.

## 7. Conformance

An implementation conforms to draft 0 when, for every case in `vectors/kinds.json` and every
entry under its `read`, it gives the same `signature`, `form`, `rudiments` and `unresolved`
from the case's `rows` and `anchor`. `written` is a line for a person and is not part of
conformance.
