# The binding store — `private/config.json`

## Status

Canonical (2026-09-17, TASK-2026-09-16-002 P5). Pinned by
`fnd_app/tests/unit/test_config_schema.py`, which holds the e2e harness's config and FND's
live one to `fnd_app/instances/_shared/runtime/private_config_schema.py`.

## Purpose

An instance's `private/config.json` is where its port bindings, grants, namespace claims,
install ledger and hosting posture live — the four layers of `docs/wiki/92-ports-as-four-layers.md`
(type / extension / binding / grant) made durable, plus what the instance has installed
and how it is hosted. The portal parses it at boot. It had no stated shape: on 2026-09-17
FND's held fifteen keys, thirty-odd hand-stamped `.bak` copies sat beside it, and
seventeen scripts each backed it up their own way.

## Keys

| key | holds |
|---|---|
| `msn_id` | the instance's msn |
| `private_key_ref` | `vault://` reference to the signing key (`instance_keys.py`) |
| `installed_packages` | `package_id -> {version, source, archetypes?, installs?}` — the ledger `check_updates` reads; `archetypes` are the library hashes the version was installed against |
| `tool_exposure` | `tool_id -> {enabled}`; absent means enabled (exposure is not authorization) |
| `port_bindings` | one entry per binding: `binding_id`, `port_id`, `adapter_id`, `msn_id`, `sandbox_ids`, `calls` (`{operation, service}` from the extension's declared functions, never typed), `label` |
| `datum_write_grants` | `{actor_id, actions}` — every actor ships denied |
| `external_call_grants` | `{actor_id, binding_ids}` |
| `sandbox_namespaces` | `msn -> {sandbox -> namespace}` — the namespace claims an app install records |
| `hosted` | `hosting_type`, `member_exposed`, `pages`, and `door` (the hosted sign-in) |
| `gadget_catalogue` | `{url, label?}` — the published gadget catalogue (`micyte.packages.manifest.v1`) the Utilities marketplace lists; `url` is https (http only on loopback). Absent: this build's registry |
| `rail_pins` | `msn -> [gadget_id]` — the activity bar's pinned gadgets for each instance (a package's `hub_tool` or an `instrument_id`). **Absent means none pinned**, never a default set; `profile_interface` may not be pinned because the rail's footer already draws it. Written only by `rail_pin_runtime.set_rail_pin` |
| `aliases`, `contracts`, `references`, `request_log`, `resources`, `tools_configuration` | lists the channel, contract, publication and tools programs keep |

A key this table does not name is reported by the validator, not ignored: an unknown key
in the file the host parses at boot is a fact somebody should hear before the boot.

## Rules

* **One writer discipline.** Read-modify-write of the whole file, written through a temp
  file and `os.replace`: a bare `write_text` truncates first, so a read in between parses an
  empty or cut-off file, and a crash between truncate and flush empties the file the host
  boots from. Every writer does this today, and they differ in the mode, owner and group
  the replacement gets:

  | who writes it | through | the replacement gets |
  |---|---|---|
  | an operator script under `fnd_app/scripts` (its `_write_config`) | `atomic_io.atomic_write_text(mode=PRESERVE_OR_UMASK, keep_ownership=True)` | the mode, owner and group the file had; a new file is made as `open()` makes one (0666 less the umask). Held by `fnd_app/tests/architecture/test_a_script_writes_config_json_only_whole.py` |
  | the portal's grant, binding, tool-exposure and rail-pin writes (`grant_write_runtime`, `port_binding_write_runtime`, `tool_exposure_write_runtime`, `rail_pin_runtime`) | `atomic_io.atomic_write_text(mode=KEEP)` | 0600, and the writer's owner and group |
  | the install pairing (`grantor_account_write_runtime.record_install_pairing`) | `tempfile.mkstemp`, then `os.replace` | 0600, and the writer's owner and group |
  | a package install (`package_install_runtime._write_exposure`) | `atomic_io.atomic_write_text(mode=PRESERVE_OR_UMASK, keep_ownership=True)`, as the scripts write it (side-2026-11-03-0158) | the mode, owner and group the file had; a new file is made as `open()` makes one. Until 2026-11-03 it went through one fixed temp name, `config.json.tmp`, and gave the replacement 0666 less the writer's umask and the writer's owner and group |

  So the file's mode follows whichever of the portal's `KEEP` writers and the install
  pairing wrote it last (0600, and the writer's group); a script or a package install keeps
  what it finds. Which mode, owner and group it should have is not settled by this
  contract: it is the operator's open decision 13 (side-2026-11-03-0084), and until it is
  decided no writer changes what it does, but for one: a package install stopped choosing
  a mode (side-2026-11-03-0158), so it no longer takes a 0600 file to 0644 (0664 from a shell).
* **One backup namer.** A script that changes this file backs it up through
  `fnd_app/scripts/_authority_backup.stamped_backup_path` (`config.json`, slug of the act),
  which disambiguates a same-second stamp. Seventeen scripts predate the rule and name
  their backups by hand — debt named in the fix report, retired as each is next touched.
* **Validate before writing.** `private_config_schema.validate(config)` returns every
  problem as a sentence; a writer that would leave the file invalid refuses.
* Grants are not bindings: a binding says an adapter MAY be called; a grant says WHO may
  call it (`92-ports-as-four-layers.md` §4). Neither is written by installing a package.

## The address

A binding is addressed by the pair `(msn_id, sandbox)` — `msn_id` names the instance, each
of `sandbox_ids` a sandbox of THAT instance; `PortBinding.addresses` lists the pairs. The
name alone is not a key: a portal serving several instances will hold several bindings
with the SAME sandbox name — every instance that installs one app names its sandbox after
that app — so the name resolves nothing on its own.

(This paragraph carried a count of one deployment's bindings and the number of clients
they belong to until 2026-10-04. It was a measurement, it was accurate, and it was a
client census on a page the public cut publishes. The RULE is what this page is for;
`fnd_app/scripts/verify_port_binding_addresses.py` is where an operator measures their
own.)

* `msn_id` is required and non-empty — by the contract at read time and by this schema's
  validator before a write.
* `PortBindingSet.for_instance(port, msn_id=, sandbox=)` is the one resolver. `for_port`
  is a listing for operator tables and reverse lookups matched by a credential's msn;
  `for_port(...)[0]` is the cross-tenant read and
  `fnd_app/tests/architecture/test_a_binding_is_resolved_by_its_address.py` refuses it in
  production code.
* A reader given a sandbox name and no instance binds nothing (`pim_overview.seam_state`).
* The verifier exists because this rule arrived after the bindings did
  (`verify_port_binding_addresses.py`). It reports whether every binding on a store
  resolves by its address, which is the question an operator adopting this rule has.

