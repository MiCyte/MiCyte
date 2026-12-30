# Development process

> Status: as-built — written 2026-09-29 (TASK-2026-09-27-001 P1). Enforced where a test
> can enforce it: `fnd_app/tests/architecture/test_tests_do_not_name_live_paths.py` (the
> suite stays hermetic), `test_wiki_is_combed.py` (this page is indexed and its counts hold),
> the `tests` and `push checks` workflows (`.github/workflows/`), `scripts/health_gate.sh` (the
> host's run), and `srv-infra/scripts/deploy_portal.sh` (the deploy refuses a red suite).

## Why this page exists

On 2026-09-27 three programs closed on the same morning, each verified by the batches it
named and deployed through a gate that ran the architecture tests. None of those steps read
the `tests` workflow, so a suite that had gone red on a clean runner on 2026-09-11 stayed red
for sixteen days behind eleven deploys reporting `ok:true`. Seventy-two of the failures were
tests that passed only on the production host — reading its grant store, its scratch
directory, a sibling checkout. The repository had one machine it agreed with itself on.

This page is the flow that lands a change so that three focuses can work at once without
breaking one another or the live instance. It is short on purpose; the rules it cites are
held by tests, not by this prose.

## The flow

1. **Cut a worktree, never a branch in the live checkout.** The checkout the portal unit
   runs from (its `WorkingDirectory` and `PYTHONPATH`) stays on `main`. Work happens in a
   worktree beside it — `git worktree add ../<repo>-<slug> -b <branch> main` (measured
   2026-08-23: an uncommitted edit to a loaded core module in the live checkout invalidated
   a gate run and turned `/healthz` stale).
2. **Name the focus in the branch:** `feat/<focus>-<slug>` — see the registry below. A
   change that touches two rows is two PRs, with one exception (the archetype re-pin lands
   with the package bumps the lock demands).
3. **Verify locally with the gate, never the whole suite in one process:**
   `scripts/health_gate.sh` (batched and memory-capped; on a 3.8 GB host `pytest
   fnd_app/tests` in one process is OOM-killed). Run it with `PRIVATE_DIR` pointed at an
   empty directory to see what a clean runner sees. Its verdict names the commit and whether
   the tree was clean.
4. **Push and open a PR against `main`.** Every push is held to the `push checks`
   workflow on a clean runner: ruff, the Rust core, the datum-on-disk guard and the
   release gate (public export + wheel). The suite is the `tests` workflow, which runs
   `scripts/health_gate.sh --browser` with `PRIVATE_DIR` pointed at nowhere: every Monday,
   and when somebody starts it (`gh workflow run tests --ref main`). It left the push on
   2026-12-29: six jobs a push used the month's free minutes by mid-month, after which
   GitHub started no job and every run read as red, and the one pytest process was
   cancelled at its 15-minute limit in any case.
5. **Merge when green.** `main` takes direct pushes (the private repository has no branch
   protection), so the PR is the discipline, not a lock: nothing lands on `main` that
   `push checks` has not passed and the gate has not passed on the host.
6. **Deploy from `main` with `srv-infra/scripts/deploy_portal.sh`.** It pulls `main`,
   refuses a commit that has neither a green `tests` run nor a gate log naming it
   (`DEPLOY_GATE_LOG=<health_gate log>`, the usual route now that `tests` is not run for
   every commit; `SKIP_DEPLOY_GATE=1` is loud), runs
   ruff + the architecture batch, restarts the unit and waits for `/healthz` to answer with
   the new build id. `code_coherence: current` and `source_freshness: fresh` are the
   post-deploy claims.
7. **Remove the worktree** when the branch is merged (`git worktree remove`); delete the
   branch. A worktree with uncommitted work is a branch nobody can see.

## The focus registry

| Focus | Owns | Its gate | Bumps |
|---|---|---|---|
| **engine** — core MiCyte mechanics | `micyte/core/**`, `micyte/adapters/**`, `micyte/ports/**`, `micyte/domains/**`, `micyte/state_machine/**` | the engine suites + architecture batch | `__version__` + a CHANGELOG section |
| **datum standard** — an archetype, a naming/prefix rule, an invariant, a wire schema | `micyte/core/archetypes/**`, `micyte/core/mss/invariants.py`, `docs/contracts/**`, `micyte/tools/_archetypes.lock.json` | `test_contract_pages_are_pinned`, `lock_archetypes.py`, `audit_mss_invariants.py`; a wire id bumps by suffix | archetype lock re-cut + every package that pins it (`lock_packages.py` refuses otherwise) = a release |
| **package** — an app, instrument, tool, extension | `micyte/tools/<package>*.py`, its entry in `micyte/tools/_packages.py`, `_packages.lock.json` | `test_a_changed_package_bumps_its_version`, the package's tests, `install_package` on the e2e-provisioned instance | the package version |
| **surface** — a portal view, a Client Portal tab, a shell asset | `fnd_app/instances/_shared/portal_host/**`, `fnd_app/instances/_shared/runtime/**`, `micyte/state_machine/portal_shell/**`, the shell JS/CSS | unit batch + asset budget + browser smoke | none (deployed from `main`) |
| **network standard** — contract formation, alias, port binding, the published doors | `micyte/channels/**`, `micyte/domains/contracts/**`, `fnd_app/instances/_shared/runtime/contract_*.py`, `instance_client.py`, `package_update_transport.py`, the three network contract pages | e2e over the wire (provisioned instance) + contract pins | schema id by suffix; `micyte.packages.manifest.vN` |
| **infra** — unit, vhost, timers, deploy | `srv-infra/**`, `fnd_app/deploy/**` | `deploy_portal.sh` + `/healthz` | none |

## What the live host is for

Deploy and verify — never develop. Four rules a test holds:

* **No test names a live or host-only path.** The live store is reached through
  `fnd_app/tests/_live_instances` and skipped where it is absent; scratch is `TMPDIR` or
  `tempfile` (never `/tmp`, which is RAM on the host); a sibling checkout is a variable the
  harness sets. The guard ratchets: a file that stops needing its exemption loses it.
* **No test opens the live store write-capable.** A write-capable connect applies the
  journal pragma and the schema DDL to what it opens. A test's own open says
  `read_only=True` or `mode=ro`; a test that reads through the runtime enters
  `_live_instances.read_only_store()`. `fnd_app/tests/conftest.py` installs the guard that
  refuses the rest (`_live_store_guard`), at the connect.
* **No runtime module edits `sys.path`.** What the software needs, it carries
  (`fnd_app/packages/site_core` is the article grammar for that reason).
* **A test that needs a grant writes it** (`fnd_app/tests/_egress_grants_fixture.py`). The
  operator's grant store is the nightly ledger's, not a fixture.

The e2e harness provisions its own instance (`fnd_app/tests/_provisioned_instance`); a
measurement against the live store opens it read-only or takes a `consistent_copy` under
`TMPDIR`.

## Backups and private state

Any file under `private/` is backed up through `stamped_backup_path` before it is written.
A store's copy goes to the store's own `backups/` directory (0700, each copy 0600 through
`backup_authority_store`), and so does an ad hoc one, through the same two functions; a copy
of any other file stays beside it. `prune_mos_backups.py` runs daily and keeps, per location,
the 2 newest copies and every copy younger than 7 days while they fit under 8 GB: a run stays
undoable for a week (the operator's decision 15, 2026-11-04). Nothing is deleted by hand
below that. A store copy for a rehearsal is `VACUUM INTO`, never `copy2` of a WAL store.

## See also

`release_and_versioning.md` (the cut), `05-engineering-standards.md` (layering and the
test strategy), `docs/contracts/mss_engine_invariants.md` (what the doors refuse).
