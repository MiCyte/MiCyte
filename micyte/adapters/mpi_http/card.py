"""A seat card: what a party is handed when it is enrolled.

One small file that holds everything the party needs to call: its node, its token, and the
library version it is to cite. Whoever holds the file calls as that seat, so it is written
for its owner alone (mode 0600) and never over a file that is already there.

A card carries a token, or the seat's own key: its seed, the door it signs for and the
key's generation (``micyte.core.mpi.seat_proof``). One or the other, never both.
``credential(card)`` is what a :class:`~micyte.adapters.mpi_http.client.Client` is handed.

A card is also what its holder may send. ``card_authorizer(card, verbs)`` is the
``authorize`` a :class:`~micyte.adapters.mpi_http.client.Client` asks before each send: the
seat the card names, through that card, may send those verbs over MPI, and nothing else.
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from micyte.core.mpi import VERBS, Cite, MpiFormatError, format_path, parse_path
from micyte.core.mpi.paths import check_cite, format_check, parse_check
from micyte.core.mpi.paths import node as check_node
from micyte.ports.external_call_policy import (
    ExternalCallGrant,
    ExternalCallRequest,
    require_external_call,
)

CARD_SCHEMA = "micyte.mpi.seat.v1"

#: How an MPI call is named to the egress policy: the service, and the seam it leaves by.
SERVICE, BINDING = "mpi", "seat-card"


class CardError(ValueError):
    """Not a seat card, or one that cannot be written where it was asked."""


@dataclass(frozen=True)
class SeatCard:
    node: tuple[int, ...]
    token: str
    library: Cite
    rank: str = ""
    sandbox: str = ""
    document: str = ""
    key: str = ""
    door: str = ""
    generation: int = 0


def credential(card: SeatCard) -> Any:
    """What a client sends as: the card's token, or a signer made from its key."""
    if card.key:
        from micyte.adapters.ed25519 import SeatKey, SeatSigner

        return SeatSigner(SeatKey.from_text(card.key), door=card.door, seat=card.node,
                          generation=card.generation)
    return card.token


def card_authorizer(card: SeatCard, verbs: Iterable[str]) -> Callable[[str], None]:
    """``authorize(operation)`` for the party ``card`` seats: it returns when ``operation``
    is one of ``verbs`` and raises ``ExternalCallDenied`` otherwise, so the call is not
    sent. ``verbs`` are stated by whoever builds the client; none is implied."""
    allowed = frozenset(verbs)
    unknown = allowed - set(VERBS)
    if not allowed or unknown:
        raise ValueError(f"a card's holder sends MPI verbs ({', '.join(VERBS)}); "
                         f"not {', '.join(sorted(unknown)) or 'none at all'}")
    actor = f"seat:{format_path(card.node)}"
    grants = (ExternalCallGrant(actor_id=actor, binding_ids=frozenset({BINDING}),
                                services=frozenset({SERVICE}), operations=allowed),)

    def authorize(operation: str) -> None:
        require_external_call(ExternalCallRequest(
            actor_id=actor, binding_id=BINDING, service=SERVICE, operation=operation), grants=grants)

    return authorize


def write_card(path: str | Path, card: SeatCard) -> Path:
    target = Path(path)
    library: dict[str, str] = {}
    if card.library.msn:
        library["msn"] = format_path(card.library.msn)
    library["node"] = format_path(card.library.node)
    library["check"] = format_check(card.library.check)
    text = json.dumps({
        "schema": CARD_SCHEMA, "node": format_path(card.node), "rank": card.rank,
        "sandbox": card.sandbox, "document": card.document, "library": library,
        **({"key": card.key, "door": card.door, "generation": card.generation} if card.key
           else {"token": card.token})}, indent=1)
    if bool(card.key) == bool(card.token):
        raise CardError("a seat card carries a token or a key, one of the two")
    try:
        handle = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        raise CardError(f"{target} is already there; a seat card is never written over a file") from None
    except OSError as exc:
        raise CardError(f"{target}: {exc.strerror or exc}") from None
    with os.fdopen(handle, "w", encoding="utf-8") as out:
        out.write(text + "\n")
    return target


def read_card(path: str | Path) -> SeatCard:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise CardError(f"{path} cannot be read as a seat card: {exc}") from None
    if not isinstance(data, dict) or data.get("schema") != CARD_SCHEMA:
        raise CardError(f"{path} is not a seat card ({CARD_SCHEMA})")
    try:
        library = data["library"]
        cite = check_cite(Cite(parse_path(library["msn"]) if library.get("msn") else (),
                               parse_path(library["node"]), parse_check(library["check"])))
        where = check_node(parse_path(data["node"]))
        token, key = data.get("token", ""), data.get("key", "")
        door, generation = data.get("door", ""), data.get("generation", 0)
    except (KeyError, TypeError, AttributeError, MpiFormatError) as exc:
        raise CardError(f"{path} is not a whole seat card: {exc}") from None
    if not isinstance(token, str) or not isinstance(key, str) or bool(token) == bool(key):
        raise CardError(f"{path} holds no token and no key, or both")
    if key and (not isinstance(door, str) or not door or isinstance(generation, bool)
                or not isinstance(generation, int) or generation < 1):
        raise CardError(f"{path} holds a key without the door and the generation it signs for")
    return SeatCard(node=where, token=token, library=cite, rank=str(data.get("rank") or ""),
                    sandbox=str(data.get("sandbox") or ""), document=str(data.get("document") or ""),
                    key=key, door=door if key else "", generation=generation if key else 0)


__all__ = ["BINDING", "CARD_SCHEMA", "SERVICE", "CardError", "SeatCard", "card_authorizer",
           "credential", "read_card", "write_card"]
