"""Making a store, a sandbox and a seat, from the base this package ships.

    init_store   a new store on this disk: the instance, its own tree, its library
    enrol        a party seated in that store: a manager at a sandbox, a module at a
                 document of its own
    claim_numbering   tell the field registry which of a store's sandboxes are numbered
                 as the base is; every door that opens a store made here calls it first
    begin_keeping   an instance that already holds sandboxes begins keeping its own tree
                 (prepare_keeping resolves the same write and commits nothing)
    seated       the seat that is already at a node; held_library, the version a party cites
    parties      every seat, and how far each module's document has been filled

A store made here is the smallest one the call door can serve
(:mod:`micyte.engine.calls`). It holds two sandboxes, and the instance's own tree
(``docs/standards/mpi/system-tree.md``) numbers them beneath its fourth branch:

    1-4-1  system     its local domain IS the instance's tree; its seats are kept beside it
    1-4-2  library    1-4-2-1 the base itself     1-4-2-1-1 the version shipped

The library is this instance's own copy of the MSL, which is what a party on its local
network cites (``docs/standards/mpi/msl.md`` §3, §4): with no registry and no network, the
cite's instance is empty and its node is ``1-4-2-1-1``.

**A source is minted when a document is first given an address**, and not before
(``system-tree.md`` §4). The base is given one here, because a party cites it. A module's
document is given one when the module is seated, so it is its sandbox's first source. A
sandbox's anchor and its local domain are listed by the sandbox's own tree and have no node
in the instance's until something names them from outside.

**A sandbox is born with its tree.** ``system``, and every sandbox ``enrol`` makes, holds a
local domain from its first transaction: the tree a person organizes its documents in, made
by the provisioner every other creator of a sandbox calls
(:mod:`micyte.engine.local_domain.provision`), with the anchor recompiled to denote it. The
system sandbox's is given one branch more, ``1-4``, and that is the whole of what makes it
the instance's tree. The library is the exception, and has to be: its anchor IS the base,
filed under the base's hash, which is what a party cites. An anchor recompiled to denote a
tree would be another document under another hash.

A store made here holds no glyph library and no archetype library yet, so a tree is seeded
from the convention's constants with every glyph slot empty. A drawing that arrives later
fills the slot that was always its own.

Every change is ONE transaction: the instance's tree, the anchor whose structure denotes
it, its seats, and whatever the change makes. An anchor that denotes a tree which is not there is the
half-state nothing later would report.

**The instance has no msn yet.** A store made here is not registered, so its documents are
filed under :data:`UNREGISTERED_MSN`, an address no registrar can mint (an ordinal starts at
1). Registering re-keys it once. On its own network it never writes an msn at all.

**The base may be a draft.** While it is (``micyte.core.msl``), a base address may still
move, so ``init_store`` makes a store from it only when told to (``draft_base=True``), and
such a store is for trying things out.
"""

from __future__ import annotations

import os
import re
import time
from collections.abc import Iterable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from micyte.core import instance_baseline as baseline
from micyte.core import msl
from micyte.core.document_naming import ANCHOR_DOCUMENT_NAMES, LOCAL_DOMAIN_DOCUMENT_NAMES
from micyte.core.mpi import format_path
from micyte.core.mpi.paths import ROOT
from micyte.domains import system_tree
from micyte.domains.system_tree import minting
from micyte.domains.system_tree import resolve as resolving
from micyte.domains.system_tree.rows import SEATS_DOCUMENT, markers_in

#: Where an instance that no registrar has placed files its documents.
UNREGISTERED_MSN = "0-0-0-0-0-0-0-0-0-0"

LIBRARY_SANDBOX = "library"
ANCHOR = "anchor"

#: A store made here is keyed by what its documents hold (the MSS hash of their rows).
STORE_POLICY = "mos.mss_binary_v4"

_NAME = re.compile(r"[a-z][a-z0-9_]{0,62}")

#: The names a sandbox keeps for itself, under either spelling of each: its anchor and its
#: local domain. A party's document is not given one. Every reader finds those two documents
#: by name, and the call door answers a ``read`` of them and nothing else, so a party's
#: document under one would be a document its own party could never write.
KEPT_NAMES = frozenset({*ANCHOR_DOCUMENT_NAMES, *LOCAL_DOMAIN_DOCUMENT_NAMES})


def _library_names() -> frozenset[str]:
    """The sandbox names a store reads as a LIBRARY, by name: where the glyphs a tree wears
    come from, and where the convention a new tree is seeded from is kept. A party's sandbox
    is not given one: the next tree made would be dressed from whatever that party wrote."""
    from micyte.core import archetypes
    from micyte.core.datum_ops import glyph_library

    return frozenset({glyph_library.LIBRARY_SANDBOX, archetypes.ARCHETYPE_SANDBOX})


class ProvisionError(RuntimeError):
    """The store, sandbox or seat asked for cannot be made; nothing was written."""


@dataclass(frozen=True)
class Made:
    """A new store: where it is, whose it is, and the cite a party on its network uses."""

    path: Path
    msn_id: str
    base_version: int
    base_status: str
    library: tuple[int, ...]
    library_hash: str


@dataclass(frozen=True)
class Enrolled:
    """A seat: its node, the sandbox it is in, and the document it owns (a module's)."""

    node: tuple[int, ...]
    sandbox: str
    document: str
    rank: str
    minted_sandbox: bool


def _require_policy() -> None:
    from micyte.core.datum_semantics.engine import (
        IDENTITY_POLICY_TOKEN,
        identity_policy,
        token_for_policy,
    )

    if identity_policy() != STORE_POLICY:
        raise ProvisionError(
            f"a store made here is keyed under {STORE_POLICY}; set "
            f"{IDENTITY_POLICY_TOKEN}={token_for_policy(STORE_POLICY)} and run it again")


def sandbox_document(msn_id: str, sandbox: str, name: str, rows: tuple, *, role: str,
                     anchor: bool = False, metadata: dict[str, Any] | None = None) -> Any:
    """One document of a sandbox, under the id its rows give it."""
    from micyte.core.datum_documents import AuthoritativeDatumDocument
    from micyte.core.document_naming import format_canonical_document_id
    from micyte.core.mss import content_addressed

    return content_addressed(AuthoritativeDatumDocument(
        document_id=format_canonical_document_id(
            prefix="lv", msn_id=msn_id, sandbox=sandbox, name=name, version_hash="0" * 64),
        source_kind="sandbox_source",
        document_name=f"{name}.json",
        relative_path=f"{sandbox}/{name}.json",
        canonical_name=name,
        tool_id=sandbox,
        is_anchor=anchor,
        rows=tuple(rows),
        document_metadata={"role": role, "authored_by": "micyte.engine.provision",
                           **(metadata or {})},
    ))


def anchor_document(msn_id: str, sandbox: str, base: msl.Base,
                    trees: dict[str, set[str]] | None = None) -> Any:
    """A sandbox's anchor, made from ``base``. It records which base it was made from, so
    a later version can be offered to it."""
    return sandbox_document(
        msn_id, sandbox, ANCHOR, msl.anchor_rows(base, trees), role="sandbox_anchor",
        anchor=True,
        metadata={msl.MADE_FROM: {"version": base.version, "status": base.status,
                                  "hash": msl.version_hash(base)}})


def born_with_its_tree(store: Any, msn_id: str, sandbox: str, anchor: Any) -> Any:
    """``anchor``'s sandbox given its local domain: everything resolved, nothing written.

    Returns the provisioner's :class:`~micyte.engine.local_domain.provision.Prepared`: the
    documents to make, in the order they must land, with the anchor recompiled to denote the
    tree. ``anchor`` is one made from the base, so the tree is written in the base's
    numbering. The caller commits them with whatever else it is making."""
    from micyte.core.datum_ops import field_registry as fr
    from micyte.engine.local_domain import provision as local_domain

    requirement = next(r for r in baseline.BASELINE_DOCUMENTS
                       if r.name == baseline.LCL_DOCUMENT)
    return local_domain.prepare_local_domain(
        store, msn=msn_id, sandbox=sandbox, namespace=fr.MSL, anchor=anchor,
        build_document=lambda rows: sandbox_document(
            msn_id, sandbox, baseline.provision_name(requirement), tuple(rows),
            role="local_domain", metadata={"archetype": requirement.archetype}))


def _claim(msn_id: str, sandbox: str) -> None:
    from micyte.core.datum_ops import field_registry as fr

    fr.register_instance_namespace(msn_id, sandbox, fr.MSL,
                                   source="an anchor made from the MSL base")


def claim_numbering(store: Any, *, msn_id: str = "") -> tuple[tuple[str, str], ...]:
    """Tell the field registry which sandboxes of ``store`` are numbered as the base is,
    and return them as ``(msn, sandbox)``.

    The registry answers "which numbering does this sandbox speak" from claims held in the
    process, and falls back to the sandbox's NAME for a pair nobody claimed. For a store
    made here that fallback is wrong in the quietest way there is: ``system`` is also the
    name of an older numbering, so an unclaimed core sandbox has every cell read as another
    field, and nothing raises. So a door that opens such a store calls this before it
    reads or writes through the registry; ``init_store`` and ``enrol`` claim what they make.

    A sandbox is claimed when its anchor is made from the base this package ships
    (:func:`micyte.core.msl.made_from`: it says so, and it holds the base's rows). Any other
    sandbox is left with the claims it has. Only instances that keep a system tree are
    looked at, or the one named: a sandbox is made from the base by ``init_store`` and ``enrol``
    and by nothing else. A pair already claimed for ANOTHER numbering is refused by the
    registry, by name, and that refusal is passed on."""
    base = msl.load_base()
    tenant = system_tree.TENANT
    owners = (str(msn_id),) if msn_id else system_tree.keepers(store, tenant_id=tenant)
    claimed: list[tuple[str, str]] = []
    for msn in owners:
        for sandbox in sorted(store.sandbox_names(tenant_id=tenant, msn_id=msn)):
            anchor_id = store.anchor_document_id(tenant_id=tenant, sandbox=sandbox, msn_id=msn)
            anchor = store.read_authoritative_document(
                tenant_id=tenant, document_id=anchor_id) if anchor_id else None
            if anchor is not None and msl.made_from(base, anchor):
                _claim(msn, sandbox)
                claimed.append((msn, sandbox))
    return tuple(claimed)


@dataclass(frozen=True)
class Keeping:
    """What beginning to keep a tree writes for an instance: the numbering its core
    sandbox speaks, each sandbox numbered and where, the sandboxes left (they hold no tree
    of their own yet), the rows its anchor gained, and the documents, as the store's door
    takes them. ``titles`` is what each numbered sandbox's node is titled, in the order of
    ``numbered``: a title is written down, so a plan can show it before it is."""

    msn_id: str
    numbering: str
    numbered: tuple[tuple[tuple[int, ...], str], ...]
    left: tuple[str, ...]
    grounded: tuple[str, ...]
    replacements: tuple[tuple[str | None, Any], ...]
    titles: tuple[str, ...] = ()


def _own_title(document: Any) -> str:
    """What the sandbox whose tree this is calls itself, ``""`` when it says nothing."""
    from micyte.core.datum_ops import local_domain as ld

    log = ld.read_log(document)
    return str(log.label_of(log.sandbox_node) or "") if log.sandbox_node else ""


def prepare_keeping(store: Any, *, msn_id: str, title: str = "",
                    now: int | None = None) -> Keeping:
    """What :func:`begin_keeping` would write for ``msn_id``, resolved whole. Nothing is
    written.

    For an instance that was made before there was a tree to keep: it holds sandboxes,
    each with a local domain of its own, and its core sandbox's tree is a local domain
    like the others. Keeping begins with one write of three documents:

    - the core sandbox's **anchor**, able to hold the tree
      (``local_domain.provision.grounded_for_an_instance``) and denoting it;
    - its **local domain**, with the sandboxes branch planted at the root's fourth place
      and a node beneath it for each sandbox the instance holds;
    - its **seats**, with the instance seated at its own node. ``title`` is what the
      instance is called there until it states a profile.

    **The order is fixed by the convention, not found in the store.** The core sandbox is
    ``1-4-1``, as in every tree. The rest follow by name: a store does not keep when a
    sandbox was made, and an ordinal is never handed out twice, so the order has to be one
    that is the same whenever and wherever this is run. A node is titled as its sandbox
    calls itself, else by its name, which is what the verbs do from then on
    (``local_domain.keeping``).

    **A sandbox that holds no tree of its own is left**, and named in ``left``: the
    convention numbers a sandbox when it is given its tree, and the first thing said of
    one that has none numbers it then.

    What is prepared is read back, as a reader will read it, before it is returned: a
    tree that does not say what was meant is refused here and never reaches a store.
    Refused (:class:`ProvisionError`): an instance that already keeps a tree; a core
    sandbox with no anchor or no tree; a numbering that cannot spell a tree's rows; an
    anchor that cannot be grounded; a tree whose root holds anything at the fourth
    place."""
    from micyte.core.structures.samras.validation import InvalidSamrasStructure
    from micyte.domains.system_tree import rows as tree_rows
    from micyte.domains.system_tree.tree import SystemTreeError
    from micyte.engine import write_kernel
    from micyte.engine.local_domain import keeping
    from micyte.engine.local_domain import provision as local_domain
    from micyte.engine.local_domain import system_tree as tree_writes

    msn = str(msn_id or "").strip()
    tenant, core = system_tree.TENANT, system_tree.CORE_SANDBOX
    if not msn:
        raise ProvisionError("say whose tree is to be kept")
    if keeping.keeps(store, msn, tenant_id=tenant):
        raise ProvisionError(f"{msn} already keeps its tree")

    def held(sandbox: str, names: Iterable[str]) -> Any:
        for name in names:
            document_id = store.document_id_for(
                tenant_id=tenant, sandbox=sandbox, name=name, msn_id=msn)
            if document_id:
                return store.read_authoritative_document(
                    tenant_id=tenant, document_id=document_id)
        return None

    # The core sandbox as every write verb loads one, and the numbering it speaks as
    # every write verb settles it (its anchor first, then the registry, asked for the
    # instance these documents were loaded from).
    live, _refused = write_kernel.load_live(
        store, ("anchor", baseline.LCL_DOCUMENT), sandbox=core, msn_id=msn)
    if live is None:
        raise ProvisionError(f"{msn} has no {core} sandbox with a tree of its own, so there "
                             "is nowhere to keep the instance's")
    anchor, domain = live["anchor"], live[baseline.LCL_DOCUMENT]
    try:
        numbering = write_kernel.numbering_of(live, sandbox=core, msn_id=msn)
    except KeyError:
        raise ProvisionError(f"no numbering is known for {msn}'s {core} sandbox") from None

    when = int(time.time()) if now is None else int(now)
    trees = {core: domain}
    left: list[str] = []
    for sandbox in sorted(set(store.sandbox_names(tenant_id=tenant, msn_id=msn)) - {core}):
        tree_of_it = held(sandbox, baseline.LOCAL_DOMAIN_NAMES)
        if tree_of_it is None:
            left.append(sandbox)
        else:
            trees[sandbox] = tree_of_it
    try:
        markers = markers_in(numbering)
        made = minting.new_tree(title=title, at=when)
        numbered: list[tuple[tuple[int, ...], str]] = []
        titles: list[str] = []
        for sandbox, tree_of_it in trees.items():
            called = _own_title(tree_of_it) or keeping.titled(sandbox)
            made, node = minting.mint(made, ROOT, title=called, name=sandbox)
            numbered.append((node.path, sandbox))
            titles.append(called)
        grounded, added = local_domain.grounded_for_an_instance(anchor, namespace=numbering)
        new_domain, new_anchor, seats = tree_writes.first(
            msn, domain, grounded, made, markers,
            sandbox_document(msn, core, SEATS_DOCUMENT, (), role="seats"))
        said = tree_rows.read(new_domain, seats.rows, markers)
    except (SystemTreeError, InvalidSamrasStructure, msl.BaseError) as exc:
        raise ProvisionError(f"{msn}'s tree cannot be kept: {exc}") from None
    if said != made:
        raise ProvisionError(f"{msn}'s tree, read back, does not say what was meant; "
                             "nothing was written")
    return Keeping(
        msn_id=msn, numbering=numbering, numbered=tuple(numbered), left=tuple(left),
        grounded=tuple(added),
        replacements=((str(domain.document_id), new_domain),
                      (str(anchor.document_id), new_anchor), (None, seats)),
        titles=tuple(titles))


def begin_keeping(store: Any, *, msn_id: str, title: str = "",
                  now: int | None = None) -> Keeping:
    """An instance that already holds sandboxes begins keeping its own tree: what
    :func:`prepare_keeping` resolves, committed in one transaction. From then on every
    verb that makes, names or re-keys something of the instance's writes its tree beside
    it (``micyte.engine.local_domain.keeping``)."""
    prepared = prepare_keeping(store, msn_id=msn_id, title=title, now=now)
    store.replace_documents_efficient(
        tenant_id=system_tree.TENANT, replacements=list(prepared.replacements))
    return prepared


def _slug(text: str) -> str:
    out = re.sub(r"[^a-z0-9]+", "_", str(text or "").strip().lower()).strip("_")
    if out and not out[0].isalpha():
        out = f"n_{out}"
    return out[:63]


def _checked_name(value: str, what: str) -> str:
    name = str(value or "").strip()
    if not _NAME.fullmatch(name):
        raise ProvisionError(f"{name!r} is not a name for {what}: a lowercase letter, then "
                             "lowercase letters, digits and underscores")
    return name


def init_store(path: str | Path, *, title: str, draft_base: bool = False,
               now: int | None = None) -> Made:
    """Make a new store at ``path`` and return what was made.

    Refuses a path that holds anything: it never opens a store that exists. The file
    appears whole or not at all (it is written beside its place and moved in)."""
    from micyte.adapters.sql import open_mos_store
    from micyte.core.datum_ops import field_registry as fr
    from micyte.engine.local_domain import system_tree as tree_writes

    target = Path(path)
    if target.exists():
        raise ProvisionError(f"{target} is already there; init makes a new store and never "
                             "changes one")
    if not target.parent.is_dir():
        raise ProvisionError(f"{target.parent} is not a directory")
    base = msl.load_base()
    if base.draft and not draft_base:
        raise ProvisionError(
            "the base this package ships is still a draft: an address in it may move "
            "before it is published. Make a store from it only to try things out "
            "(draft_base=True; on the command line, --draft-base)")
    _require_policy()
    when = int(time.time()) if now is None else int(now)
    msn = UNREGISTERED_MSN
    core = system_tree.CORE_SANDBOX
    digest = msl.version_hash(base)

    tree = minting.new_tree(title=title, at=when)
    tree, _ = minting.mint(tree, ROOT, title="System", name=core)
    tree, library = minting.mint(tree, ROOT, title="Library", name=LIBRARY_SANDBOX)
    tree, source = minting.mint(tree, library.path, title="MSL base", name=ANCHOR)
    tree, version = minting.mint(tree, source.path, title=f"base {base.version}", hash=digest)

    scratch = target.with_name(f".{target.name}.init-{os.getpid()}")
    try:
        store = open_mos_store(scratch)
        # The system sandbox's tree, resolved against the store being made (which holds no
        # library to dress it from), then given the one branch more that makes it the
        # instance's: the sandboxes, and every node minted above beneath it.
        born = born_with_its_tree(store, msn, core, anchor_document(msn, core, base))
        library_anchor = anchor_document(msn, LIBRARY_SANDBOX, base)
        held = str(library_anchor.document_id).rsplit(".", 1)[-1]
        if held != digest.split(":", 1)[-1] and held != digest:
            raise ProvisionError("the library's document is not filed under the hash of its rows")
        domain, anchor, seats = tree_writes.first(
            msn, born.log_document, born.anchor, tree, markers_in(fr.MSL),
            sandbox_document(msn, core, SEATS_DOCUMENT, (), role="seats"))
        documents = (anchor, seats, *born.glyph_documents.values(), domain, library_anchor)
        store.replace_documents_efficient(
            tenant_id=system_tree.TENANT,
            replacements=[(None, document) for document in documents])
        # A store on a person's own machine is theirs to read, and nobody else's.
        os.chmod(scratch, 0o600)
        os.replace(scratch, target)
    finally:
        for leftover in (scratch, *(scratch.with_name(scratch.name + tail)
                                    for tail in ("-wal", "-shm", "-journal"))):
            leftover.unlink(missing_ok=True)
    for sandbox in (core, LIBRARY_SANDBOX):
        _claim(msn, sandbox)
    return Made(path=target, msn_id=msn, base_version=base.version, base_status=base.status,
                library=version.path, library_hash=digest)


def enrol(store: Any, *, sandbox: str, title: str, manager: bool = False, name: str = "",
          now: int | None = None, msn_id: str = "") -> Enrolled:
    """Seat a party in ``store`` and return its seat.

    A **manager** is seated at the sandbox's own node. A **module** is given a document of
    its own in the sandbox (``name``, or one made from its title), a source node for it,
    and is seated there. The sandbox is made when the instance's tree has none of that
    name: its anchor is made from the base, and it is born with its local domain. A
    sandbox the store holds but the tree does not number is refused, and so are the
    instance's own two.

    ``title`` is what the party is called until it states its own, and is the seat's. The
    node is titled by what it names.

    Proving that a call comes from this seat is the host's (``micyte.adapters.local_policy``
    issues the token); nothing here writes a secret."""
    from micyte.engine.local_domain import system_tree as tree_writes

    _require_policy()
    base = msl.load_base()
    held = system_tree.load(store, base, msn_id=msn_id)
    msn, tenant = held.msn_id, system_tree.TENANT
    token = _checked_name(sandbox, "a sandbox")
    if token in (system_tree.CORE_SANDBOX, LIBRARY_SANDBOX):
        raise ProvisionError(f"{token!r} is the instance's own; a party is seated in a sandbox "
                             "made for it")
    if token in _library_names():
        raise ProvisionError(f"{token!r} is the name a library is read by; a party is seated in "
                             "a sandbox under another name")
    when = int(time.time()) if now is None else int(now)
    tree = held.tree
    made: list[Any] = []

    node = resolving.named(tree, ROOT, token)
    minted = node is None
    if minted:
        if token in store.sandbox_names(tenant_id=tenant, msn_id=msn):
            raise ProvisionError(f"the store holds a sandbox {token!r} that the instance's tree "
                                 "does not number; it is not enrolled into from here")
        tree, node = minting.mint(tree, ROOT, title=_titled(token), name=token)
        born = born_with_its_tree(store, msn, token, anchor_document(msn, token, base))
        made.extend(born.documents())

    if manager:
        seat_at, document, rank = node.path, "", "manager"
    else:
        document = _checked_name(name or _slug(title), "a document")
        if document in KEPT_NAMES:
            raise ProvisionError(f"{document!r} is a name every sandbox keeps for itself; give "
                                 "the party's document another name")
        if resolving.named(tree, node.path, document) is not None:
            raise ProvisionError(f"{token} already holds a document named {document!r}")
        tree, source = minting.mint(tree, node.path, title=_titled(document), name=document)
        made.append(sandbox_document(msn, token, document, (), role="module_source"))
        seat_at, rank = source.path, "module"
    try:
        tree = minting.seat(tree, seat_at, at=when, title=str(title or ""))
        replacements = tree_writes.replacements(held, tree)
    except system_tree.SystemTreeError as exc:
        raise ProvisionError(str(exc)) from None
    store.replace_documents_efficient(
        tenant_id=tenant, replacements=[*replacements, *((None, doc) for doc in made)])
    if minted:
        _claim(msn, token)
    return Enrolled(node=seat_at, sandbox=token, document=document, rank=rank,
                    minted_sandbox=minted)


def _titled(name: str) -> str:
    """What a node is titled when it is minted for a thing stored under ``name``: the
    keeper's rule (``micyte.engine.local_domain.keeping.titled``), so a node minted here
    and one minted by a verb are titled alike."""
    from micyte.engine.local_domain.keeping import titled

    return titled(name)


@dataclass(frozen=True)
class Cut:
    """A version of a source: its node, the hash it fixes, and whether this cut minted it
    (``False`` when the source's newest version already carried that hash)."""

    node: tuple[int, ...]
    hash: str
    minted: bool


def fix_version(store: Any, node: Iterable[int], *, msn_id: str = "") -> Cut:
    """Cut a version of the document at the source ``node``: its keeper fixing it
    (``docs/standards/mpi/system-tree.md`` §5).

    The version carries the hash the store files the document under as it stands. A source
    whose newest version already carries that hash is not cut again; the answer names that
    version. Refused for a node that is not a live source, and for a source whose document
    the store no longer holds."""
    from micyte.core.document_naming import parse_canonical_document_id
    from micyte.domains.system_tree.rows import bare_hash
    from micyte.engine.local_domain import keeping

    wanted = tuple(node)
    held = system_tree.load(store, msl.load_base(), msn_id=msn_id)
    found = resolving.resolve(held.tree, wanted)
    if found is None or found.kind != "source":
        raise ProvisionError(f"{format_path(wanted) if wanted else 'that'} is not a source: a "
                             "version is cut of a document that has an address (1-4-3-1)")
    if not held.tree.live(wanted):
        raise ProvisionError(f"{format_path(wanted)} is retired; nothing is cut of it")
    document_id = store.document_id_for(tenant_id=system_tree.TENANT, sandbox=found.sandbox,
                                        name=found.document, msn_id=held.msn_id)
    if not document_id:
        raise ProvisionError(f"the store holds no {found.sandbox}/{found.document} for "
                             f"{format_path(wanted)} to be a version of")
    try:
        digest = "sha256:" + bare_hash(
            str(parse_canonical_document_id(str(document_id)).version_hash).rsplit(":", 1)[-1])
        written = keeping.commit(store, [keeping.Fixed(
            held.msn_id, found.sandbox, found.document, digest)])
    except system_tree.SystemTreeError as exc:
        raise ProvisionError(str(exc)) from None
    tree = system_tree.load(store, msl.load_base(), msn_id=held.msn_id).tree
    newest = max(tree.children(wanted), key=lambda each: each.path[-1])
    return Cut(node=newest.path, hash=digest, minted=bool(written))


def held_library(store: Any, *, msn_id: str = "") -> tuple[tuple[int, ...], str]:
    """The version of the base this package ships that ``store`` holds: its node and its
    hash. That is what a party seated in the store cites."""
    base = msl.load_base()
    tree = system_tree.load(store, base, msn_id=msn_id).tree
    digest = msl.version_hash(base)
    for node in tree.nodes:
        if node.hash == digest and tree.live(node.path):
            return node.path, digest
    raise ProvisionError("this store holds no version of the base this package ships")


def seated(store: Any, node: Iterable[int], *, msn_id: str = "") -> Enrolled:
    """The manager or module already seated at ``node``, as ``enrol`` returned it."""
    tree = system_tree.load(store, msl.load_base(), msn_id=msn_id).tree
    path = tuple(node)
    found = resolving.resolve(tree, path) if tree.live(path) and tree.seat(path) else None
    if found is None or found.kind not in ("sandbox", "source"):
        raise ProvisionError(
            f"no manager or module is seated at {'-'.join(str(part) for part in path) or '(nothing)'}")
    return Enrolled(node=path, sandbox=found.sandbox, document=found.document,
                    rank="manager" if found.kind == "sandbox" else "module", minted_sandbox=False)


@dataclass(frozen=True)
class Party:
    """One seat as a person reads it: where it is, what it is, and how far its document
    has been filled. ``entries`` counts the document's datums that hold values and
    ``blank`` those of them still waiting for one.

    ``last`` is what the seat last said: the newest filled entry of its own document, as
    ``(field, value)`` pairs a person reads (:func:`last_said`). A manager keeps no
    document, so it has none. ``manager`` is, for a module, the node of the manager seated
    over its sandbox, and ``()`` where nobody is."""

    node: tuple[int, ...]
    rank: str
    title: str
    sandbox: str
    document: str
    profiled: bool
    retired: bool
    entries: int = 0
    blank: int = 0
    last: tuple[tuple[str, str], ...] = ()
    manager: tuple[int, ...] = ()


def last_said(said: Any) -> tuple[tuple[str, str], ...]:
    """The newest filled entry of a document as ``reading`` reads it, as ``(field, value)``
    pairs, each value as a person reads it; ``()`` when no entry is filled.

    Newest by the entry's own moment where it says one (``reading.MOMENT``), and an entry
    that says one is newer than any that does not; else the last in the document's order,
    which is the order a module fills its entries in."""
    from micyte.core.msl import reading

    best: tuple[Any, Any] | None = None
    best_key: tuple[int, int, int, int] | None = None
    for g, group in enumerate(said.groups):
        moment = next((i for i, column in enumerate(group.columns)
                       if column.field == reading.MOMENT), None)
        for e, entry in enumerate(group.entries):
            if entry.blank:
                continue
            at = entry.values[moment] if moment is not None else None
            key = ((1, at, g, e) if isinstance(at, int) and not isinstance(at, bool)
                   else (0, 0, g, e))
            if best_key is None or key > best_key:
                best, best_key = (group, entry), key
    if best is None:
        return ()
    group, entry = best
    return tuple((column.label, str(reading.shown(column, value)))
                 for column, value in zip(group.columns, entry.values, strict=True)
                 if value is not None and value != "")


def parties(store: Any, *, msn_id: str = "") -> tuple[Party, ...]:
    """Every seat the instance's tree holds, the instance first, in tree order."""
    from micyte.core.msl import reading

    base = msl.load_base()
    held = system_tree.load(store, base, msn_id=msn_id)
    tree, found = held.tree, []
    for seat in sorted(tree.seats, key=lambda each: each.path):
        node, what = tree.node(seat.path), resolving.resolve(tree, seat.path)
        if node is None or what is None:
            continue
        rank = {"instance": "instance", "sandbox": "manager", "source": "module"}.get(what.kind, "")
        entries = waiting = 0
        last: tuple[tuple[str, str], ...] = ()
        if what.kind == "source":
            document_id = store.document_id_for(tenant_id=system_tree.TENANT, sandbox=what.sandbox,
                                                name=what.document, msn_id=held.msn_id)
            document = store.read_authoritative_document(
                tenant_id=system_tree.TENANT, document_id=document_id) if document_id else None
            # Counted by the reader the page draws with, so the two cannot disagree.
            said = reading.read(getattr(document, "rows", ()) or (), base)
            entries, waiting, last = said.entries, said.blank, last_said(said)
        found.append(Party(node=seat.path, rank=rank, title=seat.title, sandbox=what.sandbox,
                           document=what.document, profiled=seat.cite is not None,
                           retired=not tree.live(seat.path), entries=entries, blank=waiting,
                           last=last))
    managers = {party.node for party in found if party.rank == "manager" and not party.retired}
    return tuple(
        replace(party, manager=party.node[:-1]) if party.rank == "module"
        and party.node[:-1] in managers else party
        for party in found)


def describe(enrolled: Enrolled) -> str:
    where = format_path(enrolled.node)
    what = f"document {enrolled.document!r} of " if enrolled.document else ""
    return f"{enrolled.rank} at {where}: {what}sandbox {enrolled.sandbox!r}"


__all__ = [
    "ANCHOR", "LIBRARY_SANDBOX", "STORE_POLICY", "UNREGISTERED_MSN", "Cut", "Enrolled",
    "Keeping", "Made", "Party", "ProvisionError", "anchor_document", "begin_keeping",
    "born_with_its_tree", "claim_numbering", "describe", "enrol", "fix_version",
    "held_library", "init_store", "last_said", "parties", "prepare_keeping", "sandbox_document",
    "seated",
]
