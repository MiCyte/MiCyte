"""The CRM: Quiar renamed, its tabs re-cut (2026-11-29).

The operator: "rename the `Quiar` application to `CRM` and use the handshake glyph … I'd like
the home tab to be a dashboard of sorts that shows the calendar, an area to add a new job, or
add a new contact entry. The contact tab should be just a simple redesigned surface for listing
the contacts in alphabetical order … The calendar tab is useless and can be removed … for the
local domain tab, move it to the last in the tab order."

The hub's id stays `quiar`: install records, rail pins and package locks name it, and a rename
of an id is a re-key nobody asked for. What a person sees changes: the label, the glyph, the
tabs and their order, the page it opens on.
"""

from __future__ import annotations

import unittest
from pathlib import Path

from micyte.state_machine.portal_shell.icon_sprite import SYMBOLS
from micyte.tools import quiar
from micyte.tools._crm_home_pane import HomePane
from micyte.tools._packages import micyte_packages
from micyte.tools.contacts_manager import BOOK_FACES, TABLE_FACES, ContactsManager

LEAFLETS = Path(quiar.__file__).resolve().parents[1] / "ui" / "static" / "icons" / "leaflets"


class TheHub(unittest.TestCase):
    def test_it_is_called_crm_and_keeps_its_id(self) -> None:
        self.assertEqual((quiar.TOOL_ID, quiar.Quiar.label), ("quiar", "CRM"))
        package = next(p for p in micyte_packages() if p.package_id == "quiar")
        self.assertEqual(package.label, "CRM")

    def test_the_tabs_open_on_home_and_end_on_the_domain(self) -> None:
        self.assertEqual([t[0] for t in quiar.TABS],
                         ["home", "jobs", "contacts", "canvass", "domain"])
        self.assertEqual(quiar.DEFAULT_TAB, "home")
        self.assertNotIn("calendar", [t[0] for t in quiar.TABS])

    def test_home_composes_both_pages_writers(self) -> None:
        # The month is the calendar's own payload (`calendar_and_jobs`), not a built pane.
        self.assertIs(dict((t, f) for t, _l, f in quiar.TABS)["home"], HomePane)
        self.assertEqual(set(HomePane.composes), {"job_manager", "contacts_manager"})
        for tool_id in HomePane.composes:
            self.assertIn(tool_id, quiar.COMPOSES)

    def test_contacts_is_the_book_and_the_plain_tool_keeps_its_table(self) -> None:
        tab = dict((t, f) for t, _l, f in quiar.TABS)["contacts"]()
        self.assertIsInstance(tab, ContactsManager)
        self.assertEqual(tab.faces, BOOK_FACES)
        self.assertEqual(BOOK_FACES[0][0], "list")
        self.assertEqual(ContactsManager().faces, TABLE_FACES)

    def test_it_wears_the_handshake_and_nothing_else_does(self) -> None:
        self.assertEqual(SYMBOLS["quiar"], "handshake")
        self.assertEqual([k for k, v in SYMBOLS.items() if v == "handshake"], ["quiar"])
        self.assertTrue((LEAFLETS / "0000-00-00.artifact-icon.mycite-ui.handshake.svg").is_file())


if __name__ == "__main__":
    unittest.main()
