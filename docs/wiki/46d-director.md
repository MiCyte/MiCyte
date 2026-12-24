# Channel Admin (formerly Director)

> Status: as-built
>
> [← Overview](00-overview-and-glossary.md) · [All applications](46-the-applications-as-built.md)

Channel Admin is the hosting instance's application for managing the instances it has established and the registrar's profiles of entities.

| | |
|---|---|
| Package | `director`, version 1.0.5, label Channel Admin |
| Kind | App. Hub tool `director`, a declared hub with two configurations, to which a host may add its own |
| Marketplace | Listed under [Enchir](46e-enchir.md) (`descends_from`) |
| For | An instance that hosts other instances and acts as their registrar |
| Requires | A `legal_entity` document (archetype `legal_entity_profile`) |
| Own sandbox | None |
| Ports | None |
| Preview | None |

## What it turns on

Installing exposes four tools: `director`, `profile_admin_edit`, `farm_onboarding` and `entity_profile_table`. The hub opens in one of two configurations, chosen on its selector or with the `director_app` query parameter. Each draws a Domain tab last. An unknown value opens the first, Instances.

**Instances** (default):

| Tab | Content |
|---|---|
| Instances | Every instance the store holds (`micyte.core.instances.list_portal_instances`), the host's own first. Opening a row shows that instance's own `msn_profile` document. |
| Establish | `farm_onboarding`: collects a farm's name, sandbox token, registrar msn node and optional parcels, and creates a new sandbox from the farm template |
| Channel | Drawn when a registered channel names `("director", "instances")` as its governor ([91](91-channels.md#the-channel-tab)). It previews that channel as a chosen member sees it, in a window that cannot act. This repository ships no such channel; a host registers its own |
| Domain | The local domain of the sandbox the shell has selected |

**Registrar**:

| Tab | Content |
|---|---|
| Directory | `profile_admin_edit`: the registrar's card index, including entities that hold no instance. Filterable by region and by profile type |
| Profile types | `profile_admin_edit`, opened on its types view: each entity kind and subtype, the document and archetype its profiles use, and counts of cards and profiles |
| Network | `entity_profile_table`: entity profiles grouped by class, filterable. Read-only. Its five classes are the map's colour groups, not the profile types |
| Domain | The `registrar` sandbox's local domain |

**A host's own configurations.** A host can add a configuration to the selector, so that it
uses Channel Admin over a sandbox only that host keeps. A configuration a host adds names:

- its families;
- the sandbox its Domain tab shows;
- the app whose channels its Channel tab draws (`governs`).

The selector lists the added configurations after the declared ones. A host can also give a
declared configuration its own name. The id does not change, so bookmarks and a channel's
`governed_by` keep working. Both are asked when the page is drawn, because a host registers
after micyte loads. An addition may not take a declared configuration's id. An app that
declares no configurations cannot be given one. See `register_app_variant` and
`relabel_app_variant` in [`micyte/host.py`](../../micyte/host.py).

**A channel nobody wrote a configuration for.** A channel a sandbox declares from its own
document has no module to write it a configuration. Channel Admin gives it one
(`over_channels` on its declaration): a registered channel that names the instance that
keeps it, and that no configuration already draws, is listed after the rest under the
channel's own name, with its kind (Assembly, Broadcast, Community Network, Subject Network)
in the option's note. It has two tabs:

- **Channel**: a preview of that channel, as a governing app draws it.
- **Domain**: the channel's own sandbox's tree, over the instance that keeps the channel.
  Over any other instance the tab is not drawn.

A channel is already drawn, and given nothing, when it names Channel Admin as its governor
or names an app that a configuration carries (`governs`). A protocol surface, which declares
no kind, is not a channel app and is given nothing. Neither is a channel a module registers
as a class, which names no keeper: its module places it, by a configuration or a governor.
The given configuration's id is the channel's id, so a configuration written for the channel
later under that id answers the same address.

## Contact cards, profiles and types

The registrar keeps two kinds of row about an entity.

- **Contact card.** One row per msn in the `registry` document, written to the `msn_contact_card` archetype: `msn_id`, `lcl_id` (the type), `dns`, `website`, `email`. A node that runs an instance also carries its `public_signature` and `instance_endpoint`. The card is what the network publishes. Its type is the entity's kind.
- **Profile.** One row in the document the entity's kind keeps, written to that document's archetype:

| Kind | Document | Archetype |
|---|---|---|
| legal, informal | `legal_entity` | `legal_entity_profile` |
| natural | `natural_entity` | `natural_entity_profile` |
| administrative | `administrative_entity` | `administrative_entity_profile` |

Each document names its archetype in its metadata (`document_metadata["archetype"]`), the convention every other corpus document follows. The pairing above is also declared in code (`directory.PROFILE_DOCUMENTS`); the types view says when a document's metadata names a different archetype from that pairing, or names none.

The types are the children of the node labelled `entity_class` in the registrar's `lcl_domain` (the kinds), and their children (the subtypes, such as `llc` under `legal`). The node is found by its label. If no node, or more than one, carries that label, there are no types and none is offered.

### Standard fields

A profile row carries every one of its document's standard fields, in this order, with an empty value when the fact is unknown:

| Document | Standard fields |
|---|---|
| `legal_entity` | `msn_id`, `title`, `lcl_id`, `dns`, `email`, `nominal` (the phone) |
| `natural_entity` | `msn_id`, the name parts (`ruiqi_id`, repeated: first, then last), `email`, `sosvid` when known, `nominal`; then a `bio` and a `photo_ref`, as a legal entity's. Every value but the msn and the website is held as a code (below) |

Optional cells may follow a `legal_entity` row's standard fields, in this order. They are written only when the fact is known, so a row that gains one changes family once:

| Field | Holds |
|---|---|
| `mailing_msn` | Where the entity's mail goes when that is not where it legally is: the msn of a house (or something in one) that the registrar holds. Never the entity's own msn, and never a town |
| `brand_color` | The brand's colours, up to ten, in order. Each is one colour, written as `#rrggbb` and stored as its 24 bits; see below |
| `monogram` | The letters the entity is shown by: one to three printable ASCII characters, kept in the case typed and stored as their 24 bits. A profile's face and the session in its head draw it; without one they draw the name's initials. Offered on the form only once the registrar's anchor types it |
| `bio` | What the entity says about itself, in its own words: up to 2,048 characters of printable ASCII and line breaks, kept as lines of at most 64 characters, one cell a line. A blank line between paragraphs is a cell of its own. Offered on the form only once the registrar's anchor types it |
| `photo_ref` | The entity's picture: the address of an image the registrar files. It is never typed; Channel Admin sets it by an upload and clears it with Remove |

**A colour is three base-256 digits.** The anchor types `brand_color` by a baciloid labelled `nominal-256-3` (three digits of the anchor's `nominal-bacillete-256` radix), so one colour is one value among 16,777,216, held in 24 bits, red first. The `color_hex` lens shows it as `#rrggbb` and stores what a person types (`#rrggbb`, `rrggbb` or `#rgb`) as its bits; a viewscope draws it with the `swatch` primitive. Channel Admin's form takes the colours in one box, separated by commas, and refuses an eleventh colour or a value that is not one. Everything that reads the colours finds `nominal-256-3` by its label (`micyte/core/datum_ops/color_field.py`), never by its address.

**A monogram is three characters of the same radix.** Its baciloid is labelled `niu-baciloid-256-3`, beside the colours' `nominal-256-3`: both are three digits of `nominal-bacillete-256`, and the label is what tells a reader to take them as characters rather than as one magnitude (`micyte/core/datum_ops/monogram_field.py`). Its value is the characters' 24 bits, eight each, padded on the right. Channel Admin's save refuses a monogram until the anchor holds `monogram-babelette`, so no row carries a cell its anchor cannot read; `grounded_monogram_rows` in the same module gives the two rows that add it, for a host's own grounding step to write.

**A bio is lines typed as a title is.** Each line is a title's worth of label bits (512, so 64 characters), and the field is typed by a babelette labelled `bio-babelette` whose parent is the row the anchor's title babelette names, so a bio borrows no address of its own for its type and a reader decodes a line the way it decodes a title (`micyte/core/datum_ops/bio_field.py`). The text is a note's: printable ASCII and the line break, wrapped as a note wraps (`micyte/tools/note_books.py`), so saving what was just read writes the same cells. A character outside that alphabet is named back to the writer, never replaced. As with the monogram, Channel Admin's save refuses a bio until the anchor holds the babelette, and `grounded_bio_rows` gives the row that adds it.

**A photo is uploaded, never typed.** Channel Admin's page crops the chosen picture to its centre square, draws it at 512 pixels and sends it as a JPEG, which leaves behind what a camera writes into a file. The host's door checks it again on arrival: PNG or JPEG only, square, 32 to 512 pixels a side, at most 1 MB, with any metadata segment (EXIF, comments, text chunks) removed before the image is filed as an artifact on the registrar's tree. It is served openly at `/__registrar/photo/<msn>` (`micyte/domains/registry/directory.py`), answered by the entity's row and never by an address the request names, so a picture is public exactly as long as a profile names it. Clearing `photo_ref` takes it down.

The brand colours, the monogram, the bio and the photo belong to the registrar's legal entity profile. Everything that shows the entity elsewhere inherits them with its name and contact: an app's profile that keeps the entity's registrar block, and each member card a channel serves (`micyte/channels/declared.py`). There, the lettered mark is the monogram on the first colour; the face is the photo where the app's own profile shows no logo of its own; and the page carries the bio under its facts.

A row's family is its pair count, so a row whose cells came and went with what was known changed address with every edit. With every cell present, a fact learned later is an edit in place. The brand colours and the bio are the exception: each is as many cells as it holds, so a save that changes how many colours there are, or how many lines the bio has, moves the row to the family its new count names. Channel Admin's save writes a `legal_entity` row in this shape. A row written before it takes the missing cells, empty, on its first save, keeps every cell it held, and moves once to the family six pairs name.

The contact card follows a different convention. Its cells are written in the card's order (`msn_id`, `lcl_id`, `dns`, `email`, `website`, then `public_signature` and `instance_endpoint`), and an empty cell is left out, because a declaration that merges into the card drops empty values.

### A person's values are addressed, not published

A business's values are addressed to the **visible** address: every reader reads them, so its name, email and phone are on its public page and its profile. A person's values are addressed to the **hidden** address. The entity's kind decides which; there is no switch to set.

On a `natural_entity` row each name part, the email, the phone, the voter id, the birthday and the bio is a **code**: `~` and twelve base-32 characters, the first 60 bits of the SHA-256 of an envelope. The envelope is the value sealed to the registrar's hidden key (X25519 with a fresh key for each value, ChaCha20-Poly1305, bound to the person and the field), and it is kept beside the row in the registrar's `addressed_values` document, one row a value: whose it is, when it was sealed, and a title run whose first line names the address, the code and the field, the rest the envelope in 64-character lines (archetype `addressed_value`). A code is one cell, so the row keeps its fields, its arity and its address, and the archetype is the same for a sealed row as for a plain one. The msn and the website are never sealed: an address is what a reader finds a person by, and a website is published by whoever publishes it.

A reader sees a value through a **lens**. The registrar's own view (Channel Admin, and the registrar's pages in the portal) opens every code; the person's own instance opens theirs; an instance that holds a contract with them opens theirs (a hosted instance and its host, and every grant between two parties). Anyone else, and any page with no lens, is shown `••••••••` in its place, the same eight characters whatever the value's length. A person is listed in the Directory by their name for the registrar, and by the mask anywhere else; a person's row and card are labelled `person`, never by a slug of the name.

Channel Admin's form shows a person's values opened and seals each one it saves: a value that did not change keeps its code, a changed one is sealed again and its old envelope removed, and the row and the envelopes are written in one transaction. The host keeps the key: it is derived from the host's key root, so a backup of the store without the key root cannot read a person's values, and losing the key root loses them. A person's photo is sealed the same way and filed as a record, never as an image, so the open photo route never serves it; the registrar's page reads it at `/portal/api/v2/registrar/person_photo/<msn>`.

Not built yet: carrying a code to a second host. Every value is sealed to the one registrar that keeps it, and a contract with an instance on another host does not yet re-address it there. An instance's own contact book (a `contacts` document in its own sandbox) is its own and is not sealed by this.

### Ag profile types

A network profile (the AgNet channel's) is typed by a node of the registrar's `ag_profile` branch, also found by its label:

| Type | Its children |
|---|---|
| `producer` | `crop`, `orchard`, `pasture`, `farmstand`, `apiary`, `vineyard`, `micro_farm` |
| `hub` | `farmers_market_host`, `csa_operator`, `food_hub` |
| `consumer` | `grocery_store` |
| `seed_supplier`, `organization`, `administrative_sponsor` | none |

The type select lists that branch as the tree holds it, each option labelled by its path ("Hub — farmers market host"). A type is checked against the branch when a profile is created or saved, and anything else is refused. A type written in the numbering used before 2026-09-09 (`1-2-*`) is translated to the node that carries the same label.

Readers classify a type by its LABEL PATH, never by its address. The 2026-11-11 regroup moved `farmers_market_host`, `csa_operator` and `food_hub` under `hub` and added `consumer`, so an address names a different type than it did before, while a label does not change.

An administrative profile records `jurisdiction_type` (city, village, township, county), not a type. Its type is derived from that value by one declared crosswalk, `directory.ADMIN_SUBTYPE_OF_JURISDICTION`:

| `jurisdiction_type` | Type |
|---|---|
| city, village | `municipal_government` |
| township | `township_government` |
| county | `county_government` |

The stored value is not changed: it is the finer fact, and the type is read from it. A value the crosswalk does not map gives no type, and the detail and the types view say which value it was. On the types view each administrative subtype says which jurisdiction values it was counted from.

Opening an entity in the Directory shows three parts:

1. **Contact card.** `dns`, `email` and `website` can be edited. The type is shown and is not editable here.
2. **Profile**, titled by its document's archetype. On a `legal_entity` row the type is a select grouped by kind: the row's kind and its subtypes first, then the other kinds the same document keeps (a legal entity is offered `informal` and its subtypes), and `dns`, `email` and the phone can be edited. On an `administrative_entity` row the type is shown read-only, with the `jurisdiction_type` it was derived from, and `dns` can be edited. On a `natural_entity` row the email, the phone, the bio and the photo can be edited, each sealed as it is saved.
3. **Also on record.** Rows from every other registrar document that name the entity. Read-only, folded by default.

Above the parts, the detail lists where the card and the profile disagree: no card, no profile, a card with no type, a profile in a document that does not keep the card's kind, a profile type of a different kind from the card's, two profile rows for one msn, or `dns` values that differ. Nothing is corrected automatically.

Two rows are not defects and are not counted as such. A document's own title row (a lone `title` at `4-1-1`, the `text_note` convention) is not a contact card. An msn whose segments after the state are all `0` is a placeholder: a place with no county, street or house. Rows filed under it are separate entities with no address yet; the detail says so, and that each needs an address to be given an msn of its own.

A type change is checked by value in `save_profile_entry`. The new type must be the row's current kind, one of its subtypes, or another kind the same document keeps. Choosing another kind (legal to informal) moves the entity: the profile's type and the contact card's type are written in one transaction, so the two never disagree. The page says so before it saves, and the move is made on the second press of Save. A kind kept in another document (legal to natural) is refused with the reason: that document's archetype has fields the row does not have. A field already on the row is replaced where it stands, so the row keeps its archetype's field order.

The same detail is drawn on a visited profile in the walkthrough, for a different audience: no forms, the card's `lcl_id`, `dns` and `website`, and a business's email and phone (its card's email, and its profile row's title, type, domain, email and phone), and no other documents. A person's profile row is drawn only for a visitor whose lens stands for them, opened; any other visitor is not shown it, and a person's card never shows an email.

The phone is the registrar's borrowed `nominal` field (`rf.3-1-31`). Until 2026-12-02 the profile's view named it by its marker, so the form's Phone box was empty for every business that had a phone, and Save, which posts every box, would have erased the number. None had been.

Not done here: moving an entity to a kind kept in another document, and giving a placeholder msn's entities their own addresses.

## What it reads and writes

| Tool or pane | Writes |
|---|---|
| Instances pane | An instance's own profile fields `title`, `dns`, `email`, `website`, posted to `/portal/api/v2/director/client_profile/<msn>` |
| `profile_admin_edit` | `save_profile_entry`, which writes a `legal_entity` row in its standard fields (a kind move also writes the contact card's `lcl_id`, in the same transaction). Since 1.0.3 it writes no events: a farm's hours are AgNet's, edited on the farm's AgNet profile |
| `farm_onboarding` | `create_farm` |

It reads the registrar's `legal_entity` document, each instance's `msn_profile`, and the network map payload that `entity_profile_table` groups.

## Status

Built and published. No demo.

## Source

- [`micyte/tools/director.py`](../../micyte/tools/director.py): the declaration and both configurations
- [`micyte/tools/profile_admin_edit_viewer.py`](../../micyte/tools/profile_admin_edit_viewer.py), [`micyte/tools/registrar_profile_types.py`](../../micyte/tools/registrar_profile_types.py), [`micyte/tools/onboarding.py`](../../micyte/tools/onboarding.py), [`micyte/tools/entity_profile_table.py`](../../micyte/tools/entity_profile_table.py)
- [`micyte/domains/registry/directory.py`](../../micyte/domains/registry/directory.py): `CARD_DOCUMENT`, `PROFILE_DOCUMENTS`, `entity_classes`, `kind_of`, `ADMIN_SUBTYPE_OF_JURISDICTION`, `row_profile_type`, `is_placeholder_msn`, `is_self_title_row`
- [`micyte/tools/_declared_hub.py`](../../micyte/tools/_declared_hub.py): `AppDeclaration`, `AppVariant`, `Family`, `register_app_variant`, `relabel_app_variant`, and the Channel tab every declared app draws for the channels it governs
- [`micyte/channels/preview.py`](../../micyte/channels/preview.py): `channels_governed_by`, `channel_preview`
- [`micyte/tools/_packages.py`](../../micyte/tools/_packages.py): `_director_package`
