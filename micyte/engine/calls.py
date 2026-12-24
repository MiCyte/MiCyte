"""The call door: one MPI call, decided and then performed.

``docs/standards/mpi/frame.md`` is what a call is. This is where an instance answers one,
the same way whichever spelling carried it and whoever sent it:

    perform(engine, call, sender=…, grants=…)          a call object (the JSON spelling)
    perform_frame(engine, bits, sender=…, grants=…)    a frame's bits
    act(engine, name, body, sender=…, grants=…)        a named action (below)

Every call goes through the same five steps, and a call that fails one changes nothing:

1. **the sender is seated.** ``sender`` is who the transport proved the sender to be: a
   node of this instance's own tree (``1`` is the instance itself). The door never takes
   it from the call. A sender with no live seat is refused.
2. **the actor is the sender, or below it.** A manager may relay the call of a party seated
   beneath it; nobody else is believed about who is calling.
3. **the node is there.** To the instance, a node that is not there is *unknown node*; to
   anyone else it is *refused*, so an answer does not say what exists.
4. **the gate grants it.** The request (who, the tool ``mpi``, the sandbox, the node, the
   verb) is put to ``micyte.ports.datum_write_policy.require_datum_write``, the gate every
   other writer asks, with the grants the HOST hands in. There is no default grant.
5. **the verb is performed** (``micyte.core.mpi.apply`` for a datum; the system tree for
   the node itself), and what changed is written in one transaction.

Reads go through the gate too: a seat reads what it is granted and nothing else.

**What no grant reaches.** Six things are the same for every caller, the instance
included, because each is what the rest stands on:

- a party does not retire itself, and the instance is not retired: retiring a node is the
  act of a party seated above it. The node of a document named below is not retired by a
  call either, by anybody, and nor is the system sandbox's own node (the tree is that
  sandbox's);
- a version is only read, and only while the document at its source still is that version;
- a sandbox's anchor is only read. It is what every document of the sandbox is read
  against, and an anchor's rows are not written the way a document's are;
- a sandbox's local domain is only read. Its anchor denotes exactly the nodes it holds, so
  the two change together or not at all, through the verbs of the tree; a row written into
  it by a call would be a node the anchor does not denote;
- the document that keeps the seats is only read. It changes when the instance seats a
  party, and through the verbs of a node itself; a row written into it by hand would be a
  party nobody seated. The instance's tree needs no rule of its own: it is the system
  sandbox's local domain, and the rule above already covers it;
- a file a sandbox keeps is only read. Its bytes are what it is known by, so a changed file
  is another file, kept by the verb that keeps one. A ``read`` answers it as the datums its
  rows are (``micyte.core.mpi.files``): its size, then its octets a piece a datum.

A sandbox's anchor and its local domain have a node only once something gives them an
address (``docs/standards/mpi/system-tree.md`` §4); until then a call that names one is
answered as any node that is not there.

A frame that writes no table of its own indexes the active set of the document it names, so
its body cannot be read before the document is found. ``perform_frame`` therefore reads the
frame's head, does steps 1 to 4 on that, and only then reads the body: nothing about a
document reaches a sender the gate has not granted.

Two callers may reach one store at once. Inside a process the door takes them one at a
time; across processes the store refuses the writer that read first, and that caller is
answered *later*: the same call may be sent again.

**The store has rules of its own** for every document it holds
(``micyte.core.mss.invariants``): a title's length, and the value group a datum of so many
tuples sits in when the document keeps that convention. The door does not restate them. A
call the store refuses on one of them is answered *malformed*: it says something no
document here can hold, and nothing was written.

**A named action.** A sandbox's tree, and the documents that hang on it, change through
verbs of their own: a node is defined, renamed, moved or deleted, a document is made on a
slot, and the anchor that denotes the tree is recompiled in the same write. A call never
writes those rows (above). ``act`` is how such a verb is asked for through this door: by
its name (``micyte.engine.actions`` is the table of them), with the body a page posts. It
is decided by the same steps as a call. The sender is seated; the actor is the sender,
because a named action carries no actor field and so is never relayed; the sandbox the
body names is there; and the gate grants it, asked about the tool that declares the action
and the kind of document it writes. Then the table performs it. A seat's default grants
are for the tool ``mpi``, so by default a named action is the instance's own to make. The
instance acts in its own store: a body that names another instance is refused.
"""

from __future__ import annotations

import dataclasses
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from micyte.core import msl
from micyte.core.document_naming import ANCHOR_DOCUMENT_NAMES, LOCAL_DOMAIN_DOCUMENT_NAMES
from micyte.core.mpi import (
    DONE,
    FULL_OR_OCCUPIED,
    LATER,
    MALFORMED,
    NO_SUCH_DATUM,
    REFUSED,
    UNKNOWN_BASE,
    UNKNOWN_NODE,
    Answer,
    Call,
    Head,
    MpiFormatError,
    Profile,
    Target,
    check_call,
    decode_call,
    parse_path,
    read_head,
)
from micyte.core.mpi.apply import active_set, apply, cursor
from micyte.core.mpi.call import Address, Datum, parse_address
from micyte.core.mpi.paths import sandbox_of
from micyte.core.mpi.rows import NotSayable, datum_of, raw_of
from micyte.domains import system_tree
from micyte.domains.system_tree import minting, seats
from micyte.domains.system_tree import resolve as resolving
from micyte.domains.system_tree.rows import SEATS_DOCUMENT
from micyte.ports.datum_write_policy.contracts import (
    DatumWriteDenied,
    DatumWriteGrant,
    DatumWriteRequest,
    require_datum_write,
)

from . import actions

#: The most datums a document may hold through this door. A run's count is the caller's
#: word; this is what bounds what one call can make.
DOCUMENT_MAX = 65_535

#: A named action whose verb could not run on what the store holds: a tree whose anchor
#: cannot be recompiled, say. Not a status of the wire (a named action is not part of the
#: wire grammar), and so not one of ``micyte.core.mpi``'s; nothing was written.
UNWRITABLE = -1


@dataclass(frozen=True)
class Sender:
    """Who a transport proved the sender to be: a node of this instance's own tree.
    ``(1,)`` is the instance itself."""

    node: tuple[int, ...]


#: The host's grants: for the system tree as it stands and an actor's node, what that actor
#: may do. ``micyte.domains.system_tree.seats.default_grants`` is the standard's default.
Grants = Callable[[system_tree.Held, tuple[int, ...]], Sequence[DatumWriteGrant]]

_DOOR = threading.Lock()


@dataclass
class _Opened:
    """A call that passed steps 1 to 4: what it names, and what performing it needs."""

    store: Any
    base: msl.Base
    held: system_tree.Held
    actor: tuple[int, ...]
    where: tuple[int, ...]
    found: resolving.Resolved
    document: Any = None
    datums: dict[Address, Datum] = dataclasses.field(default_factory=dict)
    opaque: frozenset[Address] = frozenset()
    _anchor: set[Address] | None = None

    def held_below(self, address: Address) -> bool:
        """Whether the sandbox's anchor holds ``address``: a document's references resolve
        in its own rows, then in its anchor's."""
        if self._anchor is None:
            anchor_id = self.store.anchor_document_id(
                tenant_id=system_tree.TENANT, sandbox=self.found.sandbox, msn_id=self.held.msn_id)
            anchor = self.store.read_authoritative_document(
                tenant_id=system_tree.TENANT, document_id=anchor_id) if anchor_id else None
            self._anchor = {parse_address(str(row.datum_address))
                            for row in getattr(anchor, "rows", ()) or ()}
        return address in self._anchor

    def table(self, head: Head) -> list[str]:
        """The active set a frame indexes when it writes none: that of the layer its datum
        is in, in the document as it stands."""
        if head.target.select == "cursor":
            at = cursor(self.datums)
            return [] if at is None else active_set(self.datums, at[0])
        return active_set(self.datums, parse_address(head.target.address)[0])


def _own_path(msn_id: str) -> tuple[int, ...] | None:
    """This instance's msn as a path, when it has one a path can spell. An instance that
    no registrar has placed has none, and is then cited only by the empty msn."""
    try:
        return parse_path(msn_id)
    except MpiFormatError:
        return None


def _kept_by_the_instance(found: resolving.Resolved) -> bool:
    """Whether the document at a source is one no call changes: a sandbox's anchor, its
    local domain, or the document that keeps the seats (see the module's docstring)."""
    return (found.document in ANCHOR_DOCUMENT_NAMES
            or found.document in LOCAL_DOMAIN_DOCUMENT_NAMES
            or (found.sandbox, found.document) == (system_tree.CORE_SANDBOX, SEATS_DOCUMENT))


def _open(engine: Any, verb: str, target: Target, actor: tuple[int, ...] | None,
          sender: Sender | None, grants: Grants, msn_id: str) -> _Opened | Answer:
    base = msl.load_base()
    store = engine.store
    try:
        held = system_tree.load(store, base, msn_id=msn_id)
    except system_tree.NoSystemTree:
        return Answer(UNKNOWN_NODE)
    except system_tree.AnotherBase:
        # The store was made from a base this package cannot check a cite against
        # (``msl.md`` §5, the third row): every call is answered the same way.
        return Answer(UNKNOWN_BASE)
    tree = held.tree

    # 1. the sender is seated
    if sender is None or tree.seat(sender.node) is None or not tree.live(sender.node):
        return Answer(REFUSED)
    # 2. the actor is the sender, or a party seated below it
    who = tuple(sender.node)
    if actor is not None and tuple(actor) != who:
        who = tuple(actor)
        if not seats.below(sender.node, who) or tree.seat(who) is None or not tree.live(who):
            return Answer(REFUSED)
    principal = who == seats.PRINCIPAL
    # 3. the node is there
    where = who if target.node is None else tuple(target.node)
    found = resolving.resolve(tree, where)
    if found is None or not tree.live(where):
        return Answer(UNKNOWN_NODE if principal else REFUSED)
    # 4. the gate grants it
    on_node = target.select == "self"
    request = DatumWriteRequest(
        actor_id=seats.actor_id(who, msn_id=held.msn_id),
        tool_id=seats.TOOL,
        sandbox_id=found.sandbox or system_tree.CORE_SANDBOX,
        document_kind=seats.profile_kind(where) if on_node else seats.source_kind(where),
        action=verb)
    try:
        require_datum_write(request, grants=tuple(grants(held, who)))
    except DatumWriteDenied:
        return Answer(REFUSED)

    opened = _Opened(store=store, base=base, held=held, actor=who, where=where, found=found)
    if on_node:
        return opened
    # A datum is named in the document at a source. An instance and a sandbox hold none; a
    # version is only read, and only while the document still is that version.
    if found.kind in ("instance", "sandbox"):
        return Answer(NO_SUCH_DATUM)
    if verb != "read" and (found.kind == "version" or _kept_by_the_instance(found)):
        return Answer(REFUSED)
    document_id = store.document_id_for(
        tenant_id=system_tree.TENANT, sandbox=found.sandbox, name=found.document,
        msn_id=held.msn_id)
    document = store.read_authoritative_document(
        tenant_id=system_tree.TENANT, document_id=document_id) if document_id else None
    if document is None:
        return _open_kept_file(opened, verb)
    if found.kind == "version":
        from micyte.core.mss.transport import encode_rows

        now = str(encode_rows((str(r.datum_address), r.raw) for r in document.rows).hash)
        if now != found.hash:
            return Answer(NO_SUCH_DATUM)
    opaque: set[Address] = set()
    for row in document.rows:
        address = parse_address(str(row.datum_address))
        try:
            opened.datums[address] = datum_of(str(row.datum_address), row.raw)
        except NotSayable:
            opaque.add(address)
    opened.document, opened.opaque = document, frozenset(opaque)
    return opened


def _write_rows(opened: _Opened, after: dict[Address, Datum]) -> None:
    """Write the document with ``after`` in place of the datums it held. A row that was
    not touched keeps the bytes it had; a row no call can say is never touched."""
    from micyte.core.datum_documents import AuthoritativeDatumDocumentRow
    from micyte.core.mpi.apply import same
    from micyte.core.mpi.call import format_address

    before = opened.datums
    rows = []
    for row in opened.document.rows:
        address = parse_address(str(row.datum_address))
        if address in opened.opaque:
            rows.append(row)
        elif address in after:
            if same(after[address], before[address]):
                rows.append(row)
            else:
                text = format_address(address)
                rows.append(AuthoritativeDatumDocumentRow(
                    datum_address=text, raw=raw_of(text, after[address])))
    for address in sorted(set(after) - set(before)):
        text = format_address(address)
        rows.append(AuthoritativeDatumDocumentRow(datum_address=text, raw=raw_of(text, after[address])))
    rows.sort(key=lambda row: parse_address(str(row.datum_address)))
    opened.store.replace_document_content(
        tenant_id=system_tree.TENANT, document_id=str(opened.document.document_id),
        updated_document=dataclasses.replace(opened.document, rows=tuple(rows)))


def _on_node(opened: _Opened, call: Call, now: int) -> Answer:
    """The node itself: read, state or change its profile; retire it."""
    tree, where = opened.held.tree, opened.where
    seat = tree.seat(where)
    if call.verb == "delete":
        # Retiring is the act of the party above, whatever a grant says: a party does not
        # unseat itself, and the instance is not retired at all.
        if not seats.below(opened.actor, where):
            return Answer(REFUSED)
        # What no call changes, no call retires: a sandbox's anchor, its local domain, the
        # document that keeps the seats, and a version of any of them. Retired, the
        # sandbox would still be there with nothing to read its documents against.
        if opened.found.kind in ("source", "version") and _kept_by_the_instance(opened.found):
            return Answer(REFUSED)
        # Nor the system sandbox's own node: the tree being read IS that sandbox's, so
        # retiring it is the instance retiring itself by another address.
        if (opened.found.kind, opened.found.sandbox) == ("sandbox", system_tree.CORE_SANDBOX):
            return Answer(REFUSED)
        changed = minting.retire(tree, where, at=now)
    else:
        if seat is None:
            return Answer(NO_SUCH_DATUM)
        if call.verb == "read":
            if seat.cite is None:
                return Answer(NO_SUCH_DATUM)
            return Answer(DONE, Target(None, "self"),
                          Profile(seat.cite, seat.type, seat.title))
        profile: Profile = call.body
        # The instance checks a party against a library version it holds, and a type is a
        # source of that library: one it does not hold is a base it cannot check.
        kind = (*sandbox_of(profile.cite.node), profile.type)
        if not resolving.holds(tree, profile.cite, own=_own_path(opened.held.msn_id)) \
                or (profile.type and not tree.live(kind)):
            return Answer(UNKNOWN_BASE)
        changed = minting.state_profile(
            tree, where, cite=profile.cite, type=profile.type, title=profile.title)
    if changed == tree:
        return Answer(DONE)
    from micyte.engine.local_domain import system_tree as tree_writes

    opened.store.replace_documents_efficient(
        tenant_id=system_tree.TENANT,
        replacements=tree_writes.replacements(opened.held, changed))
    return Answer(DONE)


def _open_kept_file(opened: _Opened, verb: str) -> _Opened | Answer:
    """The source names no datum document. It may name a file the sandbox keeps (by the
    name the file is filed under), and a file is read as the datums its rows are
    (``micyte.core.mpi.files``). Its bytes are its identity, so it is only read, and a
    version of it is answered only while the file is that version."""
    from micyte.core.mpi import files

    found, store = opened.found, opened.store
    filed = store.artifacts_filed_in(tenant_id=system_tree.TENANT, msn_id=opened.held.msn_id,
                                     sandbox=found.sandbox)
    kept = next((entry for entry in filed.values()
                 if str(entry.get("name") or "") == found.document), None)
    document = store.read_artifact_document(
        tenant_id=system_tree.TENANT, document_id=str(kept["document_id"])) if kept else None
    if document is None:
        return Answer(NO_SUCH_DATUM)
    if verb != "read":
        return Answer(REFUSED)
    if found.kind == "version" and str(kept.get("version_hash") or "") != found.hash:
        return Answer(NO_SUCH_DATUM)
    try:
        opened.datums = files.datums_of(
            (str(row.datum_address), row.raw[0]) for row in document.rows)
    except (MpiFormatError, IndexError, TypeError):
        # Rows that are not a kept file's: nothing here is a datum a call can be answered.
        return Answer(NO_SUCH_DATUM)
    opened.document = document
    return opened


def _finish(opened: _Opened, call: Call, now: int) -> Answer:
    from micyte.adapters.sql.datum_store import UnknownPriorDocumentIdError
    from micyte.core.mss.invariants import InvariantRefused

    try:
        if call.target.select == "self":
            return _on_node(opened, call, now)
        target = call.target
        if call.verb in ("write", "delete") and target.address is not None:
            # A row no call can say still holds its address. Where one shares the value
            # group, the door cannot tell which iteration is next or last, and leaves it.
            group = parse_address(target.address)[:2]
            if any(address[:2] == group for address in opened.opaque):
                return Answer(FULL_OR_OCCUPIED)
        outcome = apply(opened.datums, call, held=opened.held_below,
                        room=DOCUMENT_MAX - len(opened.opaque))
        if outcome.datums is not None:
            _write_rows(opened, outcome.datums)
        return outcome.answer
    except UnknownPriorDocumentIdError:
        # Another process wrote this document between our read and our write.
        return Answer(LATER)
    except InvariantRefused:
        # The store judged the rows before its transaction opened, and refused them.
        return Answer(MALFORMED)


def perform(engine: Any, call: Call, *, sender: Sender | None, grants: Grants,
            msn_id: str = "", now: int | None = None) -> Answer:
    """Answer ``call`` for ``sender``. ``msn_id`` names the instance when the store keeps
    more than one system tree."""
    try:
        call = check_call(call)
    except MpiFormatError:
        return Answer(MALFORMED)
    when = int(time.time()) if now is None else int(now)
    with _DOOR:
        opened = _open(engine, call.verb, call.target, call.actor, sender, grants, msn_id)
        if isinstance(opened, Answer):
            return opened
        return _finish(opened, call, when)


def perform_frame(engine: Any, bits: str, *, sender: Sender | None, grants: Grants,
                  msn_id: str = "", now: int | None = None) -> Answer:
    """Answer the call a frame says. The frame's head is decided before its body is read
    (see the module's docstring)."""
    try:
        head = read_head(bits)
    except MpiFormatError:
        return Answer(MALFORMED)
    when = int(time.time()) if now is None else int(now)
    with _DOOR:
        opened = _open(engine, head.verb, head.target, head.actor, sender, grants, msn_id)
        if isinstance(opened, Answer):
            return opened
        try:
            call = decode_call(bits, active_set=opened.table)
        except MpiFormatError:
            # An edit at the cursor of a document with no blank datum has no table to
            # index, and the answer the caller needs is that the document is full.
            if head.verb == "edit" and head.target.select == "cursor" \
                    and opened.document is not None and cursor(opened.datums) is None:
                return Answer(FULL_OR_OCCUPIED)
            return Answer(MALFORMED)
        return _finish(opened, call, when)


@dataclass(frozen=True)
class Acted:
    """What the door says of a named action. ``status`` is one a call is answered with,
    or :data:`UNWRITABLE`: *done* when the verb was called and answered, and then
    ``answer`` is the verb's own (which may itself say that it wrote nothing, and why);
    anything else when it was not, and then ``said`` is why, in a sentence, where the door
    has one to give."""

    status: int
    answer: Any = None
    said: str = ""


def _declared(name: str) -> tuple[str, str] | None:
    """The tool that declares the action and the kind of document it writes, or ``None``.
    An action nothing declares has no kind to be judged against, and is not performed."""
    from micyte.tools import declaring_tool

    found = declaring_tool(name)
    return None if found is None else (found[0], str(found[1].document_kind))


def act(engine: Any, name: str, body: Mapping[str, Any] | None, *, sender: Sender | None,
        grants: Grants, msn_id: str = "", glyph_owner: str = "") -> Acted:
    """Decide the named action ``name`` for ``sender`` and, if it is granted, perform it
    with what ``body`` carries (see the module's docstring). ``glyph_owner`` is the host's
    word for whose glyph library a verb may bring a drawing from."""
    action = actions.get(name)
    if action is None:
        return Acted(MALFORMED, said=f"no action named {str(name or '')!r} is performed here")
    posted = body if isinstance(body, Mapping) else {}
    sandbox = str(posted.get("sandbox_id") or "").strip()
    with _DOOR:
        store = engine.store
        try:
            held = system_tree.load(store, msl.load_base(), msn_id=msn_id)
        except system_tree.NoSystemTree as exc:
            # Said in full where the store keeps none at all, because a page shows this to
            # a person. Where it keeps one the host did not name, the sentence is the
            # tree's own, and it is for the host.
            if system_tree.keepers(store):
                return Acted(UNKNOWN_NODE, said=str(exc))
            return Acted(UNKNOWN_NODE, said="this store keeps no system tree, so nobody is "
                                            "seated in it to act")
        except system_tree.AnotherBase as exc:
            return Acted(UNKNOWN_BASE, said=str(exc))
        tree = held.tree
        # 1. the sender is seated; 2. and is the actor
        if sender is None or tree.seat(sender.node) is None or not tree.live(sender.node):
            return Acted(REFUSED)
        who = tuple(sender.node)
        principal = who == seats.PRINCIPAL
        if str(posted.get("msn_id") or "").strip() not in ("", held.msn_id):
            return Acted(REFUSED, said="this store is one instance's, and the action names "
                                       "another")
        # 3. the sandbox is there
        if not sandbox or resolving.named(tree, seats.PRINCIPAL, sandbox) is None:
            if not principal:
                return Acted(REFUSED)
            return Acted(UNKNOWN_NODE, said=(f"this instance has no sandbox named {sandbox!r}"
                                             if sandbox else "the action names no sandbox"))
        # 4. the gate grants it
        declared = _declared(action.name)
        if declared is None:
            return Acted(REFUSED, said=f"no tool declares {action.name}, so there is no "
                                       "kind of document to judge it against")
        request = DatumWriteRequest(
            actor_id=seats.actor_id(who, msn_id=held.msn_id), tool_id=declared[0],
            sandbox_id=sandbox, document_kind=declared[1], action=action.name)
        try:
            require_datum_write(request, grants=tuple(grants(held, who)))
        except DatumWriteDenied:
            return Acted(REFUSED)
        # 5. the verb is performed
        from micyte.adapters.sql.datum_store import UnknownPriorDocumentIdError
        from micyte.core.mss.invariants import InvariantRefused
        from micyte.core.structures.samras.validation import InvalidSamrasStructure

        try:
            return Acted(DONE, answer=actions.perform(
                store, action.name, posted, sandbox_id=sandbox, msn_id=held.msn_id,
                glyph_owner=glyph_owner))
        except actions.BodyError as exc:
            return Acted(MALFORMED, said=str(exc))
        except UnknownPriorDocumentIdError:
            return Acted(LATER, said="the store changed while this was being written; "
                                     "nothing was written, and the same action may be sent again")
        except InvariantRefused as exc:
            return Acted(MALFORMED, said=str(exc))
        except InvalidSamrasStructure as exc:
            # The tree as it is stored, or the anchor that should denote it, cannot be
            # compiled again, so no verb can write it. The door names no remedy: what
            # repairs a store differs from host to host, and is the host's to say.
            return Acted(UNWRITABLE, said=f"{sandbox}'s tree cannot be written as it "
                                          f"stands ({exc}); nothing was written")


__all__ = ["DOCUMENT_MAX", "UNWRITABLE", "Acted", "Grants", "Sender", "act", "perform",
           "perform_frame"]
