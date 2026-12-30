"""An entry: an app kept on a tree, and read back from one (2026-12-12).

An entry is a NODE of a sandbox's tree and what hangs on it, in the words a tree already
has, so a shelf of apps is a branch of a tree like any other:

    its id        the node's label: the app's own id, a word of the tree's vocabulary,
                  so one app is one node however often it is published
    its app       the file the node denotes: the app's archive
                  (:mod:`micyte.ui.app_archive`), kept as a binary artifact
    its title     that file's title, as a person wrote it (a kept file's slot is titled
                  in prose; a node's label is a token, by the tree's own rule)
    its glyph     the drawing the node wears (a glyph of the tree's own glyph branch)

Nothing here is a new kind of document. The archive is a file kept the way a photograph is
(``micyte.engine.documents.write.file_artifact``, of the kind ``record``), and what the app
declares is read from inside it, where it is typed once.

:func:`publish` puts an entry on a tree and :func:`read` takes one off. Both are handed the
store and name one sandbox, as every verb of a tree is.

An entry crosses from one instance to another as any document does, through the call door
(``micyte.engine.calls``). :func:`offer` gives an entry's file an address in its
instance's own tree, a source and the one version a file has. :func:`fetch` reads the file
at such an address through whatever sends a call for the taker, and answers the bytes only
when they are the version it was told. :func:`take` is the two halves on the taker's side:
fetch, then :func:`publish` into its own tree. A newer version of an app lands on
the node the app already has: the node then denotes the newer file, and the older one stays
in the store under its own slot, where an address that fixed it still finds it.

**The shelf.** The apps an instance uses sit under one group of a sandbox's tree, the
child of its objects branch labelled ``apps``, made when the first app is put there. An app
is INITIALISED while its node denotes its archive, which is how :func:`publish` and
:func:`take` leave it. :func:`remove` has the node let go of the file: the node stays where
it is, with its id and what it wears, so nothing on the tree is renumbered, and the file
stays in the store at its slot. :func:`initialise` points an
app's node at a file the sandbox keeps, :func:`shelf` lists the apps, and
:func:`uninitialised` finds the kept archives that are on no node. :func:`discard` is the
one verb here that deletes a file: an archive nothing uses, on no node and offered to
nobody. Its bytes stop counting for whoever keeps the store, and its slot stays on the
tree so that address is never given to another file.

**An open channel.** A sandbox that offers its apps to anybody seats one party to stand
for the public, and a binding answers every request as that seat
(``micyte.adapters.mpi_open``). :func:`open_grants` is what that seat may do: read the
files its sandbox has offered, and nothing else. :func:`catalogue` is the list such a
channel shows: each offered app with the address and the hash a taker needs. Neither
writes.

**Nothing of an app is run here.** The archive is read by
:func:`micyte.ui.app_archive.read_archive`, which measures and parses it; an archive that
reader refuses is not published, and nothing is written for it.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any

from micyte.core import msl
from micyte.core.datum_ops import local_domain as _ld
from micyte.core.datum_ops.artifact import artifact_digest, decode_artifact
from micyte.core.datum_ops.datum_resolve import as_text
from micyte.core.instance_baseline import LCL_DOCUMENT
from micyte.core.mpi import DONE, Answer, Call, MpiFormatError, Target, files, format_path
from micyte.domains import system_tree
from micyte.domains.system_tree import resolve as _resolving
from micyte.domains.system_tree import seats as _seats
from micyte.domains.system_tree.tree import ROOT, SystemTreeError
from micyte.engine.documents import write as _documents
from micyte.engine.local_domain import keeping as _keeping
from micyte.engine.local_domain import write as _tree
from micyte.engine.write_kernel import load_live, owner_msn
from micyte.engine.write_kernel import refusal as _err
from micyte.ports.datum_write_policy.contracts import DatumWriteGrant

TENANT = _documents.TENANT
#: The artifact kind an app's archive is filed under: a record somebody keeps.
KIND = "record"
#: How many pieces :func:`fetch` asks for in one call.
RUN = 128
#: The label of the group a sandbox's apps sit under: a child of its tree's objects branch.
SHELF = "apps"

#: What sends one call for a taker and returns its answer. The transport, and who the
#: giver takes the sender to be, are the host's.
Read = Callable[[Call], Answer]


@dataclass(frozen=True)
class Entry:
    """An entry as it was read: where it is, what it is called and wears, and its app."""

    node: str
    #: The app's id (the node's label) and its title (the kept file's).
    app_id: str
    title: str
    #: The glyph slot the node wears and that slot's title; two empty texts when it wears none.
    glyph_slot: str
    glyph: str
    #: The artifact slot the node denotes, the document kept there and the name it is
    #: filed under (what its source is called in the instance's own tree).
    slot: str
    document_id: str
    filed: str
    #: What :func:`micyte.ui.app_archive.read_archive` read from the bytes.
    archive: Any = field(repr=False)
    blob: bytes = field(repr=False, default=b"")


def _archive(blob: bytes) -> tuple[Any, str]:
    from micyte.ui.app_archive import ArchiveRefused, read_archive

    try:
        return read_archive(blob), ""
    except ArchiveRefused as exc:
        return None, str(exc)


def _log(store: Any, sandbox_id: str, msn_id: str) -> tuple[Any, str, dict[str, Any] | None]:
    """``(log, owner msn, refusal)`` for one sandbox's tree."""
    live, err = load_live(store, ("anchor", LCL_DOCUMENT), sandbox=sandbox_id, msn_id=msn_id)
    if err:
        return None, "", err
    return _ld.read_log(live[LCL_DOCUMENT]), owner_msn(live, as_text(msn_id)), None


def _kept_as(found: dict[str, Any]) -> str:
    """The digest the index recorded for a kept file (its ``sha256:`` version hash)."""
    return as_text(found.get("version_hash")).removeprefix("sha256:")


def _kept(store: Any, msn: str, sandbox_id: str, slot: str) -> tuple[bytes, dict[str, Any], str]:
    """``(bytes, index entry, problem)`` for the file this sandbox keeps at ``slot``.

    The bytes are decoded from the file's rows and answered only when they are what the
    file was kept as. The decoder skips a row it takes for a header, so rows of another
    shape decode to nothing and raise nothing: the digest the index recorded is what says
    these are the bytes, and a file with no recorded digest, or another one, is a problem."""
    found = store.artifacts_filed_in(tenant_id=TENANT, msn_id=msn, sandbox=sandbox_id,
                                     slot=slot).get(slot)
    if not found:
        return b"", {}, f"the store holds no file at {slot}"
    document = store.read_artifact_document(tenant_id=TENANT,
                                            document_id=as_text(found.get("document_id")))
    if document is None:
        return b"", found, f"the file at {slot} could not be read"
    try:
        # A stored row is its cells and then its labels; the decoder reads the cells.
        blob = decode_artifact(row.raw[0] for row in document.rows)
    except (ValueError, IndexError, TypeError) as exc:
        return b"", found, f"the file at {slot} does not decode: {exc}"
    if artifact_digest(blob) != _kept_as(found):
        return b"", found, f"the file at {slot} is not the bytes it was kept as"
    return blob, found, ""


def _shelf(log: Any) -> str:
    """The node a tree's apps sit under, or ``""`` while it has none."""
    return log.child_labelled(log.object_root, SHELF) if log.object_root else ""


def _shelf_made(store: Any, *, sandbox_id: str, msn_id: str,
                label: str = SHELF) -> tuple[str, dict[str, Any] | None]:
    """``(the shelf's node, refusal)``: the group is made when the tree has none. ``label``
    names another group of the objects branch, made the same way."""
    log, _msn, err = _log(store, sandbox_id, msn_id)
    if err:
        return "", err
    if not log.object_root:
        return "", _err("this tree has no objects branch, so it has nowhere to keep apps")
    group = log.child_labelled(log.object_root, label)
    if group:
        return group, None
    made = _tree.define_type(store, sandbox_id=sandbox_id, parent_node=log.object_root,
                             label=label, msn_id=msn_id)
    return (as_text(made.get("node")), None) if made.get("ok") else ("", made)


def _app_node(store: Any, *, sandbox_id: str, msn_id: str, group: str,
              app_id: str) -> tuple[str, dict[str, Any] | None]:
    """``(the node labelled with the app's id beneath ``group``, refusal)``; made when the
    app has none there, so one app is one node however often it is put."""
    made = _tree.define_type(store, sandbox_id=sandbox_id, parent_node=group, label=app_id,
                             msn_id=msn_id)
    if not made.get("ok"):
        return "", made
    target = as_text(made.get("node"))
    if as_text(made.get("label")) != app_id:
        # The archive admits only an id a tree keeps as written. Should the two rules
        # ever part, say so here: filing under the other label would put two apps on
        # one node.
        return target, {**_err(f"this tree would label {app_id!r} as {made.get('label')!r}"),
                        "stopped_at": "node", "node": target}
    return target, None


def place(store: Any, *, sandbox_id: str, app_id: str, msn_id: str = "",
          group: str = SHELF) -> tuple[str, dict[str, Any] | None]:
    """``(the node labelled with the app's id beneath a group of the objects branch,
    refusal)``. The group and the node are made when the tree has none, and said again it
    writes nothing. On the shelf (the default) it is the node a kept app's file hangs on.
    ``micyte.engine.apps`` asks for the app's node in another group, where its record
    types hang: a node that denotes a file is a leaf and takes no children."""
    group, refused = _shelf_made(store, sandbox_id=sandbox_id, msn_id=as_text(msn_id),
                                 label=group)
    if refused:
        return "", refused
    return _app_node(store, sandbox_id=sandbox_id, msn_id=as_text(msn_id), group=group,
                     app_id=app_id)


def _point(store: Any, *, sandbox_id: str, msn_id: str, target: str, denotes: str,
           slot: str) -> dict[str, Any] | None:
    """Point ``target`` at the kept file at ``slot``; ``None`` when it is done.

    A node denotes one thing. The file it denotes now is let go of first and stays in the
    store under its own slot; between the two writes a reader finds a node that denotes no
    file, and a refusal says which of the two it stopped at."""
    if denotes:
        freed = _documents.detach_document(store, sandbox_id=sandbox_id, node=target,
                                           msn_id=msn_id)
        if not freed.get("ok"):
            return {**freed, "stopped_at": "detach", "node": target, "slot": slot}
    hung = _documents.attach_document(store, sandbox_id=sandbox_id, node=target, slot=slot,
                                      msn_id=msn_id)
    if not hung.get("ok"):
        return {**hung, "stopped_at": "attach", "node": target, "slot": slot}
    return None


def _hangs_elsewhere(log: Any, slot: str, target: str) -> dict[str, Any] | None:
    """The refusal for a kept file some other node denotes: a file hangs on one node, and
    saying so before the node lets go of what it has leaves the node as it was."""
    holder = log.node_of_artifact(slot) if slot else ""
    if holder and holder != target:
        return {**_err(f"the file at {slot} hangs on {holder}; a file hangs on one node"),
                "node": target, "slot": slot}
    return None


def publish(store: Any, *, sandbox_id: str, title: str, blob: bytes, under: str = "",
            node: str = "", shelf: bool = False, glyph: str = "", msn_id: str = "",
            glyph_owner: str = "") -> dict[str, Any]:
    """Put an app's archive on a tree as an entry.

    ``under`` names the group the entry sits beneath: its node is labelled with the app's
    id, read from the archive, so an app already there is the same entry and is given the
    newer file. ``shelf`` says the group is the sandbox's shelf, which is made when the
    tree has none. ``node`` names an entry directly instead. ``title`` is what the app is
    called, kept as the file's title. ``glyph`` is the title of a drawing the node is to
    wear (one the tree holds, or one of the glyph library, as ``set_node_icon`` reads it);
    without one the node keeps what it wears.

    The archive is read before anything is written, so bytes that are not an app write
    nothing. Each step after that is a verb of the tree with its own refusal and its own
    write (a newer version is three: the file kept, the node let go of the older one, the
    node pointed at the newer), so between them a reader finds a node that denotes no
    file. A refusal after the first write says where it stopped (``stopped_at``) and names
    the node. The same call made again finishes it and files nothing twice: bytes this
    sandbox already keeps are found by their digest and pointed at, never kept again.
    """
    archive, refused = _archive(blob)
    if refused:
        return _err(f"not an app's archive: {refused}")
    app_id = archive.version.app_id
    target, group = as_text(node), as_text(under)
    if (bool(target), bool(group), bool(shelf)).count(True) != 1:
        return _err("an entry is published on the shelf, under a group or on its own node, "
                    "one of the three")
    if shelf:
        group, err = _shelf_made(store, sandbox_id=sandbox_id, msn_id=msn_id)
        if err:
            return err
    if not target:
        target, err = _app_node(store, sandbox_id=sandbox_id, msn_id=msn_id, group=group,
                                app_id=app_id)
        if err:
            return err
    log, msn, err = _log(store, sandbox_id, msn_id)
    if err:
        return err
    entry = log.entries.get(target)
    if entry is None:
        return _err(f"{target} is not a node of this tree")
    if entry.slot:
        return _err(f"{target} denotes a document; an entry denotes a kept file and nothing else")
    digest = artifact_digest(bytes(blob))
    filed = store.artifacts_filed_in(tenant_id=TENANT, msn_id=msn, sandbox=sandbox_id)
    same = [s for s, found in filed.items() if _kept_as(found) == digest]
    # Bytes kept more than once: the file the node denotes, else one no node denotes.
    slot = entry.artifact if entry.artifact in same else next(
        (s for s in same if not log.node_of_artifact(s)), same[0] if same else "")
    unchanged = bool(slot) and slot == entry.artifact
    if not unchanged:
        elsewhere = _hangs_elsewhere(log, slot, target)
        if elsewhere:
            return {**elsewhere, "stopped_at": "attach"}
        pointed = False
        if not slot:
            # A node that denotes nothing is pointed at the file as the file is kept.
            kept = _documents.file_artifact(
                store, sandbox_id=sandbox_id, name=title, blob=bytes(blob), kind=KIND,
                node="" if entry.artifact else target, msn_id=msn_id)
            if not kept.get("ok"):
                return {**kept, "stopped_at": "file", "node": target}
            slot, pointed = as_text(kept["slot"]), not entry.artifact
        if not pointed:
            stopped = _point(store, sandbox_id=sandbox_id, msn_id=msn_id, target=target,
                             denotes=entry.artifact, slot=slot)
            if stopped:
                return stopped
    if as_text(glyph):
        worn = _documents.set_node_icon(store, sandbox_id=sandbox_id, node=target, icon="",
                                        library=as_text(glyph), msn_id=msn_id,
                                        glyph_owner=glyph_owner)
        if not worn.get("ok"):
            return {**worn, "stopped_at": "glyph", "node": target, "slot": slot}
    return {"ok": True, "node": target, "slot": slot, "sha256": digest, "unchanged": unchanged,
            "app_id": app_id, "version": archive.version.version}


def read(store: Any, *, sandbox_id: str, node: str, msn_id: str = "") -> Entry | dict[str, Any]:
    """The entry at ``node``, or a refusal that says what the node lacks to be one.

    The bytes are decoded from the kept file's rows and checked twice: against the digest
    the file was kept under, and by the archive's own reader. A node that denotes a file
    which is not an app's archive is not an entry.
    """
    log, msn, err = _log(store, sandbox_id, msn_id)
    if err:
        return err
    return _entry(store, log, msn, sandbox_id, as_text(node))


def _entry(store: Any, log: Any, msn: str, sandbox_id: str,
           target: str) -> Entry | dict[str, Any]:
    """:func:`read`, over a tree already in hand."""
    entry = log.entries.get(target)
    if entry is None:
        return _err(f"{target or '(no node)'} is not a node of this tree")
    if not entry.artifact:
        return _err(f"{target} denotes no kept file, so it is not an entry")
    blob, found, problem = _kept(store, msn, sandbox_id, entry.artifact)
    if not found:
        return _err(f"{target} denotes the file at {entry.artifact}, and the store holds none there")
    if problem:
        return _err(problem)
    archive, refused = _archive(blob)
    if refused:
        return _err(f"{target} denotes a file that is not an app's archive: {refused}")
    worn = log.entries.get(entry.icon) if entry.icon else None
    kept = log.entries.get(entry.artifact)
    return Entry(node=target, app_id=entry.label, title=kept.label if kept else "",
                 glyph_slot=entry.icon if worn else "", glyph=worn.label if worn else "",
                 slot=entry.artifact, document_id=as_text(found.get("document_id")),
                 filed=as_text(found.get("name")), archive=archive, blob=blob)


def offer(store: Any, *, sandbox_id: str, node: str, msn_id: str = "") -> dict[str, Any]:
    """Give the entry at ``node`` an address others read it at: its file a source of its
    sandbox in the instance's own tree, and the one version a file has, carrying the
    file's hash (``docs/standards/mpi/system-tree.md`` §5: a version is fixed when its
    keeper offers it). One write. Offering an entry that is offered mints nothing and
    answers the same address.

    Who may read at that address is not said here: the door asks the gate, as for any
    source."""
    entry = read(store, sandbox_id=sandbox_id, node=node, msn_id=msn_id)
    if isinstance(entry, dict):
        return entry
    _, msn, err = _log(store, sandbox_id, msn_id)
    if err:
        return err
    digest = "sha256:" + entry.archive.digest
    try:
        _keeping.commit(store, [_keeping.Fixed(msn, as_text(sandbox_id), entry.filed, digest)])
        tree = system_tree.load(store, msl.load_base(), msn_id=msn).tree
    except system_tree.NoSystemTree:
        return _err("this instance keeps no tree of its own, so nothing it holds has an "
                    "address to be read at")
    except SystemTreeError as exc:
        return _err(str(exc))
    box = _resolving.named(tree, ROOT, as_text(sandbox_id))
    source = _resolving.named(tree, box.path, entry.filed) if box is not None else None
    version = next((each for each in (tree.children(source.path) if source else ())
                    if each.hash == digest and each.retired is None), None)
    if version is None:
        return _err(f"{entry.node}'s file was given no address")
    return {"ok": True, "node": entry.node, "at": format_path(version.path), "hash": digest,
            "app_id": entry.app_id, "title": entry.title,
            "version": entry.archive.version.version}


def _answered(read: Read, at: Iterable[int], select: str, index: int, count: int = 1) -> Any:
    answer = read(Call("read", Target(tuple(at), select, files.piece_address(index) if index
                                      else files.SIZE, count)))
    if getattr(answer, "status", None) != DONE or len(answer.datums) != count:
        return None
    return answer.datums


def fetch(read: Read, *, at: Iterable[int], hash: str,
          limit: int | None = None) -> bytes | dict[str, Any]:
    """The file at the version ``at``, read through ``read``, or a refusal.

    What the giver says is checked, never believed: the size before a piece is asked for
    (a file over ``limit`` is not fetched; the limit is an app's by default), every piece
    against its width, the count of octets against the size, and their sha256 against
    ``hash``, which the taker was told by whoever told it the address. Bytes that fail any
    of these are not answered."""
    if limit is None:
        from micyte.ui import app_archive

        limit = app_archive.MAX_PACKED
    where = tuple(at)
    wanted = as_text(hash).removeprefix("sha256:")
    try:
        said = _answered(read, where, "one", 0)
        if said is None:
            return _err(f"{format_path(where)} was not answered: no file can be read there")
        size = files.size_of(said[0])
        if size > limit:
            return _err(f"the file at {format_path(where)} says it is {size} octets; "
                        f"{limit} at most is fetched")
        pieces: list[Any] = []
        if size:
            first = _answered(read, where, "one", 1)
            if first is None:
                return _err(f"{format_path(where)} did not answer its first piece")
            pieces.append(first[0])
            width = len(files.octets_of(first[0]))
            total = -(-size // width)
            index = 2
            while index <= total:
                count = min(RUN, total - index + 1)
                got = _answered(read, where, "run" if count > 1 else "one", index, count)
                if got is None:
                    return _err(f"{format_path(where)} did not answer its pieces from {index}")
                pieces.extend(got)
                index += count
        blob = files.bytes_of(size, pieces)
    except MpiFormatError as exc:
        return _err(f"what {format_path(where)} answered is not a kept file: {exc}")
    if hashlib.sha256(blob).hexdigest() != wanted:
        return _err(f"what {format_path(where)} answered is not the version asked for")
    return blob


def _kept_under(store: Any, *, sandbox_id: str, msn_id: str, hash: str) -> bytes | None:
    """The bytes this sandbox keeps under ``hash``, read and checked, or ``None``."""
    _, msn, err = _log(store, sandbox_id, msn_id)
    if err:
        return None
    wanted = as_text(hash).removeprefix("sha256:")
    filed = store.artifacts_filed_in(tenant_id=TENANT, msn_id=msn, sandbox=sandbox_id)
    for slot, found in filed.items():
        if wanted and _kept_as(found) == wanted:
            blob, _found, problem = _kept(store, msn, sandbox_id, slot)
            if not problem:
                return blob
    return None


def take(store: Any, *, read: Read, at: Iterable[int], hash: str,
         sandbox_id: str, title: str, under: str = "", node: str = "", shelf: bool = False,
         glyph: str = "", msn_id: str = "", glyph_owner: str = "") -> dict[str, Any]:
    """Fetch the entry another instance offers at ``at`` and keep it on this instance's
    tree, as :func:`publish` keeps any. Bytes that are not the version asked for, or not an
    app, write nothing. Taking what is already kept writes nothing either.

    Bytes this sandbox already keeps under ``hash`` are not asked for again: they are read
    from the store, checked as any kept file is, and put on the tree (``fetched`` says
    which happened). An app that was removed is taken again without a call to the giver."""
    blob = _kept_under(store, sandbox_id=sandbox_id, msn_id=msn_id, hash=hash)
    fetched = blob is None
    if blob is None:
        blob = fetch(read, at=at, hash=hash)
        if isinstance(blob, dict):
            return blob
    kept = publish(store, sandbox_id=sandbox_id, title=title, blob=blob, under=under,
                   node=node, shelf=shelf, glyph=glyph, msn_id=msn_id,
                   glyph_owner=glyph_owner)
    if not kept.get("ok"):
        return kept
    return {**kept, "taken_at": format_path(tuple(at)), "fetched": fetched}


def shelf(store: Any, *, sandbox_id: str, msn_id: str = "") -> dict[str, Any]:
    """The apps on a sandbox's shelf, in the tree's order.

    Each says its node, its id and the glyph it wears. One that is initialised also says
    its title, its version, the slot of its file and the file's hash. One whose node
    denotes nothing was removed, or never had a file. One whose node denotes what does not
    read as an app says why (``problem``) and is not initialised. A tree with no shelf
    answers no apps and an empty ``group``."""
    log, msn, err = _log(store, sandbox_id, msn_id)
    if err:
        return err
    group = _shelf(log)
    apps: list[dict[str, Any]] = []
    for node, each in (log.children_of(group).items() if group else ()):
        worn = log.entries.get(each.icon) if each.icon else None
        row: dict[str, Any] = {"node": node, "app_id": each.label,
                               "glyph": worn.label if worn else "", "initialised": False}
        if each.artifact or each.slot:
            entry = _entry(store, log, msn, sandbox_id, node)
            if isinstance(entry, dict):
                row["problem"] = as_text(entry.get("error"))
            else:
                row.update(initialised=True, title=entry.title, slot=entry.slot,
                           version=entry.archive.version.version,
                           sha256=entry.archive.digest)
        apps.append(row)
    return {"ok": True, "group": group, "apps": apps}


def remove(store: Any, *, sandbox_id: str, app_id: str, msn_id: str = "") -> dict[str, Any]:
    """Take an app off a sandbox's shelf: its node lets go of its file.

    The node stays where it is, with its id and what it wears, so nothing on the tree is
    renumbered. The file stays in the store at its slot, which the answer names, and
    :func:`initialise` puts it back. The file is not read, so an app whose file no longer
    reads as one is removed like any other."""
    log, _msn, err = _log(store, sandbox_id, msn_id)
    if err:
        return err
    group, wanted = _shelf(log), as_text(app_id).strip()
    node = log.child_labelled(group, wanted) if group and wanted else ""
    if not node:
        return _err(f"no app {wanted!r} is on this sandbox's shelf")
    entry = log.entries[node]
    if not entry.artifact:
        return _err(f"{entry.label} is not initialised: {node} denotes no kept file")
    freed = _documents.detach_document(store, sandbox_id=sandbox_id, node=node, msn_id=msn_id)
    if not freed.get("ok"):
        return freed
    return {"ok": True, "node": node, "app_id": entry.label, "slot": entry.artifact}


def _offered_at(store: Any, msn: str, sandbox_id: str, slot: str) -> tuple[str, str]:
    """``(the address others read the file at ``slot`` by, a problem)``. No address and no
    problem for a file that is not offered, and for an instance that keeps no tree of its
    own, which can offer nothing."""
    try:
        held = system_tree.load(store, msl.load_base(), msn_id=msn)
    except system_tree.NoSystemTree:
        return "", ""
    except SystemTreeError as exc:
        return "", str(exc)
    for _source, version, _digest, kept in _offered(store, held, as_text(sandbox_id)):
        if kept == slot:
            return format_path(version), ""
    return "", ""


def discard(store: Any, *, sandbox_id: str, slot: str, msn_id: str = "") -> dict[str, Any]:
    """Delete, for good, the app file this sandbox keeps at ``slot``.

    Only a file nothing uses. It is refused for a slot that is not one of this tree's
    records, for a file some node denotes (:func:`remove` the app first), for one that does
    not read as an app's archive (a record somebody kept by hand is not this shelf's to
    delete), and for one the sandbox offers to others: an address that fixed a version
    finds that version for as long as it is offered.

    The file's document is deleted and nothing else is written. Its slot stays on the
    tree, where the store then holds no file: a slot's address is kept for good, so the
    next file kept here is given the next one and never this one. The answer says how many
    bytes were let go."""
    log, msn, err = _log(store, sandbox_id, msn_id)
    if err:
        return err
    chosen = as_text(slot).strip()
    record = next((node for node, kind in log.artifact_kinds().items()
                   if kind.label == KIND), "")
    if not chosen or not record or _ld.parent_of(chosen) != record:
        return _err(f"{chosen or 'that'} is not a record this sandbox keeps")
    holder = next((node for node, each in log.entries.items() if each.artifact == chosen), "")
    if holder:
        return _err(f"{log.entries[holder].label} at {holder} denotes the file at {chosen}; "
                    "take it off the shelf first")
    blob, found, problem = _kept(store, msn, sandbox_id, chosen)
    if problem:
        return _err(problem)
    archive, refused = _archive(blob)
    if refused:
        return _err(f"the file at {chosen} is not an app's archive, so it is not this "
                    f"shelf's to delete: {refused}")
    at, problem = _offered_at(store, msn, sandbox_id, chosen)
    if problem:
        return _err(problem)
    if at:
        return _err(f"the file at {chosen} is offered to others at {at}; it is kept for as "
                    "long as it is offered")
    try:
        store.delete_single_document_efficient(
            tenant_id=TENANT, document_id=as_text(found.get("document_id")))
    except ValueError as exc:
        return _err(f"the file at {chosen} could not be deleted: {exc}")
    return {"ok": True, "slot": chosen, "app_id": archive.version.app_id,
            "version": archive.version.version, "sha256": archive.digest, "bytes": len(blob)}


def initialise(store: Any, *, sandbox_id: str, slot: str, glyph: str = "", msn_id: str = "",
               glyph_owner: str = "") -> dict[str, Any]:
    """Put the app this sandbox keeps at ``slot`` on its shelf.

    The file is read first and checked as :func:`read` checks one, so a file that is not
    an app's archive writes nothing. The app's node is the one labelled with its id, made
    if the shelf has none. A node that denotes another of the app's files, an older or a
    newer version, is pointed at this one, and the other stays kept. A file some other
    node denotes is refused before anything is let go of. ``glyph`` is as for
    :func:`publish`; without one the node keeps what it wears, which for an app that was
    removed is what it wore."""
    _, msn, err = _log(store, sandbox_id, msn_id)
    if err:
        return err
    chosen = as_text(slot).strip()
    blob, _found, problem = _kept(store, msn, sandbox_id, chosen)
    if problem:
        return _err(problem)
    archive, refused = _archive(blob)
    if refused:
        return _err(f"the file at {chosen} is not an app's archive: {refused}")
    app_id = archive.version.app_id
    group, err = _shelf_made(store, sandbox_id=sandbox_id, msn_id=msn_id)
    if err:
        return err
    target, err = _app_node(store, sandbox_id=sandbox_id, msn_id=msn_id, group=group,
                            app_id=app_id)
    if err:
        return err
    log, msn, err = _log(store, sandbox_id, msn_id)
    if err:
        return err
    entry = log.entries.get(target)
    if entry is None:
        return _err(f"{target} is not a node of this tree")
    if entry.slot:
        return _err(f"{target} denotes a document; an entry denotes a kept file and nothing else")
    unchanged = entry.artifact == chosen
    if not unchanged:
        elsewhere = _hangs_elsewhere(log, chosen, target)
        if elsewhere:
            return elsewhere
        stopped = _point(store, sandbox_id=sandbox_id, msn_id=msn_id, target=target,
                         denotes=entry.artifact, slot=chosen)
        if stopped:
            return stopped
    if as_text(glyph):
        worn = _documents.set_node_icon(store, sandbox_id=sandbox_id, node=target, icon="",
                                        library=as_text(glyph), msn_id=msn_id,
                                        glyph_owner=glyph_owner)
        if not worn.get("ok"):
            return {**worn, "stopped_at": "glyph", "node": target, "slot": chosen}
    return {"ok": True, "node": target, "slot": chosen, "sha256": archive.digest,
            "unchanged": unchanged, "app_id": app_id, "version": archive.version.version}


def uninitialised(store: Any, *, sandbox_id: str, msn_id: str = "") -> dict[str, Any]:
    """The apps this sandbox keeps that are on no node: what :func:`initialise` can put on
    the shelf, each with its slot, id, title, version and hash.

    Every kept record no node denotes is read whole, and those that are an app's archive
    are listed. The cost is the size of those records, so this is asked when somebody
    wants to put an app back, never for every page."""
    log, msn, err = _log(store, sandbox_id, msn_id)
    if err:
        return err
    record = next((node for node, kind in log.artifact_kinds().items()
                   if kind.label == KIND), "")
    held = {each.artifact for each in log.entries.values() if each.artifact}
    apps: list[dict[str, Any]] = []
    for slot, each in log.artifacts().items():
        if not record or _ld.parent_of(slot) != record or slot in held:
            continue
        blob, _found, problem = _kept(store, msn, sandbox_id, slot)
        if problem:
            continue
        archive, refused = _archive(blob)
        if refused:
            continue
        apps.append({"slot": slot, "app_id": archive.version.app_id, "title": each.label,
                     "version": archive.version.version, "sha256": archive.digest})
    return {"ok": True, "apps": apps}


def _offered(store: Any, held: Any, sandbox: str) -> list[tuple[tuple[int, ...], tuple[int, ...], str, str]]:
    """``(source, version, hash, slot)`` for every file ``sandbox`` keeps and has offered:
    its source is a live node of the instance's tree with a live version that carries the
    hash the file is kept under. That is what :func:`offer` fixes, and retiring either node
    withdraws it."""
    tree = held.tree
    # Found by name, so the sandbox is live: a retired one is not found.
    box = _resolving.named(tree, ROOT, as_text(sandbox))
    if box is None:
        return []
    filed = store.artifacts_filed_in(tenant_id=TENANT, msn_id=held.msn_id, sandbox=as_text(sandbox))
    kept = {as_text(found.get("name")): (slot, _kept_as(found)) for slot, found in filed.items()}
    out = []
    for source in tree.children(box.path):
        slot, digest = kept.get(source.name, ("", ""))
        if not digest or source.retired is not None:
            continue
        # The door reads a datum document of this name before it looks for a kept file. A
        # document that answers to a file's name is not that file, so it is not offered.
        if store.document_id_for(tenant_id=TENANT, sandbox=as_text(sandbox), name=source.name,
                                 msn_id=held.msn_id):
            continue
        version = next((each for each in tree.children(source.path)
                        if each.hash == "sha256:" + digest and each.retired is None), None)
        if version is not None:
            out.append((source.path, version.path, "sha256:" + digest, slot))
    return out


def open_grants(store: Any, held: Any, who: Iterable[int]) -> tuple[DatumWriteGrant, ...]:
    """What a seat a host stands the public as may do: read the files its sandbox has
    offered. Nothing for a node that is not a live seat, and nothing while its sandbox
    offers no file.

    This is handed to the call door in place of the seat's default grants
    (``micyte.domains.system_tree.seats``), so it is the whole of what such a seat may do
    whatever its rank: no write, no other document of the sandbox, no node, no other
    sandbox. It reads the tree in hand and the index of kept files, and no document."""
    tree, path = held.tree, tuple(who)
    if tree.seat(path) is None or not tree.live(path):
        return ()
    found = _resolving.resolve(tree, path)
    if found is None or not found.sandbox:
        return ()
    kinds = frozenset(_seats.source_kind(source)
                      for source, _version, _hash, _slot in _offered(store, held, found.sandbox))
    if not kinds:
        return ()
    return (DatumWriteGrant(actor_id=_seats.actor_id(path, msn_id=held.msn_id),
                            tool_ids=frozenset({_seats.TOOL}),
                            sandbox_ids=frozenset({found.sandbox}), document_kinds=kinds,
                            actions=frozenset({"read"})),)


def catalogue(store: Any, *, sandbox_id: str, msn_id: str = "") -> dict[str, Any]:
    """The apps a sandbox offers: those on its shelf that are initialised and whose file
    has an address others read it at. Each says its id, title, version and glyph, and the
    ``at`` and ``hash`` :func:`take` is handed. It writes nothing: an app that was never
    offered (:func:`offer`) is not listed."""
    listed = shelf(store, sandbox_id=sandbox_id, msn_id=msn_id)
    if not listed.get("ok"):
        return listed
    _, msn, err = _log(store, sandbox_id, msn_id)
    if err:
        return err
    try:
        held = system_tree.load(store, msl.load_base(), msn_id=msn)
    except system_tree.NoSystemTree:
        return _err("this instance keeps no tree of its own, so nothing it holds has an "
                    "address to be read at")
    except SystemTreeError as exc:
        return _err(str(exc))
    there = {slot: (version, digest)
             for _source, version, digest, slot in _offered(store, held, as_text(sandbox_id))}
    apps = []
    for row in listed["apps"]:
        version, digest = there.get(row.get("slot", ""), ((), ""))
        if row["initialised"] and digest == "sha256:" + row["sha256"]:
            apps.append({"app_id": row["app_id"], "title": row["title"],
                         "version": row["version"], "glyph": row["glyph"],
                         "at": format_path(version), "hash": digest})
    return {"ok": True, "apps": apps}


__all__ = ["KIND", "RUN", "SHELF", "Entry", "Read", "catalogue", "discard", "fetch",
           "initialise", "offer", "open_grants", "place", "publish", "read", "remove",
           "shelf", "take", "uninitialised"]
