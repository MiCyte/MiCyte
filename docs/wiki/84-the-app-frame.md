# 84 — The app frame: a front end that is not the host's

> Status: as-built (2026-11-26)
>
> [← Overview](00-overview-and-glossary.md) · [L3 shell, runtime and UI](30-l3-shell-runtime-ui.md) · [Running the shell on your own machine](83-running-the-shell-locally.md) · [Writing an app](85-writing-an-app.md)

The shell draws a panel with the renderer registered for its container. A host's own renderers
load into the shell's page as a `ShellExtension` and can do anything the page can: read the
signed-in person's data, call every route, change any part of the page. That is right for code
the host wrote. It is wrong for a front end anyone else wrote.

Such a front end is a **framed extension** (`micyte/ui/app_frame.py`). The shell draws each
container it claims in an app frame and never loads its script into the page.

This page is the frame as a host sees it. Somebody writing an app reads
[85](85-writing-an-app.md), which is complete on its own.

## What the frame is

- **An `<iframe sandbox="allow-scripts">`.** It never has `allow-same-origin`, so its origin is
  opaque. It has no cookie and no storage, and it cannot reach the shell's page or make a
  request as the person.
- **A frame document the host serves** at `/portal/app-frame/<extension_id>`, with its own policy:
  - `default-src 'none'` and `connect-src 'none'`: the frame makes no request at all, so an app
    draws only from what it is handed;
  - scripts and styles only under a nonce minted for that response;
  - `frame-ancestors 'self'`, so no other site can frame it;
  - `sandbox allow-scripts`, so the document is still sandboxed if someone opens its address
    directly.
- **Scripts inline, not files.** The frame document carries the bridge and the app's script
  inline. A file would not load: a request the opaque frame makes is cross-site, so it carries
  no session cookie, and a host behind a sign-in proxy would answer it with the sign-in page.
  A script containing `</script` is refused, because it would end its own tag.

## The bridge

The frame and the shell talk over `postMessage` (`micyte/ui/static/v2_portal_app_bridge.js`).
The same file is both halves: the frame inlines it, and the shell loads it as the `app_bridge`
module the first time a framed container is drawn. Each side reads only messages whose
`event.source` is the other. These are the only verbs:

| From | Verb | Carries | What happens |
|---|---|---|---|
| frame | `ready` | nothing | The shell answers with `payload`. |
| shell | `payload` | The panel payload the server built for the tool. | The app's renderer for `payload.container` draws it into `#app`. |
| frame | `resize` | Its height. | The frame is resized, up to 4000 px. |
| frame | `open` | A path. | The shell moves to that page only if it is one of the shell's own pages: same origin, under `/portal/`, and not its API, its static files or another app's frame. |
| frame | `write` | A write route the app declares (`notes/save_note`) and a body. | The shell makes the request for the app (below). |
| shell | `written` | `ok`, the HTTP status and the host's answer. | `MyCiteApp.write(...)`'s promise settles with it. |

## Writing

An app writes within what the instance configured it for (the operator, 2026-11-26: "apps
should be able to write, apps are configured for use of; ports ... sandboxes, etc."). The frame
still makes no request itself. It asks, and the shell makes the request:

1. The app calls `MyCiteApp.write("notes/save_note", {sandbox_id: ..., ...})`.
2. The shell sends it only if the extension declares that route in `writes`, to
   `/portal/api/v2/notes/save_note`, marked with the header `X-MyCite-App: <extension_id>`.
   Anything else is answered as refused without a request.
3. The host refuses a marked write unless all four of these hold:
   - the extension declares the route;
   - the sandbox is one the instance installed the app's package on (its install records);
   - the action is declared by one of that package's own tools, the writes the operator was
     shown before installing it;
   - the person signed in may make that write themselves (the host's ordinary write gate).
4. A marked request reaches only a route that passes the host's write gate. Every other route,
   and any route added later that has not been judged, refuses it before it runs.

So an app never writes more than the person using it could, nor anywhere the instance did not
configure it for. The app's manifest says what it would like; the instance's configuration says
what it may. A frame can still carry away what it is handed, or what a write returns, by
navigating itself somewhere else, so a payload holds only what the tool declared it reads
(`ToolRequirement`).

A framed extension may not claim a container kind the package or a host declares
(`build_shell_asset_manifest` refuses it). Claiming one would route that kind's payloads,
which were built for the page, into the frame. A renderer in the page also wins over a framed
claim.

## The version file

Every framed app carries one version file, `app.json`, beside its script
(`micyte/ui/app_version.py`):

```json
{
  "schema": "micyte.app.v1",
  "app_id": "board_app",
  "version": "1.2.0",
  "archetypes": {"natural_entity": "<the archetype document's hash>"},
  "archetype_library": "<library_digest of the library it was built against>",
  "ui_surface": "mycite.v2.portal.runtime.envelope.v1",
  "engine": "0.7"
}
```

| Field | What the host does with it |
|---|---|
| `archetypes` | Each archetype the app reads or writes, pinned by the content hash its document's id carries. The app is refused where one differs or is missing. A change to an archetype it never touches does not stop it, because the datum-document resources are what change most often. |
| `archetype_library` | One hash for the whole library (`library_digest`). A notice that a newer library exists, never a refusal. |
| `ui_surface` | The shell contract the app is made for. It is refused by a host that does not serve that surface. |
| `engine` | The engine's `major.minor`. Below 1.0 a minor version may break an app, so an app built for 0.7 opens on any 0.7.x and on nothing else. |

A host serves the frame only when the file is readable and nothing it pins differs. Otherwise
the frame address answers 409 and names each difference in place of the app.

## An app as one file

An app's directory can be kept and carried as one file, a zip (`micyte/ui/app_archive.py`).
It holds exactly what the frame can use, under flat names:

| Member | What it is |
|---|---|
| `app.json` | The version file above, as it is. |
| `declaration.json` | What the frame needs: the containers, the script, the stylesheet, the writes. |
| one `.js` | The script the declaration names. |
| one `.css` | The stylesheet it names, when it names one. |

```json
{
  "schema": "micyte.app.declaration.v1",
  "app_id": "board_app",
  "summary": "One sentence a person reads before taking the app.",
  "containers": ["board_columns"],
  "script": "board.js",
  "stylesheet": "board.css",
  "writes": ["app/create_instance"],
  "records": [{"type": "board_app_card", "fields": ["title*", "column | Column"]}]
}
```

`records` are the record types the app keeps, and `writes` the writes it makes on them. An
app that arrives as a file brings no code a server runs, so what it keeps is said in data:
see [An app that arrived as a file](#an-app-that-arrived-as-a-file).

`pack(directory)` writes the zip, and the same directory packs to the same bytes whenever it
is packed, so a version of an app is known by the hash of its file. `read_archive(bytes)`
answers what a zip holds or refuses it, `unpack(bytes, directory)` writes the members into a
directory of their own, and `framed(directory, title=...)` builds the `FramedExtension` the
frame draws. The declaration carries no title and no glyph: those belong to the entry that
keeps the app ([93](93-the-marketplace.md)).

The reader is narrow on purpose. The frame makes no request, so it can load nothing but the
two files it is handed inline; anything more in a zip is unused or a mistake. Each of these
is refused by name: a zip over 1 MiB; more than four members; a name that is not flat
lower-case `.json`, `.js` or `.css` (so no folder, no `..`, no absolute path); a name that
appears twice; an encrypted member, a link, or a compression other than stored or deflate; a
member over 2 MiB, by what it says or by what it holds; a member that is not the length it
says; a member the declaration does not name; a declaration the frame itself would refuse;
a script or stylesheet that is not UTF-8 or that holds its own closing tag.

**Nothing in an archive is run.** The bytes are measured, parsed as JSON and as text, and
written to files; the script is only ever sent to a browser, inside the frame. The modules
that touch an archive's bytes import nothing that could run them, which
`micyte/tests/unit/test_an_app_is_one_file_read_narrowly.py` holds by reading their imports.
A write an app declares is still judged by the host's write gate, as above: declaring is not
approving.


## An app that arrived as a file

`micyte/engine/apps.py`. A framed extension a host declares in its own code is fed by one of
the host's tools and writes through the host's routes. An app that arrived as a file has
neither, so three things are said for it once, for every host.

- **What it keeps.** Each record type its declaration names is made on the tree of the
  sandbox the app is opened on, beneath a node of the app's own: the child of the tree's
  `app_records` group labelled with the app's id. That is not the node its file hangs on
  (the one of that label on the shelf, [93](93-the-marketplace.md)): a node that denotes
  a file is a leaf. They are the record types `define_record_type` has always made,
  declared in data. `initialise(store, sandbox_id=..., app_id=..., records=...)`
  makes what is missing and, said again, writes nothing. A type of that name with other
  fields is refused, and so is one that hangs on another part of the tree.
- **What it is handed.** `handed(...)` builds the payload (`micyte.app.payload.v1`): the
  app, the sandbox, and for each declared type its node, its fields and its records. It
  reads from the app's node down and nothing else of the sandbox or the instance.
  `micyte.ui.panels.build_panels(apps=...)` is how a host answers an id that is no tool of
  the package with it.
- **What it may write.** `create_instance`, `save_instance` and `delete_instance`, filed
  under one family, `app/<action>`. `write_refusal(...)` is the app's half: the app
  declares the write, the write names the sandbox the HOST opened the app on, and the
  record is of a type the app keeps. Whether the person may make the write is still the
  host's gate, after this and never instead of it.

The local host does all three for an app served from its directory
(`python -m micyte.ui app serve`, `micyte/ui/app_dev.py`): it frames the files as they are
when asked for, and makes the app's writes for a browser that holds the key. A hosting
service does them for an app an account put on its own instance from the packed file; how
it takes the file, who may add one and how many it keeps are that host's to say.

A host that forwards only some of its paths to a client's door serves its frames where
that door reaches (`build_shell_asset_manifest(framed=..., frame_route=...)`), and the
shell's client spelling of a write carries the `app` family beside the others
(`micyte/ui/static/portal.js`).

A record field keeps 64 plain characters (`micyte/core/datum_ops/record_spec.py`,
`value_refusal`). Until 2026-12-19 a longer value or an accented letter was not refused:
the encoder raised and the write was answered a failure with no sentence in it.

## Writing one as a host

```python
from micyte.ui.app_frame import FramedExtension

board = FramedExtension(
    extension_id="board_app",          # [a-z][a-z0-9_]*
    label="Board",
    containers=("board",),              # kinds nothing else declares
    directory="path/to/board_app",
    script="board.js",                 # beside its app.json
    stylesheet="board.css",            # optional
    package_id="boards",               # the package the instance installs it with
    writes=("notes/save_note",),       # the write routes it uses, if any
)
```

```js
// board.js: runs in the frame, after the bridge.
MyCiteApp.register("board", function (payload, mount) {
  mount.textContent = payload.title;
  // MyCiteApp.open("/portal/network") asks the shell to move to one of its pages.
  // MyCiteApp.write("notes/save_note", {...}).then(function (r) { ... r.ok ... });
});
```

A host lists its framed extensions in one place: `create_local_app(..., framed=(board,))` on
the local host, and `HOST_FRAMED_EXTENSIONS` on FND's portal (none yet). A tool that emits a
payload with `container: "board"` is then drawn in the frame.

## The shell page's own policy

The shell page goes out with two policies (`micyte/ui/policy.py`), and every host sends them
with the page and with nothing else.

**Enforced** (`Content-Security-Policy`, since 2026-11-26). The browser refuses:

- every script that is not one of the page's own files;
- every inline script, inline event handler and `eval`;
- plugins, and a `<base>` pointing elsewhere.

Styles may come from the page's own origin or be inline. The operator decided to enforce this
once a client's own pages showed no reports, and they show none: FND's operator surfaces, the
local host, and a client's Client Portal and profile pages through their own door
(`fnd_app/tests/e2e/test_the_shell_policy_violations_only_fall.py`).

A browser run cannot see every handler: an `onerror` written into a picture's markup runs only
when that picture fails to load. So the shell's scripts are also read
(`micyte/tests/unit/test_the_shell_writes_no_inline_handler.py`), and none writes an inline
handler, runs a string as script, or links to `javascript:`. A picture that fails to load is
hidden by one listener in `v2_portal_workbench_renderers.js` (`<img data-hide-broken>`), which micyte.com's demos load too.

**Reported only** (`Content-Security-Policy-Report-Only`). Everything above, plus what the page
may fetch, frame or post to, and Trusted Types, which would refuse a string handed to an HTML
sink. The shell still hands HTML strings to `innerHTML` in many places, so enforcing Trusted
Types would blank the page. Frames may come from any https origin.

The page runs no inline script. What the old inline block set on `window` (the palette's tool
seed and whether it may ask for more) is now a JSON block, `#v2-portal-menubar`, which the
palette reads.

The violations test counts what the browser reports, by distinct place:

- **Against the shipped policies,** on FND's operator surfaces, on the local host and on a
  client's own pages. The ceiling is zero.
- **Against Trusted Types.** The ceiling is the number of places the package shell hands a
  string to an HTML sink.

Both ceilings may fall, never rise. No endpoint collects reports: an unauthenticated POST sink
would be a surface of its own.

## Adapters are imported only from the build

A third party's package reaches the server through another door too. A port's fill names the
class the host imports (`PortFill.adapter_id`), and a package installed from a fetched catalogue
is a source the build did not write. `port_adapters.adapter_class` refuses any path outside the
build's adapter packages (`ADAPTER_ROOTS`) *before* importing it, because importing a module
runs it. The package source's loader goes through the same check.
`fnd_app/tests/unit/test_an_adapter_is_imported_only_from_the_build.py` proves that a refused
path is never imported.
