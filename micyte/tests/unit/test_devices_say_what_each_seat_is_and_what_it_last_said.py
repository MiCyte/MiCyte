"""Devices: every seat of an instance, what it is, and what it last said.

The operator's picture of Home (2026-12-10) draws a chip joined to the socket, and the
program names it: "Devices, the instrument: every seat, what it is, what it last said".

A device is a party seated in the instance's own tree: a manager runs a sandbox, and a
module keeps one document of its own beneath it. What a module last said is the newest
filled entry of that document. One reader (``provision.parties``) says all of it, and the
instrument's table and Home's drawing are both made from it.
"""

from __future__ import annotations

import contextlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from micyte.adapters.local_policy import LocalDoor
from micyte.core import msl
from micyte.core.datum_semantics.engine import IDENTITY_POLICY_TOKEN
from micyte.core.instance_scope import use_instance
from micyte.core.mpi import DONE, Call, Datum, Target, TupleEdit, format_path
from micyte.core.msl import reading
from micyte.domains import system_tree
from micyte.engine import Engine, provision
from micyte.engine.calls import Sender
from micyte.tools import _instruments, devices
from micyte.tools.instance_diagram import instance_diagram
from micyte.tools.instance_graph import CROSS_LINES, RING, instance_graph

BASE = msl.load_base()
BLANK = Datum(tuples=((BASE.field("instant"), ""), (BASE.field("temperature"), "")))
ENTRIES = 8
_CLAIMS = contextlib.ExitStack()


def setUpModule() -> None:
    from micyte.core.datum_ops import field_registry

    _CLAIMS.enter_context(field_registry.instance_namespaces_isolated())


def tearDownModule() -> None:
    _CLAIMS.close()


class WhatAnEntrySays(unittest.TestCase):
    """``provision.last_said`` over a document as ``reading`` reads it."""

    MOMENT = reading.Column("r0", "instant", field=reading.MOMENT)
    HEAT = reading.Column("r1", "temperature", field="temperature")

    def said(self, *groups: tuple) -> tuple:
        built = tuple(reading.Group(layer=4, group=2 + g, columns=columns, entries=tuple(
            reading.Entry(address=f"4-{2 + g}-{n}", values=values,
                          blank=all(v in (None, "") for v in values))
            for n, values in enumerate(rows, start=1)))
            for g, (columns, rows) in enumerate(groups))
        return provision.last_said(reading.Reading(groups=built))

    def test_nothing_filled_says_nothing(self) -> None:
        self.assertEqual(self.said(((self.MOMENT, self.HEAT), [("", ""), ("", "")])), ())
        self.assertEqual(provision.last_said(reading.Reading()), ())

    def test_without_a_moment_the_last_filled_in_order_is_the_newest(self) -> None:
        self.assertEqual(self.said(((self.HEAT,), [(2900,), (2910,), ("",)])),
                         (("temperature", "2910"),))

    def test_with_a_moment_the_latest_moment_is_the_newest_wherever_it_is(self) -> None:
        last = self.said(((self.MOMENT, self.HEAT),
                          [(1_765_500_000, 2900), (1_765_400_000, 2910), ("", "")]))
        self.assertEqual(last, (("instant", "2025-12-12 00:40:00 UTC"), ("temperature", "2900")))

    def test_an_entry_that_says_when_is_newer_than_one_that_does_not(self) -> None:
        last = self.said(((self.MOMENT, self.HEAT), [(1_765_500_000, 2900), ("", 2910)]))
        self.assertEqual(last[-1], ("temperature", "2900"))

    def test_a_field_the_entry_left_empty_is_not_said(self) -> None:
        self.assertEqual(self.said(((self.MOMENT, self.HEAT), [("", 2931)])),
                         (("temperature", "2931"),))


class _Home(unittest.TestCase):
    """An instance with a thermostat (a manager) over two modules in `climate`, and a bed in
    `garden` that nobody manages."""

    def setUp(self) -> None:
        env = mock.patch.dict(os.environ, {IDENTITY_POLICY_TOKEN: "mss_binary_v4"})
        env.start()
        self.addCleanup(env.stop)
        tmp = tempfile.TemporaryDirectory(prefix="micyte_devices_")
        self.addCleanup(tmp.cleanup)
        db = Path(tmp.name) / "home.sqlite3"
        provision.init_store(db, title="Home", draft_base=True, now=1000)
        self.engine = Engine.open(db)
        store = self.engine.store
        self.thermostat = provision.enrol(store, sandbox="climate", title="Thermostat",
                                          manager=True).node
        self.hall = provision.enrol(store, sandbox="climate", title="Hall").node
        self.porch = provision.enrol(store, sandbox="climate", title="Porch").node
        self.bed = provision.enrol(store, sandbox="garden", title="Bed").node
        (self.msn,) = system_tree.keepers(store)

    def as_seat(self, node, call: Call) -> int:
        return self.engine.call(call, sender=Sender(tuple(node)), grants=LocalDoor.grants).status

    def log(self, node, *readings: int) -> None:
        self.assertEqual(self.as_seat(node, Call("write", Target(None, "run", "4-2-1", ENTRIES),
                                                 None, BLANK)), DONE)
        for value in readings:
            self.assertEqual(self.as_seat(node, Call("edit", Target(None, "cursor"), None,
                                                     TupleEdit(1, value))), DONE)

    def retire(self, node) -> None:
        self.assertEqual(self.as_seat((1,), Call("delete", Target(tuple(node), "self"))), DONE)

    def parties(self) -> dict:
        return {p.node: p for p in provision.parties(self.engine.store)}

    def table(self, msn: str | None = None) -> dict:
        tool = devices.Devices()
        with use_instance(self.msn if msn is None else msn):
            return tool.build_panel_payload(engine=self.engine, sandbox_id="", document_id="",
                                            datum_address="")


class EachSeat(_Home):
    def test_a_module_says_its_newest_reading_and_who_manages_it(self) -> None:
        self.log(self.hall, 2931, 2944)
        hall = self.parties()[tuple(self.hall)]
        self.assertEqual(hall.last, (("temperature", "2944"),))
        self.assertEqual(hall.manager, tuple(self.thermostat))

    def test_a_module_that_has_written_nothing_has_said_nothing(self) -> None:
        self.assertEqual(self.parties()[tuple(self.porch)].last, ())

    def test_a_module_nobody_manages_has_no_manager(self) -> None:
        self.assertEqual(self.parties()[tuple(self.bed)].manager, ())

    def test_a_retired_manager_manages_nobody(self) -> None:
        self.retire(self.thermostat)
        found = self.parties()
        self.assertTrue(found[tuple(self.thermostat)].retired)
        self.assertEqual(found[tuple(self.hall)].manager, ())


class TheInstrument(_Home):
    def test_it_is_an_instrument_drawn_by_its_tool_with_the_chip(self) -> None:
        item = _instruments.instrument("devices")
        self.assertEqual((item.label, item.tool_id, item.icon_id),
                         ("Devices", devices.TOOL_ID, "devices"))
        from micyte.tools import TOOL_REGISTRY

        self.assertIs(type(TOOL_REGISTRY.get(devices.TOOL_ID)), devices.Devices)

    def test_every_device_is_a_row_and_the_instance_is_not(self) -> None:
        self.log(self.hall, 2931)
        table = self.table()
        self.assertEqual(table["columns"], list(devices.COLUMNS))
        by = {row["address"]: row for row in table["rows"]}
        self.assertEqual(sorted(by), sorted(format_path(n) for n in
                                            (self.thermostat, self.hall, self.porch, self.bed)))
        self.assertEqual(by[format_path(self.thermostat)]["is"], "manager of 2 modules")
        hall = by[format_path(self.hall)]
        self.assertEqual((hall["device"], hall["is"], hall["last said"], hall["filled"]),
                         ("Hall", "module", "temperature 2931", f"1 of {ENTRIES}"))
        self.assertEqual(by[format_path(self.porch)]["last said"], devices.NOTHING_YET)
        self.assertEqual(by[format_path(self.bed)]["in"].split(" / ")[0], "garden")
        self.assertEqual(table["count_label"], "4 devices")

    def test_a_retired_device_is_listed_and_says_so(self) -> None:
        self.retire(self.porch)
        row = next(r for r in self.table()["rows"] if r["address"] == format_path(self.porch))
        self.assertEqual(row["is"], "module, retired")

    def test_it_reads_the_instance_the_request_is_scoped_to_and_no_other(self) -> None:
        table = self.table(msn="0-0-0-9")
        self.assertEqual((table["rows"], table["empty_text"]), ([], devices.EMPTY_TEXT))

    def test_with_nothing_scoped_it_reads_the_one_tree_the_store_keeps(self) -> None:
        table = self.table(msn="")
        self.assertEqual(table["row_count"], 4)

    def test_an_engine_with_no_store_says_so(self) -> None:
        table = devices.Devices().build_panel_payload(
            engine=Engine.open(None), sandbox_id="", document_id="", datum_address="")
        self.assertEqual(table["rows"], [])
        self.assertIn("not configured", table["notice"])


class OnHome(_Home):
    def graph(self, group: str = "", *, static: bool = False) -> dict:
        facts = instance_diagram(msn_id=self.msn, title="Home", sandboxes=["climate", "garden"],
                                 devices=devices.device_facts(provision.parties(
                                     self.engine.store)),
                                 static=static, open_group=group)
        return instance_graph(facts, pages={"network": "/n", "profile": "/p"})

    def test_the_chip_stands_between_the_person_and_the_socket_joined_to_the_socket(self) -> None:
        self.assertEqual(RING.index("devices"), RING.index("profile") + 1)
        self.assertEqual(RING.index("ports"), RING.index("devices") + 1)
        self.assertNotIn("extensions", RING, "the chip took the place Extensions stood in")
        self.assertIn(("ports", "devices"), CROSS_LINES)
        drawn = self.graph()
        ring = [n["id"] for n in drawn["nodes"] if n["id"] in RING]
        self.assertEqual(ring, [part for part in RING if part != "settings"])
        chip = next(n for n in drawn["nodes"] if n["id"] == "devices")
        self.assertEqual((chip["label"], chip["icon_id"], chip["hint"]),
                         ("Devices", "devices", "4 devices"))
        self.assertIn(["ports", "devices"], drawn["lines"])
        self.assertIn([drawn["centre"], "devices"], drawn["lines"])

    def test_its_level_draws_each_manager_with_its_modules(self) -> None:
        self.log(self.hall, 2950)
        drawn = self.graph("devices")
        self.assertEqual((drawn["level"], drawn["centre"]), ("devices", "devices"))
        nodes = {n["id"]: n for n in drawn["nodes"]}
        thermostat, hall, bed = (f"device:{format_path(n)}"
                                 for n in (self.thermostat, self.hall, self.bed))
        self.assertIn(["devices", thermostat], drawn["lines"])
        self.assertIn([thermostat, f"{thermostat}/{hall}"], drawn["lines"])
        self.assertIn(["devices", bed], drawn["lines"], "a module nobody manages hangs from the chip")
        self.assertNotIn(["devices", hall], drawn["lines"])
        self.assertEqual(nodes[thermostat]["hint"], "manager")
        item = drawn["items"][hall]
        said = {f["term"]: f for f in item["facts"]}
        self.assertEqual(said["Last said"]["text"], "temperature 2950")
        self.assertEqual(said["Managed by"]["refs"], [thermostat])
        self.assertEqual(said["Address"]["text"], format_path(self.hall))
        self.assertEqual(item["icon_id"], "devices")

    def test_a_retired_device_is_not_drawn_and_not_counted(self) -> None:
        self.retire(self.bed)
        drawn = self.graph("devices")
        self.assertNotIn(f"device:{format_path(self.bed)}", drawn["items"])
        self.assertEqual(drawn["nodes"][0]["hint"], "3 devices")

    def test_an_instance_with_no_device_says_so(self) -> None:
        facts = instance_diagram(msn_id="0-0-0-9", open_group="devices")
        drawn = instance_graph(facts)
        self.assertEqual(drawn["empty_text"], "No device is seated in this instance yet.")

    def test_a_door_that_cannot_press_is_shown_the_devices(self) -> None:
        drawn = self.graph(static=True)
        self.assertIn(["devices", f"device:{format_path(self.thermostat)}"], drawn["lines"])
        self.assertTrue(all("item" not in n and "query" not in n for n in drawn["nodes"]))


if __name__ == "__main__":
    unittest.main()
