"""Every declared app that governs a channel gets a Channel tab, and nothing declares it.

Operator, 2026-11-11: channel interfaces *"should be a defaulted 'channel' tab under any
governing channel application"*, showing *"what a … alias profile interface would see … from
within a window"*. A channel names its governor (``governed_by``); the declared hub finds it at
request time and draws :func:`micyte.channels.preview.channel_preview` before Domain.
"""

from __future__ import annotations

import unittest
from pathlib import Path
from typing import Any

from micyte import channels
from micyte.channels.preview import (
    CONTAINER,
    channel_preview,
    channels_governed_by,
    without_doors,
)
from micyte.engine import Engine
from micyte.tools import _registry as R

STORE = Path("sample.sqlite3")  # never opened: the sample channel reads nothing


class _Governed:
    """A closed channel with a per-member reading, governed by Director ~ Instances."""

    channel_id = "sample_governed"
    label = "Sample Body"
    summary = "A sample closed channel."
    access = "closed"
    sandbox = "sample"
    tabs = ("standing",)
    channel_type = "assembly"
    governed_by = ("director", "instances")
    wants_viewer_identity = True

    def __init__(self) -> None:
        self.asked_as: list[str] = []

    def preview_viewers(self, engine: Any) -> list[tuple[str, str]]:
        return [("member-1", "First Member"), ("member-2", "Second Member")]

    def build_panel_payload(self, *, viewer_msn: str = "", **_: Any) -> dict[str, Any]:
        self.asked_as.append(viewer_msn)
        return {"container": "sample_session", "viewer": {
            "msn": viewer_msn, "services_door": "/member/services",
            "tabs": [{"id": "pay", "card_door": "/member/card", "label": "Pay"}]}}


def _director(variant: str, query: dict[str, str] | None = None) -> dict[str, Any]:
    from micyte.tools.director import DECLARATION

    hub = R.get("director")
    assert hub is not None
    return hub.build_panel_payload(engine=Engine.open(None), sandbox_id="sample", document_id="",
                                   datum_address="",
                                   extra_query={DECLARATION.variant_param: variant, **(query or {})})


class TheTab(unittest.TestCase):
    def setUp(self) -> None:
        self.channel = channels.register(_Governed())

    def tearDown(self) -> None:
        channels.CHANNEL_REGISTRY.pop(_Governed.channel_id, None)

    def test_the_governing_configuration_draws_a_channel_tab_before_domain(self) -> None:
        self.assertIn(self.channel, channels_governed_by("director", "instances"))
        ids = [t["id"] for t in _director("instances")["tabs"]]
        self.assertIn("channel", ids)
        self.assertEqual(ids[-2:], ["channel", "domain"])

    def test_a_configuration_that_governs_nothing_draws_none(self) -> None:
        self.assertNotIn(self.channel, channels_governed_by("director", "registrar"))
        self.assertNotIn("channel", [t["id"] for t in _director("registrar")["tabs"]])

    def test_the_tab_stands_exactly_while_something_is_governed(self) -> None:
        # A host may register a channel of its own that names the same governor, so the
        # rule is asserted as the equivalence, not as an absence.
        channels.CHANNEL_REGISTRY.pop(_Governed.channel_id)
        self.assertNotIn(self.channel, channels_governed_by("director", "instances"))
        ids = [t["id"] for t in _director("instances")["tabs"]]
        self.assertEqual("channel" in ids, bool(channels_governed_by("director", "instances")))


class TheWindow(unittest.TestCase):
    def setUp(self) -> None:
        self.channel = _Governed()

    def _pane(self, query: dict[str, str] | None = None) -> dict[str, Any]:
        return channel_preview([self.channel], {"authority_db_file": STORE, "query": query or {},
                                                "schema": "sample"})

    def test_the_window_holds_the_channels_own_session_for_the_chosen_member(self) -> None:
        pane = self._pane({"channel_viewer": "member-2"})
        self.assertEqual(pane["container"], CONTAINER)
        self.assertEqual(pane["viewers"]["current"], "member-2")
        self.assertEqual([o["value"] for o in pane["viewers"]["options"]], ["member-1", "member-2"])
        self.assertEqual(self.channel.asked_as, ["member-2"])
        self.assertEqual(pane["window"]["title"], "What Second Member sees")
        self.assertEqual(pane["window"]["session"]["container"], "sample_session")
        self.assertEqual(pane["channel"]["type"]["id"], "assembly")

    def test_an_unknown_member_falls_back_to_the_first(self) -> None:
        self.assertEqual(self._pane({"channel_viewer": "nobody"})["viewers"]["current"], "member-1")

    def test_the_window_is_read_only_no_door_survives_at_any_depth(self) -> None:
        session = self._pane()["window"]["session"]
        self.assertTrue(session["preview"])
        self.assertNotIn("services_door", session["viewer"])
        self.assertEqual(session["viewer"]["tabs"], [{"id": "pay", "label": "Pay"}])

        def doors(value: Any) -> list[str]:
            if isinstance(value, dict):
                return [k for k in value if k.endswith("_door")] + [
                    d for v in value.values() for d in doors(v)]
            if isinstance(value, list):
                return [d for v in value for d in doors(v)]
            return []

        self.assertEqual(doors(session), [])
        self.assertEqual(without_doors({"a_door": 1, "b": [{"c_door": 2, "d": 3}]}), {"b": [{"d": 3}]})

    def test_a_channel_with_no_member_says_so_rather_than_drawing_an_empty_window(self) -> None:
        self.channel.preview_viewers = lambda db: []  # type: ignore[method-assign]
        pane = self._pane()
        self.assertNotIn("window", pane)
        self.assertIn("no member", pane["empty_text"])

    def test_an_app_that_governs_nothing_says_so(self) -> None:
        pane = channel_preview([], {"query": {}})
        self.assertNotIn("window", pane)
        self.assertTrue(pane["empty_text"])


if __name__ == "__main__":
    unittest.main()
