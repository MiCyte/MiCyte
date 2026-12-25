"""The page a local host serves edits its store as the instance, and only with the key.

``python -m micyte.ui serve`` makes a key when it starts and prints it once. A request that
carries it (as the password a browser asks for) is the instance's own page, and the actions
it posts are decided at the engine's door as the instance's. Held here:

* the key (``micyte.adapters.local_policy.InstanceSession``): nothing proves the instance
  before one is issued, only the key issued last does afterwards, and it is not kept;
* the binding (``micyte.adapters.mpi_http.answer_action``): a request from another machine,
  through a proxy, for another host or from a page of another origin is refused before the
  key is looked at; so is an action nobody performs here, a body that is not JSON and one
  that is too long; and none of them reaches the door. What the door says of an action
  becomes one response each;
* the host (``micyte.ui.local_host``): without the key the page still reads and writes
  nothing; with it a branch is added to the tree and the store holds it; the key appears in
  nothing the host sends; a seat's token is not the key, and the key is not a seat's token;
* the command: ``serve`` prints where to edit and the key, and hands the host the session
  that key proves.
"""

from __future__ import annotations

import base64
import contextlib
import io
import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from micyte.adapters import mpi_http
from micyte.adapters.local_policy import InstanceSession, LocalDoor
from micyte.adapters.mpi_http import (
    ACTION_BODY_MAX,
    CHALLENGE,
    JSON_TYPE,
    MPI_ROUTE,
    NO_KEY,
    NO_KEY_MADE,
    answer_action,
    basic_password,
    from_elsewhere,
)
from micyte.adapters.mpi_http.card import read_card
from micyte.core import msl
from micyte.core.mpi import DONE, LATER, MALFORMED, REFUSED, UNKNOWN_BASE, UNKNOWN_NODE
from micyte.domains import system_tree
from micyte.domains.system_tree import seats
from micyte.engine import Engine
from micyte.engine.calls import UNWRITABLE, Acted, Sender
from micyte.state_machine.portal_shell.shell_schemas import SYSTEM_ROOT_ROUTE
from micyte.ui.__main__ import _local_name
from micyte.ui.__main__ import main as ui_main

try:
    import flask
except ModuleNotFoundError:  # pragma: no cover - the extra is not installed
    flask = None

BASE = msl.load_base()
HERE = {"peer": "127.0.0.1", "host": "127.0.0.1:6200", "forwarded": False}

#: What this file's tests claim in the process's field registry, undone when it is done.
_CLAIMS = contextlib.ExitStack()


def setUpModule() -> None:
    """What a test tells the field registry is told to the process: a store made here says
    which numbering each of its sandboxes speaks. It is kept to this file's tests."""
    from micyte.core.datum_ops import field_registry

    _CLAIMS.enter_context(field_registry.instance_namespaces_isolated())


def tearDownModule() -> None:
    _CLAIMS.close()


def basic(password: str, user: str = "anybody") -> str:
    return "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()


def _run(argv: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = ui_main(argv)
    return code, out.getvalue(), err.getvalue()


class TheKey(unittest.TestCase):
    def test_nothing_proves_the_instance_before_a_key_is_issued(self) -> None:
        session = InstanceSession()
        self.assertFalse(session.issued)
        for offered in ("", "anything", None, 0, b"", "0" * 43):
            with self.subTest(offered=offered):
                self.assertIsNone(session.prove(offered))

    def test_the_key_proves_the_instance_and_nothing_else_does(self) -> None:
        session = InstanceSession()
        key = session.issue()
        self.assertTrue(session.issued)
        self.assertEqual(session.prove(key), Sender(seats.PRINCIPAL))
        for offered in ("", key[:-1], key + "x", key.swapcase(), f" {key}", None, key.encode()):
            with self.subTest(offered=offered):
                self.assertIsNone(session.prove(offered))

    def test_a_key_is_long_random_and_not_kept(self) -> None:
        session = InstanceSession()
        key, other = session.issue(), InstanceSession().issue()
        self.assertNotEqual(key, other)
        self.assertGreaterEqual(len(base64.urlsafe_b64decode(key + "=" * (-len(key) % 4))), 32)
        self.assertNotIn(key, repr(vars(session)))
        self.assertNotIn(key, repr(session))

    def test_issuing_again_retires_the_key_before(self) -> None:
        session = InstanceSession()
        first = session.issue()
        second = session.issue()
        self.assertIsNone(session.prove(first))
        self.assertEqual(session.prove(second), Sender(seats.PRINCIPAL))

    def test_what_it_may_do_is_the_default_for_its_seat(self) -> None:
        held = mock.Mock(tree=object(), msn_id="0-0-0-0-0-0-0-0-0-0")
        with mock.patch.object(seats, "default_grants", return_value=("granted",)) as asked:
            self.assertEqual(InstanceSession().grants(held, (1,)), ("granted",))
        asked.assert_called_once_with(held.tree, (1,), msn_id="0-0-0-0-0-0-0-0-0-0")


class ThePassword(unittest.TestCase):
    def test_it_is_what_follows_the_first_colon_whoever_the_user_is(self) -> None:
        for user in ("", "me", "any body"):
            self.assertEqual(basic_password(basic("k3y", user)), "k3y")
        self.assertEqual(basic_password(basic("a:b:c")), "a:b:c")
        self.assertEqual(basic_password("basic " + base64.b64encode(b"u:p").decode()), "p")

    def test_anything_else_is_no_password(self) -> None:
        for header in ("", None, "Basic", "Basic !!!", "Bearer abc", "Basic " + "é",
                       "Basic " + base64.b64encode(b"no-colon").decode(),
                       "Basic " + base64.b64encode(b"\xff\xfe:\xff").decode()):
            with self.subTest(header=header):
                self.assertEqual(basic_password(header), "")


class FromElsewhere(unittest.TestCase):
    def test_this_machines_own_request_is_not(self) -> None:
        for peer, host in (("127.0.0.1", "127.0.0.1:6200"), ("127.0.0.1", "localhost:6200"),
                           ("::1", "[::1]:6200"), ("127.0.0.1", "localhost"),
                           ("127.8.9.1", "127.0.0.1")):
            with self.subTest(peer=peer, host=host):
                self.assertEqual(from_elsewhere(peer=peer, host=host, forwarded=False), "")
                self.assertEqual(from_elsewhere(peer=peer, host=host, forwarded=False,
                                                origin=f"http://{host}"), "")

    def test_the_four_refusals_in_their_order(self) -> None:
        machine = "an action is answered on this machine only"
        named = "this host is called as localhost or a loopback address"
        origin = "a page from another origin does not call this instance"
        for case, sentence in (
                ({"peer": "192.0.2.7"}, machine), ({"peer": ""}, machine),
                ({"peer": "localhost"}, machine), ({"forwarded": True}, machine),
                ({"host": "example.org"}, named), ({"host": "192.0.2.7:6200"}, named),
                ({"host": ""}, named), ({"host": "localhost.example.org"}, named),
                ({"origin": "https://example.org"}, origin), ({"origin": "null"}, origin),
                ({"origin": "http://127.0.0.1:9999"}, origin),
                ({"origin": "http://localhost:6200"}, origin),   # another name is another origin
                # ...and the first that applies is the one said.
                ({"peer": "192.0.2.7", "host": "example.org", "origin": "null"}, machine),
                ({"host": "example.org", "origin": "null"}, named)):
            with self.subTest(case=case):
                self.assertEqual(from_elsewhere(**{**HERE, "what": "an action", **case}), sentence)


class _Engine:
    """Stands where the engine does: records what the door was asked and says ``said``."""

    def __init__(self, said: Acted | Exception = Acted(DONE, answer={"ok": True})) -> None:
        self.said, self.asked = said, []

    def act(self, name, body, **how):
        self.asked.append((name, body, how))
        if isinstance(self.said, Exception):
            raise self.said
        return self.said


class TheBinding(unittest.TestCase):
    def setUp(self) -> None:
        self.session = InstanceSession()
        self.key = self.session.issue()

    def post(self, engine: _Engine, body: object = None, *, action: str = "rename_node",
             **over: object) -> tuple[int, dict]:
        sent = {"body": json.dumps({"sandbox_id": "climate", "node": "1-3"}
                                   if body is None else body).encode(),
                "content_type": JSON_TYPE, "authorization": basic(self.key), **HERE, **over}
        status, kind, answered = answer_action(engine, self.session, action=action, **sent)
        self.assertEqual(kind, JSON_TYPE)
        return status, json.loads(answered)

    def test_the_instances_own_page_reaches_the_door_as_the_instance(self) -> None:
        engine = _Engine(Acted(DONE, answer={"ok": True, "node": "1-3", "label": "rooms"}))
        status, answered = self.post(engine, {"sandbox_id": "climate", "node": "1-3", "label": "R"},
                                     glyph_owner="the-hosts", origin="http://127.0.0.1:6200")
        self.assertEqual((status, answered), (200, {"ok": True, "node": "1-3", "label": "rooms"}))
        (name, body, how), = engine.asked
        self.assertEqual((name, body), ("rename_node",
                                        {"sandbox_id": "climate", "node": "1-3", "label": "R"}))
        self.assertEqual(how, {"sender": Sender(seats.PRINCIPAL), "grants": self.session.grants,
                               "glyph_owner": "the-hosts"})

    def test_what_is_refused_reaches_no_door(self) -> None:
        long = b'{"sandbox_id": "climate", "text": "' + b"x" * ACTION_BODY_MAX + b'"}'
        for over, status, sentence in (
                ({"peer": "192.0.2.7"}, 403, "an action is answered on this machine only"),
                ({"forwarded": True}, 403, "an action is answered on this machine only"),
                ({"host": "example.org"}, 403,
                 "this host is called as localhost or a loopback address"),
                ({"origin": "https://example.org"}, 403,
                 "a page from another origin does not call this instance"),
                ({"action": "apply"}, 404, "this host does not perform apply"),
                ({"action": "apply", "authorization": ""}, 404, "this host does not perform apply"),
                ({"content_type": "text/plain"}, 415, f"post an action as {JSON_TYPE}"),
                ({"content_type": "application/x-www-form-urlencoded"}, 415,
                 f"post an action as {JSON_TYPE}"),
                ({"content_type": ""}, 415, f"post an action as {JSON_TYPE}"),
                ({"body": long}, 413, f"an action is at most {ACTION_BODY_MAX} bytes here"),
                ({"authorization": ""}, 401, NO_KEY),
                ({"authorization": basic("not the key")}, 401, NO_KEY),
                ({"authorization": f"Bearer {self.key}"}, 401, NO_KEY),
                ({"body": b"[1, 2]"}, 400, "an action is posted as one JSON object"),
                ({"body": b"{not json"}, 400, "an action is posted as one JSON object"),
                ({"body": b"\xff\xfe"}, 400, "an action is posted as one JSON object"),
                ({"body": b""}, 400, "an action is posted as one JSON object")):
            with self.subTest(over={k: str(v)[:40] for k, v in over.items()}):
                engine = _Engine()
                sent = {"action": "rename_node", "body": b'{"sandbox_id": "climate"}',
                        "content_type": JSON_TYPE, "authorization": basic(self.key),
                        **HERE, **over}
                got, kind, answered = answer_action(engine, self.session, **sent)
                self.assertEqual((got, kind, json.loads(answered)),
                                 (status, JSON_TYPE, {"ok": False, "error": sentence}))
                self.assertEqual(engine.asked, [])

    def test_a_request_from_elsewhere_is_not_asked_for_the_key(self) -> None:
        # The order matters: a page of another origin that is told "401" has learnt that a
        # key would do, and a browser that is told so asks its user for one.
        for over in ({"origin": "https://example.org"}, {"host": "example.org"},
                     {"peer": "192.0.2.7"}, {"forwarded": True}):
            with self.subTest(over=over):
                status, _ = self.post(_Engine(), authorization="", **over)
                self.assertEqual(status, 403)

    def test_a_json_type_with_a_charset_is_json(self) -> None:
        status, _ = self.post(_Engine(), content_type="Application/JSON; charset=utf-8")
        self.assertEqual(status, 200)

    def test_a_host_that_made_no_key_says_so(self) -> None:
        engine = _Engine()
        status, _, answered = answer_action(
            engine, InstanceSession(), action="rename_node", body=b"{}", content_type=JSON_TYPE,
            authorization=basic(self.key), **HERE)
        self.assertEqual((status, json.loads(answered)["error"]), (401, NO_KEY_MADE))
        self.assertEqual(engine.asked, [])

    def test_each_thing_the_door_says_is_one_response(self) -> None:
        refusal = "the instance does not grant this"
        for said, status, answered in (
                (Acted(DONE, answer={"ok": True, "node": "1-3"}), 200, {"ok": True, "node": "1-3"}),
                (Acted(DONE, answer={"ok": False, "error": "9-9 is not a defined lcl node"}), 400,
                 {"ok": False, "error": "9-9 is not a defined lcl node"}),
                (Acted(DONE, answer=None), 400, {"ok": False, "error": "no answer"}),
                (Acted(REFUSED), 403, {"ok": False, "error": refusal}),
                (Acted(REFUSED, said="this store is one instance's, and the action names another"),
                 403, {"ok": False,
                       "error": "this store is one instance's, and the action names another"}),
                (Acted(UNKNOWN_NODE, said="this instance has no sandbox named 'x'"), 404,
                 {"ok": False, "error": "this instance has no sandbox named 'x'"}),
                (Acted(UNKNOWN_BASE, said="made from another base"), 409,
                 {"ok": False, "error": "made from another base"}),
                (Acted(MALFORMED, said="fields is a mapping of field names to values"), 400,
                 {"ok": False, "error": "fields is a mapping of field names to values"}),
                (Acted(LATER, said="the same action may be sent again"), 409,
                 {"ok": False, "error": "the same action may be sent again"}),
                (Acted(UNWRITABLE, said="climate's tree cannot be written as it stands"), 409,
                 {"ok": False, "error": "climate's tree cannot be written as it stands"})):
            with self.subTest(said=said):
                self.assertEqual(self.post(_Engine(said)), (status, answered))

    def test_a_verb_that_fails_is_answered_and_not_dropped(self) -> None:
        with self.assertLogs("micyte.adapters.mpi_http", level="ERROR"):
            status, answered = self.post(_Engine(RuntimeError("the disk is full")))
        self.assertEqual(status, 500)
        self.assertEqual(answered, {"ok": False, "error": "rename_node could not be performed "
                                                          "(RuntimeError: the disk is full)"})

    def test_the_answer_is_json_whatever_the_verb_put_in_it(self) -> None:
        status, answered = self.post(_Engine(Acted(DONE, answer={"ok": True, "at": Path("/x")})))
        self.assertEqual((status, answered), (200, {"ok": True, "at": "/x"}))


class _Home(unittest.TestCase):
    """A store made and seated by the command line, as a person would."""

    def setUp(self) -> None:
        # The command line keys this process the way the store is keyed; put it back after.
        env = mock.patch.dict(os.environ, {}, clear=False)
        env.start()
        self.addCleanup(env.stop)
        tmp = tempfile.TemporaryDirectory(prefix="micyte_local_page_")
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.db = self.dir / "home.sqlite3"
        self.card = self.dir / "thermostat.card"
        self.assertEqual(_run(["init", "--db", str(self.db), "--title", "Home", "--draft-base"])[0], 0)
        self.assertEqual(_run(["enrol", "--db", str(self.db), "--sandbox", "climate", "--title",
                               "Thermostat", "--manager", "--card", str(self.card)])[0], 0)

    def branches(self, sandbox: str = "climate") -> set[str]:
        """The labels of the sandbox's tree, as the store holds it now."""
        from micyte.agro.doc_lib import LclBuilder
        from micyte.core.instance_baseline import LCL_DOCUMENT

        store = Engine.open(self.db).store
        document_id = store.document_id_for(tenant_id=system_tree.TENANT, sandbox=sandbox,
                                            name=LCL_DOCUMENT)
        document = store.read_authoritative_document(tenant_id=system_tree.TENANT,
                                                     document_id=document_id)
        return {label for (_, label) in LclBuilder(list(document.rows)).child_label_to_node}


@unittest.skipIf(flask is None, "the local host needs Flask (micyte[ui])")
class TheHost(_Home):
    BRANCH = "/portal/api/v2/agro/define_root_type"

    def setUp(self) -> None:
        super().setUp()
        from micyte.ui.local_host import create_local_app

        self.session = InstanceSession()
        self.key = self.session.issue()
        self.app = create_local_app(str(self.db), door=LocalDoor(self.db), session=self.session)
        self.client = self.app.test_client()

    def branch(self, label: str, *, key: str | None = None, client=None, **how: object):
        headers = dict(how.pop("headers", {}))
        if key is not None:
            headers["Authorization"] = basic(key)
        return (client or self.client).post(
            self.BRANCH, json={"sandbox_id": "climate", "msn_id": "", "label": label},
            headers=headers, **how)

    def test_with_the_key_the_page_adds_a_branch_and_the_store_holds_it(self) -> None:
        self.assertNotIn("rooms", self.branches())
        answered = self.branch("Rooms", key=self.key)
        self.assertEqual(answered.status_code, 200, answered.get_data(as_text=True))
        self.assertEqual(answered.mimetype, JSON_TYPE)
        self.assertEqual(answered.headers["Cache-Control"], "no-store")
        self.assertNotIn("WWW-Authenticate", answered.headers)
        said = answered.get_json()
        self.assertTrue(said["ok"] and said["created"], said)
        self.assertIn("rooms", self.branches())

    def test_the_family_in_the_address_is_not_read(self) -> None:
        # A hosting service files its routes in families; here the action is what is asked.
        answered = self.client.post("/portal/api/v2/notes/define_root_type",
                                    json={"sandbox_id": "climate", "label": "Rooms"},
                                    headers={"Authorization": basic(self.key)})
        self.assertEqual(answered.status_code, 200)
        self.assertIn("rooms", self.branches())

    def test_without_the_key_the_page_reads_and_writes_nothing(self) -> None:
        before = self.db.read_bytes()
        self.assertEqual(self.client.get("/portal/compendium").status_code, 200)
        shell = self.client.post("/portal/api/v2/shell", json={
            "schema": "mycite.v2.portal.shell.request.v1",
            "surface_query": {"tool": "lcl_editor", "sandbox_filter": "climate"}})
        self.assertEqual(shell.status_code, 200)
        for key in (None, "", "not the key", read_card(self.card).token):
            with self.subTest(key=key):
                answered = self.branch("Rooms", key=key)
                self.assertEqual(answered.status_code, 401)
                self.assertEqual(answered.get_json(), {"ok": False, "error": NO_KEY})
                # The browser is told what to ask its user for.
                self.assertEqual(answered.headers["WWW-Authenticate"], CHALLENGE)
        self.assertEqual(self.db.read_bytes(), before)
        self.assertNotIn("rooms", self.branches())

    def test_a_request_that_is_not_this_machines_own_is_refused_with_the_key_too(self) -> None:
        before = self.db.read_bytes()
        for how in ({"environ_overrides": {"REMOTE_ADDR": "192.0.2.7"}},
                    {"headers": {"X-Forwarded-For": "127.0.0.1"}},
                    {"headers": {"Via": "1.1 proxy"}},
                    {"base_url": "http://example.org"},
                    {"headers": {"Origin": "https://example.org"}},
                    {"headers": {"Origin": "null"}}):
            with self.subTest(how=how):
                answered = self.branch("Rooms", key=self.key, **how)
                self.assertEqual(answered.status_code, 403)
                self.assertFalse(answered.get_json()["ok"])
                self.assertNotIn("WWW-Authenticate", answered.headers)
        self.assertEqual(self.db.read_bytes(), before)
        # The page's own origin is its own.
        self.assertEqual(self.branch("Rooms", key=self.key,
                                     headers={"Origin": "http://localhost"}).status_code, 200)

    def test_a_write_the_shell_makes_for_a_framed_app_is_refused_key_or_no_key(self) -> None:
        """A hosting service judges a framed app's half of a write by what the instance
        configured the app for; this host keeps no such configuration, so it makes no write
        for an app it does not serve from a directory (those:
        ``test_an_apps_write_is_its_own_or_refused``)."""
        from micyte.ui.app_frame import APP_HEADER
        from micyte.ui.local_host import APP_WRITE_REFUSED

        before = self.db.read_bytes()
        for key in (self.key, None):
            with self.subTest(key=bool(key)):
                answered = self.branch("Rooms", key=key, headers={APP_HEADER: "fixture_board_app"})
                self.assertEqual(answered.status_code, 403)
                self.assertEqual(answered.get_json(), {"ok": False, "error": APP_WRITE_REFUSED})
                self.assertNotIn("WWW-Authenticate", answered.headers)
        self.assertEqual(self.db.read_bytes(), before)
        self.assertEqual(self.branch("Rooms", key=self.key).status_code, 200, "the page's own")

    def test_only_json_is_an_action_so_a_form_from_anywhere_is_not_one(self) -> None:
        before = self.db.read_bytes()
        for kind, data in (("application/x-www-form-urlencoded", "sandbox_id=climate&label=Rooms"),
                           ("text/plain", '{"sandbox_id": "climate", "label": "Rooms"}'),
                           ("multipart/form-data; boundary=x", "--x--")):
            with self.subTest(kind=kind):
                answered = self.client.post(self.BRANCH, data=data, content_type=kind,
                                            headers={"Authorization": basic(self.key)})
                self.assertEqual(answered.status_code, 415)
        self.assertEqual(self.db.read_bytes(), before)

    def test_an_action_nobody_performs_here_is_said_so_and_asks_for_no_key(self) -> None:
        for route in ("/portal/api/v2/mutations/apply", "/portal/api/v2/agro/save_ag_profile",
                      "/portal/api/v2/viewscope/save_viewscope_row"):
            with self.subTest(route=route):
                answered = self.client.post(route, json={"sandbox_id": "climate"})
                self.assertEqual(answered.status_code, 404)
                self.assertEqual(answered.get_json(), {
                    "ok": False, "error": f"this host does not perform {route.rsplit('/', 1)[1]}"})
                self.assertNotIn("WWW-Authenticate", answered.headers)

    def test_a_body_longer_than_an_action_may_be_is_not_read(self) -> None:
        from micyte.ui.local_host import create_local_app

        with mock.patch.object(mpi_http, "ACTION_BODY_MAX", 64):
            client = create_local_app(str(self.db), session=self.session).test_client()
            long = self.branch("R" * 200, key=self.key, client=client)
            short = self.branch("Rooms", key=self.key, client=client)
        self.assertEqual((long.status_code, short.status_code), (413, 200))
        self.assertNotIn("r" * 200, self.branches())

    def test_what_the_verb_refuses_is_the_verbs_sentence(self) -> None:
        answered = self.client.post("/portal/api/v2/agro/rename_node",
                                    json={"sandbox_id": "climate", "node": "9-9", "label": "x"},
                                    headers={"Authorization": basic(self.key)})
        self.assertEqual((answered.status_code, answered.get_json()),
                         (400, {"ok": False, "error": "9-9 is not a defined lcl node"}))

    def test_a_sandbox_or_an_instance_that_is_not_this_stores(self) -> None:
        for body, status in (({"sandbox_id": "nowhere", "label": "x"}, 404),
                             ({"label": "x"}, 404),
                             ({"sandbox_id": "climate", "label": "x", "msn_id": "3-2-3-17-99-1"}, 403)):
            with self.subTest(body=body):
                answered = self.client.post(self.BRANCH, json=body,
                                            headers={"Authorization": basic(self.key)})
                self.assertEqual(answered.status_code, status)
                self.assertTrue(answered.get_json()["error"])

    def test_the_edit_address_asks_for_the_key_and_then_shows_the_page(self) -> None:
        from micyte.ui.local_host import EDIT_ROUTE

        asked = self.client.get(EDIT_ROUTE)
        self.assertEqual(asked.status_code, 401)
        self.assertEqual(asked.headers["WWW-Authenticate"], CHALLENGE)
        self.assertEqual(asked.headers["Cache-Control"], "no-store")
        self.assertIn(NO_KEY, asked.get_data(as_text=True))
        wrong = self.client.get(EDIT_ROUTE, headers={"Authorization": basic("not the key")})
        self.assertEqual(wrong.status_code, 401)
        given = self.client.get(f"{EDIT_ROUTE}?tool=lcl_editor&sandbox_filter=climate",
                                headers={"Authorization": basic(self.key)})
        self.assertEqual(given.status_code, 302)
        self.assertEqual(given.headers["Location"],
                         "/portal/compendium?tool=lcl_editor&sandbox_filter=climate")
        self.assertEqual(self.client.get(EDIT_ROUTE, headers={"Authorization": basic(self.key)})
                         .headers["Location"], "/portal/compendium")
        # ...and nobody elsewhere is asked for it.
        for how in ({"base_url": "http://example.org"},
                    {"environ_overrides": {"REMOTE_ADDR": "192.0.2.7"}},
                    {"headers": {"X-Forwarded-For": "127.0.0.1"}}):
            with self.subTest(how=how):
                elsewhere = self.client.get(EDIT_ROUTE, **how)
                self.assertEqual(elsewhere.status_code, 403)
                self.assertNotIn("WWW-Authenticate", elsewhere.headers)

    def test_the_key_is_in_nothing_the_host_sends(self) -> None:
        from micyte.ui.local_host import EDIT_ROUTE

        auth = {"Authorization": basic(self.key)}
        sent = [self.client.get("/portal/compendium", headers=auth),
                self.client.get(EDIT_ROUTE, headers=auth),
                self.client.post("/portal/api/v2/shell", headers=auth, json={
                    "schema": "mycite.v2.portal.shell.request.v1",
                    "surface_query": {"tool": "lcl_editor", "sandbox_filter": "climate"}}),
                self.branch("Rooms", key=self.key),
                self.branch("Rooms", key="not the key")]
        for answered in sent:
            self.assertNotIn(self.key, answered.get_data(as_text=True))
            self.assertNotIn(self.key, repr(list(answered.headers)))
            self.assertFalse(answered.headers.getlist("Set-Cookie"))

    def test_a_seats_token_is_not_the_key_and_the_key_is_not_a_seats_token(self) -> None:
        token = read_card(self.card).token
        self.assertEqual(self.branch("Rooms", key=token).status_code, 401)
        read = json.dumps({"mpi": 0, "verb": "read", "node": "1-3"})
        for header in (f"Bearer {self.key}", basic(self.key)):
            with self.subTest(header=header[:6]):
                answered = self.client.post(MPI_ROUTE, data=read, content_type=JSON_TYPE,
                                            headers={"Authorization": header})
                self.assertEqual(answered.status_code, 401)
        self.assertNotIn("rooms", self.branches())

    def test_only_these_addresses_take_a_post(self) -> None:
        # A route that writes is one somebody added here on purpose.
        from micyte.ui.local_host import create_local_app

        def posts(app) -> set[str]:
            return {rule.rule for rule in app.url_map.iter_rules() if "POST" in rule.methods}

        page = {"/portal/api/v2/shell", "/portal/api/v2/<family>/<action>"}
        self.assertEqual(posts(self.app), page | {MPI_ROUTE})
        self.assertEqual(posts(create_local_app(str(self.db))), page)

    def test_a_host_handed_no_session_writes_nothing_and_asks_for_nothing(self) -> None:
        from micyte.ui.local_host import EDIT_ROUTE, create_local_app

        before = self.db.read_bytes()
        client = create_local_app(str(self.db)).test_client()
        for key in (None, self.key, ""):
            with self.subTest(key=key):
                answered = self.branch("Rooms", key=key, client=client)
                self.assertEqual((answered.status_code, answered.get_json()),
                                 (401, {"ok": False, "error": NO_KEY_MADE}))
                self.assertNotIn("WWW-Authenticate", answered.headers)
        asked = client.get(EDIT_ROUTE, headers={"Authorization": basic(self.key)})
        self.assertEqual(asked.status_code, 401)
        self.assertNotIn("WWW-Authenticate", asked.headers)
        self.assertEqual(self.db.read_bytes(), before)

    def test_a_store_that_keeps_no_system_tree_is_read_and_not_edited(self) -> None:
        from micyte.ui.local_host import create_local_app

        bare = self.dir / "bare.sqlite3"
        sqlite3.connect(bare).close()
        client = create_local_app(str(bare), session=self.session).test_client()
        self.assertEqual(client.get("/portal/compendium").status_code, 200)
        answered = self.branch("Rooms", key=self.key, client=client)
        self.assertEqual((answered.status_code, answered.get_json()), (404, {
            "ok": False,
            "error": "this store keeps no system tree, so nobody is seated in it to act"}))


@unittest.skipIf(flask is None, "the local host needs Flask (micyte[ui])")
class WhoIsAnswered(_Home):
    """Bound to loopback, the page answers only a request that names this machine; a page of
    another site pointed at the port by a name that resolves to 127.0.0.1 (DNS rebinding) is
    answered nothing. Bound wider, the page is read under any name, and still nothing is
    written but from this machine."""

    ELSEWHERE = ("rebound.example", "rebound.example:6200", "192.0.2.7:6200", "localhost.example")
    HERE = ("localhost", "localhost:6200", "127.0.0.1:6200", "127.0.0.9", "[::1]:6200")

    def setUp(self) -> None:
        super().setUp()
        self.session = InstanceSession()
        self.key = self.session.issue()

    def page(self, **how):
        """A test client of the local host made with ``how``."""
        from micyte.ui.local_host import create_local_app

        return create_local_app(str(self.db), session=self.session, **how).test_client()

    def asked(self, client, host: str) -> dict[str, int]:
        """What each kind of route answers under ``host``."""
        branch = {"sandbox_id": "climate", "label": "Rooms"}
        return {
            "the page": client.get(SYSTEM_ROOT_ROUTE, headers={"Host": host}).status_code,
            "its request": client.post("/portal/api/v2/shell", json={"surface_query": {}},
                                       headers={"Host": host}).status_code,
            "a file": client.get("/portal/static/portal.css", headers={"Host": host}).status_code,
            "the root": client.get("/", headers={"Host": host}).status_code,
            "an action": client.post("/portal/api/v2/agro/define_root_type", json=branch,
                                     headers={"Host": host, "Authorization": basic(self.key)}
                                     ).status_code,
        }

    def test_on_loopback_a_name_that_is_not_this_machines_is_answered_nothing(self) -> None:
        client = self.page()
        before = self.db.read_bytes()
        for host in self.ELSEWHERE:
            with self.subTest(host=host):
                self.assertEqual(set(self.asked(client, host).values()), {403})
                answered = client.get(SYSTEM_ROOT_ROUTE, headers={"Host": host})
                self.assertEqual(answered.get_data(as_text=True), mpi_http.NOT_THIS_MACHINE + "\n")
                self.assertEqual(answered.headers["Cache-Control"], "no-store")
                # A route a page reads JSON from is answered in JSON, as its refusals are.
                answered = client.post("/portal/api/v2/agro/define_root_type",
                                       json={"sandbox_id": "climate", "label": "Rooms"},
                                       headers={"Host": host, "Authorization": basic(self.key)})
                self.assertEqual(answered.get_json(),
                                 {"ok": False, "error": mpi_http.NOT_THIS_MACHINE})
        self.assertEqual(self.db.read_bytes(), before)

    def test_on_loopback_this_machines_names_are_answered(self) -> None:
        client = self.page()
        for host in self.HERE:
            with self.subTest(host=host):
                self.assertEqual(self.asked(client, host),
                                 {"the page": 200, "its request": 200, "a file": 200,
                                  "the root": 302, "an action": 200})

    def test_bound_wider_the_page_is_read_under_any_name_and_written_from_here_only(self) -> None:
        client = self.page(any_host=True)
        before = self.db.read_bytes()
        for host in self.ELSEWHERE:
            with self.subTest(host=host):
                self.assertEqual(self.asked(client, host),
                                 {"the page": 200, "its request": 200, "a file": 200,
                                  "the root": 302, "an action": 403})
        self.assertEqual(self.db.read_bytes(), before)


class TheCommand(_Home):
    def serve(self, *argv: str) -> tuple[str, mock.Mock]:
        app = mock.Mock()
        with mock.patch("micyte.ui.local_host.create_local_app", return_value=app) as made:
            code, out, _ = _run(["serve", "--db", str(self.db), *argv])
        self.assertEqual(code, 0)
        app.run.assert_called_once()
        return out, made

    def test_serve_prints_where_to_edit_and_the_key_the_host_was_handed(self) -> None:
        out, made = self.serve("--port", "6311")
        lines = [line.strip() for line in out.splitlines()]
        self.assertIn("http://127.0.0.1:6311/edit", out)
        session = made.call_args.kwargs["session"]
        self.assertIsInstance(session, InstanceSession)
        proved = [line for line in lines if session.prove(line) is not None]
        self.assertEqual(len(proved), 1, "the key is printed once, on a line of its own")
        again, made_again = self.serve("--port", "6311")
        self.assertNotIn(proved[0], again)
        self.assertIsNone(made_again.call_args.kwargs["session"].prove(proved[0]))

    def test_the_key_is_made_whether_or_not_the_call_door_is_open(self) -> None:
        for argv in ((), ("--door",)):
            with self.subTest(argv=argv):
                _, made = self.serve(*argv)
                self.assertTrue(made.call_args.kwargs["session"].issued)
                self.assertEqual(made.call_args.kwargs["door"] is not None, bool(argv))

    def test_the_address_to_edit_at_is_always_this_machines_own(self) -> None:
        for host, name in (("127.0.0.1", "127.0.0.1"), ("localhost", "localhost"),
                           ("::1", "[::1]"), ("127.0.0.9", "127.0.0.9"),
                           ("0.0.0.0", "127.0.0.1"), ("::", "127.0.0.1"),
                           ("192.0.2.7", "127.0.0.1"), ("example.com", "127.0.0.1")):
            with self.subTest(host=host):
                self.assertEqual(_local_name(host), name)
        out, _ = self.serve("--host", "0.0.0.0", "--port", "6312")
        self.assertIn("http://127.0.0.1:6312/edit", out)
        self.assertNotIn("http://0.0.0.0:6312/edit", out)

    def test_only_a_host_bound_wider_than_loopback_answers_any_name(self) -> None:
        for host, any_host in (("127.0.0.1", False), ("localhost", False), ("::1", False),
                               ("0.0.0.0", True), ("192.0.2.7", True), ("example.com", True)):
            with self.subTest(host=host):
                _, made = self.serve("--host", host)
                self.assertIs(made.call_args.kwargs["any_host"], any_host)


if __name__ == "__main__":
    unittest.main()
