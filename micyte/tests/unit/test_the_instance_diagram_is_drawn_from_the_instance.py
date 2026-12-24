"""The instance's facts are its own, and say what each seam is doing.

`micyte.tools.instance_diagram.instance_diagram` turns an instance's installed apps, its
sandboxes, its port bindings and its extensions into the facts the instance's drawing is
drawn from (`micyte.tools.instance_graph`, held by
`test_the_instance_is_drawn_as_a_graph.py`). The rules a reader relies on:

* a socket appears for exactly the seams an app employs or a binding fills, in one order;
* its state is ``open`` / ``refused`` / ``working``, and ``refused`` — bound, not yet allowed —
  is kept distinct from both, because it is the correct resting state rather than a fault;
* every app's sandbox is drawn, so no app points at nothing;
* STATIC facts carry no address to open;
* the group the page was asked to draw open is one of the page's own, or none.
"""

from __future__ import annotations

import unittest

from micyte.state_machine.portal_shell.shell_schemas import UTILITIES_GROUPS
from micyte.tools.instance_diagram import (
    DEFAULT_BADGE,
    PORT_BADGES,
    SOCKET_OPEN,
    SOCKET_REFUSED,
    SOCKET_WORKING,
    instance_diagram,
)

APPS = [
    {"id": "notes", "label": "Notes", "icon_id": "oveure", "sandbox": "notes",
     "employs": ["ai_provider", "email_provider"], "href": "/apps/notes"},
    {"id": "jobs", "label": "Jobs", "icon_id": "quiar", "sandbox": "jobs",
     "employs": [], "href": "/apps/jobs"},
]
PORT_ORDER = ["email_provider", "sms_provider", "ai_provider", "site_hosting"]


def _diagram(**kw):
    args = {"msn_id": "9-9-9-9", "title": "Example", "apps": APPS,
            "sandboxes": ["home", "notes"], "port_order": PORT_ORDER}
    args.update(kw)
    return instance_diagram(**args)


class TheSocketsAreTheSeamsInUse(unittest.TestCase):
    def test_a_socket_for_each_employed_seam_in_the_builds_order(self) -> None:
        sockets = _diagram()["sockets"]
        self.assertEqual([s["port_id"] for s in sockets], ["email_provider", "ai_provider"])
        self.assertEqual(sockets[1]["employed_by"], ["notes"])

    def test_a_bound_seam_nothing_employs_is_still_drawn(self) -> None:
        sockets = _diagram(bindings=[{"port_id": "site_hosting", "adapter_id": "host",
                                      "authorized": True}])["sockets"]
        self.assertIn("site_hosting", [s["port_id"] for s in sockets])

    def test_each_socket_wears_its_kinds_badge(self) -> None:
        for socket in _diagram()["sockets"]:
            self.assertEqual(socket["badge"], PORT_BADGES[socket["port_id"]])
        odd = _diagram(apps=[{"id": "x", "employs": ["telepathy"]}])["sockets"]
        self.assertEqual(odd[0]["badge"], DEFAULT_BADGE)

    def test_a_seam_of_no_known_kind_wears_a_socket_not_a_plug(self) -> None:
        """The plug is what an EXTENSION wears (the operator's sketch, 2026-11-17). A port
        of a kind this table does not name is still a port."""
        self.assertEqual(DEFAULT_BADGE, "socket")
        self.assertNotIn("plug", PORT_BADGES.values())


class ASocketSaysWhatItIsDoing(unittest.TestCase):
    def test_open_refused_and_working_are_three_answers(self) -> None:
        sockets = {s["port_id"]: s for s in _diagram(bindings=[
            {"port_id": "ai_provider", "adapter_id": "claude", "authorized": False},
            {"port_id": "email_provider", "adapter_id": "mailer", "authorized": True},
        ])["sockets"]}
        self.assertEqual(sockets["ai_provider"]["state"], SOCKET_REFUSED)
        self.assertEqual(sockets["email_provider"]["state"], SOCKET_WORKING)
        self.assertEqual(_diagram()["sockets"][0]["state"], SOCKET_OPEN)
        self.assertNotIn("fault", sockets["ai_provider"]["state_text"])

    def test_an_adapter_the_caller_did_not_list_is_still_a_provider(self) -> None:
        providers = _diagram(bindings=[{"port_id": "ai_provider", "adapter_id": "claude",
                                        "authorized": False}])["providers"]
        self.assertEqual([(p["id"], p["fills"]) for p in providers], [("claude", ["ai_provider"])])

    def test_a_provider_fills_only_what_a_binding_here_says(self) -> None:
        providers = {p["id"]: p for p in _diagram(
            providers=[{"id": "claude", "label": "Claude", "ports": ["ai_provider"]},
                       {"id": "mailer", "label": "Mailer", "ports": ["email_provider"]},
                       {"id": "texts", "label": "Texts", "ports": ["sms_provider"]}],
            bindings=[{"port_id": "ai_provider", "adapter_id": "claude", "authorized": True}],
        )["providers"]}
        self.assertEqual(providers["claude"]["fills"], ["ai_provider"])
        # Installed, able to fill an open socket here, and bound to nothing: no line.
        self.assertEqual((providers["mailer"]["fills"], providers["mailer"]["can_fill"]),
                         ([], ["email_provider"]))
        # Nothing here employs text messages, so that extension is not in this picture.
        self.assertNotIn("texts", providers)


class EveryAppPointsAtASandboxTheFigureShows(unittest.TestCase):
    def test_an_apps_sandbox_missing_from_the_list_is_added(self) -> None:
        sandboxes = {s["id"]: s for s in _diagram()["sandboxes"]}
        self.assertEqual(set(sandboxes), {"home", "notes", "jobs"})
        self.assertEqual(sandboxes["jobs"]["apps"], ["jobs"])


class AStaticDiagramHasNothingToOpen(unittest.TestCase):
    def test_no_href_survives(self) -> None:
        diagram = _diagram(static=True, ports_href="/ports", providers=[{"id": "claude", "ports": ["ai_provider"],
                                                    "href": "/ports"}],
                           sandboxes=[{"id": "home", "href": "/data?sandbox=home"}])
        self.assertTrue(diagram["static"])
        hrefs = [row.get("href") for key in ("apps", "sandboxes", "providers", "sockets")
                 for row in diagram[key]]
        self.assertTrue(hrefs)
        self.assertEqual(set(hrefs), {""})

    def test_the_full_diagram_keeps_them(self) -> None:
        self.assertEqual(_diagram()["apps"][0]["href"], "/apps/notes")


class TheGroupDrawnOpenIsOneOfThePagesOwn(unittest.TestCase):
    def test_each_of_them_is_carried(self) -> None:
        # Four until 2026-12-11; the graph's Settings level made five, and Devices six on
        # 2026-12-12 (the chip of his picture). The list is the page's (`UTILITIES_GROUPS`).
        self.assertEqual(set(UTILITIES_GROUPS),
                         {"apps", "ports", "extensions", "sandboxes", "settings", "devices"})
        for group in UTILITIES_GROUPS:
            with self.subTest(group=group):
                self.assertEqual(_diagram(open_group=group)["open_group"], group)

    def test_nothing_asked_is_nothing_open(self) -> None:
        self.assertEqual(_diagram()["open_group"], "")

    def test_a_group_no_renderer_draws_is_not_named(self) -> None:
        for off in ("wallet", "Ports", "port", "msn_profile"):
            with self.subTest(off=off):
                self.assertEqual(_diagram(open_group=off)["open_group"], "")

    def test_static_facts_still_say_which_group_was_asked_for(self) -> None:
        """Lite draws nothing selectable; the menu row a free account pressed still has to
        land somewhere, so the group it named is kept and that part's level is drawn."""
        self.assertEqual(_diagram(static=True, open_group="extensions")["open_group"],
                         "extensions")


class TheSummaryIsTheFiguresTextAlternative(unittest.TestCase):
    def test_counts_read_as_a_sentence(self) -> None:
        self.assertEqual(_diagram()["summary"],
                         "2 apps in 3 sandboxes; 2 seams opened outward, 0 filled.")
        empty = instance_diagram(msn_id="9-9-9-9")
        self.assertEqual(empty["summary"], "0 apps in 0 sandboxes; no seams opened outward.")


if __name__ == "__main__":
    unittest.main()
