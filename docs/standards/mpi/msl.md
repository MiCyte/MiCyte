# The MSL — one base, at fixed places, cited by hash

The Mycelium Standard Library is the base abstraction that datum documents are built on,
published as a source: the rudiments, the units, the common fields, and the document types
and lenses made from them. Two parties that hold the same version of it can name a base
datum by its address alone, which is what lets a frame be small.

The Python reference for the cite is `micyte.core.mpi.paths`; the vectors are
[`vectors/paths.json`](vectors/paths.json). The table is `micyte/core/msl/base.json`, read
by `micyte.core.msl`. Status: **the rules below are specified; the table is a draft,
version 0, and is not published yet** ([`README.md`](README.md#status)).

## 1. What is hardened

One chain, and only this one, is known to an implementation before it has read anything:

> **a nominal ordinal position → a SAMRAS structure → its space → an id in that space**

It is the chain an anchor already holds for each SAMRAS tree it uses: the structure's
magnitude, the space that structure spans, and the id field typed by that space. An
implementation that knows it can read an msn and an `lcl_id`, so it can name the library.
Everything else it reads *from* the library. In a frame this chain is one primitive, the
path ([`system-tree.md`](system-tree.md) §3).

The table holds the chain twice, once for each tree an instance is addressed in: the
registrar's (`msn`) and a local domain (`lcl`). An instance's own tree is the local domain
of its system sandbox ([`system-tree.md`](system-tree.md)), so an address inside an
instance needs no structure of its own.

## 2. Fixed places

- Every base datum has **one address**, the same in every anchor made from the library.
- **A published address keeps its meaning in every later version.** A version MAY add
  datums. It MUST NOT renumber one, change what one means, or reuse an address that was
  withdrawn. MSS holds its wire constants to the same rule.
- An anchor is **made from** a library version: it holds every base datum at its address.
  What a tree defines for itself goes in value groups the library does not use, so a later
  library version can be taken without moving it.
- **A structure is a slot.** The library fixes the address at which an anchor holds each
  SAMRAS structure of §1. What the structure holds is the tree of the instance the anchor
  belongs to. A library version's hash is taken with every structure empty, so it is the
  same on every machine.
- A tree that was not made from the library keeps its own numbering until it is re-keyed.
  The library does not reach back into it.

## 3. Where it lives

- In a **library sandbox** of the registrar's own instance, at a fixed address beneath the
  sandboxes branch of the registrar's system tree. The sandbox's first source is the base
  anchor. Its other sources are the document types
  (among them the profile of §6 and the log types), the conventions and the lenses.
- The registrar lists it `open` ([`system-tree.md`](system-tree.md) §9).
- An instance MAY hold a library of its own in the same way, for what the standard library
  does not have. A cite says which one is meant (§4).
- The package ships the library version current at its release, with its hash, so a machine
  with no network can make its first store.

## 4. The cite

A **cite** says which library version a party speaks:

| Part | Content |
|---|---|
| the msn | the instance that offers the library; **empty** means the instance the cite is sent to |
| the node | a version node of that instance's system tree, `1-4-s-r-v`: the library sandbox, its base, the version |
| the check | the first 32 bits of that version's hash |

```
cite := path(msn) path(node without its root) check
check := a fixed field of width 32
```

In JSON: `{"msn": "3-2-3-17-99-1-1-1-1-1", "node": "1-4-2-1-3", "check": "746e1dac"}`; `msn`
is left out when it is empty, and `check` is eight lowercase hex digits.

A cite MUST name a version node: a reader refuses one that stops at a source or a sandbox.

The check catches two parties meaning different things by the same address. It is not proof
of who is speaking; that is the transport's ([`frame.md`](frame.md) §12).

## 5. Lag

A library is a hashed source, so it need not be the same version everywhere at once.

| The instance holds | The party cites | What happens |
|---|---|---|
| version 5 | version 3 | The instance reads the party as it stands. A later version keeps every earlier address (§2). |
| version 3 | version 5 | The instance answers *unknown base* ([`frame.md`](frame.md) §6) and takes the newer version when it can. |
| a version whose hash does not begin with the check | any | *unknown base*. |

Nothing is written against a base the instance cannot check. A party that is behind is told
a newer version exists, as the holder of any pinned source is. Being behind is not a fault.

## 6. A party's type

A profile's **type** says what kind of party is speaking: a thermometer, a thermostat, a
relay. It is the **ordinal of a source in the cited library sandbox**, the document type
that describes such a party. `0` means the party names no type.

A type keeps its ordinal for good. A later version of a type MAY add to it. A change that
would make an earlier party mean something else is a new type, with a new ordinal. An
instance answers *unknown base* to a type it does not hold in the cited sandbox.

What a party *writes* is not said by its type. It is said by what its datums reference: a
log entry that references the library's time stamp and its temperature is a temperature
reading, whoever writes it.

## 7. Not fixed here

- **The table itself**: which base datums exist and at which addresses. The package ships a
  draft of it, version 0, and §2 does not bind a draft: an address in it may still move, so
  a store is made from it only to try things out. §2 binds the table from version 1, its
  first published version.

  The draft keeps two rules already, so that publishing it moves as little as it can. A
  field that the library of document types is already written with sits at the address it
  has there (in the reference, the `archetype` numbering of
  `micyte.core.datum_ops.field_registry`). A field that is new to the base sits at an
  address that no numbering in use gives to anything. The reference holds both with a test.

  A row of the table is a rudiment, a structure, a space, or magnitudes on lower datums.
  A row of magnitudes holds one pair (what it rides, how many) or, in value group 2, two:
  a hundredth of a kelvin is so many vibrations of hydrogen and one second
  ([`grounding.md`](grounding.md)). A row MAY list the labels it had before (`was`). An
  anchor that was not made from the library and holds a datum under one of them holds that
  datum. Those labels are no part of the table's hash.

  A store made from one draft is not read with another. Its anchors say which base they
  were made from; an instance that ships a different draft does not load its tree, and
  answers *unknown base* to a call (§5, the third row).

  The draft has taken addresses back once: the structure, the space and the id of a second
  tree that an instance kept of itself, withdrawn when its system sandbox's local domain
  became that tree. The table lists them as withdrawn (`1-1-11`, `2-0-7`, `3-1-72`), and
  the rule of §2 is kept for them already: a reader refuses a table that gives one of them
  to anything else.
- **The library sandbox's address** in the registrar's system tree. A store the package
  makes holds its own copy of the library at `1-4-2`, and its parties cite that copy with
  the empty msn (§4).
