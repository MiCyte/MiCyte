"""A Hyphae Bus, and the principal node at its head.

An instance's devices sit on a wired chain: a principal node at its head, junctions along
it, and behind a junction a device that drives one machine. The chain is a **Hyphae Bus**
and what crosses it is **HBI**. The standard is ``hyphae-bus.md`` in the MiCyte/Hardware
repository, where the boards are, and its vectors hold this adapter and a board's
firmware to the same octets.

``wire``     what crosses the bus, read and written: that repository's reference, carried
``link``     the bus port (frames of type ``88b5`` on one Ethernet port), and a wire in memory
``store``    what the node keeps where a power cut does not reach: one file
``home``     the copy of the document a device writes to, and a call performed on it
``node``     the principal node: who is believed, what is answered, what is kept
``relay``    the calls it keeps, passed on to its instance as the node's own
``sim``      a board simulated in memory, to try a node with no board

``python -m micyte.adapters.hbi`` makes a node's store, runs the node, and is how a
person places a board. ``docs/wiki`` has a page on running one on a Raspberry Pi 4.

**An extra, not a dependency.** A bus's keys need the ``cryptography`` library:
``pip install "micyte[keys]"``, as a seat's own key does.

**What this is not yet.** It has been run against the standard's vectors, against a board
simulated in memory, and as a process on a wire between two virtual ports of one machine;
never against a board, for none has been built, and never on a Raspberry Pi. A call from the
instance down to a device has no door (``node``). An instance on another machine cannot
be reached (``relay``).
"""

from __future__ import annotations

from . import wire
from .home import Home, HomeError
from .link import LinkError, LinkGone, MemoryBus, PacketLink
from .node import Node
from .relay import Relay
from .sim import SimBoard
from .store import Store, StoreError

__all__ = ["Home", "HomeError", "LinkError", "LinkGone", "MemoryBus", "Node", "PacketLink",
           "Relay", "SimBoard", "Store", "StoreError", "wire"]
