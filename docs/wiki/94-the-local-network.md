# 94 — The local network: seats, and the call door

> Status: how-to
>
> [← Overview](00-overview-and-glossary.md) · [Running the shell on your own machine](83-running-the-shell-locally.md) · [The standard](../standards/mpi/README.md)

An instance on your own machine can take calls from other things on that machine: a script,
a simulator, later a device on a wire. Each one is **seated** at a place in the instance's
own tree, calls **as itself**, and writes only what its seat allows. The call is MPI
([`docs/standards/mpi/`](../standards/mpi/README.md)): one small message that says who,
which verb, where and what.

This page makes a store, seats two parties, opens the door and lets a simulated thermometer
fill its log. Everything runs on one machine, with no network and no account.

## The whole thing in seven commands

```bash
pip install "./micyte-<version>-py3-none-any.whl[ui]"   # the wheel of the latest release; not on PyPI yet
python -m micyte.ui init  --db home.sqlite3 --title Home --draft-base
python -m micyte.ui enrol --db home.sqlite3 --sandbox climate --title Thermostat --manager --card thermostat.card
python -m micyte.ui enrol --db home.sqlite3 --sandbox climate --title "Hall thermometer" --card thermometer.card
python -m micyte.ui serve --db home.sqlite3 --door            # leave this one running
python -m micyte.adapters.mpi_http.sim --card thermometer.card --title "Hall thermometer" --start 1796774400
python -m micyte.ui seats --db home.sqlite3
```

The simulator prints each frame as the bytes it sent, and the answer. A reading is fifteen
bytes: a moment and a temperature, and no address.

```
profile                  25 B  0642522c03409b061148616c6c20746865726d6f6d65746572                        0 done
define-log               13 B  c995c0021bf64404922025996a                                                0 done
read-cursor               2 B  0181                                                                      0 done
reading-at-cursor        15 B  03431a0000000358c4d0070001ca0e                                            0 done
reading-at-cursor        15 B  03431a0000000358c4e2c70001cad2                                            0 done
  (four more readings)
read-back                 3 B  1832ba                                                                    0 done
                       4-2-1: moment 1796774400, 293.15 K
                       4-2-2: moment 1796775000, 293.64 K
                       4-2-3: moment 1796775600, 294.08 K
```

and `seats` says where that left things:

```
1         instance  Home
1-4-3     manager   Thermostat  (climate): has a card; no profile yet
1-4-3-1   module    Hall thermometer  (climate/hall_thermometer): has a card; profile stated; 6 of 4,320 entries filled
```

Every address under the instance begins `1-4`: the branch of the instance's tree that holds
its sandboxes. `1-4-3` is the `climate` sandbox, and `1-4-3-1` is the first document in it
that was given an address.

## On the page

`serve` draws the same thing in a browser. Open `http://127.0.0.1:6200/`: above the tools
is the instance's own tree, one line a node, with its address, what it names in the store,
who is seated there and how full a module's document is.

A source's address is a link. `1-4-3-1` opens the thermometer's log as a table: a column for
each field its entries name (`instant`, shown as a UTC time, and `temperature`, the stored
number), a line for each filled entry, and the tally `6 of 4,320 entries filled`. Blank
entries are counted and not listed. A table lists at most the last 500 filled entries and
says so when it leaves earlier ones out. Reload the page to see new readings.

Every document that has an address draws this way: `1-4-2-1` is the base the store was
made from, listed group by group. The page reads what each datum references, so it needs no
description of the document kept beside it. A datum that is not an entry (one that only
refers to lower datums, or a row no call can say) is listed in a table of its own.

A sandbox's address is a link too. `1-4-3` opens the sandbox's node: its lines of the tree,
then every document the sandbox holds, each by its title where it has one. A document with
an address opens there. Any other opens from the sandbox's node, by the name it is stored
under (`?node=1-4-3&held=<name>`), and is read the same way: the sandbox's anchor, its tree,
and a document you make on its graph, which has no node in the instance's tree and needs
none, because nothing outside its sandbox names it
([`system-tree.md`](../standards/mpi/system-tree.md) §4).

A sandbox is called what its node is titled. That title follows the name the sandbox gives
itself, so the first page and the sandbox's own tree call it the same thing. Whoever is
seated at it is named in the **Seat** column: `manager (Thermostat)`.

A sandbox's name, in the **Stored as** column, opens that sandbox's own tree. The instance's
tree is one of them: `system` opens it, and the `sandboxes` branch there holds the nodes
this page lists. Reading the store needs neither `--door` nor the key below.

## Editing on one machine

The page also edits the store, as the instance. When `serve` starts it prints a key, once:

```
MiCyte shell over home.sqlite3 at http://127.0.0.1:6200/
  to edit it, open  http://127.0.0.1:6200/edit  and give this key as the password (any user name):
  <the key>
```

Open `/edit`. The browser asks for a user name and a password: the password is the key, and
the user name is not read. The browser keeps the key for this address while it stays open,
and `/edit` shows the same page as before, now with its controls answered. The key lasts as
long as `serve` runs; the next run makes another, and the one before stops working.

Open a sandbox's tree: on the first page, a sandbox's name (in the **Stored as** column)
opens it in the LCL Editor, at `/portal/compendium?tool=lcl_editor&sandbox_filter=climate`.
Its controls post these actions, and each is answered:

| On the page | The action |
|---|---|
| the branch button above the graph | `define_root_type`: a branch at the top of `objects` |
| a node's name, on its card | `rename_node` |
| **Child**, **Above** | `define_type`, `insert_node` |
| **Move** | `move_node`, saying what happens to the nodes below it |
| **Delete** | `delete_node`, once the node's name is typed |
| the document button, **Document**, **New beneath** | `create_document` |
| **Attach**, **Detach** | `attach_document`, `detach_document` |
| the glyph picker | `set_node_icon` |
| **Declare record type**, and its records | `define_record_type`, `delete_type`, `create_instance`, `save_instance`, `delete_instance` |
| a kept file | `file_artifact` |
| a writing's **Save** | `save_note`, `save_node_note` (see below) |

A card offers what the action behind it would do, and nothing it would refuse. **Child**
is offered where the tree takes one: under `classes`, under `objects`, and under a branch of
your own. **Above** is offered on a node of your own arranging, and **Move** where there is
somewhere else the node can go. A node that lists things of one kind (the glyphs, the
documents, the kinds of document) is filled through its own control, and an action that
asks for a child there is answered with a sentence that says where such a node goes.

A name that is not renamed reads as text on its card and takes no typing. The nodes a tree
is made with (its root, `meta`, `classes`, `objects`, and the ones beneath `meta`) are found
by their names, so theirs are not. In the `system` tree the `sandboxes` branch and
everything beneath it is the instance's to mint: a card there offers none of the actions
above, and its name is the instance's to give. An action posted for such a node all the
same is answered with one sentence: an address on that branch is kept for good.

A card's **Open** leads to the document on the instance's page, as above.

Each is decided where a call is decided (`micyte.engine.calls.act`). The instance holds the
first seat, so it may make every one of them in any of its sandboxes; the tool that names an
action says what kind of document it writes, and that is what the instance's grants are read
against. The page posts each one as JSON to `/portal/api/v2/<family>/<action>`, and
`micyte.engine.actions` is the table of what is performed and how a posted body becomes the
verb's arguments. A hosting service that serves the same page performs from the same table,
behind a gate of its own, so a body is read one way wherever the page is served. A seated
party does not make these: its grants are for its own node's documents, through MPI.

Without the key the page still draws everything, and each action is answered with a
sentence saying why not, in the dialog that asked. A request from another machine, through a
proxy, under a name that is not this machine's, or from a page of another origin is refused
before the key is looked at, whatever address `serve` is bound to. A seat's token is not the
key, and the key is not a seat's token.

Bound to the loopback address (the default), the page is not even read under a name that is
not this machine's: a site that points a name of its own at 127.0.0.1 is answered nothing.
Bound wider (`--host`), the page is read by whoever can reach the port, and still edited from
this machine only. An app drawn in a frame (see `docs/wiki/84-the-app-frame.md`) writes
nothing here: a hosting service judges what an app may write by what the instance configured
it for, and this host keeps no such configuration.

## What `init` makes

A new SQLite file that holds one instance and nothing else:

| Node | What it is |
|---|---|
| `1` | the instance |
| `1-4` | the branch that holds its sandboxes; it names none itself |
| `1-4-1` | its `system` sandbox |
| `1-4-2` | its `library` sandbox |
| `1-4-2-1` | the base itself |
| `1-4-2-1-1` | the version of the base this package ships, with its hash |

These are addresses of the instance's own tree
([`system-tree.md`](../standards/mpi/system-tree.md)). The instance mints them, and an
ordinal is never used twice.

**The instance's tree is the `system` sandbox's local domain.** Every sandbox keeps a tree
of its own; the `system` sandbox's has one branch more, `1-4`, and what the instance has
given an address is a node beneath it. The other sandboxes are nodes there, and each keeps
its own tree as it is.

**A sandbox is born with two documents.** The first is its anchor. The second is its
**local domain**: the tree its documents are organized in, with a branch for the glyphs a
node can wear, one for the kinds of document, and one for the classes its tools read.
`init` gives them to `system`, and `enrol` gives them to each sandbox it makes, in the same
write as the sandbox. The anchor denotes exactly the nodes the tree holds, and the two
change together. `system` keeps a third, `seats`: who is seated at which node.

A document has an address in the instance's tree once something outside its sandbox names
it. `enrol` gives a module's document one, so the first module's document is its sandbox's
first source, `1-4-s-1`. A sandbox's anchor and its own tree are listed by the sandbox and
have no node there.

The `library` sandbox holds no tree. Its anchor is the base itself, filed under the base's
own hash, and an anchor that denoted a tree would be another document under another hash.

A new store has no glyph library, so a tree's glyph slots are there with no drawing behind
them. In a store that has one (a sandbox named `glyph`), a new sandbox is also given a copy
of each drawing.

- **The store is yours alone.** The file is made readable by its owner only.
- **It has no msn.** No registrar has placed it, so its documents are filed under an
  address no registrar can mint (ten zeros). On its own machine it never needs one.
- **It is keyed by content.** A document's id ends in the hash of its rows, so the library
  is filed under the same hash a party cites. The commands on this page set that up
  themselves. A program of your own that opens the store to write runs with
  `MOS_CANONICAL_HASH=mss_binary_v4`.
- **The base is a draft.** The table of base datums (`micyte/core/msl/base.json`) is
  version 0 and may still change, so `init` refuses without `--draft-base`, and a store
  made this way is for trying things out. When the table is published, a store is made
  without the flag and its addresses are kept for good
  ([`msl.md`](../standards/mpi/msl.md) §2).
- **A store belongs to the draft it was made from.** Each anchor records which base it was
  made from. After the package's draft changes, `serve`, `enrol`, `card` and `seats` say
  that the store was made from another version of the base, and a call to it is answered
  *unknown base*. Make a new store; nothing in the old one is read under the new table.

`init` never opens a file that is already there.

## Seats

`enrol` seats a party and writes its **seat card**:

| | A manager (`--manager`) | A module |
|---|---|---|
| Sits at | the sandbox, `1-4-s` | a document of its own in the sandbox, `1-4-s-r` |
| For | something that runs the sandbox: a controller such as a thermostat | something with one document: a thermometer and its log |
| By default it may | read, write, edit and delete in the documents of its sandbox; state its own profile; change the profile of a module below it, and retire it; send a module's call for it | read, write, edit and delete in its own document; state its own profile |

The sandbox is made when the first party is enrolled into it. A sandbox has one manager. A
module's document is named from its title, or with `--name`. Four names are every
sandbox's own (`anchor`, `anthology`, `lcl_domain`, `lcl`), so a module's document is not
given one. A sandbox is not named `glyph` or `archetype`: a store reads a sandbox of either
name as a library that every new tree is made from.

**The card is the seat.** It is a small JSON file that holds the party's node, its token and
the library version it cites. Whoever holds the file calls as that seat, so it is written
for its owner alone and never over a file that is already there. The instance keeps only a
hash of the token, in `<store>.seats.json` beside the store.

**A card that signs.** With `--signed`, `enrol` and `card` write a card that holds a key of
the seat's own instead of a token. The seat signs each call with it, and the door checks the
signature against the public half, which is all the instance keeps. A signature covers the
call's bytes, this door and a counter that only rises, so a call that is copied, changed or
sent again proves nothing. It needs the wheel installed with its `keys` extra on both sides; without it
`serve --door` says so and refuses signed calls, and token cards still work. A seats file
put back from a backup remembers only the counters it had then, so write each signed seat a
new card after putting one back.

- `python -m micyte.ui card --db home.sqlite3 --node 1-4-3-1 --card new.card` writes a new
  card for a seat that is already there. The old card stops working, whether it held a
  token or a key.
- `python -m micyte.ui seats --db home.sqlite3` lists every seat: its node, whether it has
  a card and a profile, and how many entries of a module's document are filled.
- **Devices**, on the page, lists the same seats as a table: each manager and module, what
  it is, where it sits, and what it last said. What a module last said is the newest
  filled entry of its document: the one with the latest moment when its entries carry one,
  else the last it filled. A hosted instance shows Devices as the chip on Home, joined to
  Ports, and as a tile among the instruments on Apps. Pressing the chip draws each manager
  with the modules it manages, and a module's disc opens what it last said.
- `python -m micyte.ui fix --db home.sqlite3 --node 1-4-3-1` cuts a version of the document
  at that node: a new node beneath it (`1-4-3-1-1`) that carries the document's hash as it
  stands, which is what another party cites or takes. Run again before the document
  changes, it says there is nothing to fix.

Nothing calls until it is seated, and no call seats anything: the person at the instance
does, with `enrol`.

## The door

`serve --door` answers calls at `POST /__instance/mpi`, on the loopback address only. It
refuses to start with `--host` set to anything wider.

| The request | |
|---|---|
| `Authorization: Bearer <token>` | the token from the seat card |
| `Authorization: MPI-Seat seat=…, gen=…, n=…, sig=…` | the call signed with the key from a signed card ([`frame.md`](../standards/mpi/frame.md) §12) |
| `Content-Type: application/json` | the call in its JSON spelling; the answer is JSON |
| `Content-Type: application/octet-stream` | a packed frame; the answer is a packed frame |

| HTTP status | When |
|---|---|
| 200 | The call reached the door. The body is the MPI answer, and its status says what happened ([`frame.md`](../standards/mpi/frame.md) §6): `0` done, `1` refused, and so on. |
| 401 | The request proves no seat. No call is read. |
| 503 | A signed call, and this host cannot check a signature (`micyte[keys]` is not installed). |
| 403 | It did not come straight from this machine: another address, a proxy in between, a `Host` that is not `localhost` or a loopback address, or a web page of another origin. |
| 411, 413 | It states no length, or is longer than 64 KiB. |
| 415 | Another content type. |

The door tells this machine from another by where a request comes from, so leave it on the
loopback address with nothing in front of it. A request that a proxy passed on is refused.

From a script, with the package's own client:

```python
from micyte.adapters.mpi_http.card import card_authorizer, credential, read_card
from micyte.adapters.mpi_http.client import Client
from micyte.core.mpi import Call, Target

card = read_card("thermometer.card")
client = Client("http://127.0.0.1:6200", credential(card),
                authorize=card_authorizer(card, {"read"}))
print(client.call(Call("read", Target(None, "cursor"))))      # the first blank entry
```

`credential(card)` is the card's token, or a signer made from its key. The client sends it
to this machine and nowhere else: it refuses a URL that names another host, uses no proxy,
and follows no redirect. `authorize` is asked before each
send, with the call's verb; here the script is allowed to read and nothing else, so a
`write` from it is refused before it leaves the process.

The door decides every call in the same five steps
([`micyte/engine/calls.py`](../../micyte/engine/calls.py)): the sender is seated; the actor
is the sender or a party below it; the node is there; the gate grants it
(`micyte.ports.datum_write_policy`, the gate every other writer asks); then the verb is
performed, and what changed is written in one transaction. A call that fails a step changes
nothing.

**What no grant reaches.** Five things are the same for every caller, the instance included:

- a party does not retire itself, and the instance is not retired;
- a version is only read;
- a sandbox's anchor is only read;
- a sandbox's local domain is only read. A row written into it by a call would be a node
  its anchor does not denote. The instance's own tree is one of these: it changes through
  `enrol`, and when a node is retired;
- the document that keeps the seats is only read. It changes through `enrol`, and when a
  party states its profile or is retired.

And the node of a document that is only read is not retired by a call: a sandbox's anchor
and its local domain, the document that keeps the seats, the base, or a version of one of
them. Nor is the `system` sandbox's own node, `1-4-1`.

A file a sandbox keeps is read at the door as any document is: its size, then its octets a
piece a datum (`docs/standards/mpi/frame.md` §2). It is only read.
[93](93-the-marketplace.md) says how an app's archive is offered at an address and taken
through this door, and how a channel anybody may read is one more seat at it: the public's,
which reads what its sandbox has offered and nothing else.

## The instance itself

The instance has no card. Whoever holds the store calls as the instance, in process, and
makes the page's actions the same way
(`engine.act("rename_node", {"sandbox_id": "climate", "node": "1-3-1", "label": "Upstairs"},
sender=Sender((1,)), grants=LocalDoor.grants)`):

```python
from micyte.adapters.local_policy import LocalDoor
from micyte.core.mpi import Call, Target
from micyte.engine import Engine
from micyte.engine.calls import Sender

engine = Engine.open("home.sqlite3")
answer = engine.call(Call("read", Target((1, 4, 3, 1), "cursor")),
                     sender=Sender((1,)), grants=LocalDoor.grants)
```

`sender` is who the caller was proved to be. A host passes it from its transport and never
from the call. `grants` is the host's: `LocalDoor.grants` is the standard's default for
each seat, and a host with its own policy passes its own.

## The manager

A module need not reach the instance itself. Its **manager** can stand between them: a
process that takes its modules' calls, keeps them, and sends them on to the instance when
it can.

```
python -m micyte.ui enrol --db home.sqlite3 --sandbox climate --title Hall --card hall.card --signed
python -m micyte.adapters.manager --card thermostat.card --to http://127.0.0.1:6200
python -m micyte.adapters.mpi_http.sim --card hall.card --url http://127.0.0.1:6300
```

- **It takes signed calls only**, from modules seated in its own sandbox. It does not check
  the signature: the instance does, against the key it admitted, so the manager cannot say
  a call came from someone it did not.
- **It keeps them in order**, in a file beside its card (`thermostat.card.queue.sqlite3`)
  that only its owner can read. They survive a restart. When the queue is full (100,000
  calls or 64 MiB), a new call is answered *later* and not kept.
- **It answers each module.** When the instance takes the call straight away, the module
  is given the instance's answer. Otherwise it is answered *later* (status 7), and the call
  is kept. Sent again, the same call is not kept twice: it is answered *later* until the
  instance has answered it, then with the instance's answer.
- **It forwards each call exactly as the module signed it**, in the order it took them,
  and skips none. A call the instance answers is done, and so is one the instance would not
  believe. When the instance cannot be reached, answers 503 or says *later*, the manager
  stops there and tries again after a wait that grows to a minute.
- **Each send is asked about first**, as the client's are. The manager's card says it may
  send the four verbs over MPI for its modules.

It listens on this machine only, at the same route as the instance, so a module does not
know which of the two it reaches. A manager for devices on a wire is the principal node of
a bus ([94a](94a-a-principal-node-on-a-raspberry-pi.md)). A manager on a network or a
radio is not built yet.

## The simulator

`python -m micyte.adapters.mpi_http.sim --card <card>` says what a module says in its whole
life: its profile, a log of blank entries (a moment and a temperature each), then readings
into the first blank entry. It refuses a card that cites another base than the one it
ships, because it would name the wrong fields.

| Option | |
|---|---|
| `--url` | the host, or a manager; default `http://127.0.0.1:6200` |
| `--title` | what the party calls itself in its profile |
| `--entries` | blank entries in the log; default 4,320, a month at one every ten minutes |
| `--readings` | how many readings to send; default 6 |
| `--start`, `--step` | the first reading's moment (seconds since 1970, UTC) and the seconds between readings |
| `--json` | send the JSON spelling instead of frames |

Run it again and it carries on where the log stands: the profile is stated again, the log
is already there, and the readings go into the next blank entries.

## What is not here yet

- **The page draws a document as tables and nothing more.** There is no chart, and a
  temperature is the stored number (hundredths of a kelvin).
- **A writing is not saved on a store made by `init`.** A node's writing is a document of an
  archetype the store does not hold yet, and the page says so ("this store has no text_note
  archetype; mint the library first"); nothing on one machine can mint that library yet.
- **A card's View draws nothing here.** **View** shows a document in its card as the thing
  its archetype says it is, through a reader a hosting portal serves and this host does
  not. **Open** reads the same document on the instance's page.
- **One machine.** The door and the manager listen on this machine only. A device on a
  wired bus reaches the instance through the bus's principal node
  ([94a](94a-a-principal-node-on-a-raspberry-pi.md)), which runs on the instance's machine
  for that reason. A seat's key is how a device on a radio or another machine will prove
  itself through its manager. A manager that a device can reach over a network, and a
  door beyond this machine, are not built.
- **No call makes a sandbox, a document or a seat.** `enrol` does.
- **A document holds at most 65,535 datums** through the door.
- **A row another tool wrote in a shape no call can say** is left as it is: a call does not
  read it, and nothing is written to or deleted from the value group it is in.
- **A write re-keys the document**, because the store is keyed by content. With the
  pure-Python codec, an edit of a 4,320-entry log takes about a third of a second.
- **An instance made before there was a tree keeps none until it begins.** A store made by
  `init` keeps one from its first write. An instance that already holds sandboxes begins
  with one write, which plants the branch, numbers each sandbox and seats the instance
  (`micyte.engine.provision.begin_keeping`;
  [`system-tree.md`](../standards/mpi/system-tree.md) §4). The package ships that as a
  verb and as no command: a host that holds such instances runs it with a script of its
  own, which shows what would be written, writes, and reads each tree back. Until it has,
  such an instance is addressed by name, as before.
