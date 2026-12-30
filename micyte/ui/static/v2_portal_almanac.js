/* The Almanac's taxa browser — ONE renderer for the portal and micyte.com.
 *
 * Draws a `micyte.almanac.taxonomy.v1` dataset (fnd_app/scripts/publish_micyte_almanac.py
 * writes it for the site; the portal's `taxonomy_browser` tool builds the same shape from
 * the store): a radial tree of the taxa, a search over them, and a profile per taxon — its
 * level (with the source of that reading), its lineage, its children, and the datum-doc
 * derived profile it carries (today: the plantae entry, by artifact slot). micyte.com
 * vendors this file unchanged as js/almanac.js (TASK-2026-10-19-002 D5).
 *
 * THE SEASON HALF (2026-11-02). When the dataset carries a `seasons` block the browser can
 * also ask "what grows here, and inside which window" — the operator's filter. On the
 * PORTAL the verdict is the server's: `micyte.agro.season_window` answers one per crop row,
 * and narrowing the place or the window asks `PortalShellCore` for a fresh answer. On
 * micyte.com there is nobody to ask, and until 2026-11-04 the site could show only the one
 * place its dataset was built for. So `seasonWindow` below is a port of the same judge, used
 * ONLY where no server can be asked, and `test_the_browser_judges_as_the_server_does.py`
 * holds the two equal over every branch. Either way this file resolves a taxon to its row
 * by the same walk it makes to draw a lineage (a cultivar inherits its species' window).
 *
 * WHEN TO PLANT (2026-11-04). A third view: one row per crop window, drawn on the chosen
 * county's year: the planting calendar an almanac is for.
 *
 * WHAT CAN INTERBREED (2026-12-28). A row marked `x` is a group whose members can all
 * interbreed (a classifier row says so; `micyte.domains.taxonomy.classifiers` holds the
 * rule). At such a node, and at no other, the profile carries the view of everything
 * beneath it: its members with their photographs, and where a member is divided into
 * groups of breeds, those groups. A row beneath one names it in `xr`, and `xn` is how the
 * group and its members are written. Nothing about crossing is worked out here: the rows
 * carry the rule's answer, and `attached` carries the view's parts for each group.
 *
 * API:  window.MicyteAlmanac.mount(root, {dataset, images, hash, view})
 *         dataset: the parsed document, or a URL string to fetch
 *         images:  {manifest: {slug: file}, dir: "/assets/imgs/plantae/"} (optional; the
 *                  site's own copies of the photographs, keyed by the entry's slug), and/or
 *                  {bySlot: {slot: url}}: where a host serves each profile's photograph by
 *                  the artifact slot the profile names (a channel does), and/or
 *                  {servedAt: url}: the address a channel serves slots under, for a page
 *                  that is not the channel's and keeps no copy (the slot is added to it)
 *         hash:    "almanac" to drive location.hash as `#almanac:tree`, `#almanac:search`,
 *                  `#almanac:season[=<county>]`, `#almanac:txa=<id>` (the page's tab router
 *                  hands the argument back through init); null for a host that routes on its own
 *         view:    the view to open on: "graph" (the default), "search" or "season"; the
 *                  site reads it from the root's data-view
 *       window.MicyteAlmanac.init(arg)  — the site's router hook (`txa=<id>` | `search` |
 *                  `tree` | `season[=<county>]` | "")
 *       window.MicyteAlmanac.seasonWindow(crop, place, window), .judgeAll(seasons, asked),
 *                  .monthDay(qc), .stages — the judge's port, exported for the test that
 *                  holds it to the Python
 *
 * Nothing here calls a network but the dataset fetch. No account, no portal call.
 */
(function () {
  "use strict";

  // The levels, for a dataset that does not carry its own list (`ranks`, which the
  // rule's own module writes): the list is stated there and only fallen back to here.
  var RANK_ORDER = ["domain", "realm", "kingdom", "phylum", "class", "order", "family",
    "subfamily", "tribe", "genus", "species", "breed_group", "breed", "variety", "selection",
    "group", "clade", "unranked"];

  function text(v) { return v == null ? "" : String(v); }
  function el(tag, attrs, children) {
    var e = document.createElement(tag);
    if (attrs) Object.keys(attrs).forEach(function (k) {
      if (k === "class") e.className = attrs[k];
      else if (k === "text") e.textContent = attrs[k];
      else if (k.slice(0, 2) === "on") e.addEventListener(k.slice(2), attrs[k]);
      else if (attrs[k] != null) e.setAttribute(k, attrs[k]);
    });
    (children || []).forEach(function (c) { if (c) e.appendChild(typeof c === "string" ? document.createTextNode(c) : c); });
    return e;
  }
  function svg(tag, attrs) {
    var e = document.createElementNS("http://www.w3.org/2000/svg", tag);
    if (attrs) Object.keys(attrs).forEach(function (k) { if (attrs[k] != null) e.setAttribute(k, attrs[k]); });
    return e;
  }

  /* ---------------------------------------------------------------- the styles */
  // Structural rules ride with the renderer, injected once (the atlas's rule): one
  // file to vendor, and a host restates only the --alm-* tokens it wants different.
  var STYLES = "/* The Almanac's taxa browser \u2014 structural rules for v2_portal_almanac.js, shared by the\n   portal and micyte.com (vendored as css/almanac.css). Every colour and face is an --alm-*\n   token. Its value is the site's own where the site's tokens are set (--hyphae, --rule,\n   --well), else the portal theme's (--ink, --line, --paper2), else the site's as written here:\n   the browser reads on either ground, and a host restates only what differs. */\n.alm, #almanac {\n  --alm-ink: var(--hyphae, var(--ink, #ece5d4));\n  --alm-dim: var(--hyphae-dim, var(--ink2, #a79b84));\n  --alm-rule: var(--rule, var(--line, #332b20));\n  --alm-well: var(--well, var(--paper2, #0f0d0b));\n  --alm-raised: var(--raised, var(--paper2, #1e1a13));\n  --alm-accent: var(--ochre, var(--accent, #c68a3d));\n  --alm-on-accent: var(--accent-fg, #14110e);\n  --alm-live: var(--moss, #7f9066);\n  --alm-serif: var(--serif, \"Iowan Old Style\", Palatino, Georgia, serif);\n  --alm-sans: var(--sans, ui-sans-serif, system-ui, sans-serif);\n  --alm-mono: var(--mono, ui-monospace, Menlo, Consolas, monospace);\n  --alm-display: var(--display, ui-sans-serif, system-ui, sans-serif);\n  color: var(--alm-ink);\n  font-family: var(--alm-serif);\n}\n.alm-head { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 0.75rem 1.5rem; padding: 0.25rem 0 1rem; border-bottom: 1px solid var(--alm-rule); }\n.alm-head__views { display: flex; gap: 0.25rem; }\n.alm-view { font: 500 0.82rem/1 var(--alm-sans); letter-spacing: 0.04em; color: var(--alm-dim); background: transparent; border: 1px solid transparent; border-radius: 2px; padding: 0.5rem 0.8rem; cursor: pointer; }\n@media (hover: hover) { .alm-view:hover { color: var(--alm-ink); } }\n.alm-view.is-current { color: var(--alm-ink); border-color: var(--alm-accent); }\n.alm-view:focus-visible, .alm-btn:focus-visible, .alm-node:focus-visible, .alm-result__name:focus-visible, .alm-lineage__a:focus-visible { outline: 2px solid var(--alm-accent); outline-offset: 2px; }\n.alm-head__count { margin: 0; font-family: var(--alm-sans); font-size: 0.8rem; color: var(--alm-dim); }\n.alm-num { font-family: var(--alm-display); font-size: 1rem; color: var(--alm-ink); font-variant-numeric: tabular-nums; }\n.alm-body { padding-top: 1rem; }\n.alm-note { font-family: var(--alm-sans); font-size: 0.82rem; color: var(--alm-dim); margin: 0.5rem 0; }\n\n/* the tree: the one bold element */\n.alm-graph { background: var(--alm-well); border: 1px solid var(--alm-rule); border-radius: 2px; max-width: 46rem; margin: 0 auto; }\n.alm-tree { display: block; width: 100%; height: auto; }\n.alm-link { fill: none; stroke: var(--alm-accent); stroke-opacity: 0.35; stroke-width: 1; }\n.alm-link.is-open { stroke-opacity: 0.7; }\n.alm-centre { fill: var(--alm-accent); }\n.alm-node { cursor: pointer; }\n/* the target you aim at, which is not the dot you see: a transparent circle the\n   drawing sizes to the room the ring has, so a taxon can be tapped on a phone. */\n.alm-node__hit { fill: transparent; stroke: none; }\n.alm-node__dot { fill: var(--alm-well); stroke: var(--alm-accent); stroke-width: 1.2; }\n.alm-node.is-open .alm-node__dot { fill: var(--alm-accent); }\n.alm-node.is-leaf .alm-node__dot { stroke: var(--alm-dim); }\n.alm-node.is-selected .alm-node__dot { stroke: var(--alm-ink); stroke-width: 2.5; }\n@media (hover: hover) { .alm-node:hover .alm-node__dot { stroke: var(--alm-ink); } }\n.alm-node__label { font: 500 11.5px var(--alm-sans); fill: var(--alm-ink); paint-order: stroke; stroke: var(--alm-well); stroke-width: 3px; stroke-linejoin: round; }\n.alm-node__count { font: 10px var(--alm-mono); fill: var(--alm-dim); }\n.alm-caption { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 0.5rem 1.5rem; padding: 0.75rem 0; min-height: 3rem; }\n.alm-caption__name { display: flex; flex-wrap: wrap; align-items: baseline; gap: 0.6rem; }\n.alm-caption__acts { display: flex; flex-wrap: wrap; align-items: center; gap: 0.6rem; }\n.alm-name { font-size: 1.15rem; }\n.alm-sci { color: var(--alm-dim); font-style: italic; }\n\n/* chips, buttons, inputs */\n.alm-chip { display: inline-flex; align-items: baseline; gap: 0.35rem; font: 0.72rem/1 var(--alm-mono); color: var(--alm-ink); border: 1px solid var(--alm-accent); border-radius: 2px; padding: 0.28rem 0.5rem; white-space: nowrap; vertical-align: middle; }\n.alm-chip__src { color: var(--alm-dim); font-size: 0.62rem; letter-spacing: 0.06em; }\n.alm-chip--stored { border-color: var(--alm-live); }\n.alm-chip--stored .alm-chip__src { color: var(--alm-live); }\n.alm-btn { font: 500 0.8rem/1 var(--alm-sans); color: var(--alm-ink); background: transparent; border: 1px solid var(--alm-rule); border-radius: 2px; padding: 0.55rem 0.85rem; cursor: pointer; min-height: 2.25rem; }\n@media (hover: hover) { .alm-btn:hover { border-color: var(--alm-dim); background: var(--alm-raised); } }\n.alm-btn--primary { background: var(--alm-accent); border-color: var(--alm-accent); color: var(--alm-on-accent); }\n@media (hover: hover) { .alm-btn--primary:hover { filter: brightness(1.08); background: var(--alm-accent); } }\n.alm-btn--small { padding: 0.35rem 0.6rem; min-height: 1.9rem; font-size: 0.74rem; }\n.alm-input, .alm-select { font: 1rem var(--alm-serif); color: var(--alm-ink); background: var(--alm-well); border: 1px solid var(--alm-rule); border-radius: 2px; padding: 0.6rem 0.75rem; min-height: 2.6rem; }\n.alm-input { width: 100%; }\n.alm-input:focus, .alm-select:focus { outline: 2px solid var(--alm-accent); outline-offset: 1px; border-color: var(--alm-accent); }\n.alm-search__filters { display: flex; flex-wrap: wrap; align-items: center; gap: 0.6rem 1rem; margin-top: 0.6rem; }\n.alm-check { font-family: var(--alm-sans); font-size: 0.82rem; color: var(--alm-dim); display: inline-flex; align-items: center; gap: 0.35rem; }\n.alm-check input { accent-color: var(--alm-accent); width: 1rem; height: 1rem; }\n.alm-scope { font-family: var(--alm-sans); font-size: 0.85rem; margin: 0.6rem 0 0; display: flex; align-items: center; gap: 0.5rem; }\n\n/* results */\n.alm-results { list-style: none; margin: 0.5rem 0 0; padding: 0; border-top: 1px solid var(--alm-rule); }\n.alm-result { display: flex; flex-wrap: wrap; align-items: baseline; gap: 0.4rem 0.75rem; padding: 0.6rem 0; border-bottom: 1px solid var(--alm-rule); }\n.alm-result__name { color: var(--alm-ink); text-decoration: none; font-size: 1.05rem; border-bottom: 1px solid transparent; }\n@media (hover: hover) { .alm-result__name:hover { border-bottom-color: var(--alm-accent); } }\n.alm-result__in, .alm-result__count { font-family: var(--alm-sans); font-size: 0.78rem; color: var(--alm-dim); }\n.alm-result__profile { font: 0.68rem var(--alm-mono); color: var(--alm-live); border: 1px solid var(--alm-live); border-radius: 2px; padding: 0.2rem 0.4rem; }\n\n/* the profile */\n.alm-profile__bar { display: flex; align-items: center; justify-content: space-between; gap: 1rem; margin-bottom: 0.75rem; }\n.alm-id { font-family: var(--alm-mono); font-size: 0.78rem; color: var(--alm-dim); }\n.alm-profile__head { margin: 0 0 1.25rem; }\n.alm-profile__name { font: 500 clamp(1.5rem, 1.2rem + 1.4vw, 2.1rem)/1.15 var(--alm-display); letter-spacing: -0.02em; margin: 0 0 0.25rem; }\n.alm-profile__sci { margin: 0 0 0.5rem; font-size: 1.05rem; color: var(--alm-dim); }\n.alm-profile__rank { margin: 0; font-family: var(--alm-sans); font-size: 0.85rem; color: var(--alm-dim); display: flex; align-items: center; gap: 0.5rem; }\n.alm-section { margin: 1.5rem 0 0; }\n.alm-h3 { font: 600 0.7rem/1 var(--alm-sans); letter-spacing: 0.18em; text-transform: uppercase; color: var(--alm-dim); margin: 0 0 0.75rem; }\n.alm-section__acts { display: flex; flex-wrap: wrap; gap: 0.5rem; margin: 0 0 0.9rem; }\n/* the lineage reads like the site's strand: a hypha with a node per ancestor */\n.alm-lineage { display: flex; flex-wrap: wrap; align-items: center; gap: 0.25rem 0; }\n.alm-lineage__a { display: inline-flex; align-items: center; gap: 0.45rem; padding: 0.3rem 0.7rem 0.3rem 1.2rem; color: var(--alm-dim); text-decoration: none; font-family: var(--alm-sans); font-size: 0.8rem; white-space: nowrap;\n  background: linear-gradient(var(--alm-accent), var(--alm-accent)) 0 50% / 1.2rem 1px no-repeat; }\n.alm-lineage__a:first-child { padding-left: 0; background: none; }\n.alm-lineage__a::before { content: \"\"; width: 0.5rem; height: 0.5rem; border-radius: 50%; border: 1px solid var(--alm-accent); background: var(--alm-well); flex: none; }\n@media (hover: hover) { .alm-lineage__a:hover { color: var(--alm-ink); } }\n.alm-lineage__a.is-here { color: var(--alm-ink); }\n.alm-lineage__a.is-here::before { background: var(--alm-ink); border-color: var(--alm-ink); width: 0.65rem; height: 0.65rem; }\n.alm-rows { display: grid; grid-template-columns: 8rem 1fr; gap: 0.45rem 1rem; margin: 0; font-size: 0.92rem; }\n.alm-rows dt { font-family: var(--alm-sans); font-size: 0.72rem; letter-spacing: 0.08em; text-transform: uppercase; color: var(--alm-dim); padding-top: 0.15rem; }\n.alm-rows dd { margin: 0; min-width: 0; overflow-wrap: anywhere; }\n.alm-rows code { font-family: var(--alm-mono); font-size: 0.82rem; }\n.alm-rows dd a { color: var(--alm-ink); text-decoration: none; border-bottom: 1px solid var(--alm-accent); }\n@media (hover: hover) { .alm-rows dd a:hover { color: var(--alm-accent); } }\n.alm-profile__kind { display: grid; grid-template-columns: minmax(0, 18rem) minmax(0, 1fr); gap: 1.25rem; align-items: start; }\n.alm-figure { margin: 0; }\n.alm-figure img { display: block; width: 100%; height: auto; border-radius: 2px; border: 1px solid var(--alm-rule); }\n.alm-cards { display: grid; grid-template-columns: repeat(auto-fill, minmax(14rem, 1fr)); gap: 0.75rem; }\n.alm-card { border: 1px solid var(--alm-rule); border-radius: 2px; padding: 0.9rem 1rem; background: var(--alm-raised); position: relative; min-width: 0; }\n.alm-card::before { content: \"\"; position: absolute; left: -1px; top: -1px; width: 32px; height: 2px; background: var(--alm-accent); }\n.alm-card__name { margin: 0 0 0.2rem; font: 500 1.05rem/1.25 var(--alm-serif); }\n.alm-card__name a { color: var(--alm-ink); text-decoration: none; }\n@media (hover: hover) { .alm-card__name a:hover { border-bottom: 1px solid var(--alm-accent); } }\n.alm-card .alm-sci { display: block; font-size: 0.85rem; }\n.alm-card__meta { margin: 0.5rem 0 0.7rem; display: flex; flex-wrap: wrap; align-items: center; gap: 0.25rem; }\n.alm-card__acts { margin: 0; display: flex; flex-wrap: wrap; gap: 0.4rem; }\n\n/* the season filter and its verdicts */\n.alm-season { border: 1px solid var(--alm-rule); border-radius: 2px; padding: 0.8rem 0.9rem; margin: 0.75rem 0 0; background: var(--alm-raised); }\n.alm-season__head { display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: 0.5rem 1rem; }\n.alm-season__where { font: 500 0.9rem/1.3 var(--alm-sans); margin: 0; }\n.alm-season__controls { display: flex; flex-wrap: wrap; align-items: center; gap: 0.5rem 0.75rem; margin-top: 0.6rem; }\n.alm-season__dates { list-style: none; display: flex; flex-wrap: wrap; gap: 0.3rem 0.5rem; margin: 0.7rem 0 0; padding: 0; }\n.alm-date { font: 0.68rem/1 var(--alm-mono); color: var(--alm-dim); border: 1px solid var(--alm-rule); border-radius: 2px; padding: 0.25rem 0.4rem; white-space: nowrap; }\n.alm-date b { color: var(--alm-ink); font-weight: 500; }\n.alm-date.is-edge { border-color: var(--alm-accent); }\n.alm-win { display: inline-flex; align-items: baseline; gap: 0.35rem; font: 0.7rem/1 var(--alm-mono); border: 1px solid var(--alm-rule); border-radius: 2px; padding: 0.25rem 0.45rem; white-space: nowrap; vertical-align: middle; }\n.alm-win--fits { border-color: var(--alm-live); color: var(--alm-ink); }\n.alm-win--does_not_fit { border-color: var(--alm-rule); color: var(--alm-dim); }\n.alm-win--unknown { border-style: dashed; color: var(--alm-dim); }\n.alm-win__src { color: var(--alm-dim); font-size: 0.62rem; letter-spacing: 0.06em; }\n.alm-reason { font-family: var(--alm-sans); font-size: 0.8rem; color: var(--alm-dim); margin: 0.4rem 0 0; }\n\n@media (max-width: 40rem) {\n  .alm-season__controls { flex-direction: column; align-items: stretch; }\n  .alm-profile__kind { grid-template-columns: 1fr; }\n  .alm-rows { grid-template-columns: 6.5rem 1fr; }\n}\n@media (prefers-reduced-motion: no-preference) {\n  .alm-node__dot, .alm-link { transition: stroke-opacity 160ms ease, stroke 160ms ease, fill 160ms ease; }\n}\n";
  function ensureStyles() {
    if (document.getElementById("alm-styles")) return;
    var st = document.createElement("style"); st.id = "alm-styles";
    st.textContent = STYLES + "\n" + CALENDAR_STYLES + "\n" + CROSSING_STYLES;
    document.head.appendChild(st);
  }

  // The planting calendar's rules, kept apart from STYLES so the two read separately.
  var CALENDAR_STYLES = [
    "/* when to plant: one row per crop window on the chosen county's year */",
    "/* in a profile's rows the window may wrap: on a phone its cell is narrower than the widest window */",
    ".alm-rows .alm-win { white-space: normal; max-width: 100%; box-sizing: border-box; line-height: 1.35; }",
    ".alm-cal__head { display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: 0.5rem 1rem; margin: 1.25rem 0 0.5rem; }",
    ".alm-cal__count { margin: 0; font-family: var(--alm-sans); font-size: 0.88rem; color: var(--alm-dim); }",
    ".alm-cal__tools { display: flex; flex-wrap: wrap; align-items: center; gap: 0.5rem 1rem; }",
    ".alm-cal__find { width: 15rem; min-height: 2.25rem; padding: 0.4rem 0.65rem; }",
    ".alm-cal { --alm-cal-cols: minmax(8rem, 12rem) minmax(0, 1fr) minmax(10rem, 15rem) 6.25rem; }",
    ".alm-cal__axis, .alm-cal__row { display: grid; grid-template-columns: var(--alm-cal-cols); column-gap: 1rem; align-items: center; }",
    ".alm-cal__axis { position: sticky; top: var(--alm-sticky-top, 0); z-index: 1; padding: 0.5rem 0 0.25rem; background: var(--alm-page, var(--substrate, #16130e)); border-bottom: 1px solid var(--alm-rule); }",
    ".alm-cal__track { position: relative; height: 0.85rem; border-radius: 2px; background: var(--alm-well); min-width: 0; }",
    ".alm-cal__track--axis { height: 2rem; background: none; }",
    ".alm-cal__track--axis::after { content: \"\"; position: absolute; left: 0; right: 0; bottom: 0.4rem; height: 1px; background: var(--alm-rule); }",
    ".alm-cal__month { position: absolute; top: 0; height: 1.65rem; padding-left: 0.25rem; border-left: 1px solid var(--alm-rule); font: 0.68rem/1 var(--alm-sans); color: var(--alm-dim); }",
    ".alm-cal__stage { position: absolute; bottom: calc(0.4rem - 4px); width: 9px; height: 9px; margin-left: -4.5px; border-radius: 50%; border: 1px solid var(--alm-accent); background: var(--alm-well); z-index: 1; }",
    ".alm-cal__today { position: absolute; top: 0.95rem; bottom: 0; width: 2px; margin-left: -1px; background: var(--alm-ink); }",
    ".alm-cal__asked { position: absolute; top: 0; bottom: 0; background: rgba(236, 229, 212, 0.1); background: color-mix(in srgb, var(--alm-ink) 11%, transparent); }",
    ".alm-cal__track--axis .alm-cal__asked { top: 1.2rem; }",
    ".alm-cal__season { position: absolute; top: 2px; bottom: 2px; border: 1px solid var(--alm-rule); border-radius: 2px; }",
    ".alm-cal__row.is-fits .alm-cal__season { border-color: rgba(198, 138, 61, 0.5); border-color: color-mix(in srgb, var(--alm-accent) 50%, transparent); }",
    ".alm-cal__room { position: absolute; top: 2px; bottom: 2px; border-radius: 2px; background: rgba(198, 138, 61, 0.28); background: color-mix(in srgb, var(--alm-accent) 28%, transparent); }",
    ".alm-cal__grow { position: absolute; top: 2px; bottom: 2px; border-radius: 2px; background: var(--alm-accent); }",
    ".alm-cal__onward { position: absolute; top: 50%; right: 4px; height: 2px; margin-top: -1px; background: var(--alm-accent); }",
    ".alm-cal__onward::before { content: \"\"; position: absolute; left: -4px; top: -3px; width: 8px; height: 8px; border-radius: 50%; background: var(--alm-accent); }",
    ".alm-cal__onward::after { content: \"\"; position: absolute; right: -4px; top: -4px; border-style: solid; border-width: 5px 0 5px 6px; border-color: transparent transparent transparent var(--alm-accent); }",
    ".alm-cal__onward.is-out, .alm-cal__onward.is-out::before { background: var(--alm-dim); }",
    ".alm-cal__onward.is-out::after { border-left-color: var(--alm-dim); }",
    ".alm-cal__any { position: absolute; left: 0; right: 0; top: 50%; border-top: 1px dashed var(--alm-dim); }",
    ".alm-cal__kind { margin: 1.75rem 0 0; }",
    ".alm-cal [hidden] { display: none; }",
    ".alm-cal__kindname { margin: 0; font: 500 1.2rem/1.2 var(--alm-display); letter-spacing: -0.01em; }",
    ".alm-cal__kindcount { font: 0.82rem var(--alm-sans); color: var(--alm-dim); }",
    ".alm-cal__kindnote { margin: 0.25rem 0 0.6rem; font: 0.86rem/1.4 var(--alm-sans); color: var(--alm-dim); }",
    ".alm-cal__rows { list-style: none; margin: 0; padding: 0; border-top: 1px solid var(--alm-rule); }",
    ".alm-cal__row { padding: 0.5rem 0; border-bottom: 1px solid var(--alm-rule); }",
    ".alm-cal__who { margin: 0; min-width: 0; line-height: 1.25; overflow-wrap: anywhere; }",
    ".alm-cal__name { color: var(--alm-ink); text-decoration: none; border-bottom: 1px solid transparent; }",
    "@media (hover: hover) { .alm-cal__name:hover { border-bottom-color: var(--alm-accent); } }",
    ".alm-cal__name:focus-visible { outline: 2px solid var(--alm-accent); outline-offset: 2px; }",
    ".alm-cal__in { display: block; font: 0.75rem var(--alm-sans); color: var(--alm-dim); }",
    ".alm-cal__sci { display: block; font: italic 0.82rem/1.3 var(--alm-serif); color: var(--alm-dim); }",
    ".alm-cal__when { margin: 0; min-width: 0; font: 0.84rem/1.35 var(--alm-sans); }",
    ".alm-cal__row.is-does_not_fit .alm-cal__when, .alm-cal__row.is-unknown .alm-cal__when { color: var(--alm-dim); }",
    ".alm-cal__verdict { justify-self: end; font: 500 0.74rem/1 var(--alm-sans); color: var(--alm-dim); border: 1px solid var(--alm-rule); border-radius: 2px; padding: 0.3rem 0.45rem; white-space: nowrap; }",
    ".alm-cal__verdict--fits { color: var(--alm-ink); border-color: var(--alm-live); }",
    ".alm-cal__verdict--unknown { border-style: dashed; }",
    "@media (max-width: 40rem) {",
    "  .alm-cal__tools, .alm-cal__find { width: 100%; }",
    "  .alm-cal__axis, .alm-cal__row { grid-template-columns: minmax(0, 1fr) auto; row-gap: 0.4rem; }",
    "  .alm-cal__who { grid-column: 1; grid-row: 1; }",
    "  .alm-cal__verdict { grid-column: 2; grid-row: 1; }",
    "  .alm-cal__track, .alm-cal__when { grid-column: 1 / -1; }",
    "  .alm-cal__axis > span:not(.alm-cal__track) { display: none; }",
    "  .alm-cal__month { font-size: 0.6rem; padding-left: 0.15rem; }",
    "}"].join("\n");

  // What can interbreed: the ring a group wears on the tree, the line on a member's
  // profile, the view attached at the group, and a photograph's credit. Kept apart like the
  // calendar's. A card is the press target (never under 44px); the accent is for the press.
  var CROSSING_STYLES = [
    "/* a group whose members can interbreed, and the view attached at it */",
    ".alm-node__ring { fill: none; stroke: var(--alm-live); stroke-width: 1.2; }",
    ".alm-cross { margin: 0.6rem 0 0; font-family: var(--alm-sans); font-size: 0.85rem; color: var(--alm-dim); }",
    ".alm-cross a { color: var(--alm-ink); text-decoration: none; border-bottom: 1px solid var(--alm-live); }",
    ".alm-x__lede { font-size: 1.05rem; line-height: 1.45; margin: 0 0 0.9rem; max-width: 44rem; }",
    ".alm-x__pick { min-height: 2.75rem; max-width: 100%; font-family: var(--alm-sans); font-size: 0.9rem; }",
    ".alm-x__group { margin: 1.6rem 0 0; }",
    ".alm-x__title { font: 500 1.15rem/1.25 var(--alm-display); letter-spacing: -0.01em; margin: 0; display: flex; flex-wrap: wrap; align-items: baseline; gap: 0.2rem 0.6rem; }",
    ".alm-x__title a { color: var(--alm-ink); text-decoration: none; border-bottom: 1px solid var(--alm-rule); }",
    ".alm-x__of { font: 0.8rem/1.2 var(--alm-sans); color: var(--alm-dim); letter-spacing: 0; }",
    ".alm-x__grid { list-style: none; display: grid; grid-template-columns: repeat(auto-fill, minmax(8.75rem, 1fr)); gap: 0.6rem; margin: 0.7rem 0 0; padding: 0; }",
    ".alm-xcard { display: block; height: 100%; color: var(--alm-ink); text-decoration: none; border: 1px solid var(--alm-rule); border-radius: 2px; background: var(--alm-raised); min-width: 0; }",
    ".alm-xcard__pic { display: block; aspect-ratio: 4 / 3; background: var(--alm-well); border-bottom: 1px solid var(--alm-rule); overflow: hidden; }",
    ".alm-xcard__pic img { display: block; width: 100%; height: 100%; object-fit: cover; object-position: 50% 35%; }",
    ".alm-xcard__none { display: flex; align-items: center; justify-content: center; height: 100%; padding: 0 0.5rem; text-align: center; font: 0.68rem/1.3 var(--alm-mono); color: var(--alm-dim); }",
    ".alm-xcard__name { display: block; padding: 0.5rem 0.6rem 0.5rem; font: 500 0.92rem/1.25 var(--alm-serif); overflow-wrap: anywhere; }",
    ".alm-xcard__sci { display: block; margin-top: -0.35rem; padding: 0 0.6rem 0.55rem; font-size: 0.74rem; line-height: 1.25; font-style: italic; color: var(--alm-dim); overflow-wrap: anywhere; }",
    ".alm-xcard:active { border-color: var(--alm-accent); }",
    ".alm-xcard:focus-visible, .alm-cross a:focus-visible, .alm-x__title a:focus-visible, .alm-credit a:focus-visible { outline: 2px solid var(--alm-accent); outline-offset: 2px; }",
    "@media (hover: hover) { .alm-xcard:hover { border-color: var(--alm-dim); } }",
    ".alm-credit { font-family: var(--alm-sans); font-size: 0.76rem; line-height: 1.4; color: var(--alm-dim); margin: 0.45rem 0 0; }",
    ".alm-credit a { color: var(--alm-ink); text-decoration: none; border-bottom: 1px solid var(--alm-rule); }",
    "@media (max-width: 26rem) { .alm-x__grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }"].join("\n");

  /* ---------------------------------------------------------------- the index */
  function index(doc) {
    var by = {}, children = {}, roots = [];
    (doc.nodes || []).forEach(function (n) { by[n.id] = n; children[n.id] = []; });
    (doc.nodes || []).forEach(function (n) {
      if (n.p && by[n.p]) children[n.p].push(n.id); else roots.push(n.id);
    });
    var kingdoms = (doc.nodes || []).filter(function (n) { return n.rank === "kingdom"; });
    return { doc: doc, by: by, children: children, roots: roots, kingdoms: kingdoms,
      profiles: doc.profiles || {},
      ranks: (doc.ranks && doc.ranks.length) ? doc.ranks : RANK_ORDER };
  }
  function lineage(ix, id) {
    var out = [], cur = ix.by[id] && ix.by[id].p;
    while (cur && ix.by[cur]) { out.unshift(cur); cur = ix.by[cur].p; }
    return out;
  }
  function descendantCount(ix, id) {
    var n = 0, stack = [id];
    while (stack.length) { var c = ix.children[stack.pop()] || []; n += c.length; for (var i = 0; i < c.length; i++) stack.push(c[i]); }
    return n;
  }
  function rankLabel(n) { return text(n.rank || "unranked").replace(/_/g, " "); }
  // What stands beside a node's name: the way its group writes it where it has one
  // (`Canis Canidae.lupus`), else its scientific name as a reader writes one (`Lycaon pictus`
  // for the tree's `lycaon_pictus`), which is how the calendar has always written it.
  function written(n) { return text(n && n.xn) || sciName(n); }
  function rankChip(n) {
    return el("span", { class: "alm-chip alm-chip--" + (n.rs === "stored" ? "stored" : "inferred"),
      title: n.rs === "stored" ? "A rank the record states" : "A rank read off the name and its neighbours; no rank is stored yet" },
      [rankLabel(n), el("span", { class: "alm-chip__src", text: n.rs === "stored" ? "stored" : "inferred" })]);
  }

  /* ------------------------------------------------------------- the seasons */
  // What both hosts do here is the WALK: a taxon with no window row of its own answers
  // through its nearest ancestor that has one, which is 2,831 of the 4,119 live nodes
  // inheriting from 144 rows. `season_window.windows_by_node` is the same rule in Python,
  // and the server emits one verdict per ROW for exactly this reason.
  function seasonsOf(ix) {
    var s = ix && ix.doc && ix.doc.seasons;
    return (s && s.crops) ? s : null;
  }
  // The branch a taxon sits in: its kingdom where the tree names one above it, else its root.
  function branchOf(ix, id) {
    var chain = lineage(ix, id).concat([id]);
    for (var i = chain.length - 1; i >= 0; i--) if ((ix.by[chain[i]] || {}).rank === "kingdom") return chain[i];
    return chain[0];
  }
  // The branches that hold a season for anything. A profile outside them says nothing of
  // seasons: "no window recorded" under a breed of dog is a sentence about planting.
  function seasonBranches(ix) {
    if (!ix.seasonBranches) {
      var s = seasonsOf(ix), out = {};
      if (s) Object.keys(s.crops).forEach(function (id) { if (ix.by[id]) out[branchOf(ix, id)] = true; });
      ix.seasonBranches = out;
    }
    return ix.seasonBranches;
  }
  function stageIndex(s, name) {
    var all = (s && s.stages) || [];
    for (var i = 0; i < all.length; i++) if (all[i] === name) return i;
    return -1;
  }
  Almanac.prototype.cropOf = function (id) {
    var s = seasonsOf(this.ix);
    if (!s) return null;
    var chain = lineage(this.ix, id).concat([id]);
    for (var i = chain.length - 1; i >= 0; i--) {
      if (s.crops[chain[i]]) {
        return { at: chain[i], own: chain[i] === id, crop: s.crops[chain[i]],
          verdict: this.verdictFor(chain[i]) };
      }
    }
    return null;
  };
  Almanac.prototype.placeName = function (node) {
    var s = seasonsOf(this.ix), place = s && s.places && s.places[node];
    return place ? text(place.n).replace(/_/g, " ").replace(/\b[a-z]/g, function (c) { return c.toUpperCase(); }) : "";
  };
  // The server narrows, because the server judges, wherever there is one: the portal's
  // controls ask `PortalShellCore` for a fresh answer. micyte.com has nobody to ask, so there
  // the browser keeps the visitor's place and window itself and judges with the port below.
  Almanac.prototype.canAsk = function () {
    return !!(window.PortalShellCore &&
      typeof window.PortalShellCore.recordSurfaceParam === "function" &&
      typeof window.PortalShellCore.refreshToolSurface === "function");
  };
  // The place and window being answered for: the server's echo of what it was asked, or
  // the visitor's own choice where the browser judges.
  Almanac.prototype.askedNow = function () {
    var s = seasonsOf(this.ix) || {}, sent = s.asked || {};
    if (this.canAsk()) return sent;
    if (!this.local) this.local = { place: text(sent.place), from: text(sent.from), to: text(sent.to) };
    return this.local;
  };
  Almanac.prototype.verdictFor = function (node) {
    if (!seasonsOf(this.ix)) return null;
    if (this.canAsk()) return (seasonsOf(this.ix).verdicts || {})[node] || null;
    return this.localVerdicts()[node] || null;
  };
  Almanac.prototype.localVerdicts = function () {
    var s = seasonsOf(this.ix), q = this.askedNow(), key = q.place + "|" + q.from + "|" + q.to;
    if (!this.judged || this.judged.key !== key) this.judged = { key: key, verdicts: judgeAll(s, q) };
    return this.judged.verdicts;
  };
  Almanac.prototype.ask = function (patch) {
    if (this.canAsk()) {
      // The shell answers by drawing the tool again, which mounts a NEW browser. What the
      // visitor was looking at rides across that one remount (see `carried`).
      var filters = {}, self = this;
      Object.keys(this.filters).forEach(function (k) { filters[k] = self.filters[k]; });
      carried = { view: this.view, query: this.query, filters: filters,
        focus: focusKey(this.root), at: Date.now() };
      Object.keys(patch).forEach(function (key) {
        window.PortalShellCore.recordSurfaceParam(key, patch[key]);
      });
      window.PortalShellCore.refreshToolSurface({});
      return;
    }
    var q = this.askedNow();
    if ("season_place" in patch) { q.place = text(patch.season_place); remember("place", q.place); }
    if ("season_from" in patch) q.from = text(patch.season_from);
    if ("season_to" in patch) q.to = text(patch.season_to);
    if (this.view === "season") this.writeHash(false);
    this.render();
  };
  Almanac.prototype.chooseLocal = function (place) {
    var s = seasonsOf(this.ix);
    if (this.canAsk() || !s || !s.places || !s.places[place]) return;
    this.askedNow().place = place;
    remember("place", place);
  };
  // The county a visitor chose last time, kept in their own browser and nowhere else.
  Almanac.prototype.restoreLocal = function () {
    var saved = recall("place");
    if (saved) this.chooseLocal(saved);
  };
  function remember(key, value) {
    try { window.localStorage.setItem("micyte.almanac." + key, value); } catch (e) { /* the choice lasts the visit */ }
  }
  function recall(key) {
    try { return window.localStorage.getItem("micyte.almanac." + key) || ""; } catch (e) { return ""; }
  }
  // One verdict per crop ROW for one place and window: `taxonomy_browser.season_verdicts`,
  // which is what the portal's server emits. A window is asked only when BOTH ends are named.
  function judgeAll(s, q) {
    var out = {}, place = placeOf(s, text(q && q.place));
    var win = q && q.from && q.to ? [text(q.from), text(q.to)] : null;
    if (place) Object.keys((s && s.crops) || {}).forEach(function (node) { out[node] = seasonWindow(s.crops[node], place, win); });
    return out;
  }
  function placeOf(s, node) {
    var row = s && s.places && s.places[node];
    if (!row) return null;
    var stages = {};
    STAGES.forEach(function (stage, i) { var day = (row.s || [])[i]; if (day) stages[stage] = day; });
    return { node: node, label: text(row.n), stages: stages };
  }

  /* --------------------------------------------------------------- the judge */
  // `micyte.agro.season_window.season_window`, line for line, for the host with nobody to
  // ask. The same three answers, the same arithmetic and the same sentences word for word,
  // so a reader of micyte.com and a reader of the portal meet one judge. Held to the Python
  // by `fnd_app/tests/e2e/test_the_browser_judges_as_the_server_does.py` over every branch:
  // change one without the other and the gate goes red. A window's two ends are stage names
  // or magnitudes, as `_asked` takes them; a name is quoted as Python's repr quotes an
  // identifier, which every stage name is.
  var STAGES = ["very_early_spring", "last_hard_freeze", "early_spring", "cool_spring",
    "late_spring", "warm_season", "early_fall", "first_frost", "late_fall", "first_hard_freeze"];
  var FITS = "fits", DOES_NOT_FIT = "does_not_fit", UNKNOWN = "unknown";
  function stageOrdinal(stage) { return STAGES.indexOf(text(stage)) + 1; }
  function dayIn(place, stage) {
    var stages = place.stages || {}, key = String(stage);
    if (!Object.prototype.hasOwnProperty.call(stages, key)) return 0;
    var day = parseInt(stages[key], 10);
    return isNaN(day) ? 0 : day;
  }
  function verdictOf(answer, reason, earliest, latest, days) {
    return { answer: answer, reason: reason, earliest: earliest || 0, latest: latest || 0,
      days: days || 0 };
  }
  function windowAsked(place, win) {
    if (!win || !win.length) return [0, 0, ""];
    var ends = [];
    for (var i = 0; i < win.length; i++) {
      var end = win[i];
      if (typeof end === "number") { ends.push(Math.trunc(end)); continue; }
      var day = dayIn(place, end);
      if (!day) return [0, 0, (place.label || place.node || "this place") + " has no date for '" + String(end) + "'"];
      ends.push(day);
    }
    if (ends[1] <= ends[0]) {
      return [0, 0, "the window runs backwards or crosses the new year (" + ends[0] + " -> " +
        ends[1] + "); a season window is one year's"];
    }
    return [ends[0], ends[1], ""];
  }
  function seasonWindow(crop, place, win) {
    crop = crop || {}; place = place || {};
    var after = text(crop.a || ""), before = text(crop.b || ""), kind = text(crop.o || "");
    var needs = parseInt(crop.g || 0, 10) || 0;
    var asked = windowAsked(place, win), from = asked[0], to = asked[1];
    if (asked[2]) return verdictOf(UNKNOWN, asked[2]);

    if (kind === "substrate") {
      if (from && needs && needs > to - from) {
        return verdictOf(DOES_NOT_FIT, "needs " + needs + " days and the window allows " + (to - from),
          from, to, to - from);
      }
      return verdictOf(FITS, "grown on a substrate, so no frost date bounds it", from, to,
        Math.max(0, to - from));
    }
    if (kind === "perennial" || kind === "overwintering") {
      var told = kind === "perennial"
        ? "a perennial holds its ground across seasons, so a single-season window does not bound it"
        : "sown in autumn and harvested the following season, so this year's first frost does not bound it";
      var sown = stageOrdinal(after) ? dayIn(place, after) : 0;
      if (sown && from && !(from <= sown && sown <= to)) {
        return verdictOf(DOES_NOT_FIT, "sown after " + after + ", which this window does not reach (" +
          from + "-" + to + ")", from, to, 0);
      }
      if (sown && stageOrdinal(after)) told += "; sown after " + after;
      return verdictOf(FITS, told, Math.max(sown, from) || sown || from, to || 0, Math.max(0, to - from));
    }
    if (!(stageOrdinal(after) && stageOrdinal(before))) {
      var missing = [];
      if (!stageOrdinal(after)) missing.push("planted_after");
      if (!stageOrdinal(before)) missing.push("harvested_before");
      return verdictOf(UNKNOWN, "no planting window is recorded for this taxon (" +
        missing.join(" and ") + " unset)");
    }
    if (stageOrdinal(before) <= stageOrdinal(after)) {
      return verdictOf(UNKNOWN, after + " is not before " + before + ", so the recorded window is not a window");
    }
    var opens = dayIn(place, after), closes = dayIn(place, before);
    if (!opens || !closes) {
      return verdictOf(UNKNOWN, (place.label || place.node || "this place") + " has no date for " +
        (!opens ? after : before));
    }
    var earliest = from ? Math.max(opens, from) : opens;
    var latest = to ? Math.min(closes, to) : closes;
    var room = latest - earliest;
    if (room <= 0) {
      return verdictOf(DOES_NOT_FIT, "its season here (" + opens + "-" + closes +
        ") does not overlap the window asked for (" + from + "-" + to + ")", earliest, latest, 0);
    }
    if (needs && needs > room) {
      return verdictOf(DOES_NOT_FIT, "needs " + needs + " days and this window allows " + room,
        earliest, latest, room);
    }
    return verdictOf(FITS, needs ? "needs " + needs + " days and this window allows " + room
      : room + " days between " + after + " and " + before + " here", earliest, latest, room);
  }
  // A stage's magnitude as a date: `stage_calendar.month_day(ordinal_of_qc(qc))`. Every
  // stored magnitude is in the cycle's second year, which is never a leap year, so the
  // decode is one subtraction; "" for a magnitude that module would refuse.
  var CUMULATIVE = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334];
  var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  function ordinalOf(qc) {
    var o = Number(qc) - 366;
    return (o >= 1 && o <= 365 && Math.floor(o) === o) ? o : 0;
  }
  function monthDay(qc) {
    var o = ordinalOf(qc);
    for (var i = 11; o && i >= 0; i--) {
      if (o > CUMULATIVE[i]) {
        var d = o - CUMULATIVE[i];
        return (i < 9 ? "0" : "") + (i + 1) + "-" + (d < 10 ? "0" : "") + d;
      }
    }
    return "";
  }
  function dateLabel(qc) {
    var md = monthDay(qc);
    return md ? MONTHS[parseInt(md.slice(0, 2), 10) - 1] + " " + parseInt(md.slice(3), 10) : "";
  }
  function windowChip(info) {
    var crop = info.crop, verdict = info.verdict || {};
    var answer = text(verdict.answer || "unknown");
    var span = crop.b ? text(crop.a) + " \u2192 " + text(crop.b)
      : (crop.a ? "after " + text(crop.a) : text(crop.o) || "no window");
    var parts = [span.replace(/_/g, " ")];
    if (crop.g) parts.push("\u00b7 " + crop.g + "d");
    return el("span", { class: "alm-win alm-win--" + answer,
      title: text(verdict.reason || "No window is recorded for this taxon") },
      [parts.join(" "), el("span", { class: "alm-win__src",
        text: answer === "fits" ? "fits" : answer === "does_not_fit" ? "no" : "?" })]);
  }

  /* ---------------------------------------------------------------- the state */
  function Almanac(root, opts) {
    this.root = root; this.opts = opts || {};
    this.ix = null; this.view = this.opts.view || "graph"; this.txa = ""; this.query = "";
    this.local = null; this.judged = null; this.focusOnce = "";
    this.filters = { kingdom: "", rank: "", common: false, profile: false, scope: "",
      fits: false };
    this.expanded = {}; this.selected = "";
    this.history = [];   // views to back out to, within this tool
  }
  Almanac.prototype.load = function (dataset) {
    var self = this;
    if (typeof dataset !== "string") { this.ix = index(dataset); return Promise.resolve(this.ix); }
    this.root.innerHTML = ""; this.root.appendChild(el("p", { class: "alm-note", text: "Loading the taxa…" }));
    return fetch(dataset, { credentials: "omit" }).then(function (r) {
      if (!r.ok) throw new Error("dataset " + r.status);
      return r.json();
    }).then(function (doc) { self.ix = index(doc); return self.ix; })
      .catch(function (e) {
        self.root.innerHTML = "";
        self.root.appendChild(el("p", { class: "alm-note", text: "The taxa dataset could not be loaded (" + e.message + "). Reload to try again." }));
        throw e;
      });
  };
  Almanac.prototype.navigate = function (view, txa, push) {
    if (push !== false) this.history.push({ view: this.view, txa: this.txa });
    this.view = view; this.txa = txa || "";
    this.writeHash(push !== false);
    this.render();
  };
  Almanac.prototype.writeHash = function (push) {
    if (!this.opts.hash) return;
    var view = this.view, place = this.canAsk() ? "" : text(this.askedNow().place);
    var h = "#" + this.opts.hash + (view === "profile" ? ":txa=" + this.txa : view === "search" ? ":search"
      : view === "season" ? ":season" + (place ? "=" + place : "") : ":tree");
    try { if (push && history.pushState) history.pushState(null, "", h); else if (history.replaceState) history.replaceState(null, "", h); } catch (e) { /* hash-only */ }
  };
  Almanac.prototype.back = function () {
    var prev = this.history.pop();
    if (!prev) { this.navigate(this.opts.view || "graph", "", false); return; }
    this.view = prev.view; this.txa = prev.txa;
    if (this.opts.hash) { try { history.back(); return; } catch (e) { /* fall through */ } }
    this.render();
  };
  Almanac.prototype.applyArg = function (arg) {
    arg = text(arg);
    if (arg.indexOf("txa=") === 0) { var id = arg.slice(4); if (this.ix.by[id]) { this.view = "profile"; this.txa = id; } }
    else if (arg === "search") this.view = "search";
    else if (arg === "tree") this.view = "graph";
    else if (arg === "season" || arg.indexOf("season=") === 0) { this.view = "season"; this.chooseLocal(arg.slice(7)); }
    else this.view = this.opts.view || "graph";
    this.render();
  };

  /* ---------------------------------------------------------------- the frame */
  // Drawing again replaces every control, so the one in use is found again by its name and
  // given the focus back: a keyboard user who changes the county is not dropped to the top.
  function focusKey(root) {
    var a = document.activeElement;
    if (!a || !root || !root.contains(a)) return "";
    if (a.getAttribute("aria-label")) return "aria:" + a.getAttribute("aria-label");
    var label = a.closest && a.closest("label");
    if (label) return "label:" + label.textContent.trim();
    return a.tagName === "BUTTON" ? "button:" + a.textContent.trim() : "";
  }
  function refocus(root, key) {
    if (!key) return false;
    var kind = key.slice(0, key.indexOf(":")), name = key.slice(key.indexOf(":") + 1), found = null;
    var pool = root.querySelectorAll(kind === "aria" ? "[aria-label]" : kind === "label" ? "label" : "button");
    for (var i = 0; i < pool.length && !found; i++) {
      if (kind === "aria" && pool[i].getAttribute("aria-label") === name) found = pool[i];
      else if (kind === "label" && pool[i].textContent.trim() === name) found = pool[i].querySelector("input, select");
      else if (kind === "button" && pool[i].textContent.trim() === name) found = pool[i];
    }
    if (found) { try { found.focus(); } catch (e) { return false; } }
    return !!found;
  }
  Almanac.prototype.render = function () {
    var self = this, r = this.root;
    var focus = focusKey(r) || this.focusOnce || "";
    this.focusOnce = ""; this.focusing = !!focus;
    r.innerHTML = "";
    if (!this.ix) return;
    var doc = this.ix.doc, seasons = !!seasonsOf(this.ix);
    if (this.view === "season" && !seasons) this.view = "graph";
    var views = seasons ? [this.viewButton("season", "When to plant")] : [];
    views.push(this.viewButton("graph", "Tree"), this.viewButton("search", "Search"));
    var head = el("div", { class: "alm-head" }, [
      el("div", { class: "alm-head__views", role: "tablist", "aria-label": "Almanac views" }, views),
      el("p", { class: "alm-head__count" }, [
        el("span", { class: "alm-num", text: String(doc.count || Object.keys(this.ix.by).length) }), " taxa · ",
        el("span", { class: "alm-num", text: String(Object.keys(this.ix.profiles).length) }), " with a profile"])]);
    r.appendChild(head);
    var body = el("div", { class: "alm-body" }); r.appendChild(body);
    if (this.view === "profile") this.renderProfile(body);
    else if (this.view === "search") this.renderSearch(body);
    else if (this.view === "season") this.renderCalendar(body);
    else this.renderGraph(body);
    refocus(r, focus);
    this.focusing = false;
  };
  Almanac.prototype.viewButton = function (view, label) {
    var self = this, cur = this.view === view || (this.view === "profile" && view === "graph" && !this.history.length);
    return el("button", { class: "alm-view" + (this.view === view ? " is-current" : ""), type: "button", role: "tab",
      "aria-selected": this.view === view ? "true" : "false", onclick: function () { self.navigate(view, ""); } }, [label]);
  };

  /* ---------------------------------------------------------------- the tree */
  Almanac.prototype.visibleTree = function () {
    // the roots and every expanded node's children; a collapsed node is a leaf that
    // carries its count. A virtual centre joins the roots.
    var ix = this.ix, self = this;
    function build(id) {
      var n = ix.by[id], kids = ix.children[id] || [];
      var open = !!self.expanded[id];
      var node = { id: id, n: n, kids: [], open: open, count: kids.length };
      if (open) kids.forEach(function (k) { node.kids.push(build(k)); });
      node.leaves = node.kids.length ? node.kids.reduce(function (a, k) { return a + k.leaves; }, 0) : 1;
      return node;
    }
    var centre = { id: "", n: null, kids: ix.roots.map(build), open: true, count: ix.roots.length };
    centre.leaves = centre.kids.reduce(function (a, k) { return a + k.leaves; }, 0) || 1;
    return centre;
  };
  Almanac.prototype.renderGraph = function (body) {
    var self = this, ix = this.ix;
    var tree = this.visibleTree();
    var depth = 0; (function walk(t, d) { depth = Math.max(depth, d); t.kids.forEach(function (k) { walk(k, d + 1); }); })(tree, 0);
    /* ONE USER UNIT IS ONE CSS PIXEL (2026-10-19). The square was a fixed 720 units
       scaled down to fit its box, so everything inside it shrank with the viewport: on a
       390px phone the labels rendered at 5.6px and a leaf's dot was a 4px target, which
       is neither readable nor tappable (measured). Sizing the viewBox to the box the
       drawing will occupy makes the stated sizes the rendered ones everywhere; where the
       ring then has no room for a label the room test below drops it, which is the honest
       answer rather than an illegible one. */
    var box = Math.min(body.clientWidth || this.root.clientWidth || 720, 736);
    var tall = (typeof window !== "undefined" && window.innerHeight) ? window.innerHeight * 0.82 : 720;
    var size = Math.max(300, Math.round(Math.min(box, tall, 720)));
    var margin = Math.max(46, Math.min(78, size * 0.105));
    var cx = size / 2, cy = size / 2, ring = (size / 2 - margin) / Math.max(depth, 1);
    /* `role="img"` here would make the drawing a single opaque picture to a screen
       reader and hide the node buttons inside it, which are the whole surface. */
    var s = svg("svg", { class: "alm-tree", viewBox: "0 0 " + size + " " + size, role: "group",
      "aria-label": "The tree of life as the registry holds it; expand a node to see its children" });
    var links = svg("g", { class: "alm-tree__links" }), nodes = svg("g", { class: "alm-tree__nodes" });
    s.appendChild(links); s.appendChild(nodes);
    var placed = [];
    function place(t, d, a0, a1, parent) {
      var a = (a0 + a1) / 2, rr = d * ring;
      var x = cx + rr * Math.cos(a), y = cy + rr * Math.sin(a);
      t.x = x; t.y = y; t.a = a; t.r = rr; t.span = a1 - a0; t.depth = d;
      if (parent) placed.push([parent, t]);
      var start = a0;
      t.kids.forEach(function (k) { var w = (a1 - a0) * (k.leaves / t.leaves); place(k, d + 1, start, start + w, t); start += w; });
    }
    place(tree, 0, -Math.PI / 2, 3 * Math.PI / 2, null);
    placed.forEach(function (pair) {
      var p = pair[0], t = pair[1];
      // a hypha: out from the parent along its radius, then around to the child
      var mr = (p.r + t.r) / 2, mx = cx + mr * Math.cos(t.a), my = cy + mr * Math.sin(t.a);
      var d = "M" + p.x + "," + p.y + " Q" + mx + "," + my + " " + t.x + "," + t.y;
      links.appendChild(svg("path", { d: d, class: "alm-link" + (t.open ? " is-open" : "") }));
    });
    function draw(t) {
      if (t.n) {
        var g = svg("g", { class: "alm-node" + (t.open ? " is-open" : "") + (self.selected === t.id ? " is-selected" : "") + (t.count ? "" : " is-leaf"),
          transform: "translate(" + t.x + "," + t.y + ")", tabindex: "0", role: "button",
          "aria-label": t.n.name + ", " + rankLabel(t.n) + (t.n.x ? ", its members can interbreed" : "") + (t.count ? ", " + t.count + " children" : "") + (t.open ? ", expanded" : "") });
        var rad = 4 + Math.min(10, Math.log(1 + t.count) * 2.2);
        var room = t.span * Math.max(t.r, 1);
        /* A 24px target where the ring can spare it, and never wider than half the gap to
           the next node — a target that swallowed its neighbour would answer for it. */
        g.appendChild(svg("circle", { r: Math.min(12, Math.max(rad, room / 2)), class: "alm-node__hit" }));
        g.appendChild(svg("circle", { r: rad, class: "alm-node__dot" }));
        if (t.n.x) g.appendChild(svg("circle", { r: rad + 3.5, class: "alm-node__ring" }));
        if (t.count && !t.open) {
          var badge = svg("text", { class: "alm-node__count", y: -rad - 4, "text-anchor": "middle" });
          badge.textContent = String(t.count); g.appendChild(badge);
        }
        // a label only where the ring has room for it (hover and selection say the rest)
        if (room > 46 || (t.depth <= 1 && room > 22) || self.selected === t.id || t.open) {
          var outward = Math.cos(t.a) >= 0;
          var lx = (rad + 6) * (outward ? 1 : -1);
          var label = svg("text", { class: "alm-node__label", x: lx, y: 4, "text-anchor": outward ? "start" : "end" });
          label.textContent = t.n.name; g.appendChild(label);
        }
        var title = svg("title"); title.textContent = t.n.name + (written(t.n) ? " (" + written(t.n) + ")" : "") + " · " + rankLabel(t.n) + (t.n.x ? " · its members can interbreed" : ""); g.appendChild(title);
        function act() { self.selected = t.id; if (t.count) self.expanded[t.id] = !self.expanded[t.id]; self.render(); }
        g.addEventListener("click", act);
        g.addEventListener("keydown", function (ev) { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); act(); } });
        nodes.appendChild(g);
      } else {
        var c = svg("circle", { cx: t.x, cy: t.y, r: 5, class: "alm-centre" }); nodes.appendChild(c);
      }
      t.kids.forEach(draw);
    }
    draw(tree);
    var wrap = el("div", { class: "alm-graph" }, [s]);
    body.appendChild(wrap);
    var sel = this.selected && ix.by[this.selected];
    var caption = el("div", { class: "alm-caption" });
    if (sel) {
      caption.appendChild(el("div", { class: "alm-caption__name" }, [
        el("span", { class: "alm-name", text: sel.name }), written(sel) ? el("em", { class: "alm-sci", text: written(sel) }) : null, rankChip(sel)]));
      caption.appendChild(el("div", { class: "alm-caption__acts" }, [
        el("button", { class: "alm-btn alm-btn--primary", type: "button", onclick: function () { self.navigate("profile", sel.id); } }, ["Open profile"]),
        el("button", { class: "alm-btn", type: "button", onclick: function () { self.filters.scope = sel.id; self.query = ""; self.navigate("search", ""); } }, ["Search within"]),
        (ix.children[sel.id] || []).length ? el("span", { class: "alm-note", text: (ix.children[sel.id] || []).length + " children · " + descendantCount(ix, sel.id) + " below" }) : el("span", { class: "alm-note", text: "a leaf" })]));
    } else {
      // The roots are COUNTED AND NAMED FROM THE DATA. This sentence said "Four roots:
      // cellular life, the viruses, the viroids, and the farm's unclassified goods" — and
      // the third root held no viroids and no anything (it was `sicytota`, a name no
      // taxonomy uses, removed 2026-11-02). A caption that states a fact the dataset
      // already carries will say it wrongly the day the dataset changes.
      caption.appendChild(el("p", { class: "alm-note",
        text: "Select a node to see what it is; select it again to expand its children. " +
          ix.roots.length + (ix.roots.length === 1 ? " root: " : " roots: ") +
          ix.roots.map(function (id) { return (ix.by[id] || {}).name || id; }).join(", ") +
          "." }));
    }
    body.appendChild(caption);
  };

  /* ---------------------------------------------------------------- the search */
  Almanac.prototype.results = function () {
    var ix = this.ix, q = this.query.trim().toLowerCase(), f = this.filters, out = [];
    var scopePrefix = f.scope ? f.scope + "-" : "";
    var nodes = ix.doc.nodes || [];
    for (var i = 0; i < nodes.length; i++) {
      var n = nodes[i];
      if (scopePrefix && n.id.indexOf(scopePrefix) !== 0) continue;
      if (f.kingdom && n.id !== f.kingdom && n.id.indexOf(f.kingdom + "-") !== 0) continue;
      if (f.rank && n.rank !== f.rank) continue;
      if (f.common && !sciName(n)) continue;   // a common name beside the scientific one
      if (f.profile && !ix.profiles[n.id]) continue;
      if (f.fits) {
        // `unknown` is NOT a yes: a taxon nobody has described is hidden by this filter and
        // visible without it, which is the whole reason the verdict has three values.
        var info = this.cropOf(n.id);
        if (!info || !info.verdict || info.verdict.answer !== "fits") continue;
      }
      if (q) {
        var hay = (n.name + " " + (n.sci || "")).toLowerCase();
        var at = hay.indexOf(q);
        if (at === -1) continue;
        out.push([at === 0 ? 0 : 1, n]);
      } else out.push([1, n]);
    }
    out.sort(function (a, b) { return a[0] - b[0] || a[1].name.localeCompare(b[1].name); });
    return out.map(function (p) { return p[1]; });
  };
  Almanac.prototype.renderSearch = function (body) {
    var self = this, ix = this.ix, f = this.filters;
    var input = el("input", { class: "alm-input", type: "search", placeholder: "A name, common or scientific", value: this.query,
      "aria-label": "Search the taxa", oninput: function (ev) { self.query = ev.target.value; self.renderResults(list, meta); } });
    var kingdom = el("select", { class: "alm-select", "aria-label": "Kingdom", onchange: function (ev) { f.kingdom = ev.target.value; self.renderResults(list, meta); } },
      [el("option", { value: "", text: "Every kingdom" })].concat(ix.kingdoms.map(function (k) { return el("option", { value: k.id, text: k.name, selected: f.kingdom === k.id ? "selected" : null }); })));
    var rank = el("select", { class: "alm-select", "aria-label": "Level", onchange: function (ev) { f.rank = ev.target.value; self.renderResults(list, meta); } },
      [el("option", { value: "", text: "Every level" })].concat(ix.ranks.map(function (r) { return el("option", { value: r, text: text(r).replace(/_/g, " "), selected: f.rank === r ? "selected" : null }); })));
    function check(key, label) {
      var c = el("input", { type: "checkbox", onchange: function (ev) { f[key] = ev.target.checked; self.renderResults(list, meta); } });
      c.checked = !!f[key];
      return el("label", { class: "alm-check" }, [c, " " + label]);
    }
    var scope = f.scope && ix.by[f.scope] ? el("p", { class: "alm-scope" }, ["Within ", el("strong", { text: ix.by[f.scope].name }), " ",
      el("button", { class: "alm-btn alm-btn--small", type: "button", onclick: function () { f.scope = ""; self.render(); } }, ["Everywhere"])]) : null;
    var filters = [kingdom, rank, check("common", "Has a common name"),
      check("profile", "Has a profile")];
    if (seasonsOf(ix)) filters.push(check("fits", "Only what grows here"));
    var form = el("form", { class: "alm-search", onsubmit: function (ev) { ev.preventDefault(); } }, [
      input, el("div", { class: "alm-search__filters" }, filters), scope]);
    body.appendChild(form);
    var season = this.renderSeason();
    if (season) body.appendChild(season);
    var meta = el("p", { class: "alm-note" }); var list = el("ol", { class: "alm-results" });
    body.appendChild(meta); body.appendChild(list);
    this.renderResults(list, meta);
    var mine = !this.focusing;
    setTimeout(function () { if (mine) { try { input.focus(); } catch (e) { /* no focus */ } } }, 0);
  };
  // The place, the window, and what the place's own calendar says. Drawn above the results
  // because it is the thing that makes them mean something: the same crop answers
  // differently in Fulton and Cuyahoga, and a reader who cannot see which place is being
  // asked about cannot read the answer.
  // How long the window asked about actually is IN THIS PLACE — the number a planting plan
  // is built on, and the one the chips do not show (a chip shows the crop's own window).
  Almanac.prototype.askedSpan = function (place) {
    var s = seasonsOf(this.ix), asked = this.askedNow();
    if (!s || !place || !s.places[place] || !asked.from || !asked.to) return "";
    var from = stageIndex(s, asked.from), to = stageIndex(s, asked.to);
    if (from < 0 || to < 0) return "";
    var days = s.places[place].s[to] - s.places[place].s[from];
    if (!(days > 0)) return "";
    return text(asked.from).replace(/_/g, " ") + " → " +
      text(asked.to).replace(/_/g, " ") + ": " + days + " days here";
  };

  // The controls are drawn on BOTH hosts now: the portal's ask the server, the site's are
  // answered in the browser. Each stage is offered with its date in the chosen county,
  // because "cool spring" means nothing to a reader until it means 30 April.
  Almanac.prototype.renderSeason = function (opts) {
    var self = this, ix = this.ix, s = seasonsOf(ix);
    if (!s) return null;
    opts = opts || {};
    var asked = this.askedNow(), place = text(asked.place), here = text(s.here);
    var days = (s.places && s.places[place] && s.places[place].s) || null;
    var panel = el("div", { class: "alm-season" });
    var known = Object.keys(s.crops || {}).length;
    panel.appendChild(el("div", { class: "alm-season__head" }, [
      el("p", { class: "alm-season__where" },
        days ? ["Season in ", el("strong", { text: self.placeName(place) || place }),
          place === here && this.canAsk() ? el("span", { class: "alm-win__src", text: " · where this instance stands" }) : null]
          : ["No county chosen, so nothing is judged"]),
      el("span", { class: "alm-note", text: self.askedSpan(place) ||
        (opts.calendar ? "" : known + " crops carry a window") })]));

    var places = Object.keys(s.places || {}).sort(function (a, b) {
      return self.placeName(a).localeCompare(self.placeName(b));
    });
    var where = el("select", { class: "alm-select", "aria-label": "County",
      onchange: function (ev) { self.ask({ season_place: ev.target.value }); } },
      [el("option", { value: "", text: "Choose a county" })].concat(places.map(function (node) {
        return el("option", { value: node, text: self.placeName(node),
          selected: node === place ? "selected" : null });
      })));
    function stagePick(key, label, chosen) {
      return el("select", { class: "alm-select", "aria-label": label,
        onchange: function (ev) { var patch = {}; patch[key] = ev.target.value; self.ask(patch); } },
        [el("option", { value: "", text: label })].concat((s.stages || []).map(function (stage, i) {
          var when = days ? dateLabel(days[i]) : "";
          return el("option", { value: stage, text: stage.replace(/_/g, " ") + (when ? ", " + when : ""),
            selected: stage === chosen ? "selected" : null });
        })));
    }
    var controls = [where, stagePick("season_from", "Planted after", text(asked.from)),
      stagePick("season_to", "Harvested before", text(asked.to))];
    if (asked.from || asked.to) {
      controls.push(el("button", { class: "alm-btn alm-btn--small", type: "button",
        onclick: function () { self.ask({ season_from: "", season_to: "" }); } },
        ["Any window"]));
    }
    panel.appendChild(el("div", { class: "alm-season__controls" }, controls));

    if (days) {
      var list = el("ul", { class: "alm-season__dates" });
      (s.stages || []).forEach(function (stage, i) {
        var when = dateLabel(days[i]);
        if (!when) return;
        var edge = stage === asked.from || stage === asked.to;
        list.appendChild(el("li", { class: "alm-date" + (edge ? " is-edge" : "") }, [
          stage.replace(/_/g, " ") + " ", el("b", { text: when })]));
      });
      panel.appendChild(list);
    }
    if (s.note && !opts.calendar) panel.appendChild(el("p", { class: "alm-reason", text: text(s.note) }));
    return panel;
  };

  /* ------------------------------------------------------------ when to plant */
  // The planting calendar: one row per crop WINDOW, drawn on the chosen county's year. Rows,
  // not taxa: 3,193 nodes answer through 144 rows, and a list of every cultivar would say
  // the same thing 2,800 times. Rows that share a name AND a window record are one row (the
  // store files garlic under three nodes; a reader looks for one Garlic), named by the
  // scientific names it stands for, which also tell sweet cherry from sour. The sentence beside each bar says what the bar draws, so the
  // bar is hidden from assistive technology and nothing here is only a picture.
  var KINDS = [
    ["annual", "Annuals", "In the ground between two stages of one season."],
    ["perennial", "Perennials", "Planted once; they hold their ground across seasons."],
    ["overwintering", "Sown in autumn", "In the ground over winter, harvested the next season."],
    ["substrate", "Grown on a substrate", "Not in soil, so no frost date bounds them."]];
  function kindOf(crop) {
    var o = text(crop && crop.o);
    return o === "perennial" || o === "overwintering" || o === "substrate" ? o : "annual";
  }
  // Where a magnitude falls across the year, in percent; -1 when it is not a date.
  function across(qc) { var o = ordinalOf(qc); return o ? (o - 0.5) / 365 * 100 : -1; }
  function spanOn(cls, from, to) {
    var a = across(from), b = across(to);
    if (a < 0 || b < 0 || b <= a) return null;
    return el("span", { class: cls, style: "left:" + a.toFixed(2) + "%;width:" + (b - a).toFixed(2) + "%" });
  }
  function capital(name) { name = text(name); return name.charAt(0).toUpperCase() + name.slice(1); }
  // The letters and digits a name is made of: what two spellings of one name share
  // (`cirneco_dell_etna` and "Cirneco dell'Etna", `md_2` and "MD-2").
  function lettersOf(s) {
    s = text(s).toLowerCase();
    if (s.normalize) s = s.normalize("NFKD").replace(/[\u0300-\u036f]/g, "");
    return s.replace(/[^a-z0-9]+/g, " ").trim();
  }
  // A node's scientific name as a reader writes it, when it has one beside its common name.
  // A title that only spells the name the tree's way is not a second name.
  function sciName(n) {
    var sci = text(n && n.sci).replace(/_/g, " ").trim();
    return sci && lettersOf(sci) !== lettersOf(n.name) ? capital(sci) : "";
  }
  // Which of a merged row's nodes it opens: a named species before a group or a variety.
  function standing(n) { return (sciName(n) ? 2 : 0) + (n.rank === "species" ? 1 : 0); }

  Almanac.prototype.renderCalendar = function (body) {
    var self = this, ix = this.ix, s = seasonsOf(ix), asked = this.askedNow();
    body.appendChild(this.renderSeason({ calendar: true }));
    var place = placeOf(s, text(asked.place));
    if (!place) {
      body.appendChild(el("p", { class: "alm-note", text: "Choose a county above to see when each crop can go in the ground there." }));
      return;
    }
    var both = !!(asked.from && asked.to);
    var from = both ? dayIn(place, asked.from) : 0, to = both ? dayIn(place, asked.to) : 0;
    var rows = [], merged = {};
    Object.keys(s.crops || {}).forEach(function (node) {
      var crop = s.crops[node], n = ix.by[node] || { id: node, name: node };
      var key = [text(n.name).toLowerCase(), text(crop.k) || node, text(crop.a), text(crop.b),
        text(crop.g), text(crop.o)].join("|");
      var row = merged[key], sci = sciName(n);
      if (!row) {
        row = merged[key] = { node: node, n: n, crop: crop, kind: kindOf(crop),
          start: dayIn(place, text(crop.a)), sci: [] };
        rows.push(row);
      } else if (standing(n) > standing(row.n)) { row.node = node; row.n = n; }
      if (sci && row.sci.indexOf(sci) < 0) row.sci.push(sci);
    });
    rows.forEach(function (r) { r.v = self.verdictFor(r.node) || verdictOf(UNKNOWN, ""); });
    var names = {};
    rows.forEach(function (r) { var k = text(r.n.name).toLowerCase(); names[k] = (names[k] || 0) + 1; });
    var fit = rows.filter(function (r) { return r.v.answer === FITS; }).length;
    var shown = rows.filter(function (r) { return !self.filters.fits || r.v.answer === FITS; });

    var only = el("input", { type: "checkbox", onchange: function (ev) { self.filters.fits = ev.target.checked; self.render(); } });
    only.checked = !!this.filters.fits;
    // Finding a crop narrows the rows in place, so the field keeps its focus and its caret.
    // It is the Search view's query: a reader who switches views is still looking for it.
    var find = el("input", { class: "alm-input alm-cal__find", type: "search", placeholder: "Find a crop",
      "aria-label": "Find a crop", value: this.query,
      oninput: function (ev) { self.query = ev.target.value; narrow(); } });
    body.appendChild(el("div", { class: "alm-cal__head" }, [
      el("p", { class: "alm-cal__count" }, [
        el("span", { class: "alm-num", text: String(fit) }), " of ",
        el("span", { class: "alm-num", text: String(rows.length) }),
        " crop windows fit " + (from && to ? "this window" : "the season") + " in " + this.placeName(place.node)]),
      el("div", { class: "alm-cal__tools" }, [find, el("label", { class: "alm-check" }, [only, " Only what fits"])])]));

    var cal = el("div", { class: "alm-cal" }, [this.calendarAxis(place, from, to)]);
    KINDS.forEach(function (kind) {
      var group = shown.filter(function (r) { return r.kind === kind[0]; });
      if (!group.length) return;
      group.sort(function (a, b) {
        return (a.start || 9999) - (b.start || 9999) || text(a.n.name).localeCompare(text(b.n.name));
      });
      var list = el("ul", { class: "alm-cal__rows" });
      group.forEach(function (r) { list.appendChild(self.calendarRow(r, place, from, to, names)); });
      cal.appendChild(el("section", { class: "alm-cal__kind" }, [
        el("h3", { class: "alm-cal__kindname" }, [kind[1] + " ", el("span", { class: "alm-cal__kindcount", text: String(group.length) })]),
        el("p", { class: "alm-cal__kindnote", text: kind[2] }), list]));
    });
    if (!shown.length) {
      cal.appendChild(el("p", { class: "alm-note", text: "Nothing fits this window here. Widen it, or choose Any window." }));
    }
    var none = el("p", { class: "alm-note", text: "No crop here by that name. Try part of it, or look in Search, which holds every taxon." });
    cal.appendChild(none);
    function narrow() {
      var words = text(self.query).toLowerCase().split(/\s+/).filter(Boolean), any = false;
      [].forEach.call(cal.querySelectorAll(".alm-cal__kind"), function (sec) {
        var here = 0;
        [].forEach.call(sec.querySelectorAll(".alm-cal__row"), function (li) {
          var hay = li.getAttribute("data-find") || "";
          li.hidden = !words.every(function (w) { return hay.indexOf(w) !== -1; });
          if (!li.hidden) here += 1;
        });
        sec.hidden = !here;
        sec.querySelector(".alm-cal__kindcount").textContent = String(here);
        if (here) any = true;
      });
      none.hidden = any || !shown.length;
    }
    narrow();
    body.appendChild(cal);
  };
  Almanac.prototype.calendarAxis = function (place, from, to) {
    var s = seasonsOf(this.ix);
    var track = el("div", { class: "alm-cal__track alm-cal__track--axis" });
    MONTHS.forEach(function (m, i) {
      track.appendChild(el("span", { class: "alm-cal__month", style: "left:" + (CUMULATIVE[i] / 365 * 100).toFixed(2) + "%", text: m }));
    });
    var band = from && to ? spanOn("alm-cal__asked", from, to) : null;
    if (band) track.appendChild(band);
    (s.stages || []).forEach(function (stage) {
      var day = dayIn(place, stage), x = across(day);
      if (x >= 0) track.appendChild(el("span", { class: "alm-cal__stage", style: "left:" + x.toFixed(2) + "%",
        title: stage.replace(/_/g, " ") + ", " + dateLabel(day) }));
    });
    var now = new Date(), today = CUMULATIVE[now.getMonth()] + Math.min(now.getDate(), now.getMonth() === 1 ? 28 : 31);
    track.appendChild(el("span", { class: "alm-cal__today", style: "left:" + ((today - 0.5) / 365 * 100).toFixed(2) + "%",
      title: "Today, " + MONTHS[now.getMonth()] + " " + now.getDate() }));
    return el("div", { class: "alm-cal__axis", "aria-hidden": "true" }, [el("span"), track, el("span"), el("span")]);
  };
  Almanac.prototype.calendarRow = function (r, place, from, to, names) {
    var self = this, crop = r.crop, v = r.v, needs = parseInt(crop.g || 0, 10) || 0;
    var after = text(crop.a), before = text(crop.b), sown = dayIn(place, after);
    var track = el("div", { class: "alm-cal__track", "aria-hidden": "true" });
    var band = from && to ? spanOn("alm-cal__asked", from, to) : null;
    if (band) track.appendChild(band);
    var when;
    if (r.kind === "annual") {
      var closes = dayIn(place, before);
      var season = spanOn("alm-cal__season", sown, closes);
      if (season) track.appendChild(season);
      if (v.answer === FITS) {
        var room = spanOn("alm-cal__room", v.earliest, v.latest), grow = spanOn("alm-cal__grow",
          v.earliest, needs ? Math.min(v.earliest + needs, v.latest) : v.latest);
        if (room) track.appendChild(room);
        if (grow) track.appendChild(grow);
        when = dateLabel(v.earliest) + " to " + dateLabel(v.latest) + (needs ? ", needs " + needs + " days" : "");
      } else if (v.answer === DOES_NOT_FIT) {
        when = v.days > 0 ? "Needs " + needs + " days; " + (from && to ? "this window gives " : "the season here gives ") + v.days
          : "Its season here, " + dateLabel(sown) + " to " + dateLabel(closes) + ", misses this window";
      } else {
        when = after && before ? "This county has no date for its window" : "No planting window recorded";
      }
    } else if (r.kind === "substrate") {
      track.appendChild(el("span", { class: "alm-cal__any" }));
      when = v.answer === DOES_NOT_FIT ? "Needs " + needs + " days; this window gives " + v.days
        : "Any time" + (needs ? ", about " + needs + " days" : "");
    } else {
      var x = across(sown), verb = r.kind === "perennial" ? "Plant" : "Sow";
      if (x >= 0) track.appendChild(el("span", { class: "alm-cal__onward" + (v.answer === FITS ? "" : " is-out"),
        style: "left:" + x.toFixed(2) + "%" }));
      when = !sown ? "Any time; it holds its ground"
        : v.answer === DOES_NOT_FIT ? (r.kind === "perennial" ? "Planted" : "Sown") + " after " + dateLabel(sown) + ", outside this window"
        : verb + " after " + dateLabel(sown) + (r.kind === "perennial" ? "; it holds its ground" : "; harvest next season");
    }
    var name = text(r.n.name), parent = r.n.p && this.ix.by[r.n.p];
    return el("li", { class: "alm-cal__row is-" + v.answer, "data-find": (name + " " + r.sci.join(" ")).toLowerCase() }, [
      el("p", { class: "alm-cal__who" }, [
        el("a", { class: "alm-cal__name", href: "#" + (self.opts.hash || "almanac") + ":txa=" + r.node,
          onclick: function (ev) { ev.preventDefault(); self.navigate("profile", r.node); } }, [capital(name)]),
        r.sci.length ? el("em", { class: "alm-cal__sci", text: r.sci.join(", ") })
          : names[name.toLowerCase()] > 1 && parent ? el("span", { class: "alm-cal__in", text: "in " + parent.name }) : null]),
      track,
      el("p", { class: "alm-cal__when", text: when }),
      el("span", { class: "alm-cal__verdict alm-cal__verdict--" + v.answer, title: text(v.reason) },
        [v.answer === FITS ? "Fits" : v.answer === DOES_NOT_FIT ? "Doesn’t fit" : "Unknown"])]);
  };

  Almanac.prototype.renderResults = function (list, meta) {
    var self = this, ix = this.ix, rows = this.results(), LIMIT = 200;
    list.innerHTML = "";
    meta.textContent = rows.length ? (rows.length + " taxa" + (rows.length > LIMIT ? ", the first " + LIMIT + " shown; narrow the search for the rest" : "")) : "Nothing by that name. Try a part of it, or clear a filter.";
    rows.slice(0, LIMIT).forEach(function (n) {
      var parent = n.p && ix.by[n.p];
      list.appendChild(el("li", { class: "alm-result" }, [
        el("a", { class: "alm-result__name", href: "#" + (self.opts.hash || "almanac") + ":txa=" + n.id,
          onclick: function (ev) { ev.preventDefault(); self.navigate("profile", n.id); } }, [n.name]),
        written(n) ? el("em", { class: "alm-sci", text: written(n) }) : null,
        rankChip(n),
        (function () { var info = self.cropOf(n.id); return info ? windowChip(info) : null; })(),
        parent ? el("span", { class: "alm-result__in", text: "in " + parent.name }) : null,
        n.c ? el("span", { class: "alm-result__count", text: n.c + " below" }) : null,
        ix.profiles[n.id] ? el("span", { class: "alm-result__profile", text: "profile" }) : null]));
    });
  };

  /* ------------------------------------------------- photographs and crossing */
  // The photograph a taxon's profile names, where this host can show it: at the address a
  // host serves the slot by (a channel does), else the site's own copy by the entry's name,
  // else under the address a page says a channel serves slots at. That last one is ASKED
  // FOR, not known: the page holds no list of what the channel serves, so a slot nobody
  // filed answers nothing and its picture is taken away again (`unserved`).
  Almanac.prototype.photoOf = function (id, kind) {
    var prof = this.ix.profiles[id] || {}, images = this.opts.images || {};
    var kinds = kind ? [kind] : Object.keys(prof);
    for (var i = 0; i < kinds.length; i++) {
      var p = prof[kinds[i]] || {};
      var served = images.bySlot && p.lcl_id ? text(images.bySlot[p.lcl_id]) : "";
      if (served) return { src: served, credit: p.credit || null, own: false, name: text(p.label || p.name) };
      var file = images.manifest && (images.manifest[p.name] || images.manifest[p.label]);
      if (file) return { src: text(images.dir) + file, credit: p.credit || null, own: true, name: text(p.label || p.name) };
      if (images.servedAt && p.lcl_id) {
        return { src: text(images.servedAt) + encodeURIComponent(p.lcl_id), credit: p.credit || null,
          own: false, asked: true, name: text(p.label || p.name) };
      }
    }
    return null;
  };
  // A picture that was asked for and not answered leaves what stands where there is none.
  function unserved(img, instead) {
    img.addEventListener("error", function () {
      var holder = img.parentNode;
      if (!holder) return;
      if (instead) holder.replaceChild(instead(), img); else if (holder.parentNode) holder.parentNode.removeChild(holder);
    });
    return img;
  }
  // Who made a photograph and on what terms: its maker, its licence, where it is from.
  function creditLine(credit) {
    var licence = text(credit.licence);
    return el("figcaption", { class: "alm-credit" }, [
      "Photograph: " + text(credit.by) + ", ",
      credit.licence_url ? el("a", { href: credit.licence_url, rel: "noopener license", target: "_blank" }, [licence]) : licence,
      ", ",
      el("a", { href: credit.source, rel: "noopener", target: "_blank" }, ["from its source"]),
      // What every host can say of the copy it keeps, and no host can say less: this page
      // does not know what was done to the file, only that it is not the maker's own.
      ". This copy may be smaller than the original or saved in another format."]);
  }
  Almanac.prototype.linkTo = function (id, label, cls) {
    var self = this;
    return el("a", { class: cls || null, href: "#" + (this.opts.hash || "almanac") + ":txa=" + id,
      onclick: function (ev) { ev.preventDefault(); self.navigate("profile", id); } }, [label]);
  };
  // On a member's profile: the group it can interbreed within. The group's own profile
  // carries the view instead, so it says nothing here.
  Almanac.prototype.crossLine = function (n) {
    var root = n.xr && this.ix.by[n.xr];
    if (!root) return null;
    return el("p", { class: "alm-cross" }, ["Can interbreed with anything in ",
      this.linkTo(root.id, root.name + (root.xn ? " (" + root.xn + ")" : ""))]);
  };
  // The view attached at a group whose members can interbreed: every member with its
  // photograph, and a member that is divided into groups of breeds shown as those groups.
  // The parts are the dataset's (`attached`, which the rule's own module writes): which
  // taxa stand together is never decided here.
  Almanac.prototype.crossingGroups = function (n) {
    var ix = this.ix, parts = (ix.doc.attached || {})[n.id] || [];
    return parts.map(function (part) {
      var group = part.g && ix.by[part.g], of = part.of && ix.by[part.of];
      return { link: group ? group.id : "", of: of || null,
        title: group ? group.name : (of ? "In no group" : ""),
        items: (part.ids || []).map(function (id) { return ix.by[id]; }).filter(Boolean) };
    }).filter(function (g) { return g.items.length; });
  };
  Almanac.prototype.renderCrossing = function (n) {
    var self = this, groups = this.crossingGroups(n);
    var total = groups.reduce(function (a, g) { return a + g.items.length; }, 0);
    var sec = el("section", { class: "alm-section alm-x", "data-crossing": n.id }, [
      el("h3", { class: "alm-h3", text: "Can interbreed" }),
      el("p", { class: "alm-x__lede", text: "Everything beneath " + n.name + (n.xn ? " (" + n.xn + ")" : "") +
        " can interbreed: " + total + " shown here" + (groups.length > 1 ? ", in " + groups.length + " groups." : ".") })]);
    function count(g) { return g.items.length + (g.of ? " in " + g.of.name : ""); }
    if (groups.length > 2) {
      // One control reaches any part: twenty-five buttons would stand between the reader
      // and the first photograph.
      var pick = el("select", { class: "alm-select alm-x__pick", "aria-label": "Go to a group",
        onchange: function (ev) {
          var at = sec.querySelector("[data-crossing-group='" + ev.target.value + "']");
          if (at && at.scrollIntoView) at.scrollIntoView({ block: "start" });
          ev.target.value = "";
        } }, [el("option", { value: "", text: "Go to a group" })].concat(groups.map(function (g, i) {
          return el("option", { value: String(i), text: (g.title || n.name) + " (" + count(g) + ")" });
        })));
      sec.appendChild(pick);
    }
    groups.forEach(function (g, i) {
      var head = g.title ? el("h4", { class: "alm-x__title" }, [
        g.link ? self.linkTo(g.link, g.title) : el("span", { text: g.title }),
        el("span", { class: "alm-x__of", text: count(g) })]) : null;
      sec.appendChild(el("div", { class: "alm-x__group", "data-crossing-group": String(i) }, [
        head, el("ul", { class: "alm-x__grid" }, g.items.map(function (m) { return el("li", {}, [self.crossCard(m)]); }))]));
    });
    // Said only where a photograph is shown: a group whose members have none has nobody to name.
    var pictured = groups.some(function (g) { return g.items.some(function (m) { return !!self.photoOf(m.id); }); });
    if (pictured) sec.appendChild(el("p", { class: "alm-note", text: "Open one for who took its photograph and on what terms." }));
    return sec;
  };
  Almanac.prototype.crossCard = function (m) {
    var shot = this.photoOf(m.id), card = this.linkTo(m.id, "", "alm-xcard");
    function none() { return el("span", { class: "alm-xcard__none", text: "No photograph yet" }); }
    var img = shot ? el("img", { src: shot.src, alt: m.name, loading: "lazy", decoding: "async",
      title: shot.credit ? "Photograph: " + text(shot.credit.by) + ", " + text(shot.credit.licence) : null }) : null;
    if (img && shot.asked) unserved(img, none);
    var pic = el("span", { class: "alm-xcard__pic" }, [img || none()]);
    card.appendChild(pic);
    card.appendChild(el("span", { class: "alm-xcard__name", text: m.name }));
    if (m.xn) card.appendChild(el("span", { class: "alm-xcard__sci", text: m.xn }));
    return card;
  };

  /* ---------------------------------------------------------------- the profile */
  Almanac.prototype.renderProfile = function (body) {
    var self = this, ix = this.ix, n = ix.by[this.txa];
    if (!n) { body.appendChild(el("p", { class: "alm-note", text: "No taxon at " + this.txa + "." })); return; }
    body.appendChild(el("div", { class: "alm-profile__bar" }, [
      el("button", { class: "alm-btn", type: "button", onclick: function () { self.back(); } }, ["← Back"]),
      el("code", { class: "alm-id", text: n.id })]));
    body.appendChild(el("header", { class: "alm-profile__head" }, [
      el("h2", { class: "alm-profile__name", text: n.name }),
      written(n) ? el("p", { class: "alm-profile__sci" }, [el("em", { text: written(n) })]) : null,
      el("p", { class: "alm-profile__rank" }, ["Level: ", rankChip(n)]),
      this.crossLine(n)]));
    // lineage: a hypha from the root to the parent, each node a link
    var line = lineage(ix, n.id);
    var strand = el("nav", { class: "alm-lineage", "aria-label": "Lineage" });
    line.forEach(function (id) {
      var a = ix.by[id];
      strand.appendChild(el("a", { class: "alm-lineage__a", href: "#" + (self.opts.hash || "almanac") + ":txa=" + id,
        title: rankLabel(a), onclick: function (ev) { ev.preventDefault(); self.navigate("profile", id); } }, [a.name]));
    });
    strand.appendChild(el("span", { class: "alm-lineage__a is-here", text: n.name }));
    body.appendChild(el("section", { class: "alm-section" }, [el("h3", { class: "alm-h3", text: line.length ? "Lineage" : "A root" }), strand]));
    // the season: what this taxon needs, what the place offers, and the join of the two
    var info = this.cropOf(n.id);
    var seasons = seasonsOf(ix);
    if (seasons && (info || seasonBranches(ix)[branchOf(ix, n.id)])) {
      var rows = el("dl", { class: "alm-rows" });
      function srow(k, v) { if (v) { rows.appendChild(el("dt", { text: k })); rows.appendChild(el("dd", {}, [v])); } }
      if (info) {
        var crop = info.crop, verdict = info.verdict || {};
        srow("Planted", el("span", { text: crop.a ? "after " + text(crop.a).replace(/_/g, " ") : "\u2014" }));
        srow("Harvested", el("span", { text: crop.b ? "before " + text(crop.b).replace(/_/g, " ") : "not within one season" }));
        srow("Takes", el("span", { text: crop.g ? crop.g + " days to first harvest" : "unrecorded" }));
        srow("Occupies", el("span", { text: text(crop.o) || "\u2014" }));
        srow("Recorded", info.own
          ? el("span", { text: "on this taxon" })
          : el("span", {}, ["inherited from ",
              el("a", { href: "#" + (self.opts.hash || "almanac") + ":txa=" + info.at,
                onclick: function (ev) { ev.preventDefault(); self.navigate("profile", info.at); } },
                [(ix.by[info.at] || {}).name || info.at])]));
        if (verdict.answer) {
          srow("Here", el("span", {}, [windowChip(info), " ",
            el("span", { class: "alm-reason", text: text(verdict.reason) })]));
        }
      } else {
        rows.appendChild(el("dt", { text: "Window" }));
        rows.appendChild(el("dd", {}, [el("span", {
          text: "none recorded for this taxon or anything above it, so it is neither "
            + "offered nor hidden by a season filter" })]));
      }
      body.appendChild(el("section", { class: "alm-section" }, [
        el("h3", { class: "alm-h3", text: "Season" }), rows]));
    }
    // what can interbreed: drawn at a group and at no other node
    if (n.x) body.appendChild(this.renderCrossing(n));
    // the datum-doc derived profile, when the taxon carries one
    var prof = ix.profiles[n.id];
    if (prof) {
      var sec = el("section", { class: "alm-section alm-section--profile" }, [el("h3", { class: "alm-h3", text: "Profile" })]);
      Object.keys(prof).forEach(function (kind) {
        var p = prof[kind] || {};
        var rows = el("dl", { class: "alm-rows" });
        function row(k, v) { if (v) { rows.appendChild(el("dt", { text: k })); rows.appendChild(el("dd", {}, [v])); } }
        row("Kind", el("span", { text: kind + " profile (a datum document derived from this taxon)" }));
        // Said only where it says something: a profile named as its taxon is, or as the
        // tree spells it, would repeat the heading above.
        var known = text(p.label || p.name);
        var heard = [lettersOf(n.name), lettersOf(n.sci), lettersOf(n.xn)];
        row("Known as", known && heard.indexOf(lettersOf(known)) < 0 ? el("span", { text: known }) : null);
        row("Photograph", p.lcl_id ? el("code", { text: "artifact slot " + p.lcl_id }) : null);
        row("Collection", p.collection ? el("code", { text: p.collection }) : null);
        var shot = self.photoOf(n.id, kind);
        var shown = shot ? el("img", { src: shot.src, alt: n.name + ", photographed", loading: "lazy" }) : null;
        if (shown && shot.asked) unserved(shown, null);
        var fig = shot ? el("figure", { class: "alm-figure" }, [
          shown,
          shot.credit ? creditLine(shot.credit)
            : shot.own ? el("figcaption", { class: "alm-note", text: "The site's copy of the photograph the artifact slot names." }) : null]) : null;
        sec.appendChild(el("div", { class: "alm-profile__kind" }, [fig, rows]));
      });
      body.appendChild(sec);
    }
    // children, as cards. A group whose members can interbreed has shown them above, each
    // with its photograph, so it keeps the two ways on and does not list them twice.
    var kids = (ix.children[n.id] || []).map(function (id) { return ix.by[id]; });
    kids.sort(function (a, b) { return a.name.localeCompare(b.name); });
    var grid = el("div", { class: "alm-cards" });
    (n.x ? [] : kids).forEach(function (k) {
      grid.appendChild(el("article", { class: "alm-card" }, [
        el("h4", { class: "alm-card__name" }, [el("a", { href: "#" + (self.opts.hash || "almanac") + ":txa=" + k.id,
          onclick: function (ev) { ev.preventDefault(); self.navigate("profile", k.id); } }, [k.name])]),
        written(k) ? el("em", { class: "alm-sci", text: written(k) }) : null,
        el("p", { class: "alm-card__meta" }, [rankChip(k), (function () { var ki = self.cropOf(k.id); return ki ? windowChip(ki) : null; })(), k.c ? el("span", { class: "alm-note", text: " · " + k.c + " below" }) : el("span", { class: "alm-note", text: " · a leaf" })]),
        el("p", { class: "alm-card__acts" }, [
          el("button", { class: "alm-btn alm-btn--small", type: "button", onclick: function () { self.navigate("profile", k.id); } }, ["Open"]),
          k.c ? el("button", { class: "alm-btn alm-btn--small", type: "button", onclick: function () { self.filters.scope = k.id; self.query = ""; self.navigate("search", ""); } }, ["Search within"]) : null])]));
    });
    body.appendChild(el("section", { class: "alm-section" }, [
      el("h3", { class: "alm-h3", text: kids.length ? "Children (" + kids.length + ")" : "No children" }),
      kids.length ? el("p", { class: "alm-section__acts" }, [
        el("button", { class: "alm-btn alm-btn--small", type: "button", onclick: function () { self.filters.scope = n.id; self.query = ""; self.navigate("search", ""); } }, ["Search within " + n.name]),
        el("button", { class: "alm-btn alm-btn--small", type: "button", onclick: function () { self.expanded[n.id] = true; line.forEach(function (id) { self.expanded[id] = true; }); self.selected = n.id; self.navigate("graph", ""); } }, ["Show in the tree"])]) : null,
      grid]));
  };

  /* ---------------------------------------------------------------- mounting */
  var instances = [];
  // The portal answers a narrowed season by drawing the tool again, which mounts a NEW
  // browser. What the visitor was looking at rides across that one remount: the view, the
  // query, the filters and the control in use. Without it, a county chosen from Search or
  // When to plant landed them on the Tree with their query gone, and the narrowed answer
  // was somewhere they were not looking.
  var carried = null;
  function mount(root, opts) {
    ensureStyles();
    root.classList.add("alm");
    var a = new Almanac(root, opts || {});
    instances.push(a);
    if (carried && !a.opts.hash && Date.now() - carried.at < 60000) {
      a.view = carried.view; a.query = carried.query; a.filters = carried.filters;
      a.focusOnce = carried.focus;
    }
    carried = null;
    var dataset = (opts && opts.dataset) || root.getAttribute("data-dataset");
    var ready = a.load(dataset).then(function () { a.render(); return a; });
    a.ready = ready;
    return a;
  }
  function init(arg) {
    // the site's router: `#almanac`, `#almanac:tree`, `#almanac:search`,
    // `#almanac:season`, `#almanac:season=<county>`, `#almanac:txa=<id>`
    var root = document.getElementById("almanac");
    if (!root) return;
    var a = instances[0];
    if (!a) {
      var manifestUrl = root.getAttribute("data-images-manifest"), dir = root.getAttribute("data-images-dir") || "";
      // Where a channel serves the photographs this page keeps no copy of (`photoOf`). The
      // page's own copies are asked for first, and whether or not they come the address
      // stands: a photograph is a convenience, and the profile stands without one.
      var servedAt = root.getAttribute("data-images-served-at") || "";
      var settle = function (m) {
        if (!m && !servedAt) return;
        a.opts.images = { manifest: m || null, dir: dir, servedAt: servedAt };
        if (a.ix && a.view === "profile") a.render();
      };
      a = mount(root, { hash: "almanac", view: root.getAttribute("data-view") || "" });
      if (manifestUrl) {
        fetch(manifestUrl, { credentials: "omit" }).then(function (r) { return r.ok ? r.json() : null; })
          .then(settle, function () { settle(null); });
      } else settle(null);
      a.ready.then(function () { a.restoreLocal(); a.applyArg(arg); });
      return;
    }
    if (a.ix) a.applyArg(arg);
  }
  window.MicyteAlmanac = { mount: mount, init: init, seasonWindow: seasonWindow, judgeAll: judgeAll,
    monthDay: monthDay, stages: STAGES.slice(), version: "1.2.0" };
})();
