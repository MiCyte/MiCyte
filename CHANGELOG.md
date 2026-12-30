# Changelog

MiCyte's releases, newest first. One version, read from `micyte/__init__.py`; the public
repository is tagged `v<version>` and the wheel on its release page is the artifact.
`docs/standards/release_and_versioning.md` is the process; `scripts/publish_micyte.py` is
the cut. A section is added when the version is bumped, not after.

## 0.8.0 — 2026-12-30

A wired bus of devices has a head, a channel can be a tree of taxa, and the parts every
page shares are written once.

### A wired bus of devices
- **A principal node.** `python -m micyte.adapters.hbi` is the head of a Hyphae Bus, the
  wired chain an instance's devices sit on (`MiCyte/Hardware`, `hyphae-bus.md`). It answers
  each device from its own copy of the document that is the device's home, keeps every call
  that changed the copy through a power cut, and passes it on to the instance as its own
  seat's signed call when the instance is there. `init`, `address`, `run`, `waiting`,
  `place`, `retire`, `home`, `aside`, `file` and `show` are what a person does at one, and
  `docs/wiki/94a` is the page to run it from.
- **No board has been built.** The node has been run against the standard's own vectors,
  against boards simulated in memory, and as a process on a wire between two virtual ports
  of one machine. It has not run on a Raspberry Pi or met a real board. It reaches an
  instance on its own machine; an instance a hosting service runs does not take its calls
  yet.

### Channels and the taxonomy
- **A channel can be a tree of taxa.** A tab of kind `taxa` draws the sandbox's own tree in
  the Almanac's browser. A channel whose only tab is `taxa` holds no member and has nothing
  to join: the only profiles it serves are the ones a taxon carries, its name and its
  photograph. A taxon has an address, `<channel address>#taxa:txa=<taxon>`. `docs/wiki/91`.
- **A view stands where taxa can interbreed.** A group whose members can all interbreed is
  marked on the tree, and one view is attached there: its members, and each member that is
  divided into groups of breeds, group by group. `docs/wiki/46a`.
- **A photograph says whose it is.** A taxon's picture carries who made it, the licence it
  is kept under and where it came from, and the page shows them.

### Apps
- **An app's file can be deleted.** `marketplace.discard` deletes an archive nothing uses.
  It refuses one a node denotes, one the sandbox offers to others, and a record that is not
  an app's archive. The slot stays on the tree with no file behind it, so its address is
  never given to another file. Whether removing an app deletes its file is the host's to
  decide; the records the app kept stay either way. `docs/wiki/85` and `93`.

### The shell
- **A kit of shared parts.** A sheet that slides up, a segmented control, a search field, a
  skeleton, a button that must be held, a button that shows its progress, a menu, a switch
  and a strip that stands on a map are each written once, in `kit.css` and
  `v2_portal_kit.js`. A page declares the part and says only where it sits;
  `kit_specimen.html` draws each one.
- **On a phone the Network page is a map with one sheet**, and a graph's names stand off
  its lines.

### The standards
- **A call's integer is one a host can write.** An integer longer than Python writes in
  decimal (4,300 digits unless the host changes it) is refused as malformed, in both
  spellings of a call. Until this release it made a door fail while it wrote the row.

### If you made an app
An app says which engine it is for, and below 1.0 a minor version changes the line: an app
written for 0.7 says `"engine": "0.8"` to open on this release. `app new` writes the line
of the engine that runs it.

## 0.7.2 — 2026-12-26

The base table says what its names say, and a page on how a thing is grounded.

### The standards
- **A thirteenth rudiment: hydrogen.** It stands for matter that vibrates, as the photon
  stands for light. A temperature is now vibrations of hydrogen in a second: a hundredth of
  a kelvin is 208,366,191 of them (*kT/h*, from the exact constants). Until this release a
  temperature rode the same quantity as a whole number, and nothing told the two apart.
- **A moment and a duration are two kinds.** `utc-second` (it was labelled `second`) is a
  place on the UTC line and sits on time's position; `tiu-babel-second` is a length of time
  and sits on time's unit. No address moved, and a row keeps the labels it had, so an
  anchor that says `second` still holds the datum.
- **How a thing is grounded.** `docs/standards/mpi/grounding.md`: the method, seven worked
  cases, temperature with the three ways that were rejected, and what is still open. A row
  of two pairs is read as so much of one thing *with* so much of another; whether that is a
  rate or a substance is read from what the second thing is.
- `docs/standards/mss/vectors/kinds.json` gains the case *things grounded by reasoning*.
  Text and an id in the registrar's tree are unchanged.

### If you made a store with `--draft-base`
The base table is still draft 0, and its hash changed. A store made with `--draft-base`
under 0.7.0 or 0.7.1 names the earlier draft, and this release refuses to read its tree:
"this store was made from another version of the base … make a new one". A store made from
a draft is for trying things out. A store made without `--draft-base` is not affected.

## 0.7.1 — 2026-12-25

The tree editor says what it does, and a first reading of what a datum is.

### The page
- **A name is refused in a sentence.** A name its parent already holds is said to be there
  and the dialog stays open; a name longer than 64 characters is refused, and the box stops
  there. A node is no longer filed under a name cut short without a word.
- **A control that cannot succeed is not drawn.** A document's bin appears only where it
  would delete the document; Attach offers the documents that would be attached and not the
  two a tree reserves; the local host offers no View where there is nowhere to view.
- **A count is what its button finds.** Unassigned counts document slots, as the tree's log
  does, and the filter keeps as many. A record type's table counts records.
- **A record renamed on the tree is renamed in its type's document**, in the same write.
- **The open card follows its node** when the node is moved, and what a delete kept is said
  on the card.
- `docs/wiki/51` and `52` are rewritten against the page as it now is.

### The standards
- **A datum's kind, draft 0.** `docs/standards/mss/kind.md`: what a datum is, read from what
  it refers down to and from no name. `micyte.core.mss.kind` is the reference and
  `vectors/kinds.json` the cases. Nothing in the engine asks it yet; a datum is still
  recognised by its label. The draft is published to be corrected.

### For a contributor
- **The suite passes on the package alone.** 0.7.0 held seven tests that opened the local
  host without asking whether Flask was installed; they failed wherever the `ui` extra was
  not. They skip there now, and this repository's CI runs the suite twice: on the package
  alone, and with the `ui` and `keys` extras.

## 0.7.0 — 2026-12-24

The first release that runs on your own machine as more than a library, and the first that
publishes the standards it is built on.

### On your own machine
- **A local host.** `python -m micyte.ui serve --db <store>` draws the package's own shell
  over a store on one machine, with no hosting service and no sign-in (the `ui` extra adds
  Flask). `init` makes a store: an instance, its own tree and its library. `seats`, `enrol`,
  `card`, `fix` and `themes` do what their names say. `docs/wiki/83` and `94`.
- **The page writes.** `serve` prints a key that is new each run; a browser given it edits a
  sandbox's tree from the page: branches, nodes, types, record types, records, documents,
  files, glyphs and the writing a node holds. `docs/wiki/51` and `52`.
- **The instance keeps its own tree.** Every sandbox, every source it gives and every fixed
  version has an address beneath the instance (`1-4-…`), minted by the instance and kept for
  good, written in the same transaction as the change that caused it.

### The standards
- **MSS is specified.** `docs/standards/mss/` states the v3 document wire and the v4
  transport field by field, with vectors generated from the Python reference and a
  JavaScript decoder held to them. A second implementation conforms when it reads every
  vector and refuses every refusal.
- **MPI, version 0, a draft.** `docs/standards/mpi/`: the system tree, the standard library
  (one base at fixed places, cited by hash), and one call (who, read / write / edit /
  delete, where, what) in JSON and in bits. A reading is 5 to 17 bytes. The local host
  answers calls from parties seated in its store, on the loopback address, with `--door`.
- **A seat proves itself by its own key** (the `keys` extra), or by a token.
- **The hardware tree**, a draft: a device's id is its place in the wiring. Worked out in
  `MiCyte/Hardware`; the reference here reads and writes its ids and route keys.
- **A Rust core for MSS** (`native/`), held to the same vectors.

### Apps
- **An app somebody else writes.** A directory of four files (a script, a stylesheet and
  two JSON files) that brings no code a server runs, keeps its records on the instance's
  own tree, and is drawn in a frame that can reach nothing else.
  `python -m micyte.ui app new my_app` makes a working one; `docs/wiki/85` is the whole of
  it. An app travels as one zip file and is kept on a tree as an entry.
- **Instruments.** Calendar, Contacts and Devices each read across every sandbox an
  instance keeps.
- **An app says which engine it is for.** `app.json` names the engine's `major.minor`, and
  an app written for 0.6 says `"engine": "0.7"` to open on this release. Below 1.0 a minor
  version may change what an app relies on.
- **The word is app.** The page that lists them is Apps; a set of tools that ships together
  is a package. Ids, routes and stylesheet names that say `gadget` keep their spelling.

### The shell
- **Themes are datums.** A theme is a document of fourteen colours in the store's theme
  library; the five that ship are seeds. Secondary text is held to 4.5:1 in every theme.
- **Lenses are declarations.** No class per lens; the browser runs the same declarations
  the engine does.
- **Four pages:** Network, Apps, Home and Profile. Home draws the instance as a graph, one
  level to a press. The phone frame, the Network pages, a channel's views and the Profile
  follow one design.
- **Messages and notifications** between the two parties to a contract, each written into
  its own store.

### The engine
- **The write verbs are the package's.** Editing a tree, putting a document on it, renaming
  in a batch and replacing a node's writing are `micyte.engine` verbs, each handed the store
  and naming one sandbox, each one transaction. A host's routes are doors onto them.
- **One door for a call.** `micyte.engine.calls` decides and performs an MPI call or a
  named action; who the sender is and what it may do are the host's to hand in.
- **The store is a declared port.** Tools ask it no raw SQL.
- **A document that others pin can be edited.** It is versioned by content; a pin need not
  move, and its holder is told an update exists.
- **Every sandbox holds a local domain,** the system sandbox included.

### Documentation
- The wiki leads with what a person can make (`docs/wiki/50`), then how the software works.
  The apps that ship are an appendix.
- `docs/wiki/53` lists the base a new store is made from and says plainly what it does not
  yet express: the base is a draft at version 0, and a value's family is still read from a
  label, not from what the value refers down to.

### Known limits
- A store made by `init` is made from a draft base (`--draft-base`): it is for trying things
  out, and an address in the base may still move.
- The local host draws the workbench, one list of every tool. It does not yet draw the
  Network, Apps, Home and Profile pages a hosted instance has.
- No hosted instance accepts an MPI call, and no transport binding other than the local
  host's HTTP door is specified.

## 0.6.0 — 2026-10-16

### Tools and gadgets
- **Quiar:** each service picked for a job carries **how many** — a "How many" box beside
  every pick, written as the service row's counter (the `nominal` run `job_service`
  always held). Blank is "not counted", never 1. A service both picked and typed on a
  line is one service, not two rows.
- **Quiar canvassing** records a knock on a tree that has both services and outcomes:
  the canvass pane offers outcomes, the job forms offer services.
- **Inbox:** mail attachments and inline images are listed and fetched; the message
  list pages.
- **Brevat** refuses a stock movement that would take a product below zero.

### Network
- The **network map** draws every region it holds and classifies hosts by their own
  tree's vocabulary: the local domain's re-rooted numbering is translated before a
  category is read, so a host no longer reads as "organization" by default.
- The event vocabulary is read from a tree's labelled **subtree heads**, so a tree whose
  roots carry their labels is never read through the pre-migration fallback.
- Every profile cell is decoded for display (`decode_label`), bit-encoded or not.

### Under the hood
- Field markers are read from the field registry (`field_registry.marker`) everywhere a
  literal `rf.3-1-N` stood; the one remaining literal is a reserved field no anchor
  defines yet.
- The email-provider port names attachments in its contract.

## 0.5.0 — 2026-10-11

The first release cut into `MiCyte/MiCyte`, the MiCyte organization's repository
(0.1.0–0.4.1 were carried over from the old one with their history, tags and
byte-identical wheels).

### Network
- An instance **declares** its contact card to its registrar
  (`micyte/domains/registry/card_projection.py`): the card is projected from the
  instance's own `msn_profile` under the numbering in which the profile names itself, and
  a projection that names nobody is refused rather than guessed. A declaration owns only
  the instance's own cells (local domain, website domain, signature, endpoint); a bit-
  encoded cell declares as its text.
- A hosted service reached by **key** (`micyte/adapters/hosted/`): a transport that
  authorizes each call before it sends, a 0600 credential, and site and mail adapters
  built from it, for an instance its host does not run.
- The **payment instrument** port has its first fill shape exercised end to end (the
  fill itself is the host's).

### Tools and gadgets
- PIM: the plan an account is on, its allowance, and the upgrade it can ask for; seven
  declared site operations; a client dashboard read at a glance (facts bare, sheets
  framed, actions as icon buttons).
- Authoring is a gallery of versions; Contacts reveals each recipient on a per-row
  toggle; the newsletter's dispatch history has its own locked writer.
- Brevat: a stock movement out of more than is on hand is refused.
- The desk rail draws exactly what the Gadgets gallery sanctions; every gadget has a door.
- Port bindings are resolved by their instance's address, never by the first match on a
  port; the declared seam is the seam that runs.

### Docs
- Every relative link in the repository's Markdown resolves (41 were dead), pinned by
  `test_every_relative_doc_link_resolves`; the contracts and standards indexes list every
  page; the roadmap and the accounts ledger say what is built as of this release.

## 0.4.1 — 2026-09-30

- The public suite passes in the public repository. 0.4.0's cut shipped five tests that
  load a script (`scripts/mint_archetype_sandbox.py`, which carries a live address) or an
  asset (the portal's built sprite) the cut does not carry, and the public repository's
  first CI run failed on collection. Those tests are FND's (the ratchet now says so: a
  test that reaches a script or a path the cut does not ship is not public), and
  `scripts/publish_micyte.py` runs `micyte/tests` inside the export before it builds the
  wheel, so the release gate refuses a cut whose suite would not pass where it is
  published.
- The class library and the viewscopes keep their families. 0.4.0's readdress moved 63
  `kind_*` and `viewscope_*` documents with the archetypes, and their readers — which
  select rows BY FAMILY (header 4-1, members 4-2, slots 4-3; container 4-1, slots 4-2),
  as their modules say — went blind: every viewscope pane drew zero groups and the
  calendar found zero logs, while the archetype registry parsed identically. The library
  was restored from the pre-window backup and readdressed again under one rule,
  `datum_ops.positional_grammars`: a document a positional reader owns is not held to I7.
  The readdress refuses such a document whatever its flags say, the audit reports it
  apart instead of as a finding, and the lock is re-cut — the 57 archetypes keep 0.4.0's
  hashes (the packages' pins are unchanged), the 63 owned documents return to theirs.
  No engine change.

## 0.4.0 — 2026-09-30

- The archetype library keeps the arity convention: its 100 documents' 234 positional
  rows moved to the families their pair counts name, with every citation carried
  (47 rewritten, cascade depth 3). An archetype's id is its content hash, so every one of
  the 101 that moved is a new hash — the lock is re-cut and the four packages that pin
  them bump with it: quiar 2.4.0, brevat 1.3.0, grantor 0.3.0, oveure 1.3.0. The live
  audit reads I6 0 · I7 0 · I8 0 for the first time; the 24 I10 titles are the operator's.

### Engine
- The store's REPLACE door judges what changed (`check_replaced_rows`): I6, I9, I10 on
  every row that is new or whose bytes changed; I7 on those when the prior keeps the
  convention; I8 as "a family may not gain a hole where no row was" — a compaction and a
  readdress pass, a delete's hole is admitted, a skip is refused at the first new hole.
  It judged nothing before (`docs/contracts/mss_engine_invariants.md`).
- A raw row `[[address, …], [title]]` is read as a row, not as an `(address, raw)` pair;
  `arity_convention_holds` answers over raw rows.
- A local-domain definition row's family is its arity — every pair, extras included —
  and its references come before its extras, where `trailing_refs` reads; readers find a
  definition row by shape (`local_domain.is_definition_row`), on any marker, in any family.
- `row_address.next_row_address` is how a writer mints an address; a row whose edit
  changes its shape moves to the family its new arity names and the writer says where.

### Gadgets
- `/healthz` reports `packages`: the install ledger against this build's catalogue.
- The four packages above bump for the re-pinned archetypes; every other package's
  declaration is unchanged.

### The repository
- The public suite: `micyte/tests` — 64 tests that exercise `micyte.*` alone — ships with
  the cut, and the cut writes the public repository's own CI workflow.
- `docs/standards/development_process.md`: how a change lands (worktree, focus-named
  branch, the gate, PR, the tests workflow, merge, the gated deploy) and the focus registry.

## 0.3.0 — 2026-09-27

- The FND store's document ids carry the hash of each document's stored MSS bitstream
  (`mos.mss_binary_v4`); the engine mints under the policy token and the doors refuse any
  other. The archetype lock is re-cut against the flipped library, and the packages that
  pin archetypes bump with it: quiar 2.3.0, brevat 1.2.0, grantor 0.2.0, oveure 1.2.0.

### Engine
- `micyte/core/mss/invariants.py`: ten named invariants (`docs/contracts/mss_engine_invariants.md`);
  the codec's five wire-level refusals have one home, and the store's two write doors refuse
  the five document-level ones — head names its address, arity names the family (for a
  document that keeps the convention), one past the family's highest, archetype coverage
  when the writer names one, a 64-character title — every refusal reported at once.
- `micyte/core/mss/transform.py`: the manipulation primitives as set operations — sibling
  detection by material binary difference, set transform by range copy / delete / create
  with address shift, re-denotation to another value group, and the repairs (`reindex_heads`,
  `compact`, `readdress`) — refused whole when a result would introduce a violation.
- Archetype runs may bind a PARENT radix (`Run.parent`); the row shape carries each field's
  backing radix when the anchor is supplied.
- The binary MSS identity (`mos.mss_binary_v3`) is dual-written beside the JSON one on every
  write (`datum_document_binary`), with the references the closure could not carry counted.
- `micyte/domains/registry/minting.py` mints a row one past its FAMILY's highest, not the
  document's.

### Gadgets
- A document requirement pins the archetype hash it was built against
  (`micyte/tools/_archetypes.lock.json`); `unmet_requirements` reports a mismatch with both
  hashes and `compatibility` names it; installing an incompatible package is refused before
  anything is written; `check_updates` and `update_package` are new.
- `micyte/tools/_packages.lock.json`: a package whose declarations change bumps its version.

### Datum
- Four canonical id prefixes: `lv.`, `stl.`, `cptr.`, `art.` — the naming contract is pinned
  to the code by a test.
- `payment_instrument`: a processor-agnostic outbound port (vault / describe / charge /
  detach); no operation takes a card number.

### Readers and the ground (2026-09-25)
- Twenty-five whole-catalog readers take the index, one document, or one sandbox;
  `read_documents_by_sandbox` is remembered per store version under the catalog's rule and
  forgotten by every door; the palette names each instance that holds a shared sandbox name.
- The network map's boundary polygons are a versioned asset (`GET /portal/api/network/ground?v=<hash>`,
  immutable for the version asked for, gzipped once at publish): the network POST fell from
  3.08 MB to 50 KB and the browser draws the ground from its cache on every later visit.
- The worker's warm renders each PIM-paired client's landing after the operator's; the typed
  leaflet index's fingerprint counts directory entries, so a same-tick write is seen.

### Gadgets over the network (2026-09-25)
- `micyte/tools/_packages_manifest.py`: a publisher's catalogue as a hashed manifest — every
  package's whole declaration beside the digest the lock pins (one definition; the lock
  script imports it); the reader rebuilds the port's dataclasses, refuses an entry that does
  not hash to its digest, and marks what it returns official. `GET /__mss/public/packages`
  serves the running build's catalogue; an instance pulls it under its instance-network grant
  (`POST /portal/api/v2/packages/pull`), and `install_status`/`check_updates` judge the ledger
  against the official source when one was pulled (`offered_by`, `in_this_build`).
- A base account's grantee and instance are minted as occupants of the client's house through
  the registry's own minter (`mint_base_account_addresses`; `onboard_base_account.py --mint-under`).

### The I7 conversion (2026-09-26)
- `fnd_app/scripts/readdress_documents.py`: the repair's readdress transforms handed to the
  flip's cascade, so every citing magnet follows the new hash AND the moved row address; the
  flip's `compute` takes `transforms=`, its `verify` counts magnets by hash and by row. `readdress`
  places a second mover into a non-empty family one past the greater of the family's highest
  and the highest placed (it added them).
- The event vocabulary is found in the tree by label (`micyte/core/datum_ops/event_vocabulary.py`),
  with the legacy ordinals as the fallback.

### Store
- The catalog is READ FROM THE PER-DOCUMENT TABLES (`documents` ⋈ `datum_document_semantics`
  ⋈ the new `datum_document_provenance`), never from the 138 MB snapshot blob: measured on
  the live store, the tables hold every row the blob holds, the same metadata, the documents
  the blob never did, and the append the blob path was silently dropping. The blob is kept,
  unread, as the rollback copy; the index is projected from the tables and keyed for
  freshness on their newest write. `store_authoritative_catalog` now indexes what it
  stores; a re-keyed document keeps its place in the catalog; every door records a
  document's provenance (naming and the anchor context it was written with) beside its
  index row, healed once from the blob for an older store. `fnd_app/scripts/verify_catalog_parity.py`
  compares the two readers on any store, read-only.

### Portal host
- The gunicorn master no longer preloads the app or warms the datum-workbench projection
  (`_warm_system_workbench_projection` removed): on a 3.87 GB host the preloaded master held
  736 MB, swapped, for a surface nobody renders. `gunicorn_hooks.post_worker_init` warms the
  landing surface in the worker instead (`PORTAL_WARM_ON_BOOT=0` disables). The unit drops
  `--preload` and `--max-requests`.
- Leaflet adapters read YAML through `CSafeLoader` when libyaml is present
  (`fnd_app/packages/adapters/filesystem/_yaml.py`): a 900 KB analytics month parses in
  0.45 s instead of 3.3 s. `AnalyticsLeafletStore.load_month` remembers a parsed month by
  the file's `(path, mtime, size)` and hands back a copy; the writer reads the file.
- `instance_account.storage_facts` is remembered per store identity for five minutes.
- Read-only analytics readers (the rollup, the visitor log) borrow the cached month
  (`load_month(copy=False)`) instead of copying it; the writer still reads the file.
- `resource_types.build_type_leaflet_index` is remembered per pool state (the scanned
  directories' mtimes, sixty seconds at most): `resource_facts` asked for it once per type
  per render.
- The worker's warm logs through `gunicorn.error`, so `portal_warm_done` reaches the journal.
- The operator's hot tabs stop parsing the whole-tenant catalog blob: `read_sandbox_catalog`
  gains a `sandbox=` door that reads ONE sandbox through `read_documents_by_sandbox` and
  remembers it per store version; the network map and the profile's registrar face read
  `registrar` through it. The network base is remembered per (store, sandbox, day);
  `directory._gazetteer` labels are remembered by document id; `read_instance_catalog` is
  remembered per store version; the Peripherals tab remembers each domain's AWS status for
  sixty seconds and says when it read it; `for-sandbox` refuses a blank `sandbox_id`.
- `_node_names.build_name_index` folds the shared sandboxes (`registrar`, `taxonomy`) once per
  store version and merges them from memory for every later asker: a cold profile render
  folded the registrar twice, two thirds of its 11.6 s.
- Analytics events are JOURNALED, not buffered: `AnalyticsLeafletStore.append_event` writes
  one JSON line under the month's lock the moment an event arrives (durable before the
  response), and the month leaflet is folded from the journal once a minute
  (`AnalyticsIngestBuffer.rollup`, the same merge `ingest_batch` uses; a worker folds any
  leftover journal as it boots). Leaflets are dumped through `CSafeDumper`, byte-identical
  to `safe_dump` and four times faster. Before: events sat in memory up to 25 or 8 s, every
  flush parsed and re-dumped the whole month (2.8 s at 956 KB), and a killed worker lost
  its buffer.

## 0.2.0 — 2026-08-24

- First public cut with the `micyte/` package extracted from FND's tree (2026-07-16) and
  renamed throughout; AGPL-3.0; Python 3.13; wheel on the release page, not on PyPI.

## 0.1.0 — 2026-07-16

- The extraction: `micyte/` becomes an installable package; FND grantee services are its
  first consumer.
