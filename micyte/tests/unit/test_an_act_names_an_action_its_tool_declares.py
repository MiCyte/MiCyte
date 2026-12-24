"""An ACT names an action its tool declares, and a door it does not perform.

``Act`` is the declaration a tool makes beside its ``writes``: what a person may DO to a
document of an archetype from its drawing (a button on a person's profile), the
route the host answers it at and the action word that route dispatches on. The viewscope
payload carries the acts of the archetype it draws, so every face drawing a profile offers
the same buttons — and ``acts_for_archetype`` is where the rule is held: an act's action
must be one the SAME tool's ``writes`` declare, because the gate judges the action, and a
button posting an undeclared action is one every press of which is denied.

No tool this build ships declares one today (the contacts tool's "Send confirmation" was
the first, and went with the confirmation link on 2026-12-04), so the rule is held here on
tools made for the test.
"""

from __future__ import annotations

import dataclasses
import unittest
from types import SimpleNamespace
from unittest import mock

from micyte.ports.datum_write_policy import DeclaredWrite
from micyte.tools import Act, _registry, acts_for_archetype
from micyte.tools._editable_table import post_action
from micyte.tools.contacts_manager import CONTACT_ARCHETYPE, ContactsManager


def _act(**over) -> Act:
    kw = dict(archetype="a_profile", key="do", label="Do", title="Do it",
              route="/portal/api/v2/things/do", action="do_thing")
    kw.update(over)
    return Act(**kw)


def _tool(tool_id: str, *, acts=(), writes=(), applies=("a_profile",)):
    return SimpleNamespace(tool_id=tool_id, acts=tuple(acts),
                           writes=tuple(DeclaredWrite(document_kind="thing", action=a) for a in writes),
                           applies_to_archetype=tuple(applies))


class AnActIsAWholeDeclaration(unittest.TestCase):
    def test_every_part_that_addresses_it_is_required(self) -> None:
        for part in ("archetype", "key", "label", "route", "action"):
            with self.subTest(part=part), self.assertRaises(ValueError):
                _act(**{part: "  "})

    def test_the_title_the_icon_and_the_prompt_are_optional(self) -> None:
        act = _act(title="", icon="", confirm="")
        self.assertEqual(act.title, "")
        self.assertEqual(act.icon, "")
        self.assertEqual(act.confirm, "")

    def test_it_is_frozen(self) -> None:
        with self.assertRaises(dataclasses.FrozenInstanceError):
            _act().key = "other"  # type: ignore[misc]

    def test_its_payload_is_what_a_face_needs_and_nothing_about_the_archetype(self) -> None:
        """The payload rides on a drawing that already knows its archetype."""
        payload = _act(icon="mail", confirm="Really?").as_payload()
        self.assertEqual(payload, {
            "key": "do", "label": "Do", "title": "Do it", "route": "/portal/api/v2/things/do",
            "action": "do_thing", "icon": "mail", "confirm": "Really?",
        })


class TheSeamHoldsTheRule(unittest.TestCase):
    def _with(self, *tools):
        return mock.patch.object(_registry, "all_tools", return_value=list(tools))

    def test_an_act_whose_action_the_tool_does_not_write_is_refused(self) -> None:
        with self._with(_tool("t", acts=[_act(action="undeclared")], writes=["do_thing"])):
            with self.assertRaises(ValueError) as caught:
                acts_for_archetype("a_profile")
        self.assertIn("undeclared", str(caught.exception))

    def test_an_act_on_an_archetype_the_tool_does_not_draw_is_refused(self) -> None:
        with self._with(_tool("t", acts=[_act()], writes=["do_thing"], applies=("other",))):
            with self.assertRaises(ValueError):
                acts_for_archetype("a_profile")

    def test_only_the_acts_of_the_archetype_asked_for_are_answered(self) -> None:
        tool = _tool("t", acts=[_act(), _act(archetype="b_profile", key="other")],
                     writes=["do_thing"], applies=("a_profile", "b_profile"))
        with self._with(tool):
            self.assertEqual([a.key for a in acts_for_archetype("a_profile")], ["do"])
            self.assertEqual([a.key for a in acts_for_archetype("b_profile")], ["other"])
            self.assertEqual(acts_for_archetype("c_profile"), [])
            self.assertEqual(acts_for_archetype(""), [])

    def test_two_tools_acts_arrive_in_one_order_for_every_face(self) -> None:
        later = _tool("zeta", acts=[_act(key="b")], writes=["do_thing"])
        earlier = _tool("alpha", acts=[_act(key="c"), _act(key="a")], writes=["do_thing"])
        with self._with(later, earlier):
            first = [a.key for a in acts_for_archetype("a_profile")]
        with self._with(earlier, later):
            second = [a.key for a in acts_for_archetype("a_profile")]
        self.assertEqual(first, second)
        self.assertEqual(first, sorted(first))

    def test_a_tool_with_no_acts_is_read_without_complaint(self) -> None:
        with self._with(SimpleNamespace(tool_id="bare")):
            self.assertEqual(acts_for_archetype("a_profile"), [])


class TheContactsToolOffersNoAct(unittest.TestCase):
    """The contacts tool was the first to declare an act: "Send confirmation", the
    confirmation link's send (2026-10-28). The link was removed on 2026-12-04, and with it
    the act and the write behind it. Nothing a person can press on a contact mails anybody."""

    def test_no_act_on_the_contact_archetype(self) -> None:
        self.assertEqual(acts_for_archetype(CONTACT_ARCHETYPE), [])
        self.assertEqual(tuple(getattr(ContactsManager(), "acts", ())), ())

    def test_the_tool_declares_the_save_and_the_tags_and_nothing_that_sends(self) -> None:
        tool = ContactsManager()
        self.assertEqual({w.action for w in tool.writes}, {"save_contact", "set_tags"})
        self.assertEqual({w.document_kind for w in tool.writes}, {"contact"})


class ARowActionCarriesItsDoor(unittest.TestCase):
    def test_a_post_action_may_name_its_own_route(self) -> None:
        action = post_action("send", label="Send",
                             route="/portal/api/v2/contacts/x", extra={"action": "x"},
                             confirm="Send?")
        self.assertEqual(action["mode"], "post")
        self.assertEqual(action["route"], "/portal/api/v2/contacts/x")
        self.assertEqual(action["extra"], {"action": "x"})
        self.assertEqual(action["confirm"], "Send?")

    def test_a_post_action_without_one_keeps_the_tables_save_route(self) -> None:
        self.assertEqual(post_action("k", label="L", extra={"action": "x"})["route"], "")


if __name__ == "__main__":
    unittest.main()
