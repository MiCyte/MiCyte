# 51 — A tree and a document, from the page

> Status: how-to
>
> [← Overview](00-overview-and-glossary.md) · [Make something](50-make-something.md) · [The local domain](43-local-domain-log.md) · [Running the shell on your own machine](83-running-the-shell-locally.md) · [The local network](94-the-local-network.md) · [A type of your own](52-a-type-of-your-own.md)

Every sandbox keeps a tree: the nodes its documents hang on. This page is for a person at
the page in a browser. Each step here was done that way, on a store made by `init`, and
where the page could not do a thing the section says so.

## Get to the editor

Install the package and run `serve` over your store ([83](83-running-the-shell-locally.md)).
Open `/edit` once and give the key `serve` printed as the password; without it each
control answers that the page only reads. On the first page, a name in the **Stored as**
column opens that sandbox's tree in the LCL Editor.

## A sandbox to work in

The page makes no sandbox. A command does, and seats a party at it ([94](94-the-local-network.md)):

```bash
python -m micyte.ui enrol --db home.sqlite3 --sandbox workshop --title Workshop --manager --card workshop.card
```

Reload the first page and `workshop` is in the **Stored as** column. A new store also has
`system`, the instance's own tree. It is edited the same way, except under its `sandboxes`
branch: a card there offers no action and its name takes no typing.

## Read the tree

The sandbox's disc is at the top, with `meta`, `classes` and `objects` under it. What you
make goes under `objects`. `meta` holds what the sandbox keeps about itself: `glyphs`,
`documents`, `sources` and `artifacts`.

- **Press a disc** to open or close the row under it. A disc that holds a document opens
  the document. A hollow ring has nothing under it and holds nothing; a press offers its menu.
- **Right-click a disc** for its menu: the node's name and address, then **Open** where it
  holds a document, **New document here**, and **Edit**.
- **Edit** opens the node's card at the right, over the graph. Close it with the cross at
  its corner. A card covers the right end of a wide row: close it to reach a node behind it.

A node's address is its place: `1-3-1` is the first node under `objects`. Addresses change
when nodes before them move or go, so read the address on the card before you act.

## Name a branch

1. Press the branch button at the top right of the graph (its tip reads **Name a top-level branch**).
2. Type a name under **Branch name** and press **Add branch**.

The dialog says where the branch goes: `It is filed under objects (1-3), at the next free
number.` `Garden tools` became `garden_tools` at `1-3-1`. A name is kept in lower case, with
underscores for spaces.

## Add a node

On a node's card, **Child** asks for a **Name** and adds a node under this one. **Above**
asks for a **Group name** and puts a new node in this node's place, with this node as its
first child. Under `garden_tools`, **Child** made `spades`, `hoses` and `hand_tools`;
**Above** on `spades` made `digging` at `1-3-1-1` and moved `spades` to `1-3-1-1-1`.

- A name holds 64 characters, and the box stops there.
- A name already used under the same parent adds nothing. The dialog stays open and says
  so: `spades is already under 1-3-1, at 1-3-1-1. Nothing was added.` Type another name, or
  press **Cancel**.
- A name with an accented letter is refused with a sentence that names the letter, and
  nothing is written. A name is kept in plain letters, digits and underscores.

**Child** is offered on `classes`, on `objects` and on nodes of your own, and not on a
node that holds a document.

## Rename a node

Type over the name at the top of the card and press Enter. `Rakes` became `rakes`. A name a
sibling already has is refused (`Two nodes under one parent cannot share a name; choose
another.`), and the old name comes back. The nodes a tree is made with (`meta`, `classes`,
`objects`, those under `meta`) take no typing.

## Move a node

1. Press **Move**, choose under **New parent**, and press **Continue**. Choosing from the
   **Under** list at the top of the card goes straight to the next step.
2. A second dialog says what will happen. If nodes hang under this one it asks about them:
   **Come with it** moves the whole branch, **Stay where they are** leaves them in the
   place this node leaves. Press **Move**.

**(top level)** in the list means directly under `objects`. Moving `hoses` under
`hand_tools` gave `hand_tools` the address `1-3-1-2` and `hoses` `1-3-1-2-1`. The card
that was open follows the node it is on: it showed `hoses` at `1-3-1-2-1`. It does the same
when **Above** puts a group over the node.

## Delete a node

Press **Delete** on the card. A node with nothing under it and no document asks once. A
node with nodes under it asks whether to **Delete them too** or **Keep them**, and asks you
to type the node's name; **Delete** is dim until the name matches. The nodes after a
deleted one move up a place. The nodes a tree is made with offer no **Delete**.

## Write on a node

A card has a **Writing** box and a **Save** button. On a store made by `init` the save is
refused: `Error: this store has no text_note archetype; mint the library first`. The
**Writing** box on a Text document answers the same. What you typed is not kept.

## Add a document

1. Press the page button at the top right of the graph (its tip reads **Add a document**).
2. Type a **Title** (64 characters at most; the box stops there), choose a **Kind**
   (**Contacts**, **Event log** or **Text**), and press **Add document**.

`Tool inventory` was filed under `meta`, `documents`, at `1-1-2-3`, and its card opened. The
**Unassigned** button in the bar then read **Unassigned 1**: one document hangs on no node.
Press it and every other node dims (`1 match`); press it again to show them all.
A title with an accented letter is refused with a sentence that names the letters.

## Hang a document on a node

Open the card of a node with nothing under it and press **Attach**. Choose the document's
title under **Denote** and press **Attach**. The list holds the documents that hang on no
node. `anchor` and `local_domain`, the two documents every sandbox is made with, hang on
none and are not offered.

The card then reads **denotes 1-1-2-3** and offers **Open** and **Detach** in
place of **Child**, **Document** and **Attach**. The node's disc wears a page, and a press
on it opens the document. Two other buttons make the document and hang it in one step.
**Document**, on a node with nothing under it, makes a document on this node. **New
beneath** (and **New document here** in a node's menu) makes a node under this one, named
from the title, with the document on it.

**Open** shows the document on the instance's page as a table
(`/portal/compendium?node=1-4-3&held=1-1-2-3`); a new one has a single line that holds
nothing. **Detach** takes the document off the node and keeps it, unassigned again.

To delete a document: **Detach** it, open the card of its own node under `meta`,
`documents`, press **Delete** and type its title. The documents after it move up a place.
The bin beside a document's title is on that card too, and not on the card of a node that
holds the document.

A Contacts or Event log document says on its card that it is edited by the tool that knows
its shape. The editor makes, hangs and deletes one, and does not fill it.

## Keep a file

The editor has no control that takes a file, and the **Artifacts** tool lists files and
adds none (on this store: `No artifacts`). The action exists (`file_artifact` in
[`micyte/engine/actions.py`](../../micyte/engine/actions.py)); nothing on this page posts it.

## Give a node its glyph

A card has a **Glyph** row, where a node's drawing is picked. On a store made by `init`
the row holds one button, **No glyph**, and pressing it is refused:
`every node wears a glyph`. A new store has no glyph library ([94](94-the-local-network.md)),
so the eleven glyph nodes under `meta`, `glyphs` (`circle`, `disc`, `dot` and the rest)
have no drawing behind them and there is nothing to pick. Every node keeps the mark its
place gives it: a branch, a page or a ring.

## What is not built

- **Making a sandbox from the page.** `enrol` makes one.
- **Saving a writing on a store made by `init`.** The store holds no `text_note` archetype.
- **Keeping a file from the page.** No control posts `file_artifact`.
- **Choosing a glyph on a store with no glyph library.** The row offers **No glyph** only.
- **A document drawn inside its node's card.** This host serves no view of one, and the
  card offers none. **Open** shows the document on the instance's page.
- **An accented letter in a node's name or a document's title.** Both are refused.
- **Filling a Contacts or Event log document from the editor.**
- **Deleting a document from the node that holds it.** Detach it first.
- **Renaming or deleting the nodes a tree is made with**, or a node under `sandboxes`.
