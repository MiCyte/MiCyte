"""``devices`` -- every device seated in this instance: what it is, and what it last said.

An INSTRUMENT (:mod:`micyte.tools._instruments`): a seat sits in a sandbox, and the seats of
every sandbox are read here together, which no sandbox's own page can do.

A device is a party seated in the instance's own tree (``docs/standards/mpi/system-tree.md``
§7): a MANAGER runs a sandbox, a MODULE keeps one document of its own beneath it. The
instance itself is seated too, and is not a device. What a module last said is the newest
filled entry of its own document (``provision.last_said``); a manager keeps no document, so
it is said by the modules it manages.

Every fact comes from ``provision.parties``, the reader the local page and
``python -m micyte.ui seats`` count with, so the three cannot disagree. READ ONLY: a seat
is made by enrolling it and writes its own document over MPI.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from micyte.core.instance_scope import active_instance_msn
from micyte.core.mpi import format_path
from micyte.engine import Engine, engine_handed
from micyte.ports.tool_package import ToolRequirement
from micyte.state_machine.portal_shell.shell_schemas import WORKBENCH_UI_TOOL_ROUTE

from ._registry import register

TOOL_ID = "devices"
_SCHEMA = "mycite.v2.portal.workbench.tool.devices.v1"
COLUMNS: tuple[str, ...] = ("address", "device", "is", "in", "last said", "filled")
#: What a seat is called on the page, by its rank in the tree.
RANKS = ("manager", "module")
NOTHING_YET = "nothing yet"
EMPTY_TEXT = "No device is seated in this instance yet."


def said(pairs: Iterable[tuple[str, str]]) -> str:
    """What a seat last said, as one line: each field and its value."""
    return ", ".join(f"{field} {value}" for field, value in pairs)


def device_rows(parties: Iterable[Any]) -> list[dict[str, str]]:
    """One row per device, in tree order. A retired device is listed and says so."""
    seated = [party for party in parties if party.rank in RANKS]
    rows: list[dict[str, str]] = []
    for party in seated:
        where = format_path(party.node)
        if party.rank == "manager":
            modules = sum(1 for other in seated if other.manager == party.node)
            what = f"manager of {modules} module{'' if modules == 1 else 's'}"
            place, last, filled = party.sandbox, "", ""
        else:
            what = "module"
            place = f"{party.sandbox} / {party.document}" if party.document else party.sandbox
            last = said(party.last) or NOTHING_YET
            filled = (f"{party.entries - party.blank} of {party.entries}" if party.entries
                      else "")
        if party.retired:
            what += ", retired"
        rows.append({"address": where, "device": party.title or where, "is": what,
                     "in": place, "last said": last, "filled": filled})
    return rows


def device_facts(parties: Iterable[Any]) -> list[dict[str, Any]]:
    """The devices as the instance's drawing takes them (`instance_diagram`'s ``devices``):
    the same parties, read the same way, so Home and this table cannot disagree."""
    return [
        {"id": format_path(party.node), "label": party.title or format_path(party.node),
         "rank": party.rank, "sandbox": party.sandbox, "document": party.document,
         "manager": format_path(party.manager) if party.manager else "",
         "retired": party.retired, "last": list(party.last),
         "filled": (f"{party.entries - party.blank} of {party.entries}"
                    if party.rank == "module" and party.entries else "")}
        for party in parties if party.rank in RANKS
    ]


def _table(rows: list[dict[str, str]], *, notice: str = "") -> dict[str, Any]:
    n = len(rows)
    table: dict[str, Any] = {
        "schema": _SCHEMA,
        "container": "record_table",
        "title": "Devices",
        "count_label": f"{n} device{'' if n == 1 else 's'}",
        "columns": list(COLUMNS),
        "rows": rows,
        "row_count": n,
        "empty_text": EMPTY_TEXT,
    }
    if notice:
        table["notice"] = notice
    return table


class Devices:
    """Every device this instance has seated, wherever it sits."""

    tool_id = TOOL_ID
    schema = _SCHEMA
    container = "record_table"
    label = "Devices"
    route = WORKBENCH_UI_TOOL_ROUTE
    summary = "Every device seated in this instance, what it is, and what it last said."
    tenant_id = "fnd"
    applies_to_archetype: tuple[str, ...] = ()
    applies_to_source_kind: tuple[str, ...] = ()
    writes: tuple = ()
    #: Meaningful on any instance: one that keeps no tree has no devices, and says so.
    requires = ToolRequirement()

    @engine_handed
    def build_panel_payload(
        self, *, engine: Engine, sandbox_id: str, document_id: str, datum_address: str,
    ) -> dict[str, Any]:
        """The devices of the instance the request is scoped to (``use_instance``), or of
        the one instance the store keeps a tree for when nothing is scoped (the local
        host). A store that keeps several and was not told whose says so and lists none."""
        del sandbox_id, document_id, datum_address
        if not engine.configured:
            return _table([], notice="authority database not configured")
        from micyte.core import msl
        from micyte.domains import system_tree
        from micyte.engine import provision

        store, msn = engine.store, str(active_instance_msn() or "").strip()
        try:
            if not msn:
                keepers = system_tree.keepers(store)
                if len(keepers) > 1:
                    return _table([], notice="This store keeps the trees of several "
                                             "instances, and the page did not say whose is meant.")
                if not keepers:
                    return _table([])
                msn = keepers[0]
            found = provision.parties(store, msn_id=msn)
        except system_tree.NoSystemTree:
            return _table([])
        except (system_tree.SystemTreeError, msl.BaseError) as exc:
            return _table([], notice=f"This instance's tree cannot be read: {exc}.")
        return _table(device_rows(found))


register(Devices())

__all__ = ["COLUMNS", "EMPTY_TEXT", "NOTHING_YET", "TOOL_ID", "Devices", "device_facts",
           "device_rows", "said"]
