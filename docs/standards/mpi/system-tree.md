# The system tree — an instance's own tree (`lcl_id`)

A registrar's tree says where an instance is among instances, and the registrar mints it.
An instance's own tree says where a thing is inside it, and **the instance mints it**. That
tree is the local domain of the instance's `system` sandbox, the sandbox an instance keeps
of itself. An `lcl_id` is a path in a local domain, as an msn is a path in the registrar's
tree, and an `lcl_id` of the system tree is an address inside the instance.

Every sandbox has a local domain. Only the system sandbox's is the instance's tree: the
other sandboxes are nodes of it, and each keeps its own local domain as it is.

The Python reference is `micyte.core.mpi.paths` for the address forms and
`micyte.domains.system_tree` for the tree as a store holds it; the vectors are
[`vectors/paths.json`](vectors/paths.json). Status: specified. A store the package makes
keeps one, made from the library's draft table, to try things out ([`msl.md`](msl.md) §7).
An instance a hosting service runs does not yet ([`README.md`](README.md#status)).

## 1. The tree

A local domain is made with a base structure
([`docs/wiki/43-local-domain-log.md`](../../wiki/43-local-domain-log.md)). The system tree
has that structure and one branch more.

| Path | Names | Held by |
|---|---|---|
| `1` | the root; in the system tree, the instance | every tree |
| `1-1` | meta: what a sandbox keeps about itself (its glyphs, its documents, the sources it took, its files, its own name) | every tree |
| `1-2` | classes | every tree |
| `1-3` | objects: the nodes its owner arranges | every tree |
| `1-4` | **sandboxes** | the system tree only |
| `1-5` | **devices**: the instance's hardware, to any depth. A draft: [`hardware-tree.md`](hardware-tree.md) | the system tree only |

Beneath `1-4`:

| Segments | Path | Names | Minted |
|---:|---|---|---|
| 3 | `1-4-s` | a sandbox | when the sandbox is created |
| 4 | `1-4-s-r` | a source: a document of that sandbox that has an address | when the document is first given one (§4) |
| 5 | `1-4-s-r-v` | a version of that source | when a version is fixed (§5) |

- **`1-4` is a fixed place.** A local domain's other branches are found by their labels.
  This one is the root's fourth child in every system tree, labelled `sandboxes`, because
  its ordinal is written into every address beneath it.
- `1-4-1` is the system sandbox itself: it is made with the instance, and the instance's
  tree is one of its documents.
- A node carries a title and the glyph it wears, as any node of a local domain does. A
  sandbox's node also says which sandbox of the store it names, a source's which document
  of that sandbox, and a version's the hash it fixes.
- **What a node names is written once. Its title is a label.** Nothing is addressed by a
  title, so a sandbox's node is retitled when the sandbox names itself, and re-points
  nothing. A version's hash never changes, and a retired node keeps what it had.
- What a path names is read from its branch and its segment count, and from nothing else,
  as an msn's kind is (`docs/contracts/msn_address_convention.md`).
- A call is made at the instance or at a node beneath `1-4`. v0 gives no other node of the
  tree to a call. A reader MUST refuse a path that does not begin with `1`, a path under
  another branch, the branch `1-4` by itself, and a path past a version.

## 2. The address among instances

An address that another instance can use is the msn, followed by the `lcl_id` without its
root:

```
3-2-3-17-99-1-1-1-1-1              an instance (its msn)
3-2-3-17-99-1-1-1-1-1-4-2          its sandbox 2                            lcl_id 1-4-2
3-2-3-17-99-1-1-1-1-1-4-2-1-3      version 3 of that sandbox's source 1     lcl_id 1-4-2-1-3
```

- **Beneath an instance the registrar mints nothing. The address belongs to the instance.**
- In text, the two are told apart by the msn convention: an occupant's msn has ten
  segments (`docs/contracts/msn_address_convention.md`), and what follows is its `lcl_id`
  without the root.
- In a frame the msn and the path are two fields (§3), so nothing is inferred from a count.
- Inside one instance, and on its own local network, the msn is not written at all. A
  module says `1-4-5-3`. A local network therefore needs no registry and no msn.

## 3. The two spellings of a path

**Text.** Ordinals joined by `-`, each in decimal with no leading zero: `1-4-5-3`. There is
one spelling per path. An ordinal starts at 1, so `0` is not a segment.

**Bits.** `g(count)`, then `g(ordinal - 1)` for each ordinal:

```
path := g(count) count × g(ordinal - 1)
```

No bit pattern spells an ordinal of zero: the shortest code, a single `1`, is the ordinal 1.
An ordinal is at most 2^32.

A frame writes an `lcl_id` **without its root**, because the root is always `1`: `1-4-5-3`
is written as the path `4-5-3`, which is `g(3) g(3) g(4) g(2)`, eighteen bits, and the
instance itself as the empty path, `g(0)`. An msn is written whole.

There is one rule for every path and no shorter spelling for a node beneath `1-4`. The
branch costs five to seven bits where a path is written (its own code, and a longer code
for the count where the count passes three), and a party that names its own node writes no
path at all ([`frame.md`](frame.md) §4).

## 4. Minting beneath `1-4`

- **Allocated, never derived.** A new child's ordinal is one past the highest ever used
  under its parent.
- **Never reused.** A gap is a deletion, not a vacancy: handing an ordinal out again
  re-points everything that named what used to be there.
- **Retired, never removed.** A node that is no longer used stays in the tree, marked
  retired, so the highest ordinal ever used is always present.
- **A source does not move.** Moving a document to another sandbox makes a new source
  there. The old one is retired.
- **A source follows its document's name.** A document renamed inside its sandbox is the
  same document: it keeps its node and every address beneath it, and the node says the new
  name in the write that renames it.

The first two are the rules the registrar's tree is minted by
(`micyte/domains/registry/minting.py`). The other two keep them true in a tree whose nodes
come and go.

**These four hold beneath `1-4` and nowhere else.** The rest of the system tree, and the
whole of every other sandbox's tree, is a local domain as it always was: its owner inserts,
moves and deletes nodes, and a node's address follows its place. So an address is given out
only beneath `1-4`. A local domain keeps the ordinals under a node contiguous, and beneath
`1-4` they always are, because nothing there is removed.

**Only the instance writes beneath `1-4`.** What edits a local domain for its owner (a new
node, a new title, a move, a deletion) MUST refuse the branch and every node beneath it, by
name. The branch itself is found by its place and its label together, so it is not renamed
either, and a tree whose fourth root child is anything else is not a system tree.

The instance writes there in the write that causes it. Giving a sandbox its tree numbers
the sandbox, a sandbox naming itself retitles its node, taking a document fixes its version
and renaming one re-binds its source, each in one transaction with the thing itself
(`micyte/engine/local_domain/keeping.py`). A sandbox its instance does not number, or an
address whose document went elsewhere, is therefore not a state a store is left in.

**An instance made before there was a tree to keep begins with one write.** It holds
sandboxes, each with a local domain, and its core sandbox's tree is a local domain like the
others. Keeping begins by planting the branch, numbering the core sandbox `1-4-1` and every
other sandbox that holds a tree after it, in the order of their names, and seating the
instance at `1` (`micyte.engine.provision.begin_keeping`). The order is fixed here and not
found in the store: a store does not keep when a sandbox was made, and an ordinal is given
once, so the order must be the same whenever this is run. A sandbox that holds no tree of
its own is numbered when it is given one, as any sandbox is.

A sandbox's node is titled as the sandbox names itself in its own tree. One that says
nothing of itself, and one made later by a verb that gives no title, is titled from its
name read as a sentence, each word spelled as the package spells it wherever else the name
is shown (`micyte.core.instances.sentence_token`): a title is written down, so it is not
given a spelling of the tree's own.

Such a core sandbox goes on speaking the numbering it always spoke. The tree's rows cite
each field at the address that numbering keeps it at, a field the numbering lacked is
borrowed at the base's own address, and the anchor is given what each field rides on,
found there by its label (`micyte.core.msl.grounded`).

**A source is minted when a document is first given an address**, and not before:

- when a party is seated at it (§7),
- when a version of it is fixed (§5),
- when the instance exposes it (§9),
- when another sandbox takes it (§6).

A sandbox's own tree already lists every document the sandbox holds. The system tree lists
the ones that have an address others use. A document that nothing outside its sandbox names
has no node here and needs none.

## 5. Versions

A version node is minted when a version is **fixed**: when its keeper offers it to others,
when another party takes it, or when its keeper cuts one. The version carries the hash of
the document as it then was.

A version is fixed once for each state of the document. While the source's newest version
carries the document's hash, taking it again or cutting it again mints nothing. The
reference cuts one with `python -m micyte.ui fix --db STORE --node 1-4-s-r`, and fixes one
when a sandbox pins the document as a source (§6).

Editing the document at a source node changes that document and mints nothing. A log that
takes 4,320 readings is one source, not 4,320 versions.

A file a sandbox keeps does not change, so its source has one version, and that version's
hash is the SHA-256 of the file's octets. A newer file is another source
([`frame.md`](frame.md) §2 says what a `read` of one answers).

A version is only read: a call that would change a datum at a version node is refused
([`frame.md`](frame.md) §2). An instance that keeps only the current document answers a
`read` at a version while the document still is that version, and *no such datum* once it
has moved on.

## 6. A source given and a source taken

The two ends of one source are kept on two trees.

- **Given.** The system tree of the instance that holds the document: the source's node
  under its sandbox's, and each fixed version beneath it.
- **Taken.** The tree of the sandbox that took it: a pin on that tree's own `sources`
  branch (`1-1-3`), which names the source by its address and the version's hash,
  `<msn>-4-s-r-v` and the hash. For a source of the same instance the msn is left out.

A pin that is behind is not a fault: the holder is told a newer version exists, and takes
it or does not.

The system sandbox is a sandbox too. What the instance itself takes, such as a library, is
a pin on the system tree's own `sources` branch.

## 7. Seats: who is associated with a node

A **seat** is a party that calls *as itself* and is associated with a node. Its `lcl_id` is
who it is. Rank is depth.

| Seat | Node | Who sits there | By default it may |
|---|---|---|---|
| principal | `1` | the instance itself | everything a call can do; mint nodes and seat parties |
| manager | `1-4-s` | a party that runs a sandbox: a controller such as a thermostat, or the other side of a sandbox kept for one counterparty | read, write, edit and delete in the sources of its sandbox; state its own profile; read and change the profile of a module seated there, and retire it; relay a module's call |
| module | `1-4-s-r` | a device or program with one document of its own: a thermometer and its log | read, write, edit and delete in its own source; state and read its own profile |

These are the defaults. An instance MAY grant a seat more, or less. What no call changes
([`frame.md`](frame.md) §2) is not a grant's to give.

- Most nodes have no seat. A seat is only for a party that calls as itself; an app the
  instance serves calls as the instance and needs none.
- A seat records who the party is and how its calls are proved: a key, or the bus that its
  manager answers for ([`frame.md`](frame.md) §12). A seat that signs proves itself as its
  `lcl_id`, by the method instances use with each other: its own key, checked against the
  public half the instance admitted for it.
- A seat is not written on its node. The instance keeps its seats beside the tree (in the
  reference, a document of the system sandbox named `seats`). A node's title is the
  tree's; a party's title is what the party says of itself (§8).
- A party answers to the seat above it: a module to the manager of its sandbox, a manager
  to the instance.
- A version node is never a seat.
- v0 has three ranks. A party that needs managers of its own is an instance with its own
  system tree. Hardware that nests deeper than that without being an instance is given a
  branch of its own, where rank is depth ([`hardware-tree.md`](hardware-tree.md), a draft).
- **Nothing writes until it is seated.** The instance mints the node and writes the seat.
  v0 has no call for either, so a manager does not seat its own modules
  ([`frame.md`](frame.md) §14). A call from a sender with no seat MUST be refused and MUST
  NOT change anything. A module's grant when it is seated is its own source and its own
  profile, and nothing else.
- A party is retired by a party seated above it, with a `delete` of its node. A retired
  seat sends nothing, and nothing under a retired node is reached.

## 8. The profile

The first thing a party states is its **profile**: the definition of its own node. It holds

| Part | What it is |
|---|---|
| the library | the version of the library the party speaks, as a cite ([`msl.md`](msl.md) §4) |
| the type | what kind of party it is: a document type of that library ([`msl.md`](msl.md) §6), or none |
| the title | text |

A party states its profile with a `write` of its own node, and MAY state it again: a later
statement replaces the earlier one. The party above it MAY change it with an `edit`, which
is how a module is moved to a newer library version.

## 9. Exposure

An instance says which of its nodes others may read in its contact card, where it says
today which of its documents are published
(`micyte/domains/publication/public_stills.py`): for each exposed node its path, `open` or
`conditional`, and for a version its hash.

- A node that is not listed is closed.
- `open`: any party may read it.
- `conditional`: a party holding a grant may read it. For another instance the grant is a
  contract; for a module it is its seat. The card says that a node is conditional. It never
  says for whom.
- Each node is listed by itself. Listing a sandbox does not expose its sources.

A `read` of a node that the caller may not read is answered as the instance chooses between
*refused* and *unknown node* ([`frame.md`](frame.md) §6), so an answer need not reveal
that a node exists.

## 10. What this replaced

An instance's tree was first specified as a tree of its own, the Localitor (`lcltr_id`),
kept beside the local domains. It was withdrawn while the library's table was still a draft
([`localitor.md`](localitor.md) says where each thing it named is now). Nothing in a frame
changed with it: the fields, their order and every code are what they were, and a path that
names a node beneath the instance is one ordinal longer.
