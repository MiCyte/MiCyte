# Almanac

> Status: as-built
>
> [← Overview](00-overview-and-glossary.md) · [All applications](46-the-applications-as-built.md)

Almanac creates farm fields and plots as nodes of a sandbox's local domain, plans plantings on them, and searches the shared taxonomy.

| | |
|---|---|
| Package | `almanac`, version 1.1.0 |
| Kind | App. Hub tool `almanac`, a declared hub |
| Marketplace | Listed under [Oveure](46g-oveure.md) (`descends_from`) |
| For | An instance that keeps fields and plots |
| Own sandbox | None; it works in the sandbox it is opened on |
| Ports | None |
| Preview | [Demo](https://micyte.com/demo?gadget=almanac). The taxonomy search is public at [micyte.com/tools/almanac](https://micyte.com/tools/almanac) |

## What it turns on

Installing exposes two tools: `almanac` (the hub) and `taxonomy_browser`. The hub draws five tabs.

| Tab | Drawn when | Content |
|---|---|---|
| Fields | Always | The farm tab of `agronomics_viewer`: the farm profile and `object_manager` (infrastructure and people). Without a `farm_profile` it states what is missing. |
| Plan | The sandbox holds a `farm_profile` | The plan tab of `agronomics_viewer`: `plot_overview`, `planting_map`, `planting_calendar`, `plot_manager` |
| Taxa | Always; the default tab | `taxonomy_browser`: the txa tree of the taxonomy sandbox, searchable, with each taxon's parent, level and profile. The level is inferred until the store has a rank column. |
| Products | The sandbox holds a `farm_profile` | `taxa_product_table`: the farm's product profiles grouped by taxon. Read-only. |
| Domain | Always; last | `lcl_editor` on the sandbox's local domain |

The tools composed into Fields and Plan are registered tools that no package lists. Almanac draws them; installing it does not expose them separately.

## What it reads and writes

- Requires the `lcl_domain` document (archetype `local_domain_log`). Installing provisions it when it is absent.
- Reads the sandbox's `farm_profile` and local domain, and the txa tree of the taxonomy sandbox.
- The package declares no writes of its own. The tools it draws declare these:

| Tool | Declared writes |
|---|---|
| `object_manager` | `create_object`, `save_object`, `delete_object` |
| `plot_manager` | `save_field`, `save_cluster`, `delete_cluster`, `save_plots`, `delete_plots`, `effective_day` |
| `planting_map` | `add_planting` |
| `lcl_editor` | The editor's node and document writes, listed on [Oveure](46g-oveure.md) |

Installing grants none of these; the host checks each write against the instance's write grants.

## Taxa that can interbreed

Some things true of a taxon are not its place in the tree. A row beside the tree attaches a
class of the taxonomy sandbox's own tree to a taxon (document `taxon_classifiers`: the taxon,
the class). No taxon row changes for it. Two classes are read:

| Class | Says | Shown as |
|---|---|---|
| `crossbreeding_group` | Everything beneath the taxon can interbreed | The taxon wears a ring on the tree and carries the attached view |
| `breed_group` | The taxon is a group of breeds | Its level, which then reads `stored` and not `inferred` |

The attached view stands at a marked group and at no other node. It shows the group's
members, each with its photograph. A member divided into breed groups is shown as those
groups, then as what it holds in no group. A taxon beneath a group says which group it can
interbreed within and links to it. A taxon under no mark says nothing of crossing: that is
what an unmarked taxon means, not a finding about it.

A group is written with its family, and a member with the group: `Canis Canidae`,
`Canis Canidae.lupus`. A breed keeps its own name.

A name is said once. The tree's title stands beside a taxon's name only where it says
something else, as `solanum_lycopersicum` does beside *tomato*. A title that spells the
same name the tree's way (`cirneco_dell_etna` for *Cirneco dell'Etna*) is not a second name.

## Photographs

A taxon's profile is a row of a collection in the taxonomy sandbox: the taxon, its name, and
the artifact slot holding its photograph. A photograph somebody else took is kept with what
it is owed, in the document `photo_credits`: the slot, the maker, the licence, a link to the
source and a link to the licence. The profile shows the photograph with that line, which
also says that the copy shown may be smaller than the original or saved in another format.
A picture with no credit on file is shown without one, never with a guessed one: the rows
are what a host owes to other people, and a picture a host made for its own pages has
nobody to name.

The row is written before anything shows the photograph, so a photograph somebody else
took is never on a page without it. A maker's name is kept in plain letters (`o` for `ø`,
`ss` for `ß`), and the source link carries it whole.

Where a page finds the picture depends on whose page it is. A channel's page is handed the
address of every photograph the channel serves. A site's own page shows the copies the site
keeps (`data-images-manifest`), and for a photograph it keeps no copy of it names the address
a channel serves them under (`data-images-served-at`) and asks there for the profile's slot.
A site does not copy somebody else's photograph into its own files to show it. A slot the
channel does not serve answers nothing, and the page then shows no picture.

A photograph is kept only under a licence that lets it be shown here and passed on: the
public domain (`CC0`, `Public domain`), attribution (`CC BY`) and attribution with
share-alike (`CC BY-SA`). Non-commercial and no-derivatives licences are refused, and so is
any name not on that list.

## Status

Built and published. A demo exists.

## Source

- [`micyte/tools/almanac.py`](../../micyte/tools/almanac.py): the declaration and its tabs
- [`micyte/tools/agronomics_viewer.py`](../../micyte/tools/agronomics_viewer.py): Fields and Plan
- [`micyte/tools/taxonomy_browser.py`](../../micyte/tools/taxonomy_browser.py) and [`micyte/tools/taxa_product_table.py`](../../micyte/tools/taxa_product_table.py)
- [`micyte/domains/taxonomy/`](../../micyte/domains/taxonomy/): `rank` (a taxon's level), `classifiers` (what can interbreed, the attached view), `credits` (what a photograph is owed)
- [`micyte/tools/_packages.py`](../../micyte/tools/_packages.py): `_almanac_package`
