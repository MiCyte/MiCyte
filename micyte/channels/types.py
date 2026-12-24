"""The four kinds of CHANNEL APP, as data — what each one's members are and what they post.

Operator, 2026-11-11: *"In general I want channel interfaces to be standardized better for
development. There are 4 types remember."* Until this module the four lived as a "Not built"
table in the channels wiki page, and that table called Community Network "follow and be
followed", which is the operator's Broadcast. A type no code reads is a naming convention;
here each channel app DECLARES its type (``channel_type``), :func:`micyte.channels.register`
refuses one it does not know, and the open catalog publishes it.

* **Assembly** — a named body and its members: a board's seats, a host's clients. Usually
  closed. A member's office or kind is a denotation they hold; each member sees their own
  standing.
* **Broadcast** — two roles: those who produce content on a feed, and those who follow or
  view it.
* **Community Network** — AgNet's kind. ONE principal profile type: producer, hub and
  consumer are denotations of a member, never interface variations. A producer's shipment
  available is a sell order and a consumer's order is a buy order — both POST types — and
  each becomes a transaction post on completion, the only thing kept. A hub reports filled
  orders as transactions as if they happened with itself, and so contributes to pricing and
  demand.
* **Subject Network** — groups formed by alias profiles inside a public channel. Provisional:
  the operator has not decided whether it is kept.

A channel that is not a channel APP — a published protocol surface like ``convention`` —
declares ``channel_type = ""`` and is held to none of this.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Role:
    """A part a member plays. ``denotations`` names what a member of this role may be told
    apart BY without being drawn differently (Community Network: producer, hub, consumer)."""

    id: str
    label: str
    summary: str
    denotations: tuple[str, ...] = ()


@dataclass(frozen=True)
class PostType:
    """A kind of post. ``becomes`` names the post it turns into on completion; ``kept`` is
    whether the post itself is what the channel records."""

    id: str
    label: str
    by_role: str
    summary: str
    becomes: str = ""
    kept: bool = True


@dataclass(frozen=True)
class ChannelType:
    id: str
    label: str
    summary: str
    roles: tuple[Role, ...]
    post_types: tuple[PostType, ...] = ()
    #: Whether a member's ROLE changes what their interface shows. False for Community
    #: Network, where every member holds the one principal profile and the denotation is data.
    interface_by_role: bool = True
    #: Kept on the operator's word only for now.
    provisional: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id, "label": self.label, "summary": self.summary,
            "interface_by_role": self.interface_by_role, "provisional": self.provisional,
            "roles": [{"id": r.id, "label": r.label, "summary": r.summary,
                       "denotations": list(r.denotations)} for r in self.roles],
            "post_types": [{"id": p.id, "label": p.label, "by_role": p.by_role,
                            "summary": p.summary, "becomes": p.becomes, "kept": p.kept}
                           for p in self.post_types],
        }


ASSEMBLY = ChannelType(
    id="assembly",
    label="Assembly",
    summary="A named body and its members, usually closed; each member sees their own standing.",
    roles=(Role("member", "Member", "Holds a place in the body; an office or kind is a denotation."),),
)

BROADCAST = ChannelType(
    id="broadcast",
    label="Broadcast",
    summary="Those who produce content on a feed, and those who follow or view it.",
    roles=(
        Role("broadcaster", "Broadcaster", "Posts to the feed."),
        Role("follower", "Follower", "Follows the feed and views it."),
    ),
    post_types=(PostType("feed_post", "Feed post", "broadcaster", "Content on the feed."),),
)

COMMUNITY_NETWORK = ChannelType(
    id="community_network",
    label="Community Network",
    summary=("One principal profile type; orders are posts, and each becomes a transaction on "
             "completion, the only thing kept."),
    roles=(
        Role("member", "Member",
             "The one principal profile. Producer, hub and consumer tell members apart; they "
             "do not change what a member's interface shows.",
             denotations=("producer", "hub", "consumer")),
    ),
    post_types=(
        PostType("sell_order", "Sell order", "member",
                 "A producer's shipment, available to buy.", becomes="transaction", kept=False),
        PostType("buy_order", "Buy order", "member",
                 "A consumer's order.", becomes="transaction", kept=False),
        PostType("transaction", "Transaction", "member",
                 "A filled order, the only post kept. A hub reports the orders it fills as "
                 "transactions with itself, which feeds pricing and demand."),
    ),
    interface_by_role=False,
)

SUBJECT_NETWORK = ChannelType(
    id="subject_network",
    label="Subject Network",
    summary="Groups formed by alias profiles inside a public channel. Provisional.",
    roles=(Role("member", "Member", "An alias profile; aliases form the groups."),),
    provisional=True,
)

CHANNEL_TYPES: dict[str, ChannelType] = {
    t.id: t for t in (ASSEMBLY, BROADCAST, COMMUNITY_NETWORK, SUBJECT_NETWORK)}


def type_of(channel: Any) -> ChannelType | None:
    """The type a channel declares, or ``None`` for a channel that is not a channel app.

    Read with ``getattr`` and a default, never as a Protocol member: ``HostedChannel`` is
    runtime-checkable, and a new member would un-register every channel that lacks it.
    """
    return CHANNEL_TYPES.get(str(getattr(channel, "channel_type", "") or "").strip())


def is_protocol_surface(channel: Any) -> bool:
    """An OPEN surface that is no channel app (``convention``): served to whoever asks for it
    by its address or its session route, and listed on no profile.

    The operator, 2026-11-28: "Convention isn't a channel and shouldn't be present on [the host]'s
    profile." A peer still reads it, so it keeps its address; what it loses is a place in a
    profile's list of channels, which is for the four kinds of channel app above.
    """
    return str(getattr(channel, "access", "") or "").strip() == "open" and type_of(channel) is None


__all__ = ["ASSEMBLY", "BROADCAST", "CHANNEL_TYPES", "COMMUNITY_NETWORK", "SUBJECT_NETWORK",
           "ChannelType", "PostType", "Role", "is_protocol_surface", "type_of"]
