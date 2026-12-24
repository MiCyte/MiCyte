/**
 * Viewscope render primitives.
 *
 * Registered into the EXISTING window.__MYCITE_V2_CONTAINER_RENDERERS spine — the one whose
 * own comment in v2_portal_workbench_renderers.js calls it "the consolidation spine … no new
 * JS per tool", and which 4 of 36 tools use. A viewscope is that spine driven by data
 * instead of by a Python tool class: which primitive draws which field is rows in a
 * `viewscope_<archetype>` document, so a new archetype gets a view without touching this
 * file.
 *
 * Five primitives, and they are the whole vocabulary:
 *   field_pair  a label and its value
 *   text        a decoded title/nominal, given room to be read
 *   node_chip   a SAMRAS address, as a chip
 *   map_ring    a coordinate run, drawn as SVG geometry from its own bbox
 *   reference   another document, drawn by ITS viewscope, inline
 *   symbol      an icon leaflet, drawn
 *   swatch      a colour (three base-256 digits), drawn as itself with its #rrggbb
 *
 * Containers: slot_grid, record_line, and tree — the last nested by the ADDRESS its
 * key field holds, because a SAMRAS address is already its own path.
 *
 * The signature element is the FILAMENT SPINE: a hairline down the left edge of every
 * viewscope, one segment per drawn datum, tinted by that datum's abstraction layer. A row
 * is literally called a filament in this codebase — "a filament = one row of
 * (rf.<babelette>, value) cells" — so the device comes from the subject rather than from
 * decoration, and it does a job: layer is real information otherwise readable only by
 * parsing the address.
 */
(function () {
  "use strict";

  function esc(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }
  function asList(value) { return Array.isArray(value) ? value : []; }
  function asText(value) { return String(value == null ? "" : value).trim(); }

  // ---- the filament spine ------------------------------------------------------------ //

  // A datum address is <layer>-<value_group>-<iteration>; the layer is the abstraction
  // depth (0 rudi -> 7 instance). Segments are keyed by layer so the same depth reads the
  // same colour everywhere, which is the only reason the spine is legible across a boundary
  // and a profile at once.
  function layerOf(address) {
    var token = asText(address);
    var head = token.indexOf("-") > 0 ? token.slice(0, token.indexOf("-")) : "";
    return /^[0-7]$/.test(head) ? head : "";
  }

  function spine(address, label) {
    var layer = layerOf(address);
    if (!layer) return "";
    return (
      '<button type="button" class="v2-viewscope__spine" data-layer="' + esc(layer) +
      '" data-datum-address="' + esc(address) + '" title="' + esc(label || ("datum " + address)) +
      '" aria-label="Open datum ' + esc(address) + '"><span></span></button>'
    );
  }

  // ---- primitives --------------------------------------------------------------------- //

  function firstValue(slot) {
    var values = asList(slot.values);
    for (var i = 0; i < values.length; i += 1) {
      if (asText(values[i])) return asText(values[i]);
    }
    return "";
  }

  function emptyCell(slot) {
    // An absent OPTIONAL field is a fact about the record, not a hole in the page: the
    // archetype says the slot may be empty, so the view says it is empty rather than
    // silently dropping the row's shape.
    return '<span class="v2-viewscope__empty">not set</span>';
  }

  function renderFieldPair(slot) {
    var value = firstValue(slot);
    // A CHOSEN value shows its label beside its address, the way a node chip does. The
    // client picks "natural" and the row stores `2-1-4`; showing only the address shows
    // them something they did not choose, and showing only the label hides the value
    // that is actually stored — which is the thing a re-key changes.
    var name = asText(asList(slot.names)[0]);
    var body = value
      ? (name
          ? '<span class="v2-viewscope__named" title="' + esc(value) + '">' + esc(name) +
            '<code class="v2-viewscope__chipAddr">' + esc(value) + "</code></span>"
          : esc(value))
      : emptyCell(slot);
    return (
      '<div class="v2-viewscope__pair">' +
      '<span class="v2-viewscope__field">' + esc(slot.label || slot.field) + "</span>" +
      '<span class="v2-viewscope__value">' + body + "</span>" +
      "</div>"
    );
  }

  function renderText(slot) {
    var values = asList(slot.values).filter(asText);
    if (!values.length) return renderFieldPair(slot);
    return (
      '<div class="v2-viewscope__pair">' +
      '<span class="v2-viewscope__field">' + esc(slot.label || slot.field) + "</span>" +
      '<span class="v2-viewscope__text">' + esc(values.join(" ")) + "</span>" +
      "</div>"
    );
  }

  // A resolved NAME is shown, with its address kept as the title so the chip never stops
  // being a reference. `names` rides beside `values` rather than replacing them precisely
  // so this is possible: showing only the name would hide what it names, and showing only
  // the address is what made these views unreadable in the first place.
  function chipsFor(slot) {
    var values = asList(slot.values).filter(asText);
    var names = asList(slot.names);
    return values.map(function (value, index) {
      var name = asText(names[index]);
      if (!name) return '<code class="v2-viewscope__chip">' + esc(value) + "</code>";
      return '<span class="v2-viewscope__named" title="' + esc(value) + '">' + esc(name) +
        '<code class="v2-viewscope__chipAddr">' + esc(value) + "</code></span>";
    }).join("");
  }

  function renderNodeChip(slot) {
    var values = asList(slot.values).filter(asText);
    if (!values.length) return renderFieldPair(slot);
    var chips = chipsFor(slot);
    return (
      '<div class="v2-viewscope__pair">' +
      '<span class="v2-viewscope__field">' + esc(slot.label || slot.field) + "</span>" +
      '<span class="v2-viewscope__value">' + chips + "</span>" +
      "</div>"
    );
  }

  // Geometry, drawn. The server decodes each HOPS token to (lon, lat) and sends the rings
  // with their own bounding box, so this needs no projection and no map library: the bbox
  // IS the viewBox. Latitude is flipped because SVG y grows downward and north does not.
  //
  // One ring per row, never one merged ring — a farm profile holds four parcels, and a
  // single polygon over all their coordinates draws edges across the gaps between them.
  function renderMapRing(slot) {
    var rings = asList(slot.rings).filter(function (r) { return asList(r).length > 1; });
    if (!rings.length) return renderFieldPair(slot);
    var b = asList(slot.bounds);
    var minX = b[0], minY = b[1], maxX = b[2], maxY = b[3];
    // A degenerate extent (one point, or a ring on a meridian) would divide by zero; pad
    // it so a single-vertex parcel still draws as something rather than vanishing.
    var w = Math.max(maxX - minX, 1e-6), h = Math.max(maxY - minY, 1e-6);
    var pad = Math.max(w, h) * 0.06;
    var vb = [minX - pad, -(maxY + pad), w + pad * 2, h + pad * 2].join(" ");
    var points = 0;
    var shapes = rings.map(function (ring, index) {
      points += ring.length;
      var d = ring.map(function (p) { return p[0] + "," + -p[1]; }).join(" ");
      return '<polygon points="' + esc(d) + '" class="v2-viewscope__ring" ' +
        'data-ring="' + index + '"></polygon>';
    }).join("");
    var undecoded = Number(slot.undecoded || 0);
    return (
      '<div class="v2-viewscope__geometry">' +
      '<span class="v2-viewscope__field">' + esc(slot.label || slot.field) + "</span>" +
      '<svg class="v2-viewscope__map" viewBox="' + esc(vb) + '" preserveAspectRatio="xMidYMid meet" ' +
      'role="img" aria-label="' + esc((rings.length === 1 ? "1 ring, " : rings.length + " rings, ") + points + " coordinates") + '">' +
      shapes + "</svg>" +
      '<p class="v2-viewscope__geometryCount">' + rings.length + " ring" +
      (rings.length === 1 ? "" : "s") + " · " + points + " coordinate" +
      (points === 1 ? "" : "s") +
      (undecoded > 0 ? ' <span class="v2-viewscope__more">' + undecoded +
        " not decodable</span>" : "") + "</p>" +
      "</div>"
    );
  }

  function renderReference(slot) {
    var value = firstValue(slot);
    var head =
      '<div class="v2-viewscope__pair">' +
      '<span class="v2-viewscope__field">' + esc(slot.label || slot.field) + "</span>" +
      '<span class="v2-viewscope__value">' + (value ? chipsFor(slot) : emptyCell(slot)) + "</span>" +
      "</div>";
    if (slot.reference && slot.reference.container) {
      return (
        '<div class="v2-viewscope__referenceBox">' + head +
        '<div class="v2-viewscope__referenceBody">' + renderInto(slot.reference) + "</div></div>"
      );
    }
    if (slot.reference_reason) {
      return (
        '<div class="v2-viewscope__referenceBox">' + head +
        '<p class="v2-viewscope__note">' + esc(slot.reference_reason) + "</p></div>"
      );
    }
    return head;
  }

  // An icon leaflet, DRAWN. Before this, `taxon_record` declared its icon_ref as a
  // field_pair, so every taxonomy node showed the FILENAME of its own icon where the icon
  // belongs.
  //
  // An <img>, not a <use>: an icon_ref names a whole leaflet FILE in the shared pool, and
  // those files carry no <symbol> to reference. This is the same shape `renderTypeIcon`
  // already uses for the taxonomy tree — one contract for per-node icons, not a second.
  // The corollary is that these are NOT themeable by `color`; the sprite is the themeable
  // path, and it is a different thing on purpose.
  function renderSymbol(slot) {
    var prefix = asText(slot.icon_url_prefix) || "/assets/icons/";
    var refs = (slot.values || []).filter(function (v) { return asText(v); });
    if (!refs.length) return "";
    var imgs = refs.map(function (ref) {
      return '<img class="v2-viewscope__symbol" src="' + esc(prefix + asText(ref) + ".svg") +
        '" alt="" loading="lazy" data-hide-broken>';
    }).join("");
    return (
      '<div class="v2-viewscope__pair"><span class="v2-viewscope__label">' +
      esc(slot.label) + "</span><span class=\"v2-viewscope__value\">" + imgs + "</span></div>"
    );
  }

  // A colour, DRAWN: a square filled with it and its #rrggbb beside it. The fill is an SVG
  // presentation attribute, not a style, and only a value the server read as a colour
  // (`colors`, from `color_field.hex_of`) and this pattern accepts is ever written into it.
  var HEX = /^#[0-9a-f]{6}$/;
  function renderSwatch(slot) {
    var colors = asList(slot.colors).map(asText);
    var cells = asList(slot.values).map(asText);
    var shown = cells.map(function (cell, i) {
      if (!cell) return "";
      var hex = colors[i] || "";
      if (!HEX.test(hex)) {
        return '<span class="v2-viewscope__swatch is-unread" title="' + esc(cell) +
          '">not a colour</span>';
      }
      return '<span class="v2-viewscope__swatch"><svg viewBox="0 0 1 1" aria-hidden="true">' +
        '<rect width="1" height="1" fill="' + hex + '"></rect></svg><code>' + hex +
        "</code></span>";
    }).filter(Boolean);
    return (
      '<div class="v2-viewscope__pair">' +
      '<span class="v2-viewscope__field">' + esc(slot.label || slot.field) + "</span>" +
      '<span class="v2-viewscope__value v2-viewscope__swatches">' +
      (shown.length ? shown.join("") : emptyCell(slot)) + "</span>" +
      "</div>"
    );
  }

  var PRIMITIVES = {
    field_pair: renderFieldPair,
    text: renderText,
    node_chip: renderNodeChip,
    map_ring: renderMapRing,
    reference: renderReference,
    symbol: renderSymbol,
    swatch: renderSwatch,
  };

  // ---- editing ------------------------------------------------------------------------ //
  //
  // A slot is editable because its DECLARATION says so, never because this renderer decided.
  // The server sends `editable` (from the primitive) and `not_editable_because` (from the
  // primitive and the sandbox's own anchor), so a read-only value states its reason instead
  // of silently lacking an input — "no input appeared" is indistinguishable from a bug.
  function renderEditableSlot(slot) {
    var value = firstValue(slot);
    var id = "vs-f-" + esc(slot.field);
    // A slot whose value is a NODE is CHOSEN, not typed — the server says so by sending
    // `choices`. A text box here would invite an address the writer then refuses, so the
    // operator would meet the refusal after typing instead of before; and the addresses
    // themselves (`1-1-1`) are not what anybody is choosing between, the LABELS are.
    //
    // The blank option is not decoration: clearing a field is a real edit, and a select
    // with no empty entry cannot express "not set" once something has been chosen.
    var choices = slot && slot.choices;
    if (Object.prototype.toString.call(choices) === "[object Array]") {
      var options = ['<option value=""' + (value ? "" : " selected") + ">— not set —</option>"];
      var found = false;
      for (var i = 0; i < choices.length; i += 1) {
        var choice = choices[i] || {};
        var v = asText(choice.value);
        if (v === value) found = true;
        options.push(
          '<option value="' + esc(v) + '"' + (v === value ? " selected" : "") + ">" +
          esc(asText(choice.label) || v) + "</option>");
      }
      // A value the vocabulary no longer offers must stay SELECTABLE, or opening the form
      // and saving would silently drop it. Shown as what it is: an address nobody names.
      if (value && !found) {
        options.push('<option value="' + esc(value) + '" selected>' +
                     esc(value) + " (not in this domain)</option>");
      }
      return (
        '<div class="v2-viewscope__pair v2-viewscope__pair--editing">' +
        '<label class="v2-viewscope__field" for="' + id + '">' +
        esc(slot.label || slot.field) + "</label>" +
        '<select class="v2-viewscope__input" id="' + id + '"' +
        ' data-vs-field="' + esc(slot.field) + '">' + options.join("") + "</select>" +
        "</div>"
      );
    }
    return (
      '<div class="v2-viewscope__pair v2-viewscope__pair--editing">' +
      '<label class="v2-viewscope__field" for="' + id + '">' +
      esc(slot.label || slot.field) + "</label>" +
      '<input class="v2-viewscope__input" id="' + id + '"' +
      ' data-vs-field="' + esc(slot.field) + '" value="' + esc(value) + '">' +
      "</div>"
    );
  }

  function renderLockedSlot(slot) {
    var reason = asText(slot.not_editable_because);
    return (
      '<div class="v2-viewscope__pair v2-viewscope__pair--locked">' +
      renderSlot(slot) +
      (reason ? '<p class="v2-viewscope__locked">' + esc(reason) + "</p>" : "") +
      "</div>"
    );
  }

  function renderSlotFor(slot, editing) {
    if (!editing) return renderSlot(slot);
    return slot && slot.editable ? renderEditableSlot(slot) : renderLockedSlot(slot);
  }

  function renderSlot(slot) {
    var fn = PRIMITIVES[asText(slot && slot.primitive)];
    if (!fn) {
      // A primitive this build does not implement draws NOTHING and says so. Falling back
      // to a generic pair would render a map as a string and look like it worked.
      return '<p class="v2-viewscope__note">no renderer for primitive <code>' +
        esc(slot && slot.primitive) + "</code></p>";
    }
    return fn(slot);
  }

  // ---- containers ---------------------------------------------------------------------- //

  function header(payload) {
    var note = asText(payload.archetype_note);
    return (
      '<header class="v2-viewscope__head">' +
      '<span class="v2-viewscope__archetype">' + esc(payload.archetype) + "</span>" +
      '<span class="v2-viewscope__doc">' + esc(payload.document_name) + "</span>" +
      '<span class="v2-viewscope__count">' + esc(payload.matched_rows) + " of " +
      esc(payload.row_count) + " rows</span>" +
      (note ? '<p class="v2-viewscope__note">' + esc(note) + "</p>" : "") +
      "</header>"
    );
  }

  function renderSlotGrid(payload, editing) {
    var groups = asList(payload.groups).map(function (group) {
      var slots = asList(group.slots).map(function (slot) {
        return '<div class="v2-viewscope__slot">' + renderSlotFor(slot, editing) + "</div>";
      }).join("");
      return (
        '<section class="v2-viewscope__group">' +
        (asText(group.name) ? '<h3 class="v2-viewscope__groupName">' + esc(group.name) + "</h3>" : "") +
        '<div class="v2-viewscope__slots">' + slots + "</div></section>"
      );
    }).join("");
    var anyEditable = asList(payload.groups).some(function (group) {
      return asList(group.slots).some(function (slot) { return slot && slot.editable; });
    });
    // No address, nothing to write TO. A slot_grid over an empty match set has none.
    var canEdit = anyEditable && asText(payload.datum_address);
    return (
      '<article class="v2-viewscope v2-viewscope--grid"' +
      ' data-vs-sandbox="' + esc(payload.sandbox) + '"' +
      ' data-vs-document="' + esc(payload.document_name) + '"' +
      ' data-vs-address="' + esc(payload.datum_address) + '">' +
      spine(payload.datum_address, payload.archetype) +
      '<div class="v2-viewscope__body">' + header(payload) +
      (canEdit ? editBar(editing) : "") +
      (editing || !asText(payload.datum_address) ? "" : actsBar(payload)) + groups +
      '<p class="v2-viewscope__saveNote" data-vs-note></p>' +
      "</div></article>"
    );
  }

  // What a person may DO to this subject from its drawing — the acts the tool that owns
  // the archetype declares (`payload.acts`, from `_registry.acts_for_archetype`). One
  // button per act; the press posts the subject to the act's own door. Drawn only with
  // an address to act on, and never while editing: an act on a half-typed row is an act
  // on a row that does not exist yet.
  function actsBar(payload) {
    var acts = asList(payload.acts).filter(function (act) {
      return act && asText(act.route) && asText(act.label);
    });
    if (!acts.length) return "";
    return (
      '<div class="v2-viewscope__acts">' +
      acts.map(function (act, index) {
        var icon = asText(act.icon) && typeof window.iconImg === "function"
          ? window.iconImg(asText(act.icon)) : "";
        return '<button type="button" class="v2-viewscope__act v2-viewscope__act--' +
          esc(asText(act.key)) + '" data-vs-act="' + index + '" title="' +
          esc(asText(act.title) || asText(act.label)) + '">' + icon +
          esc(act.label) + "</button>";
      }).join("") +
      "</div>"
    );
  }

  function editBar(editing) {
    return (
      '<div class="v2-viewscope__editbar">' +
      (editing
        ? '<button type="button" class="v2-viewscope__save" data-vs-save>Save</button>' +
          '<button type="button" class="v2-viewscope__cancel" data-vs-cancel>Cancel</button>'
        : '<button type="button" class="v2-viewscope__edit" data-vs-edit>Edit</button>') +
      "</div>"
    );
  }

  function renderRecordLine(payload) {
    var columns = asList(payload.columns);
    var lines = asList(payload.lines).map(function (line) {
      var cells = asList(line.slots).map(function (slot) {
        var values = asList(slot.values).filter(asText);
        var names = asList(slot.names);
        var shown = values.map(function (v, i) { return asText(names[i]) || v; });
        var addr = values.join(" · ");
        return '<td data-field="' + esc(slot.field) + '"' +
          (shown.join(" · ") !== addr ? ' title="' + esc(addr) + '"' : "") + ">" +
          (values.length ? esc(shown.join(" · ")) : emptyCell(slot)) + "</td>";
      }).join("");
      return (
        '<tr data-datum-address="' + esc(line.datum_address) + '">' +
        '<th scope="row" class="v2-viewscope__lineSpine">' +
        spine(line.datum_address, line.datum_address) + "</th>" + cells + "</tr>"
      );
    }).join("");
    var head = columns.map(function (column) {
      return '<th scope="col"><span class="v2-viewscope__field">' +
        esc(column.label || column.field) + "</span></th>";
    }).join("");
    return (
      '<article class="v2-viewscope v2-viewscope--lines">' +
      '<div class="v2-viewscope__body">' + header(payload) +
      '<div class="v2-viewscope__tableWrap"><table class="v2-viewscope__table">' +
      "<thead><tr><th scope=\"col\"></th>" + head + "</tr></thead>" +
      "<tbody>" + lines + "</tbody></table></div></div></article>"
    );
  }

  // A tree of 4,117 nodes is legitimate — that is the shape a taxonomy HAS — so every node
  // is in the DOM and depth beyond OPEN_TO_DEPTH is hidden by class, not by omission. A
  // hidden node is still findable by the browser's own find, and expanding costs no fetch.
  var OPEN_TO_DEPTH = 2;

  function renderTree(payload) {
    var nodes = asList(payload.nodes);
    if (!nodes.length) {
      return renderEmpty({reason: payload.reason || "nothing to nest", archetype: payload.archetype});
    }
    var columns = asList(payload.columns);
    var rows = nodes.map(function (node, index) {
      var depth = Number(node.depth || 0);
      var kids = Number(node.children || 0);
      var cells = asList(node.slots).map(function (slot) {
        var values = asList(slot.values).filter(asText);
        var names = asList(slot.names);
        var shown = values.map(function (v, i) { return asText(names[i]) || v; });
        return '<td data-field="' + esc(slot.field) + '">' +
          (values.length ? esc(shown.join(" · ")) : "") + "</td>";
      }).join("");
      // A node whose children came WITH the payload expands locally; one whose children
      // were never fetched has to ask for them. Those are different states and the twist
      // says which: `is-lazy` means "there are 43 more of these, on request".
      var loaded = node.loaded !== false;
      var open = loaded && depth < OPEN_TO_DEPTH;
      // The toggle is a real button with aria-expanded, not a <details>: a collapsed
      // <details> is invisible to every geometry check, and this has to stay testable.
      var toggle = kids
        ? '<button type="button" class="v2-viewscope__twist' + (loaded ? "" : " is-lazy") +
          '" aria-expanded="' + (open ? "true" : "false") +
          '" data-node="' + esc(node.address) + '" data-loaded="' + (loaded ? "1" : "0") +
          '" aria-label="' + esc((open ? "Collapse " : "Expand ") + (node.label || node.address)) +
          '"></button>'
        : '<span class="v2-viewscope__twist is-leaf"></span>';
      // `descendants` is the whole subtree, not the direct children: a county reading "3"
      // that opens onto 900 addresses is worse than no number at all.
      var deep = Number(node.descendants || 0);
      var count = kids
        ? '<span class="v2-viewscope__kids"' + (deep > kids ? ' title="' + deep + ' in all"' : "") +
          ">" + kids + (deep > kids ? " / " + deep : "") + "</span>"
        : "";
      return (
        '<tr class="v2-viewscope__node' + (depth > OPEN_TO_DEPTH ? " is-hidden" : "") +
        (node.named === false ? " is-unnamed" : "") +
        '" data-node="' + esc(node.address) + '" data-depth="' + depth +
        '" data-datum-address="' + esc(node.datum_address || "") + '">' +
        '<th scope="row" class="v2-viewscope__nodeHead">' +
        '<span class="v2-viewscope__indent" style="width:' + (depth * 14) + 'px"></span>' +
        toggle +
        '<span class="v2-viewscope__nodeLabel">' + esc(node.label || node.address) + "</span>" +
        '<code class="v2-viewscope__chipAddr">' + esc(node.address) + "</code>" +
        count +
        "</th>" + cells + "</tr>"
      );
    }).join("");
    var head = columns.map(function (c) {
      return '<th scope="col"><span class="v2-viewscope__field">' +
        esc(c.label || c.field) + "</span></th>";
    }).join("");
    // A browsed space is somewhere, and the trail is how you get back. Each step is a
    // button that re-roots the tree there — the same read, from a different position.
    var trail = asList(payload.path);
    var crumbs = trail.length
      ? '<nav class="v2-viewscope__trail" aria-label="Address path">' +
        '<button type="button" class="v2-viewscope__crumb" data-root="">' +
        esc(payload.key_field || "top") + "</button>" +
        trail.map(function (step, i) {
          return '<button type="button" class="v2-viewscope__crumb"' +
            (i === trail.length - 1 ? ' aria-current="location"' : "") +
            ' data-root="' + esc(step.address) + '">' + esc(step.label || step.address) +
            "</button>";
        }).join("") + "</nav>"
      : "";
    var scale = payload.address_space
      ? nodes.length + " of " + payload.space_total + " addresses shown · " +
        payload.roots + " here · keyed on <code>" + esc(payload.key_field) +
        "</code> · open a node for the rest"
      : nodes.length + " nodes · " + payload.roots +
        " root" + (payload.roots === 1 ? "" : "s") + " · depth " + payload.max_depth +
        ", keyed on <code>" + esc(payload.key_field) + "</code>";
    return (
      '<article class="v2-viewscope v2-viewscope--tree' +
      (payload.address_space ? " v2-viewscope--space" : "") + '"' +
      ' data-document-id="' + esc(payload.document_id || "") + '"' +
      ' data-sandbox="' + esc(payload.sandbox || "") + '">' +
      '<div class="v2-viewscope__body">' + header(payload) + crumbs +
      '<p class="v2-viewscope__note">' + scale + "</p>" +
      '<div class="v2-viewscope__tableWrap"><table class="v2-viewscope__table v2-viewscope__tree">' +
      '<thead><tr><th scope="col"><span class="v2-viewscope__field">' +
      esc(payload.key_field) + "</span></th>" + head + "</tr></thead>" +
      "<tbody>" + rows + "</tbody></table></div></div></article>"
    );
  }

  // Fetch one level of an address space. The SAME read-only endpoint the first render
  // came from, with the position in the query — so expanding a node is a read of a
  // position and not a second code path with its own idea of what the tree is.
  function fetchLevel(article, address) {
    var params = new URLSearchParams({
      tool: "viewscope",
      document: article.getAttribute("data-document-id") || "",
      sandbox: article.getAttribute("data-sandbox") || "",
      viewscope_root: address
    });
    return fetch("/portal/api/tool-panels?" + params.toString(), {
      headers: {Accept: "application/json"}
    }).then(function (response) {
      if (!response.ok) throw new Error("HTTP " + response.status);
      return response.json();
    }).then(function (body) {
      var panels = asList(body && body.panels);
      var found = null;
      for (var i = 0; i < panels.length; i += 1) {
        if (panels[i] && panels[i].tool_id === "viewscope") found = panels[i].panel_payload;
      }
      if (!found) throw new Error("no viewscope panel in the response");
      return found;
    });
  }

  // Splice a fetched level in under its parent, at the parent's depth + 1. The server
  // returns depths relative to the level it was asked for, so the offset is applied here
  // — the payload does not need to know where it is being pasted.
  function spliceLevel(row, payload) {
    var base = Number(row.getAttribute("data-depth") || 0) + 1;
    var nodes = asList(payload.nodes).map(function (node) {
      return Object.assign({}, node, {depth: Number(node.depth || 0) + base});
    });
    if (!nodes.length) return 0;
    var host = document.createElement("tbody");
    host.innerHTML = renderTree(Object.assign({}, payload, {
      nodes: nodes, columns: [], path: [], address_space: false
    }));
    var fresh = host.querySelectorAll("tr.v2-viewscope__node");
    var anchor = row;
    for (var i = 0; i < fresh.length; i += 1) {
      fresh[i].classList.remove("is-hidden");
      anchor.parentNode.insertBefore(fresh[i], anchor.nextSibling);
      anchor = fresh[i];
    }
    return fresh.length;
  }

  function expandLazily(button, row) {
    var article = row.closest(".v2-viewscope");
    var address = button.getAttribute("data-node") || "";
    if (!article || !address || button.getAttribute("data-busy") === "1") return;
    button.setAttribute("data-busy", "1");
    button.classList.add("is-loading");
    fetchLevel(article, address).then(function (payload) {
      var added = spliceLevel(row, payload);
      button.setAttribute("data-loaded", "1");
      button.setAttribute("aria-expanded", added ? "true" : "false");
      button.classList.remove("is-lazy");
      if (!added) button.setAttribute("aria-label", "Nothing under " + address);
    }).catch(function (error) {
      // Say so in place. A twist that silently does nothing is indistinguishable from a
      // leaf, which is exactly the distinction this whole affordance exists to draw.
      button.setAttribute("aria-expanded", "false");
      button.setAttribute("aria-label", "Could not load " + address + ": " + error.message);
      button.classList.add("is-error");
    }).then(function () {
      button.removeAttribute("data-busy");
      button.classList.remove("is-loading");
    });
  }

  function bindTrail(root) {
    if (!root || root.__viewscopeTrailBound) return;
    root.__viewscopeTrailBound = true;
    root.addEventListener("click", function (event) {
      var crumb = event.target && event.target.closest
        ? event.target.closest(".v2-viewscope__crumb") : null;
      if (!crumb) return;
      event.preventDefault();
      var article = crumb.closest(".v2-viewscope");
      var content = root;
      fetchLevel(article, crumb.getAttribute("data-root") || "").then(function (payload) {
        mount(payload, content);
      });
    });
  }

  // Collapsing hides the whole SUBTREE, not just the children: depth alone cannot say
  // which nodes belong to which parent once several are closed, so the walk stops at the
  // first row back at or above the toggled node's depth.
  function bindTree(root) {
    if (!root || root.__viewscopeTreeBound) return;
    root.__viewscopeTreeBound = true;
    root.addEventListener("click", function (event) {
      var button = event.target && event.target.closest
        ? event.target.closest(".v2-viewscope__twist") : null;
      if (!button || button.tagName !== "BUTTON") return;
      event.preventDefault();
      if (button.getAttribute("data-loaded") === "0") {
        expandLazily(button, button.closest("tr"));
        return;
      }
      var open = button.getAttribute("aria-expanded") === "true";
      button.setAttribute("aria-expanded", open ? "false" : "true");
      var row = button.closest("tr");
      var depth = Number(row.getAttribute("data-depth") || 0);
      var next = row.nextElementSibling;
      while (next && Number(next.getAttribute("data-depth") || 0) > depth) {
        if (open) {
          next.classList.add("is-hidden");
        } else if (Number(next.getAttribute("data-depth")) === depth + 1) {
          next.classList.remove("is-hidden");
          var twist = next.querySelector(".v2-viewscope__twist[aria-expanded]");
          if (twist) twist.setAttribute("aria-expanded", "false");
        }
        next = next.nextElementSibling;
      }
    });
  }

  function renderEmpty(payload) {
    return (
      '<div class="v2-viewscope v2-viewscope--empty">' +
      '<p class="ide-visualizationPanel__empty">' + esc(payload.reason || "no viewscope") + "</p>" +
      (payload.archetype ? '<p class="v2-viewscope__note">archetype: <code>' +
        esc(payload.archetype) + "</code></p>" : "") +
      "</div>"
    );
  }

  // ---- glyph_canvas ------------------------------------------------------------------ //
  //
  // The document IS the drawing, so this container has no slots and no spine: there is no
  // field to open. What it adds instead is the SIZE LADDER — the same glyph at 16, 24 and
  // 48 beside the full canvas, because the only question anyone actually has about an icon
  // is whether it still reads small, and a 512px preview cannot answer it.
  //
  // `currentColor` throughout. An icon that cannot be themed is an icon that draws black
  // on a dark rail, and this codebase has measured that happening.
  var GLYPH_LADDER = [16, 24, 48];

  // In USER UNITS, so it scales with the viewBox. `vector-effect: non-scaling-stroke` was
  // the first cut and it is exactly wrong here: it holds the stroke at a constant SCREEN
  // width, so an 8px line on a 16px icon is half the icon and every glyph in the ladder
  // rendered as a blob. 512/16 = 32 is one screen pixel at 16px, 1.5 at 24 and 3 at 48 —
  // the proportion a 24px icon with a 2px stroke has always had at 16px. Read at the sizes a
  // phone draws them (18-22px), 32 was thinner than the ring around a glyph; 44 is 2px at 24
  // (2026-11-26), the weight the channel and the workbench draw too.
  var GLYPH_STROKE = 44;

  function glyphSvg(payload, size, label) {
    var box = asText(payload.view_box) || "0 0 512 512";
    var paths = asList(payload.paths).map(function (path) {
      var filled = path.fill === true;
      return '<path d="' + esc(path.d) + '" fill="' + (filled ? "currentColor" : "none") +
        '" stroke="currentColor" stroke-width="' + (filled ? 0 : GLYPH_STROKE) +
        '" stroke-linecap="round" stroke-linejoin="round"></path>';
    }).join("");
    var dimensions = size ? ' width="' + size + '" height="' + size + '"' : "";
    return (
      '<svg class="v2-glyph__svg" viewBox="' + esc(box) + '"' + dimensions +
      ' role="img" aria-label="' + esc(label) + '" focusable="false">' + paths + "</svg>"
    );
  }

  function renderGlyphCanvas(payload) {
    var problem = asText(payload.glyph_error);
    if (problem) {
      return renderEmpty({
        reason: "these rows do not decode as a drawing: " + problem,
        archetype: payload.archetype,
      });
    }
    var paths = asList(payload.paths);
    if (!paths.length) {
      return renderEmpty({reason: "this glyph has no paths", archetype: payload.archetype});
    }
    var name = asText(payload.document_name) || "glyph";
    var ladder = GLYPH_LADDER.map(function (size) {
      return (
        '<div class="v2-glyph__step">' + glyphSvg(payload, size, name + " at " + size) +
        '<span class="v2-glyph__stepSize">' + size + "</span></div>"
      );
    }).join("");
    var data = paths.map(function (path, index) {
      return (
        '<li class="v2-glyph__pathRow"><span class="v2-glyph__pathFill' +
        (path.fill === true ? " is-filled" : "") + '" title="' +
        (path.fill === true ? "filled" : "stroked") + '"></span>' +
        '<code class="v2-glyph__d">' + esc(path.d) + "</code></li>"
      );
    }).join("");
    return (
      '<div class="v2-viewscope v2-glyph">' +
      '<div class="v2-glyph__stage">' +
      '<div class="v2-glyph__canvas">' + glyphSvg(payload, 0, name) + "</div>" +
      '<div class="v2-glyph__ladder" aria-label="the same glyph at the sizes it is used">' +
      ladder + "</div></div>" +
      '<ol class="v2-glyph__paths">' + data + "</ol>" +
      '<p class="v2-viewscope__note">' + paths.length +
      (paths.length === 1 ? " path" : " paths") + " · " + esc(payload.row_count || 0) +
      " rows · archetype <code>" + esc(payload.archetype || "") + "</code></p>" +
      "</div>"
    );
  }

  function renderInto(payload, editing) {
    payload = payload || {};
    if (payload.container === "viewscope_slot_grid") return renderSlotGrid(payload, editing);
    if (payload.container === "viewscope_record_line") return renderRecordLine(payload);
    if (payload.container === "viewscope_tree") return renderTree(payload);
    if (payload.container === "viewscope_glyph_canvas") return renderGlyphCanvas(payload);
    return renderEmpty(payload);
  }

  function mount(payload, content) {
    if (!content) return;
    content.innerHTML = renderInto(payload || {});
  }

  // The spine opens the datum overlay at the address it names — the SAME overlay the raw
  // grid opens, so a viewscope adds a way in and no second write path.
  function bindSpine(root) {
    if (!root || root.__viewscopeBound) return;
    root.__viewscopeBound = true;
    root.addEventListener("click", function (event) {
      var button = event.target && event.target.closest
        ? event.target.closest(".v2-viewscope__spine") : null;
      if (!button) return;
      event.preventDefault();
      var address = button.getAttribute("data-datum-address");
      if (address && typeof window.__MYCITE_V2_OPEN_DATUM === "function") {
        window.__MYCITE_V2_OPEN_DATUM({ address: address });
      }
    });
  }

  // The export preview: the exact rows that would leave, and the count that says whether
  // they are all of them. Deliberately plain — this is the "is this the right set?"
  // question, and anything decorative here competes with the number that matters.
  function renderExportPreview(payload) {
    payload = payload || {};
    if (payload.reason) {
      return renderEmpty({reason: payload.reason});
    }
    var columns = asList(payload.columns);
    var rows = asList(payload.rows);
    var head = columns.map(function (c) {
      return '<th scope="col"><span class="v2-viewscope__field">' + esc(c) + "</span></th>";
    }).join("");
    var body = rows.map(function (r) {
      return "<tr>" + columns.map(function (c) {
        return "<td>" + esc(r && r[c] != null ? r[c] : "") + "</td>";
      }).join("") + "</tr>";
    }).join("");
    var matched = Number(payload.matched || 0);
    var shown = rows.length;
    // Said in the preview as well as in the headers of the file itself: a truncated
    // export and a complete one are the same thing once open in a spreadsheet.
    var scale = shown === matched
      ? matched + " row" + (matched === 1 ? "" : "s") + " — all of them"
      : "showing " + shown + " of " + matched + " matching rows";
    var params = payload.download_params || {};
    var query = Object.keys(params).map(function (k) {
      return encodeURIComponent(k) + "=" + encodeURIComponent(params[k] == null ? "" : params[k]);
    }).join("&");
    return (
      '<article class="v2-viewscope v2-viewscope--export">' +
      '<div class="v2-viewscope__body">' +
      '<header class="v2-viewscope__head">' +
      '<span class="v2-viewscope__archetype">' + esc(payload.archetype || "") + "</span>" +
      '<span class="v2-viewscope__doc">' + esc(payload.document || "") + "</span>" +
      '<span class="v2-viewscope__count">' + esc(scale) + "</span>" +
      (payload.filter_text
        ? '<p class="v2-viewscope__note">filter <code>' + esc(payload.filter_text) + "</code></p>"
        : "") +
      "</header>" +
      (rows.length
        ? '<div class="v2-viewscope__tableWrap"><table class="v2-viewscope__table">' +
          "<thead><tr>" + head + "</tr></thead><tbody>" + body + "</tbody></table></div>"
        : '<p class="v2-viewscope__note">Nothing matches — nothing would leave.</p>') +
      (rows.length && payload.download_route
        ? '<p class="v2-viewscope__note"><a class="v2-viewscope__take" download href="' +
          esc(payload.download_route) + "?" + esc(query) + '">Take these ' + shown +
          " rows as CSV</a></p>"
        : "") +
      "</div></article>"
    );
  }

  window.__MYCITE_V2_CONTAINER_RENDERERS = window.__MYCITE_V2_CONTAINER_RENDERERS || {};
  window.__MYCITE_V2_CONTAINER_RENDERERS.export_preview = function (payload, content) {
    if (!content) return;
    content.innerHTML = renderExportPreview(payload || {});
  };
  window.__MYCITE_V2_CONTAINER_RENDERERS.viewscope_slot_grid = function (payload, content) {
    mount(payload, content); bindSpine(content); bindEditing(payload, content);
    bindActs(payload, content);
  };
  window.__MYCITE_V2_CONTAINER_RENDERERS.viewscope_record_line = function (payload, content) {
    mount(payload, content); bindSpine(content);
  };
  window.__MYCITE_V2_CONTAINER_RENDERERS.viewscope_tree = function (payload, content) {
    mount(payload, content); bindSpine(content); bindTree(content); bindTrail(content);
  };
  // No spine: a glyph has no field to open, and a control that opens nothing teaches
  // nothing. The raw tab is still one click away and shows every row.
  window.__MYCITE_V2_CONTAINER_RENDERERS.viewscope_glyph_canvas = function (payload, content) {
    mount(payload, content);
  };
  // An act posts the SUBJECT — sandbox, instance, document, address — to the act's own
  // door, shows the door's sentence in the note line, and asks the shell to re-read:
  // the row the act wrote may have MOVED (the address is the arity), so the payload in
  // hand is stale the moment the write lands.
  function bindActs(payload, content) {
    if (!content) return;
    var root = content.querySelector("[data-vs-address]");
    if (!root) return;
    var acts = asList(payload.acts);
    Array.prototype.forEach.call(content.querySelectorAll("[data-vs-act]"), function (button) {
      button.addEventListener("click", function () {
        var act = acts[Number(button.getAttribute("data-vs-act"))] || {};
        if (!asText(act.route)) return;
        if (asText(act.confirm) && !window.confirm(asText(act.confirm))) return;
        var note = content.querySelector("[data-vs-note]");
        button.disabled = true;
        if (note) note.textContent = asText(act.label) + "…";
        fetch(asText(act.route), {
          method: "POST",
          credentials: "same-origin",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            action: asText(act.action),
            sandbox_id: root.getAttribute("data-vs-sandbox"),
            msn_id: String(window.__MYCITE_V2_ACTIVE_INSTANCE_MSN || ""),
            document: root.getAttribute("data-vs-document"),
            datum_address: root.getAttribute("data-vs-address"),
          }),
        })
          .then(function (response) { return response.json().catch(function () { return null; }); })
          .then(function (body) {
            button.disabled = false;
            if (!body || body.ok !== true) {
              var message = (body && body.error && (body.error.message || body.error)) || "refused";
              if (note) note.textContent = String(message);
              return;
            }
            if (note) note.textContent = asText(body.message) || "done";
            if (window.PortalShellCore && typeof window.PortalShellCore.refetchOverlayPanels === "function") {
              window.PortalShellCore.refetchOverlayPanels({});
            }
          })
          .catch(function (error) {
            button.disabled = false;
            if (note) note.textContent = String(error);
          });
      });
    });
  }

  // Editing is bound, not inlined: the buttons are re-created on every render, so the
  // handlers are attached after each one rather than surviving it.
  function bindEditing(payload, content) {
    if (!content) return;
    var root = content.querySelector("[data-vs-address]");
    if (!root) return;

    function repaint(editing) {
      content.innerHTML = renderInto(payload, editing);
      bindSpine(content);
      bindEditing(payload, content);
      bindActs(payload, content);
    }

    var edit = content.querySelector("[data-vs-edit]");
    if (edit) edit.addEventListener("click", function () { repaint(true); });
    var cancel = content.querySelector("[data-vs-cancel]");
    if (cancel) cancel.addEventListener("click", function () { repaint(false); });

    var save = content.querySelector("[data-vs-save]");
    if (!save) return;
    save.addEventListener("click", function () {
      var note = content.querySelector("[data-vs-note]");
      var fields = {};
      Array.prototype.forEach.call(
        content.querySelectorAll("[data-vs-field]"),
        function (input) { fields[input.getAttribute("data-vs-field")] = input.value; }
      );
      save.disabled = true;
      if (note) note.textContent = "saving...";
      fetch("/portal/api/v2/viewscope/save_viewscope_row", {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          sandbox_id: root.getAttribute("data-vs-sandbox"),
          // Which instance's sandbox — see the note in the editable table's post().
          msn_id: String(window.__MYCITE_V2_ACTIVE_INSTANCE_MSN || ""),
          document: root.getAttribute("data-vs-document"),
          datum_address: root.getAttribute("data-vs-address"),
          fields: fields,
        }),
      })
        .then(function (response) { return response.json().catch(function () { return null; }); })
        .then(function (body) {
          save.disabled = false;
          if (!body || body.ok !== true) {
            // The server's reason, verbatim. It names the field and the encoding it
            // refused, which a generic "save failed" would throw away.
            var message = (body && body.error && (body.error.message || body.error)) || "save failed";
            if (note) note.textContent = String(message);
            return;
          }
          var changed = asList(body.changed);
          if (note) {
            note.textContent = changed.length
              ? "saved " + changed.join(", ")
              : (body.note || "no change");
          }
          // A saved row's document has a NEW id — documents are content-addressed, so the
          // payload in hand is stale the moment the write lands. Ask the shell to re-read
          // rather than patching values in place and reporting a state nothing confirmed.
          //
          // `refetchOverlayPanels` is the facade's re-read; there is no `reloadSurface`, and
          // calling one would have been a silent no-op that looked like a working save.
          var core = window.PortalShellCore;
          if (core && typeof core.refetchOverlayPanels === "function") {
            core.refetchOverlayPanels({});
          }
        })
        .catch(function () {
          save.disabled = false;
          if (note) note.textContent = "save failed";
        });
    });
  }

  window.__MYCITE_V2_VIEWSCOPE = { render: renderInto, primitives: Object.keys(PRIMITIVES) };
})();
