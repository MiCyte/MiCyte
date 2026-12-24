# 99 — What is not built

> Status: as-built (a list of gaps)
>
> [← Overview](00-overview-and-glossary.md)

This page lists what MiCyte does not do yet, grouped by area. Each item links to the page that
states the built part. When an item is built, it is removed here and described on its page.

## Core and storage

- **One materialization for reading and writing.** Writes go through WORKBOOK-YAML; the
  workbench reads a SQL projection ([10](10-l1-core-engine.md#read-path-and-write-path)).
- **An authority backend other than SQLite** ([20](20-l2-surface-persistence.md)).
- **Shell types defined once.** `shell.py` and `shell_state.py` both define the shell's
  scope, chrome, state and request types ([30](30-l3-shell-runtime-ui.md#known-gaps)).
- **`micyte/state_machine/mediation_surface/`** is an empty package.

## Tools, lenses and hyphae flags

- **Hyphae flags.** The registry type exists and is empty; nothing raises a flag; tool
  eligibility does not read flags; the lens registry's `flag_lens_id` is never passed
  ([60](60-canonical-datum-and-hyphae-flags.md#not-built)).
- **Binding a tool to a hyphae value.** `applies_to_hyphae_value` exists; no tool sets it
  ([80](80-tool-authoring-guide.md#not-built)).
- **A surface for lens toggles.** The toggle API works; no surface mounts its panel
  ([81](81-lens-authoring-guide.md#not-built)).

## Applications

- **Payment capture for ERP.** `commerce_offering` has no filling extension
  ([ERP](46b-brevat.md)).
- **SMS for Oveure.** `sms_provider` has no filling extension ([Oveure](46g-oveure.md)).
- **Scheduled routines.** No routine runs on a schedule; each is run by hand
  ([40](40-tools-and-lenses-asbuilt.md)).

## Network

- **Discovery without a contract**, **resolving a magnet reference on a remote instance**, a
  **key rotation policy**, and **joining from an open channel**
  ([90](90-network-contract-architecture.md#not-built)).
- **Delivery between instances on different machines** has not happened.
- **The local network.** The system tree (an instance's own address tree: the local domain
  of its `system` sandbox), the MSL and MPI (one call for a page, an instance or a device)
  are specified ([the standard](../standards/mpi/README.md)), and they run on one machine: a
  store made by `init` keeps the tree, parties are seated in it, the local host answers
  their calls on the loopback address, and its page draws the tree and each document as
  tables and edits a sandbox's tree with the key `serve` prints
  ([94](94-the-local-network.md)). Not built: a node's writing saved from that page; a call
  that makes a sandbox, a document or a seat; any transport beyond one machine (a wire, a
  radio, another instance); the sandboxes branch for the instances a hosting service runs.
  The library's table is a draft and is not published.
- **Channel app posts**: the four channel types are declared and enforced, but no channel
  records posts of the declared post types (sell and buy orders becoming transactions, feed
  posts), and whether the Subject Network type is kept is undecided
  ([91](91-channels.md#still-a-design)).

## Marketplace

- The catalogue address on the `package_source` binding, a GitHub fill, and offline package
  installation ([93](93-the-marketplace.md#not-built)).

## Accounts and hosting

- Self-serve account creation, the hosted adapters as a catalogue extension, a host setting
  for the registrar, person-level network accounts, and base-plan allowance enforcement
  ([96](96-accounts-and-hosting.md#not-built)).
- **Serving an instance from the published package.** The package has no host; an archive
  loads into a store, not a running instance ([98](98-taking-your-data-with-you.md)).

## Desktop and mobile

- **A desktop application with a local database.** Not built. The design is to run the
  existing portal host on a loopback port inside a desktop shell (pywebview first) with one
  local SQLite store per install. `connect_sqlite()` creates the file and schema on first use,
  so a new install needs no migration step. It depends on the host being distributable, which
  it is not today.
- **Local sync of a hosted instance**, and a **mobile app** ([96](96-accounts-and-hosting.md)).
