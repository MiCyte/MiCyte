# 50 — Make something

> Status: index
>
> [← Overview](00-overview-and-glossary.md) · [Running the shell on your own machine](83-running-the-shell-locally.md)

MiCyte is a way of keeping records in which the record says what it is. A value sits beside
a reference to the field it is a value of; the field refers to a unit; the unit refers to
one of a dozen rudiments, the things a value can be counted in. Everything else here (a
document, a type, a theme, an app) is made out of that, and is kept in your own store as
datums you can read.

This page lists what a person can make, where each is made today, and the page that shows
how. Some are made from the page in a browser. Some still need a command or a file, and
this page says which.

## What you can make

| You want | Made today | How |
|---|---|---|
| **A tree and the documents on it**: branches, nodes, a document made and hung on a node | from the page, in a sandbox's tree editor. Writing on a node, keeping a file and choosing a glyph need libraries a new store does not hold yet | [51](51-a-tree-and-a-document-from-the-page.md) |
| **A type of your own, and records of it**: a kind of thing you keep, with the fields each one has | from the page, in the same editor. A field holds text, 64 plain characters at most | [52](52-a-type-of-your-own.md) |
| **A field or a unit of your own**: a new thing a value can be a value of | by a command or a script; the page shows a sandbox's anchor and does not yet edit it | [53](53-the-standard-families.md), then [82](82-demo-sandbox-cookbook.md) |
| **A theme**: the fourteen colours every page is drawn in | a theme is a datum document; a store is given the five that ship by a command, and another is written as a document | [45](45-theme-library.md) |
| **A glyph**: the drawing a node or an app wears | a glyph is a datum document, drawn from a short grammar | [42](42-glyph-library.md) |
| **A lens**: how a stored value is shown and typed (cents as dollars, bits as text) | a declaration in the package; a store cannot keep its own yet | [81](81-lens-authoring-guide.md) |
| **A viewscope**: how a kind of document is drawn as what it is | declared by the archetype that defines the kind, itself a document | [41](41-archetypes-and-viewscopes.md) |
| **An app**: a front end of your own over records of your own types | a directory of four files, made and served by one command, added to an instance as one file | [85](85-writing-an-app.md) |
| **A tool in the package**: a panel the workbench draws for a document | Python, in the package | [80](80-tool-authoring-guide.md) |
| **A device or a script that writes for itself** | seated in your store by a command, then it calls | [94](94-the-local-network.md) |

## Where to begin

1. Install the package and serve a store on your own machine: [83](83-running-the-shell-locally.md).
2. Make a sandbox with one command, open its tree and put something on it: [51](51-a-tree-and-a-document-from-the-page.md).
3. Define a type and keep a few records of it: [52](52-a-type-of-your-own.md).
4. Read what your records are made of: [53](53-the-standard-families.md).
5. Give them a front end: [85](85-writing-an-app.md).

## What is yours when you have made it

Everything above is kept as datum documents in one SQLite file on your machine. A document
has an identity that is a hash of its own bits ([61](61-mss-and-hyphae-form-spec.md)), so a
copy can be checked against the original by anyone. You can take all of it with you:
[98](98-taking-your-data-with-you.md).

## What is not built

- **Making a sandbox, a field, a unit, a theme, a lens or a viewscope from the page.** Each is a datum
  document or a declaration today, and each is written by a command, a script or a file.
- **A store's own lenses.** The lenses ship with the package ([81](81-lens-authoring-guide.md)).
- **A base whose addresses are kept for good.** The base a new store is made from is a draft
  at version 0, and an address in it may still move ([53](53-the-standard-families.md)). A
  store made today is for trying things out.
- The whole list is [99](99-roadmap.md).
