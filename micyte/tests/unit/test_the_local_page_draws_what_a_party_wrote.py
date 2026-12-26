"""The local page draws the instance's tree, and a document a party wrote.

A document made over MPI has no archetype: each value sits beside a reference to the field
it is a value of, and ``micyte.core.msl.reading`` reads that and nothing else. The local
host draws it (``micyte.ui.instance_page``): the bare page lists every node of the
instance's tree above the tools, and ``?node=<address>`` opens a source's document.

Held here: what the reader makes of a document's rows; that the page and ``seats`` on the
command line count with the same reader; and that the page says what it leaves out.
"""

from __future__ import annotations

import contextlib
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from micyte import ui_contract
from micyte.core import msl
from micyte.core.datum_documents import AuthoritativeDatumDocumentRow
from micyte.core.datum_ops import local_domain as ld
from micyte.core.datum_ops.labels import encode_label_bits
from micyte.core.datum_semantics.engine import IDENTITY_POLICY_TOKEN
from micyte.core.mpi import DONE, Call, Cite, Datum, Profile, Target, check_of
from micyte.core.msl import reading
from micyte.domains import system_tree
from micyte.domains.system_tree import seats
from micyte.engine import Engine, provision
from micyte.engine.calls import Sender
from micyte.ui import instance_page
from micyte.ui.local_host import shell_envelope

try:
    import flask
except ModuleNotFoundError:  # pragma: no cover - the extra is not installed
    flask = None

BASE = msl.load_base()
MOMENT, KELVIN, NUMBER = BASE.field("instant"), BASE.field("temperature"), BASE.field("number")
TITLE, NAME, LCL = BASE.field("title"), BASE.field("name"), BASE.field("lcl_id")
WHOLE = next(row.address for row in BASE.rows if row.label == "nominal-256-17")
HALL, THERMOSTAT, SYSTEM = (1, 4, 3, 1), (1, 4, 3), (1, 4, 1)
START = 1796774400


#: What this file's tests claim in the process's field registry, undone when it is done.
_CLAIMS = contextlib.ExitStack()


def setUpModule() -> None:
    """What a test tells the field registry is told to the process: a store made here says
    which numbering each of its sandboxes speaks. It is kept to this file's tests."""
    from micyte.core.datum_ops import field_registry

    _CLAIMS.enter_context(field_registry.instance_namespaces_isolated())


def tearDownModule() -> None:
    _CLAIMS.close()


def row(address: str, *head, title: str | None = None) -> AuthoritativeDatumDocumentRow:
    raw = [[address, *head]] if title is None else [[address, *head], [title]]
    return AuthoritativeDatumDocumentRow(datum_address=address, raw=raw)


def entry(k: int, moment, kelvin) -> AuthoritativeDatumDocumentRow:
    return row(f"4-2-{k}", f"rf.{MOMENT}", moment, f"rf.{KELVIN}", kelvin)


class TheReader(unittest.TestCase):
    def test_a_log_is_one_table_with_a_column_for_each_field_it_names(self) -> None:
        said = reading.read([entry(1, START, 29315), entry(2, START + 600, 29364),
                             entry(3, "", ""), entry(4, "", "")], BASE)
        (group,) = said.groups
        self.assertEqual((group.layer, group.group), (4, 2))
        self.assertEqual([(c.name, c.field, c.reference) for c in group.columns],
                         [("instant", "instant", MOMENT), ("temperature", "temperature", KELVIN)])
        self.assertEqual([c.says for c in group.columns],
                         [r.says for r in BASE.rows if r.field in ("instant", "temperature")])
        self.assertEqual([(e.address, e.values, e.blank) for e in group.entries],
                         [("4-2-1", (START, 29315), False), ("4-2-2", (START + 600, 29364), False),
                          ("4-2-3", ("", ""), True), ("4-2-4", ("", ""), True)])
        self.assertEqual((said.entries, said.blank, group.blank), (4, 2, 2))
        self.assertEqual([e.address for e in group.filled], ["4-2-1", "4-2-2"])
        self.assertEqual(said.others, ())

    def test_an_entry_with_one_value_is_not_blank(self) -> None:
        (group,) = reading.read([entry(1, START, ""), entry(2, "", 0), entry(3, "", "")],
                                BASE).groups
        self.assertEqual([e.blank for e in group.entries], [False, False, True])

    def test_groups_and_entries_come_in_address_order_whatever_order_the_rows_are_in(self) -> None:
        rows = [entry(10, 10, 10), row("4-3-1", f"rf.{NUMBER}", 7), entry(9, 9, 9), entry(2, 2, 2)]
        said = reading.read(rows, BASE)
        self.assertEqual([(g.layer, g.group) for g in said.groups], [(4, 2), (4, 3)])
        self.assertEqual([e.address for e in said.groups[0].entries], ["4-2-2", "4-2-9", "4-2-10"])

    def test_a_field_named_twice_fills_two_columns(self) -> None:
        held = provision_home(self)
        (seated,) = reading.read(held.seated.rows, BASE).groups
        self.assertEqual([c.label for c in seated.columns],
                         ["lcl_id", "title", "msn_id", "lcl_id (2)", "number", "number (2)", "instant"])
        hall = next(e for e in seated.entries if e.values[0] == "1-4-3-1")
        self.assertEqual(hall.values[3:6], ("1-4-2-1-1", check_of(BASE_HASH), 0),
                         "the version cited, its check, the type: each under its own column")
        # The nodes beneath the sandboxes branch: a sandbox and a source say a name, a
        # version a hash, and each is a column of the one group they are kept in.
        ordinary, minted = reading.read(held.domain.rows, BASE).groups
        self.assertEqual([c.label for c in ordinary.columns], ["lcl_id", "title", "lcl_id (2)"])
        self.assertEqual([c.label for c in minted.columns],
                         ["lcl_id", "title", "lcl_id (2)", "name", "source_hash"])
        self.assertEqual([e.values[0] for e in minted.entries],
                         ["1-4-1", "1-4-2", "1-4-2-1", "1-4-2-1-1", "1-4-3", "1-4-3-1"])

    def test_a_column_is_named_by_what_its_reference_resolves_to(self) -> None:
        rows = [row("3-2-1", WHOLE, "0", title="humidity"), row("3-2-2", WHOLE, "0"),
                row("4-2-1", f"rf.{KELVIN}", 1, "rf.3-2-1", 2, f"rf.{WHOLE}", 3, "rf.3-9-9", 4,
                    "rf.3-2-2", 5)]
        definitions, entries = reading.read(rows, BASE).groups
        self.assertEqual([(c.name, c.field) for c in entries.columns],
                         [("temperature", "temperature"),   # the base's field
                          ("humidity", ""),                 # the document's own datum, titled
                          ("nominal-256-17", ""),           # a base row that is no field: its label
                          ("3-9-9", ""),                    # held by neither: the address
                          ("3-2-2", "")])                   # the document's own, untitled
        self.assertEqual([c.name for c in definitions.columns], ["nominal-256-17"])

    def test_a_datum_of_the_documents_own_at_a_base_fields_address_is_not_that_field(self) -> None:
        """References resolve in the document's own rows first, as the door resolves them: a
        module that defines its own datum where the base keeps ``instant`` has not written
        moments, and its numbers are not shown as times."""
        rows = [row(MOMENT, WHOLE, "0", title="ticks"), row("4-2-1", f"rf.{MOMENT}", START)]
        _definitions, entries = reading.read(rows, BASE).groups
        (column,) = entries.columns
        self.assertEqual((column.name, column.field, column.says), ("ticks", "", ""))
        self.assertEqual(reading.shown(column, START), START)
        untitled = reading.read([row(MOMENT, WHOLE, "0"), row("4-2-1", f"rf.{MOMENT}", START)],
                                BASE).groups[1].columns[0]
        self.assertEqual((untitled.name, untitled.field), (MOMENT, ""))

    def test_entries_of_different_shapes_share_a_table_and_say_what_each_lacks(self) -> None:
        rows = [row("4-2-1", f"rf.{MOMENT}", 5, f"rf.{KELVIN}", 6), row("4-2-2", f"rf.{KELVIN}", 7),
                row("4-2-3", f"rf.{NUMBER}", 8)]
        (group,) = reading.read(rows, BASE).groups
        self.assertEqual([c.name for c in group.columns], ["instant", "temperature", "number"])
        self.assertEqual([e.values for e in group.entries],
                         [(5, 6, None), (None, 7, None), (None, None, 8)])

    def test_a_datum_that_is_not_an_entry_is_listed_and_never_dropped(self) -> None:
        rows = [row("0-0-1", "~", "0-0-0", title="time-ordinal-position"),
                row("2-0-1", "~", "1-1-4", title="a space"),
                row("4-2-1"),
                row("4-2-2", f"rf.{MOMENT}"),                        # a reference and no value
                row("4-2-3", f"rf.{MOMENT}", 1.5),                   # a value no call carries
                AuthoritativeDatumDocumentRow(datum_address="not-an-address", raw=[["x"]]),
                entry(4, 1, 2)]
        said = reading.read(rows, BASE)
        self.assertEqual([(o.address, o.what, o.title, o.references) for o in said.others],
                         [("0-0-1", reading.EMPTY, "time-ordinal-position", ()),
                          ("2-0-1", reading.REFERS, "a space", ("1-1-4",)),
                          ("4-2-1", reading.EMPTY, "", ()),
                          ("4-2-2", reading.UNSAYABLE, "", ()),
                          ("4-2-3", reading.UNSAYABLE, "", ()),
                          ("not-an-address", reading.UNSAYABLE, "", ())])
        self.assertEqual(said.entries + len(said.others), len(rows), "every row is somewhere")

    def test_a_moment_is_shown_as_its_time_and_no_other_number_is(self) -> None:
        said = reading.read([row("4-2-1", f"rf.{MOMENT}", START, f"rf.{KELVIN}", START,
                                 f"rf.{NUMBER}", START)], BASE)
        moment, kelvin, number = said.groups[0].columns
        self.assertEqual(reading.shown(moment, START), "2026-12-09 00:00:00 UTC")
        self.assertEqual(reading.shown(moment, START + 600), "2026-12-09 00:10:00 UTC")
        self.assertEqual(reading.shown(moment, 0), "1970-01-01 00:00:00 UTC")
        for column in (kelvin, number):
            self.assertEqual(reading.shown(column, START), START)
            self.assertIs(type(reading.shown(column, START)), int)
        self.assertEqual(reading.shown(moment, ""), "")
        self.assertEqual(reading.shown(moment, None), "")
        self.assertEqual(reading.shown(moment, "soon"), "soon")
        self.assertEqual(reading.shown(moment, 10 ** 20), 10 ** 20, "past the calendar: the count")
        self.assertEqual([reading.shown(number, flag) for flag in (True, False)], ["true", "false"])
        self.assertEqual(reading.shown(moment, True), "true", "a truth value is not second 1")
        self.assertEqual(reading.shown(number, 0), 0)

    def test_a_title_is_shown_as_its_text_and_no_other_run_of_bits_is(self) -> None:
        """A title is kept as the bits of its characters. Only the field decides: the same
        run of ones and zeros under any other field is shown as it is stored."""
        bits = encode_label_bits("north bed")
        said = reading.read([row("4-3-1", f"rf.{TITLE}", bits, f"rf.{NAME}", bits,
                                 f"rf.{LCL}", "1-1")], BASE)
        title, name, node = said.groups[0].columns
        self.assertEqual((title.field, name.field, node.field), ("title", "name", "lcl_id"))
        self.assertEqual(reading.shown(title, bits), "north bed")
        self.assertEqual(reading.shown(name, bits), bits)
        self.assertEqual(reading.shown(node, "1-1"), "1-1")
        self.assertEqual(reading.shown(title, "already text"), "already text")
        self.assertEqual(reading.shown(title, "1011"), "1011", "not a whole number of characters")
        self.assertEqual(reading.shown(title, ""), "")
        # A datum of the document's own where the base keeps its title is not a title.
        own = reading.read([row(TITLE, WHOLE, "0", title="flags"), row("4-1-1", f"rf.{TITLE}", bits)],
                           BASE).groups[1].columns[0]
        self.assertEqual((own.field, reading.shown(own, bits)), ("", bits))


BASE_HASH = msl.version_hash(BASE)


def default_grants(held, who):
    return seats.default_grants(held.tree, who, msn_id=held.msn_id)


def provision_home(case: unittest.TestCase, *, entries: int = 12, filled: int = 5):
    """A store as ``init`` and ``enrol`` make it, a thermostat and a hall thermometer in
    ``climate``, the thermometer's profile stated and ``filled`` of its ``entries`` filled.
    Sets ``case.engine``; returns the instance's tree as it then stands."""
    env = mock.patch.dict(os.environ, {IDENTITY_POLICY_TOKEN: "mss_binary_v4"})
    env.start()
    case.addCleanup(env.stop)
    tmp = tempfile.TemporaryDirectory(prefix="micyte_page_")
    case.addCleanup(tmp.cleanup)
    made = provision.init_store(Path(tmp.name) / "home.sqlite3", title="Home",
                                draft_base=True, now=1000)
    case.engine = Engine.open(made.path)
    store = case.engine.store
    provision.enrol(store, sandbox="climate", title="Thermostat", manager=True, now=1000)
    case.assertEqual(provision.enrol(store, sandbox="climate", title="Hall thermometer",
                                     now=1000).node, HALL)

    def say(call: Call) -> None:
        answer = case.engine.call(call, sender=Sender(HALL), grants=default_grants, now=7000)
        case.assertEqual(answer.status, DONE, call)

    say(Call("write", Target(None, "self"), None,
             Profile(Cite((), made.library, check_of(made.library_hash)), 0, "Hall thermometer")))
    if entries:
        say(Call("write", Target(None, "run", "4-2-1", entries), None,
                 Datum(tuples=((MOMENT, ""), (KELVIN, "")))))
    for k in range(filled):
        say(Call("edit", Target(None, "cursor"), None,
                 Datum(tuples=((MOMENT, START + 600 * k), (KELVIN, 29315 + k)))))
    return system_tree.load(store, BASE)


def address(case: unittest.TestCase, sandbox: tuple[int, ...], name: str) -> str:
    """Give the document ``name`` of the sandbox at ``sandbox`` an address, as the instance
    does when something outside the sandbox is to name it; the address, as text."""
    from micyte.core.mpi import format_path
    from micyte.domains.system_tree import minting
    from micyte.engine.local_domain import system_tree as tree_writes

    store = case.engine.store
    held = system_tree.load(store, BASE)
    tree, source = minting.mint(held.tree, sandbox, title=name, name=name)
    store.replace_documents_efficient(
        tenant_id=system_tree.TENANT, replacements=tree_writes.replacements(held, tree))
    return format_path(source.path)


class ThePage(unittest.TestCase):
    def setUp(self) -> None:
        provision_home(self)

    def shell(self, **query) -> dict:
        envelope = shell_envelope(self.engine, {"surface_query": query})
        self.assertEqual(ui_contract.problems(envelope["surface_payload"]), [],
                         "every panel the page draws is a declared payload")
        return envelope

    def panels(self, **query) -> list[dict]:
        return [panel["panel_payload"] for panel in self.shell(**query)["surface_payload"]["panels"]]

    def filed(self, title: str, *, sandbox: str = "climate") -> str:
        """A text document made on the sandbox's graph, as the page's toolbar makes one:
        filed on a slot and stored under the slot's address. Its slot."""
        from micyte.core.instance_scope import use_instance
        from micyte.engine.documents import write as documents

        msn = system_tree.load(self.engine.store, BASE).msn_id
        with use_instance(msn):
            made = documents.create_document(self.engine.store, sandbox_id=sandbox, msn_id=msn,
                                             title=title, kind="text")
        self.assertTrue(made["ok"], made)
        return made["slot"]

    def test_the_bare_page_draws_the_tree_above_the_tools(self) -> None:
        envelope = self.shell()
        tree, tools = (p["panel_payload"] for p in envelope["surface_payload"]["panels"])
        self.assertEqual(tools["title"], "Registered tools")
        self.assertEqual((tree["container"], tree["title"], tree["count_label"]),
                         ("record_table", "Home", "7 nodes"))
        def text(cell):
            return cell["text"] if isinstance(cell, dict) else cell

        lines = [(text(r["Address"]), r["Title"], r["Is"], text(r["Stored as"]), r["Seat"],
                  r["Entries"]) for r in tree["rows"]]
        self.assertEqual(lines, [
            ("1", "Home", "instance", "", "instance", ""),
            ("1-4-1", "System", "sandbox", "system", "", ""),
            ("1-4-2", "Library", "sandbox", "library", "", ""),
            ("1-4-2-1", "MSL base", "source", "library / anchor", "", ""),
            ("1-4-2-1-1", "base 0", "version", f"{BASE_HASH[:15]}…", "", ""),
            # A sandbox is called what its node is titled, as its own tree calls it; who
            # is seated at it is named beside that. A source is called by its party.
            ("1-4-3", "Climate", "sandbox", "climate", "manager (Thermostat)", ""),
            ("1-4-3-1", "Hall thermometer", "source", "climate / hall_thermometer",
             "module, profile stated", "5 of 12 filled"),
        ], "a sandbox's anchor and its tree have no node until something gives them an address")
        self.assertEqual(set(tree["columns"]), set(tree["rows"][0]))

    def test_a_sandboxs_name_opens_its_tree_when_it_has_one(self) -> None:
        from micyte.tools import TOOL_REGISTRY
        from micyte.ui import instance_page

        self.assertIn(instance_page.TREE_TOOL, TOOL_REGISTRY, "the link names a registered tool")
        (tree, _tools) = self.panels()
        linked = {r["Stored as"]["text"]: r["Stored as"]["href"] for r in tree["rows"]
                  if isinstance(r["Stored as"], dict)}
        self.assertEqual(linked, {
            "system": "/portal/compendium?tool=lcl_editor&sandbox_filter=system",
            "climate": "/portal/compendium?tool=lcl_editor&sandbox_filter=climate",
        }, "asked of the store: the library keeps no tree of its own, and a source opens its "
           "document instead")
        # The link keeps whose page it is.
        msn = system_tree.load(self.engine.store, BASE).msn_id
        (tree, _tools) = self.panels(msn_filter=msn)
        hrefs = {r["Stored as"]["href"] for r in tree["rows"] if isinstance(r["Stored as"], dict)}
        self.assertIn(f"/portal/compendium?tool=lcl_editor&sandbox_filter=climate&msn_filter={msn}",
                      hrefs)
        # ...and the page it opens is the sandbox's graph, not "no sandbox specified".
        opened = self.panels(tool="lcl_editor", sandbox_filter="climate")[0]
        self.assertEqual(opened.get("container"), "domain_surface", opened.get("error"))

    def test_the_tree_is_drawn_in_tree_order_whatever_order_its_nodes_were_minted_in(self) -> None:
        store = self.engine.store
        provision.enrol(store, sandbox="garden", title="Rain gauge", now=1000)
        provision.enrol(store, sandbox="climate", title="Porch thermometer", now=1000)
        (tree, _tools) = self.panels()
        addresses = [r["Address"]["text"] if isinstance(r["Address"], dict) else r["Address"]
                     for r in tree["rows"]]
        self.assertEqual(addresses[-5:], ["1-4-3", "1-4-3-1", "1-4-3-2", "1-4-4", "1-4-4-1"])
        log = ld.read_log(system_tree.load(store, BASE).domain)
        minted = sorted((node for node in log.entries if log.is_minted(node) and node != "1-4"),
                        key=lambda node: int(log.entries[node].address.rsplit("-", 1)[1]))
        self.assertEqual(minted[-3:], ["1-4-4", "1-4-4-1", "1-4-3-2"], "minted in another order")

    def test_two_columns_never_share_a_header(self) -> None:
        def say(call: Call) -> None:
            answer = self.engine.call(call, sender=Sender(HALL), grants=default_grants, now=7000)
            self.assertEqual(answer.status, DONE, call)

        # The module defines a datum of its own and titles it with a name the base also uses.
        say(Call("write", Target(None, "one", "3-2-1"), None,
                 Datum(tuples=((WHOLE, "0"),), title="temperature")))
        # Three tuples, so value group 3: the store keeps a datum in the group of its count.
        say(Call("write", Target(None, "one", "4-3-1"), None,
                 Datum(tuples=((MOMENT, START), (KELVIN, 29315), ("3-2-1", 41)))))
        panels = self.panels(node="1-4-3-1")
        mixed = next(p for p in panels if p["title"].startswith("Hall thermometer: group 4-3"))
        self.assertEqual(mixed["columns"],
                         ["Entry", "instant", "temperature", "temperature [3-2-1]"])
        self.assertEqual(mixed["rows"], [{"Entry": "4-3-1", "instant": "2026-12-09 00:00:00 UTC",
                                          "temperature": 29315, "temperature [3-2-1]": 41}])
        self.assertEqual([p["title"].split(" (")[0] for p in panels],
                         ["Hall thermometer: group 3-2", "Hall thermometer: group 4-2",
                          "Hall thermometer: group 4-3"])

    def test_a_source_opens_its_document_a_sandbox_what_it_holds_and_nothing_else_is_a_link(
            self) -> None:
        (tree, _tools) = self.panels(sandbox_filter="climate")
        links = {r["Address"]["text"]: r["Address"]["href"] for r in tree["rows"]
                 if isinstance(r["Address"], dict)}
        self.assertEqual(links, {a: f"/portal/compendium?node={a}&sandbox_filter=climate"
                                 for a in ("1-4-1", "1-4-2", "1-4-2-1", "1-4-3", "1-4-3-1")},
                         "the instance and a version open nothing of their own")
        # On a sandbox's own page its line is where the reader is, and is not a link.
        (tree, _held) = self.panels(node="1-4-3")
        self.assertEqual([r["Address"] if isinstance(r["Address"], str) else r["Address"]["text"]
                          for r in tree["rows"]], ["1-4-3", "1-4-3-1"])
        self.assertIsInstance(tree["rows"][0]["Address"], str)
        self.assertIsInstance(tree["rows"][1]["Address"], dict)

    def test_a_modules_log_draws_with_its_fields_named_and_its_blanks_counted(self) -> None:
        envelope = self.shell(node="1-4-3-1")
        payload = envelope["surface_payload"]
        (log,) = (p["panel_payload"] for p in payload["panels"])
        self.assertEqual(payload["title"], "Hall thermometer")
        self.assertEqual(log["title"], "Hall thermometer (1-4-3-1, climate / hall_thermometer)")
        self.assertEqual(log["count_label"], "5 of 12 entries filled")
        self.assertEqual(log["columns"], ["Entry", "instant", "temperature"])
        self.assertEqual(log["rows"], [
            {"Entry": f"4-2-{k + 1}", "instant": f"2026-12-09 00:{10 * k:02d}:00 UTC",
             "temperature": 29315 + k} for k in range(5)])
        self.assertEqual(log["row_count"], 5)
        self.assertEqual(log["column_kinds"], {"Entry": "path", "instant": "date"})
        self.assertEqual(log["notice"], "")
        self.assertEqual(log["note"], "instant: a moment: seconds since 1970-01-01 00:00 UTC; "
                                      "temperature: a temperature: a count of hundredths of a "
                                      "kelvin. "
                                      "A moment is shown as its time.")
        self.assertEqual(payload["chrome"]["back"], {"label": "Close", "href": "/portal/compendium"})
        self.assertEqual(envelope["canonical_url"], "/portal/compendium?node=1-4-3-1")

    def test_the_page_and_the_command_line_count_the_same(self) -> None:
        (party,) = (p for p in provision.parties(self.engine.store) if p.node == HALL)
        (log,) = self.panels(node="1-4-3-1")
        self.assertEqual((party.entries, party.blank), (12, 7))
        self.assertEqual(log["count_label"],
                         f"{party.entries - party.blank} of {party.entries} entries filled")
        # ...and both follow the store: one more reading, one more on each.
        answer = self.engine.call(
            Call("edit", Target(None, "cursor"), None, Datum(tuples=((MOMENT, 1), (KELVIN, 2)))),
            sender=Sender(HALL), grants=default_grants, now=7000)
        self.assertEqual(answer.status, DONE)
        (party,) = (p for p in provision.parties(self.engine.store) if p.node == HALL)
        self.assertEqual(party.blank, 6)
        self.assertEqual(self.panels(node="1-4-3-1")[0]["count_label"], "6 of 12 entries filled")

    def test_a_log_with_nothing_filled_says_so(self) -> None:
        provision_home(self, entries=4, filled=0)
        (log,) = self.panels(node="1-4-3-1")
        self.assertEqual((log["rows"], log["count_label"], log["empty_text"]),
                         ([], "0 of 4 entries filled", "No entry is filled yet."))

    def test_a_source_with_no_document_yet_says_so(self) -> None:
        provision_home(self, entries=0, filled=0)
        (said,) = self.panels(node="1-4-3-1")
        self.assertEqual(said["rows"], [])
        self.assertIn("holds no datum", said["notice"])

    def test_a_source_whose_document_the_store_does_not_hold_says_so(self) -> None:
        """The tree names a document; whether the store still holds it is the store's to
        say. A name with nothing behind it is a sentence, never an empty table."""
        store_class = type(self.engine.store)
        real = store_class.document_id_for

        def gone(store, **asked):
            return "" if asked.get("name") == "hall_thermometer" else real(store, **asked)

        with mock.patch.object(store_class, "document_id_for", gone):
            envelope = self.shell(node="1-4-3-1")
        (said,) = (p["panel_payload"] for p in envelope["surface_payload"]["panels"])
        self.assertEqual(envelope["surface_payload"]["title"], "Hall thermometer")
        self.assertEqual(said["rows"], [])
        self.assertEqual(said["notice"], "1-4-3-1 names the document 'hall_thermometer' of the "
                                         "sandbox 'climate', and the store holds no such document.")

    def test_a_long_log_lists_its_last_entries_and_says_which_it_leaves_out(self) -> None:
        provision_home(self, entries=9, filled=7)
        with mock.patch.object(instance_page, "LISTED", 3):
            (log,) = self.panels(node="1-4-3-1")
        self.assertEqual([r["Entry"] for r in log["rows"]], ["4-2-5", "4-2-6", "4-2-7"])
        self.assertEqual(log["notice"], "The last 3 of 7 filled entries are listed; those before "
                                        "4-2-5 are not.")
        self.assertEqual(log["count_label"], "7 of 9 entries filled", "the tally counts them all")
        self.assertEqual(instance_page.LISTED, 500, "the how-to says how many a table lists")

    def test_the_instances_own_documents_draw_the_same_way(self) -> None:
        """Once a document has an address it opens as any source does: the seats, an anchor."""
        (seated,) = self.panels(node=address(self, SYSTEM, "seats"))
        self.assertEqual(seated["count_label"], "3 entries")
        self.assertEqual(seated["columns"], ["Entry", "Titled", "lcl_id", "title", "msn_id",
                                             "lcl_id (2)", "number", "number (2)", "instant"])
        self.assertEqual([(r["lcl_id"], r["title"], r["Titled"]) for r in seated["rows"]], [
            ("1", "Home", "seat 1"), ("1-4-3", "Thermostat", "seat 1-4-3"),
            ("1-4-3-1", "Hall thermometer", "seat 1-4-3-1")])
        self.assertEqual(seated["rows"][-1]["lcl_id (2)"], "1-4-2-1-1")
        self.assertEqual(seated["rows"][-1]["instant"], "1970-01-01 00:16:40 UTC")
        self.assertEqual(seated["note"].count("lcl_id:"), 1, "a field is explained once")
        *groups, others = self.panels(node=address(self, THERMOSTAT, "anchor"))
        self.assertEqual([g["count_label"] for g in groups],
                         ["4 entries", "2 entries", "4 entries", "1 entry", "8 entries"],
                         "units, the two seconds, quantities, a hundredth of a kelvin (a row of "
                         "two pairs), fields")
        self.assertEqual(sum(g["row_count"] for g in groups) + others["row_count"], len(BASE.rows),
                         "every row of the anchor is drawn in one table or the other")
        self.assertEqual(others["rows"][0], {"Datum": "0-0-1", "Titled": "time-ordinal-position",
                                             "What it is": "holds nothing"})
        self.assertIn({"Datum": "2-0-1", "Titled": "SAMRAS-space-lcl",
                       "What it is": f"refers to {BASE.structures['lcl']}"}, others["rows"])

    def test_a_sandboxes_tree_draws_with_its_titles_as_text(self) -> None:
        """A sandbox is born with its local domain, and it is a document like any other:
        one entry for each node, the node's id, its title, and the glyph it wears."""
        where = address(self, THERMOSTAT, "lcl_domain")
        (tree,) = self.panels(node=where)
        self.assertEqual(tree["title"], f"lcl_domain ({where}, climate / lcl_domain)")
        self.assertEqual(tree["columns"], ["Entry", "Titled", "lcl_id", "title", "lcl_id (2)"])
        self.assertEqual(tree["count_label"], f"{len(tree['rows'])} entries")
        self.assertGreater(len(tree["rows"]), 20)
        by_node = {r["lcl_id"]: r for r in tree["rows"]}
        self.assertEqual(len(by_node), len(tree["rows"]), "a node is defined once")
        self.assertEqual((by_node["1"]["title"], by_node["1-1"]["title"], by_node["1-3"]["title"]),
                         ("local_domain", "meta", "objects"))
        own = by_node[f"1-1-{ld.SANDBOX_IDENTITY_ORDINAL}"]
        self.assertEqual((own["title"], own["Titled"]), ("Climate", "Climate"),
                         "the sandbox's own node, titled after it")
        for drawn in tree["rows"]:
            self.assertFalse(set(drawn["title"]) <= set("01"), drawn)
            self.assertIn(drawn["lcl_id (2)"], by_node, "the glyph a node wears is a node")
        self.assertIn("A title is shown as its text.", tree["note"])
        self.assertIn("lcl_id: an id in a local domain", tree["note"])
        self.assertNotIn("1-4", by_node, "a sandbox's own tree has no sandboxes branch")

    def test_the_instances_tree_is_a_sandboxes_tree_with_one_branch_more(self) -> None:
        """The system sandbox's local domain IS the instance's tree: the same base
        structure, the branch ``1-4``, and beneath it a row for each node, which says the
        name it is stored under or the hash it fixes."""
        (climate,) = self.panels(node=address(self, THERMOSTAT, "lcl_domain"))
        where = address(self, SYSTEM, "lcl_domain")
        ordinary, minted = self.panels(node=where)
        self.assertEqual(ordinary["title"], f"lcl_domain: group 4-3 ({where}, system / lcl_domain)")
        self.assertEqual(ordinary["columns"], climate["columns"])
        self.assertEqual({r["lcl_id"] for r in ordinary["rows"]} - {r["lcl_id"] for r in climate["rows"]},
                         {"1-4"})
        self.assertEqual(next(r["title"] for r in ordinary["rows"] if r["lcl_id"] == "1-4"), "sandboxes")
        self.assertEqual(minted["columns"], ["Entry", "Titled", "lcl_id", "title", "lcl_id (2)",
                                             "name", "source_hash"])
        self.assertEqual([(r["lcl_id"], r["title"], r["name"], r["source_hash"]) for r in minted["rows"]], [
            ("1-4-1", "System", "system", ""), ("1-4-2", "Library", "library", ""),
            ("1-4-2-1", "MSL base", "anchor", ""),
            ("1-4-2-1-1", "base 0", "", BASE_HASH.split(":", 1)[-1]),
            ("1-4-3", "Climate", "climate", ""),
            ("1-4-3-1", "Hall thermometer", "hall_thermometer", ""),
            ("1-4-3-2", "lcl_domain", "lcl_domain", ""), (where, "lcl_domain", "lcl_domain", "")])
        self.assertIn("name: the name a sandbox or a document is stored under", minted["note"])

    def test_a_node_that_is_not_a_source_draws_the_tree_beneath_it(self) -> None:
        envelope = self.shell(node="1-4-3")
        tree, _held = (p["panel_payload"] for p in envelope["surface_payload"]["panels"])
        self.assertEqual((envelope["surface_payload"]["title"], tree["title"], tree["count_label"]),
                         ("Climate", "Climate", "2 nodes"))
        self.assertEqual([r["Title"] for r in tree["rows"]], ["Climate", "Hall thermometer"])
        (version,) = self.panels(node="1-4-2-1-1")
        self.assertEqual([(r["Address"], r["Is"]) for r in version["rows"]], [("1-4-2-1-1", "version")])

    def test_a_sandboxs_node_lists_every_document_it_holds_and_each_opens(self) -> None:
        """Only a document something outside its sandbox names has a node. The others, the
        ones a person makes on the sandbox's graph among them, open from the sandbox's."""
        self.filed("Heating notes")
        _tree, held = self.panels(node="1-4-3", sandbox_filter="climate")
        self.assertEqual((held["container"], held["schema"], held["title"], held["count_label"]),
                         ("record_table", instance_page.HELD_SCHEMA, "Documents of climate",
                          "4 documents"))
        self.assertEqual(set(held["columns"]), set(held["rows"][0]))
        at = "/portal/compendium?node=1-4-3"
        self.assertEqual(
            [(r["Document"]["text"], r["Document"]["href"], r["Is"].split(":")[0], r["Stored as"],
              r["Address"]) for r in held["rows"]],
            [("Heating notes", f"{at}&held=1-1-2-3&sandbox_filter=climate", "a document",
              "1-1-2-3", ""),
             ("anchor", f"{at}&held=anchor&sandbox_filter=climate", "the anchor", "anchor", ""),
             ("Hall thermometer", f"{at}-1&sandbox_filter=climate", "a source",
              "hall_thermometer", "1-4-3-1"),
             ("lcl_domain", f"{at}&held=lcl_domain&sandbox_filter=climate",
              "the sandbox's own tree", "lcl_domain", "")])
        # Opened, each is read as a party's log is read, and titled as the list called it.
        envelope = self.shell(node="1-4-3", held="1-1-2-3")
        (note,) = (p["panel_payload"] for p in envelope["surface_payload"]["panels"])
        self.assertEqual(envelope["surface_payload"]["title"], "Heating notes")
        self.assertEqual(envelope["canonical_url"], f"{at}&held=1-1-2-3")
        self.assertEqual(note["title"], "Heating notes (climate / 1-1-2-3, opened from 1-4-3)")
        self.assertEqual(envelope["surface_payload"]["chrome"]["back"],
                         {"label": "Close", "href": at}, "it closes to the node it opened from")
        anchor = self.panels(node="1-4-3", held="anchor")
        self.assertTrue(all("(climate / anchor, opened from 1-4-3)" in each["title"]
                            or each["title"].startswith("anchor") for each in anchor), anchor)
        self.assertGreater(sum(each["row_count"] for each in anchor), 20)
        # The system sandbox's own documents open the same way, its seats among them.
        _tree, own = self.panels(node="1-4-1")
        self.assertEqual([r["Stored as"] for r in own["rows"]], ["anchor", "lcl_domain", "seats"])
        # The library holds one document, and it has an address.
        _tree, library = self.panels(node="1-4-2")
        self.assertEqual([(r["Document"]["href"], r["Address"]) for r in library["rows"]],
                         [("/portal/compendium?node=1-4-2-1", "1-4-2-1")])

    def test_what_a_sandbox_does_not_hold_is_said_and_a_name_alone_opens_nothing(self) -> None:
        (said,) = self.panels(node="1-4-3", held="no_such_document")
        self.assertEqual(said["rows"], [])
        self.assertIn("The sandbox 'climate' at 1-4-3 holds no document named 'no_such_document'",
                      said["notice"])
        # Beside a node that is not a sandbox, a name opens nothing and the page says why.
        for node in ("1-4-3-1", "1", "1-4-2-1-1"):
            with self.subTest(node=node):
                (said,) = self.panels(node=node, held="anchor")
                self.assertIn(f"{node} is not a sandbox", said["notice"])
        # With no node it is not a request for anything: the bare page, and no trace of it.
        envelope = self.shell(held="anchor")
        self.assertEqual(envelope["canonical_url"], "/portal/compendium")
        self.assertEqual(len(envelope["surface_payload"]["panels"]), 2)
        # A tool is asked for by name, and what was open beside it is left behind.
        envelope = self.shell(tool="samras_structure", node="1-4-3", held="anchor",
                              sandbox_filter="climate")
        self.assertEqual(envelope["canonical_url"],
                         "/portal/compendium?tool=samras_structure&sandbox_filter=climate")

    def test_a_renamed_sandbox_is_called_by_its_new_name_and_its_seat_is_still_named(self) -> None:
        from micyte.core.instance_scope import use_instance
        from micyte.engine.documents import write as documents

        msn = system_tree.load(self.engine.store, BASE).msn_id
        with use_instance(msn):
            named = documents.name_sandbox(self.engine.store, sandbox_id="climate", msn_id=msn,
                                           title="Attic")
        self.assertTrue(named["ok"], named)
        (tree, _tools) = self.panels()
        (line,) = (r for r in tree["rows"] if r["Stored as"] != "" and isinstance(r["Stored as"], dict)
                   and r["Stored as"]["text"] == "climate")
        self.assertEqual((line["Title"], line["Seat"]), ("Attic", "manager (Thermostat)"))
        self.assertEqual(self.shell(node="1-4-3")["surface_payload"]["title"], "Attic")

    def test_where_a_cards_open_leads_on_this_page(self) -> None:
        store = self.engine.store
        held, _why = instance_page.load(self.engine)

        def id_of(sandbox: str, name: str) -> str:
            return store.document_id_for(tenant_id=system_tree.TENANT, sandbox=sandbox, name=name,
                                         msn_id=held.msn_id)

        def opening(sandbox: str, document_id: str = ""):
            return instance_page.opening(self.engine, held, sandbox=sandbox,
                                         document_id=document_id)

        self.filed("Heating notes")
        note = id_of("climate", "1-1-2-3")
        self.assertTrue(note)
        self.assertEqual(opening("climate", note), {"node": "1-4-3", "held": "1-1-2-3"})
        self.assertEqual(opening("climate", id_of("climate", "anchor")),
                         {"node": "1-4-3", "held": "anchor"})
        # A document with an address opens there, and a sandbox alone opens its node.
        self.assertEqual(opening("climate", id_of("climate", "hall_thermometer")),
                         {"node": "1-4-3-1"})
        self.assertEqual(opening("climate"), {"node": "1-4-3"})
        # An id a later write replaced still opens what the sandbox holds under that name.
        stale = note.rsplit(".", 1)[0] + "." + "0" * 64
        self.assertEqual(opening("climate", stale), {"node": "1-4-3", "held": "1-1-2-3"})
        # What the page cannot open: a sandbox the tree does not number, another sandbox's
        # document, another instance's, and something that is not a document's id.
        self.assertIsNone(opening("garden"))
        self.assertIsNone(opening(""))
        self.assertIsNone(opening("climate", id_of("system", "seats")))
        self.assertIsNone(opening("climate", note.replace(held.msn_id, "3-2-3-17-99-1-1-1-1-1")))
        self.assertIsNone(opening("climate", "not an id"))
        self.assertIsNone(instance_page.opening(self.engine, None, sandbox="climate"))

    def test_an_address_that_names_nothing_is_said_and_draws_nothing(self) -> None:
        nowhere = "is not the address of the instance, a sandbox, a source or a version"
        for node, says in (("1-4-9", "has no node 1-4-9"), ("1-4-3-1-9", "has no node 1-4-3-1-9"),
                           ("climate", "is not an address"), ("1-0", "is not an address"),
                           # A node of the system sandbox's own arranging, the branch
                           # itself, another instance's root, and a path past a version.
                           ("1-3", f"1-3 {nowhere}"), ("1-4", f"1-4 {nowhere}"),
                           ("2", f"2 {nowhere}"), ("1-4-3-1-1-1", f"1-4-3-1-1-1 {nowhere}")):
            with self.subTest(node=node):
                (said,) = self.panels(node=node)
                self.assertEqual(said["rows"], [])
                self.assertIn(says, said["notice"])

    def test_a_retired_party_is_still_drawn_and_marked(self) -> None:
        answer = self.engine.call(Call("delete", Target(HALL, "self")), sender=Sender(THERMOSTAT),
                                  grants=default_grants, now=8000)
        self.assertEqual(answer.status, DONE)
        (tree, _tools) = self.panels()
        hall = next(r for r in tree["rows"] if r["Title"] == "Hall thermometer")
        self.assertEqual(hall["Is"], "source, retired")
        self.assertEqual(self.panels(node="1-4-3-1")[0]["count_label"], "5 of 12 entries filled")

    def test_a_tool_opens_as_before_and_one_thing_is_open_at_a_time(self) -> None:
        envelope = self.shell(tool="samras_structure", node="1-4-3-1", sandbox_filter="climate")
        self.assertEqual(envelope["canonical_url"],
                         "/portal/compendium?tool=samras_structure&sandbox_filter=climate")
        self.assertEqual(envelope["surface_payload"]["tool_ids"], ["samras_structure"])
        items = self.shell(node="1-4-3-1", sandbox_filter="climate")[
            "shell_composition"]["regions"]["activity_bar"]["items"]
        self.assertEqual([(i["item_id"], i["href"]) for i in items],
                         [("tools", "/portal/compendium?sandbox_filter=climate")])

    def test_it_reads_and_writes_nothing(self) -> None:
        store = self.engine.store
        before = sorted(str(d.document_id) for sandbox in ("system", "library", "climate")
                        for d in store.read_documents_by_sandbox(tenant_id=system_tree.TENANT,
                                                                 sandbox=sandbox))
        self.assertEqual(len(before), 7, "each of two sandboxes with its anchor and its tree, "
                                         "the seats, the library, and the one log")
        for query in ({}, {"node": "1-4-3-1"}, {"node": "1-4-2-1"}, {"node": "1-4-3"}, {"node": "x"},
                      {"node": "1-4-2-1-1"}, {"node": "1-4-1"}, {"node": "1-3"},
                      {"node": "1-4-3", "held": "anchor"}, {"node": "1-4-1", "held": "seats"},
                      {"node": "1-4-3", "held": "nothing"}):
            self.shell(**query)
        after = sorted(str(d.document_id) for sandbox in ("system", "library", "climate")
                       for d in store.read_documents_by_sandbox(tenant_id=system_tree.TENANT,
                                                                sandbox=sandbox))
        self.assertEqual(after, before)


class AStoreWithNoTree(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="micyte_page_plain_")
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "plain.sqlite3"
        sqlite3.connect(self.db).close()

    def test_its_page_is_the_tools_and_a_node_asked_for_is_answered_plainly(self) -> None:
        engine = Engine.open(self.db)
        (tools,) = shell_envelope(engine, {"surface_query": {}})["surface_payload"]["panels"]
        self.assertEqual(tools["tool_id"], "tools")
        envelope = shell_envelope(engine, {"surface_query": {"node": "1-4-3-1"}})
        (said,) = envelope["surface_payload"]["panels"]
        self.assertIn("keeps no instance's tree", said["panel_payload"]["notice"])
        self.assertEqual(ui_contract.problems(envelope["surface_payload"]), [])

    def test_no_store_at_all_is_the_tools(self) -> None:
        (tools,) = shell_envelope(Engine.open(None), {"surface_query": {}})["surface_payload"]["panels"]
        self.assertEqual(tools["tool_id"], "tools")

    def test_a_tree_that_cannot_be_read_is_said_above_the_tools(self) -> None:
        engine = Engine.open(self.db)
        broken = system_tree.SystemTreeError("the row 4-7-1 is not a seat")
        with mock.patch.object(system_tree, "keepers", return_value=("0-0-0-0-0-0-0-0-0-0",)), \
                mock.patch.object(system_tree, "load", side_effect=broken):
            said, tools = shell_envelope(engine, {"surface_query": {}})["surface_payload"]["panels"]
        self.assertEqual(tools["tool_id"], "tools")
        self.assertEqual(said["panel_payload"]["notice"],
                         "This instance's tree cannot be read: the row 4-7-1 is not a seat.")

    def test_a_store_that_keeps_several_asks_whose_is_meant(self) -> None:
        engine = Engine.open(self.db)
        with mock.patch.object(system_tree, "keepers", return_value=("1-1", "1-2")), \
                mock.patch.object(system_tree, "load", return_value="the tree of 1-2") as loaded:
            said, tools = shell_envelope(engine, {"surface_query": {}})["surface_payload"]["panels"]
            self.assertEqual(tools["tool_id"], "tools")
            self.assertIn("msn_filter", said["panel_payload"]["notice"])
            self.assertIn("1-1, 1-2", said["panel_payload"]["notice"])
            self.assertEqual(instance_page.load(engine)[0], None)
            loaded.assert_not_called()
            self.assertEqual(instance_page.load(engine, msn_id="1-2"), ("the tree of 1-2", ""))
            self.assertEqual(loaded.call_args.kwargs["msn_id"], "1-2")
            loaded.reset_mock()
            self.assertEqual(instance_page.load(engine, msn_id="9-9"), (None, ""),
                             "an instance that keeps none is an ordinary store")
            loaded.assert_not_called()


@unittest.skipIf(flask is None, "the local host needs Flask (micyte[ui])")
class OverTheLocalHost(unittest.TestCase):
    def test_the_page_carries_the_node_to_the_shell_and_the_shell_answers_it(self) -> None:
        from micyte.ui.local_host import create_local_app

        provision_home(self)
        client = create_local_app(self.engine).test_client()
        page = client.get("/portal/compendium?node=1-4-3-1")
        self.assertEqual(page.status_code, 200)
        self.assertIn('"surface_query": {"node": "1-4-3-1"}', page.get_data(as_text=True))
        answered = client.post("/portal/api/v2/shell", json={
            "schema": "mycite.v2.portal.shell.request.v1", "surface_query": {"node": "1-4-3-1"}})
        self.assertEqual(answered.status_code, 200)
        (log,) = answered.get_json()["surface_payload"]["panels"]
        self.assertEqual(log["panel_payload"]["count_label"], "5 of 12 entries filled")

    def test_the_address_a_card_opens_a_document_at_leads_to_this_page(self) -> None:
        """A node's card names the reader a hosting portal serves. This host has no such
        reader: it sends the browser to the document on the instance's own page."""
        from micyte.state_machine.portal_shell.shell_schemas import WORKBENCH_UI_TOOL_ROUTE
        from micyte.tools.lcl_editor import _document_href
        from micyte.ui.local_host import NOT_OPENED, create_local_app

        provision_home(self)
        store = self.engine.store
        msn = system_tree.load(store, BASE).msn_id
        client = create_local_app(self.engine).test_client()

        def asked(sandbox: str, name: str):
            document_id = store.document_id_for(tenant_id=system_tree.TENANT, sandbox=sandbox,
                                                name=name, msn_id=msn)
            self.assertTrue(document_id, (sandbox, name))
            href = _document_href(sandbox, document_id)
            self.assertTrue(href.startswith(WORKBENCH_UI_TOOL_ROUTE + "?"), href)
            return client.get(href)

        sent = asked("climate", "anchor")
        self.assertEqual((sent.status_code, sent.headers["Location"]),
                         (302, "/portal/compendium?node=1-4-3&held=anchor"))
        sent = asked("climate", "hall_thermometer")
        self.assertEqual((sent.status_code, sent.headers["Location"]),
                         (302, "/portal/compendium?node=1-4-3-1"))
        listed = client.get(f"{WORKBENCH_UI_TOOL_ROUTE}?sandbox_filter=climate&view=list")
        self.assertEqual((listed.status_code, listed.headers["Location"]),
                         (302, "/portal/compendium?node=1-4-3"))
        # What it cannot open is said in a sentence, and nothing is drawn as if it had.
        for query in ("?sandbox_filter=garden", "", "?sandbox_filter=climate&document=nothing"):
            with self.subTest(query=query):
                refused = client.get(WORKBENCH_UI_TOOL_ROUTE + query)
                self.assertEqual(refused.status_code, 404)
                self.assertEqual(refused.get_data(as_text=True).strip(), NOT_OPENED)
        # Asked for under another site's name, it is answered as every route here is.
        elsewhere = client.get(f"{WORKBENCH_UI_TOOL_ROUTE}?sandbox_filter=climate",
                               headers={"Host": "attacker.example"})
        self.assertEqual(elsewhere.status_code, 403)


if __name__ == "__main__":
    unittest.main()
