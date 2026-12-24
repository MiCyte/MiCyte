"""The datum engine a tool is handed.

A workbench tool used to be handed the authority store's FILE PATH and open the store
itself: 53 tools under ``micyte/tools`` constructed or reached a SQLite adapter, and a tool
that can open a file can only ever run over that file. An :class:`Engine` is what a tool is
handed instead. It answers the three things a tool needs from the store —

* :attr:`Engine.configured` — is there a store at all (a tool's "not configured" pane);
* :attr:`Engine.store` — the datum store, through ``micyte.ports.datum_store``'s doors;
* :meth:`Engine.identity` — what a memo keys on: the store's location and its version stamp
  (:attr:`Engine.key` alone, for a memo that keeps its own version);
* :attr:`Engine.directory` — where the store keeps the files it is not (a channel's stills
  manifests, a contact card);

— and nothing else, so what is underneath can change without a tool changing. Today it is
the SQLite adapter over one file; a native core would be another engine with the same
answers. That is the whole reason the handle exists, and why a tool never sees a path.

**The migration door.** Every tool's ``build_panel_payload`` is wrapped in
:func:`engine_handed`, which hands the tool an engine. A caller that still holds a path — a
test, an operator script — may pass ``authority_db_file=`` and the decorator opens the engine
for it, in that one place; the host passes ``engine=``.

**What a host may ask that a tool may not.** :attr:`Engine.sqlite_path` is the file, for the
HOST that opened the engine and knows it is SQLite (FND's grantor channel reads its books
beside it). Nothing under ``micyte/`` reads it; the ratchet holds that.
``fnd_app/tests/architecture/test_tools_are_handed_the_engine.py`` counts those callers and
lets the count only fall, to zero, when the keyword goes.
"""

from __future__ import annotations

import functools
import inspect
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from micyte.ports.datum_store import EngineStorePort

__all__ = ["Engine", "EngineNotConfigured", "as_engine", "engine_handed", "panel_kwargs",
           "takes_engine"]


class EngineNotConfigured(RuntimeError):
    """The engine has no store behind it (an instance with no authority database)."""


class Engine:
    """One authority store, as a tool sees it. Cheap to open: nothing is read until asked."""

    __slots__ = ("_path", "_store")

    def __init__(self, path: str | Path | None = None) -> None:
        self._path = Path(str(path)) if path not in (None, "") else None
        self._store: Any = None

    @classmethod
    def open(cls, authority_db_file: Engine | str | Path | None) -> Engine:
        """The engine over the SQLite store at ``authority_db_file``; ``None`` opens an engine
        with no store, which a tool reports as not configured. An engine is itself."""
        if isinstance(authority_db_file, Engine):
            return authority_db_file
        return cls(authority_db_file)

    @property
    def configured(self) -> bool:
        return self._path is not None

    @property
    def store(self) -> EngineStorePort:
        """The datum store, as :class:`~micyte.ports.datum_store.EngineStorePort` declares it —
        everything a tool may ask of it, so a core that answers that port can stand beneath
        every tool. One adapter per store per process,
        shared with every engine over the same file (``open_mos_store(cache=True)``, the
        sharing several tools already asked for), so its memos serve them all."""
        if self._path is None:
            raise EngineNotConfigured("authority database not configured")
        if self._store is None:
            from micyte.adapters.sql import open_mos_store

            self._store = open_mos_store(self._path, cache=True)
        return self._store

    @property
    def key(self) -> str:
        """A cheap, stable name for this store, as it was opened (``""`` with none): what a
        memo that checks its own version keys on. No read; :meth:`identity` adds the
        version."""
        return str(self._path) if self._path is not None else ""

    @property
    def directory(self) -> Path | None:
        """The directory the store keeps its side files in; ``None`` with no store."""
        return self._path.parent if self._path is not None else None

    @property
    def sqlite_path(self) -> Path | None:
        """The store's file — for the HOST that opened this engine (see the module's
        docstring). A tool may not read it."""
        return self._path

    def identity(self) -> tuple[str, tuple[int, int] | None]:
        """``(location, version)``: what a memo of a read keys on. The location is the
        store's resolved path; the version is the store's ``memo_stamp`` (the main file's
        mtime and the door version every write door raises in its own commit), ``None``
        when it cannot be read — nothing is then served or remembered. Taken BEFORE the
        read it keys, so a commit in between can only make the memo read again. With no
        store it is ``("", None)``: nothing to key, nothing remembered."""
        if self._path is None:
            return ("", None)
        from micyte.adapters.sql import memo_stamp

        try:
            resolved = str(self._path.resolve())
        except OSError:
            resolved = str(self._path)
        return (resolved, memo_stamp(self._path))

    def call(self, call: Any, *, sender: Any, grants: Any, msn_id: str = "",
             now: int | None = None) -> Any:
        """Answer one MPI call (``docs/standards/mpi/frame.md``): who, which verb, where and
        what. ``sender`` is who the HOST's transport proved the sender to be, and ``grants``
        is the host's answer to what an actor may do; the engine believes neither from the
        call itself, and has no default for either. :mod:`micyte.engine.calls` is the door."""
        from .calls import perform

        return perform(self, call, sender=sender, grants=grants, msn_id=msn_id, now=now)

    def call_frame(self, bits: str, *, sender: Any, grants: Any, msn_id: str = "",
                   now: int | None = None) -> Any:
        """:meth:`call`, for a call spelt as a frame's bits."""
        from .calls import perform_frame

        return perform_frame(self, bits, sender=sender, grants=grants, msn_id=msn_id, now=now)

    def act(self, name: str, body: Any, *, sender: Any, grants: Any, msn_id: str = "",
            glyph_owner: str = "") -> Any:
        """Decide and perform one named action (``rename_node``, ``create_document``: the
        table is :mod:`micyte.engine.actions`) for ``sender``, through the same door and by
        the same steps as :meth:`call`. ``glyph_owner`` is the host's word for whose glyph
        library a verb may bring a drawing from."""
        from .calls import act

        return act(self, name, body, sender=sender, grants=grants, msn_id=msn_id,
                   glyph_owner=glyph_owner)

    def __repr__(self) -> str:
        return f"Engine({str(self._path)!r})" if self._path is not None else "Engine(None)"

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Engine) and other._path == self._path

    def __hash__(self) -> int:
        return hash(("Engine", self._path))


def as_engine(source: Engine | str | Path | None) -> Engine:
    """``source`` as an engine: an engine is itself; a path (or ``None``) is opened. The
    migration's one conversion for HELPERS a not-yet-migrated caller hands a path."""
    return Engine.open(source)


_PATH_KEYWORD = "authority_db_file"


def engine_handed(build: Callable[..., Any]) -> Callable[..., Any]:
    """Wrap a tool's ``build_panel_payload(self, *, engine, ...)`` so it is always handed an
    engine. A legacy caller's ``authority_db_file=`` is opened here (see the module's
    docstring), and so is a path handed as ``engine=``; passing both is refused, since the
    two could disagree."""

    @functools.wraps(build)
    def handed(self: Any, *args: Any, **kwargs: Any) -> Any:
        if _PATH_KEYWORD in kwargs:
            path = kwargs.pop(_PATH_KEYWORD)
            if kwargs.get("engine") is not None:
                raise TypeError("pass engine= or authority_db_file=, not both")
            kwargs["engine"] = as_engine(path)
        else:
            kwargs["engine"] = as_engine(kwargs.get("engine"))
        return build(self, *args, **kwargs)

    handed.engine_handed = True  # type: ignore[attr-defined]
    return handed


def takes_engine(tool: Any) -> bool:
    """Whether ``tool``'s ``build_panel_payload`` is handed an engine."""
    build = getattr(type(tool), "build_panel_payload", None)
    if getattr(build, "engine_handed", False):
        return True
    try:
        return "engine" in inspect.signature(build).parameters
    except (TypeError, ValueError):
        return False


def panel_kwargs(tool: Any, engine: Engine) -> dict[str, Any]:
    """The store keyword for ``tool``: ``engine=`` for a tool that takes one, otherwise the
    path a tool not yet migrated still takes. The host's call sites go through this, so
    they are right for both kinds while the migration runs."""
    if takes_engine(tool):
        return {"engine": engine}
    return {_PATH_KEYWORD: engine.sqlite_path}
