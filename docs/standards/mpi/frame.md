# MPI v0 — the call and its frame

One call, made by whoever is calling: the instance's own page, another instance, a device on
a wire. It says who, which verb, where and what. It has two spellings, JSON and bits, and
both are read into the same call.

The Python reference is `micyte.core.mpi` (`call` for the call and its JSON, `frame` for the
bits). The vectors are [`vectors/frames.json`](vectors/frames.json) and
[`vectors/calls.json`](vectors/calls.json). Status: specified. The package's local host
answers calls on one machine, and no hosted instance does ([`README.md`](README.md#status)).

## 1. The call

`(actor, verb, target, body)`

| Part | What it is |
|---|---|
| verb | `read`, `write`, `edit` or `delete` |
| target | a node of the instance's tree ([`system-tree.md`](system-tree.md) §1) and what is named at it (§2) |
| actor | who is calling |
| body | what is written: a profile, a datum, or one tuple's new value |

**The actor is never taken from the caller's word.** It is the sender, as the transport
proves it (§12):

| Caller | Calls as | Proved by |
|---|---|---|
| the instance's own page, or an app it serves | the instance | the signed-in session |
| another instance | its msn | a contract between the two |
| a manager or a module | its `lcl_id` | its seat ([`system-tree.md`](system-tree.md) §7) |

A sender MAY relay the call of a party seated below it, as a manager does for its modules.
The call then names that party as its actor. A receiver MUST accept a named actor only when
it is below the proven sender.

An instance decides a call by its own policy, and MUST decide it the same way whichever
spelling carried it. A call it does not grant MUST NOT change anything.

## 2. What a verb names

| | the node itself | the cursor | one datum | a run |
|---|---|---|---|---|
| `read` | its profile | the first blank datum | the datum | the datums |
| `write` | state the profile | not a call | make the datum | make `n` copies of one datum |
| `edit` | change the profile | fill the first blank datum | change the datum | not a call |
| `delete` | retire the node | not a call | remove the datum | remove the datums |

- **The node itself** is the node's own definition: the profile of the party seated there
  ([`system-tree.md`](system-tree.md) §8).
- **One datum** is named by its address in the document at the node: `layer-group-iteration`.
- **A run** is `n` sibling datums, two or more: the same layer and value group, consecutive
  iterations from the address.
- **The cursor** is the document's first blank datum (§7).

A reader MUST refuse a combination marked *not a call*.

`write` makes what was not there, and `edit` changes what is:

- A `write` MUST name the next free iteration of its value group (for a run, the next `n`),
  because iterations within a value group are `1 .. K` (MSS v3 §1). Otherwise the answer is
  *full or occupied*, and nothing is written.
- An `edit` or a `delete` of a datum that is not there is answered *no such datum*.
- A `delete` MUST name the last datums of its value group (for a run, the last `n`), so
  that the iterations left are still `1 .. K`, and MUST NOT name a datum that a datum left
  behind references. Otherwise the answer is *full or occupied*, and nothing is removed.
- The profile is the exception: a party MAY state it again, and the later statement
  replaces the earlier one.

**A datum** is what MSS v3 §1 says it is. It is *refs-only* (an ordered list of references,
possibly empty) or *tuple-bearing* (an ordered list of one or more `(reference, value)`
tuples), with an optional title. A reference is the address of a datum in a strictly lower
layer. A value is an integer, text or a boolean.

A datum that is written MUST reference only datums that are there: in the document at the
node, or in the anchor of its sandbox, which holds the library's datums at their fixed
places ([`msl.md`](msl.md) §2). Otherwise the answer is *no such datum*, and nothing is
written.

A datum that is written or changed MUST also leave a document its store will hold. MSS
keeps rules for every document that a call does not restate
(`docs/contracts/mss_engine_invariants.md`): a title is at most 64 characters, and a
document that keeps each layer-4 datum in the value group of its tuple count goes on
keeping it. A document with no layer-4 datum yet has not said which it keeps, and its first
ones decide. Otherwise the answer is *malformed*, and nothing is written.

| Verb | Names | Body |
|---|---|---|
| `read`, `delete` | anything they may | nothing |
| `write`, `edit` | the node itself | a profile |
| `write` | one datum, a run | a datum; a run is `n` copies of it |
| `edit` | the cursor, one datum | a datum, which replaces the whole datum; or one tuple: its index from 0 and its new value, the reference staying |

**What no call changes.** Six things are the same whoever calls and whatever an instance
grants. A receiver MUST answer each *refused*:

- A `delete` of a node itself retires the node, and is the act of a party seated above it.
  A party does not retire itself, and the instance is not retired.
- A version is only read ([`system-tree.md`](system-tree.md) §5).
- A sandbox's anchor is only read. Every document of the sandbox is read against it.
- An instance that keeps a sandbox's local domain as a document answers a `read` of it and
  nothing else. The sandbox's anchor denotes exactly the nodes that document holds, so the
  two change together, and a call writes one document. The instance's own tree is the local
  domain of its system sandbox, so this is also why no call writes the tree a call is
  addressed in: it changes when the instance mints a node or retires one.
- An instance that keeps its seats as a document answers a `read` of it and nothing else.
  The seats change when the instance seats a party or retires one, and when a party states
  its profile.
- A file a sandbox keeps is only read. Its octets are what it is known by, so a changed
  file is another file. Its node may be retired like any source's, which withdraws the
  address and leaves the file.

**A kept file.** The document at a source may be a file: a picture, a record, an app's
archive. Its datums are its size and its octets, and a `read` answers them as it answers
any datums, with no grammar of their own:

| Address | The datum | Says |
|---|---|---|
| `2-1-1` | one tuple: a reference into the anchor, and an integer | the file's size in octets |
| `3-1-1` | one tuple: `2-1-1` and `1` | one of those |
| `4-1-1` | one tuple: `3-1-1` and `0` | what the pieces reference |
| `5-1-N` | two tuples, both on `4-1-1`: an integer, then an integer | the `N`-th piece: its octets read big-endian as one integer, then how many octets it is |

The width is said because an integer forgets leading zeros. A reader takes the size, then
the pieces in order (a run at a time), and has the file when their octets number the size.
A reader MUST NOT assume how wide a piece is: the first piece says. A file's source has one
version, whose hash is the SHA-256 of the file's octets
([`system-tree.md`](system-tree.md) §5), so a reader that was told the version can check
what it was sent, and SHOULD.

A document that is only read is not retired by a call either. A `delete` of the node of a
sandbox's anchor, of its local domain or of the document that keeps the seats, or of a
version of one of them, MUST be answered *refused*, whoever sends it. So MUST a `delete` of
the system sandbox's own node: the tree is that sandbox's, and the instance is not retired
by another address.

## 3. The JSON spelling

For a browser, an app's front end, a script.

```json
{"schema": "micyte.mpi.call.v0",
 "verb": "edit",
 "target": {"datum": "4-2-2160"},
 "body": {"tuple": 1, "value": 29315}}
```

This is the vector `temperature-at-address`: the sender changes tuple 1 of the datum at
`4-2-2160` in its own document.

| Key | Content |
|---|---|
| `schema` | `micyte.mpi.call.v0`. Required. |
| `verb` | One of the four. Required. |
| `actor` | An `lcl_id` of the receiving instance's tree. Present only when the sender relays for a party below it. |
| `target.node` | An `lcl_id` of the receiving instance's tree. Absent: the actor's own node. |
| `target.datum` | Absent: the node itself. `"cursor"`: the cursor. Otherwise an address. |
| `target.count` | With an address: a run of that many. |
| `body` | `{"profile": …}`, `{"datum": …}`, or `{"tuple": i, "value": v}`. |

- A profile is `{"library": cite, "type": n, "title": "…"}` ([`msl.md`](msl.md) §4, §6).
- A datum is `{"tuples": [[reference, value], …]}` or `{"refs": [reference, …]}`, with an
  optional `"title"`. References are addresses.
- A value is a JSON integer, string or boolean. An integer outside ±(2^53 − 1) is written
  `{"int": "<decimal>"}` so that no reader rounds it, and a reader accepts that form at any
  size. A fraction is not a value, and neither is `null`: empty is the empty string.

An answer is `{"schema": "micyte.mpi.answer.v0", "status": 0}`. What a read answers is added
as `"read": {"profile": …}` or `"read": {"datum": "4-2-1", "datums": […]}`.

A reader MUST refuse a key this section does not name. It MUST NOT skip one: a misspelt
`count` must not become a call on one datum.

## 4. The frame

For a module. Built from MSS's primitives ([`../mss/v3-document-wire.md`](../mss/v3-document-wire.md)
§2): `g(v)` is the gamma code of `v + 1`; a fixed field is big-endian; `refwidth(n)` is the
width of an index into `n` candidates, 0 when `n ≤ 1`.

```
call    := ver verb actor node datum body
answer  := ver 100 g(status) …                       (§6)

ver     := g(0)                    MPI v0
verb    := a fixed field of 3      000 read · 001 write · 010 edit · 011 delete
                                   100 is an answer · 101 to 111 are reserved
actor   := 0                       the sender, as its transport proves it
         | 1 path                  a party seated below the sender
node    := 0                       the actor's own node
         | 1 path                  a node of the receiving instance
datum   := 00                      the node itself
         | 01                      the cursor
         | 10 addr                 one datum
         | 11 addr g(n - 2)        a run of n
addr    := g(layer) g(value group) g(iteration - 1)
path    := g(count) count × g(ordinal - 1)           an lcl_id, without its root
```

A node path is empty (the instance) or names a node beneath the sandboxes branch, `1-4`:
its first ordinal is 4 and it has two to four ([`system-tree.md`](system-tree.md) §1). A
relayed actor is seated at a sandbox or a source node (two or three ordinals). No bit
pattern spells a run of one.

## 5. Bodies

```
write or edit, the node itself  := profile
write, one datum or a run       := uses object
edit, the cursor or one datum   := 1 uses object             the whole datum
                                 | 0 g(tuple index) value     one tuple of it
read, delete                    := nothing

profile := cite g(type) text                          msl.md §4 and §6
uses    := 0                                          the receiver's active set
         | 1 g(m) m × addr                            a table written here
object  := 1 g(arity) arity × ref title               refs-only
         | 0 g(arity) arity × (ref value) title       tuple-bearing: arity is 1 or more
ref     := a fixed field of width refwidth(size of the table): an index into the table
value   := g(kind) magnitude
             kind 0, an integer   g(2i) when i ≥ 0, else g(-2i - 1)       MSS v3 §4
             kind 1, text         text
             kind 2, a boolean    g(0) false · g(1) true                  MSS v3 §4
text    := g(length in bytes) then the bytes          UTF-8
title   := 0 | 1 text
```

**The table.** A datum's references are written as indexes into a table of addresses, as an
MSS v3 stream writes them as indexes into a layer's active set.

- `1 g(m) m × addr`: the table is written in the frame: `m` addresses in canonical order
  (ascending layer, value group, iteration), each once.
- `0`: the table is the **active set** of the datum's layer in the document the receiver
  holds: the lower datums that layer's datums reference, in canonical order (MSS v3 §3). A
  module that has defined its log relies on this: every later reading spends one bit on the
  table, and none on what a temperature is.

A frame that writes `0` is read against the document as it stands when the frame arrives.
The frame alone does not say what its indexes mean, so a decoder is handed the active set
(the vectors' `active_set`), and refuses such a frame without one.

**Values.** An integer has no upper bound and MUST NOT be rounded. A boolean is not the
integer it equals, and text that looks like a number stays text.

## 6. Answers

```
answer := ver 100 g(status)                      a status other than 0 ends here
        | ver 100 g(0) 0                         done; nothing was read
        | ver 100 g(0) 1 datum read              done; what was read

read   := profile                                after 00
        | uses object                            after 10 addr
        | uses n × object                        after 11 addr g(n - 2)
```

- What was read always writes its table: `uses` is never `0` in an answer.
- An answer never names the cursor. A read of the cursor is answered with the blank datum
  under its address (`10 addr`), which tells the asker where the cursor is.
- Which call an answer belongs to is the transport's to say (§12).

| Status | Name | When |
|---:|---|---|
| 0 | done | |
| 1 | refused | The caller has no grant for this, or no call changes it (§2). |
| 2 | unknown base | The profile cites a library version the instance cannot check, or a type it does not hold ([`msl.md`](msl.md) §5, §6). |
| 3 | unknown node | The node is not in the tree, or is retired. |
| 4 | no such datum | Nothing is at that address, or the datum has no such tuple. A datum that is written references one that is not there. A datum is named at the instance or at a sandbox, which hold none. A profile is read where none is stated. |
| 5 | malformed | Not a call this receiver reads. A frame: cut short, bits left over, a reserved code, another version. JSON: anything §3 does not allow. A datum the receiver's store will not hold (§2). |
| 6 | full or occupied | A `write` names an address that holds a datum or is not the next free one, or would pass the most datums the receiver lets a document hold. An `edit` at the cursor finds no blank datum. A `delete` names datums that are not the last of their value group, or that another datum references. |
| 7 | later | Not now. The same call may be sent again. |

A status is a wire constant: one may be appended, a number is never reused. A reader that
meets a status it does not name treats the call as not done.

An instance MAY answer *refused* where another status would reveal what exists.

**A party that does not listen.** A module need not read its answers:

- An `edit` at an address says the same thing however often it is sent.
- A `write` sent again is answered *full or occupied* and changes nothing.
- An `edit` at the cursor is different: sent twice, it fills two entries. Only a party that
  reads its answers uses the cursor.

## 7. The cursor

A datum is **blank** when it is tuple-bearing and every one of its values is the empty
text. The **cursor** of a document is its first blank datum in canonical order.

It is read from the document as it stands: no party keeps a counter. A module writes its log
as a run of blank entries and then fills them in order without naming an address. When no
datum is blank, an `edit` at the cursor is answered *full or occupied*, and the module
writes its next run.

## 8. What a reader refuses

A decoder reads a frame or refuses it. It MUST NOT return a partial or guessed call.

**No frame is the beginning of another.** A frame ends exactly where its grammar ends, so a
frame cut short and a frame with bits added are both refused. A transport that loses the
tail of a frame cannot turn an edit into a shorter, valid one.

A decoder MUST refuse:

- a version other than 0, a reserved verb code, and a combination §2 marks *not a call*;
- a code or a field cut off by the end of the frame, and bits left after the frame;
- a node path that is not beneath the sandboxes branch (its first ordinal is not 4), that is
  the branch by itself, or that runs past a version; a relayed actor that is the instance
  itself or a version node;
- a cite that does not name a version;
- a written table that is out of canonical order, names an address twice, or names a datum
  that is not in a lower layer than the datum's own;
- a reference past the end of its table; a tuple-bearing datum with no tuples;
- a run that reaches past the last iteration a frame can name, 2^32;
- a value kind other than 0, 1 and 2; a boolean other than 0 and 1; text that is not UTF-8;
- an answer that carries what was read after a status other than 0, that names the cursor,
  or whose `uses` is `0`.

Limits, so that a forged count costs a reader nothing:

- No gamma-coded field holds a value above 2^32 − 1, except an integer value.
- A count is believed only as far as the frame can hold what it promises.
- A frame names at most 65,535 references and tuples in all; a table holds at most 65,535
  addresses; a tuple index is at most 65,534.

Every entry under `refused` in [`vectors/frames.json`](vectors/frames.json) is one of these.

## 9. Bytes: the packed form

On a transport that carries bytes, a frame is the MSS packed form
([`../mss/v4-transport.md`](../mss/v4-transport.md) §6): the frame with a `1` bit put in
front, read as an unsigned big-endian integer, in `⌈(N + 1) / 8⌉` bytes for `N` bits.

- The leading `1` makes the bit count exact, so no length field is needed.
- Where a transport's unit is longer than the frame, zero bytes go in front, and a receiver
  ignores them.
- Bytes that hold no `1` are refused.

A module can build a frame of up to 63 bits in one 64-bit register: start at 1, and for
each bit shift left and add it. The eight bytes of a classic CAN frame hold such a frame.

## 10. What differs from an MSS v3 stream

A frame is not a second format beside MSS. It is the same datum, written for a receiver that
already holds the layers below it. Three things differ:

1. **The lower layers are cited, not carried.** A v3 stream carries its closure down to the
   rudiments. A frame's references are indexes into the active set of a document the
   receiver holds, and those are places in the cited library ([`msl.md`](msl.md)).
2. **The active set is a list, not a bitmap.** v3 marks, in a bitmap over every lower datum,
   which ones a layer uses: right for a closure of tens. Over a library of hundreds, a
   module names the two or three it uses, and names them once.
3. **Text is its bytes.** A v3 text magnitude is a gamma-coded integer, about twice the
   text's size. A frame writes the length and the bytes, as a v4 string table does.

MPI is also not how a whole document travels (that is still a document, v4), and it is not
a session: nothing is remembered between frames but what is stored.

## 11. A worked example: a thermometer

A home instance seats a thermostat at its climate sandbox, `1-4-5` (a manager), and a
thermometer under it, at `1-4-5-3` (a module). The library is the one of
[`msl.md`](msl.md) §4, in which a time stamp is at `3-1-1` and a temperature at `3-1-2`.
Every number here is invented.

In its whole life the thermometer says its profile once, defines its log once a month, and
then sends readings:

| Frame | What it says | Bits | Bytes | Packed |
|---|---|---:|---:|---|
| `profile` | Who I am, and which library version I speak. | 206 | 26 | `6405b4c22063f948add1b876b0150c746865726d6f6d65746572` |
| `define-log` | My log: 4,320 entries of (stamp, temperature) from `4-2-1`, all empty. | 81 | 11 | `03265700086fd91489196a` |
| `reading-at-cursor` | A reading, stamp and temperature, into the first blank entry. | 99 | 13 | `0d0c68000006c45f870001ca0e` |
| `reading-at-address` | The same reading at a named entry. | 130 | 17 | `0688ac00438468000006c45f870001ca0e` |
| `temperature-at-address` | The temperature alone, at a named entry. | 75 | 10 | `0d11580087028000e507` |
| `temperature-at-cursor` | The temperature alone, into the first blank entry. | 44 | 6 | `1a128000e507` |
| `temperature-at-cursor-celsius` | The same, as hundredths of a degree Celsius. | 38 | 5 | `684a001217` |
| `relayed` | The thermostat sends the thermometer's reading for it. | 93 | 12 | `35210ad1580087028000e507` |
| `status-0` | The instance answers: done. | 6 | 1 | `72` |
| `status-1` | The instance answers: refused. | 7 | 1 | `e2` |

The four frames that carry the temperature alone leave the entry's stamp empty, and nothing
in v0 fills it. A module with a clock sends both values (the two `reading-…` frames). What an
instance does for a module without one is not specified (§14).

`temperature-at-cursor`, field by field:

<!-- fields: temperature-at-cursor -->
```
1                                 version 0
010                               verb: edit
0                                 actor: the sender
0                                 node: the actor's own
01                                datum: the cursor
0                                 form: one tuple
010                               tuple 1 (the second: the temperature)
1                                 kind 0: an integer
0000000000000001110010100000111   29315, as g(58630): 293.15 K in hundredths
```

`python -m micyte.core.mpi demo --fields` prints every frame of the table this way, and
[`vectors/frames.json`](vectors/frames.json) holds each one with its fields.

**Control goes down the same way.** A report is a module's `edit`, upward. What a party is
told to do is a datum too: a thermostat's setpoint is a row in a document of its sandbox
(here the source `1-4-5-1`). The instance's page edits that row as the instance (the vector
`setpoint`); the instance stores it and passes the same `edit` on to the party seated
there, over whatever transport binds them (§12). A party that cannot be sent to asks
instead, with a `read`. The stored document is then always what both sides mean, and a
party that was off catches up with one `read`.

## 12. Transports

A frame does not know what carries it. v0 specifies no transport binding. A binding MUST say:

1. **who the sender is**, and how that is proved (a session, a contract, a seat's key);
2. **which answer belongs to which call**;
3. **how a frame longer than its unit is carried** (a 26-byte profile on an 8-byte bus);
4. on a bus with no keys (CAN, bare serial), that **the manager fronting the bus is the
   proven sender**: it is seated and keyed, it relays its modules' calls with the actor
   field, and the receiver accepts an actor only below it.

The package's local host carries calls over HTTP on one machine. Its sender is proved by a
token issued to the seat, or by the seat's own key; an answer is the response to its
request; a frame is one request body, so none is longer than its unit
([`docs/wiki/94-the-local-network.md`](../../wiki/94-the-local-network.md)). That is one
host's binding. It is not part of v0, and another host need not offer it.

**A seat's own key** (`micyte/core/mpi/seat_proof.py`). It is the method instances use with
each other, with the seat's `lcl_id` in place of an msn: the seat signs each call with an
Ed25519 key, and the host checks the signature against the public half it admitted for that
seat, never against a key the call carries. The seat signs seven lines: the scheme
(`micyte.mpi.seat.v1`), the door's id (a random value the host mints and tells the seat
with its key), the seat's node, the key's generation, a counter, the content type and the
SHA-256 of the body. The request carries them as
`Authorization: MPI-Seat seat=<node>, gen=<n>, n=<counter>, sig=<base64url>`. A host MUST
refuse a counter that is not above every counter it has accepted from that seat, and MUST
record it before the call is performed; a counter is used rather than a clock because a
device may have none and a manager may forward a queue of calls late. Admitting a key again
is a new generation, the earlier key stops at once, and a generation is never given twice
at one door. A host that cannot check a signature MUST refuse a signed call, and SHOULD say
that it cannot check rather than that the signature is wrong.

A signed call can travel by way of a manager (`micyte/adapters/manager`). The manager takes
the calls of modules seated below it, keeps them, and passes each one to the instance
exactly as it was signed. It answers *later* (§6) while the instance cannot be reached, and
gives the instance's own answer to a module that sends the same call again. The instance
checks every signature itself, so a manager is never trusted for who sent a call. Because a
module's counters must arrive in the order they were signed, a manager forwards in the
order it took the calls and skips none.

The package ships a second binding, for a channel anybody may read
(`micyte/adapters/mpi_open`). Its sender is one seat: the party the instance seated in the
channel's sandbox to stand for the public. The host names that seat and no request can, so
nothing is proved because nothing is claimed. It is the bus with no keys of 4, with the host
as the proven sender, and what crosses it is bounded to match: the seat reads the files its
sandbox has offered and nothing else, and every verb but `read` is refused before the door
is asked. An answer is the response to its request, and a frame is one request body. It too
is one host's binding and not part of v0.

A host that accepts calls from beyond itself MUST NOT do so until the sender is seated
([`system-tree.md`](system-tree.md) §7).

## 13. The version, and what does not change

The version is the first code of every frame. A reader refuses a version it does not read.
Verb codes, the `datum` codes, value kinds and statuses are wire constants: a new one may be
appended, a number is never reused.

MPI is the engine's side of an instance: it changes rarely. What draws a document (the
document types an app reads, the UI surface it is made for) changes more often and is
versioned separately, in each app's one version file (`micyte/ui/app_version.py`), beside
the engine version the app was built for.

## 14. Not in v0

- A run whose entries differ by a step (a stamp every ten minutes written when the log is
  defined), which would let a module with no clock send the temperature alone.
- A `read` of more than a run: a whole layer, a range across value groups.
- An `edit` of a run.
- A code for a named action that is none of the four verbs.
- A call that mints a node or seats a party. The instance does both
  ([`system-tree.md`](system-tree.md) §7).
- A call at a node of the instance's tree that is not beneath its sandboxes branch
  ([`system-tree.md`](system-tree.md) §1). A device's node is one
  ([`hardware-tree.md`](hardware-tree.md) §11).
- A call that fixes a version, and a `read` of a version the instance no longer holds
  ([`system-tree.md`](system-tree.md) §5).
- A call that adds to a sandbox's anchor: a party that defines a unit of its own.
- Any transport binding (§12).
