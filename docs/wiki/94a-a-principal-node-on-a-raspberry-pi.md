# 94a — A principal node on a Raspberry Pi 4

> Status: how-to
>
> [← Overview](00-overview-and-glossary.md) · [The local network: seats, and the call door](94-the-local-network.md) · [The bus's standard](https://github.com/MiCyte/Hardware/blob/main/hyphae-bus.md)

An instance's machines sit on a wired chain, a **Hyphae Bus**. At its head is the
**principal node**: a small computer that answers every device on the chain, keeps what
they say through a power cut, and passes it on to the instance when the instance is
there. In the first build it is a Raspberry Pi 4 Model B.

The bus is written down in the MiCyte/Hardware repository
([`hyphae-bus.md`](https://github.com/MiCyte/Hardware/blob/main/hyphae-bus.md)), where the
boards are. This page is the principal node's software, `micyte.adapters.hbi`, and how a
person runs it.

**Read this first.** No board has been built. The software has been run against the
standard's own vectors, against boards simulated in memory, and as a process on a wire
between two virtual ports of one machine, with a simulated board at the other end
(`micyte/tests/unit/test_a_principal_node_runs_on_a_wire.py` runs this page's commands in
that order). It has never run on a Raspberry Pi or met a real board, and this page's
steps for the Pi itself have not been walked on one.

## What it does

- **It answers a device from its own copy.** A device writes to one document of the
  instance, its **home**. The node holds a copy of that document, decides each call on
  the copy the way the instance would, and answers on the bus at once, whether or not
  the instance can be reached.
- **It keeps what changed.** Each call that changed a home is kept in the node's store,
  in the order it was taken, until the instance has answered it.
- **It passes it on as itself.** The node is seated in the instance as a manager, with a
  key of its own. It sends each kept call as its own call, naming the device's home, and
  the instance checks the signature. A device's own frame never leaves the bus.
- **It believes a board by its key.** A new board says hello and shows a key. A person
  compares that key's fingerprint with the one **on the board** and gives the board its
  place. From then on a session with that board is sealed, and a unit that is not
  believed is dropped without an answer.

## On the instance: a seat for the node, a home for each device

The node is a manager, seated at a sandbox of its own. Each device's home is a document
in that sandbox. These are the commands of [page 94](94-the-local-network.md):

```bash
python -m micyte.ui enrol --db home.sqlite3 --sandbox workshop --title "Bus" --manager --signed --card bus.card
python -m micyte.ui enrol --db home.sqlite3 --sandbox workshop --title "Ender 3" --card ender.card
python -m micyte.ui seats --db home.sqlite3
```

`seats` prints the two addresses, for example `1-4-3` for the node's seat and `1-4-3-1`
for the printer's document. The second is the printer's home. `bus.card` holds the node's
key and goes to the node. `ender.card` is not used by anything here: the printer never
calls the instance itself. Delete it.

Then write the copy of the home that the node will hold:

```bash
python -m micyte.adapters.hbi home --instance home.sqlite3 --node 1-4-3-1 --out ender.home.json
```

## On the node: a store, and the bus port

```bash
pip install "./micyte-<version>-py3-none-any.whl[keys]"   # 0.8.0 or later, from micyte.com/get; not on PyPI yet
python -m micyte.adapters.hbi init --store /var/lib/micyte-node/node.sqlite3 --node 1-5-1
python -m micyte.adapters.hbi address --store /var/lib/micyte-node/node.sqlite3
```

`init` makes the node's store: one file, for its owner alone, holding a new bus key.
Whoever holds that file can speak as the principal node to every board of the bus, so it
is kept like a key. `--node` is the bus's place in the instance's tree, `1-5-n`.

`address` prints the Ethernet address the bus port must answer at, for example
`02:2c:00:00:00:00`. The Pi's one wired port is the bus port and carries no internet
protocol. Set its address and bring it up:

```bash
ip link set dev eth0 down
ip link set dev eth0 address 02:2c:00:00:00:00
ip link set dev eth0 up
```

The node checks the port and refuses to start on one that answers at another address. It
never changes a port itself. It also needs the operating system to leave that port alone:
no address by DHCP, no router discovery. How that is said depends on what manages the
Pi's network, and is not written here because it has not been tried on one.

Then run it:

```bash
python -m micyte.adapters.hbi run --store /var/lib/micyte-node/node.sqlite3 --interface eth0 --card bus.card
```

The one right it needs beyond an ordinary user's is to open a packet socket
(`CAP_NET_RAW`). As a service:

```ini
[Unit]
Description=MiCyte principal node (Hyphae Bus)

[Service]
User=micyte-node
StateDirectory=micyte-node
StateDirectoryMode=0700
ExecStartPre=+/usr/sbin/ip link set dev eth0 down
ExecStartPre=+/usr/sbin/ip link set dev eth0 address 02:2c:00:00:00:00
ExecStartPre=+/usr/sbin/ip link set dev eth0 up
ExecStart=/opt/micyte/bin/python -m micyte.adapters.hbi run --store /var/lib/micyte-node/node.sqlite3 --interface eth0 --card /var/lib/micyte-node/bus.card
AmbientCapabilities=CAP_NET_RAW
CapabilityBoundingSet=CAP_NET_RAW
NoNewPrivileges=yes
Restart=always
RestartSec=2

[Install]
WantedBy=multi-user.target
```

Each start is counted in the store before anything is sent, so a board can tell that its
principal node has started again and joins again.

A port that goes down for a while does not stop the node: it says so (`show`, below) and
goes on when the port is back. A port that is taken away does stop it, with a line that
says so, and the service starts it again.

## Placing a board

A board with no place says hello every five seconds.

```bash
python -m micyte.adapters.hbi waiting --store /var/lib/micyte-node/node.sqlite3
```

```
e66138a1b2c3d4e5  fab-mod   firmware 1.0.0  behind 02:2e:00:00:00:00  fingerprint 06fc-f955-5407-111b
```

**Read the fingerprint on the board itself** and compare. A hello can be sent by
anything on the wire; the fingerprint is how a person knows which key is the board's.
Then give it its place, its home, and the copy of that home:

```bash
python -m micyte.adapters.hbi place --store /var/lib/micyte-node/node.sqlite3 \
    --serial e66138a1b2c3d4e5 --fingerprint 06fc-f955-5407-111b \
    --node 1-5-1-1-1 --home 1-4-3-1 --copy ender.home.json
```

`place`, `retire`, `home --copy`, `aside` and `file` leave an order in the store and wait
for the running node to perform it, because one process speaks on the bus. The command
prints what the node said.

`show` prints what the node holds:

```
the principal node at 1-5-1, 02:2c:00:00:00:00; started 3 time(s)
1 board(s) with a place
  1-5-1-1-1    02:2f:00:00:00:00  e66138a1b2c3d4e5  fab-mod  1-4-3-1    in session
  home 1-4-3-1: 4320 rows, 12 call(s) kept
12 call(s) kept for the instance; not reached: http://127.0.0.1:6200/__instance/mpi: [Errno 111] Connection refused
```

The last line says why the instance is not being reached, when it is not. When a step
could not be finished (the port was down, or a frame could not be taken), one more line
says how many and the last reason, and the node goes on:

```
the bus: 1 step(s) could not be finished since the node started; the last: OSError: [Errno 100] Network is down
```

`retire --serial` takes a board's place away: the board was wiped, lost or handed on.

## A file for a device

A device fetches a file by its digest, in pieces, and checks the whole before it uses it.

```bash
python -m micyte.adapters.hbi file benchy.gcode --store /var/lib/micyte-node/node.sqlite3 --home 1-4-3-1
```

The command prints the file's SHA-256. Only the device whose home that is may fetch it.

## When the two copies are out of step

The device was answered from the node's copy before the instance saw the call. If the
instance then answers a call otherwise than its device was answered (somebody changed the
document at the instance, or took the home's seat away), the two copies no longer agree.
The node shows that home as **in fault**, stops passing its calls on, and answers its
device *later* until a person has put it right. Other homes go on.

```bash
python -m micyte.adapters.hbi aside --store /var/lib/micyte-node/node.sqlite3 --home 1-4-3-1 --out ender.aside.jsonl
python -m micyte.adapters.hbi home --instance home.sqlite3 --node 1-4-3-1 --out ender.home.2.json
python -m micyte.adapters.hbi home --store /var/lib/micyte-node/node.sqlite3 --copy ender.home.2.json
```

`aside` writes the calls kept for that home to a file, one a line, and takes them out of
the queue. A new copy is taken only when no call is kept for the home, and it clears the
fault. What the calls in the file are worth is yours to judge: the standard does not
decide it.

## What is not here yet

- **A board.** None has been built, and no firmware is written. The octets a firmware
  must give are the hardware repository's vectors, and this adapter is held to them by
  that repository's own check
  (`micyte/tests/unit/test_the_bus_adapter_gives_the_hardware_vectors.py`).
- **An instance on another machine.** The node passes its calls to an instance on the
  same machine, because the package's door answers on one machine only
  ([page 94](94-the-local-network.md), "One machine"). With no card, or with the instance
  out of reach, it keeps everything and loses nothing: up to 100,000 calls or 64 MiB, and
  past that a device is answered *full*.
- **A call down to a device.** The node can send one to a station and take its answer,
  and nothing calls that yet: how an instance is proved to its node is not written.
- **Time.** A device has no clock, and the node stamps nothing.
- **A measure on a Pi.** A call costs time in proportion to the rows its home holds,
  because the store's check reads the whole document: about 24 ms for a home of 4,320
  rows on the server this was measured on. A Pi is slower and has not been measured.
- **Changing a board's home, or moving it,** without a person at the board.

The standard's own list of what is not decided is its §19.
