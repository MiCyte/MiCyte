# 85 — Writing an app

> Status: how-to (2026-12-19)
>
> [← Overview](00-overview-and-glossary.md) · [The app frame](84-the-app-frame.md) · [The marketplace](93-the-marketplace.md) · [Running the shell on your own machine](83-running-the-shell-locally.md)

This page is for somebody writing an app for MiCyte who is not writing MiCyte, and for an
assistant helping them. It is meant to be enough on its own: every file, field, verb and
command an app uses is here, and a test in the package's source tree reads this page
against the code (`micyte/tests/unit/test_the_app_guide_says_what_the_code_does.py`; it is
not in the installed wheel), so what it says is what the package does.

## What an app is

An app is a directory of four files. Packed, it is one zip, and that file is the app.

| File | What it is |
|---|---|
| `app.json` | The version file: which app, which version, which engine it was written for. |
| `declaration.json` | What the app draws, what it keeps and what it writes. |
| one `.js` | The front end. It runs in a browser, in a frame, and nowhere else. |
| one `.css` | Its stylesheet. Optional. |

Three things follow from that, and they are the whole model.

- **An app brings no code a server runs.** There is no back end to write and none is
  possible. A host reads the two JSON files, and sends the script and the stylesheet to a
  browser.
- **What an app keeps is records.** The declaration names record types, each a name and a
  list of fields. The instance makes those types on the tree of the sandbox the app is
  opened on. The app is handed the records of its own types and may add, change and delete
  them.
- **The front end is drawn in a frame that can reach nothing.** It makes no network
  request, has no cookie and no storage, and cannot touch the page around it. Everything it
  knows is handed to it, and everything it changes it asks the page to do.

An app made this way runs unchanged on your own machine and on an instance a hosting
service keeps, because neither has to trust it.

## Start here

You need Python 3.13 or later and the package with its page. MiCyte is not on PyPI yet:
download the wheel from the [latest release](https://github.com/MiCyte/MiCyte/releases/latest)
and install the file with its `ui` extra.

```sh
pip install "./micyte-<version>-py3-none-any.whl[ui]"
```

```sh
python -m micyte.ui app new fab_jobs        # a working app in ./fab_jobs
python -m micyte.ui app check fab_jobs      # everything a host would refuse of it
python -m micyte.ui app serve fab_jobs      # draw it, on a store made beside it
python -m micyte.ui app payload fab_jobs    # print what its frame is handed
python -m micyte.ui app pack fab_jobs       # write fab_jobs-0.1.0.zip, the app
```

`app new` copies the package's example (`micyte/ui/app_example/`): a list of jobs you can
add to, change and delete from. Change it into your app. Run `app check` after every
change; it exits 0 only when a host would open the directory. It names the first thing
wrong with each file, so mend that and run it again until it exits 0.

`app serve` and `app payload` both make the store beside the directory and the app's
record types on it, the first time they are run. `app check` and `app pack` write nothing
but the packed file.

## app.json

```json
{
  "schema": "micyte.app.v1",
  "app_id": "fab_jobs",
  "version": "0.1.0",
  "archetypes": {},
  "archetype_library": "",
  "ui_surface": "mycite.v2.portal.runtime.envelope.v1",
  "engine": "0.8"
}
```

| Field | Rule |
|---|---|
| `schema` | Exactly `micyte.app.v1`. |
| `app_id` | Lower-case words joined by single underscores, 64 characters at most. The same in both JSON files. |
| `version` | Yours. Any text; `app pack` puts it in the file's name. |
| `archetypes`, `archetype_library` | Leave them empty. An app that keeps records pins no archetype. |
| `ui_surface` | Exactly the value above. |
| `engine` | The `major.minor` of the MiCyte you wrote it for. A host of another `major.minor` refuses the app and says so. `app new` writes the one you have installed. |

## declaration.json

```json
{
  "schema": "micyte.app.declaration.v1",
  "app_id": "fab_jobs",
  "title": "Fab jobs",
  "summary": "A list of jobs: add one, change its status, delete it.",
  "containers": ["fab_jobs"],
  "script": "app.js",
  "stylesheet": "app.css",
  "writes": ["app/create_instance", "app/save_instance", "app/delete_instance"],
  "records": [
    {"type": "fab_jobs_job", "fields": ["title* | Job", "machine | Machine", "status | Status"]}
  ]
}
```

| Field | Rule |
|---|---|
| `schema` | Exactly `micyte.app.declaration.v1`. |
| `app_id` | As in `app.json`. |
| `title` | What the app is called where it is listed and at the head of its page: one line, 64 characters at most. Leave it out and the app is called by its id. |
| `summary` | One line, 280 characters at most. A person reads it before taking the app. |
| `containers` | One name, `[a-z][a-z0-9_]*`, that the package does not already draw. Use your app's id. It is the name your script registers a renderer for. |
| `script` | A flat lower-case `.js` file name in the directory. |
| `stylesheet` | A flat lower-case `.css` file name, or leave the field out. |
| `writes` | Which of the three writes below the app makes. One it does not list is refused. |
| `records` | The record types the app keeps: at most 16. |

No other field is allowed, and no other file is packed. The zip holds at most four members
and at most 1 MiB.

## Record types

A record type is a name and its fields:

```json
{"type": "fab_jobs_job", "fields": ["title* | Job", "machine | Machine", "status | Status"]}
```

- **The name** is `[a-z][a-z0-9_]*` and is one of a kind in its sandbox. Begin it with your
  app's id. A few names are taken by the sandbox itself or by MiCyte's own apps (`contacts`,
  `invoice`, `lcl` and others); `app check` names any you hit.
- **A field** is one line: `name`, then `*` if a record must have it, then `| Label` if you
  want a label other than the name. At most 32 fields. The name is `[a-z][a-z0-9_]*`, and
  it is the key the field has in every record the script is handed and sends.
- **The first field names the record.** It is always required, whether or not it is
  starred.
- **Every field is short plain text.** It keeps at most 64 characters: unaccented letters,
  digits, spaces and the punctuation of a plain keyboard, on one line. Exactly: the 95
  characters from the space to `~` in ASCII. A longer value, an accented letter, an emoji,
  a tab or a line break is refused with a sentence, and nothing is written. Spaces at
  either end of a value are dropped, and a value of nothing but spaces counts as left
  out. Keep a date as `2026-12-19`, a number as its digits, a choice as a word.
- **A type's fields do not change once it is made.** The records already written would not
  move, so a host refuses an app whose type has the old name and other fields. To change a
  shape, declare a type under a new name.

There is no longer text, no file and no picture in a record today. See
[What is not built](#what-is-not-built).

## What the script is handed

The script registers one function for its container. The page calls it with the payload
and the element to draw into:

```js
MyCiteApp.register("fab_jobs", function (payload, mount) {
  mount.textContent = payload.app.title;
});
```

This is the whole payload (`python -m micyte.ui app payload fab_jobs` prints yours):

```json
{
  "schema": "micyte.app.payload.v1",
  "container": "fab_jobs",
  "title": "Fab jobs",
  "app": {"id": "fab_jobs", "title": "Fab jobs", "version": "0.1.0"},
  "sandbox": {"id": "fab_jobs", "msn_id": "0-0-0-0-0-0-0-0-0-0"},
  "can_write": true,
  "records": {
    "fab_jobs_job": {
      "type_node": "1-3-1-1-1",
      "title_field": "title",
      "fields": [
        {"name": "title", "label": "Job", "required": true},
        {"name": "machine", "label": "Machine", "required": false},
        {"name": "status", "label": "Status", "required": false}
      ],
      "rows": [
        {"node": "1-3-1-1-1-1",
         "fields": {"title": "Bracket v2", "machine": "Ender 3", "status": "queued"}}
      ]
    }
  },
  "problems": []
}
```

| Key | What it is |
|---|---|
| `schema` | Exactly `micyte.app.payload.v1`. A key added later is not a new version. |
| `container` | The container name your script registered for. |
| `title` | What the instance calls the app; the same as `app.title`. |
| `app` | The app's id, what the instance calls it, and its version. |
| `sandbox.id` | The sandbox the app is opened on. Every write names it. |
| `sandbox.msn_id` | The address of the instance the sandbox belongs to. Nothing an app sends needs it. |
| `can_write` | Whether a write could be made from this page at all. When it is false, draw the app read-only. |
| `records.<type>.type_node` | The address of the type on the tree. A new record is made under it. Empty when the type is not made here yet. |
| `records.<type>.title_field` | The name of the type's first field: the one a record is called by, and the value a delete is confirmed with. |
| `records.<type>.fields` | The type's fields, in order, as the tree holds them. |
| `records.<type>.rows` | The records: each a `node` (its address, which a change or a delete names) and its `fields`, every one a string. |
| `problems` | Sentences for whoever is looking, when something is not as the app expects. Show them. |

An address such as `1-3-1-1-1` is given by the tree and differs from one sandbox to the
next. Read it from the payload every time; never write one into the script.

The payload is handed once, when the frame is ready. After a write the script changes the
rows it holds and draws again, as the example does. The next time the app is opened it is
handed the same thing from the store.

## The bridge

The frame has one object, `MyCiteApp`, with three functions.

| Call | What it does |
|---|---|
| `MyCiteApp.register(container, fn)` | `fn(payload, mount)` draws the app into `mount`, the element with the id `app`. |
| `MyCiteApp.write(path, body)` | Asks the page to make a write. Answers a promise of `{ok, status, result}`; it never rejects. `result` is the host's answer, and `result.error` is a sentence when `ok` is false. |
| `MyCiteApp.open(path)` | Asks the page to move to one of its own pages, such as `/portal/compendium`. Anything else is ignored. |

The frame grows to the height of what is drawn, up to 4000 pixels.

## The three writes

Each is `MyCiteApp.write("app/<action>", body)`, and each body names the sandbox.

**Make a record.**

```js
MyCiteApp.write("app/create_instance", {
  sandbox_id: payload.sandbox.id,
  type_node: payload.records.fab_jobs_job.type_node,
  fields: {title: "Bracket v2", machine: "Ender 3", status: "queued"}
}).then(function (answer) {
  // answer.result.node is the new record's address
});
```

**Change a record.** `save_instance` replaces the record, so send every field, not only the
one that changed. A field left out is saved empty. Send `was` as well: the record's fields
as your page last read them.

```js
MyCiteApp.write("app/save_instance", {
  sandbox_id: payload.sandbox.id,
  node: row.node,
  fields: {title: "Bracket v2", machine: "Ender 3", status: "done"},
  was: row.fields
}).then(function (answer) {
  if (answer.ok) row.fields = {title: "Bracket v2", machine: "Ender 3", status: "done"};
});
```

**Delete a record.** A delete is confirmed with the record's own title, the value of its
first field, and carries `was` too.

```js
MyCiteApp.write("app/delete_instance", {
  sandbox_id: payload.sandbox.id,
  node: row.node,
  confirm: row.fields.title,
  was: row.fields
});
```

**Why `was`.** A record is addressed by its node, and when a record is deleted its node is
given to the next record made of that type. A page that has been open a while can
therefore hold one record's fields under another record's address. `was` is how the host
tells: it compares every field with what the record says now (spaces at either end do not
count) and refuses the write when they differ, with the field and its present value in
`result.error`. A save or a delete without `was` is refused. So keep each row's `fields`
as the host has them: the ones you were handed, replaced with what you sent after a save
that answered `ok`. When a write is refused this way, the rows are out of date: tell the
person, and have them open the app again for fresh ones.

What comes back is `{ok, status, result}`. Of `result`, rely on `ok`, on `node` (the
address of the record that was made, changed or deleted) and on `error`; a host may send
other keys beside them. A write the declaration does not list is answered by the page
without asking the host: `ok` is false, `status` is 0 and `result.error` says so.

`status` is the host's HTTP status: 200 when the write was made; 400 when the tree refused
the record itself (a field, a value, a delete that is not confirmed); 401 when nobody is
signed in, or on your own machine the key was not given; 403 when the write is not the
app's to make, the record is not as `was` says, or the person may not make it. There is no
code beside the sentence, so do not branch on the sentence's words: show it.

A write is refused, with the reason in `result.error`, when:

- the declaration does not list it, or it is not one of these three;
- it names another sandbox, a type the app does not declare, or a record of such a type;
- it changes or deletes a record without `was`, or the record is no longer as `was` says
  (changed, replaced by a later record, or deleted);
- a delete's `confirm` is not the record's title as the tree has it;
- a required field is missing, a field is not one the type has, or a value is not one a
  field keeps;
- the person looking may not make it. On your own machine that means the browser has not
  been given the key `app serve` printed; on a hosted instance it is the host's decision.

`result.error` is the host's sentence, written for whoever maintains the instance
("fab_jobs_job record needs title"). Check what a person typed in the script first, in
words of your own, and show the host's sentence beside yours when a write is refused all
the same.

Two records may have the same title. A record's address may be given to a later record
after it is deleted, so do not keep an address anywhere but in the rows you were handed.
Nothing tells an open page that somebody else has changed a record; it finds out when its
next write for that record is refused.

## What the frame will not do

These are the mistakes a web app written elsewhere makes here. None of them is reported as
an error by the page: the thing simply does not happen.

| It will not | Do this instead |
|---|---|
| Make any request: `fetch`, `XMLHttpRequest`, a WebSocket, an image or a font by address, a stylesheet or a script by link. | Read the payload; write with `MyCiteApp.write`. Put small images in the stylesheet or the script as `data:` addresses. |
| Submit a `<form>`. The `submit` event never fires. | Use a `<button type="button">` and its `click`, as the example does. |
| Run an inline handler (`onclick="..."` in markup), `eval` or `new Function`. | `addEventListener`. |
| Keep anything: `localStorage`, `sessionStorage`, a cookie, IndexedDB. | A record. |
| Reach the page around it, or open a window. | `MyCiteApp.open` for the page's own pages. |
| Load a second script or a framework from a CDN. | Everything is in the one script file. Bundle what you need into it. |

Two more rules come from how the files are sent. The script may not contain the text
`</script` and the stylesheet may not contain `</style`, in any letter case; `app check`
refuses a file that does. And set what you were handed as text (`textContent`), never as
markup: a record's value is whatever somebody typed.

## Running it on your own machine

`python -m micyte.ui app serve fab_jobs` prints two addresses and a key:

```
fab_jobs 0.1.0 from /home/you/fab_jobs, on sandbox fab_jobs of /home/you/fab_jobs.dev.db
  read it at   http://localhost:6200/portal/compendium?tool=fab_jobs&sandbox_filter=fab_jobs
  to write, open  http://localhost:6200/edit?tool=fab_jobs&sandbox_filter=fab_jobs  first
  and give this key as the password (any user name):
  <the key>
  a file you change is drawn the next time the page is loaded
```

- The first address draws the app reading only: `can_write` is false, and a write is
  answered that the page has not been given the key.
- The second asks the browser for the key once, then shows the same page; after that the
  app's writes are made.
- The key is new each time the command is run.
- The store is `<directory>.dev.db`, beside the directory, made the first time. To start
  again with no records and no record types, stop the server, delete the file and start
  it again. You will need to after changing the fields of a type the store has already
  made: `serve` and `payload` then say the type is there with other fields.
  `--db`, `--sandbox`, `--host` and `--port` change where the store is, which sandbox the
  app is opened on and where it is served.
- The script and the stylesheet are read each time the page is loaded, so reload after an
  edit. A new record type in the declaration is made the next time the command is started.

To drive it from a test, give the browser the key as HTTP credentials (any user name, the
key as the password) and open the second address. The app is in the page's
`iframe[data-app-frame="<app id>"]`, and it is drawn once the frame's `#app` element has
something in it.

The page around the app reports its own policy to the browser's console (lines naming
`TrustedHTML` or `TrustedScriptURL`), and the browser logs a line for each refused write.
Neither is your app's fault; a test that fails on any console line will trip on them.

## Packing it, and where the file goes

`python -m micyte.ui app pack fab_jobs` writes `fab_jobs-0.1.0.zip` beside the directory
and prints its SHA-256. The same directory packs to the same bytes, so a version of an app
is known by that hash. Raise `version` in `app.json` when you change the app.

An instance keeps the file on the tree of one of its sandboxes, on that sandbox's shelf of
apps, and draws the app from it ([93](93-the-marketplace.md), an entry on a tree). Nothing
in the file is run by the host.

How the file reaches an instance is its host's to offer. On an instance hosted at
micyte.com:

1. Sign in at `micyte.com/dashboard` and open **Apps**.
2. Under "Your own apps" choose **Add an app from a file** and pick the zip. The app is
   listed there with its version, opens from its tile, and keeps its records on that
   instance, where only that instance's own people reach it.
3. To put another version in its place, add its file the same way. The file added last is
   the one drawn, whatever its `version` says, and the records stay. The file it replaces
   is deleted. A version whose record type has the same name and other fields is refused:
   give the changed type a new name.
4. **Remove** takes the app off the page and deletes its file. Its records stay kept, and
   adding the app's file again draws them.

Adding an app is part of a paid plan. A free account has no Apps page; it asks for a
paid plan from its own account pages. An instance holds twelve apps of this kind, and
removing one makes room for another.

An app's file counts toward the instance's storage, as the records it keeps do, at a
little more than its size. Removing the app gives that back. The apps a host installs for
everyone are part of the host and count toward nobody's storage.

None of this applies on your own machine. `app serve` draws the app for whoever runs it:
there is no plan, no account and no limit on how many you serve.

When the file is refused, the page shows every reason, in the words `app check` uses, and
nothing is kept. Correct the directory, run `app check`, pack and add again. A refusal
about `engine` names the engine the host runs: write the app against that release and put
its `major.minor` in `app.json`.

## If you are an assistant helping somebody write one

- Start from `app new` and change the example; do not start from an empty directory.
- After each change run `python -m micyte.ui app check <directory>` and read every line.
  Exit status 0 means a host would open it.
- Run `python -m micyte.ui app payload <directory>` to see exactly what the script will be
  handed, and write the script against that output.
- The data model is the `records` list and nothing else. If the app you are porting has a
  database, each table becomes a record type, each column a field of short plain text, and
  the first field is what a row is called. A relation is kept as the other record's title
  or another short key of your own, not as its address.
- A value over 64 characters, or with an accent, an emoji or a line break, is refused.
  Check a value in the script before sending it, and show `result.error` when a write is
  refused.
- Do not write a server, an API route, a build step that emits more than one script, or a
  request of any kind. If the app needs something this page does not offer, say so to the
  person; do not work around the frame.

## What is not built

- **Longer text, files and pictures in a record.** A field is 64 plain characters.
- **A field that is a number, a date or a link to another record.** Every field is text.
- **Changing a record type's fields** after it is made.
- **Being told when somebody else changes a record.** The payload is handed once, when the
  app is opened.
- **Reading anything that is not the app's own**: another app's records, the instance's
  other documents, the person's name.
- **A link from one record to another.** Keep a short key of your own in both.
- **Calling an outside service.** An app has no port of its own.
