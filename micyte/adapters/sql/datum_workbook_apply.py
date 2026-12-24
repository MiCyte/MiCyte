"""Store-bound executor for a planned datum-workbook migration.

This is the ONLY SQL-aware piece of the workbook pipeline: the pure planner
(:mod:`micyte.core.datum_ops.migrate`) produces a :class:`MigrationPlan`;
this module loads a sandbox into a :class:`Workbook`, backs up the DB, writes the
touched sheets in dependency order through ONE store door call — which keys each sheet's
``documents`` index row inside the write's own transaction — and verifies, the index row
included, restoring from the backup if verification fails.

Atomicity (2026-11-03): one ``replace_documents_efficient`` call writes every touched
sheet, so a cascade is one transaction that lands whole or not at all, and the door keeps
the ``documents`` index and the catalog index inside it. Until then each sheet was its own
door call: a cascade could stop half-applied, and once a door that changes the archetype
library rebuilds the catalog index after its commit, each archetype sheet would have paid a
whole build (2.8 s and ~600 MiB at live size), each thrown away by the next sheet's
(review2 of side-2026-10-29-0035, finding 3). The mandatory pre-write backup +
post-write verify + restore-on-failure still stands, as does the discipline of applying in
a quiet window (mirrors the ingest scripts).

The one exception (side-2026-11-03-0018): a plan whose estimated write-lock hold passes
:data:`HOLD_BUDGET_MS`, half the store's busy_timeout, is written in consecutive runs of
its dependency order, one door call each (:func:`door_calls`), so a door write from another
connection gets in between them instead of failing ``database is locked``. The backup is
what makes that safe, so an apply asked to take none stays one transaction.

That mitigation is the whole safety story for a cascade that does not verify, and until
2026-08-26 all three of its file operations were ``shutil.copy2`` — which cannot back up
a WAL-mode store, and cannot restore one at all. See
:mod:`micyte.adapters.sql._store_snapshot` for what each of them was actually doing. This
module is reached from a live portal route (``apply_workbook`` in the datum workbench), so
the restore arms were reachable by an operator, on the path taken only after an apply had
already failed.
"""

from __future__ import annotations

import json
import logging
import time
from pathlib import Path
from typing import Any

from micyte.adapters.sql._store_snapshot import (
    RestoredButVersionNotRaised,
    consistent_copy,
    restore_from_snapshot,
)
from micyte.core.datum_ops import Workbook, check_step
from micyte.core.datum_ops.migrate import MigrationPlan
from micyte.core.document_naming import (
    ANCHOR_DOCUMENT_NAMES,
    document_in_sandbox,
    parse_canonical_document_id,
)
from micyte.core.instances import sandbox_msn_id
from micyte.core.references import (
    ReferenceGrant,
    external_nodes_for,
    own_instance_nodes,
    parse_contract,
)
from micyte.core.structures.samras.codec import decode_canonical_bitstream
from micyte.ports.datum_store import AuthoritativeDatumDocumentRequest

from ._sqlite import _BUSY_TIMEOUT_MS
from .datum_store import SqliteSystemDatumStoreAdapter
from .mos import open_mos_store

_log = logging.getLogger(__name__)


class WorkbookApplyError(RuntimeError):
    """Raised when a workbook migration fails to write or verify."""


# Cross-instance references are resolved from the contract store beside the
# authority db — see micyte.core.references. This replaces
# `REFERENCE_SANDBOXES = ("taxonomy",)`, the stand-in that granted EVERY sandbox
# the taxonomy's nodes with nothing having declared it, and that carried no owner
# msn so it could not tell one instance's `txa` from another's. The declaration it
# stood in for was never missing: `contract-<owner>.<counterparty>.json` has been
# on disk since April, and config.json registers it.
CONTRACTS_DIRNAME = "contracts"


def contracts_dir_for(authority_db: Path | str) -> Path:
    """The contract store beside the authority db (`<private>/contracts/`)."""
    return Path(authority_db).parent / CONTRACTS_DIRNAME


def read_reference_grants(contracts_dir: Path | str | None) -> list[ReferenceGrant]:
    """Every declared cross-instance grant. Missing store -> no grants."""
    if contracts_dir is None:
        return []
    root = Path(contracts_dir)
    if not root.is_dir():
        return []
    grants: list[ReferenceGrant] = []
    for path in sorted(root.glob("*.json")):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        grant = parse_contract(payload)
        if grant is not None:
            grants.append(grant)
    return grants


def _external_defined_nodes(documents, *, sandbox: str, contracts_dir: Path | str | None) -> frozenset[str]:
    """Node addresses `sandbox`'s instance is DECLARED to be able to reference.

    Resolved from the contract store, per instance. This was
    `REFERENCE_SANDBOXES = ("taxonomy",)` — a global hardcode that granted every
    sandbox the taxonomy's nodes whether or not anything had said it could, and
    that carried no owner msn, so it could not distinguish one instance's `txa`
    from another's. The live FND->farm contract already declares the real thing.
    """
    documents = list(documents)
    consumer_msn = sandbox_msn_id(documents, sandbox)
    if not consumer_msn:
        return frozenset()
    # Two sources, and only the second one is contractual: an instance may always
    # reference its OWN other sandboxes, and a contract is what lets it reference
    # someone else's. Omitting the first made FND's `agnet` sandbox unable to resolve
    # FND's own `taxonomy` nodes while its counterparty the farm could — see
    # `own_instance_nodes`.
    return own_instance_nodes(
        documents, msn_id=consumer_msn, exclude_sandbox=sandbox
    ) | external_nodes_for(
        documents, read_reference_grants(contracts_dir), consumer_msn_id=consumer_msn
    )


def load_workbook(
    store: SqliteSystemDatumStoreAdapter,
    *,
    tenant_id: str,
    sandbox: str,
    msn_id: str = "",
    contracts_dir: Path | str | None = None,
) -> Workbook:
    """Load every document of one sandbox into a Workbook keyed by document name.

    Sheets are this sandbox's documents only — the workbook is still the unit of
    edit, and a referenced sandbox is never written through it. Sandboxes this
    instance is DECLARED to reference (``contracts_dir``) contribute only their
    defined node addresses, so the rule check can tell a real dangling ref from a
    legitimate cross-instance one.

    ``msn_id`` scopes the sheets to ONE instance's copy of the sandbox. A 2026-07
    tripwire in ``test_instances.py`` named this function as the reason a per-instance
    ``system`` sandbox could not ship: selecting sheets by the dot-bounded substring
    matches across msns, so two instances' documents would land in one workbook and be
    written back through it. Omitting it keeps the old behaviour, which is still right
    for a sandbox only one instance can hold.

    ``contracts_dir`` defaults to the store beside the authority db. Passing it
    explicitly is for tests and for a store whose contracts live elsewhere.
    """
    catalog = store.read_authoritative_datum_documents(AuthoritativeDatumDocumentRequest(tenant_id=tenant_id))
    sheets = {
        d.document_id.split(".")[3]: d
        for d in catalog.documents
        if document_in_sandbox(d.document_id, sandbox, msn_id=msn_id)
    }
    if not sheets:
        raise WorkbookApplyError(f"no documents found for sandbox {sandbox!r}")
    if contracts_dir is None and store.db_file is not None:
        contracts_dir = contracts_dir_for(store.db_file)
    # Cross-instance grants live in a directory BESIDE the authority db. If the db
    # was relocated/copied without it, grants resolve to none and every legitimate
    # cross-instance reference is (correctly, fail-closed) reported as dangling —
    # which reads as a baffling pile of errors. Surface the real cause once.
    if contracts_dir is not None and not Path(contracts_dir).is_dir():
        _log.warning(
            "cross-instance grant store %s is absent; a workbook apply will treat "
            "every declared cross-instance reference as dangling. If this authority "
            "db was relocated, bring its sibling contracts/ directory with it.",
            contracts_dir,
        )
    return Workbook(
        sandbox=sandbox,
        sheets=sheets,
        external_nodes=_external_defined_nodes(
            catalog.documents, sandbox=sandbox, contracts_dir=contracts_dir
        ),
    )


#: The write lock ONE door call of an apply may hold, by estimate: half the store's
#: busy_timeout, so a door write from another connection that arrives while a call holds it
#: waits at most about this long and goes through (side-2026-11-03-0018).
HOLD_BUDGET_MS = _BUSY_TIMEOUT_MS / 2
#: What a door call holds the write lock for, estimated from the sheets it writes. Measured
#: at live size on 2026-11-03 on snapshot copies of the live store, with the door's
#: catalog-index edit made once per call and its catalog order read before the lock (26 calls
#: of 1-150 sheets at da86c03c, BEGIN IMMEDIATE to COMMIT;
#: store-door-followups-2026-11-03/verifier_regressions): the call's own BEGIN, prior checks,
#: index edit and commit 20-58 ms; a sheet ~3 ms plus 190-410 ms per MiB of its rows' JSON,
#: by what its rows hold (the taxonomy's txa 192, its registry 323, the 7.1 MiB state sheet
#: 352, a 24.7 MiB sheet 407). The rate per MiB sits between those, so the estimate puts
#: every measured plan on the side of the budget its hold is on: the widest plan a live
#: workbook builds by bytes (a taxonomy plan: 7 sheets, 6.6 MiB) is
#: estimated at 2.24 s and held 1.60-1.63 s, ONE call; the state sheet with 49 registrar
#: sheets at 2.69 s, which held 2.75-2.79 s, is cut. It is 0.80 to 2.3 times every hold measured
#: (these 26 and the fix report's 23), never under one by half, so a call estimated within the
#: budget holds less than the busy_timeout. (Until then 100 ms, 3 ms and 450 ms per MiB: 1.1 to
#: 2.9 times every hold, which cut that taxonomy plan in two.)
_CALL_HOLD_MS = 50.0
_SHEET_HOLD_MS = 3.0
_HOLD_MS_PER_MB = 330.0


def estimated_hold_ms(document: Any) -> float:
    """What writing ``document`` adds to a door call's write-lock hold (see
    :data:`_HOLD_MS_PER_MB`): its size is the JSON of its rows."""
    size = len(json.dumps([row.raw for row in document.rows], separators=(",", ":")))
    return _SHEET_HOLD_MS + _HOLD_MS_PER_MB * size / 2**20


def door_calls(plan: MigrationPlan, *, budget_ms: float | None = None) -> list[list[str]]:
    """The plan's write order cut into the sheets of each door call: ONE call -- one
    transaction, the whole plan or nothing -- unless its estimated hold passes ``budget_ms``
    (:data:`HOLD_BUDGET_MS`); then consecutive runs of that order, each estimated within the
    budget. A sheet whose own estimate passes it is a call of its own, since the door writes
    a sheet in one transaction: nothing here can hold the lock for less.

    What a reader sees between two calls: the sheets of the calls before it under their new
    ids and the rest under their prior ids -- the plan half-applied, in its dependency order
    (``order_sheets``: anchor first, then taxonomy and classification, then the referrers)
    -- with the ``documents`` index and the catalog index each describing exactly that state,
    since every call keeps both inside its own transaction. It lasts one call: within the
    budget, unless that call is one sheet past it. The verify reads the store after the
    last call, and a failure in any call or in the verify restores the backup taken before
    the first: which takes back, too, whatever another connection committed in between, as
    it would after one call."""
    budget = HOLD_BUDGET_MS if budget_ms is None else budget_ms
    calls: list[list[str]] = []
    current: list[str] = []
    held = _CALL_HOLD_MS
    for name in plan.write_order:
        cost = estimated_hold_ms(plan.touched[name].new_document)
        if current and held + cost > budget:
            calls.append(current)
            current, held = [], _CALL_HOLD_MS
        current.append(name)
        held += cost
    if current:
        calls.append(current)
    return calls


def _plan_msn_id(plan: MigrationPlan) -> str:
    """Whose sandbox this plan is about, read off its own document ids.

    Derived rather than carried, so it cannot disagree with what the plan actually
    touches. A canonical id is ``lv.<msn>.<sandbox>.<name>.<hash>`` and a workbook holds
    ONE instance's documents by construction, so the first touched id answers it. Returns
    ``""`` for a plan whose ids are not canonical, which reads as "unscoped" — the prior
    behaviour, and still right for a sandbox only one instance holds.
    """
    for touched in plan.touched.values():
        parts = str(getattr(touched.new_document, "document_id", "")).split(".")
        if len(parts) > 4:
            return parts[1]
    return ""


def _verify(authority_db: Path, plan: MigrationPlan, *, tenant_id: str) -> list[str]:
    """Re-read with a fresh adapter and assert the plan's invariants."""
    store = open_mos_store(authority_db)
    # Scoped to the instance the plan touches. Unscoped, a sandbox name four instances
    # hold loads all four into one workbook, and this verify then compared a plan built
    # from one farm's `lcl` against another instance's — reporting 21 rows where 27 were
    # planned, and restoring from backup on a write that had actually succeeded.
    wb = load_workbook(store, tenant_id=tenant_id, sandbox=plan.sandbox,
                       msn_id=_plan_msn_id(plan))
    failures: list[str] = []

    for name, expected in plan.expectations.get("row_counts", {}).items():
        actual = len(wb.sheet(name).rows) if name in wb.sheets else -1
        if actual != expected:
            failures.append(f"{name} rows={actual} expected {expected}")

    # The anchor by whichever reserved name it carries: `anchor` in most sandboxes and
    # `anthology` in a system one. Asking only for `anchor` skipped the SAMRAS check
    # entirely in exactly the sandboxes this migration now runs against.
    anchor_sheet = next((n for n in sorted(ANCHOR_DOCUMENT_NAMES) if n in wb.sheets), "")
    if anchor_sheet:
        anchor_rows = {r.datum_address: r for r in wb.sheet(anchor_sheet).rows}
        for addr, expected in plan.expectations.get("samras", {}).items():
            row = anchor_rows.get(addr)
            if row is None:
                failures.append(f"anchor {addr} missing")
                continue
            actual = len(decode_canonical_bitstream(str(row.raw[0][2])).addresses)
            if actual != expected:
                failures.append(f"{addr} decoded {actual} nodes, expected {expected}")

    report = check_step(wb)
    if not report.ok:
        failures.extend(f"rule:{h}" for h in report.hard[:10])

    # the touched docs must be persisted under their new ids
    for name, ts in plan.touched.items():
        if name in wb.sheets and wb.sheet(name).document_id != ts.new_document.document_id:
            failures.append(f"{name} id {wb.sheet(name).document_id} != planned {ts.new_document.document_id}")
    # ... and so must their `documents` index rows, which the catalog read above LEFT JOINs
    # (a sheet without one still lists, at the end of the catalog order), so the sheet
    # check cannot see a missing or doubled row.
    failures.extend(_index_disagreements(store, plan, tenant_id=tenant_id))
    return failures


def _index_disagreements(store: SqliteSystemDatumStoreAdapter, plan: MigrationPlan, *, tenant_id: str) -> list[str]:
    """What the ``documents`` index says about each written sheet, as disagreements — an
    empty list is the verdict "one row per touched sheet, keyed under its new id".

    Read-only. The store door writes that row inside the write's own transaction — a
    re-keyed sheet keeps the row id it had (its place in the catalog order), the row is
    stamped with the write's clock, and the persisted projection is edited in place and
    stamped with the tables' version. Until 2026-11-01 ``execute_migration`` wrote the row
    AGAIN after each sheet, on a second connection: a new row id (the sheet moved to the
    end of the catalog order), a later stamp, and a stale projection that the first index
    read after every apply rebuilt whole and re-stamped — 3.9 s on the live-size store
    (3185 documents, measured 2026-11-01); the reads after it were served.
    The same read-only check the mint scripts make after their writes; keyed on the
    canonical id's name SEGMENT, as the door keys it.

    It sits on the restore path, so a correct migration it disagreed with would put the
    backup back over a good write. None can: no op adds, removes or renames a sheet (each
    edits a sheet's rows in place, and the planner re-mints only the hash segment of the
    id), the executor's one write is the replace door, which leaves exactly one row under
    the new id's name key, and the key here is the door's own — tenant, prefix, msn,
    ``sandbox IS``, name. Coarser, it would trip on shapes every store holds: one sheet
    name in many sandboxes of an instance (each sandbox's ``anchor``, which every
    address-changing migration recompiles), one sandbox name in many instances (each
    instance's ``system``). Pinned by
    ``test_the_migration_leaves_the_index_row_the_store_wrote.NoCorrectMigrationTripsTheCheck``.
    """
    tenant = str(tenant_id or "").strip().lower()
    out: list[str] = []
    with store._connect() as connection:
        for name, ts in plan.touched.items():
            new_id = str(ts.new_document.document_id)
            try:
                parsed = parse_canonical_document_id(new_id)
            except Exception:
                continue  # a legacy id has no name key; the door indexes no row for it
            held = [str(record[0]) for record in connection.execute(
                "SELECT document_id FROM documents WHERE tenant_id=? AND prefix=? AND msn_id=? "
                "AND sandbox IS ? AND name=? ORDER BY id",
                (tenant, parsed.prefix, parsed.msn_id, parsed.sandbox, parsed.name),
            )]
            if held != [new_id]:
                out.append(f"{name}: the documents index holds {len(held)} row(s) under this "
                           f"name {held}, not one under {new_id}")
    return out


def _restore(backup_path: Path | None, authority_db: Path) -> str:
    """Put the store back, and return the phrase that says what actually happened.

    The old code raised ``"apply failed (...); restored from backup"`` from a branch that
    restored only ``if backup_path is not None``. Called with ``backup=False`` — which the
    signature allows — it reported a restore it had not performed, on the one message an
    operator reads to decide whether the store is safe to touch. Each state has its own
    phrase, and the caller interpolates whichever is true.

    A failure to restore is reported as part of the phrase rather than swallowed or
    allowed to replace the original error: the operator needs both the reason the apply
    failed AND the fact that the rollback did not work, and losing either one of those to
    the other is how a half-applied cascade gets left in place.

    A restore that put the pages back and failed only to raise the door version
    (:class:`RestoredButVersionNotRaised`) IS a restore, and is reported as one: the store
    holds the backup's rows. Caught with every other error, it read as a failed restore and
    told the operator the store may be half-applied when it was not. What it leaves is the
    memos of the processes that read the store, and the phrase says so.
    """
    if backup_path is None:
        return "NOT restored — this apply was asked to take no backup"
    try:
        restore_from_snapshot(backup_path, authority_db)
    except RestoredButVersionNotRaised as unraised:
        memos = ("a memo filled during this apply can answer for the restored store once later "
                 "door commits bring the version back to the one it carries, so restart the "
                 f"processes that read {authority_db}")
        _log.error("restored %s from %s, but its door version was not raised past %s (%s): %s",
                   authority_db, backup_path, unraised.held, unraised.cause, memos)
        return (f"restored from {backup_path}, but its door version was not raised past "
                f"{unraised.held} ({unraised.cause}): {memos}")
    except Exception as restore_exc:  # broad ON PURPOSE — reported, never swallowed
        _log.error("restore from %s failed: %s", backup_path, restore_exc)
        return (
            f"RESTORE ALSO FAILED ({restore_exc}) — the store may be half-applied; "
            f"the backup is at {backup_path}"
        )
    return f"restored from {backup_path}"


def execute_migration(
    authority_db: Path | str,
    plan: MigrationPlan,
    *,
    tenant_id: str = "fnd",
    backup: bool = True,
    backup_suffix: str = "",
) -> dict[str, Any]:
    """Apply a planned migration to the live DB: backup → write → verify.

    Returns a summary dict. On a verify failure (and ``backup=True``) the DB is
    restored from the backup and :class:`WorkbookApplyError` is raised.

    The write is the store door's, and the door keeps the ``documents`` index in step
    inside its own transaction; ``_verify`` reads that index back. The "index" step this
    docstring used to name was a second writer of the row the door had just keyed — see
    :func:`_index_disagreements` for what it cost. It is one door call unless the plan's
    estimated write-lock hold passes :data:`HOLD_BUDGET_MS` and there is a backup to put a
    half-written plan back: :func:`door_calls` says where it is cut, and what a reader sees
    between the calls.
    """
    authority_db = Path(authority_db)
    if not authority_db.exists():
        raise WorkbookApplyError(f"authority db missing: {authority_db}")
    if not plan.touched:
        return {"status": "noop", "written": [], "backup": None}

    backup_path: Path | None = None
    if backup:
        stamp = backup_suffix or time.strftime("%Y%m%d-%H%M%S", time.gmtime())
        backup_path = authority_db.with_name(authority_db.name + f".pre-workbook-{stamp}.bak")
        if backup_path.exists():
            raise WorkbookApplyError(f"backup target already exists: {backup_path}")
        # NOT copy2: this store runs in WAL mode, and a file copy omits every transaction
        # since the last checkpoint while still passing integrity_check.
        consistent_copy(authority_db, backup_path)

    store = open_mos_store(authority_db)
    written: list[str] = []
    # Without a backup nothing could put back a plan written in several calls and stopped
    # between them, so an apply asked to take none is ONE call whatever it holds.
    calls = door_calls(plan) if backup_path is not None else [list(plan.write_order)]
    try:
        # ONE door call per run of the dependency order (see the module note), one
        # transaction each: the whole plan in one, unless its hold would pass the budget
        # (`door_calls`). The door keys each sheet's `documents` index row inside it -- the
        # prior id's row goes, the new id lands under the row id the prior had, stamped with
        # the write's clock -- and keeps the catalog index with it. Nothing writes the row
        # after it (the post-write re-index that used to follow here is what moved every
        # written sheet to the end of the catalog order -- `_index_disagreements`).
        for names in calls:
            store.replace_documents_efficient(
                tenant_id=tenant_id,
                replacements=[(plan.touched[name].prior_id or None,
                               plan.touched[name].new_document) for name in names])
            written.extend(names)
        failures = _verify(authority_db, plan, tenant_id=tenant_id)
    except Exception as exc:
        restored = _restore(backup_path, authority_db)
        raise WorkbookApplyError(f"apply failed ({exc}); {restored}") from exc

    if failures:
        restored = _restore(backup_path, authority_db)
        raise WorkbookApplyError(
            f"post-write verify FAILED; {restored}:\n  " + "\n  ".join(failures)
        )

    return {
        "status": "applied",
        "written": written,
        "backup": str(backup_path) if backup_path else None,
        "document_ids": {name: ts.new_document.document_id for name, ts in plan.touched.items()},
    }
