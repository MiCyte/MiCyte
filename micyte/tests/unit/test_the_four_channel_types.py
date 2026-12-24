"""The four kinds of channel app are DATA, and the register holds every channel to them.

Operator, 2026-11-11: *"There are 4 types remember. Assembly, Broadcast …, Community Network
…, and Subject Network."* Before this the four were a table in the channels wiki page that no
code read, and the table had Community Network's definition wrong.
"""

from __future__ import annotations

import unittest
from typing import Any

from micyte import channels
from micyte.channels.types import CHANNEL_TYPES, COMMUNITY_NETWORK, type_of


class _Channel:
    """The smallest thing the register accepts."""

    label = "Sample"
    summary = "A sample channel."
    access = "open"
    sandbox = "sample"
    tabs = ("profile",)

    def __init__(self, channel_id: str, channel_type: str) -> None:
        self.channel_id = channel_id
        self.channel_type = channel_type

    def build_panel_payload(self, **_: Any) -> dict[str, Any]:
        return {}


class TheVocabulary(unittest.TestCase):
    def test_there_are_four_and_only_subject_network_is_provisional(self) -> None:
        self.assertEqual(set(CHANNEL_TYPES),
                         {"assembly", "broadcast", "community_network", "subject_network"})
        self.assertEqual([t.id for t in CHANNEL_TYPES.values() if t.provisional],
                         ["subject_network"])

    def test_broadcast_has_two_roles_one_that_posts_and_one_that_follows(self) -> None:
        broadcast = CHANNEL_TYPES["broadcast"]
        self.assertEqual([r.id for r in broadcast.roles], ["broadcaster", "follower"])
        self.assertEqual([(p.id, p.by_role) for p in broadcast.post_types],
                         [("feed_post", "broadcaster")])

    def test_community_network_has_one_profile_and_orders_become_transactions(self) -> None:
        """Producer, hub and consumer are DENOTATIONS of one role, not interface variations;
        a sell or buy order becomes a transaction, and only the transaction is kept."""
        self.assertEqual(len(COMMUNITY_NETWORK.roles), 1)
        self.assertEqual(COMMUNITY_NETWORK.roles[0].denotations, ("producer", "hub", "consumer"))
        self.assertFalse(COMMUNITY_NETWORK.interface_by_role)
        posts = {p.id: p for p in COMMUNITY_NETWORK.post_types}
        for order in ("sell_order", "buy_order"):
            self.assertEqual(posts[order].becomes, "transaction")
            self.assertFalse(posts[order].kept)
        self.assertTrue(posts["transaction"].kept)
        self.assertEqual([p.id for p in posts.values() if p.kept], ["transaction"])

    def test_every_post_names_a_role_its_type_has(self) -> None:
        for kind in CHANNEL_TYPES.values():
            roles = {r.id for r in kind.roles}
            for post in kind.post_types:
                self.assertIn(post.by_role, roles, (kind.id, post.id))
                if post.becomes:
                    self.assertIn(post.becomes, {p.id for p in kind.post_types}, (kind.id, post.id))


class TheRegister(unittest.TestCase):
    def tearDown(self) -> None:
        for channel_id in ("sample_typed", "sample_untyped"):
            channels.CHANNEL_REGISTRY.pop(channel_id, None)

    def test_every_shipped_channel_declares_a_known_type_or_none(self) -> None:
        for channel in channels.all_channels():
            declared = str(getattr(channel, "channel_type", "") or "")
            self.assertIn(declared, {"", *CHANNEL_TYPES}, channel.channel_id)
        self.assertEqual(type_of(channels.get("agnet")), COMMUNITY_NETWORK)
        self.assertIsNone(type_of(channels.get("convention")))

    def test_an_unknown_type_is_refused(self) -> None:
        with self.assertRaises(ValueError) as caught:
            channels.register(_Channel("sample_typed", "marketplace"))
        self.assertIn("channel_type", str(caught.exception))
        self.assertIsNone(channels.get("sample_typed"))

    def test_a_known_type_and_no_type_are_both_accepted(self) -> None:
        channels.register(_Channel("sample_typed", "broadcast"))
        channels.register(_Channel("sample_untyped", ""))
        self.assertEqual(type_of(channels.get("sample_typed")).id, "broadcast")
        self.assertIsNone(type_of(channels.get("sample_untyped")))


if __name__ == "__main__":
    unittest.main()
