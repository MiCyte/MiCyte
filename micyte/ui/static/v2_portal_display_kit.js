/**
 * The display kit: what every container renderer shares, in one place (2026-11-17).
 *
 * An app tab is a panel_payload, and its `container` picks a shared renderer (record_table,
 * composite, chart, tabbed …). So a tab is laid out well when its PARTS are, and nobody has
 * to review it on its own. This file holds the parts that make that true:
 *
 *   columnKinds(columns, rows, declared)   what each column of a table holds
 *   cellHtml(kind, value)                  a cell's markup for that kind
 *   kindClass(kind)                        the class a th/td of that kind wears
 *   tableNeed(columns, kinds, rows)        the width bucket a table needs before it stacks;
 *                                          the ROWS are required: a column is widened to
 *                                          its longest unbreakable run, read from them
 *   foldHost(node, paneCount)              lets a row of panes fold into a column
 *   spriteIcon(sprite, iconId, opts)       one glyph from the icon sprite (see below)
 *
 * and the small helpers every renderer uses (esc, asText, asList, asObject, errorOr). They
 * are here, not in the renderer file, because that file is several IIFEs that cannot see
 * each other's names: `errorOr` was declared in the third and called from the first, so
 * the Almanac drew "Pane render failed: errorOr is not defined". Each IIFE keeps a one-line
 * delegate under its own name, so there is one escaper: before 2026-11-23 two IIFEs
 * escaped `'` and two did not, so a single-quoted attribute was safe or not by which IIFE
 * wrote it.
 *
 * WHY COLUMNS HAVE KINDS. A table's columns arrive as bare strings, so a page path, a
 * count and a date were all one kind of cell. The stylesheet could only treat every cell
 * the same way: `overflow-wrap: anywhere` everywhere let a narrow pane break
 * "/article/information-technology" mid-letter and "plan" into "pla / n". The kind is
 * read from the VALUES, so no payload had to change; a payload may still state
 * `column_kinds: {column: kind}` where the values cannot say.
 *
 *   number  every value a figure: 12, 1,202, 4.5, 100%, $3, 12 KB, 1m 20s → right, never wraps
 *   date    every value a date or a time stamp                         → never wraps
 *   path    every value one unspaced token: a /path, a URL, an email,
 *           an msn (3-2-3-17-91-1)                                     → breaks only after / - _ . ? & = @ :
 *   text    anything else                                              → breaks at spaces
 *
 * Loaded before the renderers (startup_critical, first). Vendored to micyte.com at the
 * head of js/portal-workbench-renderers.js, so the demos draw with the same kit.
 */
(function () {
  "use strict";

  function esc(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }
  function asText(value) {
    return String(value == null ? "" : value).trim();
  }
  function asList(value) {
    return Array.isArray(value) ? value.slice() : [];
  }
  function asObject(value) {
    return value && typeof value === "object" && !Array.isArray(value) ? value : {};
  }
  // A payload that carries `error` draws it and stops; a missing node stops quietly.
  function errorOr(payload, content) {
    if (!content) return true;
    if (payload && payload.error) {
      content.innerHTML = '<p class="ide-visualizationPanel__error">' + esc(payload.error) + "</p>";
      return true;
    }
    return false;
  }

  // ── The icon sprite ───────────────────────────────────────────────────────
  // The sprite's symbols are named `icon-<id>`, which is the ONLY thing that makes an
  // external <use> resolve: a <use> naming a symbol that does not exist draws nothing and
  // raises nothing. The id goes into an href, so it is reduced to [A-Za-z0-9_-] ("generic"
  // when that leaves nothing) and the whole href is escaped. With no sprite the fallback
  // markup is returned (default ""). Seven renderers wrote this by hand until 2026-11-23,
  // and two only escaped the id.
  //   opts.cls        the svg's class
  //   opts.viewBox    true for viewBox="0 0 24 24"
  //   opts.focusable  false for focusable="false"
  //   opts.fallback   the markup when there is no sprite
  function spriteHref(sprite, iconId) {
    return asText(sprite) + "#icon-" + (asText(iconId).replace(/[^a-zA-Z0-9_-]/g, "") || "generic");
  }
  function spriteIcon(sprite, iconId, opts) {
    var o = opts || {};
    if (!asText(sprite)) return o.fallback || "";
    return "<svg" + (o.cls ? ' class="' + esc(o.cls) + '"' : "") +
      (o.viewBox ? ' viewBox="0 0 24 24"' : "") + ' aria-hidden="true"' +
      (o.focusable === false ? ' focusable="false"' : "") +
      '><use href="' + esc(spriteHref(sprite, iconId)) + '"></use></svg>';
  }
  // The same glyph built as nodes (viewBox 24), for a renderer that writes no markup: every
  // string an element's HTML is set from is a Trusted Types sink, and the shell's count of
  // them only falls (test_the_shell_policy_violations_only_fall.py). Null with no sprite.
  function spriteIconNode(sprite, iconId) {
    if (!asText(sprite)) return null;
    var svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("aria-hidden", "true");
    var use = document.createElementNS("http://www.w3.org/2000/svg", "use");
    use.setAttribute("href", spriteHref(sprite, iconId));
    svg.appendChild(use);
    return svg;
  }

  // ── Columns ───────────────────────────────────────────────────────────────
  var KINDS = { number: 1, date: 1, path: 1, text: 1 };
  var PLACEHOLDER = /^(|—|–|-|n\/a|none|never)$/i;
  var NUMBER = /^[-+−]?[$€£]?\d[\d,]*(\.\d+)?\s?(%|×|x|k|K|M|B|KB|MB|GB|TB|ms|s)?$/;
  var DURATION = /^(\d+(\.\d+)?\s?(ms|s|m|h|d|min|sec|hr)\s?)+$/i;
  var DATE = /^\d{4}-\d{2}(-\d{2})?([ T]\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:?\d{2})?)?$/;
  var PATH = /^(\/\S*|https?:\/\/\S+|www\.\S+|[\w.+-]+@[\w-]+(\.[\w-]+)+|\d+(-\d+){2,})$/;

  // The text a cell shows: a link cell ({text, href}) shows its text.
  function cellText(raw) {
    if (raw && typeof raw === "object" && !Array.isArray(raw)) return asText(raw.text || raw.href);
    return asText(raw);
  }
  function kindOf(values) {
    var seen = values.filter(function (v) { return !PLACEHOLDER.test(v); });
    if (!seen.length) return "text";
    if (seen.every(function (v) { return NUMBER.test(v) || DURATION.test(v); })) return "number";
    if (seen.every(function (v) { return DATE.test(v); })) return "date";
    if (seen.every(function (v) { return PATH.test(v); })) return "path";
    return "text";
  }
  // columns: strings, or objects with `key`; rows: objects keyed by column.
  function columnKinds(columns, rows, declared) {
    var said = asObject(declared);
    var out = {};
    asList(columns).forEach(function (c) {
      var key = c && typeof c === "object" ? asText(c.key) : asText(c);
      var stated = asText(said[key]);
      out[key] = KINDS[stated] ? stated : kindOf(asList(rows).map(function (r) {
        return cellText((r || {})[key]);
      }));
    });
    return out;
  }
  // The class a th/td of each kind wears. `is-num` is the name the displayer's tables
  // already used for a right-aligned figure, so one class means one thing.
  var KIND_CLASS = { number: "is-num", date: "is-date", path: "is-path" };
  function kindClass(kind) {
    return KIND_CLASS[kind] || "";
  }
  // A path breaks at its own joints and nowhere else: each joint gets a <wbr> after it.
  // Escaped piece by piece, so a joint can never land inside an entity. (Split on a
  // marker, not a lookbehind: Safari before 16.4 cannot parse one, and a syntax error
  // here would take every renderer down with it.)
  function breakable(text) {
    return String(text).replace(/([\/\-_.?&=@:])/g, "$1\u0000").split("\u0000").map(esc).join("<wbr>");
  }
  // A long token inside words (an identifier: `save_offering`, `port_id`, `page.list,`)
  // may break at its joints too; a short word never does. Without this a column of
  // identifier lists could not shrink below its longest one and pushed the table past
  // its pane.
  var LONG_TOKEN = 14;
  function textHtml(text) {
    return String(text).split(/(\s+)/).map(function (t) {
      return t.length >= LONG_TOKEN && !/\s/.test(t) ? breakable(t) : esc(t);
    }).join("");
  }
  function cellHtml(kind, value) {
    var text = value == null ? "" : String(value);
    if (kind === "path") return breakable(text);
    if (kind === "text") return textHtml(text);
    return esc(text);
  }
  // The longest run a cell of this kind cannot break inside — what sets its column's
  // narrowest width.
  function longestRun(kind, text) {
    text = String(text);
    var pieces;
    if (kind === "number" || kind === "date") pieces = [text];
    else if (kind === "path") pieces = text.replace(/([\/\-_.?&=@:])/g, "$1\u0000").split("\u0000");
    else {
      pieces = [];
      text.split(/\s+/).forEach(function (t) {
        if (t.length >= LONG_TOKEN) {
          t.replace(/([\/\-_.?&=@:])/g, "$1\u0000").split("\u0000").forEach(function (p) { pieces.push(p); });
        } else pieces.push(t);
      });
    }
    return pieces.reduce(function (m, p) { return Math.max(m, p.length); }, 0);
  }

  // The width (rem) under which a table cannot keep its columns readable; the renderer
  // writes the bucket as data-need and the stylesheet stacks the rows below it (one card
  // per row). Each column needs its kind's width, or its longest unbreakable run if that
  // is wider (about half a rem a character, plus the cell's padding) — so a column of long
  // identifiers stacks the table instead of pushing it past the pane. Buckets, because a
  // container query takes a literal.
  var KIND_REM = { number: 4.5, date: 6.5, path: 9, text: 8 };
  var NEED_BUCKETS = [20, 26, 32, 40, 52, 64];
  function tableNeed(columns, kinds, rows) {
    var k = asObject(kinds);
    var rs = asList(rows);
    var rem = asList(columns).reduce(function (sum, c) {
      var key = c && typeof c === "object" ? asText(c.key) : asText(c);
      var kind = KIND_REM[k[key]] ? k[key] : "text";
      var run = rs.reduce(function (m, r) {
        return Math.max(m, longestRun(kind, cellText((r || {})[key])));
      }, 0);
      return sum + Math.max(KIND_REM[kind], run * 0.5 + 1.25);
    }, 0);
    for (var i = 0; i < NEED_BUCKETS.length; i++) {
      if (rem <= NEED_BUCKETS[i]) return NEED_BUCKETS[i];
    }
    return NEED_BUCKETS[NEED_BUCKETS.length - 1];
  }

  // A ROW OF PANES FOLDS. The node a composite draws into becomes a size container, and
  // the stylesheet turns the row into a column when it is narrower than its panes can
  // each be read at (see .v2-foldHost in portal.css). The pane count rides an attribute
  // because a container query cannot count children.
  function foldHost(node, paneCount) {
    if (!node || !node.classList) return;
    node.classList.add("v2-foldHost");
    node.setAttribute("data-fold-panes", String(Math.min(Math.max(paneCount | 0, 1), 4)));
  }

  // A listener on window or document for as long as ``node`` is in the page. A renderer has
  // no teardown hook (the shell calls it and drops the return), so a listener added per draw
  // and never removed kept every detached draw alive and ran its handler on every event. The
  // first event that finds ``node`` gone removes it — closeSwitch's rule, in one place.
  function listenWhileConnected(node, target, type, fn, opts) {
    function handler(event) {
      if (!node.isConnected) {
        target.removeEventListener(type, handler, opts);
        return;
      }
      fn(event);
    }
    target.addEventListener(type, handler, opts);
    return handler;
  }

  // A COUNT AS IT IS SAID: "1 row", "2 rows", "1,240 rows", never "row(s)" (the owner's
  // design handoff, 2026-12-06: "real plurals and thousands separators"). ``many`` is the
  // plural where it is not the noun and an s ("address", "addresses").
  function countOf(n, one, many) {
    var number = Number(n) || 0;
    return number.toLocaleString("en-US") + " " + (number === 1 ? one : (many || one + "s"));
  }

  window.MyCiteDisplay = {
    countOf: countOf,
    esc: esc,
    listenWhileConnected: listenWhileConnected,
    asText: asText,
    asList: asList,
    asObject: asObject,
    errorOr: errorOr,
    spriteIcon: spriteIcon,
    spriteIconNode: spriteIconNode,
    columnKinds: columnKinds,
    kindClass: kindClass,
    cellHtml: cellHtml,
    tableNeed: tableNeed,
    foldHost: foldHost,
  };
})();
