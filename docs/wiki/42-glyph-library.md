# 42 — The glyph library

> Status: as-built
>
> [← Overview](00-overview-and-glossary.md)

A glyph is a datum document whose rows decode to one SVG path `d` attribute; it is how icons are stored in the MOS store.

The codec is [`micyte/core/datum_ops/glyph.py`](../../micyte/core/datum_ops/glyph.py).

## Grammar

One `M` per path, then `A` (arc) and `L` (line) commands in any order, and at most one `Z`, last. `C`, `Q`, `H`, `V`, relative (lower-case) commands and a second `M` are refused, because every admitted command must be stored as rows of a fixed arity and re-emitted unchanged.

Two properties are fixed, not stored:

| Property | Value |
|---|---|
| Arc x-axis rotation | `0` |
| Colour | The host's `currentColor` |

## Rows

A path cites its rows in order. Its first citation of a point row is its `M`; every later citation of a point row is an `L` to that point; a path that closes cites its own `M` row once more, last, which reads back as `Z`, so the start is written once.

| Rows | Cells | What it is |
|---|---|---|
| `5-1-N` | grid point | a point: a path's `M`, or an `L` |
| `5-5-N` | rx, ry, large, sweep, grid point | one `A` |
| `6-0-N` | `~`, then row references | one path: its `M`, its commands, its `M` again when it closes |
| `7-1-N` | path, fill bit | that path, filled or not |
| `8-0-1` | `~`, then paths | the drawing |
| `9-1-1` | drawing, path count | the document's top datum |

Lines arrived on 2026-12-02. Before then a straight edge was a near-flat arc (a radius-512 arc over 400 units bows by 40), and a glyph drawn with arcs only encodes to the same rows it always did.

## Coordinates

Drawings are in a 512×512 grid.

- A point is 18 bits (262,144 positions, 0 to 511 on each axis).
- A length is 9 bits and is stored as `value − 1`, so it addresses 1 to 512. A stored `111111111` (511) is a length of 512.

Both are chains off the spatial rudi `0-0-4`. The grid chain is four deep, so its babelette is at `4-1-N` and a glyph's own rows begin at layer 5. The value group of a row is its tuple count.

## Theming

The portal draws icons from one sprite by external `<use>`. Inside an external `<use>`, CSS `fill` and `stroke` from the page have no effect; only `color` reaches the drawing, which is why colour is fixed to `currentColor`. A `<use>` that names a symbol the sprite does not contain draws nothing and reports nothing, so the sprite's contents are listed in one table, [`micyte/state_machine/portal_shell/icon_sprite.py`](../../micyte/state_machine/portal_shell/icon_sprite.py), and `test_portal_icon_sprite` rebuilds the sprite and compares it byte for byte.

## Where glyphs live

The host's glyph library is a sandbox with two branches, icons and documents; an icon is drawn at rail size and a document mark at 512×512. `fnd_app/scripts/bootstrap_glyph_sandbox.py` creates it and `fnd_app/scripts/seed_glyph_library.py` fills it.

Every local domain holds copies of the eleven canonical drawings (`CANONICAL_GLYPHS` in [`micyte/core/datum_ops/local_domain.py`](../../micyte/core/datum_ops/local_domain.py)) under its `glyphs` branch, in this slot order: circle, disc, dot, ring, square, document, folder, anchor mark, log, link, code brackets. They are copies, so a sandbox draws its icons without reaching the host. Every node definition row names a glyph: ordinary nodes default to `circle`, structural nodes use the fixed choices in `STRUCTURAL_GLYPHS`.

## Authoring a glyph

Draw inside a 512×512 box with one `M` per path, then arcs and straight lines. A curve the grammar lacks (a Bézier) must be re-expressed as arcs; a straight edge is an `L`, and a closed shape ends with `Z`.
