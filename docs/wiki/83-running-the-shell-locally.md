# 83 — Running the shell on your own machine

> Status: how-to
>
> [← Overview](00-overview-and-glossary.md) · [L3 shell, runtime and UI](30-l3-shell-runtime-ui.md) · [Writing a workbench tool](80-tool-authoring-guide.md)

The shell a hosted portal serves (its page, scripts, stylesheet, icons and container
renderers) ships in the package, in `micyte/ui/`. `micyte.ui.local_host` serves it over a
store on your own disk, with no hosting service and no sign-in. Use it to look at your own
data, or to see a tool you are writing draw in the browser.

## Install and serve

The `ui` extra adds Flask, which the local host needs. MiCyte is not on PyPI yet, so
install the wheel from the
[latest release](https://github.com/MiCyte/MiCyte/releases/latest) with it:

```bash
pip install "./micyte-<version>-py3-none-any.whl[ui]"
python -m micyte.ui serve --db path/to/store.sqlite3
```

The command prints the address, `http://127.0.0.1:6200/`. Options:

- `--db` (required): the SQLite store to open. A missing file is refused before anything serves.
- `--host` (default `127.0.0.1`): the address to bind. The local host signs nobody in, so a wider address shows the store to anyone who can reach the port.
- `--port` (default `6200`): the port.
- `--rail` (default none): comma-separated tool ids that keep a cell on the rail.
- `--door` (default off): also answer the MPI calls of parties seated in the store, on the
  loopback address only ([94](94-the-local-network.md)).

## What it draws

Everything is on the system root's page, `/portal/compendium`:

| Address | Draws |
|---|---|
| `/portal/compendium` | The tools index: every registered tool, each name a link that opens it. Over a store whose `system` sandbox keeps the instance's tree, that tree is drawn above it ([94](94-the-local-network.md#on-the-page)) |
| `?tool=<id>` | That tool's panel in the workbench, with its rail cell lit |
| `?node=<address>` | That node of the instance's tree: a source draws as its document, any other node as the tree beneath it |
| `?sandbox_filter=<name>` | The sandbox a tool reads; the index's links keep it |
| `?msn_filter=<msn>` | The instance a tool reads, for a store that holds more than one |

The rail always holds the index's cell. A tool you open gets a lit cell; `--rail` keeps
others there.

## What it does not do

* **Sign anyone in.** Bind it to the loopback address unless you mean to share the store.
* **Write without the key.** `serve` prints a key that is new each run, and
  `http://localhost:6200/edit` asks the browser for it once (any user name, the key as the
  password). After that the page's own actions are made as the instance: the verbs of a
  sandbox's tree and of the documents on it (`micyte/engine/actions.py`). A page that was
  not given the key draws the same controls, and each write is answered why not. The other
  way anything is written through this host is the call door, which is off unless it is
  asked for: with `--door`, a party seated in the store writes its own document
  ([94](94-the-local-network.md)).
* **Carry a host's extensions.** A hosted portal can add its own containers with a
  `ShellExtension` (`micyte/ui/manifest.py`); the local host adds none, so a panel whose
  container only a host draws says that no renderer is registered.

## How it is built

Two pieces are shared with every host, so the local page draws a tool exactly as a hosted
one does:

| Piece | Module | What a host adds |
|---|---|---|
| The panel loop | `micyte.ui.panels.build_panels(engine, tool_ids, ...)` | `gate` (which tools it runs), `finish` (its last word on a payload), `host_context` (facts a tool cannot reach) |
| The envelope | `micyte.ui.envelope.build_portal_runtime_envelope(...)` | Nothing: every host answers the shell in this frame |

## An app from its directory

`python -m micyte.ui app serve <directory>` serves an app somebody is writing, drawn in the
app frame from the files as they are now, on a store made beside the directory. The whole
of it is [85](85-writing-an-app.md).

A tool is handed the engine (`micyte.engine.Engine`), never the store's file. See
[80](80-tool-authoring-guide.md) for the tool contract and [82](82-demo-sandbox-cookbook.md)
for building a store to develop against.
