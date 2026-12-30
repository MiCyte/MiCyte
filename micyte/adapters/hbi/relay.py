"""The principal node's other link: the calls it keeps, passed on to its instance.

``hyphae-bus.md`` §11 and §12. A device's call is answered on the bus from the copy of
its home, and kept. This passes the kept calls on, in the order they were taken, skipping
none: each as the node's **own** call, proved by its seat (its card), naming the device's
home as the actor. The instance accepts a named actor only below the proven sender, and a
home is below the node's sandbox. The device's own frame is never sent on: the node is a
party on both sides, not a bridge (§2).

    the instance cannot be reached      the queue waits, and is tried again
    it answers *later*                  the same
    it answers as the device was        the call is done with
      answered
    it answers anything else            the two copies are out of step: that home is
                                        shown as faulted, its calls stop being passed on,
                                        and the node keeps what it has (§11)

A home in fault is put right by a person, with two orders to the node: the calls kept
for it are set aside in a file (``aside``), and a new copy of the home is given
(``home``), which clears the fault. What the calls in that file are worth is that
person's to judge; the standard does not decide it (§19).

A call the node could not decide (one that names the node itself) is answered by the
instance alone, and that answer is what its device is given when it sends the call again.

**Where the instance is.** The package's door for a seat's call is on one machine
(``micyte.adapters.mpi_http``), so today a node and its instance share a machine, or the
queue waits. An instance that accepts a call from another machine is a decision about who
may reach it, and is not made here.

The seat's counter is kept in the node's store. The first build's board keeps no clock
through a power cut (§17), and a counter that went back would be refused as spent.
"""

from __future__ import annotations

import dataclasses
import threading
import time
from typing import Any

from micyte.adapters.mpi_http.card import SeatCard, card_authorizer, credential
from micyte.adapters.mpi_http.client import Client, TransportError
from micyte.core.mpi import LATER, STATUS_NAMES, VERBS, MpiFormatError, call_from_json
from micyte.ports.external_call_policy import ExternalCallDenied

from .node import packed
from .store import Store

#: Waits between tries of a queue that could not be passed on: they double to the last.
WAITS = (1.0, 2.0, 4.0, 8.0, 15.0, 30.0, 60.0)


class _Seat:
    """Signs as the node's seat, with a counter the store keeps."""

    def __init__(self, signer: Any, store: Store) -> None:
        self._signer, self._store = signer, store

    def authorization(self, content_type: str, body: bytes) -> str:
        return self._signer.authorization(
            content_type, body, counter=self._store.next_counter(time.time_ns() // 1000))


class Relay:
    """Passes ``store``'s kept calls to the instance at ``to``, as the seat ``card`` names.

    ``client`` is the transport, for a test or a host with its own: anything with
    ``frame(call) -> Answer`` that raises :class:`TransportError` when nothing answered."""

    def __init__(self, store: Store, card: SeatCard, to: str, *, client: Any = None) -> None:
        if len(card.node) != 3:
            raise MpiFormatError("a principal node is seated at its sandbox (1-4-s)")
        self.store, self.card = store, card
        if client is None:
            proof = credential(card)
            if callable(getattr(proof, "authorization", None)):
                proof = _Seat(proof, store)
            client = Client(to, proof, authorize=card_authorizer(card, VERBS))
        self.client = client
        self._passing = threading.Lock()

    def pass_on(self) -> int:
        """Pass on what can be, in order. Returns how many calls the instance settled."""
        settled = 0
        with self._passing:
            while True:
                kept = self.store.first_owed()
                if kept is None:
                    self.store.say("instance", "")
                    return settled
                call = call_from_json(kept.call)
                # A home is beneath the node's sandbox, and is named as the actor. A
                # device whose home is that sandbox itself is relayed as the node.
                actor = None if kept.home == self.card.node else kept.home
                try:
                    answer = self.client.frame(dataclasses.replace(call, actor=actor))
                except (TransportError, ExternalCallDenied) as exc:
                    self.store.say("instance", f"not reached: {exc}")
                    return settled
                if answer.status == LATER:
                    self.store.say("instance", "it answered later; the queue waits")
                    return settled
                if kept.said is None:
                    self.store.settle(kept, packed(answer))
                elif answer.status == kept.said:
                    self.store.settle(kept)
                else:
                    self.store.set_fault(kept.home, (
                        f"the instance answered {STATUS_NAMES[answer.status]} to a call "
                        f"its device was answered {STATUS_NAMES[kept.said]}"))
                    continue                 # the queue now offers the next home's call
                settled += 1

    def keep_passing(self, stop: threading.Event) -> None:
        """Pass on until ``stop`` is set, waiting longer after each try that reached
        nobody and starting again at the shortest once one does."""
        step = 0
        while not stop.is_set():
            try:
                self.pass_on()
            except Exception as exc:  # said, and tried again: the queue is not lost
                self.store.say("instance", f"not passed on: {exc}")
            if self.store.said("instance"):
                stop.wait(WAITS[min(step, len(WAITS) - 1)])
                step += 1
            else:
                step = 0
                stop.wait(WAITS[0])


__all__ = ["WAITS", "Relay"]
