(function () {
  "use strict";
  // The channel viewer: what a channel session draws, and the domain graph. DEFERRED
  // module — the overlay dispatcher lazy-loads it the first time a channel payload (or a
  // face that draws a graph) arrives, so it costs the initial shell nothing. Vendored to
  // micyte.com byte for byte under a header line (site-core and js/channel-viewer.js).
  //
  // It publishes four things:
  //   PortalChannelRenderers.render       the `channel_session` container: a tabbed session
  //                                       over a hosted channel's sandbox. The classed
  //                                       channels (SUPPLY / DEMAND, below), the declared
  //                                       tab kinds (members, classes, places, soon, taxa) and
  //                                       the record-table session. A taxa tab is drawn by
  //                                       the Almanac's browser (MicyteAlmanac), a module of
  //                                       its own that this loads when the tab is drawn.
  //   PortalChannelRenderers.projection   the demand view's projection reader, without a
  //                                       DOM, for the parity harness.
  //   PortalChannelRenderers.services     what a search finds and how a member's services
  //                                       read (its endings under their kind), without a DOM.
  //   PortalDomainGraph.draw              the domain graph: the workbench's local-domain
  //                                       faces and a channel's class tree both draw with it.
  //   PortalDomainGraph.fit               its layout, without a DOM: rows and a frame width
  //                                       in, places, arrows and links out (the property test).
  //
  // The demand view is the lot histogram: for one day and one product, every
  // LOT is its own mark — average price on the x axis, bar height by quantity,
  // with the low–high spread drawn as a whisker under it. Lots are never
  // merged here for the same reason the ingest never merged them: the spread
  // across same-day lots IS the information.
  //
  // Money arrives as integer cents and is formatted here, at the edge.

  function asText(value) {
    return value == null ? "" : String(value);
  }

  function fmtCents(cents) {
    var n = Number(cents);
    if (!isFinite(n)) return "";
    var sign = n < 0 ? "-" : "";
    n = Math.abs(Math.round(n));
    return sign + "$" + Math.floor(n / 100) + "." + ("0" + (n % 100)).slice(-2);
  }

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text != null) node.textContent = text;
    return node;
  }

  function svgEl(tag) {
    return document.createElementNS("http://www.w3.org/2000/svg", tag);
  }

  // ---- demand chart -------------------------------------------------------

  function renderProductChart(entry) {
    var lots = entry.lots || [];
    var wrap = el("div", "channel-demand__product");
    var head = el("div", "channel-demand__productHead");
    head.appendChild(el("strong", "", entry.product));
    if (entry.aligned === false) {
      // Not a failure to display — a statement. This entry never resolved to a
      // product, so it is shown under the report's own wording and labelled.
      head.appendChild(el("span", "channel-demand__tag", "unaligned"));
    } else if (entry.taxon) {
      head.appendChild(el("span", "channel-demand__taxon", entry.taxon));
    }
    var prices = [];
    var maxQty = 0;
    lots.forEach(function (lot) {
      prices.push(Number(lot.low_cents), Number(lot.high_cents), Number(lot.average_cents));
      var q = parseFloat(lot.quantity);
      if (isFinite(q) && q > maxQty) maxQty = q;
    });
    var lo = Math.min.apply(null, prices);
    var hi = Math.max.apply(null, prices);
    head.appendChild(el("small", "", lots.length + " lot" + (lots.length === 1 ? "" : "s") +
      " · " + fmtCents(lo) + "–" + fmtCents(hi)));
    wrap.appendChild(head);

    var W = 560, H = 120, PAD = 10, BASE = H - 22;
    var svg = svgEl("svg");
    svg.setAttribute("viewBox", "0 0 " + W + " " + H);
    svg.setAttribute("class", "channel-demand__chart");
    var span = Math.max(hi - lo, 1);
    function x(cents) {
      return PAD + ((Number(cents) - lo) / span) * (W - 2 * PAD);
    }
    lots.forEach(function (lot) {
      var q = parseFloat(lot.quantity);
      var h = maxQty > 0 && isFinite(q) ? Math.max(3, (q / maxQty) * (BASE - 14)) : 3;
      var cx = x(lot.average_cents);
      // low–high whisker under the baseline: the lot's price spread.
      var whisker = svgEl("line");
      whisker.setAttribute("x1", x(lot.low_cents));
      whisker.setAttribute("x2", x(lot.high_cents));
      whisker.setAttribute("y1", BASE + 6);
      whisker.setAttribute("y2", BASE + 6);
      whisker.setAttribute("class", "channel-demand__whisker");
      svg.appendChild(whisker);
      var bar = svgEl("rect");
      bar.setAttribute("x", cx - 3);
      bar.setAttribute("y", BASE - h);
      bar.setAttribute("width", 6);
      bar.setAttribute("height", h);
      bar.setAttribute("class", "channel-demand__bar");
      var tip = svgEl("title");
      tip.textContent = entry.product + " · " + asText(lot.size) + " · qty " +
        asText(lot.quantity) + " · " + fmtCents(lot.low_cents) + "–" +
        fmtCents(lot.high_cents) + " (avg " + fmtCents(lot.average_cents) + ")";
      bar.appendChild(tip);
      svg.appendChild(bar);
    });
    var axis = svgEl("line");
    axis.setAttribute("x1", PAD);
    axis.setAttribute("x2", W - PAD);
    axis.setAttribute("y1", BASE);
    axis.setAttribute("y2", BASE);
    axis.setAttribute("class", "channel-demand__axis");
    svg.appendChild(axis);
    var loLabel = svgEl("text");
    loLabel.setAttribute("x", PAD);
    loLabel.setAttribute("y", H - 2);
    loLabel.setAttribute("class", "channel-demand__axisLabel");
    loLabel.textContent = fmtCents(lo);
    svg.appendChild(loLabel);
    var hiLabel = svgEl("text");
    hiLabel.setAttribute("x", W - PAD);
    hiLabel.setAttribute("y", H - 2);
    hiLabel.setAttribute("text-anchor", "end");
    hiLabel.setAttribute("class", "channel-demand__axisLabel");
    hiLabel.textContent = fmtCents(hi);
    svg.appendChild(hiLabel);
    wrap.appendChild(svg);

    var table = el("table", "channel-demand__lots");
    var thead = el("thead");
    var hrow = el("tr");
    ["size", "quantity", "low", "high", "average"].forEach(function (label) {
      hrow.appendChild(el("th", "", label));
    });
    thead.appendChild(hrow);
    table.appendChild(thead);
    var tbody = el("tbody");
    lots.forEach(function (lot) {
      var row = el("tr");
      row.appendChild(el("td", "", asText(lot.size)));
      row.appendChild(el("td", "", asText(lot.quantity)));
      row.appendChild(el("td", "", fmtCents(lot.low_cents)));
      row.appendChild(el("td", "", fmtCents(lot.high_cents)));
      row.appendChild(el("td", "", fmtCents(lot.average_cents)));
      tbody.appendChild(row);
    });
    table.appendChild(tbody);
    wrap.appendChild(table);
    return wrap;
  }

  function renderDemand(payload, node, refetch) {
    var demand = payload.demand || {};
    var controls = el("div", "channel-demand__controls");

    // Market first: the day and product lists below belong to ONE market, and
    // two of the markets in this channel are the same auction seen by two
    // publishers. Reading them together would double-count a sale, so the
    // channel serves one at a time and this is where you change which.
    var markets = demand.markets || [];
    if (markets.length > 1) {
      var marketLabel = el("label", "channel-demand__control");
      marketLabel.appendChild(el("span", "", "Market"));
      var marketSelect = el("select");
      markets.forEach(function (m) {
        var opt = el("option", "", asText(m.label) + " (" + m.entries + ")");
        opt.value = asText(m.source_key);
        if (opt.value === demand.market) opt.selected = true;
        marketSelect.appendChild(opt);
      });
      marketSelect.addEventListener("change", function () {
        refetch({ market: marketSelect.value, day: "", product: "" });
      });
      marketLabel.appendChild(marketSelect);
      controls.appendChild(marketLabel);
    }

    var dayLabel = el("label", "channel-demand__control");
    dayLabel.appendChild(el("span", "", "Auction day"));
    var daySelect = el("select");
    (demand.days || []).forEach(function (day) {
      var opt = el("option", "", day);
      opt.value = day;
      if (day === demand.day) opt.selected = true;
      daySelect.appendChild(opt);
    });
    daySelect.addEventListener("change", function () {
      refetch({ market: demand.market || "", day: daySelect.value, product: "" });
    });
    dayLabel.appendChild(daySelect);
    controls.appendChild(dayLabel);

    var productLabel = el("label", "channel-demand__control");
    productLabel.appendChild(el("span", "", "Product"));
    var productSelect = el("select");
    var allOpt = el("option", "", "All products");
    allOpt.value = "";
    productSelect.appendChild(allOpt);
    (demand.product_names || []).forEach(function (name) {
      var opt = el("option", "", name);
      opt.value = name;
      if (name === demand.product_filter) opt.selected = true;
      productSelect.appendChild(opt);
    });
    productSelect.addEventListener("change", function () {
      refetch({ market: demand.market || "", day: demand.day || "",
                product: productSelect.value });
    });
    productLabel.appendChild(productSelect);
    controls.appendChild(productLabel);

    node.appendChild(controls);
    var products = demand.products || [];
    if (!products.length) {
      node.appendChild(el("p", "channel-session__empty",
        "No lots on " + (demand.day || "this day") + "."));
      return;
    }

    /* Rendered in pages rather than all at once.
       "All products" on a busy auction day is ~40 charts, and drawing them in one pass
       produced a 13,335px mount on micyte.com: a single unbroken scroll of small
       multiples with no way to tell how far in you were. Each chart is an SVG built
       element by element, so the cost is real work, not just height. The reader gets a
       first page immediately and the rest as they reach for it -- by scrolling, if
       IntersectionObserver is available, and by pressing the button if it is not. The
       button is always present and always works; the observer only saves the press. */
    var PAGE = 8;
    var shown = 0;
    var more = el("button", "channel-demand__more");
    more.type = "button";

    function renderPage() {
      var upto = Math.min(shown + PAGE, products.length);
      for (; shown < upto; shown++) node.insertBefore(renderProductChart(products[shown]), more);
      var left = products.length - shown;
      if (left <= 0) {
        more.remove();
        if (io) io.disconnect();
        return;
      }
      more.textContent = "Show " + Math.min(PAGE, left) + " more (" + left + " remaining)";
    }

    node.appendChild(more);
    more.addEventListener("click", renderPage);
    var io = null;
    if (typeof IntersectionObserver === "function") {
      io = new IntersectionObserver(function (entries) {
        if (entries.some(function (e) { return e.isIntersecting; })) renderPage();
      }, { rootMargin: "400px" });
      io.observe(more);
    }
    renderPage();
  }

  // ---- profiles (AgNet's producers, hubs and consumers) --------------------
  //
  // One document holds every profile, typed by the registrar's ag_profile branch
  // (producer / hub / consumer and the rest), and each says only what the channel adds:
  // the name, website and region on a card are the registrar's. The interface does not
  // vary by who is looking, so the payload carries every profile and everything below
  // filters in place: a type chip, a type, live or still, and a search narrow the map
  // and the list together, and nothing is fetched.

  function groupClass(group) {
    var known = ["producer", "hub", "consumer", "seed_supplier", "organization",
      "administrative_sponsor"];
    return "channel-profiles__swatch--" + (known.indexOf(group) >= 0 ? group : "other");
  }

  function safeSite(website) {
    var text = asText(website).trim().replace(/^https?:\/\//i, "").replace(/\/+$/, "");
    // A host and an optional path, nothing else: a cell is data, never a scheme.
    return /^[a-z0-9.-]+\.[a-z]{2,}(\/[A-Za-z0-9._~\/-]*)?$/i.test(text) ? text : "";
  }

  function placeName(value) {
    // The registrar's place slugs (`summit_county`) as a reader says them.
    return asText(value).replace(/_/g, " ").replace(/\b([a-z])/g, function (m) {
      return m.toUpperCase();
    });
  }

  function profileText(entry) {
    var owners = (entry.owners || []).map(function (o) { return asText(o.title); });
    return [entry.title, entry.type, entry.group, entry.region, entry.county, entry.website]
      .concat(owners).join(" ").toLowerCase().replace(/_/g, " ");
  }

  function renderProfileCard(entry, label) {
    var card = el("li", "channel-profiles__card");
    card.setAttribute("data-profile-msn", asText(entry.msn_id));
    var head = el("div", "channel-profiles__cardHead");
    var swatch = el("span", "channel-profiles__swatch " + groupClass(entry.group));
    swatch.setAttribute("aria-hidden", "true");
    head.appendChild(swatch);
    head.appendChild(el("strong", "channel-profiles__name", asText(entry.title)));
    if (entry.reach === "live") head.appendChild(el("span", "channel-profiles__live", "Live"));
    card.appendChild(head);
    card.appendChild(el("p", "channel-profiles__type", label(entry.type)));
    var where = [entry.region, entry.county].filter(function (v, i, all) {
      return v && all.indexOf(v) === i;
    }).map(placeName).join(", ");
    if (where) card.appendChild(el("p", "channel-profiles__where", where));
    var site = safeSite(entry.website);
    if (site) {
      var link = el("a", "channel-profiles__site", site);
      link.href = "https://" + site;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      card.appendChild(link);
    }
    var owners = (entry.owners || []).map(function (o) { return asText(o.title); })
      .filter(function (t) { return t; });
    if (owners.length) card.appendChild(el("p", "channel-profiles__owners", "Owned by " + owners.join(", ")));
    if (entry.lon == null) card.appendChild(el("p", "channel-profiles__note", "No location on record"));
    return card;
  }

  function renderProfileMap(entries, onPick) {
    var located = entries.filter(function (e) { return e.lon != null && e.lat != null; });
    var wrap = el("figure", "channel-profiles__map");
    if (!located.length) {
      wrap.appendChild(el("p", "channel-session__empty", "No profile here has a location."));
      return { node: wrap, show: function () {} };
    }
    var minLon = Infinity, maxLon = -Infinity, minLat = Infinity, maxLat = -Infinity;
    located.forEach(function (e) {
      minLon = Math.min(minLon, e.lon); maxLon = Math.max(maxLon, e.lon);
      minLat = Math.min(minLat, e.lat); maxLat = Math.max(maxLat, e.lat);
    });
    // Equirectangular, with longitude shrunk by the latitude's cosine so a county keeps
    // its shape at Ohio's latitude; padded so a dot on the edge is not cut in half.
    var k = Math.cos(((minLat + maxLat) / 2) * Math.PI / 180) || 1;
    var spanX = Math.max((maxLon - minLon) * k, 0.02);
    var spanY = Math.max(maxLat - minLat, 0.02);
    var width = 1000;
    var height = Math.round(Math.min(Math.max(width * spanY / spanX, 360), 900));
    var pad = 28;
    var scale = Math.min((width - 2 * pad) / spanX, (height - 2 * pad) / spanY);
    var offX = (width - spanX * scale) / 2;
    var offY = (height - spanY * scale) / 2;
    var svg = svgEl("svg");
    svg.setAttribute("viewBox", "0 0 " + width + " " + height);
    svg.setAttribute("class", "channel-profiles__mapSvg");
    svg.setAttribute("role", "img");
    svg.setAttribute("aria-label", "Where the profiles are, coloured by type");
    var frame = svgEl("rect");
    frame.setAttribute("x", "0"); frame.setAttribute("y", "0");
    frame.setAttribute("width", String(width)); frame.setAttribute("height", String(height));
    frame.setAttribute("class", "channel-profiles__mapGround");
    svg.appendChild(frame);
    function place(lon, lat) {
      return [offX + (lon - minLon) * k * scale, offY + (maxLat - lat) * scale];
    }
    var dots = {};
    located.forEach(function (e) {
      var at = place(e.lon, e.lat);
      var dot = svgEl("circle");
      dot.setAttribute("cx", at[0].toFixed(1));
      dot.setAttribute("cy", at[1].toFixed(1));
      dot.setAttribute("data-px", e.reach === "live" ? "8" : "6");
      dot.setAttribute("r", dot.getAttribute("data-px"));
      dot.setAttribute("class", "channel-profiles__dot " + groupClass(e.group) +
        (e.reach === "live" ? " is-live" : ""));
      dot.setAttribute("tabindex", "0");
      dot.setAttribute("role", "button");
      dot.setAttribute("data-profile-msn", asText(e.msn_id));
      dot.setAttribute("aria-label", asText(e.title) + (e.reach === "live" ? ", live" : ""));
      var tip = svgEl("title");
      tip.textContent = asText(e.title) + (e.region ? " — " + placeName(e.region) : "");
      dot.appendChild(tip);
      dot.addEventListener("click", function () { onPick(e); });
      dot.addEventListener("keydown", function (ev) {
        if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); onPick(e); }
      });
      svg.appendChild(dot);
      (dots[asText(e.msn_id)] = dots[asText(e.msn_id)] || []).push(dot);
    });
    // Orientation without a basemap: each county is named at the middle of its own profiles,
    // from the registrar's place names the cards already carry. Drawn over the dots with a
    // halo, because the middle of a county's profiles is where they are densest; clicks
    // pass through to the dots beneath.
    var counties = {};
    located.forEach(function (e) {
      var name = asText(e.county || e.region);
      if (!name) return;
      var c = counties[name] = counties[name] || { lon: 0, lat: 0, n: 0 };
      c.lon += e.lon; c.lat += e.lat; c.n += 1;
    });
    Object.keys(counties).forEach(function (name) {
      var c = counties[name];
      var at = place(c.lon / c.n, c.lat / c.n);
      var text = svgEl("text");
      text.setAttribute("x", at[0].toFixed(1));
      text.setAttribute("y", at[1].toFixed(1));
      text.setAttribute("class", "channel-profiles__place");
      text.setAttribute("data-px", "12");
      text.setAttribute("text-anchor", "middle");
      text.textContent = placeName(name).replace(/ County$/, "");
      svg.appendChild(text);
    });
    wrap.appendChild(svg);
    // Sizes in PIXELS: a radius or a font size in viewBox units would shrink with the map,
    // and a dot on a phone would be two pixels across. Re-read whenever the map is resized.
    function sizeMarks() {
      // The drawing is letterboxed into the box (max-height caps it), so its scale is the
      // smaller of the two fits, not the width's.
      var box = svg.getBoundingClientRect();
      var fit = Math.min(box.width / width, box.height / height);
      var unit = fit > 0 ? 1 / fit : 1;
      Array.prototype.forEach.call(svg.querySelectorAll("[data-px]"), function (mark) {
        var px = Number(mark.getAttribute("data-px")) * unit;
        if (mark.tagName.toLowerCase() === "text") mark.setAttribute("font-size", px.toFixed(1));
        else mark.setAttribute("r", px.toFixed(1));
      });
    }
    sizeMarks();
    if (typeof ResizeObserver === "function") new ResizeObserver(sizeMarks).observe(svg);
    return {
      node: wrap,
      show: function (visible) {
        Object.keys(dots).forEach(function (msn) {
          dots[msn].forEach(function (dot) {
            dot.style.display = visible[msn] ? "" : "none";
          });
        });
      },
    };
  }

  function renderProfiles(payload, node) {
    var profiles = payload.profiles || {};
    var totals = profiles.totals || {};
    var groups = profiles.groups || [];
    var entries = profiles.profiles || [];
    var labels = {};
    groups.forEach(function (g) {
      labels[g.group] = asText(g.label);
      (g.types || []).forEach(function (t) { labels[t.type] = asText(t.label); });
    });
    function label(id) { return labels[id] || asText(id).replace(/_/g, " "); }

    node.appendChild(el("p", "channel-session__summary",
      "Producers, hubs and consumers on AgNet. A live profile belongs to a member whose own " +
      "instance keeps it; a still profile is the channel's record. Names, websites and " +
      "places come from the registrar."));
    node.appendChild(el("p", "channel-profiles__totals",
      asText(totals.profiles) + " profiles, " + asText(totals.live) + " live and " +
      asText(totals.still) + " still; " + asText(totals.located) + " on the map"));
    (profiles.missing_documents || []).length && node.appendChild(
      el("p", "channel-session__note",
        "This channel does not declare " + profiles.missing_documents.join(", ") +
        " as a source, so some names and places read as raw ids below."));
    if (!entries.length) {
      node.appendChild(el("p", "channel-session__empty",
        "AgNet holds no profiles yet. A profile is added from the AgNet app."));
      return;
    }

    var state = { groups: {}, type: "", reach: "", needle: "" };
    var controls = el("div", "channel-profiles__controls");
    var search = el("input", "channel-profiles__search");
    search.type = "search";
    search.placeholder = "Search by name, place or type";
    search.setAttribute("aria-label", "Search profiles");
    controls.appendChild(search);
    var typeSelect = el("select", "channel-profiles__select");
    typeSelect.setAttribute("aria-label", "Type");
    typeSelect.appendChild(new Option("Any type", ""));
    groups.forEach(function (g) {
      var optgroup = document.createElement("optgroup");
      optgroup.label = asText(g.label);
      (g.types || []).forEach(function (t) {
        optgroup.appendChild(new Option(asText(t.label) + " (" + t.count + ")", asText(t.type)));
      });
      typeSelect.appendChild(optgroup);
    });
    controls.appendChild(typeSelect);
    var reachSelect = el("select", "channel-profiles__select");
    reachSelect.setAttribute("aria-label", "Live or still");
    reachSelect.appendChild(new Option("Live and still", ""));
    reachSelect.appendChild(new Option("Live (" + asText(totals.live) + ")", "live"));
    reachSelect.appendChild(new Option("Still (" + asText(totals.still) + ")", "still"));
    controls.appendChild(reachSelect);
    node.appendChild(controls);

    var chips = el("div", "channel-profiles__chips");
    chips.setAttribute("role", "group");
    chips.setAttribute("aria-label", "Show types");
    var chipButtons = [];
    groups.forEach(function (g) {
      var chip = el("button", "channel-profiles__chip");
      chip.type = "button";
      chip.setAttribute("aria-pressed", "false");
      var swatch = el("span", "channel-profiles__swatch " + groupClass(g.group));
      swatch.setAttribute("aria-hidden", "true");
      chip.appendChild(swatch);
      chip.appendChild(document.createTextNode(asText(g.label) + " " + g.count));
      chip.addEventListener("click", function () {
        state.groups[g.group] = !state.groups[g.group];
        chip.setAttribute("aria-pressed", state.groups[g.group] ? "true" : "false");
        apply();
      });
      chips.appendChild(chip);
      chipButtons.push(chip);
    });
    node.appendChild(chips);

    var shown = el("p", "channel-profiles__shown");
    shown.setAttribute("aria-live", "polite");
    var map = renderProfileMap(entries, function (entry) {
      var card = list.querySelector('[data-profile-msn="' + asText(entry.msn_id) + '"]');
      if (!card) return;
      Array.prototype.forEach.call(list.querySelectorAll(".is-picked"), function (c) {
        c.classList.remove("is-picked");
      });
      card.classList.add("is-picked");
      card.scrollIntoView({ block: "nearest", behavior: "smooth" });
    });
    node.appendChild(map.node);
    node.appendChild(shown);

    var list = el("ol", "channel-profiles__cards");
    var cards = entries.map(function (entry) {
      var card = renderProfileCard(entry, label);
      list.appendChild(card);
      return { entry: entry, node: card, text: profileText(entry) };
    });
    node.appendChild(list);
    var empty = el("p", "channel-session__empty",
      "No profile matches. Clear the search or choose another type.");
    empty.hidden = true;
    node.appendChild(empty);

    function apply() {
      var anyGroup = Object.keys(state.groups).some(function (k) { return state.groups[k]; });
      var words = state.needle.toLowerCase().split(/\s+/).filter(function (w) { return w; });
      var visible = {};
      var count = 0;
      cards.forEach(function (c) {
        var e = c.entry;
        var ok = (!anyGroup || state.groups[e.group]) &&
          (!state.type || e.type === state.type) &&
          (!state.reach || e.reach === state.reach) &&
          words.every(function (w) { return c.text.indexOf(w) >= 0; });
        c.node.hidden = !ok;
        if (ok) { visible[asText(e.msn_id)] = true; count += 1; }
      });
      map.show(visible);
      empty.hidden = count > 0;
      shown.textContent = count === entries.length
        ? "Showing all " + count
        : "Showing " + count + " of " + entries.length;
    }
    search.addEventListener("input", function () { state.needle = search.value; apply(); });
    typeSelect.addEventListener("change", function () { state.type = typeSelect.value; apply(); });
    reachSelect.addEventListener("change", function () { state.reach = reachSelect.value; apply(); });
    apply();

    var sources = profiles.sources || {};
    node.appendChild(el("p", "channel-session__coverage",
      "Read from " + asText(profiles.document) + " and " + asText(sources.declared) +
      " declared source" + (sources.declared === 1 ? "" : "s") +
      (sources.faithful ? ", all current" : ", not all current")));
    (sources.notes || []).forEach(function (note) {
      node.appendChild(el("p", "channel-session__note", asText(note)));
    });
  }

  // ---- taxonomy (the txa SAMRAS structure, absorbed from the tool) ---------
  //
  // The Taxonomy Domain tool's interface, inside a channel session: one
  // collapsible cluster tree over the txa id-space, the common name leading with
  // the scientific binomial beneath it, a closest-ancestor produce icon, an
  // expand-to seed that opens the tree along the market's own taxa, and a search
  // that flattens to matching nodes.
  //
  // Laid out as an INDENTED tree rather than the portal's pixel-positioned
  // dendrogram, deliberately: that layout is clusterLayout + _dendroLinks in
  // v2_portal_workbench_renderers.js — a shared engine feeding four trees, in a
  // file this package does not vendor. Copying it here would double the vendored
  // viewer and fork the engine, which is the exact drift the package gate exists
  // to stop. Everything above the geometry is the same interface.
  //
  // A tree of 4,096 nodes is never built at once: only the children of an
  // EXPANDED node are put in the DOM, so a cold pane is the expand_to path and
  // nothing else.

  var DEFERRED_SECTIONS = ["taxonomy"];

  function isDeferred(payload, name) {
    if (DEFERRED_SECTIONS.indexOf(name) === -1) return false;
    var section = payload && payload[name];
    return !section || section.loaded === false;
  }

  function _parentOf(id) {
    var cut = String(id).lastIndexOf("-");
    return cut === -1 ? "" : String(id).slice(0, cut);
  }

  function _taxonomyIndex(nodes) {
    var byId = {}, kids = {};
    nodes.forEach(function (n) { byId[asText(n.id)] = n; });
    nodes.forEach(function (n) {
      var parent = _parentOf(n.id);
      // A node whose parent this payload does not carry hangs at the root rather
      // than vanishing: a tree that silently drops a branch reads as a smaller
      // corpus, which is how the registrar showed 53 of 66 unnoticed.
      if (!byId[parent]) parent = "";
      (kids[parent] = kids[parent] || []).push(n);
    });
    Object.keys(kids).forEach(function (key) {
      kids[key].sort(function (a, b) {
        var x = asText(a.label || a.id).toLowerCase();
        var y = asText(b.label || b.id).toLowerCase();
        return x < y ? -1 : (x > y ? 1 : 0);
      });
    });
    return { byId: byId, kids: kids };
  }

  function _taxonNames(entry, host) {
    var names = el("span", "channel-taxonomy__names");
    names.appendChild(el("span", "channel-taxonomy__label", asText(entry.label) || asText(entry.id)));
    var sci = asText(entry.scientific_name);
    // Only when it says something the headline does not — a latin subtitle that
    // repeats the label is noise.
    if (sci && sci.toLowerCase() !== asText(entry.label).toLowerCase()) {
      names.appendChild(el("em", "channel-taxonomy__sci", sci));
    }
    host.appendChild(names);
    host.appendChild(el("code", "channel-taxonomy__addr", asText(entry.id)));
  }

  function _taxonProducts(entry, host) {
    var products = entry.products || [];
    if (!products.length) return;
    var list = el("ul", "channel-taxonomy__products");
    products.forEach(function (product) {
      var row = el("li", "channel-taxonomy__product");
      row.appendChild(el("span", "channel-taxonomy__productName", asText(product.title) ||
        asText(product.product_id)));
      if (product.entries != null) {
        row.appendChild(el("span", "channel-taxonomy__productCount",
          asText(product.entries) + " entr" + (Number(product.entries) === 1 ? "y" : "ies")));
      }
      list.appendChild(row);
    });
    host.appendChild(list);
  }

  // The tool's closest-ancestor rule, applied here rather than shipped per node:
  // a node with no icon of its own wears the nearest ancestor that has one, and
  // says so by looking fainter.
  function _resolveIcon(id, icons) {
    var cursor = asText(id);
    if (icons[cursor]) return { ref: icons[cursor], inherited: false };
    while (cursor.indexOf("-") !== -1) {
      cursor = cursor.slice(0, cursor.lastIndexOf("-"));
      if (icons[cursor]) return { ref: icons[cursor], inherited: true };
    }
    return null;
  }

  function _taxonIcon(entry, prefix, icons, host) {
    // No prefix means this host does not carry the portal's icon leaflets. Drawing
    // nothing beats drawing broken images on somebody else's origin.
    if (!prefix) return;
    var hit = _resolveIcon(entry.id, icons);
    if (!hit) return;
    var img = document.createElement("img");
    img.className = "channel-taxonomy__icon" +
      (hit.inherited ? " channel-taxonomy__icon--inherited" : "");
    img.src = prefix + hit.ref + ".svg";
    img.alt = "";
    img.setAttribute("aria-hidden", "true");
    img.addEventListener("error", function () { img.remove(); });
    host.appendChild(img);
  }

  function renderTaxonomy(payload, node) {
    var tax = payload.taxonomy || {};
    if (isDeferred(payload, "taxonomy")) {
      // The loading state IS this line: the tab shows it, then the fetch it
      // triggered re-renders the whole session over it.
      node.appendChild(el("p", "channel-session__empty", "Reading the classification tree…"));
      return;
    }
    if (asText(tax.error)) {
      node.appendChild(el("p", "ide-visualizationPanel__error", asText(tax.error)));
      return;
    }
    var nodes = tax.nodes || [];
    var totals = tax.totals || {};
    var prefix = asText(tax.icon_url_prefix);
    var icons = tax.icons || {};

    node.appendChild(el("p", "channel-session__summary",
      "The txa biological classification the market's products resolve to — the same " +
      "structure the software plans against, read from the instance that hosts this " +
      "channel. Taxa this market actually trades are marked."));

    if (!nodes.length) {
      node.appendChild(el("p", "channel-session__empty",
        "This channel declares no taxonomy source, so there is no tree to read."));
      (tax.missing_documents || []).length && node.appendChild(el("p", "channel-session__note",
        "Not declared: " + tax.missing_documents.join(", ")));
      return;
    }

    var index = _taxonomyIndex(nodes);
    var expanded = {};
    (tax.expand_to || []).forEach(function (id) { expanded[asText(id)] = true; });

    var controls = el("div", "channel-taxonomy__controls");
    var searchLabel = el("label", "channel-demand__control");
    searchLabel.appendChild(el("span", "", "Find a taxon"));
    var search = document.createElement("input");
    search.type = "search";
    search.className = "channel-taxonomy__search";
    search.placeholder = "common name, binomial, or txa address";
    searchLabel.appendChild(search);
    controls.appendChild(searchLabel);
    var expandAll = el("button", "channel-taxonomy__all", "Expand traded");
    expandAll.type = "button";
    var collapseAll = el("button", "channel-taxonomy__all", "Collapse all");
    collapseAll.type = "button";
    controls.appendChild(expandAll);
    controls.appendChild(collapseAll);
    node.appendChild(controls);

    var count = el("p", "channel-taxonomy__totals",
      asText(totals.nodes) + " nodes · " + asText(totals.named) + " with a common name · " +
      asText(totals.traded_taxa) + " traded by this market");
    node.appendChild(count);

    var host = el("div", "channel-taxonomy__host");
    node.appendChild(host);

    function row(entry) {
      var item = el("li", "channel-taxonomy__node" + (entry.traded ? " is-traded" : ""));
      var head = el("div", "channel-taxonomy__head");
      var children = index.kids[asText(entry.id)] || [];
      if (children.length) {
        var toggle = el("button", "channel-taxonomy__toggle",
          expanded[asText(entry.id)] ? "▾" : "▸");
        toggle.type = "button";
        toggle.setAttribute("aria-label",
          (expanded[asText(entry.id)] ? "Collapse " : "Expand ") + asText(entry.label));
        toggle.addEventListener("click", function () {
          if (expanded[asText(entry.id)]) delete expanded[asText(entry.id)];
          else expanded[asText(entry.id)] = true;
          draw();
        });
        head.appendChild(toggle);
      } else {
        head.appendChild(el("span", "channel-taxonomy__toggle channel-taxonomy__toggle--leaf", ""));
      }
      _taxonIcon(entry, prefix, icons, head);
      _taxonNames(entry, head);
      if (children.length) {
        head.appendChild(el("span", "channel-taxonomy__count", String(children.length)));
      }
      if (entry.traded) head.appendChild(el("span", "channel-taxonomy__tag", "traded"));
      item.appendChild(head);
      _taxonProducts(entry, item);
      if (children.length && expanded[asText(entry.id)]) {
        var level = el("ul", "channel-taxonomy__level");
        children.forEach(function (child) { level.appendChild(row(child)); });
        item.appendChild(level);
      }
      return item;
    }

    var LIMIT = 200;
    function drawSearch(query) {
      var needle = query.toLowerCase();
      // label carries the common name when there is one and the prettied binomial
      // when there is not, so the two fields below cover every name a node has.
      var hits = nodes.filter(function (entry) {
        return asText(entry.label).toLowerCase().indexOf(needle) !== -1 ||
          asText(entry.scientific_name).toLowerCase().indexOf(needle) !== -1 ||
          asText(entry.id).indexOf(needle) !== -1;
      });
      host.textContent = "";
      if (!hits.length) {
        host.appendChild(el("p", "channel-session__empty", "No taxon matches “" + query + "”."));
        return;
      }
      var level = el("ul", "channel-taxonomy__level channel-taxonomy__level--flat");
      hits.slice(0, LIMIT).forEach(function (entry) {
        var item = el("li", "channel-taxonomy__node" + (entry.traded ? " is-traded" : ""));
        var head = el("div", "channel-taxonomy__head");
        head.appendChild(el("span", "channel-taxonomy__toggle channel-taxonomy__toggle--leaf", ""));
        _taxonIcon(entry, prefix, icons, head);
        _taxonNames(entry, head);
        if (entry.traded) head.appendChild(el("span", "channel-taxonomy__tag", "traded"));
        item.appendChild(head);
        _taxonProducts(entry, item);
        level.appendChild(item);
      });
      host.appendChild(level);
      // A truncated list that does not say so reads as a complete one.
      if (hits.length > LIMIT) {
        host.appendChild(el("p", "channel-session__note",
          "Showing the first " + LIMIT + " of " + hits.length + " matches."));
      }
    }

    function draw() {
      var query = asText(search.value).trim();
      if (query) { drawSearch(query); return; }
      host.textContent = "";
      var level = el("ul", "channel-taxonomy__level");
      (index.kids[""] || []).forEach(function (entry) { level.appendChild(row(entry)); });
      host.appendChild(level);
    }

    search.addEventListener("input", draw);
    expandAll.addEventListener("click", function () {
      search.value = "";
      expanded = {};
      (tax.expand_to || []).forEach(function (id) { expanded[asText(id)] = true; });
      draw();
    });
    collapseAll.addEventListener("click", function () {
      search.value = "";
      expanded = {};
      draw();
    });
    draw();
  }

  function renderSupply(payload, node) {
    var supply = payload.supply || {};
    // An empty tab with a STATED reason: coverage is claimed, never implied.
    node.appendChild(el("p", "channel-session__empty",
      asText(supply.reason) || "Nothing is published to this tab yet."));
  }

  function renderCoverage(payload, node) {
    var coverage = payload.coverage || {};
    var bits = [];
    if (coverage.documents_read != null) bits.push(coverage.documents_read + " record docs");
    if (coverage.lots_total != null) bits.push(coverage.lots_total + " entries");
    if (coverage.markets > 1) bits.push(coverage.markets + " markets, read one at a time");
    if (coverage.days != null) bits.push(coverage.days + " auction days");
    if (coverage.lots_on_day != null) bits.push(coverage.lots_on_day + " on this day");
    // The alignment is stated, not implied: how many of the day's entries carry a
    // resolved product, and how many the lexicon could not place.
    if (coverage.aligned_on_day != null && coverage.lots_on_day) {
      bits.push(coverage.aligned_on_day + " aligned to a product" +
        (coverage.unaligned_on_day ? ", " + coverage.unaligned_on_day + " not" : ""));
    }
    if (coverage.products_known) bits.push(coverage.products_known + " products known");
    if (coverage.undecodable_on_day) bits.push(coverage.undecodable_on_day + " undecodable (!)");
    // The tree states its naming the same way the day states its alignment: how
    // many nodes carry a common name, and how many fall back to their binomial.
    if (coverage.taxonomy_nodes != null) {
      bits.push(coverage.taxonomy_nodes + " taxonomy nodes" +
        (coverage.taxonomy_named != null
          ? ", " + coverage.taxonomy_named + " named" +
            (coverage.taxonomy_unnamed ? ", " + coverage.taxonomy_unnamed + " by binomial" : "")
          : ""));
    }
    if (coverage.taxonomy_traded_taxa != null) {
      bits.push(coverage.taxonomy_traded_taxa + " taxa traded here");
    }
    // WHICH READER answered. The numbers above are the same either way, which is the
    // point of the self-check — and exactly why the source has to be stated rather
    // than inferred from them.
    if (coverage.source === "projection") bits.push("read from the published binary");
    var line = el("p", "channel-session__coverage", bits.join(" · "));
    // Nothing to state and no binary that could arrive to state it: no empty rule.
    line.hidden = !bits.length && !_citation(payload);
    node.appendChild(line);
    (coverage.notes || []).forEach(function (note) {
      node.appendChild(el("p", "channel-session__note", asText(note)));
    });
    return line;
  }

  // ---- the published resource binary --------------------------------------
  //
  // The channel cites a projection of its own documents (hosted-channel convention
  // §5: "a projection of documents, never an origin — derivable, re-derivable, and
  // identified by the hash of what it was derived from"). This reads it, and once it
  // has, every market / day / product pick is answered here instead of on the wire.
  //
  // It is NOT the still. The still carries the sandbox's rows verbatim so each
  // document's version hash re-derives — 2.35 MB framed and 76 MB inflated, which is
  // the right artifact to hand another instance and an impossible one to hold in a
  // phone's tab. The projection is the same data derived and columnar: 0.35 MB
  // framed, 1.8 MB inflated, and parsed into integer arrays rather than 47,569
  // objects, so filtering a day allocates nothing.
  //
  // STRICTLY an accelerator. No CORS, no DecompressionStream, no crypto.subtle (an
  // insecure context), a hash that does not match the citation, a wrong envelope
  // kind, a schema this build does not know, a ragged column, or a self-check that
  // disagrees with the instance — every one of them lands on the session route,
  // which is exactly what the viewer did before. A public page must not get worse
  // because an optimisation was added to it.
  //
  // Two tabs are deliberately NOT served from it: profiles and taxonomy read
  // DECLARED SOURCES from other sandboxes, and this artifact carries one sandbox.
  // Demand is also the only tab that refetches on a pick, so it is the whole cost.

  var MSS_HEADER_BYTES = 16;               // "MSSF" + uint32 version, kind, length
  var MSS_FORMAT_VERSION = 1;
  var MSS_KIND_PROJECTION = 3;             // core/mss/envelope.py KIND_PROJECTION
  var PROJECTION_SCHEMA = "mycite.v2.channel.demand.projection.v1";
  var PROJECTION_MAX_BYTES = 64 * 1024 * 1024;
  // column -> the string table it indexes ("" = it carries its own integers).
  var PROJECTION_COLUMNS = {
    market: "market_v", day: "day_v", pid: "pid_v", product: "product_v",
    size: "size_v", grade: "grade_v", qty: "qty_v", low: "", high: "", avg: ""
  };

  // Keyed by the citation's sha256, which IS the update-check protocol: a session
  // citing the same hash is holding the same bytes, so it must not fetch them twice
  // — and a re-export changes the hash, which invalidates this by construction.
  var _held = { sha256: "", promise: null };

  function _hex(buffer) {
    var view = new Uint8Array(buffer), out = [];
    for (var i = 0; i < view.length; i++) {
      out.push(("0" + view[i].toString(16)).slice(-2));
    }
    return out.join("");
  }

  function _sha256(buffer) {
    var subtle = window.crypto && window.crypto.subtle;
    if (!subtle || typeof subtle.digest !== "function") {
      // Not a failure worth shouting about: crypto.subtle is absent in an insecure
      // context, and refusing to verify is the correct response to being unable to.
      return Promise.reject(new Error("no crypto.subtle in this context"));
    }
    return subtle.digest("SHA-256", buffer).then(_hex);
  }

  // Incremental, against a ceiling — a blob's expansion ratio is only observable
  // WHILE decompressing, and this one arrives from another origin.
  function _inflate(bytes, limit) {
    if (typeof DecompressionStream !== "function") {
      return Promise.reject(new Error("no DecompressionStream"));
    }
    var reader = new Blob([bytes]).stream()
      .pipeThrough(new DecompressionStream("gzip")).getReader();
    var parts = [], total = 0;
    function pump() {
      return reader.read().then(function (step) {
        if (step.done) return parts;
        total += step.value.length;
        if (total > limit) {
          reader.cancel();
          throw new Error("projection expands past the " + limit + "-byte ceiling");
        }
        parts.push(step.value);
        return pump();
      });
    }
    return pump().then(function (chunks) { return new Blob(chunks).text(); });
  }

  function _decodeEnvelope(buffer) {
    var bytes = new Uint8Array(buffer);
    if (bytes.length < MSS_HEADER_BYTES ||
        bytes[0] !== 0x4D || bytes[1] !== 0x53 || bytes[2] !== 0x53 || bytes[3] !== 0x46) {
      throw new Error("not a .mss container (bad magic)");
    }
    var head = new DataView(buffer, 4, 12);
    var version = head.getUint32(0), kind = head.getUint32(4), length = head.getUint32(8);
    if (version !== MSS_FORMAT_VERSION) {
      throw new Error("unsupported .mss format version: " + version);
    }
    // The header declares what it holds and is checked before a byte is inflated.
    // A still handed to this reader is refused HERE rather than surfacing as a
    // missing key three functions later.
    if (kind !== MSS_KIND_PROJECTION) {
      throw new Error("expected a projection .mss but this is kind " + kind);
    }
    var body = bytes.subarray(MSS_HEADER_BYTES);
    if (body.length !== length) {
      throw new Error(".mss payload length mismatch: header=" + length +
                      " actual=" + body.length);
    }
    return _inflate(body, PROJECTION_MAX_BYTES).then(function (text) {
      return JSON.parse(text);
    });
  }

  // The same grammar check the exporter runs before writing, run again after
  // decoding — because this is read across a trust boundary. A ragged column is not
  // a smaller table, it is a WRONG one: the columns join by position, so one short
  // column shifts every entry after it.
  function _checkProjection(projection) {
    if (!projection || projection.schema !== PROJECTION_SCHEMA) {
      throw new Error("unknown projection schema: " + (projection && projection.schema));
    }
    var columns = projection.columns;
    if (!columns) throw new Error("projection has no columns");
    var expected = projection.entries;
    Object.keys(PROJECTION_COLUMNS).forEach(function (column) {
      var values = columns[column];
      if (!Array.isArray(values)) throw new Error("column '" + column + "' is missing");
      if (values.length !== expected) {
        throw new Error("column '" + column + "' has " + values.length +
                        " entries, declared " + expected);
      }
      var table = PROJECTION_COLUMNS[column];
      if (!table) return;
      var size = (columns[table] || []).length;
      for (var i = 0; i < values.length; i++) {
        if (values[i] < 0 || values[i] >= size) {
          throw new Error("column '" + column + "' indexes outside " + table);
        }
      }
    });
    return projection;
  }

  function indexProjection(projection) {
    var columns = projection.columns;
    var byMarket = {};
    for (var i = 0; i < columns.day.length; i++) {
      var market = byMarket[columns.market[i]] || (byMarket[columns.market[i]] = {});
      (market[columns.day[i]] || (market[columns.day[i]] = [])).push(i);
    }
    return { payload: projection, columns: columns, byMarket: byMarket };
  }

  // The javascript twin of build_session_payload's demand section. It exists because
  // the payload has to be produced where the data is, and the two are held together
  // by two things: the self-check below, which runs in the browser on every session,
  // and evidence/.../js_python_parity.mjs, which runs THIS function over the live
  // artifact and diffs it against the python for every market and a spread of days.
  function demandFrom(index, market, day, product) {
    var projection = index.payload, columns = index.columns;
    var markets = projection.markets || [];
    var names = columns.market_v, days = columns.day_v;

    var selected = "";
    for (var m = 0; m < markets.length; m++) {
      if (markets[m].source_key === market) { selected = market; break; }
    }
    if (!selected && markets.length) selected = markets[0].source_key;
    var marketIx = names.indexOf(selected);
    var buckets = (marketIx === -1 ? null : index.byMarket[marketIx]) || {};

    var dayNames = Object.keys(buckets).map(function (key) { return days[key]; });
    dayNames.sort();
    var selectedDay = dayNames.indexOf(day) !== -1
      ? day : (dayNames.length ? dayNames[dayNames.length - 1] : "");
    var rows = buckets[days.indexOf(selectedDay)] || [];

    // Grouped by the RESOLVED product, exactly as the instance groups it: one crop
    // spelled six ways is one product. An entry that never resolved keeps its own
    // key so it stays visible under the report's own words.
    var groups = {}, order = [];
    rows.forEach(function (row) {
      var pid = columns.pid_v[columns.pid[row]];
      var text = columns.product_v[columns.product[row]];
      var key = pid || ("~" + text);
      var group = groups[key];
      if (!group) {
        var profile = (projection.products || {})[pid];
        group = groups[key] = {
          product: pid ? ((profile && profile.title) || pid) : text,
          product_id: pid,
          taxon: (profile && profile.taxon) || "",
          aligned: !!pid,
          lots: []
        };
        order.push(key);
      }
      group.lots.push({
        product: text,
        size: columns.size_v[columns.size[row]],
        grade: columns.grade_v[columns.grade[row]],
        product_id: pid,
        quantity: columns.qty_v[columns.qty[row]],
        low_cents: columns.low[row],
        high_cents: columns.high[row],
        average_cents: columns.avg[row]
      });
    });

    var byLabel = {}, aligned = 0, unaligned = 0;
    order.forEach(function (key) {
      byLabel[groups[key].product] = key;
      // Counted BEFORE the product filter, as the instance counts them: the coverage
      // line states what the day holds, not what the current pick shows.
      if (groups[key].aligned) aligned += groups[key].lots.length;
      else unaligned += groups[key].lots.length;
    });
    var filter = Object.prototype.hasOwnProperty.call(byLabel, product) ? product : "";
    var shown = order
      .filter(function (key) { return !filter || key === byLabel[filter]; })
      .map(function (key) { return groups[key]; });
    // Stable, and sorted on the same two keys the instance sorts on: unaligned last,
    // then most lots first.
    shown.sort(function (a, b) {
      if (a.aligned !== b.aligned) return a.aligned ? -1 : 1;
      return b.lots.length - a.lots.length;
    });

    return {
      market: selected,
      markets: markets,
      day: selectedDay,
      days: dayNames,
      product_filter: filter,
      product_names: Object.keys(byLabel).sort(),
      products: shown,
      _rows: rows.length,
      _aligned: aligned,
      _unaligned: unaligned
    };
  }

  // What the two readers are compared ON. Only the fields the projection carries:
  // it deliberately does not carry each entry's row label or its observer address,
  // because the view does not render them and a consumer that needs row identity
  // wants the still, which is the artifact that has it.
  function _fingerprint(demand) {
    return JSON.stringify({
      market: demand.market || "",
      day: demand.day || "",
      days: (demand.days || []).length,
      names: demand.product_names || [],
      products: (demand.products || []).map(function (entry) {
        return [entry.product, entry.product_id || "", entry.taxon || "",
                entry.aligned !== false,
                (entry.lots || []).map(function (lot) {
                  return [asText(lot.size), asText(lot.quantity), Number(lot.low_cents),
                          Number(lot.high_cents), Number(lot.average_cents)];
                })];
      })
    });
  }

  function _projectionUrl(citation, endpoint) {
    // Resolved against the origin the SESSION came from, never against the page
    // holding the viewer. The two differ in exactly the cross-origin case this
    // surface exists for, and resolving against the page is how a citation becomes
    // a 404 on a host that never had the bytes.
    return new URL(citation.path, new URL(endpoint || "", window.location.href)).toString();
  }

  function fetchProjection(citation, endpoint) {
    if (_held.sha256 === citation.sha256 && _held.promise) return _held.promise;
    var promise = fetch(_projectionUrl(citation, endpoint), { credentials: "omit" })
      .then(function (response) {
        if (!response.ok) throw new Error("projection fetch failed: " + response.status);
        return response.arrayBuffer();
      })
      .then(function (buffer) {
        return _sha256(buffer).then(function (digest) {
          // A citation carrying a hash that nobody checks has bought nothing. The
          // artifact is DISCARDED on a mismatch rather than used with a warning:
          // the whole claim of a content-addressed resource is that you can tell.
          if (citation.sha256 && digest !== citation.sha256) {
            throw new Error("projection sha256 does not match the citation (got " +
                            digest.slice(0, 12) + "…, cited " +
                            String(citation.sha256).slice(0, 12) + "…)");
          }
          return _decodeEnvelope(buffer);
        });
      })
      .then(_checkProjection)
      .then(indexProjection);
    _held = { sha256: citation.sha256, promise: promise };
    promise.catch(function () { _held = { sha256: "", promise: null }; });
    return promise;
  }

  // The armed local reader. Module-level because renderChannelSession re-enters
  // itself on every pick and the index must outlive one render — and because the
  // whole point is to fetch these bytes once.
  var _local = { sha256: "", index: null, notes: [], refused: "" };

  function _citation(payload) {
    var citation = (payload && payload.projection) || {};
    return (citation.served && citation.path && citation.sha256) ? citation : null;
  }

  function _armed(payload) {
    var citation = _citation(payload);
    return citation && _local.index && _local.sha256 === citation.sha256
      ? _local.index : null;
  }

  function _localCoverage(index, demand) {
    var projection = index.payload;
    var total = 0, subject = "";
    (projection.markets || []).forEach(function (entry) {
      total += Number(entry.entries) || 0;
      if (entry.source_key === demand.market) subject = asText(entry.subject_msn);
    });
    return {
      documents_read: projection.record_documents,
      lots_total: total,
      days: (demand.days || []).length,
      lots_on_day: demand._rows,
      // Truthfully zero: a projection carrying any undecodable entry is never armed,
      // precisely because it could not answer this line honestly.
      undecodable_on_day: 0,
      aligned_on_day: demand._aligned,
      unaligned_on_day: demand._unaligned,
      products_known: Object.keys(projection.products || {}).length,
      markets: (projection.markets || []).length,
      subject_msn: subject,
      notes: _local.notes.slice(),
      source: "projection"
    };
  }

  function _localPayload(payload, params) {
    var index = _local.index;
    var demand = demandFrom(index, params.market, params.day, params.product);
    var next = {};
    Object.keys(payload).forEach(function (key) { next[key] = payload[key]; });
    next.demand = demand;
    next.active_tab = "demand";
    next.coverage = _localCoverage(index, demand);
    // The same three notes the instance would have appended, for a request that named
    // something this channel does not hold. The pickers cannot produce one — they only
    // offer what exists — but a caller is not only the picker.
    if (params.market && params.market !== demand.market) {
      next.coverage.notes.push("no market '" + params.market +
        "' in this channel; showing " + demand.market);
    }
    if (params.day && params.day !== demand.day) {
      next.coverage.notes.push("no " + demand.market + " report on " + params.day +
        "; showing " + demand.day);
    }
    if (params.product && params.product !== demand.product_filter) {
      next.coverage.notes.push("no '" + params.product + "' on " + demand.day +
        " at " + demand.market);
    }
    return next;
  }

  // `coverageLine` is HANDED IN, never looked up. The profiles pane states its own
  // source coverage in a paragraph of the same class and is appended first, so
  // querySelector(".channel-session__coverage") finds that one — a statement about
  // declared sources, in a hidden tab, which would then read "· reading the published
  // binary" about something it has nothing to do with. A class two different statements
  // share is not an address for either of them.
  function armProjection(payload, coverageLine) {
    var citation = _citation(payload);
    if (!citation) return;
    // A projection behind the documents is not a faster answer, it is a DIFFERENT
    // one. The instance already reports that staleness; this declines to read it.
    if (citation.current === false) return;
    if (_local.sha256 === citation.sha256 && _local.index) return;
    // A refusal is remembered, or every re-render re-fetches a megabyte to fail again.
    if (_local.refused === citation.sha256) return;
    if (typeof DecompressionStream !== "function") return;
    if (!(window.crypto && window.crypto.subtle)) return;

    var where = currentDemandOf(payload);
    fetchProjection(citation, asText(payload.refresh_endpoint)).then(function (index) {
      // Entries the instance could not decode are counted there but not carried here,
      // so a projection holding any of them cannot answer "how many on this day" the
      // way the session does. Held, and deliberately not armed.
      if (index.payload.undecodable) throw new Error("projection carries undecodable entries");
      // THE SELF-CHECK. Re-derive the view the instance has just rendered, from the
      // bytes it published, and compare the two. Two denotations of one demand view,
      // checked against each other on real data in the real browser on every session
      // — not once at build time, and not only in a test.
      var mine = demandFrom(index, where.market, where.day, where.product);
      if (_fingerprint(mine) !== _fingerprint(payload.demand || {})) {
        throw new Error("the published projection disagrees with the instance");
      }
      _local = {
        sha256: citation.sha256,
        index: index,
        // Captured from the arrival render, whose notes are the request-INDEPENDENT
        // set: the first engagement names no market, day or product, so nothing here
        // is an answer to a question a later pick has replaced.
        notes: ((payload.coverage || {}).notes || []).slice(),
        refused: ""
      };
      // Say so where the session states its coverage. A surface that silently changes
      // which reader answered it is a surface nobody can debug.
      if (coverageLine) coverageLine.appendChild(el("span", "channel-session__reader",
        " · reading the published binary"));
    }).catch(function () {
      // Accelerator only. Every failure — no CORS, a hash that does not match, a
      // wrong kind, a ragged column, a disagreement — leaves the session route doing
      // exactly the job it did before.
      _local = { sha256: "", index: null, notes: [], refused: citation.sha256 };
    });
  }

  function currentDemandOf(payload) {
    var demand = (payload && payload.demand) || {};
    return {
      market: demand.market || "",
      day: demand.day || "",
      product: demand.product_filter || ""
    };
  }

  function renderChannelSession(payload, bodyNode) {
    if (!bodyNode) return;
    payload = payload || {};
    bodyNode.innerHTML = "";
    if (payload.error) {
      bodyNode.appendChild(el("p", "ide-visualizationPanel__error", asText(payload.error)));
      return;
    }
    // A session with no channel head that is one plain record table is drawn as that table.
    // Convention is one: a protocol surface whose readers are peer instances, and since
    // 2026-11-18 a page of its own at its public address, which drew an empty frame.
    if (!payload.channel && payload.container === "record_table") {
      renderRecordSession(payload, bodyNode);
      return;
    }
    var channel = payload.channel || {};
    var root = el("div", "channel-session");
    var tabs = channel.tabs || [];
    // What each tab IS, for a channel its sandbox declares; a tab with a spec is drawn by
    // its kind and labelled by its spec, before any older tab name is consulted.
    var specs = {};
    (channel.tab_specs || []).forEach(function (spec) {
      if (spec && asText(spec.id)) specs[asText(spec.id)] = spec;
    });
    // A channel whose every tab is declared wears what its tree says it looks like
    // (operator, 2026-11-24): its own node's glyph and title for the head, and for each tab a
    // square button wearing the glyph of the node it names, where the text tabs were.
    var declaredOnly = tabs.length > 0 && tabs.every(function (name) { return !!specs[name]; });
    var icons = payload.icons || {};
    if (declaredOnly) {
      chdStyle();
      root.classList.add("chd-declared");
    }

    var head = el("header", "channel-session__head");
    var identity = channel.identity || {};
    var title = el("h2", "channel-session__title");
    var mark = declaredOnly ? chdFace(icons[asText(identity.icon)], "") : "";
    if (mark) {
      var markEl = el("span", "channel-session__mark");
      markEl.innerHTML = mark;
      title.appendChild(markEl);
    }
    title.appendChild(el("span", "channel-session__name",
      asText(identity.label) || asText(channel.label) || asText(channel.channel_id)));
    // Who may read it, in words (the design handoff, 2026-12-06: "OPEN" became a "Public
    // channel" badge); a word this does not know is shown as it is held.
    var access = asText(channel.access);
    var accessSays = { open: "Public channel", "public": "Public channel", closed: "Members only" }[access] || access;
    var badge = el("span", "channel-session__access", accessSays);
    badge.setAttribute("data-channel-access", access);
    title.appendChild(badge);
    head.appendChild(title);
    var sections = payload.sections || {};
    // THE CHANNEL SAYS WHAT IT HOLDS (2026-12-08, the owner's screen 03: "136 local trade
    // businesses, by county and by work"; the design review: the public page's count is one
    // of "the two strongest lines on the page"). The count is the members tab's, in that
    // tab's own word; how they are found is the tabs beside it: a places tab finds them by
    // county, a classes tab by its own word. A channel that declares no members keeps its
    // summary.
    var heldLine = "";
    var membersSpec = (channel.tab_specs || []).filter(function (t) { return t && t.kind === "members"; })[0];
    var membersSection = membersSpec ? sections[asText(membersSpec.id)] : null;
    if (membersSection && Array.isArray(membersSection.members) && membersSection.members.length) {
      var held = membersSection.members.length;
      var many = (asText(membersSpec.label) || "members").toLowerCase();
      var ways = (channel.tab_specs || []).map(function (t) {
        if (!t || t === membersSpec) return "";
        if (t.kind === "places") return "by county";
        // "by job", "by kind": the tab's word for one of them.
        if (t.kind === "classes" && asText(t.label)) return "by " + asText(t.label).toLowerCase().replace(/([^s])s$/, "$1");
        return "";
      }).filter(Boolean);
      heldLine = held.toLocaleString("en-US") + " " + (held === 1 ? many.replace(/s$/, "") : many) +
        (ways.length ? ", " + ways.join(" and ") : "") + ".";
    }
    if (heldLine || channel.summary) {
      var summaryLine = el("p", "channel-session__summary", heldLine || channel.summary);
      if (heldLine) summaryLine.setAttribute("data-channel-held", String(membersSection.members.length));
      head.appendChild(summaryLine);
    }
    root.appendChild(head);

    var active = payload.active_tab || (tabs.length ? tabs[tabs.length - 1] : "");
    var current = active;
    var tabBar = el("nav", declaredOnly ? "chd-tabs" : "channel-session__tabs");
    if (declaredOnly) tabBar.setAttribute("aria-label", asText(identity.label) || asText(channel.label));
    var panes = {};

    function currentDemand() {
      return currentDemandOf(payload);
    }

    function showTab(tabName) {
      current = tabName;
      Object.keys(panes).forEach(function (key) {
        panes[key].hidden = key !== tabName;
      });
      Array.prototype.forEach.call(tabBar.children, function (child) {
        var on = child.getAttribute("data-tab") === tabName;
        child.classList.toggle("is-active", on);
        if (declaredOnly) child.setAttribute("aria-pressed", on ? "true" : "false");
      });
      if (declared.query[tabName]) declared.query[tabName]();
      declared.chrome();
      // A deferred section is one the builder did not build because nobody
      // asked for its tab. Showing the pane first is deliberate: its own
      // "reading…" line is the loading state, and the fetch replaces it.
      if (!specs[tabName] && isDeferred(payload, tabName)) {
        var where = currentDemand();
        where.tab = tabName;
        refetch(where);
      }
    }

    tabs.forEach(function (tabName) {
      var label = specs[tabName] ? asText(specs[tabName].label) || tabName : tabName;
      var button;
      if (declaredOnly) {
        // The word is the button's name, drawn at every width; the node's glyph sits beside
        // it. A view with no glyph is its word alone (it wore its initial while it had none).
        button = el("button", "chd-tab" + (tabName === active ? " is-active" : ""));
        button.innerHTML = chdFace(icons[asText(specs[tabName].icon)], "");
        button.appendChild(el("span", "chd-tab__label", label));
        button.setAttribute("aria-pressed", tabName === active ? "true" : "false");
      } else {
        button = el("button", "channel-session__tab" + (tabName === active ? " is-active" : ""), label);
      }
      button.type = "button";
      button.setAttribute("data-tab", tabName);
      button.addEventListener("click", function () { showTab(tabName); });
      tabBar.appendChild(button);
    });

    // The declared tabs share one visitor state: a pick on one tab filters another, and the
    // one search box answers on the tab in view (`query`, by tab).
    var membersTab = tabs.filter(function (name) {
      return specs[name] && specs[name].kind === "members";
    })[0] || "";
    var declared = {
      // A search can arrive with the session (`?q=`, from a link outside the channel).
      state: { place: null, klass: null, trade: null, q: asText(payload.search), open: "" },
      redraw: {},
      query: {},
      watchers: [],
      close: null,
      sections: sections,
      filter: function (tab, key, value) {
        declared.state[key] = value;
        declared.state.open = "";
        showTab(tab);
        declared.changed();
      },
      // A pick made or cleared: the boxes that hold it, every list it narrows, every tab
      // that marks it.
      changed: function () {
        paintFunnel();
        Object.keys(declared.redraw).forEach(function (name) { declared.redraw[name](); });
        declared.watchers.forEach(function (fn) { fn(declared.state); });
        declared.chrome();
      },
      // The members tab opened a page (`close` backs out of it) or closed it (null).
      paged: function (close) {
        declared.close = close;
        declared.chrome();
      },
      // A page open on the members tab trades the search (and its funnel) for the way back
      // to the list.
      chrome: function () {
        var paging = !!declared.close && current === membersTab;
        if (back) {
          back.hidden = !paging;
          find.hidden = paging;
        }
        if (paging) closePop();
      },
    };
    function declaredFor(tab) {
      return { state: declared.state, redraw: declared.redraw, query: declared.query,
               sections: sections, filter: declared.filter, tab: tab, shared: declaredOnly,
               paged: declared.paged, finder: payload.finder || {},
               watch: function (fn) { declared.watchers.push(fn); fn(declared.state); } };
    }
    // ONE search for the whole channel, named for what it searches: the tabs that hold
    // something to find ("Search Jobs and Profiles"). On the map or a tab still to come it
    // searches the members, so typing always shows an answer.
    var strip = tabBar;
    var back = null;
    var find = null;
    var chipsBox = null;
    var search = null;
    var settling = false;
    if (declaredOnly) {
      var findable = tabs.filter(function (name) {
        return specs[name].kind === "classes" || specs[name].kind === "members";
      });
      var nouns = findable.map(function (name) { return asText(specs[name].label) || name; });
      var say = nouns.length ? "Search " + (nouns.length > 1
        ? nouns.slice(0, -1).join(", ") + " and " + nouns[nouns.length - 1] : nouns[0]) : "Search";
      strip = el("div", "chd-controls");
      // A profile's page opens in place of the list; its way back stands where the search
      // was (the operator's mock-up, 2026-11-24: "‹ Profiles").
      if (membersTab) {
        back = el("button", "chd-back chd-back--bar",
          "\u2039 " + (asText(specs[membersTab].label) || membersTab));
        back.type = "button";
        back.hidden = true;
        back.addEventListener("click", function () { if (declared.close) declared.close(); });
        strip.appendChild(back);
      }
      search = document.createElement("input");
      search.type = "search";
      search.className = "chd-search";
      search.placeholder = say;
      search.setAttribute("aria-label", say);
      search.setAttribute("data-chd-search", "");
      search.setAttribute("autocomplete", "off");
      search.value = declared.state.q;
      // What is typed narrows the tab in view, and offers the filters it names; it never
      // moves the visitor to another tab (the operator, 2026-11-26).
      // Pressed with nothing typed, the field drops down what is on and the recent picks.
      search.addEventListener("focus", function () {
        if (!settling && !declared.state.q.trim()) openFilters({ quiet: true });
      });
      search.addEventListener("input", function () {
        declared.state.q = search.value;
        // What is typed takes the field; the drop-down lists the filters meanwhile.
        if (find) find.classList.toggle("is-typing", !!search.value);
        if (declared.query[current]) declared.query[current]();
        openAnswers();
      });
      find = el("div", "chd-find");
      find.classList.toggle("is-typing", !!declared.state.q);
      // The filters on, each a chip in the field before what is typed (the operator, 2026-11-30,
      // of Zillow's bar: "how filters are accessed ... from the same search bar"). A filter
      // only the funnel's drop-down named once left a county answering "No profiles match".
      chipsBox = el("div", "chd-find__chips");
      chipsBox.setAttribute("data-chd-chips", "");
      chipsBox.hidden = true;
      find.appendChild(chipsBox);
      find.appendChild(search);
      strip.appendChild(find);
      strip.appendChild(tabBar);
      // A channel with nothing this field finds (a tree of taxa has its own search) shows
      // no field, and with one tab no strip: an empty box and a lone button say nothing.
      if (!findable.length) {
        find.hidden = true;
        if (tabs.length < 2) strip.hidden = true;
      }
    }
    root.appendChild(strip);
    // THE FILTERS (the operator, 2026-11-26): no boxes on the page. The one search answers in
    // chunks — places, services, trades — each row wearing its glyph, and a row picked is a
    // filter that leaves the tab where it is. The funnel at the field's end is dark while any
    // filter is on, and drops them down, each named for its kind, each with its x.
    var filterSpecs = declaredOnly && membersTab ? (channel.filters || []).filter(function (f) {
      return !asText(f.tab) || !!specs[asText(f.tab)];
    }) : [];
    if (filterSpecs.length && search) {
      // What the one field finds (its answers say the rest). The field has a row of its own
      // on a phone now, so the words are not cut ("Place, service, trad", the handoff's review).
      search.placeholder = CHD_FIND_SAYS;
      search.setAttribute("aria-label", "Search places, services, trades and names");
    }
    var STATE_KEYS = { place: "place", kind: "klass", trade: "trade" };
    var FILTER_NOUN = { place: "Place", kind: "Service", trade: "Trade" };
    var finder = payload.finder || {};
    var placeNames = {};
    (finder.places || []).forEach(function (pl) { placeNames[asText(pl[0])] = asText(pl[1]); });
    // Every kind under a classes tab, as an answer: its lens, its glyph and the path above it.
    var kinds = [];
    var endings = chdEndings(sections);
    tabs.forEach(function (name) {
      if (!specs[name] || specs[name].kind !== "classes" || !sections[name]) return;
      var nodes = sections[name].nodes || [];
      var byId = {};
      nodes.forEach(function (n) { byId[asText(n.id)] = n; });
      nodes.forEach(function (n) {
        if (!asText(n.parent)) return;
        var path = [];
        for (var up = byId[asText(n.parent)]; up && asText(up.parent); up = byId[asText(up.parent)]) {
          path.unshift(chdLens(up.label));
        }
        var above = byId[asText(n.parent)];
        kinds.push({ id: asText(n.id), label: chdKindName(n.label, above && above.label, endings[asText(n.id)]),
                     icon: asText(n.icon), path: path.join(" \u203a ") });
      });
    });
    function specOf(key) {
      return filterSpecs.filter(function (f) { return asText(f.key) === key; })[0] || null;
    }
    function pickOf(key) { return declared.state[STATE_KEYS[key] || key]; }
    function kindOf(id) { return kinds.filter(function (n) { return n.id === asText(id); })[0] || null; }
    function tradeOf(id) {
      return (finder.trades || []).filter(function (t) { return asText(t.id) === asText(id); })[0] || null;
    }
    function glyphOf(key, id) {
      var own = key === "kind" ? kindOf(id) : key === "trade" ? tradeOf(id) : null;
      var spec = specOf(key);
      return chdFace(icons[asText(own ? own.icon : spec && spec.icon)], "");
    }
    function hit(tag, glyph, name, sub) {
      var it = el(tag, "chd-hit");
      var dot = el("span", "chd-hit__dot");
      dot.innerHTML = glyph || "";
      it.appendChild(dot);
      var words = el("span", "chd-hit__words");
      words.appendChild(el("span", "chd-hit__name", name));
      if (sub) words.appendChild(el("span", "chd-hit__sub", sub));
      it.appendChild(words);
      return it;
    }
    var pop = null;
    var funnel = null;
    var funnelCount = null;
    var popMode = "";
    if (filterSpecs.length && find) {
      funnel = el("button", "chd-funnel");
      funnel.type = "button";
      funnel.setAttribute("data-chd-funnel", "");
      funnel.setAttribute("aria-haspopup", "dialog");
      funnel.setAttribute("aria-expanded", "false");
      funnel.innerHTML = chdFace(icons[asText(channel.funnel)], "") || CHD_FUNNEL;
      funnelCount = el("span", "chd-funnel__n");
      funnelCount.setAttribute("aria-hidden", "true");
      funnelCount.hidden = true;
      funnel.appendChild(funnelCount);
      funnel.addEventListener("click", function () {
        if (popMode === "filters") closePop(); else openFilters();
      });
      find.appendChild(funnel);
      pop = el("div", "chd-pop");
      pop.hidden = true;
      pop.addEventListener("keydown", function (e) {
        var rows = Array.prototype.slice.call(pop.querySelectorAll("button"));
        var at = rows.indexOf(document.activeElement);
        if (e.key === "ArrowDown" && rows.length) { e.preventDefault(); rows[Math.min(at + 1, rows.length - 1)].focus(); }
        else if (e.key === "ArrowUp") {
          e.preventDefault();
          if (at > 0) rows[at - 1].focus(); else search.focus();
        }
      });
      strip.appendChild(pop);
      // Escape, anywhere in the bar, closes what dropped down and returns to what opened it.
      strip.addEventListener("keydown", function (e) {
        if (e.key !== "Escape" || !popMode) return;
        e.preventDefault();
        var from = popMode === "filters" ? funnel : search;
        closePop();
        from.focus();
      });
      search.addEventListener("keydown", function (e) {
        if (e.key === "ArrowDown" && popMode) {
          var first = pop.querySelector("button");
          if (first) { e.preventDefault(); first.focus(); }
        } else if (e.key === "Enter" && popMode === "answers") {
          var top = pop.querySelector("[data-chd-hit]");
          if (top) { e.preventDefault(); top.click(); }
        }
      });
      var away = function (e) {
        if (!root.isConnected) { document.removeEventListener("pointerdown", away, true); return; }
        if (popMode && !strip.contains(e.target)) closePop();
      };
      document.addEventListener("pointerdown", away, true);
    }
    function closePop() {
      if (!pop) return;
      popMode = "";
      pop.hidden = true;
      pop.innerHTML = "";
      funnel.setAttribute("aria-expanded", "false");
    }
    function showPop(mode, label) {
      popMode = mode;
      pop.innerHTML = "";
      pop.setAttribute("data-chd-pop", mode);
      pop.setAttribute("role", mode === "filters" ? "dialog" : "listbox");
      pop.setAttribute("aria-label", label);
      pop.hidden = false;
      funnel.setAttribute("aria-expanded", mode === "filters" ? "true" : "false");
    }
    function filtersOn() {
      return filterSpecs.filter(function (f) { return !!pickOf(asText(f.key)); });
    }
    function removeFilter(key) {
      declared.state[STATE_KEYS[key]] = null;
      declared.changed();
    }
    function paintFunnel() {
      if (!funnel) return;
      var on = filtersOn();
      funnel.classList.toggle("is-on", on.length > 0);
      funnel.setAttribute("aria-label", on.length ? "Filters, " + on.length + " on" : "Filters, none on");
      funnel.title = funnel.getAttribute("aria-label");
      funnelCount.textContent = on.length ? String(on.length) : "";
      funnelCount.hidden = !on.length;
      paintChips(on);
      if (popMode === "filters") openFilters({ quiet: true });
    }
    // As many chips as the field has room for (one on a phone's), then "+n more", which drops
    // every filter down with its x.
    function paintChips(on) {
      if (!chipsBox) return;
      chipsBox.innerHTML = "";
      chipsBox.hidden = !on.length;
      find.classList.toggle("has-chips", on.length > 0);
      if (!on.length) {
        search.placeholder = CHD_FIND_SAYS;
        return;
      }
      var room = (find.clientWidth || 0) >= 520 ? 2 : 1;
      // A phone's field holds one chip and a count; the words wait for room.
      search.placeholder = room > 1 ? "Add a filter" : "";
      on.slice(0, room).forEach(function (f) {
        var key = asText(f.key);
        var pick = pickOf(key);
        var chip = el("button", "chd-chip chd-chip--in");
        chip.type = "button";
        chip.setAttribute("data-chd-chip", key);
        chip.setAttribute("aria-label", "Remove " + asText(pick.label));
        chip.appendChild(el("span", "chd-chip__label", asText(pick.label)));
        chip.appendChild(el("span", "chd-chip__x", "\u00d7"));
        chip.addEventListener("click", function () {
          removeFilter(key);
          settling = true;
          search.focus();
          settling = false;
        });
        chipsBox.appendChild(chip);
      });
      if (on.length > room) {
        var left = on.length - room;
        var more = el("button", "chd-chip chd-chip--more", "+" + left + (room > 1 ? " more" : ""));
        more.type = "button";
        more.setAttribute("data-chd-chip-more", "");
        more.setAttribute("aria-label", left + " more " + (left === 1 ? "filter" : "filters"));
        more.setAttribute("aria-haspopup", "dialog");
        more.addEventListener("click", function () { openFilters(); });
        chipsBox.appendChild(more);
      }
    }
    // The funnel's drop-down: what is filtering, each named for its kind, each with its x.
    function openFilters(opts) {
      opts = opts || {};
      var on = filtersOn();
      var recent = recentPicks().filter(function (r) {
        var now = pickOf(r.key);
        return !now || asText(now.id) !== r.id;
      });
      // Focus alone drops nothing down when there is nothing to show.
      if (opts.quiet && !on.length && !recent.length) { closePop(); return; }
      showPop("filters", "Filters");
      if (on.length) pop.appendChild(el("p", "chd-pop__head", "On"));
      if (!on.length && !recent.length) {
        pop.appendChild(el("p", "chd-pop__empty", "No filters yet. Search for a place, a service or a trade."));
      }
      on.forEach(function (f) {
        var key = asText(f.key);
        var pick = pickOf(key);
        var kind = key === "kind" ? kindOf(pick.id) : null;
        var it = hit("div", glyphOf(key, pick.id), asText(pick.label),
                     FILTER_NOUN[key] || key);
        it.setAttribute("data-chd-applied", key);
        var x = el("button", "chd-hit__x", "\u00d7");
        x.type = "button";
        x.setAttribute("aria-label", "Remove " + asText(pick.label));
        x.addEventListener("click", function () {
          declared.state[STATE_KEYS[key]] = null;
          declared.changed();
          var next = pop.querySelector(".chd-hit__x");
          (next || funnel).focus();
        });
        it.appendChild(x);
        pop.appendChild(it);
      });
      if (on.length > 1) {
        var all = el("button", "chd-pop__clear", "Clear all");
        all.type = "button";
        all.addEventListener("click", function () {
          Object.keys(STATE_KEYS).forEach(function (key) { declared.state[STATE_KEYS[key]] = null; });
          declared.changed();
          funnel.focus();
        });
        pop.appendChild(all);
      }
      if (recent.length) {
        var group = el("div", "chd-pop__chunk");
        group.setAttribute("data-chd-chunk", "recent");
        group.setAttribute("role", "group");
        group.setAttribute("aria-label", "Recent");
        group.appendChild(el("p", "chd-pop__head", "Recent"));
        recent.forEach(function (r) {
          var it = hit("button", glyphOf(r.key, r.id), r.label, FILTER_NOUN[r.key] || r.key);
          it.type = "button";
          it.setAttribute("data-chd-recent", r.key + ":" + r.id);
          it.addEventListener("click", function () { apply(r.key, { id: r.id, label: r.label }); });
          group.appendChild(it);
        });
        pop.appendChild(group);
      }
    }
    // The visitor's last picks on this channel, newest first: this browser's own convenience,
    // so nothing is lost when storage refuses.
    var RECENT_KEY = "micyte.chd.recent." + (asText(channel.channel_id) || asText(channel.label) || "channel");
    function recentPicks() {
      try {
        var list = JSON.parse(window.localStorage.getItem(RECENT_KEY) || "[]");
        return Array.isArray(list) ? list.filter(function (r) {
          return r && specOf(asText(r.key)) && asText(r.id) && asText(r.label);
        }).slice(0, 5) : [];
      } catch (_e) { return []; }
    }
    function remember(key, pick) {
      try {
        var list = recentPicks().filter(function (r) { return !(r.key === key && r.id === asText(pick.id)); });
        list.unshift({ key: key, id: asText(pick.id), label: asText(pick.label) });
        window.localStorage.setItem(RECENT_KEY, JSON.stringify(list.slice(0, 5)));
      } catch (_e) { /* a private window: the drop-down shows what is on */ }
    }
    // What is typed, answered in chunks: the places, services and trades it names, the best
    // six of each (a name that STARTS with it first, then a word that does).
    function norm(text) { return asText(text).toLowerCase().replace(/_/g, " "); }
    // Ranked: the whole of what was typed starting the name, starting a word of it, inside it;
    // then (``finds``) a name and path holding each word typed.
    function best(list, labelOf, q, finds) {
      return list.map(function (x) {
        var name = norm(labelOf(x));
        var at = name.indexOf(q);
        var rank = at < 0 ? -1 : at === 0 ? 0 : name.indexOf(" " + q) >= 0 ? 1 : 2;
        return [rank < 0 && finds && finds(x) ? 3 : rank, x];
      }).filter(function (r) { return r[0] >= 0; })
        .sort(function (a, b) { return a[0] - b[0]; }).slice(0, 6).map(function (r) { return r[1]; });
    }
    function openAnswers() {
      if (!pop) return;
      var typed = declared.state.q.trim();
      var q = norm(typed);
      if (!q) { if (popMode === "answers") closePop(); return; }
      showPop("answers", "Filters to add");
      var chunks = [
        ["place", "Places", best(finder.places || [], function (pl) { return pl[1]; }, q).map(function (pl) {
          var msn = asText(pl[0]);
          var county = msn.split("-").slice(0, 5).join("-");
          return { id: msn, label: asText(pl[1]),
                   sub: county !== msn ? "In " + (placeNames[county] || "its county") : "The whole county" };
        })],
        ["kind", "Services", best(kinds, function (n) { return n.label; }, q, function (n) {
          return chdKindFinds(chdWords(q), n.label, n.path);
        }).map(function (n) {
          return { id: n.id, label: n.label, sub: n.path };
        })],
        ["trade", "Trades", best(finder.trades || [], function (t) { return chdLens(t.label); }, q).map(function (t) {
          return { id: asText(t.id), label: chdLens(t.label), sub: "Trade" };
        })],
      ];
      var any = false;
      chunks.forEach(function (chunk) {
        var key = chunk[0];
        if (!specOf(key) || !chunk[2].length) return;
        any = true;
        var group = el("div", "chd-pop__chunk");
        group.setAttribute("data-chd-chunk", key);
        group.setAttribute("role", "group");
        group.setAttribute("aria-label", chunk[1]);
        group.appendChild(el("p", "chd-pop__head", chunk[1]));
        chunk[2].forEach(function (x) {
          var it = hit("button", glyphOf(key, x.id), x.label, x.sub);
          it.type = "button";
          it.setAttribute("role", "option");
          it.setAttribute("data-chd-hit", key + ":" + x.id);
          it.addEventListener("click", function () { apply(key, { id: x.id, label: x.label }); });
          group.appendChild(it);
        });
        pop.appendChild(group);
      });
      // And the members it names, each by its logo: picked, its page opens (a page is
      // somewhere to go, not a filter).
      var named = membersTab && sections[membersTab]
        ? best(sections[membersTab].members || [], function (c) { return c.title; }, q).slice(0, 4) : [];
      if (named.length) {
        any = true;
        var group = el("div", "chd-pop__chunk");
        group.setAttribute("data-chd-chunk", "member");
        group.setAttribute("role", "group");
        var many = asText(specs[membersTab].label) || "Profiles";
        group.setAttribute("aria-label", many);
        group.appendChild(el("p", "chd-pop__head", many));
        named.forEach(function (card) {
          var where = (card.places || []).map(function (pl) { return pl.label; }).join(", ");
          var it = hit("button", "", asText(card.title),
                       [chdLens(card.trade), where].filter(Boolean).join(", "));
          var dot = it.querySelector(".chd-hit__dot");
          dot.classList.add("chd-hit__dot--face");
          if ((card.face || {}).src || (card.face || {}).icon) chdPicture(dot, payload, card, icons);
          else chdLetters(dot, card);
          it.type = "button";
          it.setAttribute("role", "option");
          it.setAttribute("data-chd-hit", "member:" + asText(card.slot));
          it.addEventListener("click", function () { visit(card); });
          group.appendChild(it);
        });
        pop.appendChild(group);
      }
      if (!any) {
        pop.appendChild(el("p", "chd-pop__empty", "Nothing here matches \u201c" + typed + "\u201d."));
      }
    }
    // A member picked from the answers: what was typed is spent, and its page opens.
    function visit(card) {
      declared.state.q = "";
      search.value = "";
      find.classList.remove("is-typing");
      closePop();
      if (declared.query[membersTab]) declared.query[membersTab]();
      declared.state.open = asText(card.slot);
      showTab(membersTab);
      declared.changed();
    }
    // A pick from the answers: the filter is on, what was typed is spent, the tab stays --
    // except a place picked over the map, which does what tapping that county does and
    // opens its members: the map has nothing more to say of a county already picked
    // (live, 2026-12-01: Summit County picked from the bar left the map asking for one).
    function apply(key, pick) {
      remember(key, pick);
      declared.state[STATE_KEYS[key]] = pick;
      declared.state.q = "";
      search.value = "";
      find.classList.remove("is-typing");
      closePop();
      var map = specs[current];
      var to = key === "place" && map && map.kind === "places"
        ? asText((sections[current] || {}).members_tab) : "";
      if (to && panes[to]) showTab(to);
      declared.changed();
      if (declared.query[current]) declared.query[current]();
      settling = true;
      search.focus();
      settling = false;
    }
    paintFunnel();

    function refetch(params) {
      var endpoint = asText(payload.refresh_endpoint);
      // The tab travels with the request. It used to be the literal "demand",
      // which was true while demand was the only tab that fetched; a second one
      // makes a hardcoded tab a way to ask for one thing and be handed another.
      var wanted = asText(params.tab) || "demand";
      // Answered from the binary this channel publishes, once it has been fetched,
      // verified against its citation and shown to agree with the instance. This is
      // what the fetch was FOR: a market, day or product pick is a question about
      // data the reader is already holding. Only demand — profiles and taxonomy read
      // declared sources from other sandboxes, which this artifact does not carry.
      if (wanted === "demand" && _armed(payload)) {
        renderChannelSession(_localPayload(payload, params), bodyNode);
        return;
      }
      if (!endpoint) return;
      var query = "?channel_tab=" + encodeURIComponent(wanted) +
        "&market=" + encodeURIComponent(params.market || "") +
        "&day=" + encodeURIComponent(params.day || "") +
        "&product=" + encodeURIComponent(params.product || "");
      bodyNode.setAttribute("aria-busy", "true");
      fetch(endpoint + query, { credentials: "same-origin" })
        .then(function (response) {
          if (!response.ok) throw new Error("session fetch failed: " + response.status);
          return response.json();
        })
        .then(function (next) {
          next.refresh_endpoint = payload.refresh_endpoint;
          next.active_tab = wanted;
          // Carry forward every deferred section this render already holds. A
          // day pick asks for demand, so the answer legitimately arrives with an
          // unbuilt tree — dropping it would re-fetch a quarter of a megabyte
          // every time somebody changed the day.
          DEFERRED_SECTIONS.forEach(function (name) {
            if (isDeferred(next, name) && !isDeferred(payload, name) && payload[name]) {
              next[name] = payload[name];
            }
          });
          renderChannelSession(next, bodyNode);
        })
        .catch(function (err) {
          bodyNode.removeAttribute("aria-busy");
          var what = wanted === "demand" ? "that day" : "the " + wanted + " tab";
          var note = el("p", "ide-visualizationPanel__error",
            "Couldn’t load " + what + ": " + (err && err.message ? err.message : String(err)));
          root.insertBefore(note, strip.nextSibling);
        });
    }

    tabs.forEach(function (tabName) {
      var pane = el("section", "channel-session__pane");
      pane.hidden = tabName !== active;
      var spec = specs[tabName];
      var draw = spec && sections[tabName] ? DECLARED_KINDS[asText(spec.kind)] : null;
      if (draw) {
        chdStyle();
        draw(payload, sections[tabName], pane, declaredFor(tabName));
      } else if (spec) {
        pane.appendChild(el("p", "channel-session__empty",
          "This viewer does not draw a " + asText(spec.kind) + " tab yet."));
      } else if (tabName === "demand") renderDemand(payload, pane, refetch);
      else if (tabName === "supply") renderSupply(payload, pane);
      else if (tabName === "profiles") renderProfiles(payload, pane);
      else if (tabName === "taxonomy") renderTaxonomy(payload, pane);
      else pane.appendChild(el("p", "channel-session__empty", "Unknown tab: " + tabName));
      panes[tabName] = pane;
      root.appendChild(pane);
    });
    declared.chrome();

    var coverageLine = renderCoverage(payload, root);
    // LIST YOUR BUSINESS (2026-12-08, the owner's screen 03). Drawn where the host names a
    // place to ask for a listing (`payload.listing`, the same place the channel's public page
    // links), so nothing new is posted to. The drawing says a listing is free; it is said
    // here only when a free account can publish one, and today a listing is made by the
    // channel's host (decision 6S), so the line asks and promises no price.
    var listing = payload.listing || {};
    if (asText(listing.href)) {
      var ask = el("aside", "channel-session__listing");
      ask.setAttribute("data-channel-listing", "");
      var askWords = el("p", "channel-session__listingText");
      askWords.appendChild(el("strong", "", "List your business"));
      askWords.appendChild(el("span", "", "Ask for a listing on " +
        (asText(identity.label) || asText(channel.label) || "this channel") + "."));
      ask.appendChild(askWords);
      var askGo = el("a", "channel-session__listingGo", "Ask for one");
      askGo.href = asText(listing.href);
      askGo.target = "_blank";
      askGo.rel = "noopener";
      ask.appendChild(askGo);
      root.appendChild(ask);
    }
    bodyNode.appendChild(root);

    // Last, and never blocking: the page is already rendered and complete. If the
    // binary arrives and agrees, the NEXT pick is answered without the wire; if it
    // never arrives, nothing about this render was waiting on it.
    armProjection(payload, coverageLine);
  }

  // ---- DECLARED TABS (operator, 2026-11-21) ----------------------------------
  //
  // "It doesn't seem like there is an automatic software core that adheres to updating ui
  // upon new realities. I don't like one off design." A channel its sandbox DECLARES names
  // what each tab IS (`channel.tab_specs`): members, classes, places, or soon. These four
  // draw every such channel, so a new channel is a document, not a page; the tab NAMES of
  // the older classed channels (demand, supply, profiles, taxonomy) still dispatch below.
  //
  // One state per render: the place and class a visitor picked, what they typed, and the
  // member they opened. A pick on the map or the class tree lands on the members tab with
  // that filter set; a member opens as a page the "‹ Search" link backs out of.
  //
  // Its stylesheet travels with it, as the domain graph's does, and takes a page's colours
  // through the same `--pdg-*` custom properties.
  var CHD_CSS = [
    ".chd-bar{display:flex;flex-wrap:wrap;align-items:center;gap:8px}",
    ".chd-search{flex:1 1 220px;min-width:0;box-sizing:border-box;height:36px;padding:0 12px;border:1px solid var(--pdg-line,currentColor);border-radius:3px;background:var(--pdg-paper,transparent);color:inherit;font:inherit;font-size:14px}",
    ".chd-chip{display:inline-flex;align-items:center;gap:6px;max-width:100%;box-sizing:border-box;padding:3px 10px;border:1px solid var(--pdg-line,currentColor);border-radius:999px;background:none;color:inherit;font:inherit;font-size:12px;line-height:1.4;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}",
    "button.chd-chip{cursor:pointer}",
    ".chd-chip.is-on{border-color:var(--pdg-accent,currentColor);color:var(--pdg-accent,currentColor);font-weight:600}",
    ".chd-chip__x{font-size:14px;line-height:1;opacity:.8}",
    ".chd-count{margin:0;font-size:12px;opacity:.75}",
    ".chd-grid{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:12px}",
    // A RESULT (2026-11-26): the member's logo at the left, its name, its trade with the
    // trade's glyph, where it works, and its first services as the page draws them.
    ".chd-grid--results{grid-template-columns:repeat(auto-fill,minmax(min(100%,330px),1fr));gap:10px}",
    ".chd-result{display:grid;grid-template-columns:56px minmax(0,1fr);column-gap:14px;row-gap:4px;align-items:start;width:100%;height:100%;box-sizing:border-box;padding:14px;border:1px solid var(--pdg-line,currentColor);border-radius:6px;background:var(--pdg-paper,transparent);color:inherit;font:inherit;text-align:left;cursor:pointer}",
    "@media (hover: hover) { .chd-result:hover {border-color:var(--pdg-ink,currentColor)} }",
    ".chd-result:focus-visible{outline:2px solid var(--pdg-accent,Highlight);outline-offset:2px}",
    ".chd-result__logo{grid-row:1/span 4;width:56px;height:56px;box-sizing:border-box;border:1.5px solid var(--pdg-ink,currentColor);border-radius:50%;overflow:hidden;display:flex;align-items:center;justify-content:center;font-size:22px;font-weight:600;background:var(--pdg-paper,transparent);color:var(--pdg-ink,currentColor)}",
    ".chd-result__logo img{width:100%;height:100%;object-fit:cover;display:block}",
    ".chd-result__logo[data-chd-face=logo]{background:#fff}",
    ".chd-result__logo[data-chd-face=logo] img{object-fit:contain;padding:5px;box-sizing:border-box}",
    ".chd-result__logo svg{width:58%;height:58%}",
    // A monogram of up to three letters sits in the circle an initial was sized for.
    ".chd-mark--long{font-size:.68em;letter-spacing:.02em}",
    "[data-chd-face=mark][data-chd-brand]{background:var(--chd-brand);color:var(--chd-brand-ink);border-color:var(--chd-brand)}",
    ".chd-result__name{font-size:16px;font-weight:600;line-height:1.25;overflow-wrap:anywhere}",
    ".chd-result__trade{display:flex;align-items:center;gap:6px;font-size:13px;font-weight:600;color:var(--pdg-ink,currentColor)}",
    ".chd-result__trade svg{width:18px;height:18px;flex:none}",
    ".chd-result__where{font-size:12px;opacity:.75;line-height:1.35}",
    ".chd-result__svcs{display:flex;flex-wrap:wrap;gap:4px;margin-top:6px}",
    ".chd-svc{display:inline-flex;align-items:center;gap:6px;max-width:100%;box-sizing:border-box;padding:2px 9px 2px 3px;border-radius:2px;background:var(--pdg-ink,#333);color:var(--pdg-paper,#fff);font-size:12px;line-height:20px;white-space:nowrap}",
    ".chd-svc svg{width:16px;height:16px;flex:none;padding:1px;border-radius:50%;background:color-mix(in srgb,var(--pdg-paper,#fff) 70%,var(--pdg-ink,#333));color:var(--pdg-ink,#333)}",
    ".chd-svc--more{padding:1px 8px;background:none;color:var(--pdg-ink,currentColor);border:1px solid var(--pdg-ink,currentColor)}",
    // THE FINDER: one field, the funnel inside its right end, and what it drops down.
    ".chd-find{position:relative;flex:1 1 auto;min-width:0;display:flex;align-items:center;gap:6px;box-sizing:border-box;min-height:36px;padding:0 44px 0 0;border:1px solid var(--pdg-line,currentColor);border-radius:3px;background:var(--pdg-paper,transparent)}",
    ".chd-find[hidden],.chd-controls[hidden]{display:none}",
    ".chd-find:focus-within{border-color:var(--pdg-ink,currentColor)}",
    ".chd-find .chd-search{flex:1 1 60px;width:auto;min-width:60px;border:0;background:none;outline:none}",
    ".chd-find.has-chips .chd-search{flex-basis:20px;min-width:20px;padding-left:4px}",
    // Each filter on, a chip in the field (Zillow's bar, in this page's ink); "+n more" drops
    // them all down. While something is typed the field is the typing's; the list shows them.
    ".chd-find__chips{display:flex;align-items:center;gap:4px;min-width:min-content;flex:0 1 auto;padding-left:4px}",
    ".chd-find__chips[hidden],.chd-find.is-typing .chd-find__chips{display:none}",
    ".chd-chip--in{flex:0 1 auto;min-width:72px;max-width:190px;padding:3px 6px 3px 10px;border-color:var(--pdg-ink,currentColor);background:var(--pdg-ink,CanvasText);color:var(--pdg-paper,Canvas);font-weight:600}",
    ".chd-chip--in .chd-chip__label{min-width:0;overflow:hidden;text-overflow:ellipsis}",
    ".chd-chip--in .chd-chip__x{flex:none;font-size:15px}",
    ".chd-chip--more{flex:none;padding:3px 9px;font-weight:600}",
    ".chd-chip--in:focus-visible,.chd-chip--more:focus-visible{outline:2px solid var(--pdg-accent,Highlight);outline-offset:1px}",
    // The funnel is the field's one button; the browser's own clear would crowd a phone's.
    ".chd-find .chd-search::-webkit-search-cancel-button{-webkit-appearance:none;appearance:none;display:none}",
    ".chd-funnel{position:absolute;top:3px;right:3px;bottom:3px;width:34px;display:inline-flex;align-items:center;justify-content:center;padding:0;border:0;border-radius:2px;background:none;color:var(--pdg-ink,currentColor);cursor:pointer}",
    ".chd-funnel svg{width:20px;height:20px;display:block}",
    ".chd-funnel.is-on{background:var(--pdg-ink,CanvasText);color:var(--pdg-paper,Canvas)}",
    ".chd-funnel__n{position:absolute;top:-7px;right:-7px;min-width:17px;height:17px;box-sizing:border-box;padding:0 4px;border-radius:9px;border:1.5px solid var(--pdg-paper,Canvas);background:var(--pdg-accent,var(--pdg-ink,CanvasText));color:var(--pdg-paper,Canvas);font-size:10px;font-weight:700;line-height:14px;text-align:center}",
    ".chd-funnel__n[hidden]{display:none}",
    ".chd-empty{display:flex;flex-wrap:wrap;align-items:center;gap:6px;margin:0}",
    ".chd-funnel:focus-visible{outline:2px solid var(--pdg-accent,Highlight);outline-offset:2px}",
    ".chd-pop{position:absolute;z-index:30;left:0;top:calc(100% - 4px);width:min(100%,460px);max-height:min(70vh,520px);overflow:auto;box-sizing:border-box;padding:6px 0;border:1.5px solid var(--pdg-ink,currentColor);border-radius:6px;background:var(--pdg-paper,Canvas);color:var(--pdg-ink,CanvasText);box-shadow:0 10px 28px color-mix(in srgb,var(--pdg-ink,#000) 22%,transparent)}",
    ".chd-pop[hidden]{display:none}",
    ".chd-pop__chunk+.chd-pop__chunk{margin-top:4px;padding-top:4px;border-top:1px solid var(--pdg-line,currentColor)}",
    ".chd-pop__head{margin:0;padding:8px 14px 4px;font-size:12px;font-weight:600;opacity:.7}",
    ".chd-pop__empty{margin:0;padding:12px 14px;font-size:13px;line-height:1.45}",
    ".chd-pop__clear{display:block;margin:4px 8px 2px auto;padding:6px 8px;border:0;background:none;color:inherit;font:inherit;font-size:13px;font-weight:600;text-decoration:underline;cursor:pointer}",
    ".chd-hit{display:flex;align-items:center;gap:12px;width:100%;box-sizing:border-box;min-height:48px;padding:6px 14px;border:0;background:none;color:inherit;font:inherit;text-align:left}",
    "button.chd-hit{cursor:pointer}",
    "button.chd-hit:focus-visible {background:color-mix(in srgb,var(--pdg-ink,#333) 8%,transparent);outline:none}@media (hover: hover) { button.chd-hit:hover {background:color-mix(in srgb,var(--pdg-ink,#333) 8%,transparent);outline:none} }",
    ".chd-hit__dot{flex:none;width:34px;height:34px;box-sizing:border-box;border:1.5px solid var(--pdg-ink,currentColor);border-radius:50%;display:flex;align-items:center;justify-content:center;background:color-mix(in srgb,var(--pdg-ink,#333) 6%,var(--pdg-paper,#fff))}",
    ".chd-hit__dot svg{width:20px;height:20px;display:block}",
    ".chd-hit__dot--face{overflow:hidden;font-size:14px;font-weight:600}",
    ".chd-hit__dot--face[data-chd-face=logo]{background:#fff}",
    ".chd-hit__dot--face img{width:100%;height:100%;object-fit:contain;display:block}",
    ".chd-hit__words{display:flex;flex-direction:column;min-width:0}",
    ".chd-hit__name{font-size:14px;font-weight:600;overflow-wrap:anywhere}",
    ".chd-hit__sub{font-size:12px;opacity:.72}",
    ".chd-hit__x{flex:none;margin-left:auto;width:36px;height:36px;border:0;border-radius:50%;background:none;color:inherit;font:inherit;font-size:22px;line-height:1;cursor:pointer}",
    "@media (hover: hover) { .chd-hit__x:hover {background:color-mix(in srgb,var(--pdg-ink,#333) 10%,transparent)} }",
    ".chd-hit__x:focus-visible,.chd-pop__clear:focus-visible{outline:2px solid var(--pdg-accent,Highlight);outline-offset:1px}",
    ".chd-card{display:flex;flex-direction:column;gap:8px;width:100%;height:100%;box-sizing:border-box;padding:0 0 12px;border:1px solid var(--pdg-line,currentColor);border-radius:4px;background:var(--pdg-paper,transparent);color:inherit;font:inherit;text-align:left;cursor:pointer;overflow:hidden}",
    "@media (hover: hover) { .chd-card:hover {border-color:var(--pdg-accent,currentColor)} }",
    ".chd-card:focus-visible,.chd-back:focus-visible,.chd-chip:focus-visible,.chd-map path:focus-visible{outline:2px solid var(--pdg-accent,Highlight);outline-offset:2px}",
    ".chd-card__photo{display:block;width:100%;aspect-ratio:16/10;object-fit:cover;background:var(--pdg-line,#ccc)}",
    ".chd-card__blank{display:flex;align-items:center;justify-content:center;width:100%;aspect-ratio:4/1;font-size:30px;font-weight:600;opacity:.55;border-bottom:1px solid var(--pdg-line,currentColor)}",
    ".chd-card__title{margin:0 12px;font-size:15px;font-weight:600;line-height:1.3}",
    ".chd-card__where{margin:-4px 12px 0;font-size:12px;opacity:.75}",
    ".chd-card__kinds{display:flex;flex-wrap:wrap;gap:4px;margin:0 12px}",
    ".chd-back{align-self:flex-start;padding:4px 0;border:0;background:none;color:var(--pdg-accent,inherit);font:inherit;font-size:14px;cursor:pointer}",
    ".chd-back--bar{flex:1 1 auto;align-self:stretch;min-width:0;display:flex;align-items:center;padding:0 4px;color:inherit;opacity:.72;font-size:16px}",
    ".chd-back[hidden],.chd-search[hidden]{display:none}",
    ".chd-back:focus-visible,.chd-pill:focus-visible{outline:2px solid var(--pdg-accent,Highlight);outline-offset:1px}",
    // A member's PAGE (the operator's mock-up, 2026-11-28). Its lines say how much they
    // close off: the controls above are a REGION (2px ink, edge to edge); the facts band and a
    // part that opens onto its own sections are 1.5px ink, floating 6px in from the edges; a
    // part that is one row of buttons is a hairline in the line colour.
    ".chd-page{position:relative;display:flex;flex-direction:column;max-width:720px}",
    // The trade, as a BOOKMARK hanging from the controls' line at the page's right edge (the
    // strip's on a phone; on a desk, its column's, so it stays with what it names).
    ".chd-page__mark{position:absolute;top:0;right:0;z-index:1;margin:0;max-width:min(62%,300px);box-sizing:border-box;padding:3px 10px 4px;border-radius:0 0 0 3px;background:var(--pdg-ink,#464646);color:var(--pdg-paper,#fff);font-size:13px;font-weight:500;letter-spacing:.01em;line-height:1.3;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}",
    ".chd-declared .chd-page__mark{top:calc(-1 * var(--chd-under-strip))}",
    ".chd-page__head{display:flex;align-items:center;gap:18px;padding:8px 0 16px}",
    ".chd-page--marked .chd-page__head{padding-top:16px}",
    ".chd-page__facts{display:flex;flex-direction:column;margin:0 6px;border-top:1.5px solid var(--pdg-ink,currentColor);border-bottom:1.5px solid var(--pdg-ink,currentColor)}",
    ".chd-facts{display:flex;flex-wrap:wrap;gap:8px;padding:9px 2px}",
    ".chd-facts+.chd-facts{border-top:1.5px solid var(--pdg-ink,currentColor)}",
    ".chd-fact{display:inline-flex;align-items:center;gap:7px;min-height:30px;max-width:100%;box-sizing:border-box;padding:3px 10px 3px 7px;border:1.5px solid var(--pdg-ink,currentColor);border-radius:2px;color:var(--pdg-ink,currentColor);font-size:14px;line-height:1.25;overflow-wrap:anywhere}",
    ".chd-fact svg{width:17px;height:17px;flex:none;display:block}",
    ".chd-page__part{display:flex;flex-direction:column;gap:12px;margin:26px 6px 0}",
    ".chd-page__part>h4{margin:0;padding:0 0 8px 6px;font-size:16px;font-weight:600;border-bottom:1px solid var(--pdg-line,currentColor)}",
    ".chd-page__part--region>h4{border-bottom:1.5px solid var(--pdg-ink,currentColor)}",
    ".chd-pills{display:flex;flex-wrap:wrap;gap:6px}",
    // A business's people: a ring for each face, the name with the principal marked, the
    // kinds of work under it.
    ".chd-people{list-style:none;margin:0;padding:0 2px;display:flex;flex-direction:column;gap:10px}",
    ".chd-person{display:flex;align-items:flex-start;gap:12px}",
    ".chd-person__face{flex:none;width:44px;height:44px;border:1.5px solid currentColor;border-radius:50%;overflow:hidden;background:var(--pdg-paper,transparent)}",
    ".chd-person__face img{width:100%;height:100%;object-fit:cover;display:block}",
    ".chd-person__body{display:flex;flex-direction:column;gap:3px;min-width:0;padding-top:2px}",
    ".chd-person__name{margin:0;display:flex;flex-wrap:wrap;align-items:center;gap:4px 10px;font-size:15px;font-weight:600;overflow-wrap:anywhere}",
    ".chd-person__role{font-size:12px;font-weight:600;padding:1px 8px;border-radius:2px;background:var(--pdg-ink,#333);color:var(--pdg-paper,#fff)}",
    ".chd-person__work{margin:0;font-size:13px}",
    ".chd-person__bio{margin:0;font-size:14px;line-height:1.5;max-width:62ch}",
    ".chd-pill{display:inline-flex;align-items:center;gap:10px;min-height:38px;max-width:100%;box-sizing:border-box;padding:6px 14px 6px 8px;border-radius:2px;background:var(--pdg-ink,#333);color:var(--pdg-paper,#fff);font-size:14px;line-height:1.3;text-decoration:none;overflow-wrap:anywhere}",
    // A way to reach the member wears its own mark in the button's ink, not a badge.
    ".chd-pill--reach{gap:12px;padding:7px 16px 7px 12px}",
    ".chd-pill--reach .chd-pill__dot{width:22px;height:22px;background:none;color:inherit}",
    ".chd-pill--reach .chd-pill__dot svg{width:22px;height:22px}",
    "@media (hover: hover) { a.chd-pill:hover {background:color-mix(in srgb,var(--pdg-ink,#333) 82%,var(--pdg-accent,#36c))} }",
    ".chd-pill__dot{flex:none;display:inline-flex;align-items:center;justify-content:center;width:22px;height:22px;border-radius:50%;background:color-mix(in srgb,var(--pdg-paper,#fff) 70%,var(--pdg-ink,#333));color:var(--pdg-ink,#333)}",
    ".chd-pill__dot svg{width:16px;height:16px;display:block}",
    ".chd-face{flex:none;width:88px;height:88px;border:1.5px solid currentColor;border-radius:50%;overflow:hidden;display:flex;align-items:center;justify-content:center;font-size:34px;font-weight:600;background:var(--pdg-paper,transparent)}",
    ".chd-face img{width:100%;height:100%;object-fit:cover;display:block}",
    // A face drawn as a glyph sits inside the ring, not edge to edge as a photograph does.
    ".chd-face svg{width:52%;height:52%}",
    ".chd-card__blank svg{height:56%;width:auto}",
    ".chd-card__blank img{height:100%;width:auto;object-fit:contain}",
    ".chd-page__title{margin:0;font-size:26px;line-height:1.2;font-weight:600;overflow-wrap:anywhere}",
    ".chd-page__bio{margin:14px 6px 0;max-width:64ch;white-space:pre-line;line-height:1.5;overflow-wrap:anywhere}",
    ".chd-section{display:flex;flex-direction:column;gap:8px;padding-top:12px;border-top:1px solid var(--pdg-line,currentColor)}",
    ".chd-section h5{margin:0;font-size:13px;font-weight:600}",
    ".chd-section p{margin:0;font-size:14px;line-height:1.5;max-width:62ch}",
    ".chd-photos{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;max-width:520px}",
    ".chd-photos img{display:block;width:100%;aspect-ratio:1;object-fit:cover;border-radius:3px;background:var(--pdg-line,#ccc)}",
    ".chd-leaves{display:flex;gap:8px;overflow-x:auto;-webkit-overflow-scrolling:touch;padding:2px 2px 8px;scroll-snap-type:x proximity}",
    ".chd-leaves .chd-chip,.chd-leaves__item{flex:none;scroll-snap-align:start}",
    ".chd-leaves__item{display:flex}",
    ".chd-chip__n{opacity:.7;font-variant-numeric:tabular-nums}",
    ".chd-map{display:block;width:100%;height:auto;max-height:70vh}",
    ".chd-map path{fill:transparent;stroke:var(--pdg-line,currentColor);stroke-width:1;vector-effect:non-scaling-stroke;cursor:default}",
    ".chd-map path.is-counted{fill:var(--pdg-accent,currentColor);cursor:pointer}",
    "@media (hover: hover) { .chd-map path.is-counted:hover {stroke:var(--pdg-ink,currentColor);stroke-width:2} }",
    ".chd-map path.is-picked{stroke:var(--pdg-ink,currentColor);stroke-width:2.5}",
    ".chd-note{margin:0;font-size:13px;opacity:.75}",
    ".chd-soon{margin:24px 0;font-size:15px;opacity:.75}",
    // A TAXA TAB WEARS THE CHANNEL'S COLOURS. The Almanac's browser states its colours as
    // --alm-* tokens whose defaults are micyte.com's dark page; a channel is drawn on the
    // viewer's paper, where those defaults are light ink on a light ground (measured
    // 2026-12-28: 1.05:1). Two classes, so this holds whichever stylesheet arrives last.
    ".chd-taxa.alm{--alm-ink:var(--pdg-ink,#464646);--alm-dim:color-mix(in srgb,var(--pdg-ink,#464646) 82%,var(--pdg-paper,#f0eedc));--alm-rule:var(--pdg-line,#afafaa);--alm-well:color-mix(in srgb,var(--pdg-ink,#464646) 7%,var(--pdg-paper,#f0eedc));--alm-raised:color-mix(in srgb,var(--pdg-ink,#464646) 3%,var(--pdg-paper,#f0eedc));--alm-accent:var(--pdg-accent,#1e6c93);--alm-on-accent:var(--pdg-on-accent,#fff);--alm-live:var(--pdg-accent,#1e6c93);--alm-serif:system-ui,-apple-system,\"Segoe UI\",Roboto,Ubuntu,sans-serif;--alm-sans:system-ui,-apple-system,\"Segoe UI\",Roboto,Ubuntu,sans-serif;--alm-display:system-ui,-apple-system,\"Segoe UI\",Roboto,Ubuntu,sans-serif}",
    ".channel-session__mark{display:inline-flex;flex:none;color:var(--pdg-accent,currentColor)}",
    ".channel-session__mark svg{width:30px;height:30px;display:block}",
    ".chd-controls{position:relative;container-type:inline-size;display:flex;flex-wrap:wrap;align-items:center;gap:8px;padding:8px 0;border-top:2px solid var(--pdg-ink,currentColor);border-bottom:2px solid var(--pdg-ink,currentColor)}",
    // A declared channel spaces its own column, so what is drawn under the controls starts a
    // known distance below their line: the distance a page's bookmark hangs back up.
    ".channel-session.chd-declared{--chd-under-strip:14px;gap:0}",
    ".chd-declared>.chd-controls{margin-top:12px}",
    ".chd-declared>.channel-session__pane{padding-top:var(--chd-under-strip)}",
    ".chd-declared>.channel-session__pane~:not(.channel-session__pane){margin-top:12px}",
    ".chd-controls .chd-search{flex:1 1 auto;width:100%;height:34px;padding:0 44px 0 10px;font-size:13px}",
    // THE VIEWS ARE ONE SEGMENTED CONTROL WITH WORDS (2026-12-06, the owner's design handoff:
    // "Every option has a word. An icon may sit beside the word and never replaces it"). They
    // were glyph buttons from 2026-11-24, their words read aloud and shown only on a wide
    // screen. One joined row, the view in front filled with the ink. Where the strip is
    // narrow the control takes a row of its own above the search, as drawn, each option a
    // thumb high and as wide as its word needs; where it is wide it stands beside the search.
    ".chd-tabs{display:flex;flex:none;border:1px solid var(--pdg-control,var(--pdg-line,currentColor));border-radius:3px;overflow:hidden}",
    ".chd-tab{display:inline-flex;align-items:center;justify-content:center;gap:6px;box-sizing:border-box;min-width:0;min-height:36px;padding:0 12px;border:0;border-left:1px solid var(--pdg-control,var(--pdg-line,currentColor));border-radius:0;background:var(--pdg-paper,transparent);color:var(--pdg-ink,inherit);font:inherit;font-size:14px;font-weight:600;cursor:pointer}",
    ".chd-tab:first-child{border-left:0}",
    ".chd-tab svg{width:18px;height:18px;display:block;flex:none}",
    ".chd-tab.is-active{background:var(--pdg-ink,CanvasText);color:var(--pdg-paper,Canvas)}",
    "@media (hover:hover){.chd-tab:not(.is-active):hover{background:color-mix(in srgb,var(--pdg-ink,CanvasText) 8%,var(--pdg-paper,Canvas))}}",
    ".chd-tab:focus-visible{outline:2px solid var(--pdg-accent,Highlight);outline-offset:-3px}",
    ".chd-search:focus-visible{outline:2px solid var(--pdg-accent,Highlight);outline-offset:2px}",
    ".chd-tab__label{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}",
    "@container (max-width:599px){.chd-tabs{order:-1;flex:1 0 100%}.chd-tab{flex:1 1 auto;min-height:44px;padding:0 4px;gap:4px;font-size:13px}.chd-tab svg{width:16px;height:16px}}",
    // The narrowest phones keep the words and let the glyphs go: the word is the name.
    "@container (max-width:339px){.chd-tab svg{display:none}}",
  ].join("\n");

  var CHD_FIND_SAYS = "Search trades or places";

  function chdStyle() {
    if (document.getElementById("chd-style")) return;
    var style = document.createElement("style");
    style.id = "chd-style";
    style.textContent = CHD_CSS;
    (document.head || document.documentElement).appendChild(style);
    pdgStyle();
  }

  // An asset the session names by its own path is the INSTANCE's: a page on another origin
  // (micyte.com) reaches it where the session says (`asset_origin`, when the session was
  // served on the site's own origin), else at the origin the session was fetched from.
  function chdSrc(payload, src) {
    var s = asText(src);
    if (s.charAt(0) !== "/" || s.charAt(1) === "/") return s;
    var origin = /^(https?:\/\/[^/]+)/.exec(asText(payload.asset_origin)) ||
      /^(https?:\/\/[^/]+)/.exec(asText(payload.refresh_endpoint));
    return origin ? origin[1] + s : s;
  }

  // The funnel a channel's search wears when its sandbox holds no funnel glyph.
  var CHD_FUNNEL = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3.5 5h17l-6.5 8v6l-4-2v-4z" ' +
    'fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/></svg>';
  // The marks a member's page draws in its own ink (the operator's mock-up, 2026-11-28): a
  // tag on each yes/no fact it states, a pin on each place where the channel declares no
  // place glyph, and on each way to reach it the mark of that way.
  function chdMark(d) {
    return '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="' + d +
      '" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" ' +
      'stroke-linejoin="round"/></svg>';
  }
  var CHD_TAG = '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M3 4.6A1.6 ' +
    '1.6 0 0 1 4.6 3h7.2l9.1 9.1-8.8 8.8L3 11.8zM8 6.4a1.6 1.6 0 1 0 0 3.2 1.6 1.6 0 0 0 0-3.2z" ' +
    'fill="currentColor" fill-rule="evenodd"/></svg>';
  var CHD_PIN = chdMark("M12 21s-6.5-6-6.5-11a6.5 6.5 0 0 1 13 0c0 5-6.5 11-6.5 11zM12 7.6a2.4 2.4 0 1 0 0 4.8 2.4 2.4 0 0 0 0-4.8z");
  var CHD_REACH = {
    nominal: chdMark("M6.7 3.5l2.6.4 1.2 3.6-1.8 1.4a11.5 11.5 0 0 0 6.4 6.4l1.4-1.8 3.6 1.2.4 2.6" +
                     "c-.3 1.6-1.6 2.7-3.2 2.7C9.6 19.6 4.4 14.4 4 6.7c0-1.6 1.1-2.9 2.7-3.2z"),
    email: chdMark("M3.5 6h17v12h-17zM4 6.6l8 6.6 8-6.6"),
    website: chdMark("M12 3.5a8.5 8.5 0 1 0 0 17 8.5 8.5 0 0 0 0-17zM3.5 12h17M12 3.5c-2.6 2.4-3.6 5.3-3.6 " +
                     "8.5s1 6.1 3.6 8.5c2.6-2.4 3.6-5.3 3.6-8.5s-1-6.1-3.6-8.5z"),
  };

  function chdInitial(text) {
    var t = asText(text).replace(/[^A-Za-z0-9]/g, "");
    return t ? t.charAt(0).toUpperCase() : "·";
  }

  // A member's MARK where it shows no picture: the monogram the registrar holds for the
  // business, on its first brand colour (2026-11-30: both are the registrar's, inherited
  // here as its name is), else its initial on the page's own paper. A person's entry holds
  // neither, so a masked card still draws only the mask's initial.
  function chdLetters(holder, card) {
    var text = asText(card.monogram) || chdInitial(card.title);
    holder.textContent = "";
    holder.appendChild(el("span", "chd-mark" + (text.length > 1 ? " chd-mark--long" : ""), text));
    holder.setAttribute("data-chd-face", "mark");
    var brand = (Array.isArray(card.colors) ? card.colors : []).map(asText).filter(function (c) {
      return /^#[0-9a-f]{6}$/i.test(c);
    })[0];
    if (!brand) return;
    holder.setAttribute("data-chd-brand", "");
    holder.style.setProperty("--chd-brand", brand);
    holder.style.setProperty("--chd-brand-ink", chdInkOn(brand));
  }

  // Dark ink on a light colour, light on a dark one (relative luminance's midpoint).
  function chdInkOn(hex) {
    var n = parseInt(hex.slice(1), 16);
    var lin = [(n >> 16) & 255, (n >> 8) & 255, n & 255].map(function (v) {
      v /= 255;
      return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4);
    });
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2] > 0.18 ? "#1d1d1b" : "#ffffff";
  }

  function chdLeaf(label) {
    var parts = asText(label).split(" / ");
    return parts[parts.length - 1];
  }

  // A node's label as a person reads it (operator, 2026-11-24): its words split at the
  // underscores, each capitalised and the rest kept — `lawn_care` reads "Lawn Care", `HVAC`
  // "HVAC". It is the `label` lens, declared once (lenses.json) and run by `MyCiteLens`
  // (v2_portal_lens.js), which every page that loads this file loads first.
  function chdLens(label) {
    return window.MyCiteLens.decode("label", label);
  }

  // A search is WORDS, each found somewhere (the operator, 2026-12-01): "toilet repair" finds
  // the member offering plumbing / toilets / repair, and "akron toilet" one in Akron who does
  // toilets. An underscore reads as a space, so "lawn care" finds `lawn_care`.
  function chdWords(text) {
    return asText(text).toLowerCase().replace(/_/g, " ").split(/\s+/).filter(Boolean);
  }

  function chdFinds(words, text) {
    var hay = asText(text).toLowerCase().replace(/_/g, " ");
    return words.every(function (w) { return hay.indexOf(w) !== -1; });
  }

  // Does a kind answer the words? Each is found in its label or the path above it, and at
  // least one in its own label: "plumbing" finds plumbing and not every kind under it, and
  // "toilet repair" finds the repair under toilets.
  function chdKindFinds(words, label, path) {
    return words.length > 0 && chdFinds(words, label + " " + path) &&
      words.some(function (w) { return chdFinds([w], label); });
  }

  // The ENDINGS of a tree (the operator, 2026-12-01: "a common node ending of 'removal',
  // 'install', 'repair', 'clear'"): a word the tree repeats under more than one parent is not a
  // name on its own, and neither are the words beside it — so a parent whose children are all
  // leaves, one of them such a word, has every child an ending (a drain's "clear" with its
  // "repair"), named with that parent. Read from the nodes of every classes tab:
  // ``{node: true}`` for each ending.
  function chdEndings(sections) {
    var nodes = [];
    Object.keys(sections || {}).forEach(function (name) {
      nodes = nodes.concat(((sections[name] || {}).nodes || []));
    });
    // Keyed by what a person TYPED (a kind's label): on a plain `{}` a kind named
    // `constructor` found Object's own and the panel threw (2026-12-04, review).
    var parentsOf = Object.create(null), kids = Object.create(null), out = {};
    nodes.forEach(function (n) {
      var label = asText(n.label), parent = asText(n.parent);
      (parentsOf[label] = parentsOf[label] || {})[parent] = true;
      (kids[parent] = kids[parent] || []).push(n);
    });
    Object.keys(kids).forEach(function (parent) {
      var family = kids[parent];
      if (!parent || family.some(function (n) { return kids[asText(n.id)]; })) return;
      if (!family.some(function (n) { return Object.keys(parentsOf[asText(n.label)]).length > 1; })) return;
      family.forEach(function (n) { out[asText(n.id)] = true; });
    });
    return out;
  }

  // A kind as a filter or an answer names it: an ending under its parent's name, "Toilets:
  // repair"; any other kind as itself.
  function chdKindName(label, parentLabel, ending) {
    return ending && asText(parentLabel)
      ? chdLens(parentLabel) + ": " + chdLens(label).toLowerCase() : chdLens(label);
  }

  // What a member offers, as a person reads it: the endings it cites under one parent are one
  // line under that parent, "Toilets: removal, install, repair"; any other kind is a line of
  // its own. ``[{text, label, node, sections}]`` in the order first cited; ``node`` is the kind
  // whose glyph the line wears, ``label`` its path.
  function chdServices(sections, endings) {
    var lines = [], byHead = {};
    (sections || []).forEach(function (s) {
      var parts = asText(s.label).split(" / ");
      var leaf = parts[parts.length - 1];
      var ending = parts.length > 1 && !!(endings || {})[asText(s.node)];
      var head = ending ? parts.slice(0, -1).join(" / ") : asText(s.label);
      var line = byHead[head];
      if (!line) {
        line = byHead[head] = { label: head, endings: [], sections: [],
                                node: ending ? asText(s.node).replace(/-[^-]*$/, "") : asText(s.node) };
        lines.push(line);
      }
      if (ending) line.endings.push(chdLens(leaf).toLowerCase());
      line.sections.push(s);
    });
    lines.forEach(function (line) {
      line.text = chdLens(chdLeaf(line.label)) + (line.endings.length ? ": " + line.endings.join(", ") : "");
    });
    return lines;
  }

  // A tab's label is the operator's plural ("Profiles", "Businesses", "People"); the singular
  // is derived from it ONCE, here, and the plural is the label itself, never rebuilt. Four
  // copies stripped a trailing "s" and added it back: "1 businesse", "2 peoples".
  var CHD_IRREGULAR = { people: "person", children: "child", men: "man", women: "woman",
                        series: "series", species: "species" };
  function chdNoun(label, fallback) {
    var many = asText(label).toLowerCase() || fallback || "members";
    var one = CHD_IRREGULAR[many] ||
      (/[^aeiou]ies$/.test(many) ? many.slice(0, -3) + "y"
        : /(?:ss|sh|ch|x|z)es$/.test(many) ? many.slice(0, -2)
        : /[^s]s$/.test(many) ? many.slice(0, -1) : many);
    return { one: one, many: many };
  }
  // The noun of the members tab ``target`` names, or the fallback's.
  function chdMemberNoun(ctx, target, fallback) {
    var section = target && ctx.sections[target];
    return chdNoun(section ? section.label : "", fallback);
  }
  function chdPlural(n, noun) {
    return n + " " + (n === 1 ? noun.one : noun.many);
  }

  // A member's own picture (2026-11-26): the logo it keeps where it keeps one, else the
  // glyph of the figure it is drawn with (a person, a building), else its initial. Drawn
  // into `holder`, which is the page's face circle or a card that has no photograph. A host
  // that sends no face (a build before 2026-11-26) keeps the work photograph it drew.
  function chdPicture(holder, payload, card, icons) {
    var face = card.face || {};
    var src = face.src || (card.face ? "" : card.feature);
    if (src) {
      var img = el("img");
      img.src = chdSrc(payload, src);
      img.alt = "";
      holder.appendChild(img);
      holder.setAttribute("data-chd-face", face.src ? "logo" : "photo");
      return;
    }
    var drawn = face.icon ? chdFace(icons[asText(face.icon)], "") : "";
    if (drawn) {
      holder.innerHTML = drawn;
      holder.setAttribute("data-chd-face", "glyph");
      return;
    }
    chdLetters(holder, card);
  }

  // A glyph's stroke, in the 512 grid's units. 44 is 2px at 24px, the weight an icon is
  // read at across a room; 32 drew 1.1px at the 18px a phone gave the tree, thinner than
  // the ring around it, and the operator could not read the glyphs without leaning in
  // (2026-11-26). The viewscope and the workbench draw the same weight.
  var CHD_GLYPH_STROKE = 44;

  // A glyph face the server decoded (`{view_box, paths}`), as the circle's markup.
  function chdFace(face, label) {
    var paths = (face && face.paths) || [];
    if (!paths.length) return "";
    return '<svg viewBox="' + pdgEscape(asText(face.view_box) || "0 0 512 512") + '" ' +
      (label ? 'role="img" aria-label="' + pdgEscape(label) + '"' : 'aria-hidden="true"') +
      ' focusable="false">' +
      paths.map(function (p) {
        var filled = p.fill === true;
        return '<path d="' + pdgEscape(asText(p.d)) + '" fill="' + (filled ? "currentColor" : "none") +
          '" stroke="currentColor" stroke-width="' + (filled ? 0 : CHD_GLYPH_STROKE) +
          '" stroke-linecap="round" stroke-linejoin="round"></path>';
      }).join("") + "</svg>";
  }

  // Is the address ``a`` the address ``b`` or under it (a community in its county)?
  function chdWithin(a, b) {
    return !!a && !!b && (a === b || a.indexOf(b + "-") === 0);
  }

  function chdMatches(card, state) {
    // A place NESTS (the operator, 2026-11-26: "Hudson is still in Summit County"): a county
    // finds a member in any community of it, and a community finds a member there and one
    // that works its whole county.
    if (state.place) {
      var at = asText(state.place.id);
      if (!(card.places || []).some(function (p) {
        return chdWithin(asText(p.msn), at) || chdWithin(at, asText(p.msn));
      })) return false;
    }
    if (state.trade && asText(card.trade_node) !== asText(state.trade.id)) return false;
    if (state.klass && !(card.classes || []).some(function (c) {
      return c === state.klass.id || c.indexOf(state.klass.id + "-") === 0;
    })) return false;
    var words = chdWords(state.q);
    if (!words.length) return true;
    return chdFinds(words, [card.title, card.trade].concat((card.places || []).map(function (p) { return p.label; }),
      (card.sections || []).map(function (s) { return s.label; })).join(" "));
  }

  function renderMembersTab(payload, section, pane, ctx) {
    var state = ctx.state;
    var members = section.members || [];
    var nouns = chdNoun(section.label, "members");
    var noun = nouns.many;

    var icons = payload.icons || {};
    var kindIcons = {};
    Object.keys(ctx.sections || {}).forEach(function (name) {
      var nodes = ctx.sections[name].nodes || [];
      nodes.forEach(function (n) { kindIcons[asText(n.id)] = asText(n.icon); });
    });
    var tradeIcons = {};
    ((ctx.finder || {}).trades || []).forEach(function (t) { tradeIcons[asText(t.id)] = asText(t.icon); });
    var endings = chdEndings(ctx.sections);
    // What a result shows of a member's services before "+n".
    var SERVICES_SHOWN = 4;

    function closePage() {
      var was = state.open;
      state.open = "";
      draw();
      var again = pane.querySelectorAll(".chd-card, .chd-result");
      members.filter(function (c) { return chdMatches(c, state); }).forEach(function (c, i) {
        if (c.slot === was && again[i]) again[i].focus();
      });
    }

    function draw() {
      pane.innerHTML = "";
      var open = members.filter(function (c) { return c.slot === state.open; })[0];
      if (ctx.paged) ctx.paged(open ? closePage : null);
      if (open) { drawPage(open); return; }
      var bar = el("div", "chd-bar");
      // A channel whose tabs are all declared searches from ONE box above every tab.
      var search = null;
      if (!ctx.shared) {
        search = document.createElement("input");
        search.type = "search";
        search.className = "chd-search";
        search.placeholder = "Search " + noun;
        search.setAttribute("aria-label", "Search " + noun);
        search.value = state.q;
        bar.appendChild(search);
      }
      // A channel that declares its filters holds them in the boxes above every tab.
      (ctx.shared ? [] : [["place", "in "], ["klass", ""]]).forEach(function (pair) {
        var pick = state[pair[0]];
        if (!pick) return;
        var chip = el("button", "chd-chip is-on");
        chip.type = "button";
        chip.setAttribute("aria-label", "Clear " + pick.label);
        chip.appendChild(el("span", "", pair[1] + pick.label));
        chip.appendChild(el("span", "chd-chip__x", "×"));
        chip.addEventListener("click", function () { state[pair[0]] = null; draw(); });
        bar.appendChild(chip);
      });
      if (bar.childNodes.length) pane.appendChild(bar);
      var count = el("p", "chd-count");
      count.setAttribute("aria-live", "polite");
      pane.appendChild(count);
      var grid = el("ul", ctx.shared ? "chd-grid chd-grid--results" : "chd-grid");
      pane.appendChild(grid);

      function fill() {
        grid.innerHTML = "";
        var shown = members.filter(function (c) { return chdMatches(c, state); });
        // An empty list names every filter that emptied it, each removable where it is named.
        var picked = ctx.shared ? [["place", state.place], ["klass", state.klass], ["trade", state.trade]]
          .filter(function (p) { return !!p[1]; }) : [];
        count.innerHTML = "";
        count.classList.toggle("chd-empty", !!members.length && !shown.length && picked.length > 0);
        if (!members.length) {
          count.textContent = asText(section.empty_text) || "No " + noun + " yet.";
        } else if (!shown.length && picked.length) {
          count.appendChild(document.createTextNode("No " + noun + " match " + picked.map(function (p) {
            return asText(p[1].label);
          }).join(" and ") + "."));
          picked.forEach(function (p) {
            var chip = el("button", "chd-chip chd-chip--in");
            chip.type = "button";
            chip.setAttribute("data-chd-unfilter", p[0]);
            chip.setAttribute("aria-label", "Remove " + asText(p[1].label));
            chip.appendChild(el("span", "chd-chip__label", asText(p[1].label)));
            chip.appendChild(el("span", "chd-chip__x", "\u00d7"));
            chip.addEventListener("click", function () { ctx.filter(ctx.tab, p[0], null); });
            count.appendChild(chip);
          });
        } else {
          count.textContent = !shown.length ? "No " + noun + " match." : chdPlural(shown.length, nouns);
        }
        shown.forEach(function (card) {
          var item = el("li");
          var button = el("button", ctx.shared ? "chd-result" : "chd-card");
          button.type = "button";
          if (ctx.shared) {
            drawResult(button, card);
          } else if (card.feature) {
            var img = el("img", "chd-card__photo");
            img.src = chdSrc(payload, card.feature);
            img.alt = "";
            img.loading = "lazy";
            button.appendChild(img);
          } else {
            var blank = el("span", "chd-card__blank");
            chdPicture(blank, payload, card, icons);
            button.appendChild(blank);
          }
          if (!ctx.shared) {
            button.appendChild(el("span", "chd-card__title", asText(card.title)));
            var where = (card.places || []).map(function (p) { return p.label; }).join(", ");
            if (where) button.appendChild(el("span", "chd-card__where", where));
            var kinds = el("span", "chd-card__kinds");
            chdServices(card.sections, endings).forEach(function (line) {
              kinds.appendChild(el("span", "chd-chip", line.text));
            });
            if (kinds.childNodes.length) button.appendChild(kinds);
          }
          button.addEventListener("click", function () {
            state.open = card.slot;
            draw();
            // The page opens where the list was; the way back to it (in the controls, when
            // the channel shares them) stays in view.
            var controls = ctx.shared && pane.parentNode ? pane.parentNode.querySelector(".chd-controls") : null;
            (controls || pane).scrollIntoView({ block: "nearest" });
          });
          item.appendChild(button);
          grid.appendChild(item);
        });
      }
      if (search) search.addEventListener("input", function () { state.q = search.value; fill(); });
      fill();
    }

    // A member as a search RESULT (the operator, 2026-11-26: "the logos ... the industry type
    // icon ... a preview of the profile services"): the logo always (its photographs stay on
    // its page), the trade wearing the trade's glyph, where it works, and its first services,
    // each a small dark chip wearing its kind's glyph, as its page draws them.
    function drawResult(button, card) {
      var logo = el("span", "chd-result__logo");
      var face = card.face || {};
      if (face.src || face.icon) chdPicture(logo, payload, card, icons);
      else chdLetters(logo, card);
      button.appendChild(logo);
      button.appendChild(el("span", "chd-result__name", asText(card.title)));
      if (asText(card.trade)) {
        var trade = el("span", "chd-result__trade");
        var mark = chdFace(icons[tradeIcons[asText(card.trade_node)]], "");
        if (mark) trade.insertAdjacentHTML("beforeend", mark);
        trade.appendChild(el("span", "", chdLens(card.trade)));
        button.appendChild(trade);
      }
      var where = (card.places || []).map(function (p) { return p.label; }).join(", ");
      if (where) button.appendChild(el("span", "chd-result__where", where));
      var services = chdServices(card.sections, endings);
      if (!services.length) return;
      var row = el("span", "chd-result__svcs");
      services.slice(0, SERVICES_SHOWN).forEach(function (line) {
        var chip = el("span", "chd-svc");
        var glyph = chdFace(icons[kindIcons[line.node]], "");
        if (glyph) chip.insertAdjacentHTML("beforeend", glyph);
        chip.appendChild(el("span", "", line.text));
        row.appendChild(chip);
      });
      if (services.length > SERVICES_SHOWN) {
        row.appendChild(el("span", "chd-svc chd-svc--more", "+" + (services.length - SERVICES_SHOWN) + " more"));
      }
      button.appendChild(row);
    }

    // A member's page, as the operator drew it (2026-11-24, redrawn 2026-11-28): its trade a
    // bookmark hanging at the right from the line above; its face and title; a band of what
    // it states (a tag on each yes/no fact) and where it works (a pin on each place); "Info",
    // the ways to reach it; "Services", each kind it does wearing that kind's glyph — then
    // what it says and shows of each. A line the member has nothing for is left out.
    var placeSpec = ((payload.channel || {}).filters || []).filter(function (f) {
      return asText(f && f.key) === "place";
    })[0];
    var placeGlyph = chdFace(icons[asText(placeSpec && placeSpec.icon)], "") || CHD_PIN;
    function drawPage(card) {
      var page = el("article", "chd-page");
      if (!ctx.shared) {
        var back = el("button", "chd-back", "\u2039 Search");
        back.type = "button";
        back.addEventListener("click", closePage);
        page.appendChild(back);
      }
      if (card.trade) {
        page.classList.add("chd-page--marked");
        var mark = el("p", "chd-page__mark", chdLens(asText(card.trade)));
        mark.setAttribute("data-chd-mark", "");
        page.appendChild(mark);
      }
      var head = el("header", "chd-page__head");
      var face = el("span", "chd-face");
      chdPicture(face, payload, card, icons);
      head.appendChild(face);
      var title = el("h3", "chd-page__title", asText(card.title));
      title.tabIndex = -1;
      head.appendChild(title);
      page.appendChild(head);

      function fact(text, glyph) {
        var it = el("span", "chd-fact");
        it.insertAdjacentHTML("beforeend", glyph);
        it.appendChild(el("span", "", text));
        return it;
      }
      var flags = card.flags || [];
      var places = card.places || [];
      if (flags.length || places.length) {
        var facts = el("div", "chd-page__facts");
        if (flags.length) {
          var tags = el("div", "chd-facts");
          tags.setAttribute("data-chd-facts", "tags");
          // A yes/no field that is on (residential, commercial, insured), named by its lens.
          flags.forEach(function (f) {
            var it = fact(chdLens(asText(f)), CHD_TAG);
            it.setAttribute("data-chd-flag", asText(f));
            tags.appendChild(it);
          });
          facts.appendChild(tags);
        }
        if (places.length) {
          var where = el("div", "chd-facts");
          where.setAttribute("data-chd-facts", "places");
          places.forEach(function (pl) { where.appendChild(fact(asText(pl.label), placeGlyph)); });
          facts.appendChild(where);
        }
        page.appendChild(facts);
      }
      // What the business says about itself (2026-12-02), the registrar's, in its own line
      // breaks: plain text, never markup.
      if (asText(card.bio)) {
        var bio = el("p", "chd-page__bio", asText(card.bio));
        bio.setAttribute("data-chd-bio", "");
        page.appendChild(bio);
      }

      function part(name, region) {
        var block = el("section", "chd-page__part" + (region ? " chd-page__part--region" : ""));
        block.appendChild(el("h4", "", name));
        var pills = el("div", "chd-pills");
        block.appendChild(pills);
        page.appendChild(block);
        return pills;
      }
      function pill(tag, text, glyph) {
        var it = el(tag, "chd-pill");
        var dot = el("span", "chd-pill__dot");
        dot.innerHTML = glyph || "";
        it.appendChild(dot);
        it.appendChild(el("span", "chd-pill__text", text));
        return it;
      }
      if ((card.contact || []).length) {
        var info = part("Info", false);
        (card.contact || []).forEach(function (c) {
          var it = pill(c.href ? "a" : "span", asText(c.value), CHD_REACH[asText(c.field)] || "");
          it.classList.add("chd-pill--reach");
          if (c.href) {
            it.href = asText(c.href);
            if (/^https?:/.test(it.href)) { it.target = "_blank"; it.rel = "noopener"; }
          }
          it.setAttribute("data-chd-contact", asText(c.field));
          it.title = asText(c.label);
          it.setAttribute("aria-label", asText(c.label) + ": " + asText(c.value));
          info.appendChild(it);
        });
      }
      // ITS PEOPLE (2026-11-29): the principal first, each with the kinds of work they do.
      // A person's name, picture and bio arrive masked to a reader with no contract (the
      // server decides; the page draws what it is given).
      var people = card.personnel || [];
      if (people.length) {
        var crew = el("section", "chd-page__part");
        crew.setAttribute("data-chd-personnel", "");
        crew.appendChild(el("h4", "", "Personnel"));
        var crewList = el("ul", "chd-people");
        people.forEach(function (p) {
          var row = el("li", "chd-person" + (p.masked ? " chd-person--masked" : ""));
          var face = el("span", "chd-person__face");
          if (p.face && p.face.src) {
            var img = el("img");
            img.src = chdSrc(payload, p.face.src);
            img.alt = "";
            face.appendChild(img);
          }
          row.appendChild(face);
          var body = el("div", "chd-person__body");
          var name = el("p", "chd-person__name");
          name.appendChild(el("span", "", asText(p.name)));
          if (p.masked) name.setAttribute("aria-label", "Name withheld");
          if (p.principal) name.appendChild(el("span", "chd-person__role", "Principal"));
          body.appendChild(name);
          var work = (p.services || []).map(function (s) { return chdLens(chdLeaf(asText(s))); });
          if (work.length) body.appendChild(el("p", "chd-person__work", work.join(", ")));
          (p.bio || []).forEach(function (text) { body.appendChild(el("p", "chd-person__bio", asText(text))); });
          row.appendChild(body);
          crewList.appendChild(row);
        });
        crew.appendChild(crewList);
        page.appendChild(crew);
      }
      var sections = card.sections || [];
      if (sections.length) {
        // A REGION when it opens onto what the member says and shows of a kind.
        var services = part("Services", sections.some(function (sec) {
          return (sec.paragraphs || []).length || (sec.photos || []).length;
        }));
        chdServices(sections, endings).forEach(function (line) {
          var it = pill("span", line.text, chdFace(icons[kindIcons[line.node]], ""));
          it.title = chdLens(line.label);
          services.appendChild(it);
        });
        sections.forEach(function (s) {
          if (!(s.paragraphs || []).length && !(s.photos || []).length) return;
          var name = chdServices([s], endings)[0].text;
          var detail = el("section", "chd-section");
          detail.appendChild(el("h5", "", name));
          (s.paragraphs || []).forEach(function (text) { detail.appendChild(el("p", "", text)); });
          if ((s.photos || []).length) {
            var photos = el("div", "chd-photos");
            s.photos.forEach(function (ph) {
              var shot = el("img");
              shot.src = chdSrc(payload, ph.src);
              shot.alt = name + " by " + asText(card.title);
              shot.loading = "lazy";
              photos.appendChild(shot);
            });
            detail.appendChild(photos);
          }
          services.parentNode.appendChild(detail);
        });
      }
      pane.appendChild(page);
      title.focus({ preventScroll: true });
    }

    ctx.redraw[ctx.tab] = draw;
    // The shared search answers here by drawing the list again when what was typed changed —
    // a page open is closed, so what was typed is what is shown; coming back to the tab with
    // the same words leaves the page that was open.
    var drawnQ = state.q;
    ctx.query[ctx.tab] = function () {
      if (state.q === drawnQ) return;
      drawnQ = state.q;
      state.open = "";
      draw();
    };
    draw();
  }

  // What a class opens on: ONE line from its root down to a row of leaves, its siblings
  // closed (the operator's Jobs sketch, 2026-11-20: toolbox, gear, sparkles, house open; the
  // wrench and the door closed). At each depth the line takes the child with the most kinds
  // beneath it, the first such on a tie — so the picture is a path and a large class never
  // paints whole; the reader opens the rest. An ENDING (`chdEndings`) is not a kind: it neither
  // weighs nor is opened to, so a family whose things each carry install, repair and removal
  // does not outweigh one with more kinds (2026-12-01), and the line stops above a row of them.
  function chdOpenLine(nodes, endings) {
    var kids = {}, root = "";
    nodes.forEach(function (n) {
      var parent = asText(n.parent);
      if (!parent) root = root || asText(n.id);
      if ((endings || {})[asText(n.id)]) return;
      (kids[parent] = kids[parent] || []).push(asText(n.id));
    });
    var size = {};
    function weigh(id) {
      if (size[id] === undefined) {
        size[id] = (kids[id] || []).reduce(function (sum, c) { return sum + 1 + weigh(c); }, 0);
      }
      return size[id];
    }
    var line = [];
    for (var at = root; at && (kids[at] || []).length; ) {
      line.push(at);
      at = (kids[at] || []).reduce(function (best, c) {
        return weigh(c) > (best ? weigh(best) : 0) ? c : best;
      }, "");
    }
    return line;
  }

  // A class tab is the domain graph of the class: its root the bar the rows hang from, each
  // node its glyph with its NAME under it (the owner's design handoff, 2026-12-06: "I think
  // the labels help too"; until then a node was its glyph and nothing else, its title on
  // hover or a tap). No counter is printed with the name (operator, 2026-11-24: "remove the
  // counters"); a node that opens wears a small turn on its circle. A node's menu lists
  // the members it classifies; the search dims what does not match and opens the line down
  // to the first that does.
  function renderClassesTab(payload, section, pane, ctx) {
    if (asText(section.error)) {
      pane.appendChild(el("p", "ide-visualizationPanel__error", asText(section.error)));
      return;
    }
    var nodes = section.nodes || [];
    var icons = payload.icons || section.icons || {};
    var target = asText(section.members_tab);
    var noun = target && ctx.sections[target] ? chdMemberNoun(ctx, target) : null;
    var top = nodes.filter(function (n) { return !asText(n.parent); })[0] || null;
    var parentOf = {};
    var parents = {};
    var labelOf = {};
    var endings = chdEndings(ctx.sections);
    nodes.forEach(function (n) {
      parentOf[asText(n.id)] = asText(n.parent);
      parents[asText(n.parent)] = true;
      labelOf[asText(n.id)] = asText(n.label);
    });
    function face(n) {
      return chdFace(icons[asText(n.icon)], "") ||
        '<span aria-hidden="true">' + pdgEscape(chdInitial(n.label)) + "</span>";
    }
    function pick(id) {
      var n = nodes.filter(function (m) { return asText(m.id) === id; })[0];
      if (target && n) {
        ctx.filter(target, "klass", { id: id, label: chdKindName(n.label, labelOf[asText(n.parent)], endings[id]) });
      }
    }
    var host = el("div", "chd-graph");
    pane.appendChild(host);
    var graph = drawDomainGraph(host, {
      nodes: nodes.filter(function (n) { return n !== top; }).map(function (n) {
        return { id: asText(n.id), parent: asText(n.parent), title: chdLens(n.label),
                 label: asText(n.label), glyph: face(n) };
      }),
      trail: true,
      // A name under every node (the owner's design handoff, 2026-12-06).
      labels: true,
      // An END node tapped (the operator, 2026-11-26: "select an end tree node like driveway")
      // is the members it narrows, with every other filter kept; a node with kinds beneath
      // still opens and closes from its box.
      onPick: function (n) {
        if (n && !parents[asText(n.id)]) pick(asText(n.id));
      },
      bar: top ? { id: asText(top.id), title: chdLens(top.label), glyph: face(top) } : null,
      open: chdOpenLine(nodes, endings),
      // One open branch per depth: opening a sibling closes the one beside it (the operator,
      // 2026-11-28: "I want the other parent nodes to collapse, not open at the same time").
      policy: "path",
      label: asText(section.label),
      empty: "Nothing is defined here yet.",
      menu: function (n) {
        if (!target || !n) return [];
        return [{ label: "Show " + (noun || chdNoun("", "members")).many,
                  run: function () { pick(asText(n.id)); } }];
      },
    });
    if (ctx.watch) ctx.watch(function (state) { graph.setPicked(state.klass ? state.klass.id : ""); });
    ctx.query[ctx.tab] = function () {
      var words = chdWords(ctx.state.q);
      if (!words.length) { graph.setDim(null); return; }
      var hit = function (n) {
        var path = [];
        for (var up = parentOf[asText(n.id)]; up && parentOf[up]; up = parentOf[up]) path.push(labelOf[up]);
        return chdKindFinds(words, asText(n.title) + " " + asText(n.label), path.join(" "));
      };
      graph.setDim(hit);
      var first = nodes.filter(function (n) {
        return n !== top && hit({ id: n.id, title: chdLens(n.label), label: n.label });
      })[0];
      if (!first) return;
      var line = [];
      for (var up = parentOf[asText(first.id)]; up; up = parentOf[up]) line.push(up);
      graph.openOnly(line);
      graph.reveal(asText(first.id));
    };
  }

  function renderPlacesTab(payload, section, pane, ctx) {
    var features = ((section.feature_collection || {}).features || []).filter(function (f) {
      return f && f.geometry && f.geometry.type === "Polygon";
    });
    var target = asText(section.members_tab);
    if (!features.length) {
      pane.appendChild(el("p", "chd-note", "No map of this place is held yet."));
      return;
    }
    var minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
    features.forEach(function (f) {
      f.geometry.coordinates[0].forEach(function (c) {
        minX = Math.min(minX, c[0]); maxX = Math.max(maxX, c[0]);
        minY = Math.min(minY, c[1]); maxY = Math.max(maxY, c[1]);
      });
    });
    // Longitude shrinks with latitude; at a state's scale one factor at its middle is enough.
    var k = Math.cos(((minY + maxY) / 2) * Math.PI / 180);
    var W = 1000, scale = W / ((maxX - minX) * k || 1), H = Math.round((maxY - minY) * scale) || 1;
    var svg = svgEl("svg");
    svg.setAttribute("class", "chd-map");
    svg.setAttribute("viewBox", "0 0 " + W + " " + H);
    svg.setAttribute("role", "group");
    svg.setAttribute("aria-label", asText(section.label));
    var declaredNoun = target && ctx.sections[target];
    var nouns = chdMemberNoun(ctx, target, "members");
    features.forEach(function (f) {
      var p = f.properties || {};
      var count = Number(p.count) || 0;
      var d = f.geometry.coordinates[0].map(function (c, i) {
        return (i ? "L" : "M") + ((c[0] - minX) * k * scale).toFixed(1) + " " +
          ((maxY - c[1]) * scale).toFixed(1);
      }).join("") + "Z";
      var path = svgEl("path");
      path.setAttribute("d", d);
      var name = asText(p.label) || asText(p.node);
      var t = svgEl("title");
      t.textContent = name + (count ? ", " + chdPlural(count, nouns) : "");
      path.appendChild(t);
      if (count) {
        path.setAttribute("class", "is-counted");
        path.style.fillOpacity = String(0.3 + 0.6 * (Number(p.weight) || 0));
        path.setAttribute("tabindex", "0");
        path.setAttribute("role", "button");
        path.setAttribute("aria-label", t.textContent);
        path.setAttribute("data-chd-place", asText(p.node));
        var go = function () { if (target) ctx.filter(target, "place", { id: asText(p.node), label: name }); };
        path.addEventListener("click", go);
        path.addEventListener("keydown", function (e) {
          if (e.key === "Enter" || e.key === " ") { e.preventDefault(); go(); }
        });
      }
      svg.appendChild(path);
    });
    pane.appendChild(svg);
    // The county the place filter holds stands out, on the map it was picked from.
    if (ctx.watch) {
      ctx.watch(function (state) {
        Array.prototype.forEach.call(svg.querySelectorAll("[data-chd-place]"), function (path) {
          path.classList.toggle("is-picked", !!state.place &&
            chdWithin(asText(state.place.id), path.getAttribute("data-chd-place")));
        });
      });
    }
    var counted = (section.regions || []).filter(function (r) { return Number(r.count) > 0; });
    if (!counted.length) {
      pane.appendChild(el("p", "chd-note", declaredNoun ? "No " + nouns.many + " yet." : "Nothing placed yet."));
      return;
    }
    // In the declared noun: a channel of farms or venues is not "who works there".
    pane.appendChild(el("p", "chd-note", "Pick a county to see its " + nouns.many + "."));
    var row = el("div", "chd-leaves");
    row.setAttribute("data-chd-leaves", "places");
    counted.forEach(function (r) {
      var chip = el("button", "chd-chip");
      chip.type = "button";
      chip.appendChild(el("span", "", asText(r.label)));
      chip.appendChild(el("span", "chd-chip__n", String(r.count)));
      chip.addEventListener("click", function () {
        if (target) ctx.filter(target, "place", { id: asText(r.node), label: asText(r.label) });
      });
      row.appendChild(chip);
    });
    pane.appendChild(row);
  }

  // A TAXA TAB: the sandbox's own tree of taxa, drawn by the Almanac's browser from the
  // dataset the section carries, each profile's photograph at the address the session gives
  // for its slot. The browser is a module of its own (`v2_portal_almanac.js`; a site
  // vendors it as /js/almanac.js): in the portal's shell it is loaded as the shell loads
  // any deferred module, and on a page with no shell from the site's own copy.
  var ALMANAC_SRC = "/js/almanac.js";
  var TAXA_HASH = "taxa";
  var almanacLoading = null;
  function loadAlmanac() {
    if (window.MicyteAlmanac) return Promise.resolve();
    if (almanacLoading) return almanacLoading;
    if (typeof window.__MYCITE_V2_LOAD_SHELL_MODULE === "function") {
      almanacLoading = Promise.resolve(window.__MYCITE_V2_LOAD_SHELL_MODULE("almanac", { reason: "channel_taxa" }));
    } else {
      almanacLoading = new Promise(function (resolve, reject) {
        var tag = document.createElement("script");
        tag.src = ALMANAC_SRC;
        tag.onload = function () { resolve(); };
        tag.onerror = function () { reject(new Error("almanac")); };
        (document.head || document.documentElement).appendChild(tag);
      });
    }
    // A load that failed may be tried again by the next tab drawn.
    almanacLoading.then(null, function () { almanacLoading = null; });
    return almanacLoading;
  }
  function renderTaxaTab(payload, section, pane) {
    if (!section.dataset) {
      pane.appendChild(el("p", "chd-soon", asText(section.note) || "No taxa to draw."));
      return;
    }
    var host = el("div", "chd-taxa");
    host.setAttribute("data-channel-taxa", "");
    host.appendChild(el("p", "channel-session__empty", "Loading the taxa\u2026"));
    pane.appendChild(host);
    var photos = {};
    Object.keys(section.photos || {}).forEach(function (slot) {
      photos[slot] = chdSrc(payload, section.photos[slot]);
    });
    // A page with no shell keeps the taxon in view in its own address (`#taxa:txa=<id>`),
    // so a taxon can be linked to and Back goes back. In the shell the address is the
    // shell's, and the browser keeps its place itself.
    var routed = typeof window.__MYCITE_V2_LOAD_SHELL_MODULE !== "function";
    function asked() {
      var h = asText(window.location.hash).replace(/^#/, "");
      return h.indexOf(TAXA_HASH + ":") === 0 ? h.slice(TAXA_HASH.length + 1) : "";
    }
    function draw() {
      host.innerHTML = "";
      if (!window.MicyteAlmanac) {
        host.appendChild(el("p", "channel-session__empty", "The taxa browser could not be loaded."));
        return;
      }
      var view = window.MicyteAlmanac.mount(host, { dataset: section.dataset,
        images: { bySlot: photos }, hash: routed ? TAXA_HASH : null });
      if (!routed) return;
      function follow() { if (host.isConnected && view.ix) view.applyArg(asked()); }
      view.ready.then(function () { if (asked()) follow(); });
      window.addEventListener("hashchange", follow);
    }
    loadAlmanac().then(draw, draw);
  }

  var DECLARED_KINDS = {
    members: renderMembersTab,
    classes: renderClassesTab,
    places: renderPlacesTab,
    taxa: renderTaxaTab,
    soon: function (payload, section, pane) {
      pane.appendChild(el("p", "chd-soon", asText(section.note) || "Coming soon."));
    },
  };

  // The columns are the payload's names and each row a dict keyed by them; a cell that is
  // not text is shown as its JSON. Worn like the demand pane's lots table, which both
  // stylesheets that host this renderer already style.
  function renderRecordSession(payload, bodyNode) {
    var columns = Array.isArray(payload.columns) ? payload.columns.map(asText) : [];
    var rows = Array.isArray(payload.rows) ? payload.rows : [];
    var root = el("div", "channel-session");
    var count = asText(payload.count_label);
    var size = rows.length + (rows.length === 1 ? " row" : " rows");
    root.appendChild(el("p", "channel-session__empty", count ? count + ", " + size : size));
    if (columns.length && rows.length) {
      var wrap = el("div", "channel-session__records");
      wrap.style.overflowX = "auto";
      var table = el("table", "channel-demand__lots");
      var hrow = el("tr");
      columns.forEach(function (name) { hrow.appendChild(el("th", "", name)); });
      var thead = el("thead");
      thead.appendChild(hrow);
      table.appendChild(thead);
      var tbody = el("tbody");
      rows.forEach(function (row) {
        var tr = el("tr");
        columns.forEach(function (name) {
          var value = row && typeof row === "object" ? row[name] : "";
          tr.appendChild(el("td", "", value !== null && typeof value === "object"
            ? JSON.stringify(value) : asText(value)));
        });
        tbody.appendChild(tr);
      });
      table.appendChild(tbody);
      wrap.appendChild(table);
      root.appendChild(wrap);
    }
    bodyNode.appendChild(root);
  }

  // ---- THE DOMAIN GRAPH (operator, 2026-11-20) -------------------------------
  //
  // One drawing for every tree of nodes a person navigates: a sandbox's local domain, a
  // SAMRAS structure, and the taxonomy a channel's visitors browse. The operator: "each node
  // to stem from the top right, to the bottom left direction. The circle is meant to hold
  // the glyph ... The circle contains the glyph and is where node vector lines curve to
  // connect child and parent nodes, the box contains the collapse or expand arrow. Remove
  // the three dots from the design and instead allow for titles of nodes to be shown by
  // hover over them, and right clicking provides the option to edit the node".
  //
  // So: the root at the top right; a node's children in the row below it, left to right in
  // the order they are numbered — the operator's HandyWork mock-ups (2026-11-24) draw
  // construction, technician, maintenance, and plumbing first under construction (the fit,
  // below, decides where that family stands).
  // A node is a circle (whatever glyph the caller hands
  // it) with a box tucked behind its right side (the arrow, or a ring for a leaf). Nothing
  // is printed under a node: its title is a tip on hover or keyboard focus, and a tap or a
  // click on the circle WIDENS the node's card to carry its title, the arrow at the card's end
  // (the operator, 2026-12-01: no popup on selection); the row re-fits around the wide card.
  // The menu is the caller's: right-click, a long press, or the
  // context-menu key asks `spec.menu(node)` for its items.
  //
  // It lives HERE, in the detachable viewer, because this is the one package that travels
  // alone (micyte.com and every site-core site load it with nothing else), and a channel's
  // taxonomy draws with it there. The portal's own domain faces load this module for it, so
  // the two never fork. Its stylesheet comes with it for the same reason; a page's colours
  // reach it through `--pdg-*` custom properties.
  // TIGHT is the narrowest gap a crowded row closes to before it pages; ARROW and AGAP are a
  // pager arrow and its gap to the nodes; SWIPE is how far a thumb travels to page a row.
  // WIDE is what a picked node's card adds to its title's width: the circle's reach to the
  // box, the box's padding, its two borders and the arrow at its end (the stylesheet's
  // `.pdg__box--wide`), and a pixel for rounding.
  var PDG = { D: 40, W: 60, GAP: 14, TIGHT: 8, ROW: 72, PAD: 16, BAR: 40, R: 8, PRESS: 480,
              SLOP: 8, ARROW: 30, AGAP: 8, SWIPE: 36, WIDE: 79 };
  // A frame narrower than PDG_COMPACT_BELOW draws every node smaller, so a family of six
  // stands in one row on a phone, as the operator's mock-ups draw it (2026-11-24); a desk's
  // frame keeps the larger node. The stylesheet's `.pdg--compact` rules are these numbers.
  var PDG_COMPACT = { D: 34, W: 50, GAP: 10, TIGHT: 6, ROW: 60, PAD: 16, BAR: 34, R: 7, PRESS: 480,
                      SLOP: 8, ARROW: 26, AGAP: 6, SWIPE: 36, WIDE: 67 };
  var PDG_COMPACT_BELOW = 520;
  // THE LABELLED TREE (2026-12-06, the owner's design handoff: "I was hopping to keep the graph
  // tree but I think the labels help too", answered there by a tree that prints a name under
  // every node). A caller asks for it with `spec.labels`; a graph that does not is drawn as
  // above. A labelled node is a COLUMN: its circle in the middle, its name under it in two
  // lines at most, so no node is told by its glyph alone. H is the column's height, which the
  // rows are spaced by; W is the narrowest a column is drawn and GROW the widest a row with
  // room to spare lets each of its columns be, so four groups share a phone's width and
  // "Miscellaneous" is not cut. A pager is a dashed box that says how many it hides
  // ("+4 more"), ARROW wide and PAGE_H tall, in the row of circles; ENDS opens a paged row on
  // the end that holds its open node (see `pdgWindow`). Nothing widens on a pick and no tip
  // is shown: the name is already printed. The name's own numbers are the stylesheet's
  // (`.pdg__name`): NAME is the space over it, LINE and FONT its line and its size, BLEED how
  // far it reaches past its column on each side, FLOOR the smallest a name is ever drawn.
  var PDG_LABEL = { D: 40, W: 92, GROW: 128, H: 80, GAP: 10, TIGHT: 6, ROW: 110, PAD: 16, BAR: 40,
                    R: 8, PRESS: 480, SLOP: 8, ARROW: 68, PAGE_H: 40, AGAP: 8, SWIPE: 36, WIDE: 0,
                    CENTRED: true, ENDS: true, NAME: 4, LINE: 16, FONT: 13, BLEED: 2, FLOOR: 10.5 };
  var PDG_LABEL_COMPACT = { D: 40, W: 64, GROW: 96, H: 72, GAP: 4, TIGHT: 4, ROW: 100, PAD: 4,
                            BAR: 36, R: 7, PRESS: 480, SLOP: 8, ARROW: 56, PAGE_H: 40, AGAP: 4,
                            SWIPE: 36, WIDE: 0, CENTRED: true, ENDS: true, NAME: 4, LINE: 14,
                            FONT: 12, BLEED: 0, FLOOR: 10 };
  // THE DISCS (2026-12-11; the owner, 2026-12-10, of a sandbox pressed on the instance's graph:
  // "Selecting a sandbox should open the redesigned graph node surface"). A caller asks for it
  // with `spec.look: "discs"`. It is the labelled tree's layout in that graph's look: every
  // node a filled disc with its glyph in it and its name under it, the lines as thick as that
  // graph's. The ROOT is a disc too, at the head of the tree, in the middle: HUB wide, its
  // name under it, and BAR is what that head takes. Where the caller hands a way out of the
  // tree (`spec.back`), it is a smaller disc over the root: BACK wide, its name under it,
  // STEM of line between the two. TOP is the room over the head, and ELBOW the corner a thick
  // line turns by. A node that opens nothing is drawn hollow (`node.still`), and a press on
  // it offers its menu. The tip is kept, for what a node says besides its printed name.
  // A column is as wide as its row has room for: GROW where the row is short, down to W (the
  // disc and a margin) where it is crowded, and only a row too long at W pages. At 96 a
  // desk's frame of 1125px paged a row of eleven; at 68 it shows fourteen, their names in
  // two lines.
  var PDG_DISC = { D: 56, W: 68, GROW: 132, H: 92, GAP: 10, TIGHT: 6, ROW: 124, PAD: 16, TOP: 16,
                   BAR: 94, HUB: 72, BACK: 44, STEM: 14, R: 8, ELBOW: 12, PRESS: 480, SLOP: 8,
                   ARROW: 68, PAGE_H: 40, AGAP: 8, SWIPE: 36, WIDE: 0, CENTRED: true, ENDS: true,
                   NAME: 4, LINE: 16, FONT: 13, BLEED: 2, FLOOR: 10.5 };
  var PDG_DISC_COMPACT = { D: 48, W: 64, GROW: 96, H: 80, GAP: 4, TIGHT: 4, ROW: 108, PAD: 4,
                           TOP: 12, BAR: 84, HUB: 64, BACK: 40, STEM: 12, R: 7, ELBOW: 10,
                           PRESS: 480, SLOP: 8, ARROW: 56, PAGE_H: 40, AGAP: 4, SWIPE: 36,
                           WIDE: 0, CENTRED: true, ENDS: true, NAME: 4, LINE: 14, FONT: 12,
                           BLEED: 0, FLOOR: 10 };
  // How far the graph zooms out and in. Out stops where a node is still a thing to tap; in,
  // where one fills a phone's width.
  var PDG_ZOOM = { MIN: 0.5, MAX: 3 };
  var PDG_CSS = [
    ".pdg{position:relative;color:var(--pdg-ink,currentColor);min-width:0}",
    // A pinch on the graph zooms THE GRAPH, never the page under it (2026-11-30), so neither
    // the frame nor the canvas lets the browser have one; zoomed in, a finger moves the graph
    // both ways, which is how a zoomed graph is traversed.
    ".pdg__frame{position:relative;overflow:auto;-webkit-overflow-scrolling:touch;max-width:100%;touch-action:pan-x pan-y}",
    ".pdg__canvas{position:relative;margin-left:auto;touch-action:pan-y}",
    ".pdg.is-zoomed .pdg__canvas{touch-action:pan-x pan-y}",
    ".pdg__zoom{position:absolute;left:8px;top:8px;z-index:4;box-sizing:border-box;min-width:52px;height:28px;padding:0 10px;border:1.5px solid currentColor;border-radius:14px;background:var(--pdg-paper,Canvas);color:inherit;font:600 12px/1 system-ui,sans-serif;font-variant-numeric:tabular-nums;cursor:pointer}",
    ".pdg__zoom[hidden]{display:none}",
    ".pdg__empty{margin:12px 16px 16px;text-align:right;font-size:13px;opacity:.75}",
    ".pdg__empty[hidden]{display:none}",
    ".pdg__links{position:absolute;left:0;top:0;overflow:visible;pointer-events:none}",
    ".pdg__links path{fill:none;stroke:var(--pdg-line,currentColor);stroke-width:1.5;stroke-linecap:round;stroke-linejoin:round}",
    ".pdg__node{position:absolute;width:60px;height:40px;-webkit-touch-callout:none;-webkit-user-select:none;user-select:none;touch-action:manipulation}",
    ".pdg__circle{position:absolute;left:0;top:0;z-index:2;box-sizing:border-box;width:40px;height:40px;padding:0;border:1.5px solid currentColor;border-radius:50%;background:var(--pdg-fill,var(--pdg-paper,Canvas));color:inherit;display:flex;align-items:center;justify-content:center;cursor:pointer;overflow:visible}",
    ".pdg__circle svg,.pdg__circle img{width:26px;height:26px;display:block}",
    ".pdg__box{position:absolute;left:31px;top:5px;z-index:1;box-sizing:border-box;width:24px;height:30px;padding:0 0 0 7px;border:1.5px solid currentColor;border-radius:2px;background:var(--pdg-fill,var(--pdg-paper,Canvas));color:inherit;display:flex;align-items:center;justify-content:center;cursor:pointer}",
    ".pdg__box svg{width:11px;height:11px;display:block}",
    ".pdg__box--leaf{cursor:default}",
    // A node with nothing under it opens nothing: a small dot where the arrow would be
    // (the operator, 2026-11-26), not a ring that read as a button.
    ".pdg__box--leaf i{width:3px;height:3px;border-radius:50%;background:currentColor}",
    // A PICKED node's card widens to carry its title, the arrow at its end (the operator,
    // 2026-12-01: "the nodes don't show a popup upon selection but rather expand the node card
    // to show a title"). A sub-line, where the caller gives one, sits under the title.
    ".pdg__node.is-wide{z-index:3}",
    ".pdg__box--wide{justify-content:space-between;gap:6px;padding:0 7px 0 15px}",
    ".pdg__boxTitle{min-width:0;flex:1 1 auto;display:flex;flex-direction:column;align-items:center;justify-content:center;white-space:nowrap}",
    ".pdg__boxTitle b{max-width:100%;font:600 14px/16px system-ui,sans-serif;overflow:hidden;text-overflow:ellipsis}",
    ".pdg__boxTitle small{max-width:100%;font:400 10.5px/12px system-ui,sans-serif;opacity:.78;overflow:hidden;text-overflow:ellipsis}",
    ".pdg__box--wide svg,.pdg__box--wide i{flex:0 0 auto}",
    ".pdg__measure{position:absolute;left:0;top:0;visibility:hidden;pointer-events:none;white-space:nowrap}",
    ".pdg__measure b,.pdg__measure small{display:block;width:max-content}",
    ".pdg__node.is-open .pdg__circle{border-width:2.5px}",
    ".pdg__node.is-mark .pdg__circle{border-color:var(--pdg-accent,currentColor);color:var(--pdg-accent,currentColor)}",
    ".pdg__node.is-quiet .pdg__circle{border-style:dashed}",
    ".pdg__node.is-dim{opacity:.28}",
    ".pdg__node.is-picked .pdg__circle{box-shadow:0 0 0 2px var(--pdg-paper,Canvas),0 0 0 4px var(--pdg-ink,CanvasText)}",
    ".pdg__badge{position:absolute;right:-7px;top:-7px;min-width:16px;height:16px;box-sizing:border-box;padding:0 4px;border-radius:8px;background:var(--pdg-accent,currentColor);color:var(--pdg-on-accent,#fff);font:600 10px/16px system-ui,sans-serif;text-align:center}",
    ".pdg__diamond{position:absolute;left:14px;top:47px;width:12px;height:12px;fill:none;stroke:currentColor;stroke-width:1.5}",
    ".pdg__bar{position:absolute;top:16px;right:16px;z-index:2;box-sizing:border-box;height:40px;max-width:calc(100% - 32px);display:flex;align-items:center;gap:8px;padding:0 12px 0 8px;border:1.5px solid currentColor;border-radius:3px;background:var(--pdg-paper,Canvas);font-weight:600;font-size:15px;white-space:nowrap;-webkit-touch-callout:none;user-select:none}",
    ".pdg__bar svg{width:22px;height:22px;flex:0 0 auto}",
    // ONE on-theme colour for where the visitor is (the operator, 2026-11-28, replacing the
    // six hues): the bar, each open node and the row shown last wear the trail; every other
    // node the rest, a shade off the paper so its circle still reads as a thing to tap.
    ".pdg--trail{--pdg-fill:var(--pdg-rest,color-mix(in srgb,var(--pdg-ink,#464646) 13%,var(--pdg-paper,#f0eedc)))}",
    ".pdg--trail .pdg__node.is-trail{--pdg-fill:var(--pdg-trail,color-mix(in srgb,var(--pdg-accent,#1e6c93) 22%,var(--pdg-paper,#f0eedc)))}",
    ".pdg--trail .pdg__bar{background:var(--pdg-trail,color-mix(in srgb,var(--pdg-accent,#1e6c93) 22%,var(--pdg-paper,#f0eedc)))}",
    ".pdg__barTitle{overflow:hidden;text-overflow:ellipsis}",
    ".pdg__page{position:absolute;z-index:2;box-sizing:border-box;width:30px;height:30px;padding:0;border:0;background:none;color:inherit;cursor:pointer}",
    ".pdg__page svg{width:30px;height:30px;display:block;overflow:visible}",
    ".pdg__pageEdge{fill:var(--pdg-paper,Canvas);stroke:currentColor;stroke-width:1.5;stroke-linejoin:round}",
    ".pdg__pageTurn{fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}",
    "@keyframes pdg-from-left{from{transform:translateX(-16px);opacity:.3}to{transform:none;opacity:1}}",
    "@keyframes pdg-from-right{from{transform:translateX(16px);opacity:.3}to{transform:none;opacity:1}}",
    ".pdg__node.pdg--fromLeft{animation:pdg-from-left .18s ease-out}",
    ".pdg__node.pdg--fromRight{animation:pdg-from-right .18s ease-out}",
    "@media (prefers-reduced-motion:reduce){.pdg__node.pdg--fromLeft,.pdg__node.pdg--fromRight{animation:none}}",
    ".pdg__circle:focus-visible,.pdg__box:focus-visible,.pdg__bar:focus-visible,.pdg__page:focus-visible,.pdg__zoom:focus-visible{outline:2px solid var(--pdg-accent,Highlight);outline-offset:2px}",
    ".pdg__tip{position:absolute;z-index:5;max-width:240px;padding:6px 9px;border-radius:3px;background:var(--pdg-tip,#2f2f2f);color:var(--pdg-on-tip,#f3efe4);font-size:13px;line-height:1.35;pointer-events:none;box-shadow:0 2px 8px rgba(0,0,0,.25)}",
    ".pdg__tip b{display:block;font-weight:600;overflow-wrap:anywhere}",
    ".pdg__tip small{display:block;margin-top:1px;font-size:11.5px;opacity:.78;overflow-wrap:anywhere}",
    ".pdg__menu{position:fixed;z-index:1000;box-sizing:border-box;min-width:190px;max-width:min(270px,calc(100vw - 16px));padding:4px;border:1px solid var(--pdg-line,currentColor);border-radius:3px;background:var(--pdg-paper,Canvas);color:var(--pdg-ink,CanvasText);box-shadow:0 6px 22px rgba(0,0,0,.24);font-size:14px;line-height:1.3}",
    ".pdg__menuHead{padding:7px 10px 6px;font-weight:600;border-bottom:1px solid var(--pdg-line,currentColor);margin-bottom:3px;overflow-wrap:anywhere}",
    ".pdg__menuItem{display:block;width:100%;min-height:40px;box-sizing:border-box;padding:9px 10px;border:0;border-radius:2px;background:none;color:inherit;font:inherit;text-align:left;cursor:pointer}",
    ".pdg__menuItem:focus-visible {background:var(--pdg-hover,rgba(127,127,127,.16));outline:none}@media (hover: hover) { .pdg__menuItem:hover:not([disabled]) {background:var(--pdg-hover,rgba(127,127,127,.16));outline:none} }",
    ".pdg__menuItem[disabled]{cursor:default;opacity:.62}",
    ".pdg__menuWhy{display:block;margin-top:2px;font-size:12px;opacity:.85}",
    ".pdg--compact .pdg__node{width:50px;height:34px}",
    ".pdg--compact .pdg__circle{width:34px;height:34px}",
    ".pdg--compact .pdg__circle svg,.pdg--compact .pdg__circle img{width:22px;height:22px}",
    ".pdg--compact .pdg__box{left:26px;top:4px;width:21px;height:26px;padding-left:6px}",
    ".pdg--compact .pdg__box svg{width:10px;height:10px}",
    ".pdg--compact .pdg__box--wide{padding:0 6px 0 12px}",
    ".pdg--compact .pdg__boxTitle b{font-size:13px;line-height:15px}",
    ".pdg--compact .pdg__boxTitle small{font-size:10px;line-height:11px}",
    ".pdg--compact .pdg__bar{height:34px;font-size:14px}",
    ".pdg--compact .pdg__bar svg{width:20px;height:20px}",
    ".pdg--compact .pdg__page,.pdg--compact .pdg__page svg{width:26px;height:26px}",
    ".pdg--compact .pdg__diamond{left:11px;top:41px}",
    // The labelled tree: the circle in the middle of its column, the name under it. On a desk
    // the name reaches two pixels past its column on each side (BLEED); on a phone, where the
    // columns stand four pixels apart, it keeps to its column so two names never touch.
    ".pdg--labels .pdg__circle{left:50%;width:40px;height:40px;margin-left:-20px}",
    ".pdg--labels .pdg__circle svg,.pdg--labels .pdg__circle img{width:26px;height:26px}",
    // The name wears no ground of its own: it stands on whatever the tree is drawn on, and no
    // line passes behind it (an open node's line down starts under its name, `drop`). With a
    // ground it drew a box behind every name wherever the node's fill is not the page's.
    ".pdg__name{position:absolute;left:-2px;right:-2px;top:40px;box-sizing:border-box;padding:4px 0 0;display:flex;align-items:flex-start;justify-content:center;gap:2px;color:var(--pdg-ink,currentColor);font:500 13px/16px system-ui,sans-serif;text-align:center;cursor:pointer}",
    ".pdg__name>span{min-width:0;display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;overflow:hidden;overflow-wrap:break-word}",
    // A node that opens wears a small turn on its circle's rim: shut, to the right; open,
    // down. It stands on the circle, not beside the name, so the name keeps its column's
    // whole width (beside the name it cut "Construction" on a phone).
    ".pdg__turn{position:absolute;right:-4px;bottom:-2px;box-sizing:border-box;width:16px;height:16px;border:1.5px solid currentColor;border-radius:50%;background:var(--pdg-paper,Canvas);display:flex;align-items:center;justify-content:center}",
    ".pdg__circle .pdg__turn svg{width:8px;height:8px}",
    // Open or picked is said in COLOUR, never in weight: a heavier name is a wider one, and
    // the open "Maintenance" broke as "Maintenanc/e" on the live page (2026-12-06).
    ".pdg__node.is-open .pdg__name,.pdg__node.is-picked .pdg__name{color:var(--pdg-accent,currentColor)}",
    ".pdg--labels.pdg--compact .pdg__name{left:0;right:0;font-size:12px;line-height:14px}",
    ".pdg__measure i{display:block;width:max-content;font:normal 500 13px/16px system-ui,sans-serif}",
    ".pdg--compact .pdg__measure i{font-size:12px;line-height:14px}",
    ".pdg--labels .pdg__bar{right:auto;left:50%;transform:translateX(-50%)}",
    ".pdg__page--more{border:1.5px dashed var(--pdg-line,currentColor);border-radius:2px;background:var(--pdg-paper,Canvas);padding:0 2px;font:600 12px/13px system-ui,sans-serif;text-align:center}",
    // THE DISCS (a caller's `spec.look`). Every rule below is under the look's own class, so a
    // tree that did not ask for it is drawn exactly as it was. Five roles colour it, each with
    // the owner's picture as its fallback (measured off his file, 2026-12-11): the disc and its
    // rim, the glyph, the ground a hollow disc shows, and the WIRE, which is the lines and a
    // ring inside every disc's edge. On a pale page the wire is the disc's own colour and the
    // ring cannot be seen; on a dark page the host hands a pale wire and the ring is what tells
    // a disc from the page.
    ".pdg--discs .pdg__links path{stroke:var(--pdg-wire,#4c4c4c);stroke-width:4.4}",
    ".pdg--discs .pdg__circle{width:56px;height:56px;margin-left:-28px;border:0;background:radial-gradient(circle at 50% 44%,var(--pdg-disc,#4c4c4c) 30%,var(--pdg-disc-rim,#414141) 170%);box-shadow:inset 0 0 0 2px var(--pdg-wire,#4c4c4c),var(--pdg-state,0 0 0 0 transparent);color:var(--pdg-glyph,#c3d9e8)}",
    ".pdg--discs .pdg__circle svg,.pdg--discs .pdg__circle img{width:28px;height:28px}",
    ".pdg--discs .pdg__name{top:56px}",
    ".pdg--discs.pdg--compact .pdg__circle{width:48px;height:48px;margin-left:-24px}",
    ".pdg--discs.pdg--compact .pdg__circle svg,.pdg--discs.pdg--compact .pdg__circle img{width:24px;height:24px}",
    ".pdg--discs.pdg--compact .pdg__name{top:48px}",
    // The turn a node that opens wears stands on the ground, in the wire's colour.
    ".pdg--discs .pdg__turn{right:-3px;bottom:-1px;width:20px;height:20px;border:2px solid var(--pdg-wire,#4c4c4c);background:var(--pdg-ground,#e8e5d0);color:var(--pdg-wire,#4c4c4c)}",
    ".pdg--discs .pdg__circle .pdg__turn svg{width:10px;height:10px}",
    // The node being edited, and the one a filter names, are ringed OUTSIDE the disc, clear of
    // it by the ground; the glyph keeps its colour (an accent glyph is lost on a dark disc).
    ".pdg--discs .pdg__node.is-mark .pdg__circle{--pdg-state:0 0 0 3px var(--pdg-ground,#e8e5d0),0 0 0 5px var(--pdg-accent,#1e6c93);color:var(--pdg-glyph,#c3d9e8)}",
    ".pdg--discs .pdg__node.is-picked .pdg__circle{box-shadow:inset 0 0 0 2px var(--pdg-wire,#4c4c4c),0 0 0 3px var(--pdg-ground,#e8e5d0),0 0 0 5px var(--pdg-ink,CanvasText)}",
    // A NODE THAT OPENS NOTHING IS HOLLOW: a ring on the ground, in every theme and without
    // colour (a press on it offers its menu). So is one the tree marks as empty, its ring
    // dashed.
    ".pdg--discs .pdg__node.is-still .pdg__circle,.pdg--discs .pdg__node.is-quiet .pdg__circle{background:var(--pdg-ground,#e8e5d0);box-shadow:inset 0 0 0 3px var(--pdg-wire,#4c4c4c),var(--pdg-state,0 0 0 0 transparent);color:var(--pdg-wire,#4c4c4c)}",
    ".pdg--discs .pdg__node.is-quiet .pdg__circle{box-shadow:var(--pdg-state,0 0 0 0 transparent);border:3px dashed var(--pdg-wire,#4c4c4c)}",
    ".pdg--discs .pdg__page--more{border:2px dashed var(--pdg-wire,#4c4c4c);border-radius:999px;background:var(--pdg-ground,#e8e5d0)}",
    // THE HEAD: the root's disc with its name under it, in the middle; over it, where the
    // caller hands one, the way back, a smaller disc with its own name.
    ".pdg--discs .pdg__bar{right:auto;left:50%;transform:translateX(-50%);height:auto;max-width:calc(100% - 16px);flex-direction:column;gap:0;padding:0;border:0;border-radius:0;background:none;font:600 13px/16px system-ui,sans-serif;color:var(--pdg-ink,currentColor)}",
    ".pdg__hub{flex:0 0 auto;box-sizing:border-box;width:72px;height:72px;border-radius:50%;display:flex;align-items:center;justify-content:center;background:radial-gradient(circle at 50% 44%,var(--pdg-disc,#4c4c4c) 30%,var(--pdg-disc-rim,#414141) 170%);box-shadow:inset 0 0 0 2px var(--pdg-wire,#4c4c4c);color:var(--pdg-glyph,#c3d9e8)}",
    ".pdg--discs .pdg__bar svg{width:34px;height:34px}",
    ".pdg--discs .pdg__barTitle{max-width:100%;margin-top:4px;white-space:nowrap}",
    ".pdg--discs.pdg--compact .pdg__bar{height:auto;font-size:12px;line-height:14px}",
    ".pdg--compact .pdg__hub{width:64px;height:64px}",
    ".pdg--discs.pdg--compact .pdg__bar svg{width:30px;height:30px}",
    ".pdg--discs .pdg__bar:focus-visible{outline:none}",
    ".pdg--discs .pdg__bar:focus-visible .pdg__hub{outline:2px solid var(--pdg-accent,Highlight);outline-offset:3px}",
    ".pdg__back{position:absolute;left:50%;transform:translateX(-50%);z-index:2;display:flex;flex-direction:column;align-items:center;margin:0;padding:0;border:0;background:none;color:var(--pdg-ink,currentColor);font:500 13px/16px system-ui,sans-serif;text-decoration:none;cursor:pointer;-webkit-tap-highlight-color:transparent}",
    ".pdg__backDisc{box-sizing:border-box;width:44px;height:44px;border-radius:50%;display:flex;align-items:center;justify-content:center;background:radial-gradient(circle at 50% 44%,var(--pdg-disc,#4c4c4c) 30%,var(--pdg-disc-rim,#414141) 170%);box-shadow:inset 0 0 0 2px var(--pdg-wire,#4c4c4c);color:var(--pdg-glyph,#c3d9e8)}",
    ".pdg__backDisc svg{width:22px;height:22px;display:block}",
    ".pdg__backName{margin-top:4px;white-space:nowrap}",
    ".pdg--compact .pdg__back{font-size:12px;line-height:14px}",
    ".pdg--compact .pdg__backDisc{width:40px;height:40px}",
    ".pdg--compact .pdg__backDisc svg{width:20px;height:20px}",
    ".pdg__back:focus-visible{outline:none}",
    ".pdg__back:focus-visible .pdg__backDisc{outline:2px solid var(--pdg-accent,Highlight);outline-offset:3px}",
    // What a labelled tree's menu says under the node's title (the tip said it; there is none).
    ".pdg__menuSub{display:block;margin-top:2px;font-weight:400;font-size:12px;opacity:.78;overflow-wrap:anywhere}",
    // What an empty tree says stands under its root, in the middle, as the root does.
    ".pdg--discs .pdg__empty{margin:14px 16px 20px;text-align:center}",
  ].join("\n");

  function pdgStyle() {
    if (document.getElementById("pdg-style")) return;
    var style = document.createElement("style");
    style.id = "pdg-style";
    style.textContent = PDG_CSS;
    (document.head || document.documentElement).appendChild(style);
  }

  // What a labelled node that opens wears on its circle's rim: shut, a turn to the right; open, down.
  var PDG_TURN = {
    closed: '<svg viewBox="0 0 12 12" aria-hidden="true" focusable="false"><path d="M4 2l4 4-4 4" ' +
      'fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    open: '<svg viewBox="0 0 12 12" aria-hidden="true" focusable="false"><path d="M2 4l4 4 4-4" ' +
      'fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>',
  };

  var PDG_ARROW = {
    closed: '<svg viewBox="0 0 12 12" aria-hidden="true" focusable="false"><path d="M8 2 4 6l4 4" ' +
      'fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    open: '<svg viewBox="0 0 12 12" aria-hidden="true" focusable="false"><path d="M2 4l4 4 4-4" ' +
      'fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>',
  };

  // A pager arrow: the node box's outline with its outer side drawn to a point.
  var PDG_PAGE = {
    left: '<svg viewBox="0 0 30 30" aria-hidden="true" focusable="false">' +
      '<path class="pdg__pageEdge" d="M9.5 .75H29.25V29.25H9.5L.75 15z"/>' +
      '<path class="pdg__pageTurn" d="M18 9.5 12.5 15l5.5 5.5"/></svg>',
    right: '<svg viewBox="0 0 30 30" aria-hidden="true" focusable="false">' +
      '<path class="pdg__pageEdge" d="M20.5 .75H.75V29.25H20.5L29.25 15z"/>' +
      '<path class="pdg__pageTurn" d="M12 9.5l5.5 5.5-5.5 5.5"/></svg>',
  };

  function pdgEscape(value) {
    return asText(value).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  // A link from a parent's circle (its bottom) to a child's circle (its top): straight down
  // to the middle of the gap, a curve, along to the child, a curve, and down into it. A child
  // standing under its parent (to the pixel a rounding leaves) takes one straight stroke.
  // `mid` is the level the stroke runs along — a row's links share one, so a link leaving an
  // arrow (whose foot is higher than a circle's) runs with its neighbours; without it, halfway
  // down.
  function pdgLink(px, py, cx, cy, mid, corner) {
    if (Math.abs(px - cx) < 2) return "M" + px + "," + py + "V" + cy;
    var my = mid == null ? py + (cy - py) / 2 : mid;
    var r = Math.min(corner || PDG.R, Math.abs(px - cx) / 2, my - py, cy - my);
    var dir = cx < px ? -1 : 1;
    return "M" + px + "," + py + "V" + (my - r) + "Q" + px + "," + my + " " + (px + dir * r) + "," + my +
      "H" + (cx - dir * r) + "Q" + cx + "," + my + " " + cx + "," + (my + r) + "V" + cy;
  }

  // ---- THE FIT (operator, 2026-11-24) ----
  //
  // "Currently the nodes are allowed to go off screen, and they shouldn't. In the second mock
  // up image I show how nodes should be shown for shifting over to see others. Otherwise, like
  // in the first, they should try to center themselves."
  //
  // So the graph is laid out ROW BY ROW against the frame's own width, and nothing is drawn
  // outside it. A row is the families of the open nodes above it, in their parents' order.
  // Each family wants to stand centred under its parent (the top row under the bar's middle);
  // the row is then settled — order kept, nothing overlapping, everything inside the frame. A
  // row too wide for that closes its gaps; one still too wide PAGES: a window of as many nodes
  // as fit, beside an arrow on each side that hides some, counting the nodes it hides. A node paged out of
  // sight hands its place to the arrow on its side, and its children hang from that arrow.
  // An arrow stands only on a side that hides nodes, and the room an absent one would take
  // goes to nodes: a row opens on its first nodes and one arrow, on the right (the operator's
  // fourth mock-up, 2026-11-24).
  //
  // Pure — rows in, places out — so the property test can hand it generated trees. A row is
  // `{fams: [{parent, ids}], ids}`, ids left to right; `opts` carries the frame's width, the
  // first row's top, the root's anchor, the windows kept between draws (written back), and
  // what a window should show: `keep` (ids that must stay in view), `focus` (the node just
  // opened), `marked` and `isOpen`; `metrics`, the node's sizes (PDG, or PDG_COMPACT); and
  // `wide`, the pixels a node's card adds beyond the node's width — the picked node, widened to
  // its title, which the caller also keeps in view. Labelled metrics (PDG_LABEL) add three
  // things: a node's middle is its column's middle (CENTRED), a row with room to spare widens
  // its columns up to GROW, and the level a row's links run along is measured from the foot
  // of the column (H), not of the circle.
  function pdgSettle(items, lo, hi, gap) {
    var i;
    var last = items.length - 1;
    for (i = 1; i <= last; i += 1) items[i].L = Math.max(items[i].L, items[i - 1].L + items[i - 1].w + gap);
    if (items[last].L + items[last].w > hi) {
      items[last].L = hi - items[last].w;
      for (i = last - 1; i >= 0; i -= 1) items[i].L = Math.min(items[i].L, items[i + 1].L - gap - items[i].w);
    }
    if (items[0].L < lo) {
      items[0].L = lo;
      for (i = 1; i <= last; i += 1) items[i].L = Math.max(items[i].L, items[i - 1].L + items[i - 1].w + gap);
    }
  }

  // The window a paged row shows, `{s, k}`: `k` nodes from its `s`-th. A window at either end
  // has one arrow and shows `k1` nodes; one in the middle has two and shows `k2`.
  function pdgSpan(n, s, k1, k2) {
    if (s <= 0) return { s: 0, k: k1 };
    if (s >= n - k1) return { s: n - k1, k: k1 };
    return { s: s, k: k2 };
  }

  // Where a paged row's window starts. Kept while the row holds the same nodes (a resize keeps
  // the window's middle); otherwise the family just opened, from its first child; else a
  // marked node, else an open one, in the middle; else the row's first nodes. Whatever `keep`
  // names in the row is brought inside last — twice, because bringing it in can carry the
  // window to an end, where it holds more.
  function pdgWindow(row, depth, k1, k2, opts) {
    var n = row.ids.length;
    var key = row.ids.join("\u0001");
    var held = opts.windows[depth];
    var s = -1;
    if (held && held.key === key) {
      s = held.k1 === k1 ? held.s : Math.round(held.s + (held.k - k2) / 2);
    } else {
      var start = 0;
      row.fams.forEach(function (f) {
        if (s < 0 && opts.focus && f.parent === opts.focus) s = start;
        start += f.ids.length;
      });
      if (s < 0) {
        var at = -1;
        row.ids.forEach(function (id, i) { if (opts.marked && opts.marked(id)) at = i; });
        if (at < 0) row.ids.forEach(function (id, i) { if (opts.isOpen && opts.isOpen(id)) at = i; });
        // A window at an end shows a node more than one in the middle. Where a pager is as
        // wide as a node (ENDS, the labelled tree) the row opens on the end that holds the node
        // it must show, so a node is not traded for a box that says "+1 more".
        var ends = !!(opts.metrics && opts.metrics.ENDS);
        s = at < 0 ? 0
          : ends && at < k1 ? 0
          : ends && at >= n - k1 ? n - k1
          : at - Math.floor((k2 - 1) / 2);
      }
    }
    var w = pdgSpan(n, s, k1, k2);
    // A wide card is the node just picked, so it is brought in after anything else kept: where
    // a row cannot show both, the card the visitor tapped is the one shown.
    [opts.keep, opts.wide].forEach(function (held) {
      for (var pass = 0; pass < 2; pass += 1) {
        row.ids.forEach(function (id, i) {
          if (!held || !held[id]) return;
          if (i < w.s) w = pdgSpan(n, i, k1, k2);
          else if (i >= w.s + w.k) w = pdgSpan(n, i - w.k + 1, k1, k2);
        });
      }
    });
    opts.windows[depth] = { key: key, s: w.s, k: w.k, k1: k1, k2: k2 };
    return w;
  }

  function pdgFit(rows, opts) {
    var M = opts.metrics || PDG;
    var lo = M.PAD;
    var hi = opts.width - M.PAD;
    var avail = hi - lo;
    var wide = opts.wide || {};
    var out = { at: {}, anchor: {}, pagers: [], paged: {}, links: "" };
    opts.windows = opts.windows || {};
    var tall = M.H || M.D;
    var pageH = M.PAGE_H || M.ARROW;
    // The width of a node in the row being laid out, and its circle's middle from its left.
    var rowW = M.W;
    var cx0 = M.D / 2;
    function wd(id) { return rowW + (wide[id] || 0); }
    // Where each of `ids` stands from the first's left, `gap` apart: a wide card pushes the
    // nodes after it along.
    function offsets(ids, gap) {
      var o = 0;
      return ids.map(function (id) { var at = o; o += wd(id) + gap; return at; });
    }
    rows.forEach(function (row, d) {
      var top = opts.top + d * M.ROW;
      var mid = top - (M.ROW - tall) / 2;
      var n = row.ids.length;
      rowW = M.GROW ? Math.max(M.W, Math.min(M.GROW, Math.floor((avail - (n - 1) * M.GAP) / n))) : M.W;
      cx0 = M.CENTRED ? rowW / 2 : M.D / 2;
      var P = rowW + M.GAP;
      var famAt = {};
      var index = {};
      var feet = row.fams.map(function (f, i) {
        f.ids.forEach(function (id) { famAt[id] = i; });
        return f.parent ? out.anchor[f.parent] : { x: opts.rootX, y: opts.rootY };
      });
      row.ids.forEach(function (id, i) { index[id] = i; });
      var extra = 0;
      row.ids.forEach(function (id) { extra += wide[id] || 0; });
      var natural = extra;
      row.fams.forEach(function (f, i) { natural += f.ids.length * P - M.GAP + (i ? M.GAP : 0); });
      var lefts = {};
      var win = null;
      if (natural <= avail) {
        // Each family centred under its parent: the middle of its first and last circles.
        var items = row.fams.map(function (f, i) {
          var offs = offsets(f.ids, M.GAP);
          var last = offs[offs.length - 1];
          return { L: feet[i].x - cx0 - last / 2, w: last + wd(f.ids[f.ids.length - 1]), offs: offs };
        });
        pdgSettle(items, lo, hi, M.GAP);
        row.fams.forEach(function (f, i) {
          f.ids.forEach(function (id, j) { lefts[id] = items[i].L + items[i].offs[j]; });
        });
      } else {
        var arrows = n * M.W + extra + (n - 1) * M.TIGHT > avail;
        var room = M.ARROW + M.AGAP;
        // A wide card is kept in view, so the window counts it at its width.
        var fits = function (w) { return Math.max(1, Math.floor((w - extra + M.TIGHT) / (M.W + M.TIGHT))); };
        var shown = arrows ? pdgWindow(row, d, fits(avail - room), fits(avail - 2 * room), opts)
          : { s: 0, k: n };
        var s = shown.s;
        var k = shown.k;
        // An arrow holds the frame's edge on each side that hides nodes; between, the nodes
        // shown stand centred under their parents, as near as the arrows allow.
        var sideL = arrows && s > 0 ? room : 0;
        var sideR = arrows && s + k < n ? room : 0;
        var inner = avail - sideL - sideR;
        var showing = row.ids.slice(s, s + k);
        var extraIn = 0;
        showing.forEach(function (id) { extraIn += wide[id] || 0; });
        var gap = k > 1 ? Math.min(M.GAP, (inner - k * M.W - extraIn) / (k - 1)) : 0;
        var sum = 0;
        for (var v = s; v < s + k; v += 1) sum += feet[famAt[row.ids[v]]].x;
        var offs = offsets(showing, gap);
        var span = offs[k - 1] + wd(showing[k - 1]);
        var first = sum / k - cx0 - offs[k - 1] / 2;
        first = Math.max(lo + sideL, Math.min(hi - sideR - span, first));
        for (var j = 0; j < k; j += 1) lefts[showing[j]] = first + offs[j];
        if (arrows) {
          win = { s: s, k: k, left: lo + M.ARROW / 2, right: hi - M.ARROW / 2 };
          out.paged[d] = true;
          var arrowTop = top + (M.D - pageH) / 2;
          if (sideL) out.pagers.push({ depth: d, side: "left", left: lo, top: arrowTop, hidden: s });
          if (sideR) {
            out.pagers.push({ depth: d, side: "right", left: hi - M.ARROW, top: arrowTop,
                              hidden: n - s - k });
          }
        }
      }
      row.ids.forEach(function (id) {
        if (lefts[id] != null) {
          var left = Math.round(lefts[id]);
          var cx = M.CENTRED ? Math.round(left + cx0) : left + cx0;
          out.at[id] = { left: left, top: top, cx: cx, depth: d, w: rowW };
          // Where this node's line down starts: under its circle, or under its printed name
          // where the caller says how far down that reaches (`opts.drop`).
          out.anchor[id] = { x: cx, y: top + (opts.drop ? opts.drop(id, rowW) : M.D) };
        } else {
          out.anchor[id] = { x: Math.round(index[id] < win.s ? win.left : win.right),
                             y: top + (M.D + pageH) / 2 };
        }
      });
      row.fams.forEach(function (f, i) {
        var foot = feet[i];
        if (!foot || foot.y == null) return;
        var before = false;
        var after = false;
        f.ids.forEach(function (id) {
          if (out.at[id]) out.links += pdgLink(foot.x, foot.y, out.at[id].cx, top, mid, M.ELBOW);
          else if (index[id] < win.s) before = true;
          else after = true;
        });
        var arrowAt = top + (M.D - pageH) / 2;
        if (before) out.links += pdgLink(foot.x, foot.y, Math.round(win.left), arrowAt, mid, M.ELBOW);
        if (after) out.links += pdgLink(foot.x, foot.y, Math.round(win.right), arrowAt, mid, M.ELBOW);
      });
    });
    return out;
  }

  function drawDomainGraph(host, spec) {
    spec = spec || {};
    pdgStyle();
    var list = (spec.nodes || []).filter(function (n) { return n && asText(n.id); });
    var byId = {};
    var kids = {};
    list.forEach(function (n) { byId[asText(n.id)] = n; });
    list.forEach(function (n) {
      var parent = asText(n.parent);
      if (!byId[parent]) parent = "";
      (kids[parent] = kids[parent] || []).push(asText(n.id));
    });
    var tops = kids[""] || [];
    var path = spec.policy === "path";
    // The discs are the labelled tree in another look: every rule of a labelled tree holds.
    var discs = spec.look === "discs";
    var labels = !!spec.labels || discs;
    var back = discs && spec.bar && spec.back && asText(spec.back.title) ? spec.back : null;
    var opened = {};
    (spec.open || []).forEach(function (id) { if (byId[asText(id)]) opened[asText(id)] = true; });
    var bar = spec.bar ? spec.bar : null;
    var dimRule = null;
    var pickedId = "";
    var trail = {};

    var root = el("div", (spec.trail ? "pdg pdg--trail" : "pdg") + (labels ? " pdg--labels" : "") +
      (discs ? " pdg--discs" : ""));
    root.setAttribute("data-pdg", "");
    if (spec.label) root.setAttribute("aria-label", asText(spec.label));
    root.setAttribute("role", "group");
    var frame = el("div", "pdg__frame");
    frame.setAttribute("data-pdg-frame", "");
    var canvas = el("div", "pdg__canvas");
    frame.appendChild(canvas);
    // A graph with nothing beneath its bar still draws the bar — it is where the sandbox is
    // named — and says, under it, what the surface gave it to say.
    var note = el("p", "pdg__empty", asText(spec.empty));
    note.hidden = true;
    frame.appendChild(note);
    var tip = el("div", "pdg__tip");
    tip.setAttribute("role", "tooltip");
    tip.hidden = true;
    root.appendChild(frame);
    root.appendChild(tip);
    // ZOOM, inside the graph (the operator, 2026-11-30: zoom "on like a ... job type graph or
    // a local domain", not the screen). Two fingers, a trackpad's pinch, or Ctrl/⌘ with the
    // wheel scale the canvas about the point between the fingers, and the frame's own scroll
    // is the traverse. Zoomed OUT, the rows are laid out for the wider frame the zoom makes
    // room for, so more of a family stands in one row before it pages. While zoomed, this
    // says by how much, and a tap on it is the way back to 100%.
    var zoomBtn = el("button", "pdg__zoom");
    zoomBtn.type = "button";
    zoomBtn.hidden = true;
    root.appendChild(zoomBtn);
    host.appendChild(root);
    var zoomK = 1;
    var layoutK = 1;

    function isOpen(id) { return !!opened[id] && (kids[id] || []).length > 0; }

    // Opening a node under the PATH rule closes whatever was open beside it and below: one
    // open node per depth, so four thousand taxa never paint at once.
    function setOpen(id, want) {
      if (!byId[id] || !(kids[id] || []).length) return;
      if (!want) {
        delete opened[id];
        if (path) (function shut(a) { (kids[a] || []).forEach(function (k) { delete opened[k]; shut(k); }); })(id);
        return;
      }
      if (path) {
        var parent = asText(byId[id].parent);
        (kids[byId[parent] ? parent : ""] || []).forEach(function (sib) {
          if (sib !== id && opened[sib]) setOpen(sib, false);
        });
      }
      opened[id] = true;
    }

    // The rows the fit lays out: the top nodes, then each open node's children in the order
    // their parents stand, each family left to right as it is numbered. Only open nodes reach
    // a row, so a closed branch costs nothing however much is beneath it.
    function rowsOf() {
      var rows = [];
      var fams = tops.length ? [{ parent: "", ids: tops.slice() }] : [];
      while (fams.length) {
        var ids = [];
        fams.forEach(function (f) { ids.push.apply(ids, f.ids); });
        rows.push({ fams: fams, ids: ids });
        fams = [];
        ids.forEach(function (id) {
          if (isOpen(id)) fams.push({ parent: id, ids: kids[id].slice() });
        });
      }
      return rows;
    }

    // What the fit keeps between draws: each paged row's window; the node `reveal` brought
    // into view, kept in view (a resize included) until a row is paged by hand; the node last
    // opened, whose family its new row starts on. And the bar's own width, measured against
    // the frame it was drawn in, because the top row stands under its middle.
    var windows = {};
    var keep = "";
    var focus = "";
    var barW = 0;
    var barAt = -1;
    var drawnW = 0;
    var M = PDG;
    var lay = null;
    var at = {};
    // Each drawn node's element, by id, kept by draw(): the tip and the focus ask on every
    // hover and focus, and a tree opened deep draws hundreds of nodes.
    var elById = {};
    // The PICKED node, its card widened to its title (one at a time; a tap on its circle again
    // narrows it), the pixels it adds this draw, and the title it was measured for.
    var wideId = "";
    var wideNow = {};
    var measured = { key: "", w: 0 };
    var measure = el("span", "pdg__boxTitle pdg__measure");
    measure.setAttribute("aria-hidden", "true");
    root.appendChild(measure);
    // The node a pointer is pressing, from its press until just after the click it makes: the
    // focus that press gives the node, and the focus the click hands back after a redraw, are
    // not a keyboard's and show no tip (the card it widens says the title). `at` ages out a
    // press whose release landed outside the graph.
    var pressing = { id: "", at: 0 };

    function titleHtml(n) {
      return "<b>" + pdgEscape(asText(n.title) || asText(n.id)) + "</b>" +
        (n.sub ? "<small>" + pdgEscape(n.sub) + "</small>" : "");
    }

    // How wide the picked node's title is, in the node size drawn now.
    function titleWidth(n, compact) {
      var key = (compact ? "c" : "d") + "\u0001" + asText(n.title) + "\u0001" + asText(n.sub);
      if (measured.key !== key) {
        measure.innerHTML = titleHtml(n);
        measured = { key: key, w: Math.ceil(measure.getBoundingClientRect().width) };
      }
      return measured.w;
    }

    // How tall a node stands in the metrics drawn now: a labelled node's column, else its circle.
    function tallNow() { return M.H || M.D; }
    // The room over the tree, and what its head takes, in the metrics drawn now: the bar, or
    // in the discs' look the root's disc and its name, under the way back where there is one.
    function topNow() { return M.TOP != null ? M.TOP : M.PAD; }
    function backTall() { return back ? M.BACK + M.NAME + M.LINE + 2 + M.STEM : 0; }
    function headTall() { return bar ? M.BAR + backTall() : 0; }

    // HOW A PRINTED NAME FITS its column, `w` wide, in the metrics drawn now. `size` is a
    // smaller font for a name whose longest WORD is wider than the room it has, so the word
    // is drawn whole instead of broken inside itself (0: its own size fits); never under
    // FLOOR. A word too long even there is the one word that breaks, and `says` is the name
    // with a soft hyphen where it does, so the break is marked and the first line is full.
    // `lines` is how many lines the name then takes, which is where an open node's line
    // down starts.
    var nameWidths = {};
    var nameFits = {};
    function nameWidth(text, compact) {
      var key = (compact ? "c" : "d") + text;
      if (nameWidths[key] == null) {
        measure.innerHTML = "<i>" + pdgEscape(text) + "</i>";
        var w = measure.firstChild.getBoundingClientRect().width;
        if (!w) return 0;   // not laid out yet: ask again on the next draw
        nameWidths[key] = w;
      }
      return nameWidths[key];
    }
    function nameFit(id, w) {
      var n = byId[id];
      var text = n ? asText(n.title) || asText(id) : "";
      var compact = M === PDG_LABEL_COMPACT || M === PDG_DISC_COMPACT;
      var room = w + 2 * (M.BLEED || 0);
      var key = (compact ? "c" : "d") + room + "\u0001" + text;
      if (nameFits[key]) return nameFits[key];
      // In the discs' look a name is often an id (`project_roles`). It may break after an
      // underscore as a sentence breaks at a space: the break is a zero-width space, so a
      // name that fits one line is drawn as it is written. Measured without it, 2026-12-11:
      // `datum_types` was shrunk to its floor and then hyphenated before its last letter.
      var shown = discs ? text.replace(/_(?=[^\s_])/g, "_\u200B") : text;
      var widest = 0;
      shown.split(discs ? /[\s\u200B]+/ : /\s+/).forEach(function (word) {
        if (word) widest = Math.max(widest, nameWidth(word, compact));
      });
      var whole = nameWidth(text, compact);
      if (!whole) return { size: 0, says: "", lines: 1 };
      var size = widest > room
        ? Math.max(M.FLOOR, Math.floor(M.FONT * room / widest * 10) / 10) : 0;
      var k = size ? size / M.FONT : 1;
      var says = shown === text ? "" : shown;
      var hyphened = false;
      if (widest * k > room + 0.5) {
        hyphened = true;
        says = shown.split(discs ? /([\s\u200B]+)/ : /(\s+)/).map(function (word) {
          if (!word.trim() || nameWidth(word, compact) * k <= room + 0.5) return word;
          var at = word.length - 1;
          while (at > 2 && nameWidth(word.slice(0, at) + "-", compact) * k > room) at--;
          return word.slice(0, at) + "\u00AD" + word.slice(at);
        }).join("");
      }
      var fit = { size: size, says: says, lines: hyphened || whole * k > room + 0.5 ? 2 : 1 };
      nameFits[key] = fit;
      return fit;
    }

    function nodeHtml(n, x, y) {
      var id = asText(n.id);
      var many = (kids[id] || []).length;
      var open = isOpen(id);
      var title = asText(n.title) || id;
      var extra = wideNow[id] || 0;
      var cls = "pdg__node" + (open ? " is-open" : "") + (many ? " has-kids" : "") +
        (n.mark ? " is-mark" : "") + (n.quiet ? " is-quiet" : "") +
        (trail[id] ? " is-trail" : "") + (extra ? " is-wide" : "") + (n.still ? " is-still" : "") +
        (asText(n.className) ? " " + asText(n.className) : "");
      if (labels) {
        // One button, the circle, which says the name; the printed name under it is the same
        // act for a finger. A node that opens wears a turn on its rim; one that does not is
        // the thing picked.
        var say = pdgEscape(title + (n.sub ? ", " + n.sub : ""));
        var colW = (at[id] && at[id].w) || M.W;
        var fits = nameFit(id, colW);
        return '<div class="' + cls + '" data-pdg-node="' + pdgEscape(id) + '" style="left:' + x +
          "px;top:" + y + "px;width:" + colW + "px;height:" + M.H + 'px">' +
          '<button type="button" class="pdg__circle" data-pdg-circle="' + pdgEscape(id) + '"' +
          (many ? ' data-pdg-toggle="' + pdgEscape(id) + '" aria-expanded="' +
            (open ? "true" : "false") + '"' : "") + ' aria-label="' + say + '">' + (n.glyph || "") +
          (n.badge != null && asText(n.badge) !== "" ? '<span class="pdg__badge" aria-hidden="true">' +
            pdgEscape(n.badge) + "</span>" : "") +
          (many ? '<span class="pdg__turn" aria-hidden="true">' +
            (open ? PDG_TURN.open : PDG_TURN.closed) + "</span>" : "") + "</button>" +
          '<span class="pdg__name" data-pdg-name="' + pdgEscape(id) + '" title="' + say +
          '" aria-hidden="true"><span' + (fits.size ? ' style="font-size:' + fits.size + 'px"' : "") +
          ">" + pdgEscape(fits.says || title) + "</span></span></div>";
      }
      // The wide card's box grows by what the card adds, from where the box always starts.
      var boxStyle = extra ? ' style="width:' + ((M === PDG_COMPACT ? 21 : 24) + extra) + 'px"' : "";
      var boxTitle = extra ? '<span class="pdg__boxTitle" aria-hidden="true">' + titleHtml(n) + "</span>" : "";
      return '<div class="' + cls + '" data-pdg-node="' + pdgEscape(id) + '" style="left:' + x +
        "px;top:" + y + "px" + (extra ? ";width:" + (M.W + extra) + "px" : "") + '">' +
        '<button type="button" class="pdg__circle" data-pdg-circle="' + pdgEscape(id) +
        '" aria-label="' + pdgEscape(title + (n.sub ? ", " + n.sub : "")) + '">' +
        (n.glyph || "") +
        (n.badge != null && asText(n.badge) !== "" ? '<span class="pdg__badge" aria-hidden="true">' +
          pdgEscape(n.badge) + "</span>" : "") + "</button>" +
        (many
          ? '<button type="button" class="pdg__box' + (extra ? " pdg__box--wide" : "") +
            '" data-pdg-toggle="' + pdgEscape(id) +
            '" aria-expanded="' + (open ? "true" : "false") + '" aria-label="' +
            (open ? "Close " : "Open ") + pdgEscape(title) + '"' + boxStyle + ">" + boxTitle +
            (open ? PDG_ARROW.open : PDG_ARROW.closed) + "</button>"
          : '<span class="pdg__box pdg__box--leaf' + (extra ? " pdg__box--wide" : "") +
            '" aria-hidden="true"' + boxStyle + ">" + boxTitle + "<i></i></span>") +
        (spec.diamonds && many && !open
          ? '<svg class="pdg__diamond" viewBox="0 0 12 12" aria-hidden="true"><path d="M6 .9 11.1 6 6 11.1.9 6z"/></svg>'
          : "") +
        "</div>";
    }

    function barHtml() {
      if (discs) return headHtml();
      return '<div class="pdg__bar" data-pdg-bar' + (bar.id ? ' data-pdg-node="' + pdgEscape(bar.id) +
        '" tabindex="0"' : "") + ">" + (bar.glyph || "") + '<span class="pdg__barTitle">' +
        pdgEscape(bar.title) + "</span></div>";
    }

    // The discs' head: the way back, where the caller hands one, over the root's own disc.
    // The way back is a link where the caller gives an address, so it opens in a new tab as
    // any link does; a plain press is the caller's to carry (`back.run`).
    function headHtml() {
      var top = topNow();
      var html = "";
      if (back) {
        var tag = asText(back.href) ? "a" : "button";
        html += "<" + tag + (tag === "a" ? ' href="' + pdgEscape(back.href) + '"' : ' type="button"') +
          ' class="pdg__back" data-pdg-back style="top:' + top + 'px" aria-label="' +
          pdgEscape("Back to " + asText(back.title)) + '"><span class="pdg__backDisc" aria-hidden="true">' +
          (back.glyph || "") + '</span><span class="pdg__backName" aria-hidden="true">' +
          pdgEscape(back.title) + "</span></" + tag + ">";
        top += backTall();
      }
      return html + '<div class="pdg__bar" data-pdg-bar' + (bar.id ? ' data-pdg-node="' +
        pdgEscape(bar.id) + '" tabindex="0"' : "") + ' style="top:' + top + 'px">' +
        '<span class="pdg__hub" aria-hidden="true">' + (bar.glyph || "") + "</span>" +
        '<span class="pdg__barTitle">' + pdgEscape(bar.title) + "</span></div>";
    }

    // An arrow is drawn only where it hides something, so every arrow drawn turns its row.
    function pagerHtml(p) {
      var say = "Show " + p.hidden + " more to the " + p.side;
      if (labels) {
        return '<button type="button" class="pdg__page pdg__page--more pdg__page--' + p.side +
          '" data-pdg-page="' + p.depth + ":" + p.side + '" data-pdg-hidden="' + p.hidden +
          '" style="left:' + p.left + "px;top:" + p.top + "px;width:" + M.ARROW + "px;height:" +
          M.PAGE_H + 'px" aria-label="' + say + '" title="' + say + '">+' + p.hidden +
          " more</button>";
      }
      return '<button type="button" class="pdg__page pdg__page--' + p.side + '" data-pdg-page="' +
        p.depth + ":" + p.side + '" data-pdg-hidden="' + p.hidden + '" style="left:' + p.left +
        "px;top:" + p.top + 'px" aria-label="' + say + '" title="' + say + '">' +
        PDG_PAGE[p.side] + "</button>";
    }

    function draw() {
      var rows = rowsOf();
      // A frame not laid out yet (a pane not shown) is as wide as the widest row would be, so
      // nothing pages; the frame is measured again the first time it has a width.
      var fw = frame.clientWidth;
      drawnW = fw;
      if (fw && layoutK < 1) fw = Math.round(fw / layoutK);
      var compact = !!fw && fw < PDG_COMPACT_BELOW;
      var drawnIn = M;
      M = discs ? (compact ? PDG_DISC_COMPACT : PDG_DISC)
        : labels ? (compact ? PDG_LABEL_COMPACT : PDG_LABEL) : (compact ? PDG_COMPACT : PDG);
      if (M !== drawnIn) barAt = -1;
      root.classList.toggle("pdg--compact", compact);
      var barRoom = bar ? headTall() + M.ROW - tallNow() : 0;
      if (!fw) {
        fw = 2 * M.PAD + (bar ? Math.min(420, 70 + asText(bar.title).length * 9) : 0);
        rows.forEach(function (row) {
          fw = Math.max(fw, 2 * M.PAD + row.ids.length * (M.W + M.GAP) +
            (row.fams.length - 1) * M.GAP);
        });
      }
      canvas.style.width = fw + "px";
      if (bar && barAt !== fw) {
        canvas.innerHTML = barHtml();
        var drawnBar = canvas.querySelector(".pdg__bar");
        barW = drawnBar ? drawnBar.offsetWidth : 0;
        barAt = fw;
      }
      var keepIds = {};
      for (var up = keep; up && byId[up] && !keepIds[up]; up = asText(byId[up].parent)) keepIds[up] = true;
      // The picked node's card, as wide as its title and never wider than a paged row can show
      // beside its two arrows; the fit keeps it in view.
      wideNow = {};
      if (!labels && wideId && byId[wideId]) {
        var most = Math.max(M.W, fw - 2 * M.PAD - 2 * (M.ARROW + M.AGAP));
        var want = Math.min(titleWidth(byId[wideId], compact) + M.WIDE, most);
        if (want > M.W) wideNow[wideId] = Math.round(want - M.W);
        keepIds[wideId] = true;
      }
      lay = pdgFit(rows, {
        wide: wideNow,
        width: fw,
        top: topNow() + barRoom,
        // A labelled tree hangs from the middle of its frame; the graph, from its bar at the right.
        rootX: labels ? Math.round(fw / 2)
          : bar ? Math.round(fw - M.PAD - (barW || 70 + asText(bar.title).length * 9) / 2)
          : fw - M.PAD,
        rootY: bar ? topNow() + headTall() : null,
        metrics: M,
        windows: windows,
        keep: keepIds,
        focus: focus,
        marked: function (id) { return !!(byId[id] && byId[id].mark); },
        isOpen: isOpen,
        // A labelled node's line down starts under its name, two pixels clear of it.
        drop: labels ? function (id, w) {
          return M.D + M.NAME + nameFit(id, w).lines * M.LINE + 2;
        } : null,
      });
      at = lay.at;
      // (nodeHtml reads each node's width from `at`, so `at` is set before any node is drawn.)
      // The trail (spec.trail): every open node — the line down from the bar — and the row
      // drawn last, which is what the visitor is choosing among now.
      trail = {};
      if (spec.trail && rows.length) {
        rows.forEach(function (row) { row.ids.forEach(function (id) { if (isOpen(id)) trail[id] = true; }); });
        rows[rows.length - 1].ids.forEach(function (id) { trail[id] = true; });
      }
      var html = "";
      Object.keys(at).forEach(function (id) { html += nodeHtml(byId[id], at[id].left, at[id].top); });
      lay.pagers.forEach(function (p) { html += pagerHtml(p); });
      var empty = !rows.length;
      var height = empty ? topNow() + headTall()
        : topNow() + barRoom + (rows.length - 1) * M.ROW + tallNow() + M.PAD + (spec.diamonds ? 20 : 0);
      // The way back stands over the root, a short line between the two.
      var stem = "";
      if (back) {
        var stemY = topNow() + M.BACK + M.NAME + M.LINE + 2;
        stem = "M" + Math.round(fw / 2) + "," + stemY + "V" + (stemY + M.STEM);
      }
      note.hidden = !(empty && asText(spec.empty));
      canvas.style.height = height + "px";
      canvas.innerHTML =
        '<svg class="pdg__links" width="' + fw + '" height="' + height + '" aria-hidden="true">' +
        '<path d="' + lay.links + stem + '"/></svg>' + (bar ? barHtml() : "") + html;
      elById = {};
      var drawn = canvas.querySelectorAll("[data-pdg-node]");
      for (var i = 0; i < drawn.length; i += 1) {
        var key = drawn[i].getAttribute("data-pdg-node");
        if (!Object.prototype.hasOwnProperty.call(elById, key)) elById[key] = drawn[i];
      }
      applyDim();
    }

    // A paged row, turned by its arrow or a swipe: a window's worth less one, so the node at
    // the edge stays as the landmark. Turning by hand releases what `reveal` was keeping.
    function turn(depth, dir, refocus) {
      var w = windows[depth];
      if (!w || !lay || !lay.paged[depth]) return;
      var n = w.key.split("\u0001").length;
      var s = pdgSpan(n, w.s + dir * Math.max(1, w.k - 1), w.k1, w.k2).s;
      if (s === w.s) return;
      w.s = s;
      keep = "";
      if (wideId && at[wideId] && at[wideId].depth === depth) wideId = "";
      hideTip(true);
      closeMenu(false);
      draw();
      Object.keys(at).forEach(function (id) {
        var el = at[id].depth === depth ? nodeEl(id) : null;
        if (el) el.classList.add(dir < 0 ? "pdg--fromLeft" : "pdg--fromRight");
      });
      if (!refocus) return;
      var side = dir < 0 ? "left" : "right";
      var again = canvas.querySelector('[data-pdg-page="' + depth + ":" + side + '"]');
      if (again) { again.focus(); return; }
      var shown = Object.keys(at).filter(function (id) { return at[id].depth === depth; })
        .sort(function (a, b) { return at[a].left - at[b].left; });
      var edge = nodeEl(dir < 0 ? shown[0] : shown[shown.length - 1]);
      var circle = edge && edge.querySelector(".pdg__circle");
      if (circle) circle.focus();
    }

    function applyDim() {
      var els = canvas.querySelectorAll(".pdg__node");
      for (var i = 0; i < els.length; i += 1) {
        var n = byId[els[i].getAttribute("data-pdg-node")];
        els[i].classList.toggle("is-dim", !!(dimRule && n && !dimRule(n)));
        els[i].classList.toggle("is-picked", !!pickedId && els[i].getAttribute("data-pdg-node") === pickedId);
      }
    }

    function nodeEl(id) {
      return Object.prototype.hasOwnProperty.call(elById, id) ? elById[id] : null;
    }

    // Widen a node's card to its title, or narrow the one widened (""). The circle that was
    // pressed keeps the focus the redraw would take from it.
    function setWide(id, refocus) {
      id = byId[asText(id)] ? asText(id) : "";
      if (id === wideId) return;
      var was = wideId;
      wideId = id;
      hideTip(true);
      draw();
      var at = refocus ? nodeEl(id || was) : null;
      var circle = at && at.querySelector(".pdg__circle");
      if (circle) circle.focus();
      if (typeof spec.onWide === "function") spec.onWide(wideId);
    }

    // Bring a node, and the row it just opened, into the frame: its rows page to it, and keep
    // it in view until one is paged by hand; the frame scrolls down to it, and the page does
    // not, except downward when the frame is as tall as its picture.
    function reveal(id) {
      if (!byId[id]) return;
      keep = id;
      draw();
      var p = at[id];
      if (!p) return;
      var right = (p.left + (p.w || M.W) + M.PAD) * zoomK;
      var leftEdge = (p.left - M.PAD) * zoomK;
      if (right > frame.scrollLeft + frame.clientWidth) frame.scrollLeft = right - frame.clientWidth;
      if (leftEdge < frame.scrollLeft) frame.scrollLeft = Math.max(0, leftEdge);
      var first = isOpen(id) ? kids[id][0] : id;
      var target = nodeEl(first) || nodeEl(id);
      if (!target) return;
      var bottom = ((at[first] || p).top + tallNow() + M.PAD) * zoomK;
      if (frame.scrollHeight > frame.clientHeight + 1) {
        if (bottom > frame.scrollTop + frame.clientHeight) frame.scrollTop = bottom - frame.clientHeight;
      } else if (typeof target.scrollIntoView === "function") {
        var box = target.getBoundingClientRect();
        if (box.bottom > (window.innerHeight || 0)) target.scrollIntoView({ block: "nearest" });
      }
    }

    // ---- the title tip ----
    var pinned = "";
    function showTip(id, pin) {
      // A labelled tree prints every name and shows no tip. The discs print the name too,
      // and keep the tip for what a node says besides its name (its address, what it holds,
      // that an update waits): a node that says nothing more shows none.
      if (labels && !discs) return;
      if (id && id === wideId) return;
      var n = byId[id] || (bar && bar.id === id ? { title: bar.title, sub: bar.sub } : null);
      var target = nodeEl(id);
      if (!n || !target) return;
      if (discs && !asText(n.sub)) return;
      tip.innerHTML = "<b>" + pdgEscape(n.title || id) + "</b>" +
        (n.sub ? "<small>" + pdgEscape(n.sub) + "</small>" : "");
      tip.hidden = false;
      var box = target.getBoundingClientRect();
      var base = root.getBoundingClientRect();
      var left = box.left - base.left;
      var top = box.bottom - base.top + 6;
      tip.style.left = "0px";
      tip.style.top = "0px";
      var w = tip.offsetWidth;
      left = Math.max(4, Math.min(left, root.clientWidth - w - 4));
      // Under a disc that is open stands the row it opened: there the tip goes over the disc.
      if (discs && isOpen(id)) top = Math.max(2, box.top - base.top - tip.offsetHeight - 6);
      tip.style.left = left + "px";
      tip.style.top = top + "px";
      pinned = pin ? id : "";
      if (pinned) listen(true);
    }
    function hideTip(force) {
      if (pinned && !force) return;
      pinned = "";
      tip.hidden = true;
      if (!menuEl) listen(false);
    }

    // ---- the menu ----
    var menuEl = null;
    var menuFor = "";
    var menuAt = 0;
    function closeMenu(refocus) {
      if (!menuEl) return;
      if (menuEl.parentNode) menuEl.parentNode.removeChild(menuEl);
      menuEl = null;
      if (!pinned) listen(false);
      var back = menuFor;
      menuFor = "";
      if (refocus) {
        var t = nodeEl(back);
        var f = t && (t.querySelector(".pdg__circle") || t);
        if (f && typeof f.focus === "function") f.focus();
      }
    }
    function openMenu(id, x, y) {
      var n = byId[id] || (bar && bar.id === id ? bar : null);
      if (!n || typeof spec.menu !== "function") return false;
      var items = (spec.menu(n) || []).filter(Boolean);
      if (!items.length) return false;
      if (menuEl && menuFor === id && Date.now() - menuAt < 700) return true;
      closeMenu(false);
      hideTip(true);
      menuFor = id;
      menuAt = Date.now();
      menuEl = el("div", "pdg__menu");
      menuEl.setAttribute("role", "menu");
      menuEl.setAttribute("data-pdg-menu", "");
      menuEl.setAttribute("aria-label", asText(n.title) || id);
      var head = el("div", "pdg__menuHead", asText(n.title) || id);
      // A labelled tree shows no tip, so what the tip said under the title is said here.
      if (labels && asText(n.sub)) head.appendChild(el("small", "pdg__menuSub", asText(n.sub)));
      menuEl.appendChild(head);
      items.forEach(function (item, i) {
        var b = el("button", "pdg__menuItem", asText(item.label));
        b.type = "button";
        b.setAttribute("role", "menuitem");
        b.setAttribute("data-pdg-item", String(i));
        if (item.disabled) {
          b.disabled = true;
          b.setAttribute("aria-disabled", "true");
          if (item.why) b.appendChild(el("span", "pdg__menuWhy", asText(item.why)));
        }
        b.addEventListener("click", function (e) {
          e.preventDefault();
          if (item.disabled) return;
          closeMenu(false);
          if (typeof item.run === "function") item.run(n);
        });
        menuEl.appendChild(b);
      });
      document.body.appendChild(menuEl);
      listen(true);
      var vw = window.innerWidth || document.documentElement.clientWidth;
      var vh = window.innerHeight || document.documentElement.clientHeight;
      var mw = menuEl.offsetWidth;
      var mh = menuEl.offsetHeight;
      menuEl.style.left = Math.max(8, Math.min(x, vw - mw - 8)) + "px";
      menuEl.style.top = Math.max(8, Math.min(y, vh - mh - 8)) + "px";
      var first = menuEl.querySelector(".pdg__menuItem:not([disabled])") || menuEl.querySelector(".pdg__menuItem");
      if (first) first.focus();
      menuEl.addEventListener("keydown", function (e) {
        var all = Array.prototype.slice.call(menuEl.querySelectorAll(".pdg__menuItem:not([disabled])"));
        var i = all.indexOf(document.activeElement);
        if (e.key === "Escape") { e.preventDefault(); closeMenu(true); }
        else if (e.key === "ArrowDown" && all.length) { e.preventDefault(); all[(i + 1) % all.length].focus(); }
        else if (e.key === "ArrowUp" && all.length) { e.preventDefault(); all[(i - 1 + all.length) % all.length].focus(); }
        else if (e.key === "Tab") closeMenu(false);
      });
      return true;
    }
    function nodeOf(target) {
      var hit = target && target.closest ? target.closest("[data-pdg-node]") : null;
      return hit && canvas.contains(hit) ? hit.getAttribute("data-pdg-node") : "";
    }
    function menuAtNode(id) {
      var t = nodeEl(id);
      if (!t) return false;
      var box = t.getBoundingClientRect();
      return openMenu(id, box.left, box.bottom + 4);
    }
    // The press outside that dismisses a menu or a pinned tip is listened for ONLY while
    // there is one: nothing calls destroy(), every redraw draws a new graph, and a listener
    // held for the graph's life kept each detached canvas (and its thousands of nodes) alive.
    var listening = false;
    function listen(on) {
      if (on === listening) return;
      listening = on;
      document[on ? "addEventListener" : "removeEventListener"]("pointerdown", outside, true);
    }
    function outside(e) {
      if (!root.isConnected) { closeMenu(false); hideTip(true); return; }
      if (menuEl && !menuEl.contains(e.target)) closeMenu(false);
      if (pinned && !(e.target.closest && e.target.closest("[data-pdg-circle]"))) hideTip(true);
    }

    // ---- pointer, touch and keys ----
    var press = null;
    var swallow = false;
    canvas.addEventListener("pointerdown", function (e) {
      // A long press that opened the menu swallows its own click; a browser that never sends
      // that click must not let the flag eat the next tap.
      swallow = false;
      var id = nodeOf(e.target);
      if (!id || e.pointerType === "mouse") return;
      press = { id: id, x: e.clientX, y: e.clientY, timer: setTimeout(function () {
        if (!press) return;
        if (openMenu(press.id, press.x, press.y + 12)) swallow = true;
        press = null;
      }, PDG.PRESS) };
    });
    function unpress(e) {
      if (!press) return;
      if (e && e.type === "pointermove" &&
          Math.abs(e.clientX - press.x) < PDG.SLOP && Math.abs(e.clientY - press.y) < PDG.SLOP) return;
      clearTimeout(press.timer);
      press = null;
    }
    canvas.addEventListener("pointermove", unpress);
    canvas.addEventListener("pointerup", unpress);
    canvas.addEventListener("pointercancel", unpress);
    // A thumb drawn across a paged row turns it the way the thumb went. The canvas keeps the
    // sideways gesture for itself (`touch-action: pan-y`), so nothing scrolls under it.
    var swipe = null;
    canvas.addEventListener("pointerdown", function (e) {
      if (e.pointerType === "mouse" || !lay || zoomK > 1) { swipe = null; return; }
      var y = (e.clientY - canvas.getBoundingClientRect().top) / zoomK;
      var depth = Math.round((y - topNow() - (bar ? headTall() + M.ROW - tallNow() : 0) - tallNow() / 2) / M.ROW);
      swipe = lay.paged[depth] ? { x: e.clientX, y: e.clientY, depth: depth } : null;
    });
    canvas.addEventListener("pointercancel", function () { swipe = null; });
    canvas.addEventListener("pointerup", function (e) {
      var was = swipe;
      swipe = null;
      if (!was) return;
      var dx = e.clientX - was.x;
      if (Math.abs(dx) < PDG.SWIPE || Math.abs(dx) < 1.5 * Math.abs(e.clientY - was.y)) return;
      swallow = true;
      turn(was.depth, dx < 0 ? 1 : -1, false);
    });
    frame.addEventListener("scroll", function () { unpress(); hideTip(true); closeMenu(false); });
    canvas.addEventListener("contextmenu", function (e) {
      var id = nodeOf(e.target);
      if (!id) return;
      if (openMenu(id, e.clientX, e.clientY)) e.preventDefault();
      else if (swallow) e.preventDefault();
    });
    canvas.addEventListener("click", function (e) {
      if (swallow) { swallow = false; e.preventDefault(); e.stopPropagation(); return; }
      var wayBack = e.target.closest && e.target.closest("[data-pdg-back]");
      if (wayBack && canvas.contains(wayBack)) {
        // A plain press is the caller's to carry; one with a key held is the browser's, as
        // on any link.
        if (back && typeof back.run === "function" &&
            !(e.metaKey || e.ctrlKey || e.shiftKey || e.altKey)) {
          e.preventDefault();
          back.run();
        }
        return;
      }
      var pager = e.target.closest && e.target.closest("[data-pdg-page]");
      if (pager && canvas.contains(pager)) {
        e.preventDefault();
        var page = pager.getAttribute("data-pdg-page").split(":");
        turn(Number(page[0]), page[1] === "left" ? -1 : 1, true);
        return;
      }
      // A labelled node's printed name is its circle, for a finger or a mouse.
      var name = e.target.closest && e.target.closest("[data-pdg-name]");
      if (name && canvas.contains(name)) {
        e.preventDefault();
        var owner = name.parentNode && name.parentNode.querySelector(".pdg__circle");
        if (owner) owner.click();
        return;
      }
      var toggle = e.target.closest && e.target.closest("[data-pdg-toggle]");
      if (toggle && canvas.contains(toggle)) {
        e.preventDefault();
        var id = toggle.getAttribute("data-pdg-toggle");
        var want = !isOpen(id);
        setOpen(id, want);
        hideTip(true);
        turned = { id: id, at: Date.now() };
        focus = want ? id : "";
        reveal(id);
        var again = nodeEl(id);
        var box = again && again.querySelector("[data-pdg-toggle]");
        if (box) box.focus();
        if (typeof spec.onToggle === "function") spec.onToggle(id, want);
        return;
      }
      var circle = e.target.closest && e.target.closest("[data-pdg-circle]");
      if (circle && canvas.contains(circle)) {
        e.preventDefault();
        var cid = circle.getAttribute("data-pdg-circle");
        if (!labels) setWide(wideId === cid ? "" : cid, true);
        // A hollow disc opens nothing, so a press on it offers what can be done with it:
        // its menu, where the caller gives it one.
        if (discs && byId[cid] && byId[cid].still) { menuAtNode(cid); return; }
        if (typeof spec.onPick === "function") spec.onPick(byId[cid]);
      }
    }, true);
    // A disc just pressed is drawn again under a mouse that has not moved, and the browser
    // then says the mouse came over it. That is not a reader pausing on it: no tip.
    var turned = { id: "", at: 0 };
    canvas.addEventListener("pointerover", function (e) {
      if (e.pointerType && e.pointerType !== "mouse" && e.pointerType !== "pen") return;
      var id = nodeOf(e.target);
      if (discs && id === turned.id && Date.now() - turned.at < 600) return;
      if (id && id !== pinned) showTip(id, false);
    });
    canvas.addEventListener("pointerout", function (e) {
      var id = nodeOf(e.target);
      if (!id || id === pinned) return;
      if (e.relatedTarget && e.relatedTarget.closest &&
          e.relatedTarget.closest("[data-pdg-node]") === e.target.closest("[data-pdg-node]")) return;
      hideTip(false);
    });
    canvas.addEventListener("pointerdown", function (e) {
      pressing = { id: nodeOf(e.target) || "", at: Date.now() };
    }, true);
    // Released after the click the release makes, which runs in the same task.
    function released() { setTimeout(function () { pressing = { id: "", at: 0 }; }, 0); }
    canvas.addEventListener("pointerup", released, true);
    canvas.addEventListener("pointercancel", released, true);
    canvas.addEventListener("focusin", function (e) {
      var id = nodeOf(e.target);
      if (id && !(id === pressing.id && Date.now() - pressing.at < 1500)) showTip(id, false);
    });
    canvas.addEventListener("focusout", function () { hideTip(false); });
    // ---- zoom ----
    // What scrolls the graph up and down: the frame where it has a height of its own (the
    // workbench's domain world, taller than the graph it holds), else the nearest box the
    // graph stands in that scrolls, else the page.
    function scrollerY(drawnH) {
      if (frame.scrollHeight > frame.clientHeight + 1 || frame.clientHeight > drawnH + 2) return frame;
      for (var n = frame.parentElement; n && n !== document.body; n = n.parentElement) {
        var oy = window.getComputedStyle(n).overflowY;
        if (oy === "auto" || oy === "scroll") return n;
      }
      return document.scrollingElement || document.documentElement;
    }
    // Room below a zoomed graph, in canvas pixels, so the point under the fingers can be
    // scrolled back under them even where the graph is shorter than its frame.
    var below = 0;
    function zoomTo(k, cx, cy) {
      k = Math.max(PDG_ZOOM.MIN, Math.min(PDG_ZOOM.MAX, k));
      if (!isFinite(k) || Math.abs(k - zoomK) < 0.001) return;
      var before = canvas.getBoundingClientRect();
      var ux = (cx - before.left) / zoomK;
      var uy = (cy - before.top) / zoomK;
      zoomK = k;
      canvas.style.zoom = k === 1 ? "" : String(k);
      if (k === 1) below = 0;
      canvas.style.marginBottom = below ? below + "px" : "";
      root.classList.toggle("is-zoomed", k > 1);
      var pct = Math.round(k * 100);
      zoomBtn.hidden = k === 1;
      zoomBtn.textContent = pct + "%";
      zoomBtn.setAttribute("aria-label", "Zoomed to " + pct + "%. Back to 100%");
      hideTip(true);
      closeMenu(false);
      // The point that was under the fingers is put back under them.
      var after = canvas.getBoundingClientRect();
      frame.scrollLeft += after.left + ux * k - cx;
      var dy = after.top + uy * k - cy;
      var sy = scrollerY(before.height);
      var page = sy === document.scrollingElement || sy === document.documentElement;
      // Where the graph's content ends inside what scrolls it, and how far down that has to
      // reach for the scroll to land. A scroller taller than its content reports its own
      // height as the content's, so the graph's own bottom is measured, never assumed.
      var ends = after.bottom + below * k - (page ? 0 : sy.getBoundingClientRect().top) + sy.scrollTop;
      var content = Math.max(sy.scrollHeight > sy.clientHeight + 1 ? sy.scrollHeight : 0, ends);
      var reach = sy.scrollTop + dy + sy.clientHeight;
      if (k > 1 && reach > content + 1) {
        below += (reach - content) / k;
        canvas.style.marginBottom = below + "px";
      }
      sy.scrollTop += dy;
    }
    function frameMiddle() {
      var r = frame.getBoundingClientRect();
      return [r.left + r.width / 2, r.top + Math.min(r.height, window.innerHeight || r.height) / 2];
    }
    // A gesture that ends near 100% ends AT it, and a zoom out is laid out again for its width
    // once it settles, never on every step of a pinch.
    function settle() {
      if (zoomK !== 1 && Math.abs(zoomK - 1) < 0.06) {
        var m = frameMiddle();
        zoomTo(1, m[0], m[1]);
      }
      var want = Math.min(zoomK, 1);
      if (Math.abs(want - layoutK) < 0.01) return;
      // Laid out again, the nodes are drawn anew: the one a keyboard was on keeps the focus.
      var had = canvas.contains(document.activeElement) ? nodeOf(document.activeElement) : "";
      layoutK = want;
      draw();
      var again = had ? nodeEl(had) : null;
      var circle = again && again.querySelector(".pdg__circle");
      if (circle) circle.focus();
    }
    var settleTimer = 0;
    function settleSoon() {
      clearTimeout(settleTimer);
      settleTimer = setTimeout(settle, 180);
    }
    zoomBtn.addEventListener("click", function () {
      var m = frameMiddle();
      zoomTo(1, m[0], m[1]);
      settle();
    });
    var pinch = null;
    function spread(t) {
      return Math.hypot(t[0].clientX - t[1].clientX, t[0].clientY - t[1].clientY) || 1;
    }
    frame.addEventListener("touchstart", function (e) {
      if (e.touches.length !== 2) return;
      pinch = { d: spread(e.touches), k: zoomK };
      swipe = null;
      unpress();
    }, { passive: true });
    frame.addEventListener("touchmove", function (e) {
      if (!pinch || e.touches.length !== 2) return;
      e.preventDefault();
      var t = e.touches;
      zoomTo(pinch.k * spread(t) / pinch.d, (t[0].clientX + t[1].clientX) / 2,
        (t[0].clientY + t[1].clientY) / 2);
    }, { passive: false });
    function unpinch(e) {
      if (!pinch || (e.touches && e.touches.length >= 2)) return;
      pinch = null;
      // Fingers lifted from a pinch are not a tap on the node under them; the next press
      // clears this, so a browser that sends no click loses nothing.
      swallow = true;
      settle();
    }
    frame.addEventListener("touchend", unpinch);
    frame.addEventListener("touchcancel", unpinch);
    // Safari raises its own gesture events for a pinch: a trackpad's on a Mac, where no touch
    // arrives, and a phone's beside the touches, where the touches above already zoom.
    // Unrefused, either scales the page as well.
    var gesture = null;
    ["gesturestart", "gesturechange", "gestureend"].forEach(function (name) {
      root.addEventListener(name, function (e) {
        e.preventDefault();
        if (name === "gesturestart") { gesture = pinch ? null : { k: zoomK }; return; }
        if (!gesture) return;
        if (name === "gesturechange") zoomTo(gesture.k * e.scale, e.clientX, e.clientY);
        else { gesture = null; settle(); }
      }, { passive: false });
    });
    // A trackpad pinch arrives as Ctrl+wheel. A plain wheel still scrolls.
    frame.addEventListener("wheel", function (e) {
      if (!e.ctrlKey && !e.metaKey) return;
      e.preventDefault();
      var f = Math.exp(-e.deltaY * (e.deltaMode ? 0.05 : 0.01));
      zoomTo(zoomK * Math.max(0.8, Math.min(1.25, f)), e.clientX, e.clientY);
      settleSoon();
    }, { passive: false });

    root.addEventListener("keydown", function (e) {
      if (!e.ctrlKey && !e.metaKey && !e.altKey &&
          (e.key === "+" || e.key === "=" || e.key === "-" || e.key === "0")) {
        e.preventDefault();
        var m = frameMiddle();
        zoomTo(e.key === "0" ? 1 : zoomK * (e.key === "-" ? 1 / 1.25 : 1.25), m[0], m[1]);
        settle();
        return;
      }
      if (e.key === "Escape") {
        if (menuEl) { e.preventDefault(); closeMenu(true); return; }
        if (!tip.hidden) { hideTip(true); return; }
        if (wideId) { setWide("", true); return; }
      }
      if (e.key === "ContextMenu" || (e.shiftKey && e.key === "F10")) {
        var id = nodeOf(document.activeElement);
        if (id && menuAtNode(id)) e.preventDefault();
      }
    });

    draw();
    // The fit is a function of the frame's width, so every width the frame takes is drawn
    // again: a turned phone, a sheet opening beside the graph, a pane shown for the first time
    // (a channel's second tab). The watch ends when the graph leaves the page, as everything
    // else here does.
    if (typeof ResizeObserver === "function") {
      var sizer = new ResizeObserver(function () {
        if (!root.isConnected) { sizer.disconnect(); return; }
        if (frame.clientWidth && frame.clientWidth !== drawnW) draw();
      });
      sizer.observe(frame);
    }

    return {
      root: root,
      redraw: function () { draw(); },
      reveal: reveal,
      isOpen: isOpen,
      open: function (id, want) { setOpen(asText(id), want !== false); draw(); },
      openOnly: function (ids) {
        opened = {};
        (ids || []).forEach(function (id) { if (byId[asText(id)]) opened[asText(id)] = true; });
        draw();
      },
      openIds: function () { return Object.keys(opened).filter(isOpen); },
      setDim: function (rule) { dimRule = typeof rule === "function" ? rule : null; applyDim(); },
      // The one node a filter names, ringed in ink wherever it is drawn.
      setPicked: function (id) { pickedId = asText(id); applyDim(); },
      // The node whose card is widened to its title ("" for none), as a tap on its circle does.
      widen: function (id) { if (!labels) setWide(asText(id), false); },
      wideId: function () { return wideId; },
      menu: function (id) { return menuAtNode(asText(id)); },
      // The graph's zoom, 1 at 100%; `zoom(k)` sets it about the frame's middle.
      zoomLevel: function () { return zoomK; },
      zoom: function (k) {
        var m = frameMiddle();
        zoomTo(Number(k) || 1, m[0], m[1]);
        settle();
      },
      destroy: function () {
        clearTimeout(settleTimer);
        closeMenu(false);
        hideTip(true);
      },
    };
  }

  // `metrics` is the discs' own two tables, so the property test lays out with the numbers
  // the drawing uses and not with a copy of them.
  window.PortalDomainGraph = { draw: drawDomainGraph, link: pdgLink, fit: pdgFit,
                               metrics: { discs: PDG_DISC, discsCompact: PDG_DISC_COMPACT } };

  window.__MYCITE_V2_CONTAINER_RENDERERS = window.__MYCITE_V2_CONTAINER_RENDERERS || {};
  window.__MYCITE_V2_CONTAINER_RENDERERS["channel_session"] = renderChannelSession;

  window.PortalChannelRenderers = {
    render: renderChannelSession,
    // The projection reader, reachable without a DOM. This is what makes the
    // javascript half of the demand view checkable: the parity harness runs THESE
    // functions over the live artifact and diffs their output against the python
    // that built it. A twin nothing can compare is a fork with a nicer name.
    projection: {
      decode: _decodeEnvelope,
      check: _checkProjection,
      index: indexProjection,
      demand: demandFrom,
      fingerprint: _fingerprint,
    },
    // What a search finds and how a member's services read, without a DOM (the test of the
    // endings and the words, 2026-12-01).
    services: { words: chdWords, finds: chdFinds, kindFinds: chdKindFinds, endings: chdEndings,
                kindName: chdKindName, lines: chdServices },
  };

  if (typeof window.__MYCITE_V2_REGISTER_SHELL_MODULE === "function") {
    window.__MYCITE_V2_REGISTER_SHELL_MODULE("channel_renderers");
  }
})();
