# 93 — The marketplace

> Status: as-built
>
> [← Overview](00-overview-and-glossary.md) · [All applications](46-the-applications-as-built.md)

This page states what a package is, what installing one does, how the catalogue is published
to micyte.com, and what an instance's Marketplace lists. What an installed package may do is
decided by the port layers in [92](92-ports-as-four-layers.md). It also states how an app
from elsewhere is kept on a tree as an entry, which is built in the package and not yet
offered by any host.

## Packages and extensions

Packages are declared in [`micyte/tools/_packages.py`](../../micyte/tools/_packages.py); they
are not generated from the tool registry. `micyte_packages()` returns them.

| Kind | Ships | Declares | Built with |
|---|---|---|---|
| Package (app) | tools, and the documents they need | — | `build_package()` |
| Extension | no tools | the port it fills (`PortFill`) | `_extension()` |

`build_package()` takes a package's `requires` and `writes` from its tools
(`requirements_for` and `declared_writes` in `micyte/tools/_registry.py`); they are not
restated in the package.

## Installing

`fnd_app/instances/_shared/runtime/package_install_runtime.py`. An install does two things:

1. Writes `tool_exposure`, so the instance shows the package's tools.
2. Provisions what the tools declare they need: the `sources` rows they read and the blank
   documents they hold.

It writes no grant. What a tool may write is decided by `micyte.ports.datum_write_policy`,
which denies when there is no grant.

A tool is offered only when the instance holds the documents its `requires` names, so an
install that skipped step 2 would leave a tool that never appears. `unmet_requirements()`
(`micyte/ports/tool_package/contracts.py`) computes the missing set; the install and the
install preview both call it.

Uninstalling sets exposure to false. It deletes no documents.

## Publishing the catalogue

The website does not import this repository. The catalogue is exported to files:

```
micyte/tools/_packages.py                                  the declaration
  ├─ fnd_app/scripts/export_micyte_package_catalog.py --write
  │    └─ micyte-packages.manifest.json in the site's assets
  │         ├─ gen_gadgets.py (site repo)    → the /gadgets page
  │         └─ stamp_release.py (site repo)  → the release number and repository URL on pages
  └─ fnd_app/scripts/export_micyte_gadget_declarations.py --write
       └─ declarations/<id>-<version>.micytepkg.json in a checkout of MiCyte/Gadgets
            ├─ build_catalogue (Gadgets repo)       → catalogue.json, packages.json
            └─ sync_gadget_catalogue (site repo)    → the copy /gadgets offers for download
```

The portal's `GET /__mss/public/packages` is computed by the same `package_to_dict`, so the
repository, the site and the portal state the same digest for each package. A package's name,
version, summary, tool list and the number of documents it provisions are typed once, in
`_packages.py`. The site shows the number of provisioned documents, not their names.

## An instance's Marketplace

Utilities › Marketplace lists five kinds (`marketplace_pool.py`):

| Kind | What it is | Source | Installing |
|---|---|---|---|
| Web tools | A page on micyte.com that needs no account | `fnd_app/instances/_shared/runtime/web_tools.py` | Not installed; it is a page |
| Apps | A workspace with its own tabs and documents | The catalogue | Into a chosen sandbox, from Install and update |
| Instruments | A view of one kind of thing across every sandbox | Built in | Nothing to install |
| Extensions | Connects apps to an outside service; no screen | The catalogue | From its card |
| Channels | A read-only surface this instance opens to the outside ([91](91-channels.md)) | Built in | Nothing to install |

Each card states what the item does, what it needs, its version, and its source. The page
makes no network request when it is drawn. Three links on a card leave the instance:

- **Open on micyte.com** (web tools). The one web tool is the Almanac (`/tools/almanac`).
  It opens as its own page on micyte.com, in a new tab, so its address can be bookmarked; it
  is never framed here.
- **Preview** (apps with a demo). `https://micyte.com/demo?gadget=<id>` draws the app's own
  payload over made-up data with the portal's renderer. The apps with a demo are listed in
  `fnd_app/instances/_shared/runtime/tool_demos.py`: Quiar, ERP, Almanac, Oveure and Client Portal.
  Enchir has no demo because its subject is a live website.
- **Declaration** (apps and extensions). The package's file in the
  [MiCyte/Gadgets](https://github.com/MiCyte/Gadgets) repository, linked only when the
  repository holds the version shown on the card.

The overlay loads micyte.com in a sandboxed frame with no referrer. The framed page cannot
navigate the portal, and nothing done in a demo reaches an instance.

`export_tool_demos.py --write` writes `web_tools.json` for the site's Access page from the
same `web_tools.py`; `--check` refuses a site copy that differs.

## The package source port

`package_source` is a port type with one operation, `packages.pull`. A pull tells the
catalogue's server that this instance exists and which build it runs.

- **Unbound** (the default): the instance lists its own build's packages
  (`LocalPackageSource`).
- **Bound**: the pull is checked against the binding's actor and the extension's service
  name. A bound, ungranted source is refused.
- The first fill is the `published_catalogue` extension
  (`fnd_app/packages/peripherals/packages/published_catalogue.py`, `PublishedCatalogueSource`).
  It installs no tools and supplies only the catalogue's address.
  `fnd_app/instances/_shared/runtime/package_update_transport.py` performs the fetch,
  authorizes it first, caps the response size and checks every entry's digest before
  caching it.

`tool_package` is not bindable; it is the contract every package satisfies.

## An entry on a tree

A package above is a set of tools the build already holds. An app somebody else wrote is
kept differently: as an **entry**, which is a node of a sandbox's tree and what hangs on it
(`micyte/engine/marketplace.py`).

| An entry's | Is |
|---|---|
| id | The node's label: the app's own id, so one app is one node however often it is published. |
| app | The file the node denotes: the app's zip ([84](84-the-app-frame.md), an app as one file), kept as a binary artifact of the kind `record`. |
| title | That file's title, as a person wrote it. |
| glyph | The drawing the node wears, a glyph of the tree's own glyph branch. |

Nothing here is a new kind of document, so a shelf of apps is a branch of a tree like any
other, and whatever reads a tree reads it.

`publish(store, sandbox_id=..., title=..., blob=..., under=...)` puts an entry beneath the
group `under`. The zip is read first, and bytes that are not an app write nothing. A newer
version lands on the node the app already has: the node then denotes the newer file, and the
older file stays in the store at its own slot, where an address that fixed it still finds
it. Bytes the sandbox already keeps are found by their hash and pointed at, never kept
twice, so the same call made again writes nothing.

`read(store, sandbox_id=..., node=...)` answers the entry: its id, title, glyph, the zip's
bytes and what the zip holds. The bytes are checked against the hash the file was kept
under and read by the archive's own reader before anything is answered. A node that denotes
no file, or a file that is not an app's zip, is not an entry.

### From one instance to another

An entry crosses as any document does, through the call door
([94](94-the-local-network.md)). A kept file is a document, so a call reads it as one: its
size, then its octets a piece a datum (`docs/standards/mpi/frame.md` §2). Nobody writes one
through the door, the instance included.

- `offer(store, sandbox_id=..., node=...)` gives the entry's file an address in the
  instance's own tree: a source of its sandbox and the one version a file has, carrying the
  file's hash. Offering twice mints nothing.
- `fetch(read, at=..., hash=...)` reads the file at that address. `read` is whatever sends
  one call for the taker and returns its answer: the transport is the host's. Nothing the
  giver says is believed. The size is checked before a piece is asked for, every piece
  against its width, the count against the size, and the SHA-256 against the hash the taker
  was told.
- `take(store, read=..., at=..., hash=..., ...)` is fetch and then `publish` into the
  taker's own tree. Bytes that are not the version asked for, or not an app, write nothing.

Who may read at an address is the door's to decide, as for any source: the sender is
seated and the gate grants the source.

### The shelf

The apps an instance uses sit under one group of a sandbox's tree: the child of its objects
branch labelled `apps`. The group is made when the first app is put there
(`publish(..., shelf=True)`, `take(..., shelf=True)`). An app is **initialised** while its
node denotes its archive, which is how publishing and taking leave it.

- `shelf(store, sandbox_id=...)` lists the apps in the tree's order: the node, the id, the
  glyph, and for an initialised app its title, version, slot and hash. A node whose file
  does not read as an app says why and is not initialised.
- `remove(store, sandbox_id=..., app_id=...)` has the app's node let go of its file. The
  node stays where it is, with its id and its glyph, so nothing on the tree is renumbered.
  The file stays in the store at its slot, which the answer names.
- `initialise(store, sandbox_id=..., slot=...)` puts the app kept at that slot on the
  shelf. The file is read and checked first, so a file that is not an app writes nothing.
  An app whose node denotes another version is pointed at this one, and the other stays
  kept. An app that was removed comes back on the node it had, wearing what it wore.
- `uninitialised(store, sandbox_id=...)` finds the kept archives that are on no node: what
  can be put back. It reads every kept record no node denotes, so it is asked when somebody
  wants to put an app back and not for every page.
- `discard(store, sandbox_id=..., slot=...)` deletes the archive kept at that slot, for
  good. It is the one verb here that deletes a file, and it deletes only a file nothing
  uses: one a node denotes is refused (remove the app first), so is one the sandbox offers
  to others, which is kept for as long as it is offered, and so is a record that is not an
  app's archive, which is not the shelf's to delete. The slot stays on the tree with no
  file behind it, so that address is never given to another file and no other file moves.

Whether a removed app's file is kept or deleted is the host's to decide. Kept, it comes
back without another upload. Deleted, it stops counting for whoever keeps the store.

Taking an app the sandbox already keeps asks the giver for nothing. The bytes are found by
the hash the taker was told, read from the store and checked, and put back on the tree. So
an app that was removed is taken again without a call.

### An open channel

A sandbox that offers its apps to anybody is an open channel. Three things make one, and
each is in the words the tree already has.

- **The public is a seat.** The instance seats one party in the channel's sandbox to stand
  for the public (`provision.enrol(store, sandbox=..., title="Public", name="public")`).
  It is on the instance's tree like any other party. Retiring it closes the channel.
- **The open binding** (`micyte/adapters/mpi_open`) answers every request as that seat. It
  asks nobody who they are and believes nobody. A call that is not a `read` is refused
  before the door is asked. A read goes through the call door, and the grants the door is
  handed are `marketplace.open_grants`: read the files the sandbox has offered, and
  nothing else. The sandbox's tree, its documents, the seat's own document, every node and
  every other sandbox are refused, and an answer does not say which of them exist.
- **The catalogue** (`marketplace.catalogue(store, sandbox_id=...)`) is the list the
  channel shows: each offered app's id, title, version and glyph, with the address and the
  hash a taker hands to `take`. It is computed from the shelf and the tree when asked, so
  there is no second record to drift. An app is offered by `offer` and withdrawn by
  retiring the address; a removed app is not listed.

A taker reads through `OpenClient` (`micyte/adapters/mpi_open/client.py`). It carries
nothing of its instance: no token, no cookie, no name. It sends to an `https` address, or
to this machine's own; it follows no redirect, uses no proxy the environment names, and
reads at most a bounded answer. Whoever builds it says what may be sent
(`authorize`). `take(store, read=client.read, at=..., hash=..., shelf=True)` is then the
whole of taking an app from a channel. An entry's glyph crosses as its name: a glyph of
the library every instance has.

How often one address may ask is the host's to limit. Each read of a file re-reads the
file, so a host that serves the open binding to the internet puts a limit in front of it.

This is the package's half and it stands alone. No host serves the open binding yet, so
no app is taken from another instance. A hosting service does keep a shelf for each
account's own apps and draws it on a page ([85](85-writing-an-app.md), putting the file on
an instance). An app that arrived as a zip is drawn in
the frame and handed the records of the types its declaration names
([84](84-the-app-frame.md), an app that arrived as a file); the local host does that for an
app served from its directory ([85](85-writing-an-app.md)), and a hosting service for an
app an account put on its instance's shelf from the file.

`place(store, sandbox_id=..., app_id=...)` answers the app's node on the shelf, making the
group and the node when the tree has none. With `group=` it does the same in another group
of the objects branch, which is how an app's record types are given a node of their own:
the shelf's node denotes the file, and a node that denotes a file takes no children.

## Not built

- **A host that serves the open binding**, and the channel it would be: FND's marketplace,
  its page in Network, and the plus on the Apps page that opens it.
- **A glyph of a channel's own drawing.** An entry's glyph crosses as a name of the shared
  library; a drawing only the giver has is not carried.
- **A page of the package's own that lists a shelf.** A hosting service draws one for an
  account's own apps and calls add and remove; the local host draws none, and no page
  offers "initialise again".
- **Where a taken app says where it came from.** A pin on a tree's sources branch is
  resolved against the documents the store holds, so one that names another instance's
  file would read as missing. It waits for the channel.

- **The catalogue address on the binding.** The address is still read from the
  `gadget_catalogue` configuration key.
- **A GitHub fill** for `package_source`.
- **Installing a package file offline**, and the update check an offline instance would run.
