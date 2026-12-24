/**
 * The Network Browser — a browser of msn_id nodes.
 *
 * Three panes: regions to navigate, nodes to select, and the selected node's
 * msn_profile. The addressing space is the msn tree, not a URL: selecting a
 * region or a node is a shell request carrying `region=` / `node=`, and the
 * runtime hands back the canonical URL.
 *
 * Visiting a node's website opens it in an overlay with NO address bar. That is
 * the convention's rule and not a stylistic choice: navigation is msn_id-based,
 * so a URL is a dead end that exits back to the browser. Many sites refuse to be
 * framed; when that happens the overlay says so and offers the direct open,
 * because a permanently blank frame would be a worse lie than a notice.
 */
(function () {
  var SURFACE_ID = "network.browser";

  function escapeHtml(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function asText(value) {
    return value == null ? "" : String(value).trim();
  }

  function toolSurfaceAdapter() {
    return window.PortalToolSurfaceAdapter || {};
  }

  function request(ctx, payload, overrides) {
    var base = {};
    if (asText(payload.mode)) base.mode = asText(payload.mode);
    if (asText(payload.selected_region)) base.region = asText(payload.selected_region);
    if (asText(payload.selected_node)) base.node = asText(payload.selected_node);
    return toolSurfaceAdapter().buildDirectSurfaceRequest(ctx, {
      defaultSurfaceId: SURFACE_ID,
      baseQuery: base,
      overrides: overrides,
    });
  }

  function externalUrl(node) {
    var host = asText(node.website) || asText(node.dns);
    if (!host) return "";
    return /^https?:\/\//i.test(host) ? host : "https://" + host;
  }

  // ----------------------------------------------------------------- panes --

  function renderModeBar(payload) {
    var mode = asText(payload.mode);
    var modes = payload.available_modes || [];
    return (
      '<div class="v2-browser__modebar">' +
      '<span class="v2-browser__modelabel">Engine</span>' +
      modes
        .map(function (candidate) {
          var active = candidate === mode;
          return (
            '<button type="button" class="v2-browser__mode' +
            (active ? " is-active" : "") +
            '" data-browser-mode="' +
            escapeHtml(candidate) +
            '"' +
            (active ? " aria-current=\"true\"" : "") +
            ">" +
            escapeHtml(candidate) +
            "</button>"
          );
        })
        .join("") +
      '<span class="v2-browser__why">' +
      escapeHtml(payload.mode_reason || "") +
      "</span></div>"
    );
  }

  function renderRegions(payload) {
    var regions = payload.regions || [];
    var selected = asText(payload.selected_region);
    if (!regions.length) {
      return (
        '<aside class="v2-browser__regions"><h3>Regions</h3>' +
        "<p>No region is named in this registry.</p></aside>"
      );
    }
    var counties = regions.filter(function (r) { return !r.parent; });
    var byParent = {};
    regions.forEach(function (r) {
      if (!r.parent) return;
      (byParent[r.parent] = byParent[r.parent] || []).push(r);
    });

    function entry(region, isChild) {
      var active = region.node === selected;
      // The jurisdiction that governs the area, when one is registered. Blank
      // is a real state — the gazetteer names many areas no entity governs —
      // so it renders as absence rather than as an em-dash placeholder.
      var governed = asText(region.jurisdiction_type);
      return (
        '<li class="v2-browser__region' +
        (isChild ? " is-child" : "") +
        (active ? " is-active" : "") +
        '"><button type="button" data-browser-region="' +
        escapeHtml(region.node) +
        '"><span class="v2-browser__regionName">' +
        escapeHtml(region.label || region.node) +
        "</span>" +
        (governed ? '<span class="v2-browser__regionKind">' + escapeHtml(governed) + "</span>" : "") +
        '<span class="v2-browser__regionCount">' +
        escapeHtml(String(region.node_count || 0)) +
        "</span></button></li>"
      );
    }

    var body = counties
      .map(function (county) {
        var children = (byParent[county.node] || []).slice().sort(function (a, b) {
          return (b.node_count || 0) - (a.node_count || 0);
        });
        return (
          entry(county, false) +
          children
            .map(function (child) { return entry(child, true); })
            .join("")
        );
      })
      .join("");

    return (
      '<aside class="v2-browser__regions"><h3>Regions</h3>' +
      (selected
        ? '<button type="button" class="v2-browser__clear" data-browser-region="">Show every region</button>'
        : "") +
      '<ul class="v2-browser__regionList">' +
      body +
      "</ul></aside>"
    );
  }

  function renderNodes(payload) {
    var nodes = payload.nodes || [];
    var selected = asText(payload.selected_node);
    var rows = nodes
      .map(function (node) {
        var kind = asText(node.entity_kind_label);
        var profiles = (node.ag_profiles || []).join(", ");
        return (
          '<li class="v2-browser__node' +
          (node.msn_id === selected ? " is-active" : "") +
          '"><button type="button" data-browser-node="' +
          escapeHtml(node.msn_id) +
          '"><span class="v2-browser__nodeTitle">' +
          escapeHtml(node.title || node.msn_id) +
          "</span>" +
          '<span class="v2-browser__nodeMeta">' +
          (kind ? '<em class="v2-browser__kind v2-browser__kind--' + escapeHtml(kind) + '">' + escapeHtml(kind) + "</em>" : "") +
          (node.region ? "<span>" + escapeHtml(node.region) + "</span>" : "") +
          (profiles ? "<span>" + escapeHtml(profiles) + "</span>" : "") +
          "</span></button></li>"
        );
      })
      .join("");
    return (
      '<section class="v2-browser__nodes"><h3>Nodes ' +
      '<small>' +
      escapeHtml(String(payload.node_count || 0)) +
      " of " +
      escapeHtml(String(payload.total_node_count || 0)) +
      "</small></h3>" +
      '<input type="search" class="v2-browser__filter" data-browser-filter placeholder="Filter by name, kind, region or msn_id" />' +
      '<ul class="v2-browser__nodeList">' +
      (rows || "<li class=\"v2-browser__empty\">No node here.</li>") +
      "</ul></section>"
    );
  }

  function renderProfileSection(section) {
    var rows = (section.rows || [])
      .map(function (row) {
        var fields = (row.fields || [])
          .map(function (f) {
            return (
              "<dt>" +
              escapeHtml(f.field || f.marker || "") +
              "</dt><dd>" +
              escapeHtml(f.value || "") +
              "</dd>"
            );
          })
          .join("");
        return (
          '<div class="v2-browser__profileRow"><h5>' +
          escapeHtml(row.label || row.datum_address || "") +
          '<small>' +
          escapeHtml(row.datum_address || "") +
          "</small></h5>" +
          (fields ? '<dl class="v2-surface-dl">' + fields + "</dl>" : "") +
          "</div>"
        );
      })
      .join("");
    return (
      '<section class="v2-card v2-browser__profileSection"><h4>' +
      escapeHtml(section.document || "") +
      '<small>' +
      escapeHtml(window.MyCiteDisplay.countOf(section.row_count, "row")) +
      "</small></h4>" +
      rows +
      "</section>"
    );
  }

  function renderProfile(payload) {
    var profile = payload.profile || {};
    if (!asText(payload.selected_node) || !asText(profile.msn_id)) {
      return (
        '<section class="v2-browser__profile"><h3>Profile</h3>' +
        "<p>Select a node to load its msn_profile — the contact card the registry " +
        "holds, plus every registrar document that carries a row for it.</p></section>"
      );
    }
    var node = null;
    (payload.nodes || []).forEach(function (candidate) {
      if (candidate.msn_id === profile.msn_id) node = candidate;
    });
    // The geospatial profile, shown as an aspect of this one. Every rung is a segment of the
    // msn, so this is a reading of the identifier rather than a second copy of the address.
    function renderPlace(p) {
      var rows = (p.place || []).map(function (lv) {
        return '<tr><td class="v2-place__band">' + escapeHtml(lv.band) + "</td>" +
          "<td>" + escapeHtml(lv.label) + "</td>" +
          '<td class="mono v2-place__node">' + escapeHtml(lv.node) + "</td>" +
          '<td class="v2-place__outline">' + (lv.has_polygon ? "outline" : "") + "</td></tr>";
      }).join("");
      if (!rows) return "";
      return '<section class="v2-card v2-place"><h4>Place</h4>' +
        '<table class="v2-place__table"><tbody>' + rows + "</tbody></table></section>";
    }
    // The reciprocal, on a region node: selecting an outline has to lead somewhere, and where
    // it leads is the entities standing on that ground.
    function renderContains(p) {
      var items = p.contains || [];
      if (!items.length) return "";
      return '<section class="v2-card v2-place"><h4>Within this region · ' + items.length +
        "</h4><ul class=\"v2-place__list\">" + items.map(function (c) {
          return '<li><button type="button" class="v2-place__link" data-browser-node="' +
            escapeHtml(c.msn_id) + '">' + escapeHtml(c.title || c.msn_id) + "</button>" +
            '<span class="v2-place__kind">' + escapeHtml(c.entity_kind || "") + "</span></li>";
        }).join("") + "</ul></section>";
    }
    var url = node ? externalUrl(node) : "";
    var identity = (profile.identity || [])
      .map(function (item) {
        return "<dt>" + escapeHtml(item.label) + "</dt><dd>" + escapeHtml(item.value) + "</dd>";
      })
      .join("");
    var sections = (profile.sections || []).map(renderProfileSection).join("");
    return (
      '<section class="v2-browser__profile"><h3>' +
      escapeHtml(profile.title || profile.msn_id) +
      "</h3>" +
      renderPlace(profile) +
      renderContains(profile) +
      '<section class="v2-card"><h4>Card</h4><dl class="v2-surface-dl">' +
      identity +
      "</dl>" +
      (url
        ? '<button type="button" class="v2-browser__visit" data-browser-visit="' +
          escapeHtml(url) +
          '" data-browser-visit-title="' +
          escapeHtml(profile.title || profile.msn_id) +
          '">Visit site</button>'
        : "") +
      "</section>" +
      (sections ||
        '<section class="v2-card"><p>No registrar document carries a row for this node ' +
          "beyond its card. That is the gap a per-node profile document fills.</p></section>") +
      "</section>"
    );
  }

  // --------------------------------------------------------------- overlay --

  function closeOverlay() {
    var existing = document.getElementById("portalBrowserSiteOverlay");
    if (existing && existing.parentNode) existing.parentNode.removeChild(existing);
    document.removeEventListener("keydown", onOverlayKey);
  }

  function onOverlayKey(event) {
    if (event.key === "Escape") closeOverlay();
  }

  function openOverlay(url, title) {
    closeOverlay();
    var overlay = document.createElement("div");
    overlay.id = "portalBrowserSiteOverlay";
    overlay.className = "v2-browserOverlay";
    overlay.innerHTML =
      '<div class="v2-browserOverlay__frame">' +
      '<header class="v2-browserOverlay__bar">' +
      '<span class="v2-browserOverlay__title">' +
      escapeHtml(title || "") +
      "</span>" +
      '<button type="button" class="v2-browserOverlay__exit" data-browser-overlay-exit>Back to the browser</button>' +
      "</header>" +
      '<div class="v2-browserOverlay__body">' +
      '<iframe class="v2-browserOverlay__site" title="' +
      escapeHtml(title || "site") +
      '" src="' +
      escapeHtml(url) +
      '" referrerpolicy="no-referrer" sandbox="allow-scripts allow-same-origin allow-forms allow-popups"></iframe>' +
      '<p class="v2-browserOverlay__refused" data-browser-overlay-refused hidden>' +
      "This site refuses to be framed, so it cannot be shown here. " +
      '<a href="' +
      escapeHtml(url) +
      '" target="_blank" rel="noreferrer noopener">Open it directly</a> — that leaves the browser, ' +
      "and a URL is a dead end: come back here to keep navigating by msn_id." +
      "</p>" +
      "</div></div>";
    document.body.appendChild(overlay);
    document.addEventListener("keydown", onOverlayKey);

    var frame = overlay.querySelector("iframe");
    var refused = overlay.querySelector("[data-browser-overlay-refused]");
    var loaded = false;
    if (frame) {
      frame.addEventListener("load", function () { loaded = true; });
    }
    // A framing refusal is not observable cross-origin: the browser blocks the
    // load and no error event fires. Time-boxing it is the only honest signal
    // available, so the notice appears only when nothing ever loaded.
    window.setTimeout(function () {
      if (!loaded && refused) {
        refused.hidden = false;
        if (frame) frame.style.display = "none";
      }
    }, 2500);

    var exit = overlay.querySelector("[data-browser-overlay-exit]");
    if (exit) exit.addEventListener("click", closeOverlay);
    overlay.addEventListener("click", function (event) {
      if (event.target === overlay) closeOverlay();
    });
  }

  // ----------------------------------------------------------------- wire ---

  function bind(ctx, target, payload) {
    function go(overrides) {
      ctx.loadShell(request(ctx, payload, overrides));
    }

    Array.prototype.forEach.call(
      target.querySelectorAll("[data-browser-mode]"),
      function (button) {
        button.addEventListener("click", function () {
          go({ mode: button.getAttribute("data-browser-mode") || "" });
        });
      }
    );
    Array.prototype.forEach.call(
      target.querySelectorAll("[data-browser-region]"),
      function (button) {
        button.addEventListener("click", function () {
          // Changing region clears the selected node: a node that is not in the
          // region you just opened would leave the profile pane describing
          // something the node list no longer shows.
          go({ region: button.getAttribute("data-browser-region") || "", node: "" });
        });
      }
    );
    Array.prototype.forEach.call(
      target.querySelectorAll("[data-browser-node]"),
      function (button) {
        button.addEventListener("click", function () {
          go({ node: button.getAttribute("data-browser-node") || "" });
        });
      }
    );
    Array.prototype.forEach.call(
      target.querySelectorAll("[data-browser-visit]"),
      function (button) {
        button.addEventListener("click", function () {
          openOverlay(
            button.getAttribute("data-browser-visit") || "",
            button.getAttribute("data-browser-visit-title") || ""
          );
        });
      }
    );

    // Client-side filter. Deliberately not a shell round-trip: the whole node
    // list is already in the payload, and a request per keystroke would make
    // typing feel like navigation.
    var filter = target.querySelector("[data-browser-filter]");
    if (filter) {
      filter.addEventListener("input", function () {
        var query = filter.value.trim().toLowerCase();
        Array.prototype.forEach.call(
          target.querySelectorAll(".v2-browser__node"),
          function (item) {
            item.hidden = !!query && item.textContent.toLowerCase().indexOf(query) === -1;
          }
        );
      });
    }
  }

  function renderNotes(notes) {
    if (!notes || !notes.length) return "";
    return (
      '<section class="v2-card v2-browser__notes"><h3>Notes</h3><ul>' +
      notes
        .map(function (note) { return "<li>" + escapeHtml(note) + "</li>"; })
        .join("") +
      "</ul></section>"
    );
  }

  function renderCards(cards) {
    if (!cards || !cards.length) return "";
    return (
      '<div class="v2-card-grid">' +
      cards
        .map(function (card) {
          return (
            '<article class="v2-card"><h3>' +
            escapeHtml(card.label || "") +
            "</h3><p>" +
            escapeHtml(card.value || "—") +
            "</p></article>"
          );
        })
        .join("") +
      "</div>"
    );
  }

  window.PortalNetworkBrowserRenderer = {
    render: function (ctx, target, surfacePayload) {
      var payload = surfacePayload || (ctx && ctx.region && ctx.region.surface_payload) || {};
      var node = target || (ctx && ctx.target);
      if (!node) return;
      // The module's chrome OUTSIDE .v2-browser: three icons that are a fact about the
      // NETWORK MODULE rather than about this pane, drawn by the shared renderer so the
      // module cannot describe itself two ways. This page is the gear's destination
      // (2026-08-17) and without the chrome it is a page with no way back to the map.
      // It carried a `section_nav` here for one day; the tab row went with the map.
      var shared = window.PortalShellWorkbenchRenderer;
      var sectionNav =
        shared && typeof shared.renderNetworkChrome === "function"
          ? shared.renderNetworkChrome(payload.chrome)
          : "";
      node.innerHTML =
        '<div class="v2-netshell v2-netshell--page">' + sectionNav +
        '<div class="v2-netshell__page">' +
        '<div class="v2-browser">' +
        renderModeBar(payload) +
        renderCards(payload.cards) +
        renderNotes(payload.notes) +
        '<div class="v2-browser__panes">' +
        renderRegions(payload) +
        renderNodes(payload) +
        renderProfile(payload) +
        "</div></div></div></div>";
      bind(ctx, node, payload);
    },
  };

  if (typeof window.__MYCITE_V2_REGISTER_SHELL_MODULE === "function") {
    window.__MYCITE_V2_REGISTER_SHELL_MODULE("network_browser");
  }
})();
