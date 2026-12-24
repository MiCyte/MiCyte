"""``python -m micyte.ui serve --db <store>``: the shell over a store on this machine.

Serves on the loopback address unless ``--host`` says otherwise; the local host signs nobody
in, so binding it wider shows the store to whoever can reach the port. Needs Flask
(``pip install "micyte[ui]"``).

``python -m micyte.ui themes --db <store>`` lists the store's theme library;
``--seed --msn <msn>`` writes the five seed themes into a store that keeps none.

``python -m micyte.ui init --db <new store>`` makes a store on this disk: an instance, its
own tree and its library (``micyte.engine.provision``). ``enrol --db <store> --sandbox
<name> --title <title> --card <file>`` seats a party in it and writes its seat card; with
``--manager`` the party runs the sandbox, otherwise it is a module with a document of its
own. ``card --db <store> --node <node> --card <file>`` writes a new card for a seat that is
already there, and the old one stops working. With ``--signed`` either writes a card that
carries a key of the seat's own instead of a token: the seat signs each call with it, and the
store's door keeps only its public half (needs ``pip install "micyte[keys]"``). ``seats
--db <store>`` lists who is seated and how far each module's document has been filled.
``serve --door`` then answers those parties' MPI calls, on this machine only
(``docs/wiki/94-the-local-network.md``).

``python -m micyte.ui app`` is for an app somebody writes as a directory of four files
(``docs/wiki/85-writing-an-app.md``): ``app new <dir>`` makes a working one, ``app check
<dir>`` says everything a host would refuse of it, ``app serve <dir>`` draws it on a store
of this machine (made beside the directory when there is none), ``app payload <dir>`` prints
what its frame is handed, and ``app pack <dir>`` writes the one file a host keeps.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m micyte.ui", description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    serve = sub.add_parser("serve", help="serve the shell over a store")
    serve.add_argument("--db", required=True, type=Path, help="the SQLite store to open")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=6200)
    serve.add_argument("--rail", default="", help="comma-separated tool ids that keep a rail cell")
    serve.add_argument("--door", action="store_true",
                       help="answer the MPI calls of parties seated in this store (loopback only)")
    init = sub.add_parser("init", help="make a new store: an instance, its own tree, its library")
    init.add_argument("--db", required=True, type=Path, help="where the new store goes")
    init.add_argument("--title", default="Home", help="what the instance is called")
    init.add_argument("--draft-base", action="store_true",
                      help="make it from the base while the base is still a draft")
    enrol = sub.add_parser("enrol", help="seat a party in a store and write its seat card")
    enrol.add_argument("--db", required=True, type=Path, help="the SQLite store to open")
    enrol.add_argument("--sandbox", required=True, help="the sandbox it is seated in")
    enrol.add_argument("--title", required=True, help="what the party is called")
    enrol.add_argument("--manager", action="store_true",
                       help="seat it at the sandbox itself; otherwise it is a module")
    enrol.add_argument("--name", default="", help="a module's document (from its title when absent)")
    enrol.add_argument("--card", required=True, type=Path,
                       help="where its seat card is written (a new file, for its owner alone)")
    enrol.add_argument("--signed", action="store_true",
                       help="the card carries a key of the seat's own, not a token")
    card = sub.add_parser("card", help="write a new seat card for a seat that is already there")
    card.add_argument("--db", required=True, type=Path, help="the SQLite store to open")
    card.add_argument("--node", required=True, help="the seat's node, as enrol printed it (1-3-3)")
    card.add_argument("--card", required=True, type=Path,
                      help="where the new card is written (a new file, for its owner alone)")
    card.add_argument("--signed", action="store_true",
                      help="the card carries a key of the seat's own, not a token")
    fix = sub.add_parser("fix", help="cut a version of a document that has an address")
    fix.add_argument("--db", required=True, type=Path, help="the SQLite store to open")
    fix.add_argument("--node", required=True, help="the document's node, a source (1-4-3-1)")
    seats = sub.add_parser("seats", help="list who is seated in a store, and each module's document")
    seats.add_argument("--db", required=True, type=Path, help="the SQLite store to open")
    themes = sub.add_parser("themes", help="list the store's theme library, or seed one")
    themes.add_argument("--db", required=True, type=Path, help="the SQLite store to open")
    themes.add_argument("--seed", action="store_true", help="write the five seed themes")
    themes.add_argument("--msn", default="", help="the instance that keeps the library (--seed)")
    app = sub.add_parser("app", help="make, check, serve or pack an app's directory")
    verbs = app.add_subparsers(dest="verb", required=True)
    new = verbs.add_parser("new", help="make a working app in a new directory")
    new.add_argument("directory", type=Path)
    new.add_argument("--id", default="", help="the app's id (the directory's name when absent)")
    check = verbs.add_parser("check", help="say everything a host would refuse of it")
    check.add_argument("directory", type=Path)
    pack = verbs.add_parser("pack", help="write the one file a host keeps")
    pack.add_argument("directory", type=Path)
    pack.add_argument("--out", default="", help="where (beside the directory when absent)")
    for name, said in (("serve", "draw it on a store of this machine"),
                       ("payload", "print what its frame is handed")):
        verb = verbs.add_parser(name, help=said)
        verb.add_argument("directory", type=Path)
        verb.add_argument("--db", type=Path, default=None,
                          help="the store (<directory>.dev.db, made when absent)")
        verb.add_argument("--sandbox", default="", help="the sandbox it is opened on (its id)")
        if name == "serve":
            verb.add_argument("--host", default="127.0.0.1")
            verb.add_argument("--port", type=int, default=6200)
    args = parser.parse_args(argv)
    if args.command == "app":
        return _app(args)
    if args.command == "init":
        return _init(args)
    if not args.db.is_file():
        print(f"no store at {args.db}", file=sys.stderr)
        return 2
    if args.command == "themes":
        return _themes(args)
    if args.command == "enrol":
        return _enrol(args)
    if args.command == "card":
        return _card(args)
    if args.command == "fix":
        return _fix(args)
    if args.command == "seats":
        return _seats(args)
    import ipaddress

    try:
        loopback = ipaddress.ip_address(args.host).is_loopback
    except ValueError:
        loopback = args.host == "localhost"
    door = None
    if args.door:
        from micyte.adapters.local_policy import LocalDoor

        if not loopback:
            print("--door answers calls on this machine only; leave --host on the loopback "
                  "address", file=sys.stderr)
            return 2
        door = LocalDoor(args.db)
        from micyte.adapters import ed25519

        # A seat that signs is checked only where something can check it; without the
        # library a signed call is refused, and a token still works.
        if not ed25519.install():
            print('seats that sign their calls are refused here: pip install "micyte[keys]"',
                  file=sys.stderr)
    # The page may write as the instance, so this process takes the store's policy whether
    # or not it answers calls: the store's doors refuse a writer that has not.
    _adopt_store_policy(args.db)
    try:
        from micyte.adapters.local_policy import InstanceSession

        from .local_host import EDIT_ROUTE, create_local_app
        session = InstanceSession()
        key = session.issue()
        # Bound wider than loopback, the page is read by whoever reaches the port, under
        # whatever name; on loopback, only under this machine's names (DNS rebinding).
        app = create_local_app(str(args.db), rail=[t for t in args.rail.split(",") if t.strip()],
                               door=door, session=session, any_host=not loopback)
    except ModuleNotFoundError as exc:
        if exc.name == "flask":
            print('the local host needs Flask: pip install "micyte[ui]"', file=sys.stderr)
            return 2
        raise
    print(f"MiCyte shell over {args.db} at http://{args.host}:{args.port}/")
    # The key is this run's and is shown here once. A browser that is given it edits the
    # store as the instance, from this machine only; without it the page only reads.
    print(f"  to edit it, open  http://{_local_name(args.host)}:{args.port}{EDIT_ROUTE}  "
          "and give this key as the password (any user name):")
    print(f"  {key}")
    if door is not None:
        print("answering MPI calls from parties seated in this store, on this machine only")
    app.run(host=args.host, port=args.port, debug=False, use_reloader=False)
    return 0


def _app(args: argparse.Namespace) -> int:
    """``python -m micyte.ui app <verb> <directory>``."""
    from . import app_dev
    from .app_archive import ArchiveRefused
    from .app_version import AppVersionError

    directory = args.directory
    if args.verb == "new":
        try:
            made = app_dev.new(directory, app_id=args.id or directory.name)
        except app_dev.AppDirectoryError as exc:
            print(f"refused: {exc}", file=sys.stderr)
            return 1
        print(f"made {directory}: {', '.join(made)}")
        print(f"  next: python -m micyte.ui app check {directory}")
        print(f"        python -m micyte.ui app serve {directory}")
        return 0
    problems, notes = app_dev.check(directory)
    if args.verb == "check":
        for note in notes:
            print(f"note: {note}")
        for problem in problems:
            print(f"refused: {problem}", file=sys.stderr)
        if not problems:
            print(f"{directory}: a host of engine {_engine()} would open this app")
        return 1 if problems else 0
    if problems:
        for problem in problems:
            print(f"refused: {problem}", file=sys.stderr)
        return 1
    if args.verb == "pack":
        try:
            where, digest, size = app_dev.pack_to(directory, args.out)
        except (ArchiveRefused, AppVersionError, OSError) as exc:
            print(f"refused: {exc}", file=sys.stderr)
            return 1
        print(f"packed {where} ({size} bytes)")
        print(f"  sha256 {digest}")
        return 0
    return _app_on_a_store(args, app_dev)


def _engine() -> str:
    from micyte import __version__

    from .app_version import engine_line

    return engine_line(__version__)


def _app_on_a_store(args: argparse.Namespace, app_dev: Any) -> int:
    """``app serve`` and ``app payload``: the app opened on a sandbox of a store on this
    machine. The store and the sandbox are made when they are not there, and the app's
    record types are made on the sandbox's tree: whoever runs this command is the
    instance, and it is the one place the app is initialised here."""
    import json

    from micyte.engine import Engine, provision
    from micyte.engine import apps as kept

    directory = args.directory.resolve()
    served = app_dev.DirectoryApp(str(directory), "", "")
    declared, version = served.declaration(), served.version()
    sandbox = args.sandbox or declared.app_id
    db = args.db or directory.parent / f"{directory.name}.dev.db"
    try:
        made = app_dev.store_for(db, sandbox=sandbox, title=declared.app_id,
                                 adopt=_adopt_store_policy)
    except provision.ProvisionError as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 1
    for what in made:
        print(f"made {what}", file=sys.stderr)
    engine = Engine.open(str(db))
    placed = kept.initialise(engine.store, sandbox_id=sandbox, app_id=declared.app_id,
                             records=declared.records)
    if not placed.get("ok"):
        print(f"refused: {placed.get('error')}", file=sys.stderr)
        # The commonest cause while an app is being written: a type's fields were changed
        # after this store made the type. The store is the developer's to throw away.
        print(f"  {db} keeps the record types as they were first made here; stop the "
              "server and delete that file to start again with none", file=sys.stderr)
        return 1
    for token in placed.get("made", []):
        print(f"made the record type {token!r} on {sandbox}", file=sys.stderr)
    served = app_dev.DirectoryApp(str(directory), sandbox,
                                  declared.title or declared.app_id)
    if args.verb == "payload":
        print(json.dumps(kept.handed(
            engine.store, sandbox_id=sandbox, app_id=declared.app_id,
            container=declared.containers[0], records=declared.records,
            title=declared.title or declared.app_id, version=version.version,
            can_write=True), indent=2))
        return 0
    import ipaddress
    from urllib.parse import urlencode

    try:
        loopback = ipaddress.ip_address(args.host).is_loopback
    except ValueError:
        loopback = args.host == "localhost"
    try:
        from micyte.adapters.local_policy import InstanceSession

        from .local_host import EDIT_ROUTE, create_local_app
        session = InstanceSession()
        key = session.issue()
        app = create_local_app(engine, session=session, any_host=not loopback, apps=(served,))
    except ModuleNotFoundError as exc:
        if exc.name == "flask":
            print('the local host needs Flask: pip install "micyte[ui]"', file=sys.stderr)
            return 2
        raise
    opened = urlencode({"tool": declared.app_id, "sandbox_filter": sandbox})
    at = f"http://{_local_name(args.host)}:{args.port}"
    print(f"{declared.app_id} {version.version} from {directory}, on sandbox {sandbox} of {db}")
    print(f"  read it at   {at}/portal/compendium?{opened}")
    print(f"  to write, open  {at}{EDIT_ROUTE}?{opened}  first")
    print("  and give this key as the password (any user name):")
    print(f"  {key}")
    print("  a file you change is drawn the next time the page is loaded")
    app.run(host=args.host, port=args.port, debug=False, use_reloader=False)
    return 0


def _local_name(host: str) -> str:
    """The name this machine's own browser reaches the host by: the address it is bound
    to when that is a loopback one, else the loopback address (bound wider, the page still
    edits from this machine only)."""
    import ipaddress

    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return host if host == "localhost" else "127.0.0.1"
    if not address.is_loopback:
        return "127.0.0.1"
    return f"[{host}]" if address.version == 6 else host


def _adopt_store_policy(db: Path, *, new: bool = False) -> None:
    """Key this process's writes the way the store is keyed (a new store: the way
    ``micyte.engine.provision`` keys one). A command line is where a process takes a
    store's policy; the store's doors refuse a writer that has not."""
    from micyte.adapters.sql import open_mos_store
    from micyte.adapters.sql.instance_archive import adopt_identity_policy, store_identity_policy
    from micyte.domains.system_tree import TENANT
    from micyte.engine.provision import STORE_POLICY

    if new:
        adopt_identity_policy(STORE_POLICY)
        return
    held = store_identity_policy(open_mos_store(db), tenant_id=TENANT)
    if held:
        adopt_identity_policy(held)


def _init(args: argparse.Namespace) -> int:
    from micyte.core.mpi import format_path
    from micyte.core.mpi.paths import check_of, format_check
    from micyte.engine import provision

    _adopt_store_policy(args.db, new=True)
    try:
        made = provision.init_store(args.db, title=args.title, draft_base=args.draft_base)
    except provision.ProvisionError as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 1
    print(f"made {made.path}")
    print(f"  instance  1  ({args.title}); not registered, so it has no msn yet")
    print(f"  library   {format_path(made.library)}  base {made.base_version} "
          f"({made.base_status}), check {format_check(check_of(made.library_hash))}")
    if made.base_status == "draft":
        print("  this store is made from a draft base: it is for trying things out")
    return 0


def _enrol(args: argparse.Namespace) -> int:
    from micyte.domains import system_tree
    from micyte.engine import Engine, provision

    if args.card.exists():
        print(f"refused: {args.card} is already there; a seat card is never written over a file",
              file=sys.stderr)
        return 1
    _adopt_store_policy(args.db)
    store = Engine.open(args.db).store
    try:
        enrolled = provision.enrol(store, sandbox=args.sandbox, title=args.title,
                                   manager=args.manager, name=args.name)
    except (provision.ProvisionError, system_tree.NoSystemTree, system_tree.SystemTreeError) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 1
    return _hand_card(args, store, enrolled, said="seated a")


def _card(args: argparse.Namespace) -> int:
    from micyte.core.mpi import MpiFormatError, parse_path
    from micyte.domains import system_tree
    from micyte.engine import Engine, provision

    if args.card.exists():
        print(f"refused: {args.card} is already there; a seat card is never written over a file",
              file=sys.stderr)
        return 1
    store = Engine.open(args.db).store
    try:
        seat = provision.seated(store, parse_path(args.node))
    except MpiFormatError:
        print(f"refused: {args.node!r} is not a node (a seat is written 1-4-3 or 1-4-3-1)",
              file=sys.stderr)
        return 1
    except (provision.ProvisionError, system_tree.NoSystemTree, system_tree.SystemTreeError) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 1
    return _hand_card(args, store, seat, said="a new card for the")


def _fix(args: argparse.Namespace) -> int:
    from micyte.core.mpi import MpiFormatError, format_path, parse_path
    from micyte.domains import system_tree
    from micyte.engine import Engine, provision

    try:
        cut = provision.fix_version(Engine.open(args.db).store, parse_path(args.node))
    except MpiFormatError:
        print(f"refused: {args.node!r} is not a node (a source is written 1-4-3-1)",
              file=sys.stderr)
        return 1
    except (provision.ProvisionError, system_tree.NoSystemTree, system_tree.SystemTreeError) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 1
    where = format_path(cut.node)
    if cut.minted:
        print(f"fixed {where}: {cut.hash}")
    else:
        print(f"nothing to fix: {where} already carries {cut.hash}")
    return 0


def _seats(args: argparse.Namespace) -> int:
    from micyte.adapters.local_policy import LocalDoor, SeatFileError
    from micyte.core.mpi import format_path
    from micyte.domains import system_tree
    from micyte.engine import Engine, provision

    try:
        found = provision.parties(Engine.open(args.db).store)
        carded = LocalDoor(args.db).holders()
    except (system_tree.NoSystemTree, system_tree.SystemTreeError, SeatFileError) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 1
    for party in found:
        where = format_path(party.node)
        if party.rank == "instance":
            print(f"{where:<9} instance  {party.title}")
            continue
        what = f"{party.sandbox}/{party.document}" if party.document else party.sandbox
        notes = ["retired" if party.retired else
                 ("has a card" if where in carded else "no card: write one with the card command"),
                 "profile stated" if party.profiled else "no profile yet"]
        if party.rank == "module":
            filled = party.entries - party.blank
            notes.append(f"{filled:,} of {party.entries:,} entries filled" if party.entries
                         else "its document is empty")
        print(f"{where:<9} {party.rank:<9} {party.title}  ({what}): {'; '.join(notes)}")
    return 0


def _hand_card(args: argparse.Namespace, store: object, seat: object, *, said: str) -> int:
    """Issue the seat's token and write its card. The token replaces any the seat had, so
    a card written before this one stops proving the seat."""
    from micyte.adapters.local_policy import LocalDoor
    from micyte.adapters.mpi_http.card import CardError, SeatCard, write_card
    from micyte.core.mpi import Cite, format_path
    from micyte.core.mpi.paths import check_of
    from micyte.domains import system_tree
    from micyte.engine import provision

    try:
        version, digest = provision.held_library(store)
    except (provision.ProvisionError, system_tree.NoSystemTree, system_tree.SystemTreeError) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 1
    door = LocalDoor(args.db)
    signed = bool(getattr(args, "signed", False))
    if signed:
        from micyte.adapters import ed25519

        if not ed25519.available():
            print('refused: a seat\'s own key needs the cryptography library: '
                  'pip install "micyte[keys]"', file=sys.stderr)
            return 1
        key = ed25519.SeatKey.make()
        admitted = door.admit(seat.node, key.public())
        made = SeatCard(node=seat.node, token="", key=key.seed_text(), door=admitted.door,
                        generation=admitted.generation,
                        library=Cite((), version, check_of(digest)),
                        rank=seat.rank, sandbox=seat.sandbox, document=seat.document)
    else:
        token = door.issue(seat.node)
        made = SeatCard(node=seat.node, token=token, library=Cite((), version, check_of(digest)),
                        rank=seat.rank, sandbox=seat.sandbox, document=seat.document)
    try:
        write_card(args.card, made)
    except CardError as exc:
        door.revoke(seat.node)
        print(f"the seat is there, and its card could not be written: {exc}\n"
              f"write one with: python -m micyte.ui card --db {args.db} "
              f"--node {format_path(seat.node)} --card <file>", file=sys.stderr)
        return 1
    print(f"{said} {provision.describe(seat)}")
    print(f"  cites the library at {format_path(version)}")
    print(f"  its seat card is {args.card}; whoever holds that file calls as this seat")
    return 0


def _themes(args: argparse.Namespace) -> int:
    from micyte.engine import Engine

    from . import themes

    engine = Engine.open(args.db)
    if args.seed:
        if not args.msn.strip():
            print("--seed needs --msn: a library is kept by an instance", file=sys.stderr)
            return 2
        try:
            written = themes.write_library(engine.store, args.msn.strip())
        except themes.LibraryHeld as exc:
            print(f"refused: {exc}", file=sys.stderr)
            return 1
        said = "1 document" if len(written) == 1 else f"{len(written):,} documents"
        print(f"wrote {said} into the theme sandbox of {args.msn.strip()}")
    library = themes.read_themes(engine)
    if library["error"]:
        print(library["error"], file=sys.stderr)
        return 1
    for theme in library["themes"]:
        print(f"{theme['id']:12s} {theme['title']:12s} {len(theme['tokens'])} colours")
    for refusal in library["refused"]:
        print(f"{refusal['id']:12s} REFUSED: {refusal['reason']}")
    if not library["themes"] and not library["refused"]:
        print("this store keeps no theme library")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
