# 53 — The standard families: what a value can be

> Status: as-built
>
> [← Overview](00-overview-and-glossary.md) · [Make something](50-make-something.md) · [MSS forms](61-mss-and-hyphae-form-spec.md) · [The standard library](../standards/mpi/msl.md)

A record in MiCyte does not carry a column name. It carries values, each beside a reference
to the **field** it is a value of. A field is itself a datum, and it refers downward until
it reaches a **rudiment**. This page lists the base a new store is made from: its rudiments,
its units and its fields, and how the software tells one family of value from another today.

The table is [`micyte/core/msl/base.json`](../../micyte/core/msl/base.json), read by
[`micyte/core/msl/__init__.py`](../../micyte/core/msl/__init__.py). It is a **draft at
version 0**: an address in it may still move, and `python -m micyte.ui init` refuses to make
a store from it without `--draft-base`.

## The four layers under a value

| Layer | Called | What it is | In the base |
|---|---|---|---|
| 0 | rudiment | something a value can be counted in | `0-0-6`, the nominal incremental unit |
| 1 | unit | a rudiment and a magnitude | `1-1-2`: 256 of them, one byte |
| 2 | quantity | a unit and a magnitude | `2-1-11`: up to 64 bytes |
| 3 | field | a quantity left open, to be given a value | `3-1-3`: a title |

A record then holds a value beside `3-1-3`, and that value is a title because of what
`3-1-3` refers to. The same chain is what the binary form of a document carries: a
document's bits hold its own datums and everything they refer to, down to the rudiments
([`docs/standards/mss/v3-document-wire.md`](../standards/mss/v3-document-wire.md) §6).

## The rudiments

| Address | Rudiment |
|---|---|
| `0-0-1`, `0-0-2` | time: an ordinal position, an incremental unit |
| `0-0-3`, `0-0-4` | space: an ordinal position, an incremental unit |
| `0-0-5`, `0-0-6` | nominal: an ordinal position, an incremental unit |
| `0-0-7`, `0-0-8` | mass: an ordinal position, an incremental unit |
| `0-0-9` | a fiat currency unit |
| `0-0-10` | a photon |
| `0-0-11` | a JSON file |
| `0-0-12` | an octet |
| `0-0-13` | a hydrogen atom, for matter that vibrates |

A position says where in an order; a unit says how many. A name in a list rides a nominal
position. A count of bytes rides the nominal unit.

## The fields the base holds

| Field | Address | Rides | Is |
|---|---|---|---|
| `title` | `3-1-3` | up to 64 bytes | a title |
| `name` | `3-1-35` | up to 64 bytes | the name a sandbox or a document is stored under |
| `number` | `3-1-31` | a whole number of 17 bytes | a whole number |
| `instant` | `3-1-73` | a place on the UTC line, counted in seconds | a moment: seconds since 1970-01-01 00:00 UTC |
| `temperature` | `3-1-75` | hundredths of a kelvin, each 208,366,191 vibrations of hydrogen in one second | a temperature: a count of hundredths of a kelvin |
| `source_hash` | `3-1-12` | 32 bytes | the hash of a version of a source |
| `lcl_id` | `3-1-13` | the ids of a local domain | an id in a sandbox's own tree |
| `msn_id` | `3-1-2` | the ids of the registrar's tree | an instance's address among instances |

The last two ride a **structure**: a tree kept as one magnitude (SAMRAS,
[10](10-l1-core-engine.md#samras-and-hops-codecs)). An id is a path in that tree.

A sandbox's **anchor** is the document that holds these rows for the sandbox. An anchor made
from the base holds every base datum at its address, and anything the sandbox defines for
itself goes where the base has nothing ([`msl.md`](../standards/mpi/msl.md) §2).

## The families the software recognises

A family is a kind of value that is shown, typed and checked in one way. The workbench
finds a value's family and then chooses its lens ([81](81-lens-authoring-guide.md)).

| Family | A value of it | Shown through |
|---|---|---|
| title | bits, eight a character | `binary_text` |
| network address | an IPv4, IPv6 or DNS name as bits | the binary overlay |
| price | whole cents | `fiat_cents` |
| SAMRAS id | a path, `3-2-17` | `numeric_hyphen` |
| HOPS coordinate | a place or a time as a mixed-radix path | `numeric_hyphen` |
| colour | 24 bits, red in the high eight ([45](45-theme-library.md)) | the colour overlay |
| monogram | three bytes | the monogram overlay |

## How a family is told apart today, and what that leaves out

The family is read from the **label** of the field's row in the anchor:
`_family_contract` in
[`micyte/domains/datum_recognition/service.py`](../../micyte/domains/datum_recognition/service.py)
looks for words such as `title-babelette`, `fiat`, `samras` and `hops` in it. A reader made
against the base names a column by the base's field name
([`micyte/core/msl/reading.py`](../../micyte/core/msl/reading.py)).

Neither reads the chain. One function does, and nothing asks it yet:
[`micyte/core/mss/kind.py`](../../micyte/core/mss/kind.py) walks a datum down to its
rudiments and gives one hash for its kind that holds no name and no address
([`kind.md`](../standards/mss/kind.md), a draft). Read through it, three things are true of
the base as it stands:

- `temperature` and `number` are two kinds. A temperature comes down to hydrogen and to
  the time unit; a whole number comes down to the nominal unit
  ([`grounding.md`](../standards/mpi/grounding.md) says why).
- A moment comes down to time's position, and the second, a length of time, to time's unit.
- `title` and `name` are one kind: up to 64 bytes. Which table of characters the bytes are
  read in is not in the chain, and what is drawn is a lens's
  ([40](40-tools-and-lenses-asbuilt.md)).
- Seven of the thirteen rudiments have nothing riding on them: space, mass, `fiat`,
  `photon`, `json` and `octet`.
- A sandbox that was not made from the base numbers its fields its own way, and the software
  holds a table of those numberings
  ([`micyte/core/datum_ops/field_registry.py`](../../micyte/core/datum_ops/field_registry.py)).

## What is not built

- **Recognising a value from its chain.** The walk is built and is not used: a lens, a
  viewscope and a tool still ask what a field is called. A datum's content-derived token,
  its hyphae value, is computed and nothing binds to it either
  ([60](60-canonical-datum-and-hyphae-flags.md)).
- **A unit of length or of mass in the base.** They are worked as cases
  ([`grounding.md`](../standards/mpi/grounding.md)) and no field of the base rides one.
- **A published base.** Version 1 will be the first whose addresses are kept for good.
- **Making a field or a unit from the page.** A sandbox's anchor is drawn by the page and
  written by a command or a script ([82](82-demo-sandbox-cookbook.md)).
