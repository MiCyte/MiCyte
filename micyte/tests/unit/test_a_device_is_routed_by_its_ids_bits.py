"""A device's id is its place in the hardware tree, and a junction decides by comparing bits.

``docs/standards/mpi/hardware-tree.md`` (a draft) gives an instance's hardware a branch of
its own tree, ``1-5``, to any depth, and says a junction needs no table: a node's route key
is its path's ordinals in gamma code with no count, so it begins with the key of every node
above it and of no other. That claim is the whole design, so it is held here over a tree
that is made, not chosen: every pair of nodes, both ways.
"""

from __future__ import annotations

import json
import random
import unittest
from pathlib import Path

from micyte.core.mpi import hardware
from micyte.core.mpi.paths import MpiFormatError, encode_path, format_path

VECTORS = Path(__file__).resolve().parents[3] / "docs" / "standards" / "mpi" / "vectors"
ORDINALS = (1, 2, 3, 4, 5, 7, 8, 9, 15, 16, 31, 32, 200, 4097)


def _a_tree(seed: int, size: int = 260) -> list[tuple[int, ...]]:
    rng = random.Random(seed)
    nodes = {(1, 5, rng.randint(1, 3), *(rng.choice(ORDINALS) for _ in range(rng.randint(0, 5))))
             for _ in range(size)}
    return sorted(nodes)


class TheRouteKey(unittest.TestCase):
    def test_a_key_begins_another_exactly_when_its_node_is_that_node_or_above_it(self) -> None:
        nodes = _a_tree(11)
        keys = {node: hardware.route_key(node) for node in nodes}
        for a in nodes:
            for b in nodes:
                at_or_above = b[:len(a)] == a
                self.assertEqual(keys[b].startswith(keys[a]), at_or_above,
                                 f"{format_path(a)} and {format_path(b)}")

    def test_it_is_the_paths_bits_without_the_count(self) -> None:
        for node in _a_tree(3, 40):
            whole = encode_path(node[1:])
            self.assertTrue(whole.endswith(hardware.route_key(node)))
            self.assertEqual(hardware.path_of_key(hardware.route_key(node)), node)
        self.assertEqual(hardware.route_key("1"), "", "the instance's key is empty")

    def test_bits_that_are_not_whole_ordinals_are_no_key(self) -> None:
        with self.assertRaises(MpiFormatError):
            hardware.path_of_key(hardware.route_key("1-5-1") + "00")


class WhatAJunctionDoes(unittest.TestCase):
    def test_mine_down_or_pass_for_every_pair(self) -> None:
        nodes = _a_tree(29)
        for own in nodes:
            for destination in nodes:
                want = (hardware.MINE if own == destination
                        else hardware.DOWN if destination[:len(own)] == own else hardware.PASS)
                self.assertEqual(hardware.decide_paths(own, destination), want,
                                 f"{format_path(own)} sees a frame for {format_path(destination)}")

    def test_a_frame_for_a_node_above_passes_on_its_way_up(self) -> None:
        self.assertEqual(hardware.decide_paths("1-5-1-3-2", "1-5-1-3"), hardware.PASS)
        self.assertEqual(hardware.decide_paths("1-5-1-3-2", "1-5-1"), hardware.PASS)
        self.assertEqual(hardware.decide_paths("1-5-1-3-2", "1"), hardware.PASS)

    def test_a_sibling_whose_ordinal_only_begins_alike_is_not_beneath(self) -> None:
        # 3 and 31 share a leading digit in text and nothing in bits.
        self.assertEqual(hardware.decide_paths("1-5-1-3", "1-5-1-31"), hardware.PASS)
        self.assertEqual(hardware.decide_paths("1-5-1-3", "1-5-1-31-1"), hardware.PASS)

    def test_the_comparison_is_of_bits_and_of_nothing_else(self) -> None:
        with self.assertRaises(MpiFormatError):
            hardware.decide("0010x", "0010")


class TheTree(unittest.TestCase):
    def test_what_a_path_names_and_whom_it_answers_to(self) -> None:
        self.assertEqual(hardware.kind_of("1-5-2"), "network")
        self.assertEqual(hardware.kind_of("1-5-2-1-4"), "device")
        self.assertEqual(hardware.above("1-5-2"), (1,), "a network answers to the instance")
        self.assertEqual(hardware.above("1-5-2-1-4"), (1, 5, 2, 1))
        self.assertEqual(hardware.rank("1-5-2"), 0)
        self.assertEqual(hardware.rank("1-5-2-1-4"), 2)
        self.assertEqual(hardware.network_of("1-5-2-1-4"), (1, 5, 2))

    def test_what_is_not_a_device(self) -> None:
        for text in ("1", "1-5", "1-4-2-1", "2-5-1"):
            with self.subTest(text), self.assertRaises(MpiFormatError):
                hardware.device(text)


class OnEthernet(unittest.TestCase):
    def test_an_address_is_read_back_as_the_node_it_was_made_for(self) -> None:
        seen: dict[str, tuple[int, ...]] = {}
        for node in _a_tree(7):
            if not hardware.fits_a_station(node):
                continue
            station = hardware.station_address(node)
            self.assertEqual(hardware.path_of_address(station), ("station", node))
            self.assertEqual(hardware.path_of_address(hardware.group_address(node)), ("group", node))
            self.assertNotIn(station, seen, "two nodes with one address")
            seen[station] = node
        self.assertGreater(len(seen), 100)

    def test_one_station_and_a_group_differ_in_the_first_octet_only(self) -> None:
        self.assertEqual(hardware.station_address("1-5-1-3"), "02:2d:80:00:00:00")
        self.assertEqual(hardware.group_address("1-5-1-3"), "03:2d:80:00:00:00")

    def test_a_key_too_long_for_an_address_is_reached_through_a_node_above(self) -> None:
        deep = "1-5-1-70000-70000-70000-2"
        self.assertFalse(hardware.fits_a_station(deep))
        with self.assertRaises(MpiFormatError):
            hardware.station_address(deep)
        self.assertEqual(hardware.station_of(deep), (1, 5, 1, 70000))
        self.assertEqual(hardware.decide_paths(hardware.station_of(deep), deep), hardware.DOWN)

    def test_an_address_this_convention_did_not_make_is_refused(self) -> None:
        for address in ("00:2c:00:00:00:00", "02:2C:00:00:00:00", "02:2c:00:00:00",
                        "02:00:00:00:00:00", "02:22:00:00:00:00"):
            with self.subTest(address), self.assertRaises(MpiFormatError):
                hardware.path_of_address(address)


class TheVectors(unittest.TestCase):
    """A second implementation is held to ``hardware.json``; so is this one."""

    def setUp(self) -> None:
        self.vectors = json.loads((VECTORS / "hardware.json").read_text(encoding="utf-8"))

    def test_every_node_and_every_decision(self) -> None:
        for node in self.vectors["nodes"]:
            self.assertEqual(hardware.route_key(node["path"]), node["route_key"])
            self.assertEqual(hardware.station_address(node["path"]), node["station"])
            self.assertEqual(format_path(hardware.above(node["path"])), node["answers_to"])
        for row in self.vectors["decisions"]:
            for answer in ("mine", "down", "pass"):
                for destination in row[answer]:
                    self.assertEqual(hardware.decide_paths(row["own"], destination), answer)

    def test_the_wall_of_screens_is_one_node_with_the_screens_beneath_it(self) -> None:
        wall = next(n for n in self.vectors["nodes"] if "addressed as one" in n["what"])
        screens = [n for n in self.vectors["nodes"] if n["answers_to"] == wall["path"]]
        self.assertEqual(len(screens), 3)
        for screen in screens:
            self.assertEqual(hardware.decide_paths(wall["path"], screen["path"]), hardware.DOWN)
            self.assertTrue(screen["route_key"].startswith(wall["route_key"]))


if __name__ == "__main__":
    unittest.main()
