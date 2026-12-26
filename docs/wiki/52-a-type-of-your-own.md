# 52 — A type of your own, and records of it

> Status: how-to
>
> [← Overview](00-overview-and-glossary.md) · [Make something](50-make-something.md) · [A tree and a document, from the page](51-a-tree-and-a-document-from-the-page.md) · [The local domain](43-local-domain-log.md) · [The standard families](53-the-standard-families.md) · [Writing an app](85-writing-an-app.md) · [Running the shell on your own machine](83-running-the-shell-locally.md)

A sandbox's tree holds two things you can define from the page: a **type**, which is a name
on the tree, and a **record type**, which is a name and the fields each record of it has.
Each step here was done in a browser on a store made by `init`, in a sandbox named
`workshop`. The examples keep a list of garden tools.

## Get to the editor

Serve your store and open `/edit` with the key ([83](83-running-the-shell-locally.md)). On
the first page, a name in the **Stored as** column opens that sandbox's tree in the LCL
Editor. Right-click a disc and choose **Edit** to open its card
([51](51-a-tree-and-a-document-from-the-page.md)).

## Define a type under classes

`classes` holds the sandbox's lists of names. A new sandbox has ten: `archetypes`,
`datum_types`, `events`, `project_roles`, `project_facts`, `project_status`, `stock_events`,
`contact_status`, `contact_types` and `contact_tags`.

1. Open the card of `classes` and press **Child**.
2. Type a **Name** and press **Add**.

`Tool kinds` became `tool_kinds` at `1-2-11`. **Child** on its card, twice, gave it the
members `hand` and `powered`. A type is a name and its place. It has no fields, and its
card offers the same name box, **Move** and **Delete** as any node of your own.

## Declare a record type

The form **Declare a record type under ...** is at the foot of a card wherever the node
takes children: `classes`, `objects`, and nodes of your own. It is not on a node that holds
a document, on a record, or under `meta`. This one was declared on the card of `objects`.

1. Type a **Record type name**: `Tools`.
2. In the **Fields** box type one field a line: a name, then `*` if a record must have it,
   then `| Label` if the form should show other words than the name.
3. Press **Declare record type**.

```
name* | Tool
maker | Maker
bought | Bought on
works | Works
notes | Notes
```

A node `tools` appeared at `1-3-3`, and the sandbox gained a document, `record_spec`, that
holds the declaration. The first field names the record. What the form refused:

| Tried | Answer |
|---|---|
| No name | `a record type needs a name` |
| No fields | `a record type needs at least one field` |
| The same field twice | `line 2: duplicate field 'name'` |
| The name `contacts` | `'contacts' is a built-in record type read by its own viewer` |
| The name `lcl` | `'lcl' would write records into the 'lcl' document` |
| `Tools` again with other fields | `'tools' is already declared with different fields` |

A type's fields cannot be changed once it is declared. Forty fields in one type were taken.

## What a field can be

One thing: a short line of plain text. A field line has no place to say a kind. Writing
`bought:date` or `price (number)` made fields named `bought_date` and `price_number`, and
both were text.

| Typed into a field | Result |
|---|---|
| 64 characters | Kept |
| 70 characters | Refused: `is 70 characters long, and a record field keeps 64 at most` |
| `2026-12-24` | Kept as typed. `24/12/2026` was kept too: nothing checks that it is a date |
| `yes`, `no` | Kept as the word |
| `Fábrica`, `Bêche` | Refused: the field keeps `unaccented letters, digits, spaces and the punctuation of a plain keyboard, on one line` |
| A tab | Refused with the same sentence |
| Nothing, in a starred field | Refused: `tools record needs name` |
| `???` as the first field | Refused: `needs a letter or a digit to name the record's node` |

A refused form keeps everything typed in it. A box filled for one try is still filled on
the next, so read every box before pressing the button again.

## Keep records

Open the card of `tools`. It lists the records and has a form, **New record in tools**,
with a box for each field under its label; a starred label is a field a record must have.
Fill it and press **Create record**.

`Border spade` made a node `border_spade` at `1-3-3-1`, and the list showed the record
under that address with each field's name and value. A second `Border spade` made
`border_spade_2`. Once a type holds a record, its card no longer offers **Document** or
**Attach**.

To read the records outside the editor, press the sandbox's address on the first page
(`1-4-3`): **Documents of workshop** lists `record_spec` and `tools`, and `tools` opens as
a table with a line for each record. Its columns are headed `title`, `title (2)` and so on,
not by the fields' names.

## Edit a record

Press a record's disc and choose **Edit**. Its card has a form headed **Edit** and the
node's name, filled with the record's values. Change them and press **Save record**. The
same limits apply.

Changing the first field changes the record's name in the list. The node keeps the name it
was made with; type over the name at the top of the card to rename it. The `tools` document
lists each record under its node's name, and a rename of the node renames it there too.

## Delete a record

On the record's card, press **Delete record**, type the record's name as the dialog asks
(the value of its first field, `Border spade`), and press **Delete record**.

The last record under a type goes with its node. A record that is not the last leaves the
list and its node stays, empty. The card says so under what it holds: `Deleted. 1-3-3-1 is
not the last child of 1-3-3, so the node was kept: taking it out would leave a gap in the
numbering under 1-3-3.` Entering a record of that name again took the same node back.

## Delete a record type

A record type's card has **Delete type** when it holds no record and is the last node under
its parent. Press it and type the type's name. The node and its declaration both go. On a
type that is not last, the card says which nodes come after it in place of the button. The
card's own **Delete** does not delete a record type, and says to use **Delete type**.

## What this says about an abstraction of your own

From the page a person defines names: a type on the tree, and a record type whose fields
are names for short text. Each is kept in your own store as a document you can open: the
tree, `record_spec`, and one document for each record type.

A field of a kind of its own is not among them. A record type's field is always the same
one kind (`MARKER_FIELDS` in
[`micyte/core/datum_ops/record_spec.py`](../../micyte/core/datum_ops/record_spec.py) lists
`title` and nothing else), which is why the `tools` table heads every column `title`.

`classes`, `datum_types` lists six names on a new sandbox, such as `nominal-256-17` and
`utc-second-baciloid`. **Child** there added `furlong` to the tree. The sandbox's anchor, where
a field's kind is defined, held 34 datums before and 34 after, and no field line can name
`furlong`. It was a label and was deleted again.

The verbs that give an anchor a kind of field are in
[`micyte/engine/documents/write.py`](../../micyte/engine/documents/write.py)
(`ground_yes_no_fields`, `ground_color_fields`, `ground_monogram_field`,
`ground_bio_field`). None is in the table of actions a page can ask for
([`micyte/engine/actions.py`](../../micyte/engine/actions.py)), and no control posts one.
They are for a script to call. What a value can be today is on
[53](53-the-standard-families.md).

## What is not built

- **A field that is a number, a date, a yes or no, a choice, a longer text or a file.**
  Every field is one line of plain text.
- **An accented letter, or more than 64 characters, in a field.**
- **Changing a record type's fields.** Declare a type under a new name.
- **Defining a unit or a kind of field from the page.** No control edits the anchor.
- **Delete type on a type that holds records or is not last under its parent.**
- **Removing the node of a deleted record that was not the last.** It stays, empty.
- **Field labels in the list of records.** It shows field names; the table shows `title`.
- **Making a sandbox from the page.** `enrol` makes one ([94](94-the-local-network.md)).
