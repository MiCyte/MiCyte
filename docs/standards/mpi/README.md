# MPI — the local network standard

An instance has an address among instances: its msn, a path in a registrar's tree. This
directory gives an address to what is *inside* an instance, and one small call that anything
can make to it: the instance's own page, another instance, or a thermometer on a wire.

Three names, one page each:

| Name | What it is | Page |
|---|---|---|
| **The system tree** (`lcl_id`) | The instance's own tree: the local domain of its `system` sandbox. The instance at the root, its sandboxes on one branch, the sources each gives under those, versions under those. The instance mints it, as a registrar mints msns. Parties that call as themselves are seated on its nodes. | [`system-tree.md`](system-tree.md) |
| **MSL** | The Mycelium Standard Library: the base abstraction at fixed places, published as a hashed source at an address of its keeper's tree, so two parties can mean the same thing by a short number. | [`msl.md`](msl.md) |
| **MPI** | The Mycelium Peripheral Interface: one call (who, `read` / `write` / `edit` / `delete`, where, what) in two spellings, JSON and bits. | [`frame.md`](frame.md) |

The first of these was once a tree of its own, the **Localitor** (`lcltr_id`), kept beside
the local domains. It is withdrawn: every sandbox already has a tree, and the system
sandbox's is the instance's ([`localitor.md`](localitor.md) says what became of it).

Why they come together: a module that reports a temperature should send the temperature,
not the definition of a temperature. A datum document carries its own abstraction down to
the rudiments (MSS v3 §6), which is what makes it self-describing and what makes it large.
A frame *cites* that abstraction instead (the library, by address and hash) and then names
only what changes. A reading is 5 to 17 bytes, and the smallest fits one classic CAN frame.

## Status

**Version 0, a draft.** It is specified, held by vectors, and answered on one machine. An
address, a code or a field of version 0 may still move; version 1 will be the first that
keeps them for good ([`msl.md`](msl.md) §2 and §7). This text was first published with
MiCyte 0.7.0.

| Part | State |
|---|---|
| The instance's tree | Specified as the system tree ([`system-tree.md`](system-tree.md)). The reference, the vectors and the local host read it. |
| The address forms, the JSON spelling, the frame | Specified here. The Python reference (`micyte.core.mpi`) reads and writes all of it. |
| A host that answers calls | The package's local host does, for parties seated in its store, on the loopback address only ([`docs/wiki/94-the-local-network.md`](../../wiki/94-the-local-network.md)). No hosted instance accepts an MPI call. |
| A kept file through a call | Specified in [`frame.md`](frame.md) §2. The reference reads one as its datums and back (`micyte.core.mpi.files`), and the door answers a `read` of one and refuses every other verb. |
| An instance that keeps a system tree | A store the package makes (`python -m micyte.ui init`) keeps one, made from the draft table, to try things out. An instance a hosting service runs does not: its sandboxes and documents are addressed by name. |
| The library's table | A draft, version 0, shipped in the package (`micyte/core/msl/base.json`). Not published: an address in it may still move ([`msl.md`](msl.md) §7). |
| The hardware tree | A draft ([`hardware-tree.md`](hardware-tree.md)). The reference reads and writes its ids, route keys and Ethernet addresses (`micyte.core.mpi.hardware`), and the vectors hold them. No store keeps the branch, and no call is made at a device's node. |
| Transport bindings (HTTP, UDP, serial, CAN) | Not specified. `frame.md` §12 says what a binding must provide. The local host's HTTP door is one host's binding, for one machine. |

The gaps are listed with the rest in [`docs/wiki/99-roadmap.md`](../../wiki/99-roadmap.md).
A v0 frame says so in its first bit, so what is specified here can be built against now.

## The files

| File | What it holds |
|---|---|
| [`system-tree.md`](system-tree.md) | The instance's tree as the local domain of its `system` sandbox: its fixed places, the address among instances, minting, versions, a source given and a source taken, seats, the profile, exposure. |
| [`localitor.md`](localitor.md) | Withdrawn: where each thing the Localitor named is now. |
| [`hardware-tree.md`](hardware-tree.md) | A draft. The instance's hardware as a branch of its tree, to any depth: what a device's node carries, the route key, what a junction does with a frame, the Ethernet address made from an id. |
| [`msl.md`](msl.md) | The hardened chain, fixed places, the cite, lag, a party's type. |
| [`grounding.md`](grounding.md) | A draft. How a thing is said in rudiments: what a magnitude says, the questions to ask, and worked cases (a moment, a length, a speed, a colour, a temperature). |
| [`frame.md`](frame.md) | The call, its JSON spelling, the frame bit by bit, answers, what a reader refuses, a worked example. |
| [`vectors/paths.json`](vectors/paths.json) | SAMRAS paths in text and in bits, what each path of the system tree names, addresses among instances, cites; spellings a reader must refuse. |
| [`vectors/frames.json`](vectors/frames.json) | Call frames and answer frames: bits, packed bytes, every field in order, and the call each says; bit strings a decoder must refuse. |
| [`vectors/calls.json`](vectors/calls.json) | The JSON spelling of each call with the frame made of it; other spellings a reader accepts; JSON a reader must refuse. |
| [`vectors/hardware.json`](vectors/hardware.json) | The draft hardware tree: a small tree with each node's route key and addresses, what every node does with a frame for every other, and what a reader must refuse. |

## The implementation, and what holds it to this text

The **Python reference** is `micyte.core.mpi`: `paths` (addresses), `call` (the call and its
JSON), `frame` (the bits), and `apply` (what each verb does to a document's datums, and what
it answers). It is pure: it holds no store and decides nothing. The door that decides a call
and performs it on a store is `micyte/engine/calls.py`; tests hold it, and one of them sends
the same conversation in both spellings and requires the same answers. The tree a call is
addressed in is read from the system sandbox's local domain by `micyte/domains/system_tree`,
and written beneath its sandboxes branch by `micyte/engine/local_domain/system_tree.py` and
by nothing else. The vectors are
GENERATED from the reference (`python -m micyte.core.mpi.vectors --write`), and `--check`, run by the
health gate and by `micyte/tests/unit/test_the_mpi_vectors_are_the_reference.py`, fails when
a committed vector differs from what the build makes. Where this text and the Python
disagree, the vectors say which one the code does, and the disagreement is a defect to fix
in one or the other.

`python -m micyte.core.mpi demo` prints the worked example of `frame.md` §11; with
`--fields`, bit by bit.

A new implementation conforms when it:

- decodes every `bits` (and every `packed_hex`) in `frames.json` to exactly the vector's
  `call` or `answer`, handing the decoder the vector's `active_set` where there is one;
- refuses every entry the three files list as refused: `refused` in `frames.json` and
  `calls.json`, and the four `…_refused` lists of `paths.json`;
- reads every `json` in `calls.json` as the same call as its `bits`.

A frame is built from MSS's primitives and nothing else: the gamma code, the fixed field,
the reference width, the integer and boolean magnitudes and the packed form are those of
[`../mss/`](../mss/README.md), and the reference imports them from the MSS reference
instead of writing them again.

## Conventions in this text

- **MUST**, **MUST NOT** and **MAY** are requirements on an implementation.
- `g(v)` is the Elias-gamma code of `v + 1` (MSS v3 §2), so `g(0)` is `1`.
- A *fixed field of width w* is `w` bits, big-endian, unsigned.
- Bit strings are written most significant bit first.
- A *path* is a SAMRAS id: the ordinals from the root down, `1-4-5-3` in text.
- Every address in these pages and in the vectors is invented.
