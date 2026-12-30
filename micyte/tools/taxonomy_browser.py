"""The Almanac's taxa browser: the txa tree, searched, with a profile per taxon.

The portal half of ONE browser (TASK-2026-10-19-001 D5). `build_dataset` assembles the
`micyte.almanac.taxonomy.v1` payload from the store — every txa node with its parent, its
level (read by :mod:`micyte.domains.taxonomy.rank`, and said to be inferred unless a
classifier row states it), its child count, and the datum-doc-derived profiles the taxonomy
sandbox's collections hold (the plantae entry, by artifact slot). The renderer is
`v2_portal_almanac.js`, loaded as a shell module on first use; micyte.com vendors it and
draws the file `fnd_app/scripts/publish_micyte_almanac.py` writes with this same function.

This REPLACES the retired `taxonomy_domain` viewer as the tool that draws the shared
taxonomy; `taxa_product_table` keeps importing that module's icon machinery, which is why
the module stays.

WHAT IS SAID BESIDE THE TREE (2026-12-28). Two documents of the sandbox add to a row without
changing the tree: `taxon_classifiers` (:mod:`micyte.domains.taxonomy.classifiers`) and
`photo_credits` (:mod:`micyte.domains.taxonomy.credits`). A taxon marked as a group whose
members can interbreed carries ``x``; everything beneath it carries ``xr``, the group it
crosses within; the group and its named members carry ``xn``, how such a group is written.
A profile whose photograph has a complete credit carries ``credit``. Every key is additive:
a dataset with neither document is the dataset as it was.
"""

from __future__ import annotations

import unicodedata
from typing import Any

from micyte.agro.season_window import Crop, Place, season_window
from micyte.agro.stage_calendar import STAGES, month_day, ordinal_of_qc
from micyte.core.datum_ops.datum_resolve import as_text
from micyte.domains.taxonomy import classifiers as _cl
from micyte.domains.taxonomy import credits as _cr
from micyte.domains.taxonomy.rank import RANKS, infer_ranks
from micyte.engine import Engine, as_engine, engine_handed
from micyte.ports.tool_package import DocumentRequirement, ToolRequirement
from micyte.state_machine.portal_shell.shell_schemas import WORKBENCH_UI_TOOL_ROUTE

from ._registry import register

TOOL_ID = "taxonomy_browser"
SCHEMA = "micyte.almanac.taxonomy.v1"
CONTAINER = "almanac"
_SANDBOX = "taxonomy"
#: The sandbox whose tree this draws, for a reader outside this module (a channel's taxa tab).
SANDBOX = _SANDBOX
_TENANT_DEFAULT = "fnd"
#: The documents the season half reads. Both minted 2026-11-02; both optional, because an
#: instance whose store predates them must still draw the tree.
_CALENDAR_DOC = "stage_calendar"
_SEASONS_DOC = "taxon_seasons"
#: How many segments of an instance's msn name its county region. The county is the msn's
#: own prefix, so the place a farm asks about is derivable from WHERE IT STANDS and needs no
#: second fact to keep — an instance five segments deep in the county's subtree is in that
#: county. No address is written here: this package ships publicly and a live msn in it is a
#: disclosure (`test_public_package_has_no_live_instances`).
_COUNTY_SEGMENTS = 5
_SEASON_NOTE = (
    "When each season stage falls in each county (NOAA 1991-2020 normals over the "
    "registrar's own boundaries), and the window a crop cites between two of them. A "
    "stage is a day of the quadrennium, so one crop row is true in all 88 counties. A "
    "taxon with no window recorded answers `unknown` — it is neither offered nor hidden.")
_NOTE = ("The Almanac's dataset: the network's biological-classification datum (the shared "
         "`taxonomy`/`txa`), one node per row with its level and its parent, and the "
         "datum-doc-derived profiles a taxon carries. Levels marked `inferred` are read off "
         "the name and the neighbours, not stored; `stored` ones are the record's own. "
         "`x` marks a group whose members can interbreed, `xr` on a row names the group it "
         "crosses within, and `xn` is how that group and its members are written.")


def _letters(name: Any) -> str:
    """The letters and digits ``name`` is made of, in lower case: what two spellings of one
    name share (``cirneco_dell_etna`` and ``Cirneco dell'Etna``, ``md_2`` and ``MD-2``)."""
    folded = unicodedata.normalize("NFKD", as_text(name).lower())
    return " ".join("".join(ch if ch.isascii() and ch.isalnum() else " "
                            for ch in folded if not unicodedata.combining(ch)).split())


def _node_row(n: dict[str, Any], rank: tuple[str, str], child_count: int) -> dict[str, Any]:
    """One node as the dataset carries it. ``sci`` is the tree's title where the name shown
    says something else (``tomato`` beside ``solanum_lycopersicum``); a title that only
    spells the same name the tree's way is not a second name and is not sent as one."""
    sci = as_text(n.get("scientific_name")).strip()
    display = as_text(n.get("label")).strip() or sci or as_text(n.get("full_slug"))
    row: dict[str, Any] = {
        "id": as_text(n.get("full_slug")), "p": as_text(n.get("parent_slug")),
        "d": int(n.get("depth") or 0), "name": display, "rank": rank[0], "rs": rank[1],
        "c": child_count,
    }
    if sci and _letters(sci) != _letters(display):
        row["sci"] = sci
    return row


def _plantae_profiles(engine: Engine, *, msn: str, tenant_id: str) -> dict[str, dict[str, Any]]:
    """``{txa_id: {"name", "lcl_id", "label"?, "collection"}}`` from every collection the
    taxonomy sandbox holds; first collection wins per taxon (the reference-index rule)."""
    engine = as_engine(engine)
    from micyte.core import archetypes as arc
    from micyte.core.datum_ops import field_registry as fr
    from micyte.core.datum_ops import local_domain as ld
    from micyte.core.datum_ops.plantae_profile import read_collection
    from micyte.core.instance_scope import use_instance

    store = engine.store
    with use_instance(msn):
        documents = list(store.read_documents_by_sandbox(
            tenant_id=tenant_id, sandbox=_SANDBOX, msn_id=msn))
    collections = [d for d in documents
                   if (getattr(d, "document_metadata", None) or {}).get("collection")]
    if not collections:
        return {}
    tree = next((d for d in documents if d.canonical_name == "lcl_domain"), None)
    labels = ({node: entry.label for node, entry in ld.read_log(tree).entries.items()}
              if tree is not None else {})
    registry = arc.registry_for(store.read_documents_by_sandbox(
        tenant_id=tenant_id, sandbox=arc.ARCHETYPE_SANDBOX))
    namespace = fr.namespace_for_sandbox(_SANDBOX, msn_id=msn)
    out: dict[str, dict[str, Any]] = {}
    for document in collections:
        view = read_collection(document, registry=registry, namespace=namespace, labels=labels)
        for entry in view.entries:
            if not (entry.taxon and entry.slot) or entry.taxon in out:
                continue
            row: dict[str, Any] = {"name": entry.name, "lcl_id": entry.slot,
                                   "collection": view.name}
            if entry.photograph and entry.photograph != entry.slot:
                row["label"] = entry.photograph
            out[entry.taxon] = row
    return out


def _beside_the_tree(engine: Engine, *, msn: str, tenant_id: str,
                     ) -> tuple[dict[str, frozenset[str]], dict[str, _cr.Credit]]:
    """``(marks, credits)``: what the sandbox's classifier rows attach to each taxon, and what
    each photograph slot is owed. Both empty where the sandbox holds neither document.

    Read through the door the tree comes through (`read_sandbox_catalog`), which
    disambiguates and never narrows: the taxonomy is one instance's and every instance
    reads it, so the marks are the same whoever asks.
    """
    engine = as_engine(engine)
    from micyte.core.datum_ops import field_registry as fr
    from micyte.core.datum_ops import local_domain as ld
    from micyte.core.datum_ops.datum_resolve import decode_label
    from micyte.tools._archetype import read_sandbox_catalog

    held, problem = read_sandbox_catalog(engine, tenant_id=tenant_id, sandbox=_SANDBOX)
    if problem:
        return {}, {}
    documents = {str(getattr(d, "canonical_name", "")): d for d in held}
    marked = documents.get(_cl.CLASSIFIER_DOCUMENT)
    credited = documents.get(_cr.CREDITS_DOCUMENT)
    if marked is None and credited is None:
        return {}, {}
    try:
        namespace = fr.namespace_for_sandbox(_SANDBOX, msn_id=msn)
    except KeyError:
        return {}, {}
    mark = {name: fr.marker_in(namespace, name)
            for name in ("txa_id", "lcl_id", "title", "nominal")}
    marks: dict[str, frozenset[str]] = {}
    if marked is not None:
        tree = documents.get("lcl_domain")
        labels = ({node: entry.label for node, entry in ld.read_log(tree).entries.items()}
                  if tree is not None else {})
        marks = _cl.read_marks(marked.rows, txa_marker=mark["txa_id"],
                               lcl_marker=mark["lcl_id"], labels=labels)
    credits = (_cr.read_credits(credited.rows, markers=mark, decode_title=decode_label,
                                decode_nominal=decode_label)
               if credited is not None else {})
    return marks, credits


def _crossing(rows: list[dict[str, Any]], titles: dict[str, str],
              marks: dict[str, frozenset[str]]) -> dict[str, list[dict[str, Any]]]:
    """Write ``x``, ``xr`` and ``xn`` onto the rows the marks reach (in place), and answer
    the view attached at each group: ``{group: [{"of", "g", "ids"}, ...]}``.

    The rules are `classifiers.crossing_roots` and `classifiers.attached_view`; this only
    carries their answers onto the dataset, so a browser draws what the rule said and
    derives nothing. A view's taxa are in name order.
    """
    by_id = {row["id"]: row for row in rows}
    marked = _cl.marked_as(marks, _cl.CROSSBREEDING_GROUP) & set(by_id)
    if not marked:
        return {}
    roots = _cl.crossing_roots({row["id"]: row["p"] for row in rows}, marked)
    families: dict[str, str] = {}

    def family_of(root: str) -> str:
        if root not in families:
            current, found = by_id[root]["p"], ""
            while current in by_id and not found:
                if by_id[current]["rank"] == "family":
                    found = titles.get(current, "")
                current = by_id[current]["p"]
            families[root] = found
        return families[root]

    for node, root in roots.items():
        row = by_id[node]
        if node in marked:
            row["x"] = 1
        if root != node:
            row["xr"] = root
        written = _cl.crossing_name(titles.get(node, ""), root_title=titles.get(root, ""),
                                    family_title=family_of(root))
        if written:
            row["xn"] = written
    children: dict[str, list[str]] = {}
    for row in rows:
        if row["id"] in roots and row["p"] in roots:
            children.setdefault(row["p"], []).append(row["id"])
    for kids in children.values():
        kids.sort(key=lambda node: (as_text(by_id[node]["name"]).lower(), node))
    return {root: [{"of": part["of"], "g": part["group"], "ids": part["taxa"]}
                   for part in _cl.attached_view(root, children, marks)]
            for root in sorted(marked) if roots.get(root) == root}


#: What a profile is called when its taxon sits under no kingdom the tree names.
_PROFILE_KIND = "taxon"


def _profile_kind(taxon: str, parents: dict[str, str], ranks: dict[str, Any],
                  titles: dict[str, str]) -> str:
    """The word a taxon's profile is kept under: the kingdom it sits in (``plantae`` for a
    crop, ``animalia`` for a breed). It was ``plantae`` for every profile while every profile
    was a plant's."""
    current, seen = taxon, 0
    while current in parents and seen <= len(parents):
        if ranks[current][0] == "kingdom":
            return titles.get(current, "").lower() or _PROFILE_KIND
        current, seen = parents[current], seen + 1
    return _PROFILE_KIND


def taxon_profiles(engine: Engine, *, msn: str,
                   tenant_id: str = _TENANT_DEFAULT) -> dict[str, dict[str, Any]]:
    """``{taxon: profile}`` as the dataset carries them under ``plantae``, without the tree:
    what a reader that needs only the profiles (which photographs a channel shows) asks."""
    return _plantae_profiles(engine, msn=msn, tenant_id=tenant_id)


def _season_data(engine: Engine, *, msn: str, tenant_id: str,
                 asked: dict[str, str] | None = None) -> dict[str, Any]:
    """The season half of the payload, or ``{}`` when this store has not been seeded.

    Three things, and the third is the only one that is a JUDGEMENT:

    * ``places`` — every county's ten stages, from `taxonomy/stage_calendar`;
    * ``crops`` — the window a taxon cites, from `taxonomy/taxon_seasons`;
    * ``verdicts`` — what `micyte.agro.season_window` answers for the place and window
      asked about, ONE PER CROP ROW rather than one per taxon. 144 rows answer for 2,975
      nodes because a cultivar inherits its species' window, so emitting a verdict per node
      would be the same 144 answers repeated twenty times and a payload four times the
      size. The renderer walks a node up to its nearest ancestor with a row, which is the
      walk it already does to draw a lineage — and `season_window.windows_by_node` is the
      same rule in the language that owns it.

    The verdict is NOT recomputed in the browser. Three surfaces read this primitive and a
    second implementation in JavaScript would be a fourth that drifts.
    """
    engine = as_engine(engine)
    from micyte.core.datum_ops import field_registry as fr
    from micyte.core.datum_ops import local_domain as ld
    from micyte.tools._archetype import read_sandbox_catalog

    # THE SAME DOOR THE TREE COMES THROUGH, and NOT the requesting instance's own sandbox.
    # The taxonomy is FND's and every instance reads it, so a read keyed on the ACTIVE msn
    # finds nothing for all eight clients — measured across live instances, where the tree
    # drew 4,696 taxa and the season block came back empty on every one of them but the
    # owner's. `read_sandbox_catalog` disambiguates rather than narrows: a sandbox only one
    # instance holds passes through whatever instance is asking, which is exactly the rule
    # the tree above already relies on.
    held, problem = read_sandbox_catalog(engine, tenant_id=tenant_id, sandbox=_SANDBOX)
    if problem:
        return {}
    documents = {str(getattr(d, "canonical_name", "")): d for d in held}
    calendar, seasons = documents.get(_CALENDAR_DOC), documents.get(_SEASONS_DOC)
    if calendar is None:
        return {}
    tree = documents.get("lcl_domain")
    labels = ({node: entry.label for node, entry in ld.read_log(tree).entries.items()}
              if tree is not None else {})
    # With no msn the registry settles it for whoever is in scope, else by the name.
    namespace = fr.namespace_for_sandbox(_SANDBOX, msn_id=msn)
    mark = {f: "rf." + fr.address_in(namespace, f)
            for f in ("txa_id", "lcl_id", "msn_id", "nominal", "ic_stamp")}

    def _pairs(row: Any) -> list[tuple[str, str]]:
        head = row.raw[0] if isinstance(row.raw, list) and row.raw else []
        return [(str(head[i]), str(head[i + 1])) for i in range(1, len(head) - 1, 2)]

    places: dict[str, dict[str, Any]] = {}
    for row in calendar.rows:
        cells = dict(_pairs(row))
        node, stamp = cells.get(mark["msn_id"], ""), cells.get(mark["ic_stamp"], "")
        if not (node and stamp.isdigit()):
            continue
        stage = next((labels.get(value, "") for marker, value in _pairs(row)
                      if marker == mark["lcl_id"] and labels.get(value, "") in STAGES), "")
        if not stage:
            continue
        here = places.setdefault(node, {"n": (row.raw[1] or [""])[0].split(".")[0],
                                        "s": [0] * len(STAGES)})
        here["s"][STAGES.index(stage)] = int(stamp)

    crops: dict[str, dict[str, Any]] = {}
    for row in (seasons.rows if seasons is not None else ()):
        pairs = _pairs(row)
        cells = dict(pairs)
        taxon = cells.get(mark["txa_id"], "")
        if not taxon:
            continue
        cited = [labels.get(value, "") for marker, value in pairs
                 if marker == mark["lcl_id"]]
        stages_cited = [name for name in cited if name in STAGES]
        occupancy = next((name for name in cited if name not in STAGES and name), "")
        days = _decode_ascii(cells.get(mark["nominal"], ""))
        crops[taxon] = {
            "a": stages_cited[0] if stages_cited else "",
            "b": stages_cited[1] if len(stages_cited) > 1 else "",
            "g": int(days) if days.isdigit() else 0,
            "o": occupancy, "k": (row.raw[1] or [""])[0],
        }

    here = "-".join(str(msn).split("-")[:_COUNTY_SEGMENTS]) if msn else ""
    asked = dict(asked or {})
    place_node = as_text(asked.get("place")) or (here if here in places else "")
    opens, closes = as_text(asked.get("from")), as_text(asked.get("to"))
    out: dict[str, Any] = {
        "stages": list(STAGES), "places": places, "crops": crops,
        "here": here if here in places else "",
        "asked": {"place": place_node, "from": opens, "to": closes},
        "note": _SEASON_NOTE,
    }
    if place_node and place_node in places:
        out["verdicts"] = season_verdicts(places, crops, place_node, opens, closes)
        out["dates"] = {stage: "{:02d}-{:02d}".format(*month_day(ordinal_of_qc(day)))
                        for stage, day in zip(STAGES, places[place_node]["s"], strict=True)
                        if day}
    return out


def season_verdicts(places: dict[str, Any], crops: dict[str, Any], place_node: str,
                    opens: str = "", closes: str = "") -> dict[str, dict[str, object]]:
    """One verdict per crop ROW for one place and window, as the dataset's rows carry them.

    What the portal's server emits, and what micyte.com's browser computes for itself with
    the port in `v2_portal_almanac.js` (`judgeAll`), because the site has no server to ask.
    `fnd_app/tests/e2e/test_the_browser_judges_as_the_server_does.py` holds the two equal. A
    window is asked only when BOTH ends are named; one end alone is no window.
    """
    stage_days = {stage: day for stage, day
                  in zip(STAGES, places[place_node]["s"], strict=True) if day}
    place = Place(node=place_node, label=places[place_node]["n"], stages=stage_days)
    window = (opens, closes) if (opens and closes) else None
    return {
        node: season_window(
            Crop(taxon=node, label=str(crop.get("k") or ""),
                 planted_after=str(crop.get("a") or ""),
                 harvested_before=str(crop.get("b") or ""),
                 gestation_days=int(crop.get("g") or 0),
                 occupancy=str(crop.get("o") or "")),
            place, window).to_dict()
        for node, crop in crops.items()}


def _decode_ascii(bits: Any) -> str:
    """An ASCII babelette's plaintext. Empty for anything that is not one."""
    text = str(bits or "")
    if not text or set(text) - {"0", "1"}:
        return ""
    out: list[str] = []
    for index in range(0, len(text) - 7, 8):
        byte = int(text[index:index + 8], 2)
        if byte == 0:
            break
        out.append(chr(byte))
    return "".join(out)


def build_dataset(engine: Engine, *, msn: str = "", tenant_id: str = _TENANT_DEFAULT,
                  generated_at: str = "", asked: dict[str, str] | None = None) -> dict[str, Any]:
    """The whole payload, from the store. Raises ``LookupError`` when the taxonomy sandbox
    is not there to read — a caller decides whether that is a notice or a refusal."""
    engine = as_engine(engine)
    from micyte.tools.taxonomy_domain_viewer import TaxonomyDomainViewer

    payload = TaxonomyDomainViewer().build_panel_payload(
        engine=engine, sandbox_id=_SANDBOX, document_id="txa", datum_address="")
    nodes = payload.get("nodes") or []
    if not nodes:
        raise LookupError(as_text(payload.get("notice")) or "the taxonomy datum is unavailable")
    by_addr = {as_text(n["full_slug"]): n for n in nodes}
    marks, credits = _beside_the_tree(engine, msn=msn, tenant_id=tenant_id)
    ranks = infer_ranks({a: {"title": n.get("scientific_name"), "parent": n.get("parent_slug")}
                         for a, n in by_addr.items()}, _cl.stored_levels(marks))
    children: dict[str, int] = {}
    for n in by_addr.values():
        p = as_text(n.get("parent_slug"))
        if p:
            children[p] = children.get(p, 0) + 1
    rows = [_node_row(n, ranks[a], children.get(a, 0)) for a, n in by_addr.items()]
    rows.sort(key=lambda r: [int(x) for x in r["id"].split("-") if x.isdigit()])
    titles = {a: as_text(n.get("scientific_name")).strip() for a, n in by_addr.items()}
    attached = _crossing(rows, titles, marks)
    profiles: dict[str, dict[str, Any]] = {}
    if msn:
        parents = {row["id"]: row["p"] for row in rows}
        for taxon, profile in _plantae_profiles(engine, msn=msn, tenant_id=tenant_id).items():
            credit = credits.get(as_text(profile.get("lcl_id")))
            # Shown only whole: a maker, a licence and a source, or the picture has none.
            if credit is not None and credit.complete():
                profile["credit"] = credit.to_dict()
            profiles[taxon] = {_profile_kind(taxon, parents, ranks, titles): profile}
    doc: dict[str, Any] = {
        "schema": SCHEMA, "note": _NOTE,
        "source": {"sandbox": _SANDBOX, "document": payload.get("document_id"),
                   "structure": payload.get("structure"), "msn": msn},
        "ranks": list(RANKS), "count": len(rows),
        "roots": [r["id"] for r in rows if not r["p"]],
        "nodes": rows, "profiles": profiles,
    }
    if attached:
        doc["attached"] = attached
    seasons = _season_data(engine, msn=msn, tenant_id=tenant_id, asked=asked) if msn else {}
    if seasons:
        doc["seasons"] = seasons
    if generated_at:
        doc["generated_at"] = generated_at
    return doc


def outline(dataset: dict[str, Any]) -> dict[str, Any]:
    """What a dataset says in words, for a reader that draws nothing (a page with no script,
    a crawler): ``{"count", "profiles", "groups"}``.

    ``groups`` are the groups whose members can interbreed, by name, each with the parts of
    its attached view: ``{"id", "name", "written", "parts": [{"title", "of", "taxa"}]}``
    where a taxon is ``{"id", "name", "written"}``. Nothing is derived here: the parts are
    the dataset's ``attached``, and a name is the row's.
    """
    by_id = {as_text(row.get("id")): row for row in dataset.get("nodes") or ()
             if isinstance(row, dict)}

    def said(node: str) -> dict[str, str]:
        row = by_id[node]
        return {"id": node, "name": as_text(row.get("name")),
                "written": as_text(row.get("xn") or row.get("sci"))}

    def name_of(node: Any) -> str:
        return as_text((by_id.get(as_text(node)) or {}).get("name"))

    groups: list[dict[str, Any]] = []
    for root, parts in (dataset.get("attached") or {}).items():
        if root not in by_id:
            continue
        shown = [{"title": name_of(part.get("g")), "of": name_of(part.get("of")),
                  "taxa": [said(node) for node in part.get("ids") or () if node in by_id]}
                 for part in parts if isinstance(part, dict)]
        groups.append({**said(root), "parts": [part for part in shown if part["taxa"]]})
    groups.sort(key=lambda group: (group["name"].lower(), group["id"]))
    return {"count": int(dataset.get("count") or len(by_id)),
            "profiles": len(dataset.get("profiles") or {}), "groups": groups}


class TaxonomyBrowser:
    """The taxa, browsed: the tree, a search, and a profile per taxon."""

    tool_id = TOOL_ID
    label = "Taxa"
    summary = ("Every taxon the registry holds, its level, its lineage and its children, "
               "and the profile written for it.")
    route = WORKBENCH_UI_TOOL_ROUTE
    container = CONTAINER
    #: The shared taxonomy is read wherever the Almanac opens; the requirement names the
    #: sandbox's own domain so the tool lights on every live instance (the dataset itself
    #: is the network's, not the sandbox's).
    requires = ToolRequirement(documents=(
        DocumentRequirement(name="lcl_domain", archetype="local_domain_log",
                            why="the sandbox the Almanac opens over"),
    ))
    applies_to_archetype: tuple[str, ...] = ("taxon_record", "plantae_entry")
    applies_to_source_kind: tuple[str, ...] = ()
    wants_surface_query = True
    icon = "almanac"

    @engine_handed
    def build_panel_payload(
        self, *, engine: Engine, sandbox_id: str, document_id: str,
        datum_address: str, extra_query: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if not engine.configured:
            return {"schema": SCHEMA, "container": CONTAINER, "error": "no store to read"}
        from micyte.core.instance_scope import active_instance_msn

        msn = as_text(active_instance_msn() or "")
        query = dict(extra_query or {})
        # The FILTER is a query, not browser state: the verdict belongs to the primitive,
        # and asking the server for it is what keeps there being one judge.
        asked = {"place": as_text(query.get("season_place")),
                 "from": as_text(query.get("season_from")),
                 "to": as_text(query.get("season_to"))}
        try:
            dataset = build_dataset(engine, msn=msn, asked=asked)
        except LookupError as exc:
            return {"schema": SCHEMA, "container": CONTAINER, "notice": str(exc), "nodes": []}
        return {
            **dataset, "container": CONTAINER, "title": self.label,
            # the view the query names, so a deep link into a profile survives a reload
            "open": as_text(query.get("txa")), "view": as_text(query.get("taxa_view")),
        }


register(TaxonomyBrowser())

__all__ = ["CONTAINER", "SANDBOX", "SCHEMA", "TOOL_ID", "TaxonomyBrowser", "build_dataset",
           "outline", "season_verdicts", "taxon_profiles"]
