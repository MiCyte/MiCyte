"""An app's directory on its developer's machine: made, checked, served and packed.

An app somebody else writes is a directory of four files (``micyte.ui.app_archive``). This
module is what ``python -m micyte.ui app`` does with one, and what the local host uses to
draw an app straight from its directory, so a change to a file is seen on the next load.

    new(directory, app_id=)             a working app, copied from the package's example
    check(directory)                    everything a host would refuse of it, in sentences
    pack_to(directory, out)             the one file a host keeps, and its sha256
    store_for(db, sandbox=, title=)     a store to try it on, made when there is none
    DirectoryApp(directory, sandbox_id) the app as the local host serves it

Nothing here runs an app's script. ``check`` reads the script as text only, to say when it
never registers a container the declaration names.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from micyte import __version__

from .app_archive import (
    DECLARATION_FILE,
    ArchiveRefused,
    Declaration,
    declaration,
    framed,
    pack,
)
from .app_frame import FramedExtension, FrameRefused
from .app_version import (
    VERSION_FILE,
    AppVersion,
    AppVersionError,
    engine_line,
    read_app_version,
    version_refusals,
)
from .envelope import PORTAL_RUNTIME_ENVELOPE_SCHEMA

#: The app ``new`` copies, and its id, which ``new`` writes the new app's id over.
EXAMPLE_DIR = Path(__file__).resolve().parent / "app_example"
EXAMPLE_ID = "jobs_example"
#: What the example calls itself; `new` writes the new app's id in words over it.
EXAMPLE_TITLE = "Jobs example"
_APP_ID = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*")


class AppDirectoryError(ValueError):
    """A directory that cannot be made, or one that is not an app's; the message is a
    sentence for whoever typed the command."""


@dataclass(frozen=True)
class DirectoryApp:
    """An app served from its directory, opened on one sandbox. Its files are read each
    time they are asked for."""

    directory: str
    sandbox_id: str
    title: str = ""

    def declaration(self) -> Declaration:
        return declaration(self.directory)

    def version(self) -> AppVersion:
        return read_app_version(self.directory)

    def extension(self) -> FramedExtension:
        return framed(self.directory, title=self.title)


def new(directory: str | Path, *, app_id: str) -> list[str]:
    """Make ``directory`` as a working app called ``app_id``: the package's example with
    the id written over its own, and the engine this package is. Answers the files made."""
    root = Path(directory)
    if not _APP_ID.fullmatch(app_id) or len(app_id) > 64:
        raise AppDirectoryError(f"{app_id!r} is not an app id: lower-case words joined by "
                                "single underscores, 64 characters at most")
    if root.exists():
        raise AppDirectoryError(f"{root} is already there; an app is made in a directory "
                                "of its own")
    root.mkdir(parents=True)
    made = []
    for source in sorted(EXAMPLE_DIR.iterdir()):
        if source.suffix not in (".json", ".js", ".css"):
            continue
        text = source.read_text(encoding="utf-8").replace(EXAMPLE_ID, app_id)
        text = text.replace(f'"title": "{EXAMPLE_TITLE}"',
                            f'"title": "{app_id.replace("_", " ").capitalize()}"')
        if source.name == VERSION_FILE:
            # Whatever line the example was last written for: the new app is for this engine.
            text = re.sub(r'"engine": "[^"]*"', f'"engine": "{engine_line(__version__)}"', text)
        (root / source.name).write_text(text, encoding="utf-8")
        made.append(source.name)
    return made


def check(directory: str | Path) -> tuple[list[str], list[str]]:
    """``(problems, notes)`` for the app in ``directory``. A problem is something a host
    refuses; with none, the directory packs and opens on a host of this engine. A note is
    something a host does not refuse and the developer probably did not mean."""
    from micyte.engine import apps as _apps

    from .manifest import build_shell_asset_manifest

    root = Path(directory)
    if not root.is_dir():
        return [f"{root} is not a directory"], []
    problems: list[str] = []
    notes: list[str] = []
    version = None
    try:
        version = read_app_version(root)
    except AppVersionError as exc:
        problems.append(f"{VERSION_FILE}: it {exc}" if str(exc).startswith("has no")
                        else f"{VERSION_FILE} {exc}")
    declared = None
    try:
        declared = declaration(root)
    except ArchiveRefused as exc:
        problems.append(str(exc))
    if declared is None or version is None:
        return problems, notes
    try:
        pack(root)
    except ArchiveRefused as exc:
        problems.append(str(exc))
    problems.extend(f"{VERSION_FILE}: {why}" for why in version_refusals(
        version, held_archetypes={}, ui_surfaces=(PORTAL_RUNTIME_ENVELOPE_SCHEMA,),
        engine=__version__))
    _types, wrong = _apps.declared(declared.records)
    problems.extend(f"{DECLARATION_FILE}: {why}" for why in wrong)
    problems.extend(
        f"{DECLARATION_FILE}: no host makes the write {write!r} for an app that arrives as "
        f"a file; it asks for {', '.join(_apps.WRITES)}"
        for write in _apps.undeclared_writes(declared.writes))
    try:
        build_shell_asset_manifest(build_id="check", framed=(framed(root),))
    except (FrameRefused, ArchiveRefused) as exc:
        problems.append(f"{DECLARATION_FILE}: {exc}")
    if len(declared.containers) != 1:
        notes.append(f"{DECLARATION_FILE} names {len(declared.containers)} containers; an app "
                     "that arrives as a file is handed its first and drawn there")
    script = root / declared.script
    if script.is_file():
        text = script.read_text(encoding="utf-8", errors="replace")
        for container in declared.containers[:1]:
            if not re.search(r"MyCiteApp\s*\.\s*register\(\s*[\"']" + re.escape(container)
                             + r"[\"']", text):
                notes.append(f"{declared.script} never calls MyCiteApp.register"
                             f"(\"{container}\", ...), so nothing would be drawn")
    if declared.writes and not declared.records:
        notes.append(f"{DECLARATION_FILE} lists writes and no records, so there is nothing "
                     "the app could write")
    return problems, notes


def pack_to(directory: str | Path, out: str | Path = "") -> tuple[Path, str, int]:
    """Write the app's one file and answer ``(where, its sha256, its size)``. Without
    ``out`` it is ``<app_id>-<version>.zip`` beside the directory."""
    root = Path(directory)
    blob = pack(root)
    version = read_app_version(root)
    target = Path(out) if out else root.resolve().parent / f"{version.app_id}-{version.version}.zip"
    target.write_bytes(blob)
    return target, hashlib.sha256(blob).hexdigest(), len(blob)


def store_for(db: str | Path, *, sandbox: str, title: str, adopt: Any) -> list[str]:
    """Make sure ``db`` is a store that holds ``sandbox``: the store is made when the file
    is not there, and the sandbox when the store's tree has none of that name. ``adopt`` is
    how the caller takes a store's policy (the command line's own). Answers what was made."""
    from micyte.core.instance_baseline import LCL_DOCUMENT
    from micyte.engine import Engine, provision
    from micyte.engine.write_kernel import load_live

    path = Path(db)
    made: list[str] = []
    if not path.is_file():
        adopt(path, new=True)
        provision.init_store(path, title="Home", draft_base=True)
        made.append(f"a store at {path}")
    adopt(path)
    store = Engine.open(str(path)).store
    _live, none = load_live(store, ("anchor", LCL_DOCUMENT), sandbox=sandbox)
    if none:
        provision.enrol(store, sandbox=sandbox, title=title, manager=True)
        made.append(f"the sandbox {sandbox!r}")
    return made


__all__ = ["EXAMPLE_DIR", "EXAMPLE_ID", "AppDirectoryError", "DirectoryApp", "check", "new",
           "pack_to", "store_for"]
