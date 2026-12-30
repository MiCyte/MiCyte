# micyte/ — the software

**This tree is cut to a PUBLIC repository.** `scripts/publish_micyte.py` exports it to
`MiCyte/MiCyte` under AGPL-3.0; `scripts/release_gate_scan.py` refuses a cut that carries a
private document or a sensitive literal. Write as though a stranger will read it, because one
will.

## What it may and may not reach

    fnd_app  ---->  micyte          allowed
    micyte   --X->  fnd_app         a gate failure

Enforced in both directions by `fnd_app/tests/architecture/test_micyte_fnd_boundary.py`, and
`test_micyte_carries_no_hosting_business.py` keeps FND's commerce out of here. The single
exception is `micyte/adapters/filesystem_datum/__init__.py`, which imports the FND adapter
inside a function and says so. `micyte` must install on a machine that has no FND.

## The shape

    core/           the datum: structures (samras, hops), datum_ops, datum_refs, rules
    domains/        what a thing IS — taxonomy, registrar, agro
    tools/          the workbench tools.  A GADGET is a set of these, declared elsewhere.
                    An INSTRUMENT (`_instruments`) is one drawn across every sandbox:
                    Calendar, Contacts, Devices (every seat, and what it last said).
    channels/       outward-facing session surfaces.  Read-only by construction.
    automation/     condition-triggered writers.  Their runner authorizes the writes.
    ports/          Protocols an adapter fills.  A tool talks to the Protocol, never a vendor.
    adapters/       the fills that ship with the package.  Two carry MPI calls over HTTP:
                    `mpi_http` on one machine (a seat's token, or a call signed with
                    the seat's own key; loopback only) and
                    `mpi_open` for a channel anybody may read (one seat stands for the
                    public; read only; only what its sandbox has offered). `ed25519` is
                    a seat's key and the check of what it signs (the `keys` extra);
                    what is signed is `core/mpi/seat_proof.py`. `manager` keeps its
                    modules' signed calls in a queue and forwards them in order.
                    `hbi` is the head of a wired bus of devices (a Hyphae Bus's
                    principal node): it answers each device from a copy of its home,
                    keeps what changed through a power cut, and passes it to the
                    instance as its own seat's call. Its `wire.py` body and its vectors
                    are MiCyte/Hardware's, carried by `scripts/carry_hbi_reference.py`
                    and never edited here (docs/wiki/94a)
    state_machine/  the portal shell
    engine/         the handle a tool is handed: `configured`, `store`, `identity()`,
                    `directory` — never the store's file, so a core can swap in beneath it.
                    `calls` is the door one MPI call is decided and performed at (who the
                    sender is and what it may do are the HOST's to hand in), and `calls.act`
                    decides a named action (`rename_node`, `create_document`) the same way;
                    `actions` is the table of the named actions a page asks for and the one
                    way each is performed (the verb, and how a posted body becomes its
                    arguments); `provision`
                    makes a store and seats a party in it, begins the tree of an instance
                    that already holds sandboxes, and tells the field registry
                    which sandboxes are numbered as the base is; `write_kernel` is what every
                    write verb does around its own rows: load one sandbox's documents,
                    settle which numbering it speaks (its anchor first, then the registry,
                    asked for the instance the documents were loaded from), recompile its
                    anchor, commit in one transaction, check a typed confirmation;
                    `local_domain.provision` gives a sandbox its tree whole
                    (its glyphs, the tree, the anchor that denotes it), and WHOSE glyph
                    library that is dressed from is the host's to name;
                    `local_domain.write` holds the verbs that edit a tree (its types, its
                    records, its nodes), each handed the store and naming one sandbox;
                    `local_domain.notes` replaces the writing a node holds, whole;
                    `local_domain.system_tree` is the one writer beneath the sandboxes
                    branch of an instance's own tree, where the instance mints and an
                    address is kept for good (`domains/system_tree` reads it);
                    `local_domain.keeping` is how a verb says what its write means for
                    that tree (a sandbox made, named, a version fixed, a document
                    re-keyed), written in the verb's own transaction;
                    `documents.rename` re-keys documents in one pass and proves no hash
                    moved; `documents.write` holds the verbs that put a document on a tree
                    (create one on a slot, hang it on a node, keep a file, give a node its
                    glyph and its writing, name the sandbox, ground a field, pin a source),
                    each handed the store; `registrar` reads what the registrar says of an
                    entry from the store; `marketplace` keeps an app on a tree as an entry
                    (a node, the zip it denotes, a title, a glyph) and reads one back,
                    offers one at an address of the instance's own tree, takes one
                    another instance offers through whatever sends a call for it, and
                    keeps an instance's apps on a shelf (the `apps` group of a tree:
                    list, remove, initialise again, and `discard` deletes an archive
                    nothing uses, which is the one delete here), lists what a
                    sandbox offers, and says what a channel's public seat may read;
                    `apps` is what an app that arrived as a file keeps (record types on
                    its sandbox's tree, named in its declaration), is handed (the records
                    of those types) and may write (three named actions, on its own types)
    ui_contract/    what each panel payload carries to the browser: every container kind,
                    declared once; docs/contracts/ui_payload_contract.md is generated from it
    ui/             the shell a browser runs: its scripts, styles, icons and page (`static/`,
                    `templates/`), and the manifest that loads them.  A host draws its own
                    containers by declaring a `ShellExtension`, never by editing these files.
                    `envelope` and `panels` are what every host answers the shell with;
                    `local_host` serves it over a store with no hosting service (and, with
                    the key `serve` prints, answers its page's actions as the instance), and
                    `instance_page` is its view of the instance's own tree and of every
                    document a sandbox holds, a party's log among them; `themes`
                    is the theme library, every theme a datum document; `lenses` writes
                    the lens declarations into the browser's runner (`v2_portal_lens.js`);
                    `app_frame` draws a front end the host did not write in an
                    opaque-origin frame (never a `ShellExtension`) and makes the writes it
                    declares for it; `app_version` reads the one version file every
                    app carries; `app_archive` is an app's directory as one file (a zip
                    read narrowly: four members at most, nothing in it run); `app_dev`
                    is an app's directory on its developer's machine (made, checked,
                    served from its files, packed), `app_example/` the app it copies,
                    and docs/wiki/85-writing-an-app.md the page a stranger writes one
                    from, held to the code by a test; `policy` is
                    the shell page's Content-Security-Policy, enforced for scripts and
                    reported for the rest; `served` is what a browser is sent for each
                    script and stylesheet (no comments)
    agro/           pure derivations (season windows, stage calendars)
    host.py         what a HOST may use beyond the public modules: one table, each name
                    resolved in its owning module when imported.  A host imports from here,
                    never from a module named `_x` (FND: zero, held by
                    `fnd_app/tests/architecture/test_tools_are_handed_the_engine.py`)
    tests/          THE PUBLIC SUITE — runs in the public checkout, so it may name no live msn

## Three registers, and a wrong one is a TypeError

`tools/_registry.register` refuses anything carrying `routine_id` (that belongs in
`automation`, whose runner authorizes writes) or `channel_id` (that belongs in `channels`,
whose routes are read-only). A taxonomy nothing enforces is a naming convention.

## Changing a tool

Start with `scripts/gadget_scope.py <gadget>`: it resolves the gadget's tool ids to files
through `TOOL_REGISTRY` — not by filename, because `almanac` and `brevat` are ids — and prints
the tests that name them with the capped pytest line to run.

`tests/` is the public suite and it is a ratchet: `test_the_public_suite_holds_every_micyte_only_test.py`
requires a micyte-only test to live here, and `test_the_public_suite_runs_under_the_live_store_guards.py`
requires it to pass without this host.

---

The whole tree: `REPOSITORY_MAP.md` at the repo root. Procedure: `/srv/CLAUDE.md`.
