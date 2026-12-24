/**
 * The network ATLAS: counties first, then a county's municipalities, then the dots.
 *
 * Operator, 2026-10-18: "I would rather have a user select a county to zoom into first
 * before showing dots. Maybe just having counties show a single number circle. Zoom in or
 * selecting a county should show community outlines with further circled numbers."
 *
 * ONE RENDERER, TWO SURFACES. The portal's Network page and micyte.com/network draw the
 * same thing from different corpora (the portal's network_map payload; the site's MSS
 * offering), and the count in a circle has to mean the same thing on both. So the rule
 * lives here, in a file that knows neither surface, and the site carries a byte-for-byte
 * copy written and drift-gated by fnd_app/scripts/export_tool_demos.py.
 *
 * THE RULE. A node counts toward a region when its msn IS that region or lies beneath it —
 * prefix containment, `micyte/domains/registry/levels.py:is_under`. A county is the first
 * five segments of an msn (levels.COUNTY, depth 4) and a municipality the first seven
 * (levels.MUNICIPALITY, depth 6). A COORDINATE NEVER PLACES A NODE IN A REGION: a node
 * whose dot falls inside Summit County's outline but whose address is filed under Portage
 * counts in Portage. A node with no coordinate still counts — it simply has no dot — and
 * a node whose address reaches no drawn region is counted and said, never dropped.
 *
 * What a surface DECLARES (mount(host, decl)):
 *   nodes            [{msn, name, lon, lat, color}]   lon/lat may be null
 *   loadCounties()   -> Promise<[{node, label, rings}]>          rings: [[[lon,lat],…],…]
 *   loadMunicipalities(countyNode) -> Promise<[{node, label, jurisdiction, rings}]>
 *   onNode(node)     a dot (or a node in the index) was chosen
 *   onScope(scope)   {level, county, municipality, node} after every level change
 *   indexHost        where the index of places goes (default: inside the atlas)
 *   noun             ["node", "nodes"]
 *   rootLabel        "Ohio"
 *   inset()          {top,right,bottom,left} px of the map covered by surface chrome
 *   touch            "map" (the map takes every gesture) | "page" (the page keeps scrolling)
 *   choropleth       true: a county (and, opened, a county's places) is SHADED by how many
 *                    nodes it holds, in FOUR STEPS on a square-root ramp so a county of one
 *                    still shows beside one of ninety (four, so a key beside the map can
 *                    show every shade there is: `data-atlas-step` 1..4, `STEP_WEIGHTS`); the
 *                    shaded regions take the press and the keyboard and no circles are drawn
 *                    above the dots (operator's mock-up, 2026-11-30)
 *   fit              "held": at the top level the map opens on the counties that HOLD nodes,
 *                    with room for their neighbours, in place of the whole state (a dozen
 *                    shaded counties were drawn among eighty-eight)
 *   onScope(scope)   told on every move: {level, county, municipality, node, label, count}
 *                    and, at the top level, `top` {node, label, n, step} (the county holding
 *                    the most; the first by name among equals) and `held` (how many hold any)
 *   head             "crumbs": over the map only the way back up, and nothing at the top
 *                    level; anything else draws the crumbs and the sentence counting them
 *
 * Returns {select(node), focusNode(msn), setFilter(fn), scope(), up(), refit(), destroy()}.
 * `MyCiteAtlas.STEP_WEIGHTS` is the weight of each of the four shades, for a key.
 */
(function (root) {
  "use strict";

  var SVGNS = "http://www.w3.org/2000/svg";
  var COUNTY_SEGMENTS = 5;        // levels.COUNTY + 1
  var MUNICIPALITY_SEGMENTS = 7;  // levels.MUNICIPALITY + 1
  var WORLD_W = 1000;

  // ── The rule (pure; exported for the tests) ────────────────────────────────
  function ancestor(msn, segments) {
    var token = String(msn == null ? "" : msn);
    if (!token) return "";
    var parts = token.split("-");
    return parts.length >= segments ? parts.slice(0, segments).join("-") : "";
  }
  function isUnder(address, region) {
    var a = String(address || ""), r = String(region || "");
    return !!r && (a === r || a.indexOf(r + "-") === 0);
  }
  // Group nodes by the region their msn names at `segments`, among `regions` (a set
  // object). What names no region in the set is `rest` — counted by the caller, said
  // out loud, never moved into the nearest outline.
  function tally(nodes, regions, segments) {
    var by = {}, rest = [];
    (nodes || []).forEach(function (n) {
      var a = ancestor(n && n.msn, segments);
      if (a && regions[a]) (by[a] = by[a] || []).push(n);
      else rest.push(n);
    });
    return { by: by, rest: rest };
  }
  function hasPoint(n) {
    return n && n.lon != null && n.lat != null && isFinite(+n.lon) && isFinite(+n.lat);
  }

  // ── Style: structure here, colour from the surface ──────────────────────────
  // Every colour is a custom property the surface sets from its own tokens; the
  // fallbacks are only what draws when a surface sets nothing. `:where()` keeps all of
  // this at zero specificity so a surface's own rule always wins.
  var CSS = [
    ":where(.atlas){position:relative;width:100%;height:100%;min-height:0;overflow:hidden;",
    "font-family:var(--atlas-font,inherit);color:var(--atlas-ink,#ece5d4);background:var(--atlas-sea,transparent)}",
    ":where(.atlas__map){position:absolute;inset:0;width:100%;height:100%;display:block;user-select:none;-webkit-user-select:none}",
    ":where(.atlas[data-touch=map] .atlas__map){touch-action:none}",
    ":where(.atlas[data-touch=page] .atlas__map){touch-action:pan-x pan-y}",
    ":where(.atlas__region){fill:var(--atlas-ground,#1e1a13);stroke:var(--atlas-edge,#332b20);stroke-width:1;",
    "vector-effect:non-scaling-stroke;cursor:pointer;transition:fill .15s ease,stroke .15s ease}",
    "@media (hover: hover) { :where(.atlas__region:hover) {stroke:var(--atlas-structure,#c68a3d)} }",
    ":where(.atlas__region.is-other){fill:var(--atlas-ground-quiet,transparent);opacity:.55}",
    ":where(.atlas__region.is-sel){fill:var(--atlas-ground-sel,rgba(198,138,61,.10));stroke:var(--atlas-structure,#c68a3d);stroke-width:1.6}",
    ":where(.atlas__muni){fill:transparent;stroke:var(--atlas-muni-edge,rgba(198,138,61,.45));stroke-width:.8;",
    "vector-effect:non-scaling-stroke;cursor:pointer}",
    "@media (hover: hover) { :where(.atlas__muni:hover) {fill:var(--atlas-ground-sel,rgba(198,138,61,.10));stroke:var(--atlas-structure,#c68a3d)} }",
    ":where(.atlas__muni.is-sel){fill:var(--atlas-ground-sel,rgba(198,138,61,.10));stroke:var(--atlas-structure,#c68a3d);stroke-width:1.8}",
    ":where(.atlas__muni.is-other){opacity:.5}",
    ":where(.atlas[data-choropleth] .atlas__region.has-n){fill:color-mix(in srgb,var(--atlas-heat,#2e7aa0) calc(var(--atlas-w,0) * 100%),var(--atlas-ground,#1e1a13))}",
    ":where(.atlas[data-choropleth] .atlas__muni.has-n){fill:color-mix(in srgb,var(--atlas-heat,#2e7aa0) calc(var(--atlas-w,0) * 100%),transparent)}",
    ":where(.atlas[data-choropleth] .atlas__region.has-n:focus-visible,.atlas[data-choropleth] .atlas__muni.has-n:focus-visible){outline:none;stroke:var(--atlas-focus,#c68a3d);stroke-width:2.4}",
    ":where(.atlas__count){cursor:pointer;outline:none}",
    ":where(.atlas__countDisc){fill:var(--atlas-count,#ece5d4);stroke:var(--atlas-structure,#c68a3d);stroke-width:2.5;",
    "vector-effect:non-scaling-stroke}",
    ":where(.atlas__countRing){fill:none;stroke:transparent;stroke-width:3;vector-effect:non-scaling-stroke}",
    "@media (hover: hover) { :where(.atlas__count:hover .atlas__countDisc) {stroke-width:3.5} }",
    ":where(.atlas__count:focus-visible .atlas__countRing){stroke:var(--atlas-focus,#c68a3d)}",
    ":where(.atlas__countNum){fill:var(--atlas-count-ink,#16130e);font-family:var(--atlas-num-font,inherit);",
    "font-weight:600;font-variant-numeric:tabular-nums;text-anchor:middle;dominant-baseline:central;pointer-events:none}",
    ":where(.atlas__leader){stroke:var(--atlas-structure,#c68a3d);stroke-width:1;vector-effect:non-scaling-stroke;opacity:.7}",
    ":where(.atlas__dot){cursor:pointer;outline:none}",
    ":where(.atlas__dotDisc){stroke:var(--atlas-dot-edge,#16130e);stroke-width:1.5;vector-effect:non-scaling-stroke}",
    ":where(.atlas__dot.is-sel .atlas__dotDisc){stroke:var(--atlas-count,#ece5d4);stroke-width:3}",
    ":where(.atlas__dot:focus-visible .atlas__countRing){stroke:var(--atlas-focus,#c68a3d)}",
    ":where(.atlas__layer){transition:opacity .22s ease}",
    ":where(.atlas.is-moving .atlas__layer--marks){opacity:0}",
    ":where(.atlas__head){position:absolute;z-index:2;max-width:min(34rem,calc(100% - 1.5rem));pointer-events:none}",
    ":where(.atlas__head > *){pointer-events:auto}",
    ":where(.atlas__crumbs ol){display:flex;flex-wrap:wrap;align-items:baseline;gap:.15rem .35rem;margin:0;padding:0;list-style:none}",
    ":where(.atlas__crumbs li){display:inline-flex;align-items:baseline;gap:.35rem}",
    ":where(.atlas__crumbs li + li)::before{content:'\\203A';color:var(--atlas-ink-quiet,#a79b84)}",
    ":where(.atlas__crumb){font:inherit;font-size:1rem;color:var(--atlas-ink-quiet,#a79b84);background:none;border:0;",
    "padding:.15rem .1rem;cursor:pointer;text-decoration:underline;text-decoration-color:var(--atlas-structure,#c68a3d);",
    "text-underline-offset:.22em}",
    "@media (hover: hover) { :where(.atlas__crumb:hover) {color:var(--atlas-ink,#ece5d4)} }",
    ":where(.atlas__crumb:focus-visible,.atlas__item:focus-visible,.atlas__back:focus-visible){outline:2px solid var(--atlas-focus,#c68a3d);outline-offset:2px}",
    ":where(.atlas__here){font-size:1rem;font-weight:600;color:var(--atlas-ink,#ece5d4)}",
    ":where(.atlas__sum){margin:.2rem 0 0;font-size:.82rem;line-height:1.45;color:var(--atlas-ink-quiet,#a79b84)}",
    ":where(.atlas__index){font-size:.88rem}",
    ":where(.atlas__indexH){margin:0 0 .4rem;font-size:.95rem;font-weight:600;color:var(--atlas-ink,#ece5d4)}",
    ":where(.atlas__list){list-style:none;margin:0;padding:0}",
    ":where(.atlas__item){display:flex;align-items:center;gap:.6rem;width:100%;min-height:2.25rem;padding:.3rem .25rem;",
    "font:inherit;text-align:left;color:var(--atlas-ink,#ece5d4);background:none;border:0;",
    "border-bottom:1px solid var(--atlas-edge,#332b20);cursor:pointer}",
    "@media (hover: hover) { :where(.atlas__item:hover) {background:var(--atlas-ground-sel,rgba(198,138,61,.10))} }",
    ":where(.atlas__itemName){flex:1 1 auto;min-width:0}",
    ":where(.atlas__itemNum){flex:0 0 auto;min-width:1.9rem;padding:.05rem .4rem;border-radius:999px;text-align:center;",
    "font-variant-numeric:tabular-nums;font-family:var(--atlas-num-font,inherit);font-weight:600;font-size:.8rem;",
    "color:var(--atlas-count-ink,#16130e);background:var(--atlas-count,#ece5d4);box-shadow:0 0 0 2px var(--atlas-structure,#c68a3d)}",
    ":where(.atlas__itemDot){flex:0 0 auto;width:.7rem;height:.7rem;border-radius:50%}",
    ":where(.atlas__itemNote){flex:0 0 auto;font-size:.75rem;color:var(--atlas-ink-quiet,#a79b84)}",
    ":where(.atlas__note){margin:.6rem 0 0;font-size:.8rem;line-height:1.5;color:var(--atlas-ink-quiet,#a79b84)}",
    ":where(.atlas__more){margin-top:.5rem}",
    ":where(.atlas__more > summary){cursor:pointer;font-size:.82rem;color:var(--atlas-ink-quiet,#a79b84);padding:.3rem 0}",
    ":where(.atlas__more > summary:focus-visible){outline:2px solid var(--atlas-focus,#c68a3d);outline-offset:2px}",
    ":where(.atlas__item--quiet){color:var(--atlas-ink-quiet,#a79b84)}",
    ":where(.atlas__status){position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);margin:0;",
    "font-size:.9rem;color:var(--atlas-ink-quiet,#a79b84)}",
    "@media (prefers-reduced-motion: reduce){:where(.atlas__layer,.atlas__region){transition:none}}"
  ].join("");

  function injectStyle() {
    if (typeof document === "undefined" || document.getElementById("atlas-style")) return;
    var st = document.createElement("style");
    st.id = "atlas-style";
    st.textContent = CSS;
    // FIRST in <head>, so any stylesheet the surface loads comes later and wins ties.
    var head = document.head || document.documentElement;
    head.insertBefore(st, head.firstChild);
  }

  // ── Small helpers ───────────────────────────────────────────────────────────
  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  }
  function svg(tag, attrs) {
    var n = document.createElementNS(SVGNS, tag);
    if (attrs) for (var k in attrs) if (Object.prototype.hasOwnProperty.call(attrs, k)) n.setAttribute(k, attrs[k]);
    return n;
  }
  // "summit_county" -> "Summit County". A label that already reads as a name is left alone.
  function readable(label, node) {
    var s = String(label || node || "");
    if (s.indexOf("_") === -1 && /[A-Z]/.test(s)) return s;
    return s.split(/[_\s]+/).filter(Boolean).map(function (w) {
      return w.charAt(0).toUpperCase() + w.slice(1);
    }).join(" ");
  }
  function plural(n, noun) { return n + " " + (n === 1 ? noun[0] : noun[1]); }
  // The four shades a held region wears, lightest first: how much of the heat colour is
  // mixed into the ground.
  var STEP_WEIGHTS = [0.3, 0.52, 0.76, 1];
  function reducedMotion() {
    return !!(root.matchMedia && root.matchMedia("(prefers-reduced-motion: reduce)").matches);
  }
  function now() { return (root.performance && performance.now) ? performance.now() : +new Date(); }

  // ── Geometry ───────────────────────────────────────────────────────────────
  // Equirectangular with the cosine of the middle latitude, fixed once over the
  // counties for the life of the atlas: every level is a viewBox over the SAME world, so
  // moving between them is a camera move and nothing is reprojected.
  function makeWorld(regions) {
    var b = { x0: Infinity, y0: Infinity, x1: -Infinity, y1: -Infinity };
    regions.forEach(function (r) {
      r.rings.forEach(function (ring) {
        ring.forEach(function (c) {
          if (c[0] < b.x0) b.x0 = c[0]; if (c[0] > b.x1) b.x1 = c[0];
          if (c[1] < b.y0) b.y0 = c[1]; if (c[1] > b.y1) b.y1 = c[1];
        });
      });
    });
    if (!isFinite(b.x0)) b = { x0: -84.9, y0: 38.4, x1: -80.5, y1: 42.0 };
    var k = Math.cos(((b.y0 + b.y1) / 2) * Math.PI / 180) || 1;
    var s = WORLD_W / (((b.x1 - b.x0) * k) || 1);
    return {
      w: WORLD_W, h: (b.y1 - b.y0) * s,
      p: function (lon, lat) { return [(lon - b.x0) * k * s, (b.y1 - lat) * s]; },
    };
  }
  function ringArea(pts) {
    var a = 0;
    for (var i = 0, j = pts.length - 1; i < pts.length; j = i++) a += (pts[j][0] + pts[i][0]) * (pts[j][1] - pts[i][1]);
    return a / 2;
  }
  function ringCentroid(pts) {
    var a = 0, cx = 0, cy = 0;
    for (var i = 0, j = pts.length - 1; i < pts.length; j = i++) {
      var f = pts[j][0] * pts[i][1] - pts[i][0] * pts[j][1];
      a += f; cx += (pts[j][0] + pts[i][0]) * f; cy += (pts[j][1] + pts[i][1]) * f;
    }
    if (!a) return pts[0] || [0, 0];
    return [cx / (3 * a), cy / (3 * a)];
  }
  // Project a region once: its path, its box, its area, and the point its circle sits on
  // (the centroid of its largest ring — an island never carries the county's number).
  function shape(region, world) {
    var d = "", box = { x0: Infinity, y0: Infinity, x1: -Infinity, y1: -Infinity }, best = null, bestA = -1, total = 0;
    var projected = [];
    region.rings.forEach(function (ring) {
      if (!ring || ring.length < 3) return;
      var pts = ring.map(function (c) { return world.p(+c[0], +c[1]); });
      projected.push(pts);
      pts.forEach(function (q) {
        if (q[0] < box.x0) box.x0 = q[0]; if (q[0] > box.x1) box.x1 = q[0];
        if (q[1] < box.y0) box.y0 = q[1]; if (q[1] > box.y1) box.y1 = q[1];
      });
      d += "M" + pts.map(function (q) { return q[0].toFixed(1) + " " + q[1].toFixed(1); }).join("L") + "Z";
      var a = Math.abs(ringArea(pts));
      total += a;
      if (a > bestA) { bestA = a; best = pts; }
    });
    return { d: d, box: box, area: total, anchor: best ? ringCentroid(best) : [0, 0], rings: projected };
  }
  // Even-odd point in polygon over projected rings. Used to SAY where a dot lies relative
  // to the outline its address names — never to decide what it counts toward.
  function inside(q, rings) {
    var hit = false;
    (rings || []).forEach(function (pts) {
      for (var i = 0, j = pts.length - 1; i < pts.length; j = i++) {
        if (((pts[i][1] > q[1]) !== (pts[j][1] > q[1])) &&
            (q[0] < (pts[j][0] - pts[i][0]) * (q[1] - pts[i][1]) / ((pts[j][1] - pts[i][1]) || 1e-9) + pts[i][0])) hit = !hit;
      }
    });
    return hit;
  }
  function groupRegions(list) {
    var by = {}, out = [];
    (list || []).forEach(function (r) {
      if (!r || !r.node) return;
      var have = by[r.node];
      if (!have) {
        have = by[r.node] = { node: r.node, label: r.label || "", jurisdiction: r.jurisdiction || "", rings: [] };
        out.push(have);
      }
      (r.rings || []).forEach(function (ring) { if (ring && ring.length >= 3) have.rings.push(ring); });
    });
    return out;
  }

  // ── The atlas ──────────────────────────────────────────────────────────────
  function mount(host, decl) {
    decl = decl || {};
    injectStyle();
    var noun = decl.noun || ["node", "nodes"];
    var rootLabel = decl.rootLabel || "Ohio";
    var allNodes = (decl.nodes || []).filter(function (n) { return n && n.msn; });
    var filter = null;
    var nodes = allNodes.slice();

    var counties = [], countyBy = {}, world = null;
    var munisOf = {};            // county node -> [regions] once loaded
    var muniBy = {};             // muni node -> region
    var pending = {};
    var level = "state", county = "", muni = "", selectedMsn = "";
    var vb = null, anim = 0, destroyed = false;

    host.textContent = "";
    var atlas = el("div", "atlas");
    atlas.setAttribute("data-level", "state");
    atlas.setAttribute("data-touch", decl.touch === "map" ? "map" : "page");
    var choropleth = decl.choropleth === true;
    var fitHeld = decl.fit === "held";
    var crumbsOnly = decl.head === "crumbs";
    if (choropleth) atlas.setAttribute("data-choropleth", "");
    var map = svg("svg", { "class": "atlas__map", role: "group", tabindex: "-1",
      "aria-label": "Map of " + rootLabel + " by county", preserveAspectRatio: "xMidYMid meet" });
    var gGround = svg("g", { "class": "atlas__layer atlas__layer--ground" });
    var gMuni = svg("g", { "class": "atlas__layer atlas__layer--muni" });
    var gMarks = svg("g", { "class": "atlas__layer atlas__layer--marks" });
    map.appendChild(gGround); map.appendChild(gMuni); map.appendChild(gMarks);
    var head = el("div", "atlas__head");
    var crumbs = el("nav", "atlas__crumbs");
    crumbs.setAttribute("aria-label", "Map level");
    var sum = el("p", "atlas__sum");
    sum.setAttribute("aria-live", "polite");
    head.appendChild(crumbs); head.appendChild(sum);
    var status = el("p", "atlas__status", "Drawing the counties…");
    atlas.appendChild(map); atlas.appendChild(head); atlas.appendChild(status);
    host.appendChild(atlas);
    var index = el("section", "atlas__index");
    index.setAttribute("aria-label", "Places on the map");
    (decl.indexHost || atlas).appendChild(index);

    function inset() {
      var i = (typeof decl.inset === "function" && decl.inset()) || {};
      var h = head.getBoundingClientRect ? head.getBoundingClientRect().height : 0;
      return { top: Math.max(i.top || 0, h + 16), right: i.right || 0, bottom: i.bottom || 0, left: i.left || 0 };
    }
    function placeHead() {
      var i = (typeof decl.inset === "function" && decl.inset()) || {};
      head.style.top = ((i.headTop != null ? i.headTop : 12)) + "px";
      head.style.left = ((i.headLeft != null ? i.headLeft : 14)) + "px";
    }

    // ── Camera ──
    // The viewBox that shows `box` inside the part of the svg the surface has not covered,
    // at the svg's own aspect, so nothing is stretched and nothing hides under chrome.
    function viewFor(box) {
      var r = map.getBoundingClientRect();
      var W = r.width || 800, H = r.height || 600, ins = inset();
      var aw = Math.max(80, W - ins.left - ins.right), ah = Math.max(80, H - ins.top - ins.bottom);
      var bw = Math.max(1, box.x1 - box.x0), bh = Math.max(1, box.y1 - box.y0);
      var pad = 0.06;
      var s = Math.min(aw / (bw * (1 + 2 * pad)), ah / (bh * (1 + 2 * pad)));   // px per world unit
      var cx = (box.x0 + box.x1) / 2, cy = (box.y0 + box.y1) / 2;
      // centre of the uncovered area, in px, mapped back to world units
      var px = ins.left + aw / 2, py = ins.top + ah / 2;
      return { x: cx - px / s, y: cy - py / s, w: W / s, h: H / s };
    }
    function setVB(v) { vb = v; map.setAttribute("viewBox", v.x.toFixed(2) + " " + v.y.toFixed(2) + " " + v.w.toFixed(2) + " " + v.h.toFixed(2)); }
    function pxPerUnit() {
      var r = map.getBoundingClientRect();
      return vb && r.width ? r.width / vb.w : 1;
    }
    function moveTo(box, done) {
      var target = viewFor(box);
      if (anim) { cancelAnimationFrame(anim); anim = 0; }
      if (!vb || reducedMotion()) { setVB(target); done && done(); return; }
      var from = vb, t0 = now(), dur = 420;
      atlas.classList.add("is-moving");
      (function step() {
        anim = requestAnimationFrame(function () {
          var t = Math.min(1, (now() - t0) / dur), e = 1 - Math.pow(1 - t, 3);
          setVB({ x: from.x + (target.x - from.x) * e, y: from.y + (target.y - from.y) * e,
                  w: from.w + (target.w - from.w) * e, h: from.h + (target.h - from.h) * e });
          if (t < 1) step();
          else { anim = 0; atlas.classList.remove("is-moving"); done && done(); }
        });
      })();
    }
    // A municipality's view takes in its outline AND its nodes' dots. Where a node's
    // coordinate lies outside the outline its address is filed under, the dot is drawn
    // where the coordinate says and still counts where the address says — so the camera
    // has to show both, or the count says 12 and the screen shows 7.
    function currentBox() {
      if (level === "municipality" && muniBy[muni]) {
        var b = muniBy[muni].shape.box, out = { x0: b.x0, y0: b.y0, x1: b.x1, y1: b.y1 };
        inMuni(muni).filter(hasPoint).forEach(function (n) {
          var q = world.p(+n.lon, +n.lat);
          if (q[0] < out.x0) out.x0 = q[0]; if (q[0] > out.x1) out.x1 = q[0];
          if (q[1] < out.y0) out.y0 = q[1]; if (q[1] > out.y1) out.y1 = q[1];
        });
        return out;
      }
      if (level !== "state" && countyBy[county]) return countyBy[county].shape.box;
      return (fitHeld && heldBox()) || { x0: 0, y0: 0, x1: world.w, y1: world.h };
    }
    // The counties that hold nodes, and room around them for a neighbour's edge on every
    // side: a held county alone, filling the frame, would read as the whole map.
    function heldBox() {
      var by = tally(nodes, countySet(), COUNTY_SEGMENTS).by, out = null, span = 0;
      Object.keys(by).forEach(function (k) {
        var b = countyBy[k] && by[k].length ? countyBy[k].shape.box : null;
        if (!b) return;
        out = out ? { x0: Math.min(out.x0, b.x0), y0: Math.min(out.y0, b.y0),
                      x1: Math.max(out.x1, b.x1), y1: Math.max(out.y1, b.y1) }
                  : { x0: b.x0, y0: b.y0, x1: b.x1, y1: b.y1 };
      });
      if (!out) return null;
      counties.forEach(function (c) { span += (c.shape.box.x1 - c.shape.box.x0) + (c.shape.box.y1 - c.shape.box.y0); });
      var pad = 0.3 * span / (2 * counties.length);
      return { x0: Math.max(0, out.x0 - pad), y0: Math.max(0, out.y0 - pad),
               x1: Math.min(world.w, out.x1 + pad), y1: Math.min(world.h, out.y1 + pad) };
    }

    // ── Counting ──
    function countySet() { var s = {}; counties.forEach(function (c) { s[c.node] = 1; }); return s; }
    function muniSet(c) { var s = {}; (munisOf[c] || []).forEach(function (m) { s[m.node] = 1; }); return s; }
    function inCounty(c) { return nodes.filter(function (n) { return isUnder(n.msn, c); }); }
    function inMuni(m) { return nodes.filter(function (n) { return isUnder(n.msn, m); }); }

    // ── Drawing ──
    // THE SHADE of each region that holds nodes: one of four steps, by the square root of
    // its share of the fullest one, so the emptiest of them still reads as held and a key of
    // four swatches shows every shade on the map (it was a continuous ramp, which no key
    // could show).
    function shades(groups) {
      var most = 0, w = {};
      Object.keys(groups).forEach(function (k) { most = Math.max(most, groups[k].length); });
      Object.keys(groups).forEach(function (k) {
        var n = groups[k].length;
        if (!n || !most) return;
        var step = Math.max(1, Math.ceil(STEP_WEIGHTS.length * Math.sqrt(n / most) - 1e-9));
        w[k] = { n: n, step: step, w: STEP_WEIGHTS[step - 1] };
      });
      return w;
    }
    // A shaded region is a button: its name, its count, and what pressing it does.
    function shadeRegion(p, shade, name) {
      p.setAttribute("class", p.getAttribute("class") + " has-n");
      p.setAttribute("style", "--atlas-w:" + shade.w.toFixed(3));
      p.setAttribute("data-atlas-step", String(shade.step));
      p.setAttribute("role", "button");
      p.setAttribute("tabindex", "0");
      p.setAttribute("aria-label", name + ": " + plural(shade.n, noun) + ". Open " + name + ".");
    }
    function paintGround() {
      gGround.textContent = "";
      var shade = choropleth && level === "state" ? shades(tally(nodes, countySet(), COUNTY_SEGMENTS).by) : {};
      counties.forEach(function (c) {
        var cls = "atlas__region";
        if (level !== "state") cls += c.node === county ? " is-sel" : " is-other";
        var p = svg("path", { "class": cls, d: c.shape.d, "data-atlas-node": c.node, "data-atlas-level": "county" });
        var name = readable(c.label, c.node);
        var t = svg("title");
        t.textContent = shade[c.node] ? name + ": " + plural(shade[c.node].n, noun) : name;
        p.appendChild(t);
        if (shade[c.node]) shadeRegion(p, shade[c.node], name);
        gGround.appendChild(p);
      });
    }
    function paintMunis() {
      gMuni.textContent = "";
      if (level === "state") return;
      // Largest first, so a village draws over the township it was carved from and a
      // pointer on the village finds the village.
      var shade = choropleth && level === "county"
        ? shades(tally(inCounty(county), muniSet(county), MUNICIPALITY_SEGMENTS).by) : {};
      (munisOf[county] || []).slice().sort(function (a, b) { return b.shape.area - a.shape.area; })
        .forEach(function (m) {
          var cls = "atlas__muni" + (level === "municipality" ? (m.node === muni ? " is-sel" : " is-other") : "");
          var p = svg("path", { "class": cls, d: m.shape.d, "data-atlas-node": m.node, "data-atlas-level": "municipality" });
          var name = readable(m.label, m.node);
          var t = svg("title");
          t.textContent = name + (m.jurisdiction ? " (" + m.jurisdiction + ")" : "") +
            (shade[m.node] ? ": " + plural(shade[m.node].n, noun) : "");
          p.appendChild(t);
          if (shade[m.node]) shadeRegion(p, shade[m.node], name);
          gMuni.appendChild(p);
        });
    }
    // Circles hold their size on screen whatever the camera does, and push apart where
    // two would overlap, keeping a hair-line back to the place they belong to.
    // A repaint replaces every mark, and a focused element that is removed hands focus
    // to <body> — where Escape no longer reaches the atlas. So the focused mark is named
    // before the repaint and focused again after it; a keyboard move asks for the first
    // mark of the new level once the camera has arrived.
    var focusFirstAfterMove = false;
    function markKey(n) {
      return n && n.getAttribute ? (n.getAttribute("data-atlas-msn") || n.getAttribute("data-atlas-node") || "") : "";
    }
    function paintMarks() {
      var active = typeof document !== "undefined" ? document.activeElement : null;
      var hadFocus = active && gMarks.contains(active) ? markKey(active) : "";
      paintMarksNow();
      var want = null;
      if (hadFocus) {
        want = gMarks.querySelector('[data-atlas-node="' + hadFocus + '"],[data-atlas-msn="' + hadFocus + '"]');
      }
      if (!want && (hadFocus || focusFirstAfterMove) && !anim) want = gMarks.querySelector("[tabindex]");
      if (want && want.focus) {
        want.focus({ preventScroll: true });
        if (!anim) focusFirstAfterMove = false;
      } else if (hadFocus && map.focus) {
        // Nothing to land on yet (the places are still loading): hold focus on the map
        // and land on the first mark when there is one.
        map.focus({ preventScroll: true });
        focusFirstAfterMove = true;
      }
    }
    function paintMarksNow() {
      gMarks.textContent = "";
      var k = pxPerUnit(), r = map.getBoundingClientRect();
      var scale = Math.max(0.7, Math.min(1, (r.width || 900) / 900));
      if (level === "municipality") return paintDots(k);
      // Shaded, a region is its own mark.
      if (choropleth) return;
      var places, groups, kind;
      if (level === "state") {
        places = counties; kind = "county";
        groups = tally(nodes, countySet(), COUNTY_SEGMENTS).by;
      } else {
        places = munisOf[county] || []; kind = "municipality";
        groups = tally(inCounty(county), muniSet(county), MUNICIPALITY_SEGMENTS).by;
      }
      var marks = [];
      places.forEach(function (p) {
        var n = (groups[p.node] || []).length;
        if (!n) return;
        var rad = Math.min(22, 10 + 2.1 * Math.sqrt(n)) * scale + (n > 99 ? 3 : 0);
        marks.push({ p: p, n: n, x: p.shape.anchor[0] * k, y: p.shape.anchor[1] * k,
                     ax: p.shape.anchor[0] * k, ay: p.shape.anchor[1] * k, r: rad });
      });
      relax(marks);
      marks.sort(function (a, b) { return a.y - b.y || a.x - b.x; });   // reading order for Tab
      marks.forEach(function (m) {
        var name = readable(m.p.label, m.p.node);
        var moved = Math.hypot(m.x - m.ax, m.y - m.ay) > m.r * 0.6;
        if (moved) {
          gMarks.appendChild(svg("line", { "class": "atlas__leader",
            x1: (m.ax / k).toFixed(2), y1: (m.ay / k).toFixed(2), x2: (m.x / k).toFixed(2), y2: (m.y / k).toFixed(2) }));
        }
        var g = svg("g", { "class": "atlas__count", role: "button", tabindex: "0",
          "data-atlas-node": m.p.node, "data-atlas-level": kind,
          "aria-label": name + ": " + plural(m.n, noun) + ". Open " + name + ".",
          transform: "translate(" + (m.x / k).toFixed(2) + " " + (m.y / k).toFixed(2) + ") scale(" + (1 / k).toFixed(5) + ")" });
        g.appendChild(svg("circle", { "class": "atlas__countRing", r: (m.r + 4).toFixed(1) }));
        g.appendChild(svg("circle", { "class": "atlas__countDisc", r: m.r.toFixed(1) }));
        var t = svg("text", { "class": "atlas__countNum", "font-size": (m.n > 99 ? 11 : 12.5) * Math.max(0.9, scale) });
        t.textContent = String(m.n);
        g.appendChild(t);
        var title = svg("title"); title.textContent = name + ": " + plural(m.n, noun); g.appendChild(title);
        gMarks.appendChild(g);
      });
    }
    function relax(marks) {
      for (var it = 0; it < 24; it++) {
        var moved = false;
        for (var i = 0; i < marks.length; i++) {
          for (var j = i + 1; j < marks.length; j++) {
            var a = marks[i], b = marks[j];
            var dx = b.x - a.x, dy = b.y - a.y, d = Math.hypot(dx, dy) || 0.01, need = a.r + b.r + 2;
            if (d >= need) continue;
            var push = (need - d) / 2, ux = dx / d, uy = dy / d;
            a.x -= ux * push; a.y -= uy * push; b.x += ux * push; b.y += uy * push;
            moved = true;
          }
        }
        if (!moved) break;
      }
    }
    function paintDots(k) {
      var here = inMuni(muni).filter(hasPoint);
      here.forEach(function (n) {
        var q = world.p(+n.lon, +n.lat);
        var g = svg("g", { "class": "atlas__dot" + (n.msn === selectedMsn ? " is-sel" : ""), role: "button", tabindex: "0",
          "data-atlas-msn": n.msn, "aria-label": (n.name || n.msn) + ". Open its card.",
          transform: "translate(" + q[0].toFixed(2) + " " + q[1].toFixed(2) + ") scale(" + (1 / k).toFixed(5) + ")" });
        g.appendChild(svg("circle", { "class": "atlas__countRing", r: 10 }));
        g.appendChild(svg("circle", { "class": "atlas__dotDisc", r: n.msn === selectedMsn ? 7.5 : 6, fill: n.color || "#9d78b4" }));
        var t = svg("title"); t.textContent = n.name || n.msn; g.appendChild(t);
        gMarks.appendChild(g);
      });
    }

    // ── Crumbs, sentence, index ──
    function crumbButton(text, aria, onClick) {
      var b = el("button", "atlas__crumb", text);
      b.type = "button";
      if (aria) b.setAttribute("aria-label", aria);
      b.addEventListener("click", onClick);
      return b;
    }
    function paintHead() {
      crumbs.textContent = "";
      var ol = el("ol");
      function li(child, current) {
        var item = el("li");
        if (current) item.setAttribute("aria-current", "location");
        item.appendChild(child);
        ol.appendChild(item);
      }
      var cName = county ? readable(countyBy[county] && countyBy[county].label, county) : "";
      var mName = muni ? readable(muniBy[muni] && muniBy[muni].label, muni) : "";
      if (level === "state") li(el("span", "atlas__here", rootLabel), true);
      else li(crumbButton(rootLabel, "Back to " + rootLabel, function () { go("state"); }), false);
      if (level === "county") li(el("span", "atlas__here", cName), true);
      if (level === "municipality") {
        li(crumbButton(cName, "Back to " + cName, function () { go("county", county); }), false);
        li(el("span", "atlas__here", mName), true);
      }
      crumbs.appendChild(ol);
      sum.textContent = sentence();
      if (crumbsOnly) {
        sum.hidden = true;
        head.hidden = level === "state";
      }
    }
    function sentence() {
      if (level === "state") {
        var t = tally(nodes, countySet(), COUNTY_SEGMENTS);
        var places = Object.keys(t.by).length;
        var s = plural(nodes.length - t.rest.length, noun) + " in " + places + " of " + counties.length + " counties.";
        if (t.rest.length) s += " " + plural(t.rest.length, noun) + " not filed under a county on this map.";
        else s += " Choose a county.";
        return s;
      }
      if (level === "county") {
        if (!munisOf[county]) return "Drawing the places in " + readable(countyBy[county].label, county) + "…";
        var inC = inCounty(county), tm = tally(inC, muniSet(county), MUNICIPALITY_SEGMENTS);
        var s2 = plural(inC.length, noun);
        if (inC.length) s2 += " here, " + (inC.length - tm.rest.length) + " in " + Object.keys(tm.by).length + " places.";
        else s2 += " here yet.";
        var atCounty = tm.rest.filter(function (n) { return n.msn === county; }).length;
        var elsewhere = tm.rest.length - atCounty;
        if (atCounty) s2 += " " + atCounty + " filed at the county itself.";
        if (elsewhere) s2 += " " + elsewhere + " under a place with no outline.";
        return s2;
      }
      var inM = inMuni(muni), pts = inM.filter(hasPoint), placed = pts.length;
      var s3 = plural(inM.length, noun) + " here.";
      var outside = pts.filter(function (n) { return !inside(world.p(+n.lon, +n.lat), muniBy[muni].shape.rings); }).length;
      if (outside) s3 += " " + outside + " of the dots sit outside its outline; their address files them here.";
      if (inM.length - placed) s3 += " " + (inM.length - placed) + " without a coordinate, listed but not drawn.";
      return s3;
    }
    function item(label, count, onClick, opts) {
      opts = opts || {};
      var li = el("li");
      var b = el("button", "atlas__item" + (opts.quiet ? " atlas__item--quiet" : ""));
      b.type = "button";
      if (opts.color) {
        var dot = el("span", "atlas__itemDot"); dot.style.background = opts.color; b.appendChild(dot);
      }
      b.appendChild(el("span", "atlas__itemName", label));
      if (count != null) b.appendChild(el("span", "atlas__itemNum", String(count)));
      if (opts.note) b.appendChild(el("span", "atlas__itemNote", opts.note));
      if (opts.aria) b.setAttribute("aria-label", opts.aria);
      b.addEventListener("click", onClick);
      li.appendChild(b);
      return li;
    }
    function regionList(places, groups, onPick) {
      var withN = [], without = [];
      places.forEach(function (p) { ((groups[p.node] || []).length ? withN : without).push(p); });
      withN.sort(function (a, b) {
        return (groups[b.node].length - groups[a.node].length) || readable(a.label, a.node).localeCompare(readable(b.label, b.node));
      });
      without.sort(function (a, b) { return readable(a.label, a.node).localeCompare(readable(b.label, b.node)); });
      var frag = document.createDocumentFragment();
      var ul = el("ul", "atlas__list");
      withN.forEach(function (p) {
        var name = readable(p.label, p.node), n = groups[p.node].length;
        ul.appendChild(item(name, n, function () { onPick(p.node); }, { aria: name + ", " + plural(n, noun) }));
      });
      frag.appendChild(ul);
      if (without.length) {
        var more = el("details", "atlas__more");
        more.appendChild(el("summary", null, (withN.length ? "The other " : "All ") + without.length + ", with none yet"));
        var ul2 = el("ul", "atlas__list");
        without.forEach(function (p) {
          ul2.appendChild(item(readable(p.label, p.node), null, function () { onPick(p.node); }, { quiet: true }));
        });
        more.appendChild(ul2);
        frag.appendChild(more);
      }
      return frag;
    }
    function nodeList(list) {
      var ul = el("ul", "atlas__list");
      list.slice().sort(function (a, b) { return String(a.name || a.msn).localeCompare(String(b.name || b.msn)); })
        .forEach(function (n) {
          ul.appendChild(item(n.name || n.msn, null, function () { pickNode(n); },
            { color: n.color || null, note: hasPoint(n) ? "" : "no coordinate" }));
        });
      return ul;
    }
    function paintIndex() {
      index.textContent = "";
      if (!counties.length) return;
      if (level === "state") {
        index.appendChild(el("h2", "atlas__indexH", "Counties"));
        var t = tally(nodes, countySet(), COUNTY_SEGMENTS);
        index.appendChild(regionList(counties, t.by, function (c) { go("county", c); }));
        if (t.rest.length) {
          index.appendChild(el("p", "atlas__note", plural(t.rest.length, noun) +
            " filed under no county drawn here, so on no circle:"));
          index.appendChild(nodeList(t.rest));
        }
        return;
      }
      var cName = readable(countyBy[county].label, county);
      if (level === "county") {
        index.appendChild(el("h2", "atlas__indexH", "Places in " + cName));
        if (!munisOf[county]) { index.appendChild(el("p", "atlas__note", "Drawing the places…")); return; }
        var inC = inCounty(county), tm = tally(inC, muniSet(county), MUNICIPALITY_SEGMENTS);
        index.appendChild(regionList(munisOf[county], tm.by, function (m) { go("municipality", county, m); }));
        if (tm.rest.length) {
          index.appendChild(el("p", "atlas__note", plural(tm.rest.length, noun) +
            " in " + cName + " but in no drawn place (filed at the county, or under a place with no outline):"));
          index.appendChild(nodeList(tm.rest));
        }
        return;
      }
      var mName = readable(muniBy[muni].label, muni);
      index.appendChild(el("h2", "atlas__indexH", "In " + mName));
      var inM = inMuni(muni);
      if (!inM.length) index.appendChild(el("p", "atlas__note", "No " + noun[1] + " here yet."));
      else index.appendChild(nodeList(inM));
    }

    function paintAll() {
      if (!world) return;
      atlas.setAttribute("data-level", level);
      map.setAttribute("aria-label", level === "state" ? "Map of " + rootLabel + " by county"
        : level === "county" ? "Map of " + readable(countyBy[county].label, county) + " by place"
        : "Map of " + readable(muniBy[muni].label, muni));
      // Shaded, the regions hold the keyboard, and a repaint replaces them: the one focused
      // is named first and focused again after.
      var had = choropleth && document.activeElement && map.contains(document.activeElement)
        ? markKey(document.activeElement) || "map" : "";
      paintGround(); paintMunis(); paintHead(); paintIndex(); paintMarks();
      if (choropleth && (had || focusFirstAfterMove)) {
        var again = (had && had !== "map" ? map.querySelector('.has-n[data-atlas-node="' + had + '"]') : null) ||
          (focusFirstAfterMove ? map.querySelector(".has-n[tabindex]") : null);
        if (again && again.focus) {
          again.focus({ preventScroll: true });
          focusFirstAfterMove = false;
        } else if (had && map.focus) {
          // The places are still coming: hold focus on the map and land on the first of them.
          map.focus({ preventScroll: true });
          focusFirstAfterMove = true;
        }
      }
    }

    // ── Moving between levels ──
    function fireScope() {
      if (typeof decl.onScope !== "function") return;
      var at = level === "municipality" ? muniBy[muni] : level === "county" ? countyBy[county] : null;
      var scope = { level: level, county: county, municipality: muni, node: at ? at.node : "",
                    label: at ? readable(at.label, at.node) : rootLabel,
                    count: (level === "municipality" ? inMuni(muni) : level === "county" ? inCounty(county) : nodes).length };
      if (level === "state") {
        // The county holding the most; among equals the first by name, so it does not
        // change between two loads of one map.
        var held = shades(tally(nodes, countySet(), COUNTY_SEGMENTS).by), top = null;
        Object.keys(held).forEach(function (k) {
          var name = readable(countyBy[k].label, k);
          if (!top || held[k].n > top.n || (held[k].n === top.n && name < top.label)) {
            top = { node: k, label: name, n: held[k].n, step: held[k].step };
          }
        });
        scope.top = top;
        scope.held = Object.keys(held).length;
      }
      decl.onScope(scope);
    }
    function loadMunis(c) {
      if (munisOf[c]) return Promise.resolve(munisOf[c]);
      if (pending[c]) return pending[c];
      var p = Promise.resolve(typeof decl.loadMunicipalities === "function" ? decl.loadMunicipalities(c) : [])
        .then(function (list) {
          var regions = groupRegions(list).filter(function (m) { return isUnder(m.node, c) && m.node !== c; });
          regions.forEach(function (m) { m.shape = shape(m, world); muniBy[m.node] = m; });
          munisOf[c] = regions;
          delete pending[c];
          return regions;
        }, function () {
          munisOf[c] = [];
          delete pending[c];
          return [];
        });
      pending[c] = p;
      return p;
    }
    function go(toLevel, c, m) {
      if (!world) return;
      if (toLevel !== "state" && !countyBy[c]) return;
      level = toLevel; county = toLevel === "state" ? "" : c; muni = toLevel === "municipality" ? m : "";
      paintAll();
      moveTo(currentBox(), function () { paintMarks(); });
      fireScope();
      if (toLevel !== "state" && !munisOf[c]) {
        loadMunis(c).then(function () {
          if (destroyed || county !== c) return;
          if (toLevel === "municipality" && !muniBy[m]) { level = "county"; muni = ""; }
          paintAll();
          if (level === "municipality") moveTo(currentBox(), function () { paintMarks(); });
          fireScope();
        });
      }
    }
    function up() {
      if (level === "municipality") go("county", county);
      else if (level === "county") go("state");
    }
    function pickNode(n) {
      selectedMsn = n.msn;
      if (level === "municipality") paintMarks();
      if (typeof decl.onNode === "function") decl.onNode(n);
    }
    // The deepest place an msn names that this map can draw: its municipality when that
    // has an outline, else its county, else nowhere.
    function focusNode(msn) {
      var n = null;
      for (var i = 0; i < allNodes.length; i++) if (allNodes[i].msn === msn) { n = allNodes[i]; break; }
      selectedMsn = msn || "";
      var c = ancestor(msn, COUNTY_SEGMENTS), m = ancestor(msn, MUNICIPALITY_SEGMENTS);
      if (!world || !countyBy[c]) { go("state"); return n; }
      loadMunis(c).then(function () {
        if (destroyed) return;
        if (m && muniBy[m]) go("municipality", c, m);
        else go("county", c);
      });
      return n;
    }
    function select(node) {
      var token = String(node || "");
      if (!token) { go("state"); return; }
      var c = ancestor(token, COUNTY_SEGMENTS);
      if (!countyBy[c]) return;
      if (token === c) { go("county", c); return; }
      var m = ancestor(token, MUNICIPALITY_SEGMENTS) || token;
      loadMunis(c).then(function () { if (!destroyed) go(muniBy[m] ? "municipality" : "county", c, m); });
    }

    // ── Input ──
    function regionAt(target) {
      var t = target && target.closest ? target.closest("[data-atlas-node],[data-atlas-msn]") : null;
      return t;
    }
    function activate(t) {
      if (!t) return;
      var msn = t.getAttribute("data-atlas-msn");
      if (msn) {
        for (var i = 0; i < nodes.length; i++) if (nodes[i].msn === msn) { pickNode(nodes[i]); return; }
        return;
      }
      var node = t.getAttribute("data-atlas-node"), lvl = t.getAttribute("data-atlas-level");
      if (lvl === "county") {
        if (level === "state" || node !== county) go("county", node);
      } else if (lvl === "municipality") {
        if (!(level === "municipality" && node === muni)) go("municipality", county, node);
      }
    }
    var suppressClick = 0;
    map.addEventListener("click", function (e) {
      if (now() < suppressClick) return;
      activate(regionAt(e.target));
    });
    map.addEventListener("keydown", function (e) {
      if (e.key !== "Enter" && e.key !== " ") return;
      var t = regionAt(e.target);
      if (!t) return;
      e.preventDefault();
      // Keep keyboard focus on the map after the level changes under it.
      if (!t.getAttribute("data-atlas-msn")) focusFirstAfterMove = true;
      activate(t);
    });
    atlas.addEventListener("keydown", function (e) {
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      if (e.key === "Escape" || e.key === "-" || e.key === "_") {
        if (level === "state") return;
        e.preventDefault(); up();
      } else if (e.key === "+" || e.key === "=") {
        var t = regionAt(document.activeElement);
        if (t) { e.preventDefault(); activate(t); }
      }
    });
    // SEMANTIC ZOOM. Zooming in over a place opens it; zooming out goes up a level. A
    // wheel sends many small deltas, so they are summed and acted on once per gesture.
    var wheelAcc = 0, wheelUntil = 0;
    map.addEventListener("wheel", function (e) {
      e.preventDefault();
      if (now() < wheelUntil) return;
      wheelAcc += e.deltaY * (e.deltaMode === 1 ? 30 : 1);
      if (Math.abs(wheelAcc) < 60) return;
      var zoomIn = wheelAcc < 0;
      wheelAcc = 0; wheelUntil = now() + 520;
      if (!zoomIn) { up(); return; }
      var hit = document.elementFromPoint ? document.elementFromPoint(e.clientX, e.clientY) : e.target;
      var t = regionAt(hit);
      if (t && !t.getAttribute("data-atlas-msn")) activate(t);
    }, { passive: false });
    // A pinch: two fingers apart opens the place between them, together goes up.
    var pts = {}, pinch0 = 0, pinchMid = null;
    function pdist() {
      var ids = Object.keys(pts); if (ids.length < 2) return 0;
      var a = pts[ids[0]], b = pts[ids[1]];
      pinchMid = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
      return Math.hypot(a[0] - b[0], a[1] - b[1]);
    }
    map.addEventListener("pointerdown", function (e) {
      if (e.pointerType !== "touch") return;
      pts[e.pointerId] = [e.clientX, e.clientY];
      if (Object.keys(pts).length === 2) pinch0 = pdist();
    });
    map.addEventListener("pointermove", function (e) {
      if (!(e.pointerId in pts)) return;
      pts[e.pointerId] = [e.clientX, e.clientY];
      if (!pinch0) return;
      var d = pdist();
      if (d / pinch0 > 1.35) {
        pinch0 = 0; suppressClick = now() + 500;
        var t = regionAt(document.elementFromPoint(pinchMid[0], pinchMid[1]));
        if (t && !t.getAttribute("data-atlas-msn")) activate(t);
      } else if (d / pinch0 < 0.7) {
        pinch0 = 0; suppressClick = now() + 500; up();
      }
    });
    function lift(e) { delete pts[e.pointerId]; if (Object.keys(pts).length < 2) pinch0 = 0; }
    map.addEventListener("pointerup", lift);
    map.addEventListener("pointercancel", lift);

    // ── Size ──
    var ro = null, refitTimer = 0;
    function refit() {
      if (!world) return;
      if (anim) { cancelAnimationFrame(anim); anim = 0; atlas.classList.remove("is-moving"); }
      placeHead();
      setVB(viewFor(currentBox()));
      paintMarks();
    }
    if (root.ResizeObserver) {
      ro = new ResizeObserver(function () {
        clearTimeout(refitTimer);
        refitTimer = setTimeout(refit, 60);
      });
      ro.observe(atlas);
    }

    // ── Start ──
    placeHead();
    Promise.resolve(typeof decl.loadCounties === "function" ? decl.loadCounties() : [])
      .then(function (list) {
        if (destroyed) return;
        counties = groupRegions(list);
        world = makeWorld(counties);
        counties.forEach(function (c) { c.shape = shape(c, world); countyBy[c.node] = c; });
        status.remove();
        paintAll();
        placeHead();
        setVB(viewFor(currentBox()));
        paintMarks();
        fireScope();
        if (typeof decl.onReady === "function") decl.onReady(api);
      }, function (err) {
        status.textContent = "The county outlines did not load" + (err && err.message ? " (" + err.message + ")" : "") +
          ". The list below still counts every " + noun[0] + ".";
      });

    var api = {
      select: select,
      focusNode: focusNode,
      up: up,
      refit: refit,
      scope: function () { return { level: level, county: county, municipality: muni }; },
      setFilter: function (fn) {
        filter = typeof fn === "function" ? fn : null;
        nodes = filter ? allNodes.filter(filter) : allNodes.slice();
        if (world) { paintHead(); paintIndex(); paintMarks(); }
      },
      setSelected: function (msn) { selectedMsn = msn || ""; if (level === "municipality") paintMarks(); },
      destroy: function () {
        destroyed = true;
        if (ro) ro.disconnect();
        if (anim) cancelAnimationFrame(anim);
        if (index.parentNode) index.parentNode.removeChild(index);
        if (atlas.parentNode) atlas.parentNode.removeChild(atlas);
      },
    };
    return api;
  }

  var MyCiteAtlas = {
    mount: mount,
    tally: tally,
    ancestor: ancestor,
    isUnder: isUnder,
    COUNTY_SEGMENTS: COUNTY_SEGMENTS,
    MUNICIPALITY_SEGMENTS: MUNICIPALITY_SEGMENTS,
    STEP_WEIGHTS: STEP_WEIGHTS,
  };
  root.MyCiteAtlas = MyCiteAtlas;
  if (typeof module !== "undefined" && module.exports) module.exports = MyCiteAtlas;
  if (typeof root.__MYCITE_V2_REGISTER_SHELL_MODULE === "function") {
    root.__MYCITE_V2_REGISTER_SHELL_MODULE("network_atlas");
  }
})(typeof window !== "undefined" ? window : globalThis);
