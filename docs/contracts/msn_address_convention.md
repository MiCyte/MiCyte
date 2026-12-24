# The msn address convention (the registrar's SAMRAS tree)

**Status:** adopted 2026-10-18 from the operator's statements of 2026-10-16; brought to the
store by `fnd_app/scripts/rekey_admin_entities_to_convention.py` and
`fnd_app/scripts/insert_county_equivalents.py` (rehearsed on a copy; the operator runs live).
Executable half: `micyte/domains/registry/levels.py` (`KIND_AT_DEPTH`, `kind_of`).
Pinned by `fnd_app/tests/architecture/test_msn_address_convention_is_cited.py` and
`fnd_app/tests/architecture/test_contract_pages_are_pinned.py`.

This page is the ONE written statement of how the registrar's msn tree is shaped. Before
2026-10-18 the shape lived in script docstrings and in patterns read off existing rows, and a
pattern read off rows is a description of those rows, not a rule: on 2026-10-13 an ingest
extended "the government sits at `<place>-1-1-1`" from 33 city halls with real street and
house nodes to 2,131 places with none, inventing 2,131 addresses. Nothing may be minted,
re-addressed or numbered in this tree on the strength of a pattern again; it is minted to
this page or this page changes first.

## The operator's rules (2026-10-16, verbatim)

> I should know just by looking at a plain msn_id whether it denotes a street, a county
> region, or even from always having administrative entities be the first entity listed
> under an address of their seat city I could also tell if it is maybe a county capital or
> community government entity rather than the community region itself. As for the profiles,
> these are simply the way in which we package the region msn_id with the admin msn_id and
> the vector geometry datum that define the region.

> I am not requiring that every single address in Ohio be represented.

## Positions, by segment count

An msn is its path. The kind of thing an msn denotes is read from how many segments it has,
and from nothing else. The same depth means the same kind in every state.

The examples are schematic (county 12 of Ohio's roster stands for any county); no live
address is quoted on a public page.

| segments | kind | example | note |
|---:|---|---|---|
| 1 | hemisphere | `3` | |
| 2 | country | `3-2` | |
| 3 | subdivision class | `3-2-3` | `state` |
| 4 | state | `3-2-3-17` | |
| 5 | county region | `3-2-3-17-12` | **always** the county or county-equivalent (see below) |
| 6 | municipal class | `3-2-3-17-12-1` | a filing bucket (cities / villages / townships); **not readable** from the ordinal |
| 7 | municipality region | `3-2-3-17-12-1-6` | |
| 8 | street | `3-2-3-17-12-1-6-34` | |
| 9 | house | `3-2-3-17-12-1-6-34-1` | a numbered street address |
| 10 | occupant | `3-2-3-17-12-1-6-34-1-3` | an entity at that house |

`levels.KIND_AT_DEPTH` carries this table (depth is segments − 1 there); `levels.kind_of`
answers it for an address. An address deeper than 10 segments (a unit under a house) is not
named by this page. The local network standard reads the segments after an occupant's tenth
as an address in that occupant's own tree, the local domain of its system sandbox, written
without its root (`docs/standards/mpi/system-tree.md` §2; a store the package makes keeps
one, and no hosted instance does yet): beneath an occupant the registrar mints nothing, and
the address there belongs to the occupant.

## What a profile packages

An `administrative_entity` profile row is a package of three things: the **region msn**
(`rf.3-1-11`, `region_polygon_ref`), the **government's msn** (`rf.3-1-2`, `msn_id`), and
through the region msn the **geometry** — the boundary document NAMED for the region node.
The row's title (`<kind>_of_<name>`) and jurisdiction (`rf.3-1-10`) say which government.
The profile is how the three are bound; it is not itself an address.

## The seat rule

A government whose seat address IS sourced is **occupant 1 at its seat house**: a
10-segment msn ending `-1` whose 9-segment parent is a defined house in the government's own
municipality (a city hall, a township hall, a courthouse in the county seat). The street and
house nodes exist in the name tables because the address was sourced; the government is the
first entity listed there. Read from the msn alone: ten segments ending `-1` at an address
that a profile names is a government, not the region.

Thirty-three municipal governments sit this way (Summit County's, plus Middlefield). A county
government whose courthouse is sourced sits the same way, at the courthouse house in the seat
municipality. The government of a region is the profile row whose `region_polygon_ref` names
that region (`signup_opening.seat_house_for`), never the first placed government whose msn
begins with the region's: under a county that is a town hall.

**Sourcing a seat** (`fnd_app/scripts/source_government_seat.py`, each seat with its
source): the street and house are found by title under the seat town or minted, and the
government moves there as occupant 1. Until then the region msn held two denotations — the
region and the government — and only the government moves: a citation moves when its field
is `msn_id` and its row is labelled with the government's title (its profile row, its card,
an AgNet sponsor profile `county_of_<x>.administrative_sponsor`). Everything else that cites
the region msn — outlines, name tables, `region_polygon_ref` (on the government's own row
too), stage calendars, service areas — stays, counted. On Summit County that was 3 cells
moving and 92 staying.

## Entities at their address

A natural or legal entity is an **occupant of the house it is at**: the street under its
town, titled `<words>_<suffix>` (`akron_cleveland_road`, `east_hines_hill_road` — suffixes
and directions spelled out), the house under the street, titled `<number>_<street>`
(`5567_akron_cleveland_road`), and the entity under the house. A street or house the name
tables already hold is found by its title and reused; one they do not hold is minted, the
street first. (Operator, 2026-11-28: *"their msn_id's can be kept at their actual addresses
from now on".*) The door is `registrar_entity_runtime.register_entity` (`street`, `number`,
`town`); a house the registrar holds may be named directly instead.

A legal entity with a legal address and a mailing address has both as msns; the msn that
names the entity — the one a profile names — is the **legal** one.

## Entities placed in their town — only when the address is not known

An entity whose own street address is not known or not published — a person who has given
only a town, or an organization that asks — is an **occupant of its town's seat house**,
after the government at occupant 1: the government first, then the natural and legal entities
placed in that town. Read from the msn alone, ten segments under a seat house name an entity
in that town and say nothing about its street. A town whose seat is not sourced places no one
this way until its seat is; the seat is never invented to make room (a street address still
places an entity there).

An entity whose only known place is a **county** sits the same way one level up: an occupant
of the county's seat house (its courthouse in the county seat), after the county government.
It is never a node directly under the county, whose children are municipal classes; every
entity keeps occupant depth. (Operator, 2026-11-29: a business known only as "under Stark
County".)

## The unknown-seat rule — never invent

A government whose seat address is NOT sourced has **no msn of its own**. Its profile row's
`msn_id` is the **region msn** — 7 segments for a municipality, 5 for a county — which is
legible from the msn alone as "a region whose government is not yet placed". The region msn
is a node that exists; `<place>-1-1-1` under a street and a house that nothing defines is not
an address, and a profile is never minted there. A place is never refused a profile because
some listing occupies some slot: the region msn is the place itself.

When a seat is sourced later, the row **re-keys** to the seat address (occupant 1 at the seat
house) by the re-key discipline below; if occupant 1 at that house is already a listing, the
re-key refuses and reports it rather than moving the listing.

Today: 88 county profiles and every municipal profile without a sourced seat carry their
region msn. The ingests (`fnd_app/scripts/ingest_municipal_boundaries.py`,
`fnd_app/scripts/ingest_ohio_county_administrations.py`) mint at the region msn and nowhere
else.

## The county-equivalent rule — one depth everywhere

Segment 5 is always the county or its equivalent: a parish, a borough, an independent city,
a Census planning region, the District of Columbia itself. A state that has no counties still
has a county-equivalent level, so that a 9-segment msn is a house in Virginia as it is in
Ohio.

The county-equivalent for an address is **sourced from the US Census**, per house (the Census
geocoder's county for that address; each row cites its request URL and matched address). A
municipality's subtree moves only when every house under it resolves to one
county-equivalent; otherwise that subtree is refused and reported, never guessed. The
county's **ordinal** is its rank by GEOID among the state's county-equivalents in the Census
Gazetteer counties file — alphabetical for ordinary counties, independent cities appended —
which is the rule Ohio's and Florida's existing county nodes already keep (Summit 77,
Cuyahoga 18; Broward 6, Escambia 16, Palm Beach 50; `insert_county_equivalents.CONTROLS`
checks these before deriving anything). The county node's label is the Gazetteer name as a
slug (`hall_county`, `alexandria_city`, `western_connecticut_planning_region`). Where the
Census has replaced counties (Connecticut's planning regions, 2022), the Census's current
county-equivalent is used.

Ohio's one documented exception stands: Franklin County sits at ordinal 1 (capital-first),
and six counties sit one below their rank (`ingest_ohio_county_administrations.py`); a rank
is a filing choice there too, and this page does not re-open it.

## What is NOT readable from an msn

- **Municipal class.** Segment 6's ordinal means city, village or township differently from
  county to county (it is minting order). Whether a place is a city, a village or a township
  is read from the gazetteer label (`hudson_city`, `bath_township`) or the profile's
  jurisdiction cell, never from the msn. (The operator's later per-county sandbox plan may
  revisit this; it is not renumbered now.)
- **Street 1 and house 1 reserve nothing.** Street and house ordinals are minting order. A
  listing at `<place>-1-1-1` is a listing; a government is legible as occupant 1 at a house
  its profile names, not by sitting on ordinal 1 of anything.
- **Ordinals above the county** (which county is 77) are filing choices with a documented
  rule, not facts about the place.

## How a re-key is done

A document's id is the hash of its rows, so changing one msn cell is a **re-key** of that
document, and every citation of the old msn in every other document must follow. The
discipline, implemented once in `fnd_app/scripts/_msn_rekey.py`:

1. **Discover the rows**; never hardcode an address. A row is judged by what it says against
   the name tables as they stand.
2. **Count every citation** of each moving msn across the whole tenant, by document and by
   the marker before the cell (with the field registry's name for that marker beside it):
   `rf.3-1-2` cells in the profile and card documents, event-log host cells, channel sponsor
   rows, boundary documents' seat cells, `document_metadata`, `document_row_appends`,
   `documents.msn_id`. A whole-cell citation is accounted and rewritten; a citation in any
   other position (embedded in a string, in a tail label, in metadata, in an appends delta,
   as an instance's own msn) **refuses the plan**. A new msn that would collide with an
   address something else still carries refuses the plan.
3. **Write through the flip cascade** (`fnd_app/scripts/flip_document_identity.py`:
   `compute(transforms=)` → `apply` → `verify`): the rewritten rows, each citer's `hy.`
   magnets, in citation order, in one transaction, after a retained backup
   (`fnd_app/scripts/_authority_backup.py`). A metadata change goes through the replace
   door (`replace_documents_efficient`) and its own cascade; none has been needed.
4. **I7/I8 unchanged**: the invariant findings of every rewritten document are counted
   before and after and must be equal (`micyte/core/mss/invariants.py`).
5. **Rescan**: after the write, every old msn is gone from every payload (except an address
   that is also a new one) and every new msn is present as often as planned; magnets are
   counted by hash and by row.
6. **Rehearse on a `VACUUM INTO` copy** first, record times, peak RSS and counts; the live
   write is the operator's window: portal stopped (`--live` refuses while the unit is
   active), `MOS_CANONICAL_HASH=mss_binary_v4` in the environment, backup first, full
   rescan after, then the public projections republished (`publish_micyte_registry`,
   `export_micyte_mss_offering`, `export_registrar_geojson`).

## History

- 2026-07-28 `audit_msn_structure.py`: the tree checked against itself (placeholder
  streets, shadow streets, undefined ancestors).
- 2026-10-13: 2,163 municipal profiles minted at `<place>-1-1-1`; 68 refused for an occupied
  slot. 2026-10-16 read-only audit: 2,131 of them under nodes nothing defines; in the 68,
  street 1 / house 1 was a listing's own address. The withdrawn re-key (#266/#267) would have
  moved listings off their addresses. Proposal:
  the operator's plan `TASK-2026-10-16-001.samras-msn-structure-convention.plan.md`
  (agentic records, outside this repository).
- 2026-10-18: this page; decisions D1 (unknown seat → region msn), D2 (class ordinal not
  renumbered), D3 (county-equivalent inserted from the Census), D4 (street 1 / house 1 not
  reserved).
- 2026-11-28: entities at their own address first (street and house found by title or
  minted); the town seat only when the address is not known.
- 2026-11-29: seats sourced for Cleveland (city hall) and the Summit and Stark County
  courthouses; an entity known only by its county sits in the county's seat house; the seat
  lookup joins on `region_polygon_ref`.
