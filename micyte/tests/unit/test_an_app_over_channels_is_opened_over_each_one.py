"""An app OVER CHANNELS is opened over the channels nobody wrote a configuration for.

The owner, 2026-12-10, of Channel Admin: *"it's a channel admin app … I'll use this for
interfacing with multiple sandboxes … (Depending on the type of channel, content, or
configuration for a sandbox, tabs or structure, etc. might differ.)"* Until this, a channel
reached the app's selector only when a module registered a configuration for it
(`register_app_variant`), so a channel a sandbox declared from its own document had no place
there until somebody wrote one. `AppDeclaration.over_channels` gives each such channel a
configuration: its Channel tab, and its own sandbox's tree.

WHAT THESE DEFEND, on a throwaway app (no host is imported here):

* **A channel app nobody draws is offered**, after every written configuration, under the
  channel's own id and name, with its kind in the option's note. The default stays the first
  written configuration, and a channel that is gone is no longer offered.
* **What already draws a channel is not repeated**: one this app governs under a
  configuration it has (or under none), and one governed by an app a configuration carries
  (`AppVariant.governs`). A protocol surface (no kind) is no channel app and is given nothing.
* **A channel that names no keeper is given nothing.** That is one a module registers as a
  class; where it keeps what it reads is its own business, and its module places it.
* **Choosing it draws that channel and no other**, and the channel's own sandbox's tree only
  over the instance that keeps the channel: the same sandbox name over another instance
  would be another party's tree.
* **Its id is the channel's**, so a configuration somebody writes under that id later answers
  the same address; an id a written configuration already holds is not taken from it.
* **An app that is not over channels gains nothing**, which is every app that does not say so.
* **Channel Admin says so.**
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from micyte import channels
from micyte.engine import Engine
from micyte.ports.tool_package import ToolRequirement
from micyte.tools import _declared_hub
from micyte.tools import _registry as R
from micyte.tools._declared_hub import (
    AppDeclaration,
    AppVariant,
    Family,
    declared_hub,
    register_app_variant,
)

TOOL_ID = "sample_channels_app"
OTHER_APP = "sample_carried_app"
#: Synthetic msns: the portal's own, and one it hosts.
HOST = "3-2-3-99-1"
HOSTED = "3-2-3-99-2"


def _pane(name: str):
    return lambda context: {"container": "probe", "drawn": name}


WRITTEN = (
    AppVariant(id="first", name="First",
               families=(Family("one", "One", pane=_pane("one")),), domain_sandbox="alpha"),
    AppVariant(id="second", name="Second",
               families=(Family("two", "Two", pane=_pane("two")),), domain_sandbox="beta"),
)
CARRIES = AppVariant(id="carried", name="Carried",
                     families=(Family("three", "Three", pane=_pane("three")),),
                     domain_sandbox="gamma", governs=OTHER_APP)


class _Channel:
    """A channel app as a sandbox declares one: it names the instance that keeps it.
    ``host_msn=""`` is one a module registers as a class, which names none."""

    summary = "A sample channel."
    tabs = ("feed",)

    def __init__(self, channel_id: str, label: str, *, kind: str = "broadcast",
                 sandbox: str = "delta", governed_by: tuple[str, ...] = (),
                 host_msn: str = HOST) -> None:
        self.channel_id, self.label, self.channel_type = channel_id, label, kind
        self.sandbox, self.governed_by, self.access = sandbox, governed_by, "open"
        if host_msn:
            self.host_msn = host_msn

    def build_panel_payload(self, **_: Any) -> dict[str, Any]:
        return {"container": "sample_session", "of": self.channel_id}


class _TablesSetAside(unittest.TestCase):
    """Every test starts with no channel, no host addition and no rename, and ends with what
    was there (a combined run imports a host that registers its own)."""

    over_channels = True

    def setUp(self) -> None:
        for table in (_declared_hub._HOST_VARIANTS, _declared_hub._RELABELS,
                      channels.CHANNEL_REGISTRY, R.TOOL_REGISTRY):
            patcher = mock.patch.dict(table, clear=table is not R.TOOL_REGISTRY)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.declaration = AppDeclaration(
            tool_id=TOOL_ID, label="Sample", summary="a sample app", icon="sample",
            families=tuple(f for v in WRITTEN for f in v.families), variants=WRITTEN,
            over_channels=self.over_channels, requires=ToolRequirement(), default_tab="one")
        self.hub = declared_hub(self.declaration)
        R.register(self.hub())

    def offered(self) -> list[str]:
        return [v.id for v in self.declaration.configurations()]

    def draw(self, asked: str = "", *, own: str | None = None, in_focus: str = "") -> dict[str, Any]:
        query: dict[str, Any] = {self.declaration.variant_param: asked} if asked else {}
        if in_focus:
            query["msn_filter"] = in_focus
        drawn: list[str] = []

        class Recorder:
            tool_id = "lcl_editor"

            def build_panel_payload(self, **kwargs: Any) -> dict[str, Any]:
                drawn.append(kwargs["sandbox_id"])
                return {"container": "domain_surface", "sandbox_id": kwargs["sandbox_id"]}

        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(_declared_hub, "LclEditorViewer", Recorder):
            if own is not None:
                (Path(tmp) / "config.json").write_text(json.dumps({"msn_id": own}),
                                                       encoding="utf-8")
            payload = self.hub().build_panel_payload(
                engine=Engine.open(None), sandbox_id="shell", document_id="", datum_address="",
                extra_query=query, host_context={"private_dir": tmp if own is not None else ""})
        payload["_domain_drawn"] = drawn
        return payload

    def tabs(self, asked: str, **where: Any) -> tuple[list[str], list[str]]:
        payload = self.draw(asked, **where)
        return [t["id"] for t in payload["tabs"]], payload["_domain_drawn"]


class AChannelNobodyDrawsIsOffered(_TablesSetAside):
    def test_after_every_written_configuration_under_its_own_id_and_name(self) -> None:
        self.assertEqual(self.offered(), ["first", "second"])
        channels.register(_Channel("sample_feed", "Sample Feed"))
        register_app_variant(TOOL_ID, CARRIES)
        self.assertEqual(self.offered(), ["first", "second", "carried", "sample_feed"])
        option = self.draw()["app_selector"]["options"][-1]
        self.assertEqual((option["value"], option["label"]), ("sample_feed", "Sample ~ Sample Feed"))
        self.assertEqual(option["note"], "Broadcast channel on the delta sandbox.")

    def test_the_note_names_the_channels_kind(self) -> None:
        channels.register(_Channel("sample_body", "Body", kind="assembly", sandbox=""))
        given = self.declaration.configurations()[-1]
        self.assertEqual((given.channel, given.summary), ("sample_body", "Assembly channel."))
        self.assertEqual(given.families, ())

    def test_channels_are_offered_in_the_order_of_their_ids(self) -> None:
        channels.register(_Channel("sample_b", "B"))
        channels.register(_Channel("sample_a", "A"))
        self.assertEqual(self.offered()[2:], ["sample_a", "sample_b"])

    def test_the_default_is_still_the_first_written_configuration(self) -> None:
        channels.register(_Channel("a_sample_first_by_id", "Early"))
        self.assertEqual(self.draw()["app_selector"]["current"], "first")
        self.assertEqual(self.draw("no-such")["app_selector"]["current"], "first")

    def test_one_that_is_gone_is_not_offered_and_its_address_opens_the_default(self) -> None:
        channels.register(_Channel("sample_feed", "Sample Feed"))
        self.assertEqual(self.draw("sample_feed")["app_selector"]["current"], "sample_feed")
        del channels.CHANNEL_REGISTRY["sample_feed"]
        self.assertEqual(self.offered(), ["first", "second"])
        self.assertEqual(self.draw("sample_feed")["app_selector"]["current"], "first")


class WhatAlreadyDrawsAChannelIsNotRepeated(_TablesSetAside):
    def test_one_this_app_governs_under_a_configuration_it_has(self) -> None:
        channels.register(_Channel("sample_own", "Own", governed_by=(TOOL_ID, "second")))
        self.assertEqual(self.offered(), ["first", "second"])
        self.assertIn("channel", self.tabs("second")[0], "and that configuration draws it")

    def test_one_this_app_governs_under_no_configuration(self) -> None:
        channels.register(_Channel("sample_own", "Own", governed_by=(TOOL_ID,)))
        self.assertEqual(self.offered(), ["first", "second"])
        self.assertIn("channel", self.tabs("first")[0], "every configuration draws it")

    def test_one_governed_by_an_app_a_configuration_carries(self) -> None:
        channels.register(_Channel("sample_theirs", "Theirs", governed_by=(OTHER_APP, "")))
        self.assertEqual(self.offered(), ["first", "second", "sample_theirs"],
                         "nobody carries its app yet")
        register_app_variant(TOOL_ID, CARRIES)
        self.assertEqual(self.offered(), ["first", "second", "carried"])

    def test_one_governed_under_a_configuration_this_app_does_not_have_is_offered(self) -> None:
        channels.register(_Channel("sample_lost", "Lost", governed_by=(TOOL_ID, "no-such")))
        self.assertEqual(self.offered(), ["first", "second", "sample_lost"])

    def test_a_protocol_surface_is_given_nothing(self) -> None:
        channels.register(_Channel("sample_protocol", "Protocol", kind=""))
        self.assertEqual(self.offered(), ["first", "second"])

    def test_one_a_module_registers_naming_no_keeper_is_given_nothing(self) -> None:
        """A class may read a roster that each of several hosted instances keeps. Given a
        configuration, it would draw the host's own sandbox of that name, which may be
        nobody's. Its module places it, as it must to give it families."""
        channels.register(_Channel("sample_class", "Class", host_msn=""))
        self.assertEqual(self.offered(), ["first", "second"])
        self.assertEqual(self.draw("sample_class")["app_selector"]["current"], "first")
        register_app_variant(TOOL_ID, AppVariant(id="sample_class", name="Class, Placed",
                                                 families=CARRIES.families))
        self.assertEqual(self.offered(), ["first", "second", "sample_class"])


class ChoosingItDrawsThatChannelAndItsTree(_TablesSetAside):
    def setUp(self) -> None:
        super().setUp()
        channels.register(_Channel("sample_feed", "Sample Feed", sandbox="delta"))
        channels.register(_Channel("sample_other", "Sample Other", sandbox="epsilon"))

    def test_the_channel_tab_draws_the_one_channel(self) -> None:
        payload = self.draw("sample_feed", own=HOST, in_focus=HOST)
        self.assertEqual(payload["title"], "Sample ~ Sample Feed")
        self.assertEqual([t["id"] for t in payload["tabs"]], ["channel", "domain"])
        self.assertEqual(payload["active_tab"], "channel")
        channel = payload["tabs"][0]["panel_payload"]
        self.assertEqual(channel["channel"]["channel_id"], "sample_feed")
        self.assertEqual(channel["channel"]["type"]["id"], "broadcast")
        self.assertNotIn("channels", channel, "no chooser: the configuration is the choice")
        self.assertEqual(channel["window"]["session"]["of"], "sample_feed")
        other = self.draw("sample_other", own=HOST, in_focus=HOST)
        self.assertEqual(other["tabs"][0]["panel_payload"]["channel"]["channel_id"], "sample_other")

    def test_its_tree_is_its_own_sandbox_over_the_instance_that_keeps_it(self) -> None:
        self.assertEqual(self.tabs("sample_feed", own=HOST, in_focus=HOST),
                         (["channel", "domain"], ["delta"]))

    def test_over_an_instance_that_does_not_keep_it_no_tree_is_drawn(self) -> None:
        self.assertEqual(self.tabs("sample_feed", own=HOST, in_focus=HOSTED), (["channel"], []))
        self.assertEqual(self.tabs("sample_feed"), (["channel"], []), "nor with no instance in focus")

    def test_one_a_hosted_instance_keeps_draws_its_tree_over_that_instance(self) -> None:
        channels.register(_Channel("sample_kept", "Kept", sandbox="zeta", host_msn=HOSTED))
        self.assertEqual(self.tabs("sample_kept", own=HOST, in_focus=HOST), (["channel"], []))
        self.assertEqual(self.tabs("sample_kept", own=HOST, in_focus=HOSTED),
                         (["channel", "domain"], ["zeta"]))

    def test_a_written_configuration_draws_its_domain_as_it_did(self) -> None:
        self.assertEqual(self.tabs("second", own=HOST, in_focus=HOST), (["two", "domain"], ["beta"]))
        self.assertEqual(self.tabs("second", own=HOST, in_focus=HOSTED), (["two", "domain"], ["shell"]))


class ItsIdIsTheChannels(_TablesSetAside):
    def test_a_configuration_written_under_that_id_answers_the_same_address(self) -> None:
        channels.register(_Channel("sample_feed", "Sample Feed", governed_by=(OTHER_APP, "")))
        self.assertEqual(self.offered(), ["first", "second", "sample_feed"])
        self.assertEqual(self.draw("sample_feed")["title"], "Sample ~ Sample Feed")
        register_app_variant(TOOL_ID, AppVariant(id="sample_feed", name="Feed, Written",
                                                 families=CARRIES.families, governs=OTHER_APP))
        self.assertEqual(self.offered(), ["first", "second", "sample_feed"])
        self.assertEqual(self.draw("sample_feed")["title"], "Sample ~ Feed, Written")
        self.assertEqual(self.tabs("sample_feed")[0], ["three", "channel", "domain"])

    def test_an_id_a_written_configuration_holds_is_not_taken_from_it(self) -> None:
        channels.register(_Channel("second", "Second Channel"))
        self.assertEqual(self.offered(), ["first", "second", "second-channel"])
        self.assertEqual(self.draw("second")["title"], "Sample ~ Second")
        given = self.draw("second-channel")
        self.assertEqual(given["title"], "Sample ~ Second Channel")
        self.assertEqual(given["tabs"][0]["panel_payload"]["channel"]["channel_id"], "second")


class AnAppThatIsNotOverChannelsGainsNone(_TablesSetAside):
    over_channels = False

    def test_a_channel_nobody_draws_is_not_offered(self) -> None:
        channels.register(_Channel("sample_feed", "Sample Feed"))
        self.assertEqual(self.offered(), ["first", "second"])
        self.assertEqual(self.draw("sample_feed")["app_selector"]["current"], "first")
        self.assertNotIn("channel", self.tabs("sample_feed")[0])


class ChannelAdminSaysSo(_TablesSetAside):
    def test_the_published_app_is_over_channels(self) -> None:
        from micyte.tools.director import DECLARATION, INSTANCES_VARIANT, REGISTRAR_VARIANT

        self.assertTrue(DECLARATION.over_channels)
        self.assertEqual([v.id for v in DECLARATION.configurations()],
                         [INSTANCES_VARIANT, REGISTRAR_VARIANT])
        channels.register(_Channel("sample_feed", "Sample Feed"))
        given = DECLARATION.configurations()[-1]
        self.assertEqual((given.id, given.name, given.channel),
                         ("sample_feed", "Sample Feed", "sample_feed"))


if __name__ == "__main__":
    unittest.main()
