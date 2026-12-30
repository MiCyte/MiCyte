# MiCyte — overview and glossary

> Status: as-built (index)

This page states what MiCyte is, lists every wiki page, maps the software's layers to its
packages, and defines the terms the wiki uses. To make something, start at
[the list of pages](#pages), whose first group is that.

## What MiCyte is

MiCyte is software for keeping records and building applications on them. An **instance**
holds its own records at its own address and is the unit of identity on the network.
Applications written and hosted by anyone work with an instance through the same data
standard. Running the software needs no account and no rented service
([96](96-accounts-and-hosting.md)).

Records are **datums**: rows addressed `<layer>-<value_group>-<iteration>`, grouped into
**datum documents**, stored in one per-instance database (**MOS**, Mycelial Ontological
Schema). Primitive datums at `0-0-*` (**rudis**) are the base units; other datums reference
them. A datum's dependency closure gives it a content-derived identity (its **hyphae value**).

## Layers

| Layer | Content | Packages | Page |
|---|---|---|---|
| L1 core | Addresses, the datum engine, MSS identity, SAMRAS and HOPS structures, the WORKBOOK-YAML codec | `micyte/core/datum_semantics/`, `micyte/core/mss/`, `micyte/core/datum_ops/`, `micyte/core/datum_io/`, `micyte/core/structures/` | [10](10-l1-core-engine.md) |
| L2 persistence | The datum store port and its SQLite adapter, canonical document ids | `micyte/ports/datum_store/`, `micyte/adapters/sql/`, `micyte/core/document_naming/` | [20](20-l2-surface-persistence.md) |
| L3 shell | Surfaces, shell state, tool eligibility, the workbench | `micyte/state_machine/portal_shell/`, `micyte/tools/workbench_ui/` | [30](30-l3-shell-runtime-ui.md) |
| Registers | Tools, channels, routines, lenses | `micyte/tools/`, `micyte/channels/`, `micyte/automation/`, `micyte/state_machine/lens/` | [40](40-tools-and-lenses-asbuilt.md) |
| Ports | Seams to outside services | `micyte/ports/`, `micyte/adapters/` | [92](92-ports-as-four-layers.md) |
| Network | Keys, contracts, channels | `micyte/core/crypto/`, `micyte/domains/contracts/`, `micyte/channels/` | [90](90-network-contract-architecture.md) |

The hosting application in `fnd_app/` runs on `micyte/` and is not published
([separation and responsibility](separation_and_responsibility.md)).

## Pages

**Make something** (start here)
- [50 — Make something](50-make-something.md): what a person can make, and where each is made today
- [51 — A tree and a document, from the page](51-a-tree-and-a-document-from-the-page.md)
- [52 — A type of your own, and records of it](52-a-type-of-your-own.md)
- [53 — The standard families: what a value can be](53-the-standard-families.md)
- [45 — The theme library](45-theme-library.md)
- [42 — The glyph library](42-glyph-library.md)
- [81 — Writing a lens](81-lens-authoring-guide.md)
- [41 — Archetypes and viewscopes](41-archetypes-and-viewscopes.md)
- [85 — Writing an app](85-writing-an-app.md)
- [84 — The app frame: a front end that is not the host's](84-the-app-frame.md)
- [80 — Writing a workbench tool](80-tool-authoring-guide.md)
- [82 — Building a sandbox to develop against](82-demo-sandbox-cookbook.md)

**Run it**
- [83 — Running the shell on your own machine](83-running-the-shell-locally.md)
- [94 — The local network: seats, and the call door](94-the-local-network.md)
- [94a — A principal node on a Raspberry Pi 4](94a-a-principal-node-on-a-raspberry-pi.md)
- [96 — Accounts, hosting and access](96-accounts-and-hosting.md)
- [98 — Taking your data with you](98-taking-your-data-with-you.md)

**How it works**
- [60 — Canonical datum identity and hyphae flags](60-canonical-datum-and-hyphae-flags.md)
- [61 — MSS forms and the hyphae payload](61-mss-and-hyphae-form-spec.md)
- [43 — The local domain](43-local-domain-log.md)
- [44 — Project documents](44-project-documents.md)
- [10 — L1 core engine](10-l1-core-engine.md)
- [20 — L2 persistence](20-l2-surface-persistence.md)
- [30 — L3 shell, runtime and UI](30-l3-shell-runtime-ui.md)
- [40 — Tools, channels, routines and lenses](40-tools-and-lenses-asbuilt.md)

**The network**
- [90 — Network and contracts](90-network-contract-architecture.md)
- [91 — Channels](91-channels.md)
- [92 — Ports: type, extension, binding, grant](92-ports-as-four-layers.md)
- [93 — The marketplace](93-the-marketplace.md)
- [95 — Messages and notifications](95-messages-and-notifications.md)

**For contributors**
- [05 — Engineering standards](05-engineering-standards.md)
- [99 — What is not built](99-roadmap.md)
- [README](README.md): purpose and status lines
- [Separation and responsibility](separation_and_responsibility.md): what this repository
  contains and publishes

**Appendix: the apps that ship**

These pages describe apps written by the people who write MiCyte. They are examples of what
the pages above make, and nothing in them is needed to make your own.
- [46 — The apps that ship](46-the-applications-as-built.md): index, installation, app sandboxes
- [Almanac](46a-almanac.md)
- [ERP](46b-brevat.md)
- [Claude](46c-claude.md)
- [Channel Admin](46d-director.md)
- [Enchir](46e-enchir.md)
- [FND Service](46f-fnd-service.md)
- [Oveure](46g-oveure.md)
- [Client Portal](46h-pim.md)
- [CRM](46i-quiar-freelancer.md)

## Glossary

Where this glossary and
[`docs/contracts/portal_vocabulary_glossary.md`](../../docs/contracts/portal_vocabulary_glossary.md)
differ, the contract is canonical.

- **datum** — one row of a datum document: a `datum_address`, a `raw` cell list, and
  references to other datums. Modelled by `AuthoritativeDatumDocumentRow` in
  `micyte/core/datum_documents.py`.
- **datum address** — `<layer>-<value_group>-<iteration>`, for example `0-0-1` or `3-1-4`.
  Parsed by `parse_datum_address` in `micyte/core/datum_semantics/engine.py`. An address is
  local to its document.
- **rudi** — a primitive datum at layer 0, value group 0 (`0-0-*`).
- **hyphae value** — a datum's content-derived identity, computed over its dependency
  closure and the rudi chain `0-0-1 … 0-0-K` (`derive_hyphae_chain` in
  `micyte/core/mss/datum_identity.py`). See [60](60-canonical-datum-and-hyphae-flags.md).
- **hyphae flag** — a registered binding from a hyphae value to a tool or lens. The registry
  exists and is empty ([60](60-canonical-datum-and-hyphae-flags.md)).
- **MSS** — the canonical single-sequence encoding of datums and the version hash computed
  over it. See [61](61-mss-and-hyphae-form-spec.md).
- **hyphae** (payload) — an MSS payload for one focused datum and its dependencies, naming
  its document (`micyte/core/mss/hyphae.py`). The network's citation form.
- **SAMRAS** — the structural model for breadth-first child-count trees: encode, decode,
  address derivation (`micyte/core/structures/samras/`;
  [`docs/contracts/samras_structural_model.md`](../../docs/contracts/samras_structural_model.md)).
- **HOPS** — mixed-radix coordinate decoding for time and place
  (`micyte/core/structures/hops/`).
- **dated event** — a HOPS time stamp and a span in seconds (archetype `dated_event`). The
  stamp's depth is its specificity: a day stamp names a day, a minute stamp a minute. A day
  stamp with a span of 0 is a marker for that day (a birthday); a day stamp with a span of
  86400 also covers the next day; a minute stamp at 00:00 with a span of 86400 is a timed
  event that runs 24 hours. A job document holds one per day or time it is booked for
  (`micyte/tools/_hops_dates.py`: `stamp_at`, `specificity_of`, `event_bounds`).
- **datum document** — a named set of datum rows, stored in MOS. Modelled by
  `AuthoritativeDatumDocument` in `micyte/core/datum_documents.py`.
- **canonical document id** — `lv.<msn>.<sandbox>.<name>.<version_hash>` for sandbox
  documents; `stl.` and `cptr.` ids carry no sandbox (`micyte/core/document_naming/`;
  [`docs/contracts/datum_document_naming_taxonomy.md`](../../docs/contracts/datum_document_naming_taxonomy.md)).
- **msn** — an instance's node address in the registrar's `msn` tree. It must be non-empty
  and contain no `.`.
- **sandbox** — a named group of datum documents inside an instance. The shell focuses one
  sandbox at a time.
- **anchor** — the document in a sandbox that holds the primitive, magnitude, abstraction and
  babelette rows the sandbox's other documents reference ([82](82-demo-sandbox-cookbook.md)).
- **archetype** — the declared shape of a kind of document; a **viewscope** declares how it is
  drawn ([41](41-archetypes-and-viewscopes.md)). Archetype tokens decide which tools a
  document is offered.
- **WORKBOOK-YAML** — a YAML rendering of datum documents used as a transport format, never as
  storage (`micyte/core/datum_io/codec.py`).
- **tool** — a registered object that draws a panel for a selected document
  ([80](80-tool-authoring-guide.md)).
- **lens** — a codec between a datum's stored value and its displayed value
  ([81](81-lens-authoring-guide.md)).
- **channel** — a read-only session surface for callers outside the instance
  ([91](91-channels.md)).
- **routine** — a registered writer that runs when a condition holds
  ([40](40-tools-and-lenses-asbuilt.md)).
- **package / app / extension** — an installable unit declared in `micyte/tools/_packages.py`.
  An app ships tools; an extension fills a port ([93](93-the-marketplace.md)).
- **port** — a seam to an outside service; works when its type, extension, binding and grant
  all hold ([92](92-ports-as-four-layers.md)).
- **contact card** — an instance's registrar entry. Carries `public_signature` (`3-1-17`) and
  `instance_endpoint` (`3-1-18`) ([90](90-network-contract-architecture.md)).
- **contract** — an encrypted relationship between two instances, formed by a signed handshake
  and run on a minted symmetric key ([90](90-network-contract-architecture.md)).
- **magnet reference** — `hy.<msn>.<sandbox>.<document>.<version_hash>.<address>`, a
  reference to one datum in another instance. Resolving one across instances is not built.

## Page conventions

Each page starts with a title, a `> Status:` line (see [README](README.md)) and a link back to
this page. Statements about code name the file they are true of. Something not built is
stated in one line as not built. Rules belong in `docs/contracts/`; pages link to them.
