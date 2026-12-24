"""The theme library — every portal theme a datum document in one shared sandbox.

``theme/anchor``        the rudis, the lcl structure, the title chain and the colour chain
                        (:mod:`micyte.core.datum_ops.theme`). AUTHORED, as the glyph
                        library's is, and declared first as the ``THEME`` namespace in
                        ``field_registry`` so every reader resolves its fields by name.
``theme/local_domain``  the base structure every sandbox starts with.
``theme/<id>``          one document per theme: a colour per token, read by label.

A host reads the library with :func:`read_themes` and hands the page what it found. Nothing
in the shell knows a theme's colours: the stylesheet's ``:root`` holds one palette as the
GROUND a page has before any theme applies, because a page cannot have no colours; every
choice beyond that ground is a document here.

:data:`SEED_THEMES` is what a library is MINTED from, and nothing else reads it. It is not
a fallback — a store with no library offers no themes and draws the ground — because a
default set in code cannot be unset by anyone who does not ship code. The five themes the
shell's stylesheet carried as classes until 2026-11-25 are its contents, value for value.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from micyte.core.datum_ops import field_registry as fr
from micyte.core.datum_ops import theme as codec

#: The sandbox that holds the library, in whichever instance keeps it.
THEME_SANDBOX = "theme"
TENANT = "fnd"

#: The tokens a theme sets, each one a custom property of the shell's stylesheet (without
#: its ``--``). APPEND-ONLY: a theme reads its colours by name, so a token added here is one
#: a theme may now carry, and an old theme that lacks it leaves the ground's value showing.
#: Every renderer's palette derives from these fourteen (``--pdg-*``, ``--atlas-*`` are
#: ``var()`` and ``color-mix()`` of them), which is why they and nothing else are the theme.
THEME_TOKENS: tuple[str, ...] = (
    "paper", "paper2", "ink", "ink2", "coal", "coal2", "line", "accent", "accent2",
    "moss", "held", "notice", "danger", "accent-fg",
)

#: The theme the stylesheet's ``:root`` draws: the ground's name, so a person who picks it
#: and a person who has picked nothing see the same page.
GROUND_THEME = "paper"

#: Paper's secondary ink was #888888 until 2026-12-06: 3.0:1 on the page, 2.8:1 on a panel.
#: A library minted before that still holds it; the page holds any theme's ink2 to 4.5:1
#: where it applies one (portal.js `legible`), so both read.
_GROUND = ("#f0eedc", "#e8e5d0", "#464646", "#66655e", "#2f2f2f", "#3a3a3a", "#afafaa",
           "#1e6c93", "#5a9bb5", "#1f883d", "#b5762a", "#b4791f", "#d73a49", "#ffffff")
_GROUND_STATES = _GROUND[9:]  # moss, held, notice, danger, accent-fg: two themes keep them


def _palette(values: Iterable[str]) -> tuple[tuple[str, str], ...]:
    values = tuple(values)
    if len(values) != len(THEME_TOKENS):
        raise ValueError(f"a seed sets all {len(THEME_TOKENS)} tokens, not {len(values)}")
    return tuple(zip(THEME_TOKENS, values, strict=True))


#: What a library is minted from (see the module's docstring), in the order a picker lists
#: them. Ocean and forest never set the five state colours and showed the ground's; their
#: seeds say so rather than inventing values nobody chose.
SEED_THEMES: dict[str, tuple[tuple[str, str], ...]] = {
    "paper": _palette(_GROUND),
    "ocean": _palette(("#e7f3f7", "#d9ebf1", "#1e3b45", "#4f6f7a", "#17343e", "#1f4753",
                       "#8fb5c3", "#0b7ea5", "#4aa7c7", *_GROUND_STATES)),
    "forest": _palette(("#e9f0e6", "#dce8d6", "#2b3b2c", "#5c715c", "#213126", "#2a3f2f",
                        "#9fb09f", "#2d7a4c", "#57a16f", *_GROUND_STATES)),
    "midnight": _palette(("#202733", "#283141", "#dbe5f5", "#93a6c3", "#121722", "#1a2231",
                          "#41506c", "#79a6ff", "#9cc0ff", "#57ab5a", "#d49a52", "#dba54a",
                          "#e5534b", "#121722")),
    "spore": _palette(("#16130e", "#1e1a13", "#ece5d4", "#a79b84", "#0f0d0b", "#191510",
                       "#332b20", "#c68a3d", "#9d78b4", "#7f9066", "#c68a3d", "#d1a052",
                       "#b86b5d", "#16130e")),
}


# --- the anchor ---------------------------------------------------------------------------

#: The layer-0 base, in the canonical rudi order, carried whole: the MSS closure rule
#: includes every preceding rudi "even if not used directly", and the twelfth (``octet``)
#: is in every anchor since 2026-08-23.
RUDIS: tuple[str, ...] = (
    "time-ordinal-position", "time-incramental-unit",
    "spacial-ordinal-position", "spacial-incramental-unit",
    "nominal-ordinal-position", "nominal-incramental-unit",
    "mass-ordinal-position", "mass-incramental-unit",
    "fiat-currency-unit", "photon-particle-unit", "json-file-unit", "octet",
)
NOP = "0-0-5"   # nominal-ordinal-position: what a SAMRAS structure roots on
NIU = "0-0-6"   # nominal-incramental-unit
PPU = "0-0-10"  # photon-particle-unit

#: ``(address, reference, magnitude, label)``. The colour chain is the codec's; the title
#: chain and the Boolean parent are the glyph library's rows, at the same addresses, so a
#: title or a flag means the same thing in both libraries.
ABSTRACTIONS: tuple[tuple[str, str, str, str], ...] = (
    ("1-1-1", PPU, "256", "photon-bacillete-256"),
    ("1-1-2", NIU, "256", "nominal-bacillete-256"),
    ("1-1-3", NIU, "2", "nominal-bacillete-2"),
    ("2-1-1", "1-1-1", "256", "photon-baciloid-256-256"),
    ("2-1-2", "1-1-2", "64", "niu-baciloid-256-64"),
    ("3-1-1", "2-1-1", "256", "photon-baciloid-256-256-256"),
    ("3-1-3", "2-1-2", "0", "title-babelette"),
    ("4-1-1", "3-1-1", "1", "photon-babeloid-256-256-256-1"),
    ("5-1-1", "4-1-1", "0", "colour-babelette"),
)
LCL_MAGNITUDE_ADDR = "1-1-4"
LCL_SPACE_ADDR = "2-0-1"
LCL_BABELETTE_ADDR = "3-1-13"


def anchor_rows(node_set: set[str]) -> tuple[Any, ...]:
    """Every anchor row, the lcl magnitude COMPILED for ``node_set`` through the helper
    every live write uses (it round-trip-asserts inside)."""
    from micyte.core.datum_documents import AuthoritativeDatumDocumentRow
    from micyte.core.datum_ops.samras_deps import recompiled_magnitude_raw

    def row(address: str, head: list, label: str) -> AuthoritativeDatumDocumentRow:
        return AuthoritativeDatumDocumentRow(datum_address=address, raw=[head, [label]])

    rows = [row(f"0-0-{index}", [f"0-0-{index}", "~", "0-0-0"], label)
            for index, label in enumerate(RUDIS, start=1)]
    placeholder = row(LCL_MAGNITUDE_ADDR, [LCL_MAGNITUDE_ADDR, NOP, "0"], "lcl-SAMRAS")
    rows.append(row(LCL_MAGNITUDE_ADDR, recompiled_magnitude_raw(placeholder, node_set)[0],
                    "lcl-SAMRAS"))
    rows.append(row(LCL_SPACE_ADDR, [LCL_SPACE_ADDR, "~", LCL_MAGNITUDE_ADDR],
                    "SAMRAS-space-lcl"))
    rows.append(row(LCL_BABELETTE_ADDR, [LCL_BABELETTE_ADDR, LCL_SPACE_ADDR, "0"],
                    "SAMRAS-babelette-lcl_id"))
    for address, reference, magnitude, label in ABSTRACTIONS:
        rows.append(row(address, [address, reference, magnitude], label))
    return tuple(sorted(rows, key=lambda r: _order(r.datum_address)))


def _order(address: str) -> tuple[int, ...]:
    return tuple(int(part) for part in str(address).split("-") if part.isdigit())


# --- the documents ------------------------------------------------------------------------

def _document(msn_id: str, name: str, rows: tuple, *, role: str) -> Any:
    from micyte.core.datum_documents import AuthoritativeDatumDocument
    from micyte.core.document_naming import format_canonical_document_id
    from micyte.core.mss import compute_mss_hash

    def build(version: str) -> AuthoritativeDatumDocument:
        return AuthoritativeDatumDocument(
            document_id=format_canonical_document_id(
                prefix="lv", msn_id=msn_id, sandbox=THEME_SANDBOX, name=name,
                version_hash=version),
            source_kind="sandbox_source",
            document_name=f"{name}.json",
            relative_path=f"{THEME_SANDBOX}/{name}.json",
            canonical_name=name,
            tool_id=THEME_SANDBOX,
            is_anchor=(name == "anchor"),
            rows=rows,
            document_metadata={"role": role, "authored_by": "micyte.ui.themes"},
        )

    return build(compute_mss_hash(build("0" * 64))["version_hash"])


def theme_document(msn_id: str, theme_id: str, colours: Iterable[tuple[str, str]]) -> Any:
    """One theme as the document that holds it, under ``msn_id``'s ``theme`` sandbox."""
    from micyte.core.datum_documents import AuthoritativeDatumDocumentRow

    if not codec.TOKEN_NAME.fullmatch(str(theme_id or "")) or "-" in str(theme_id):
        raise codec.ThemeError(f"{theme_id!r} is not a theme id (lowercase letters and "
                               "digits; the id is the document's name)")
    rows = tuple(AuthoritativeDatumDocumentRow(datum_address=raw[0][0], raw=raw)
                 for raw in codec.rows_of(codec.Theme(tuple(colours))))
    return _document(msn_id, theme_id, rows, role="theme")


def library_documents(msn_id: str, seeds: dict[str, Any] | None = None) -> tuple[Any, ...]:
    """The whole library for ``msn_id``: anchor, local domain, then a document per theme,
    in the order they are written (all in one transaction)."""
    from micyte.core import instance_baseline as baseline
    from micyte.core.datum_ops import local_domain as ld
    from micyte.core.instances import prettify_token

    msn = str(msn_id or "").strip()
    if not msn:
        raise ValueError("a library is kept by an instance: msn_id is required")
    log_rows = baseline.seeded_local_domain_rows(
        fr.THEME, label=THEME_SANDBOX,
        identity=(prettify_token(THEME_SANDBOX), ld.DEFAULT_GLYPH))
    nodes = {str(r.raw[0][2]) for r in log_rows}
    anchor = _document(msn, "anchor", anchor_rows(nodes), role="sandbox_anchor")
    log = _document(msn, baseline.LCL_DOCUMENT, tuple(log_rows), role="local_domain_log")
    themes = tuple(theme_document(msn, theme_id, colours)
                   for theme_id, colours in (seeds if seeds is not None else SEED_THEMES).items())
    return (anchor, log, *themes)


class LibraryHeld(RuntimeError):
    """The store already keeps a theme library; there is one per store."""


def write_library(store: Any, msn_id: str, seeds: dict[str, Any] | None = None) -> tuple[Any, ...]:
    """Write the whole library into ``store`` under ``msn_id`` in ONE transaction, and
    return what was written.

    Refuses a store in which any instance already holds the ``theme`` sandbox: a second
    library would make the shared read answer one instance's themes to that instance and
    nobody's to the rest, and finishing a half-made one is not a seed's job. One
    transaction because an anchor whose magnitude denotes a tree that is not there is the
    half-state nothing later would report.
    """
    held = tuple(store.read_documents_by_sandbox(tenant_id=TENANT, sandbox=THEME_SANDBOX))
    if held:
        said = "1 document" if len(held) == 1 else f"{len(held):,} documents"
        raise LibraryHeld(f"this store already keeps a theme library ({said}); edit its "
                          "themes rather than seeding another")
    documents = library_documents(msn_id, seeds)
    store.replace_documents_efficient(
        tenant_id=TENANT, replacements=[(None, document) for document in documents])
    return documents


# --- the reader ---------------------------------------------------------------------------

def read_themes(engine: Any) -> dict[str, Any]:
    """The library as a page takes it: ``{"themes": [{id, title, tokens}], "refused":
    [{id, reason}], "error": str}``.

    The ground's theme first, then by title. A document that does not decode is REFUSED by
    name and the rest are still answered; a store with no library answers no themes.
    Read as a shared sandbox (disambiguate, never narrow), so every instance in the store
    sees the one that keeps it.
    """
    from micyte.core.instances import prettify_token
    from micyte.tools._archetype import read_sandbox_catalog

    documents, error = read_sandbox_catalog(engine, tenant_id=TENANT, sandbox=THEME_SANDBOX)
    themes: list[dict[str, Any]] = []
    refused: list[dict[str, str]] = []
    for document in documents:
        rows = getattr(document, "rows", ()) or ()
        if not codec.is_theme(rows):
            continue  # the anchor, the local domain
        name = str(getattr(document, "canonical_name", "") or "")
        try:
            colours = codec.theme_of(rows).as_dict()
        except codec.ThemeError as exc:
            refused.append({"id": name, "reason": str(exc)})
            continue
        themes.append({"id": name, "title": prettify_token(name), "tokens": colours})
    themes.sort(key=lambda t: (t["id"] != GROUND_THEME, t["title"]))
    return {"themes": themes, "refused": refused, "error": error}


def page_themes(engine: Any, *, chosen: str = "", door: str = "") -> dict[str, Any]:
    """What a page carries (``#v2-portal-themes``): the themes, the theme the person's own
    instance chose (``chosen``, kept only if the library holds it), and the path a new choice
    is saved through (``door``; ``""`` when this page can keep a choice in the browser only).
    A refusal is the library's to report (``read_themes``, ``python -m micyte.ui themes``),
    not the page's."""
    themes = read_themes(engine)["themes"]
    ids = {theme["id"] for theme in themes}
    return {"themes": themes, "chosen": chosen if chosen in ids else "",
            "door": door if themes else ""}


__all__ = [
    "ABSTRACTIONS", "GROUND_THEME", "RUDIS", "SEED_THEMES", "THEME_SANDBOX", "THEME_TOKENS",
    "LibraryHeld", "anchor_rows", "library_documents", "page_themes", "read_themes",
    "theme_document",
    "write_library",
]
