# The hardware tree — a device's id is its place (draft)

An instance's own tree says where a thing is inside the instance
([`system-tree.md`](system-tree.md)). This page gives the instance's **hardware** a branch
of that tree, to any depth, so that a device's id is a path like every other id here, and so
that a junction on a wire can decide what to do with a frame by comparing bits.

**Status: a draft.** The Python reference reads and writes every id on this page
(`micyte.core.mpi.hardware`) and the vectors hold it
([`vectors/hardware.json`](vectors/hardware.json)). No store keeps the branch yet, no call
is made at one of its nodes, and no transport is specified. What is not decided is listed
in §11. An address on this page may still move.

## 1. Why a branch of its own

The system tree seats a party at a node beneath `1-4`: a manager at a sandbox, a module at
the one document it writes ([`system-tree.md`](system-tree.md) §7). That is three ranks,
and a seat's node is both who the party is and what it writes.

Hardware does not fit that:

- it nests further. A junction on a wire may have one device behind it, or several that
  act as one, or a whole network of junctions with devices behind those;
- a part of it writes nothing. A junction that only forwards has an id and no document;
- where a device is wired and what it writes are two facts. Moving a camera to another
  junction changes the first and not the second.

So a device gets a place of its own, and says separately what it writes (§3).

## 2. The tree

| Path | Names | Held by |
|---|---|---|
| `1-5` | **devices**: the instance's hardware | the system tree only |
| `1-5-n` | a **network**: one wired highway, and the manager that fronts it | |
| `1-5-n-a` | a **device** on that highway | |
| `1-5-n-a-b` | a device behind that one, and so on down | |

- **`1-5` is a fixed place**, as `1-4` is: the root's fifth child in every system tree that
  keeps hardware, labelled `devices`, because its ordinal is written into every id beneath
  it.
- **Rank is depth, and nothing else.** A device answers to the node above it. A network
  answers to the instance.
- What a path names is read from its branch and its segment count: three segments is a
  network, more is a device. There is no deepest level.
- A reader MUST refuse a path that does not begin with `1`, a path under another branch
  where a device is expected, and the branch `1-5` by itself.

A **network** is one stretch of wire that devices share, and the party that is always on
and speaks for it to the instance: its manager. An instance with one cable through the
house has one network. A workshop on its own cable is a second.

## 3. What a node carries

| Part | What it is |
|---|---|
| a title | text, as any node of a local domain has |
| a type | what kind of device it is: a document type of the library ([`msl.md`](msl.md) §6), or none |
| a home | the node beneath `1-4` that the device writes to: a source, or for a manager its sandbox. None for a device that writes nothing |

- **Who a device is and what it writes are two things.** Its id is its place in the wiring.
  Its home is where its readings go. A call from a device that names "its own node" is a
  call at its home.
- Several devices may share a home (three sensors that write one log), and a device may
  have none.
- A node carries nothing else. What a camera can do is its type's to say.

## 4. The id among instances

As for every node of the system tree: the msn, then the path without its root.

```
3-2-3-17-99-1-1-1-1-1                 an instance (its msn)
3-2-3-17-99-1-1-1-1-1-5-1             its first network                       lcl_id 1-5-1
3-2-3-17-99-1-1-1-1-1-5-1-3-2         the second device behind junction 3     lcl_id 1-5-1-3-2
```

On its own wire a device writes no msn at all. It is `1-5-1-3-2`.

## 5. The route key

A path is written in bits as `g(count)` and then `g(ordinal - 1)` for each ordinal
([`system-tree.md`](system-tree.md) §3). The **route key** of a node is the same bits
without the count and without the root:

```
key := g(ordinal - 1) for each ordinal after the root
```

| Node | Route key |
|---|---|
| `1` (the instance) | the empty string |
| `1-5-1` | `00101 1` |
| `1-5-1-3` | `00101 1 011` |
| `1-5-1-3-2` | `00101 1 011 010` |
| `1-5-1-31` | `00101 1 000011111` |

**A node's key begins with the key of every node above it, and with no other node's.** The
gamma code is prefix-free: no code is the start of another. A key is a run of whole codes,
so if one key begins another, the first is spelled out, ordinal for ordinal, at the front
of the second. `1-5-1-3` and `1-5-1-31` look alike in text and share nothing past the
network in bits.

The count is left out because it is what breaks this: a node and the node beneath it have
different counts, so their whole paths begin differently. A reader of a key needs no count.
It reads ordinals until the bits end.

## 6. What a junction does

A junction holds one thing: its own route key. For a frame addressed to a node with key
`D`, a junction with key `K` does one of three things.

| When | The frame is | The junction |
|---|---|---|
| `D` is `K` | **mine** | takes it |
| `D` begins with `K` | for a node beneath this one: **down** | sends it down its off-ramp |
| anything else | somebody else's: **pass** | forwards it along the highway |

- That is the whole decision. There is no table to keep, nothing to learn and no field to
  parse: a comparison of two bit strings, as long as the shorter of them.
- A frame for a node *above* the junction passes. It is on its way up, and the node it is
  for takes it.
- A junction MUST NOT take a frame that is not its own, and MUST NOT send down a frame
  whose key its own does not begin.

## 7. A node with nodes beneath it

What "down" means is the node's own business. The highway does not know.

- **One device.** The junction and what it carries are one node. Nothing is beneath it.
- **Several that act as one.** A wall of three screens is one node with the three beneath
  it. A frame for the wall is the wall's: it shows one picture across three. A frame for
  the second screen goes down to it.
- **A network of its own.** The junction fronts another stretch of wire. The junctions on
  that wire are the nodes beneath it, and each decides in the same way with its own,
  longer, key.

So a frame for a node that has nodes beneath it is that node's to hand down, or not. No
rule here hands it to all of them.

## 8. Minting

The rules that keep an address beneath `1-4` good keep one good here
([`system-tree.md`](system-tree.md) §4):

- **Allocated, never derived.** A new node's ordinal is one past the highest ever used
  under its parent.
- **Never reused**, and **retired, never removed.**
- **A device that is moved is a new node.** Unplugging a camera from one junction and
  wiring it behind another gives it a new id. The old node is retired. Its home does not
  change, so its log goes on.
- **What is wired beneath a moved device moves with it.** Each is somewhere else now, so
  each is a new node under the new one, minted in the order the old ones were, with the
  title, type and home it had. Retiring the old node takes what was beneath it out of use.
- **Only the instance writes beneath `1-5`.** A device does not name itself.

A low ordinal is a short code: the first child costs one bit and the next two cost three
each. An instance that numbers its busiest branches first spends the fewest bits on the
wire. Nothing requires it.

## 9. Seats

A device that calls as itself is seated at its node, as a party is seated beneath `1-4`
([`system-tree.md`](system-tree.md) §7): the seat records who it is and how its calls are
proved. Its grant is its home and its own profile, and nothing else.

A seat beneath `1-4` stays what it is. A program that writes a document, or the other side
of a sandbox kept for one counterparty, is not hardware and is seated where it was.

The reference seats no party at a device node yet (§11).

## 10. On Ethernet (draft)

A junction built around an Ethernet switch forwards by station address. The switch cannot
compare route keys, so the key is written into the address, and the switch then forwards
by this convention without knowing it.

```
station address := 02 : the route key, left-aligned in five octets, the rest zeros
group address   := 03 : the same
```

| Node | Station | Group |
|---|---|---|
| `1-5-1` | `02:2c:00:00:00:00` | `03:2c:00:00:00:00` |
| `1-5-1-3` | `02:2d:80:00:00:00` | `03:2d:80:00:00:00` |
| `1-5-1-3-2` | `02:2d:a0:00:00:00` | `03:2d:a0:00:00:00` |

- `02` marks an address its owner assigned, for one station. `03` marks one for a group.
  Neither is ever a manufacturer's address.
- The key ends where only zeros are left. A gamma code holds a one, so zeros to the end
  spell no ordinal.
- **The id stays the authority.** The address is the id in another spelling, made by rule
  in both directions. Nothing is looked up.
- The **group address** of a node is for that node and everything beneath it. A device
  takes a frame sent to a group whose key its own begins with.
- A key longer than forty bits does not fit. Such a node is reached through the nearest
  node above it whose key does: the frame is sent to that station, which sends it down
  (§6). Forty bits is seven levels of small ordinals.
- A frame of this convention MUST NOT be put on a wire shared with equipment that is not
  part of it until a frame type is assigned (§11).

## 11. Not decided

- **A store that keeps the branch**, and the command that mints a network or a device.
- **A call at a device node.** A frame names a node beneath `1-4` or the instance
  ([`frame.md`](frame.md) §4). A call an instance sends *to* a device, addressed by its
  id, is the next thing this page needs.
- **The transport.** Which frame type carries a call on Ethernet, how a sender is proved
  on a wire (a seat's own key, or the manager that fronts the wire, as
  [`frame.md`](frame.md) §12 requires a binding to say), which answer belongs to which
  call, and a frame longer than its unit. A first binding is being drafted in the
  hardware repository before it joins these pages: the **Hyphae Bus**, a chain of
  junctions on wired Ethernet, and its convention **HBI** (Hyphae Bus Interfacing),
  `hyphae-bus.md` in [MiCyte/Hardware](https://github.com/MiCyte/Hardware).
- **Bulk data.** A camera's footage is not a call. The manager says who may ask, and the
  two devices then speak to each other directly. How that is granted is not written.
- **Power, connectors and the board.** Not this standard's.

## 12. A worked example

One cable through a house. `vectors/hardware.json` holds this tree, every node's key and
addresses, and what every node does with a frame for every other.

```
1-5-1                the manager
1-5-1-1              a junction
1-5-1-1-1              a camera behind it
1-5-1-1-2              the camera's recorder
1-5-1-2              a junction: a wall of screens, addressed as one
1-5-1-2-1              a screen
1-5-1-2-2              a screen
1-5-1-2-3              a screen
1-5-1-3              a junction that fronts a network of its own
1-5-1-3-1              a junction of that network
1-5-1-3-1-1              a sensor behind it
1-5-1-3-2              another junction of it
```

The instance wants the second screen to show the camera. It addresses `1-5-1-2-2`, whose
key is `00101 1 010 010`.

1. Junction `1-5-1-1` holds `00101 1 1`. The frame's key does not begin with it: **pass**.
2. Junction `1-5-1-2` holds `00101 1 010`. The frame's key begins with it: **down**.
3. Behind it, screen `1-5-1-2-2` holds the whole key: **mine**.
4. Junction `1-5-1-3` never sees a reason to act. Had it seen the frame, `00101 1 011` does
   not begin the key: **pass**.

Three comparisons, none longer than twelve bits.
