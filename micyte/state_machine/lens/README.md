# Lens

Authority: stateless codec layer used at the staging boundary.

`micyte/state_machine/lens/` defines display/canonical transforms that are intentionally separate from mutation decision logic.

## Contract

Every lens provides (`base.Lens`):

- `decode(canonical_value)` -> display value
- `encode(display_value)` -> canonical value
- `validate_display(display_value)` -> validation issue list

## Lenses are declarations

There is no class per lens. `lenses.json` declares every lens as steps from the closed set in
`micyte/core/datum_ops/lens_transforms.py`; `declared.DeclaredLens` runs one, and
`declared.lenses_of` refuses a declaration that names a step outside the set. The browser runs
the same declarations (`micyte/ui/static/v2_portal_lens.js`, `MyCiteLens`), held to the same
answers. Writing a lens: `docs/wiki/81-lens-authoring-guide.md`.

Declared: `identity` (the fallback), `trimmed_string`, `numeric_hyphen`, `binary_text`,
`samras_title`, `email_address`, `secret_reference`, `fiat_cents`, `label`.

## Datum Lens Resolution

- `registry.py` builds a bounded `DatumLensRegistry` from the declarations' `bindings`.
- The registry prefers:
  - a lens named by a hyphae flag
  - then recognized datum family
  - then overlay kind
  - then generic primary value kind
- This keeps human-readable workbench projection modular without changing canonical row identity or mutation semantics.

## Usage Pattern

1. UI captures display value.
2. Lens validates and encodes display value.
3. `StagingArea` stores encoded canonical value.
4. Staging compiler emits NIMM manipulation envelope.
5. Runtime lifecycle (`validate`/`preview`/`apply`) uses envelope as mutation intent.
