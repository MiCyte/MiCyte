"""The instance is drawn as a graph of discs, and each disc says what a press on it does.

`micyte.tools.instance_graph.instance_graph` turns the instance's facts
(`micyte.tools.instance_diagram`) into the drawing the instance's own page opens on: the
instance in the middle, its parts around it, and one level per part. The specification is a
picture and four sentences (2026-12-10): "Selecting the data node opens a similar node surface
but with a small home node to go back. Nodes attached are the sandboxes. Selecting a sandbox
should open the redesigned graph node surface."

What a reader, a renderer and a door rely on:

* THE FIRST LEVEL is the instance and its parts in the picture's order, the two lines the
  picture draws between parts, and Data with the sandboxes it holds -- at most `PREVIEW`
  discs, the last saying how many more there are;
* A PART'S OWN LEVEL is that part in the middle, the small disc that goes back, and
  everything the part holds;
* A PRESS IS ONE THING: a level (`query`), somewhere to go (`href`, with the request the
  shell follows in its place) or an overlay (`item`), never two; a disc with none opens
  nothing;
* THE BUILDER WRITES NO ADDRESS: every `href` in the answer is one the caller handed in;
* STATIC is the same instance with nothing to press: every part's holdings out on the
  first level, and a level drawn without the disc that goes back;
* a seam's words are written beneath it only when its ring is drawn;
* A SANDBOX'S DISC SAYS ITS NAME, the words its own page is headed by, not its id;
* THE WAY BACK TO A LEVEL, for a page one step inside it (a sandbox's tree, inside Data's),
  is that level's own disc: its name, its glyph, and the value of `group` that opens it;
* the answer is ONE SHAPE, the contract's, whatever it holds -- nothing at all included.
"""

from __future__ import annotations

import unittest

from micyte.state_machine.portal_shell.shell_schemas import (
    UTILITIES_GROUP_QUERY_KEY,
    UTILITIES_GROUPS,
)
from micyte.tools.instance_diagram import SOCKET_REFUSED, SOCKET_WORKING, instance_diagram
from micyte.tools.instance_graph import (
    BACK,
    CONTAINER,
    CROSS_LINES,
    HOME,
    HUB,
    INSTANCE_ITEM,
    MARKETPLACE,
    MEMBER,
    PREVIEW,
    RING,
    SIZES,
    app_item,
    instance_graph,
    way_back_to,
)
from micyte.ui_contract import declared, problems

APPS = [
    {"id": "notes", "label": "Notes", "icon_id": "oveure", "sandbox": "notes",
     "employs": ["ai_provider", "email_provider"], "href": "/x/apps/notes"},
    {"id": "jobs", "label": "Jobs", "icon_id": "quiar", "sandbox": "jobs", "employs": [],
     "href": "/x/apps/jobs"},
]
BOXES = ["home", "notes", "jobs", "ledger", "archive"]
PORT_ORDER = ["email_provider", "sms_provider", "ai_provider", "site_hosting"]
PAGES = {"network": {"href": "/x/network", "shell_request": {"requested_surface_id": "n"}},
         "profile": "/x/profile"}
SETTINGS = [{"id": "wallet", "label": "Key pass wallet", "href": "/x/wallet",
             "shell_request": {"requested_surface_id": "w"}},
            {"id": "status", "label": "Service status", "href": "/x/status"}]
MARKET = {"label": "Marketplace", "href": "/x/market"}
#: Every address the caller hands in. The builder writes none of its own.
HANDED_IN = ({"/x/apps/notes", "/x/apps/jobs", "/x/ports", "/x/host", "/x/network",
              "/x/profile", "/x/wallet", "/x/status", "/x/market"}
             | {f"/x/docs?sandbox={box}" for box in BOXES})


def _facts(group: str = "", *, static: bool = False, boxes=BOXES, apps=APPS):
    return instance_diagram(
        msn_id="9-9-9-9", title="Example", apps=apps,
        sandboxes=[{"id": box, "href": f"/x/docs?sandbox={box}",
                    "shell_request": {"requested_surface_id": "docs", "box": box}}
                   for box in boxes],
        bindings=[{"port_id": "email_provider", "adapter_id": "host", "authorized": True},
                  {"port_id": "site_hosting", "adapter_id": "host", "authorized": False}],
        providers=[{"id": "host", "label": "Host", "icon_id": "generic",
                    "ports": ["email_provider", "site_hosting"], "href": "/x/host"}],
        port_order=PORT_ORDER, ports_href="/x/ports", static=static, open_group=group)


def _graph(group: str = "", **kw):
    args = {"pages": PAGES, "settings": SETTINGS, "marketplace": MARKET}
    facts = _facts(group, **{k: kw.pop(k) for k in ("static", "boxes", "apps") if k in kw})
    args.update(kw)
    return instance_graph(facts, **args)


def _nodes(graph) -> dict[str, dict]:
    return {node["id"]: node for node in graph["nodes"]}


def _held_by(graph, node_id: str) -> list[str]:
    """What hangs on a disc: the lines that lead away from it, the picture's two lines
    between parts aside (those join two things the instance holds; neither holds the other)."""
    return [b for a, b in graph["lines"] if a == node_id and (a, b) not in CROSS_LINES]


def _every_graph():
    """Each level a caller can ask for, lit and unlit, and the doors that draw less."""
    for static in (False, True):
        for group in ("", *UTILITIES_GROUPS, "nowhere"):
            yield f"{group or 'first'}{' static' if static else ''}", _graph(group, static=static)
    yield "no pages", _graph(pages=None, settings=(), marketplace=None)
    yield "an empty instance", _graph(boxes=[], apps=[])
    yield "one sandbox", _graph("sandboxes", boxes=["home"])
    yield "no facts", instance_graph(None)


class TheFirstLevelIsTheInstanceAndItsParts(unittest.TestCase):
    def test_the_instance_is_in_the_middle_and_opens_what_it_is(self) -> None:
        graph = _graph()
        centre = _nodes(graph)[graph["centre"]]
        self.assertEqual((centre["id"], centre["size"], centre["label"]), (HOME, HUB, "Example"))
        self.assertEqual(centre["item"], INSTANCE_ITEM)
        self.assertEqual(graph["level"], "")
        self.assertEqual(graph["items"][INSTANCE_ITEM]["facts"],
                         [{"term": "Address", "text": "9-9-9-9"}])

    def test_the_parts_stand_in_the_pictures_order(self) -> None:
        graph = _graph()
        self.assertEqual([b for a, b in graph["lines"] if a == HOME], list(RING))
        self.assertEqual([node["id"] for node in graph["nodes"] if node["id"] in RING],
                         list(RING))

    def test_a_part_with_a_level_opens_that_level(self) -> None:
        # Every part on the ring. Extensions is a level that is not on it (2026-12-12): the
        # side bar's Extensions row opens it, by the same value of `group`.
        nodes = _nodes(_graph())
        for level in UTILITIES_GROUPS:
            with self.subTest(level=level):
                if level not in RING:
                    self.assertNotIn(level, nodes)
                    self.assertEqual(_graph(level)["level"], level)
                    continue
                self.assertEqual(nodes[level]["query"], {UTILITIES_GROUP_QUERY_KEY: level})

    def test_a_page_is_drawn_where_the_caller_says_it_is(self) -> None:
        nodes = _nodes(_graph())
        self.assertEqual(nodes["network"]["href"], "/x/network")
        self.assertEqual(nodes["network"]["shell_request"], {"requested_surface_id": "n"})
        self.assertEqual(nodes["profile"]["href"], "/x/profile")
        self.assertNotIn("shell_request", nodes["profile"])

    def test_a_page_the_caller_leaves_out_is_not_drawn(self) -> None:
        nodes = _nodes(_graph(pages={"profile": ""}))
        self.assertNotIn("network", nodes)
        # Named with no address: drawn, and it opens nothing.
        self.assertFalse({"href", "query", "item", "shell_request"} & set(nodes["profile"]))

    def test_settings_is_a_part_only_where_there_is_something_to_set(self) -> None:
        self.assertNotIn("settings", _nodes(_graph(settings=())))
        self.assertIn("settings", _nodes(_graph()))

    def test_the_two_lines_between_parts_need_both_their_ends(self) -> None:
        self.assertEqual([tuple(line) for line in _graph()["lines"][-len(CROSS_LINES):]],
                         list(CROSS_LINES))
        lines = [tuple(line) for line in _graph(settings=())["lines"]]
        self.assertNotIn(("settings", "apps"), lines)
        # The socket to the chip (2026-12-12); it was to the plug while Extensions stood in
        # the chip's place.
        self.assertIn(("ports", "devices"), lines)

    def test_the_marketplace_hangs_on_gadgets_alone(self) -> None:
        graph = _graph()
        self.assertEqual(_held_by(graph, "apps"), [MARKETPLACE])
        self.assertEqual(_nodes(graph)[MARKETPLACE]["href"], "/x/market")
        self.assertNotIn(MARKETPLACE, _nodes(_graph(marketplace={"label": "Marketplace"})))


class DataIsDrawnWithItsSandboxes(unittest.TestCase):
    def test_up_to_the_preview_each_sandbox_is_drawn(self) -> None:
        graph = _graph(boxes=BOXES[:PREVIEW])
        self.assertEqual(_held_by(graph, "sandboxes"),
                         [f"sandbox:{box}" for box in BOXES[:PREVIEW]])

    def test_past_it_the_last_disc_counts_the_rest_and_opens_data(self) -> None:
        graph = _graph()
        held = _held_by(graph, "sandboxes")
        self.assertEqual(len(held), PREVIEW)
        self.assertEqual(held[:-1], [f"sandbox:{box}" for box in BOXES[:PREVIEW - 1]])
        more = _nodes(graph)[held[-1]]
        self.assertEqual(more["label"], f"{len(BOXES) - (PREVIEW - 1)} more")
        self.assertEqual(more["query"], {UTILITIES_GROUP_QUERY_KEY: "sandboxes"})
        self.assertEqual(more["hint"], f"{len(BOXES)} sandboxes")

    def test_a_sandbox_goes_where_the_facts_say_and_nowhere_else(self) -> None:
        box = _nodes(_graph())["sandbox:home"]
        self.assertEqual(box["href"], "/x/docs?sandbox=home")
        self.assertEqual(box["shell_request"], {"requested_surface_id": "docs", "box": "home"})
        self.assertNotIn("item", box)

    def test_a_sandbox_is_named_and_not_spelt_by_its_id(self) -> None:
        """A disc that said `job_notes` under a page headed Job Notes was two names for one
        thing (2026-12-11). The caller's own label wins where it gives one."""
        facts = instance_diagram(msn_id="9-9-9-9", title="Example", open_group="sandboxes",
                                 sandboxes=["job_notes", {"id": "home", "label": "Mine"}, "agnet"],
                                 apps=[{"id": "a", "label": "A", "sandbox": "fnd_ledger"}])
        graph = instance_graph(facts)
        named = {n["id"]: n["label"] for n in graph["nodes"] if n["id"].startswith("sandbox:")}
        # AgNet is spelt one way wherever it is printed (2026-12-10); a name made from the id
        # word by word said Agnet.
        self.assertEqual(named, {"sandbox:job_notes": "Job Notes", "sandbox:home": "Mine",
                                 "sandbox:agnet": "AgNet", "sandbox:fnd_ledger": "FND Ledger"})
        # ...and the overlay that names where an app lives says the same words.
        self.assertIn("FND Ledger", str(graph["items"]["app:a"]))

    def test_a_sandbox_with_no_address_is_drawn_and_opens_nothing(self) -> None:
        facts = instance_diagram(msn_id="9-9-9-9", title="Example", sandboxes=["home"])
        box = _nodes(instance_graph(facts))["sandbox:home"]
        self.assertFalse({"href", "query", "item", "shell_request"} & set(box))

    def test_no_other_part_is_drawn_with_what_it_holds(self) -> None:
        graph = _graph()
        for part in ("ports", "devices", "settings", "network", "profile"):
            with self.subTest(part=part):
                self.assertEqual(_held_by(graph, part), [])


class APartsLevelIsThatPartAndWhatItHolds(unittest.TestCase):
    def test_every_level_is_a_value_of_the_pages_group(self) -> None:
        for level in UTILITIES_GROUPS:
            with self.subTest(level=level):
                graph = _graph(level)
                self.assertEqual(graph["level"], level)
                centre = _nodes(graph)[graph["centre"]]
                self.assertEqual((centre["id"], centre["size"]), (level, HUB))
                # The part in the middle is where the reader is: it opens nothing.
                self.assertFalse({"href", "query", "item"} & set(centre))

    def test_a_small_disc_goes_back(self) -> None:
        for level in UTILITIES_GROUPS:
            with self.subTest(level=level):
                graph = _graph(level)
                back = [node for node in graph["nodes"] if node["size"] == BACK]
                self.assertEqual(len(back), 1)
                self.assertEqual(back[0]["query"], {UTILITIES_GROUP_QUERY_KEY: ""})
                self.assertIn([graph["centre"], back[0]["id"]], graph["lines"])
        self.assertEqual([n for n in _graph()["nodes"] if n["size"] == BACK], [])

    def test_the_way_back_to_a_level_is_that_levels_own_disc(self) -> None:
        """A sandbox's tree draws Data as a small disc over its root. What that disc is
        called and wears is read here, from the level, so the two drawings cannot come to
        name one place two ways."""
        first = _nodes(_graph())
        for level in UTILITIES_GROUPS:
            with self.subTest(level=level):
                back = way_back_to(level)
                self.assertEqual(set(back), {"label", "icon_id", "group"})
                centre = _nodes(_graph(level))[level]
                self.assertEqual((back["label"], back["icon_id"]),
                                 (centre["label"], centre["icon_id"]))
                if level in first:  # Extensions is a level off the ring (2026-12-12)
                    self.assertEqual((back["label"], back["icon_id"]),
                                     (first[level]["label"], first[level]["icon_id"]))
                # The value of the page's `group` that opens it: the level itself.
                self.assertEqual(_graph(back["group"])["level"], level)
        with self.assertRaises(KeyError):
            way_back_to("nowhere")

    def test_data_holds_every_sandbox(self) -> None:
        graph = _graph("sandboxes")
        self.assertEqual(_held_by(graph, "sandboxes")[1:], [f"sandbox:{box}" for box in BOXES])

    def test_gadgets_holds_every_application_and_the_marketplace(self) -> None:
        graph = _graph("apps")
        self.assertEqual(_held_by(graph, "apps")[1:], ["app:notes", "app:jobs", MARKETPLACE])
        self.assertEqual(_nodes(graph)["app:notes"]["item"], "app:notes")

    def test_ports_holds_each_socket_and_what_fills_it(self) -> None:
        graph = _graph("ports")
        nodes = _nodes(graph)
        self.assertEqual(_held_by(graph, "ports")[1:],
                         ["port:email_provider", "port:ai_provider", "port:site_hosting"])
        self.assertEqual(_held_by(graph, "port:email_provider"),
                         ["port:email_provider/extension:host"])
        self.assertEqual(_held_by(graph, "port:ai_provider"), [])
        # What fills a socket is the extension itself: the same overlay, a second disc.
        self.assertEqual(nodes["port:email_provider/extension:host"]["item"], "extension:host")

    def test_extensions_holds_each_and_the_sockets_it_fills(self) -> None:
        graph = _graph("extensions")
        self.assertEqual(_held_by(graph, "extensions")[1:], ["extension:host"])
        self.assertEqual(_held_by(graph, "extension:host"),
                         ["extension:host/port:email_provider", "extension:host/port:site_hosting"])

    def test_settings_holds_the_pages_the_caller_named(self) -> None:
        graph = _graph("settings")
        nodes = _nodes(graph)
        self.assertEqual(_held_by(graph, "settings")[1:], ["setting:wallet", "setting:status"])
        self.assertEqual(nodes["setting:wallet"]["href"], "/x/wallet")
        self.assertEqual(nodes["setting:wallet"]["shell_request"], {"requested_surface_id": "w"})
        self.assertNotIn("shell_request", nodes["setting:status"])

    def test_a_level_this_door_does_not_draw_is_the_first_level(self) -> None:
        for asked in ("nowhere", "settings"):
            with self.subTest(asked=asked):
                graph = instance_graph(_facts(asked), pages=PAGES)
                self.assertEqual((graph["level"], graph["centre"]), ("", HOME))

    def test_a_part_holding_nothing_says_so(self) -> None:
        graph = _graph("apps", apps=[], marketplace=None)
        self.assertEqual(graph["empty_text"], "No apps are installed.")
        self.assertNotIn("empty_text", _graph("apps"))


class APressIsOneThing(unittest.TestCase):
    def test_no_disc_carries_two_presses(self) -> None:
        for name, graph in _every_graph():
            for node in graph["nodes"]:
                with self.subTest(graph=name, node=node["id"]):
                    self.assertLessEqual(len({"query", "href", "item"} & set(node)), 1)

    def test_a_request_stands_in_for_a_link_and_for_nothing_else(self) -> None:
        for name, graph in _every_graph():
            for node in graph["nodes"]:
                if "shell_request" in node:
                    with self.subTest(graph=name, node=node["id"]):
                        self.assertTrue(node.get("href"))

    def test_the_builder_writes_no_address(self) -> None:
        for name, graph in _every_graph():
            found = {node["href"] for node in graph["nodes"] if "href" in node}
            found |= {item["action"]["href"] for item in graph["items"].values()
                      if item["action"]}
            with self.subTest(graph=name):
                self.assertLessEqual(found, HANDED_IN)

    def test_an_overlay_a_disc_opens_is_one_the_answer_carries(self) -> None:
        for name, graph in _every_graph():
            for node in graph["nodes"]:
                if "item" in node:
                    with self.subTest(graph=name, node=node["id"]):
                        self.assertIn(node["item"], graph["items"])
            for key, item in graph["items"].items():
                for fact in item["facts"]:
                    with self.subTest(graph=name, item=key, fact=fact["term"]):
                        self.assertLessEqual(set(fact.get("refs", ())), set(graph["items"]))

    def test_every_disc_is_joined_to_the_middle(self) -> None:
        for name, graph in _every_graph():
            ids = [node["id"] for node in graph["nodes"]]
            with self.subTest(graph=name):
                self.assertEqual(len(ids), len(set(ids)), "an id drawn twice")
                self.assertTrue(all(node["size"] in SIZES for node in graph["nodes"]))
                reached, frontier = {graph["centre"]} & set(ids), [graph["centre"]]
                while frontier:
                    here = frontier.pop()
                    for a, b in graph["lines"]:
                        self.assertIn(a, ids)
                        self.assertIn(b, ids)
                        other = b if a == here else a if b == here else None
                        if other and other not in reached:
                            reached.add(other)
                            frontier.append(other)
                self.assertEqual(reached, set(ids))


class AStaticGraphHasNothingToPress(unittest.TestCase):
    def test_no_disc_goes_anywhere_or_opens_anything(self) -> None:
        for group in ("", *UTILITIES_GROUPS):
            graph = _graph(group, static=True)
            self.assertTrue(graph["static"])
            self.assertEqual(graph["items"], {})
            for node in graph["nodes"]:
                with self.subTest(group=group, node=node["id"]):
                    self.assertFalse({"href", "query", "item", "shell_request"} & set(node))

    def test_a_level_is_still_drawn_and_without_the_disc_that_goes_back(self) -> None:
        for group in UTILITIES_GROUPS:
            with self.subTest(group=group):
                graph = _graph(group, static=True)
                self.assertEqual((graph["level"], graph["centre"]), (group, group))
                self.assertEqual([n for n in graph["nodes"] if n["size"] == BACK], [])

    def test_every_part_is_drawn_with_all_it_holds(self) -> None:
        graph = _graph(static=True)
        self.assertEqual(_held_by(graph, "sandboxes"), [f"sandbox:{box}" for box in BOXES])
        self.assertEqual(_held_by(graph, "apps"), ["app:notes", "app:jobs"])
        self.assertEqual(_held_by(graph, "ports"),
                         ["port:email_provider", "port:ai_provider", "port:site_hosting"])
        # Extensions left the ring when the chip came (2026-12-12). Its level is still
        # drawn where an address names it, and a Lite door's side bar lists each one.
        self.assertNotIn("extensions", _nodes(graph))
        self.assertEqual(_held_by(_graph("extensions", static=True), "extensions"),
                         ["extension:host"])

    def test_nothing_is_offered_that_only_a_press_reaches(self) -> None:
        self.assertNotIn(MARKETPLACE, _nodes(_graph(static=True)))


class ASeamsWordsFollowItsRing(unittest.TestCase):
    def test_a_ring_is_never_drawn_without_its_words_beneath(self) -> None:
        nodes = _nodes(_graph("ports"))
        working, waiting = nodes["port:email_provider"], nodes["port:site_hosting"]
        self.assertEqual((working["state"], working["note"]), (SOCKET_WORKING, "working"))
        self.assertEqual(waiting["state"], SOCKET_REFUSED)
        self.assertTrue(waiting["note"])
        self.assertNotIn("hint", working)

    def test_an_open_seam_has_no_ring_and_its_words_are_read_not_drawn(self) -> None:
        open_port = _nodes(_graph("ports"))["port:ai_provider"]
        self.assertNotIn("note", open_port)
        self.assertTrue(open_port["hint"])

    def test_an_extension_is_as_connected_as_the_ports_it_fills(self) -> None:
        host = _nodes(_graph("extensions"))["extension:host"]
        self.assertEqual((host["state"], host["note"]), (SOCKET_WORKING, "connected here"))


class TheOverlaySaysWhatTheDrawingDoesNot(unittest.TestCase):
    def test_a_callers_facts_are_added_to_the_application_they_are_about(self) -> None:
        graph = _graph(about={app_item("notes"): [("Version", "1.2, local"), ("Tools", "")],
                              app_item("gone"): [("Version", "9")]})
        said = [fact for fact in graph["items"]["app:notes"]["facts"] if "text" in fact]
        self.assertEqual(said, [{"term": "Version", "text": "1.2, local"}])
        self.assertNotIn("app:gone", graph["items"])

    def test_an_action_is_the_address_the_facts_carry_or_nothing(self) -> None:
        items = _graph()["items"]
        self.assertEqual(items["app:notes"]["action"],
                         {"label": "Configure", "href": "/x/apps/notes"})
        bare = instance_graph(instance_diagram(msn_id="9-9-9-9", apps=[{"id": "notes"}]))
        self.assertEqual(bare["items"]["app:notes"]["action"], {})


class TheAnswerIsOneShape(unittest.TestCase):
    def test_every_answer_is_the_contracts_kind(self) -> None:
        required = declared()[CONTAINER].required
        for name, graph in _every_graph():
            with self.subTest(graph=name):
                self.assertEqual(graph["container"], CONTAINER)
                self.assertEqual(problems(graph), [])
                self.assertLessEqual(required, set(graph))

    def test_nothing_to_draw_is_the_same_shape_and_says_so(self) -> None:
        for facts in (None, {}, {"schema": "something.else"}, "x"):
            with self.subTest(facts=facts):
                graph = instance_graph(facts)
                self.assertEqual(graph["error"], "No instance to draw.")
                self.assertEqual((graph["nodes"], graph["lines"], graph["items"]), ([], [], {}))

    def test_the_sprite_is_named_only_when_the_caller_names_it(self) -> None:
        self.assertNotIn("icon_sprite", _graph())
        self.assertEqual(_graph(icon_sprite="/static/sprite.svg")["icon_sprite"],
                         "/static/sprite.svg")

    def test_a_member_is_a_member_sized_disc(self) -> None:
        for group in ("sandboxes", "apps", "ports", "extensions", "settings"):
            graph = _graph(group)
            for node_id in _held_by(graph, group)[1:]:
                with self.subTest(group=group, node=node_id):
                    self.assertEqual(_nodes(graph)[node_id]["size"], MEMBER)


if __name__ == "__main__":
    unittest.main()
