"""PIM's strip is four heads: Home, Website, Email, Payment.

The owner, 2026-12-06: "I want PIM to organize the UI so that Design, Files, and Analytics
are all tabs under Website, then the order will be; Home, Website, Email, Payment. These
should all fit on one line with out the 'more' drop down."

A head is a GROUP of tabs (`GROUPS`), declared beside the tab table (`FEATURES`). The group
is presentation only: every id a client's switches, the URL, a deferred fetch or a Home tile
names is still the member's, which is what these tests hold beside the order.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from micyte.tools.pim_overview import FEATURE_IDS, FEATURES, GROUPS, PimOverview


def heads_of(rows: list[dict]) -> list[str]:
    """The strip's words, as the browser draws them: one per ungrouped row, one per group
    where its first member stands."""
    labels = {g["id"]: g["label"] for g in GROUPS}
    out: list[str] = []
    seen: set[str] = set()
    for row in rows:
        group = row.get("group", "")
        if not group:
            out.append(row["label"])
        elif group not in seen:
            seen.add(group)
            out.append(labels[group])
    return out


class TheStripIsFourHeads(unittest.TestCase):
    def test_home_website_email_payment(self) -> None:
        self.assertEqual(heads_of(list(FEATURES)), ["Home", "Website", "Email", "Payment"])

    def test_website_holds_the_site_and_payment_holds_the_money(self) -> None:
        members = {g["id"]: [f["label"] for f in FEATURES if f.get("group") == g["id"]]
                   for g in GROUPS}
        self.assertEqual(members["website"],
                         ["Analytics", "Design", "Authoring", "Files", "Domain"])
        # 2026-12-07, the owner: "Have the website tab open up on Analytics first." A
        # group opens on its first drawn member, so Analytics leads the row.
        self.assertEqual(members["payments"], ["Payment", "Donations"])

    def test_a_groups_members_stand_together(self) -> None:
        """The head stands where its first member does; a member further down would be
        drawn under a head the reader has already passed."""
        order = [f.get("group", "") for f in FEATURES]
        for group in {g for g in order if g}:
            at = [i for i, g in enumerate(order) if g == group]
            self.assertEqual(at, list(range(at[0], at[-1] + 1)), group)

    def test_a_group_is_never_a_tab(self) -> None:
        """A group id is the browser's only. Were it a tab's id, a stored switch or a
        `pim_tab` in a URL could name the group and open nothing."""
        ids = [g["id"] for g in GROUPS]
        self.assertFalse(set(ids) & FEATURE_IDS)
        self.assertEqual(len(ids), len(set(ids)))
        for row in FEATURES:
            self.assertIn(row.get("group", ""), {"", *ids}, row["id"])


class ThePayloadSaysTheGroups(unittest.TestCase):
    def _payload(self, **enabled: bool) -> dict:
        return PimOverview().build_panel_payload(
            sandbox_id="pim", host_context={"pim_features": {"enabled": enabled}})

    def test_each_tab_names_its_group_beside_its_own_id(self) -> None:
        payload = self._payload()
        self.assertEqual(payload["tab_query_param"], "pim_tab")
        by_id = {f["id"]: f.get("group", "") for f in FEATURES}
        for tab in payload["tabs"]:
            self.assertIn(tab["id"], FEATURE_IDS)
            self.assertEqual(tab.get("group", ""), by_id[tab["id"]], tab["id"])

    def test_only_a_group_with_something_drawn_is_named(self) -> None:
        """A head with nothing under it is a door to nowhere."""
        drawn = self._payload()
        groups = {t.get("group") for t in drawn["tabs"]}
        self.assertEqual([g["id"] for g in drawn["groups"]],
                         [g["id"] for g in GROUPS if g["id"] in groups])
        off = self._payload(payment=False, donations=False)
        self.assertNotIn("payments", [g["id"] for g in off["groups"]])
        self.assertNotIn("payment", [t["id"] for t in off["tabs"]])


if __name__ == "__main__":
    unittest.main()
