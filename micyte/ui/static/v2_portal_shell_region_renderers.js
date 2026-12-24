/**
 * Activity-bar renderers for the one-shell portal: the rail's page cells, the Profile
 * slot pinned to its foot, and the open page's own switch. The control-panel region was
 * retired 2026-08-16; the per-tool / per-channel launcher items and their dividers left
 * for the Gadgets gallery and the profile page's channel cards on 2026-08-21 — a rail
 * item is a PAGE now, never a launcher.
 *
 * PAGES since 2026-11-17 (Network, Instance, Profile then; Network, Gadgets, Home,
 * Profile since 2026-12-10). The server says which roots
 * sit behind each (`shell_registry.PRIMARY_PAGES`); this file draws the cells it is sent
 * and, for a page with more than one root, the switch between them (`renderPageSwitch`),
 * and the side bar the band's first button opens on every page (`renderPageMenu`; a
 * page's own menu from 2026-11-18, the shell's since 2026-12-10), and for a page that
 * declares views, its own head (`renderPageViews`, 2026-11-18).
 * No id is spelled here or in the stylesheet: a fourth page is a declaration, not an edit.
 *
 * Since 2026-10-26 a rail item is a page OR A PIN: a `nav_kind: "tool"` cell is there
 * because somebody pinned that gadget on the Gadgets gallery, and right-clicking it
 * unpins. The SET is the server's (`rail_pin_runtime`); this file draws the cells it is
 * sent and owns one verb, the unpin.
 */
(function () {
  var api = window.PortalShellRegionRenderers || (window.PortalShellRegionRenderers = {});

  // The rail's glyphs come from ONE sprite in the shared leaflet pool, referenced by
  // external <use>. Adding one needs no JavaScript: the server sends an icon_id, and the
  // sprite either has that symbol or the generic one is used.
  //
  // THE COLOUR CONTRACT: an external <use> renders behind a shadow boundary this stylesheet
  // cannot cross. `fill` and `stroke` rules do NOTHING here and fail silently. The glyph is
  // themed by `color` on .ide-activityicon, and by nothing else. Verified over HTTP against
  // the real sprite, not assumed.
  function activityIconMarkup(iconId, sprite, monogram) {
    // A LETTER MARK where the sprite has no glyph. Measured 2026-09-01: 8 of 19 live
    // tools carry their own symbol and 11 fall back to the generic one, so a rail of
    // tool icons would draw eleven identical squares — worse than the gallery it
    // replaces. The SERVER decides, because it knows what the sprite holds; this draws
    // whatever mark it was given. The day a glyph is drawn, no monogram is sent and this
    // branch stops firing on its own.
    if (monogram) {
      return (
        '<span class="ide-activityicon ide-activityicon--mono" aria-hidden="true">' +
        String(monogram).replace(/[^A-Za-z0-9]/g, "").slice(0, 2) +
        "</span>"
      );
    }
    // The glyph itself is the display kit's (loaded first): one reduction of the id, and the
    // sprite URL escaped, which this copy did not do.
    return (
      '<span class="ide-activityicon" aria-hidden="true">' +
      window.MyCiteDisplay.spriteIcon(sprite, iconId, { viewBox: true }) +
      "</span>"
    );
  }

  function bindSurfaceNavigation(node, entry, ctx) {
    if (!node || !entry) return;
    node.addEventListener("click", function (event) {
      if (entry.shell_request) {
        event.preventDefault();
        ctx.loadShell(entry.shell_request);
      }
    });
  }

  // RIGHT-CLICK UNPIN (operator, 2026-10-26): "unpinning them with a right click option
  // provided when right clicked in the activity bar."
  //
  // Only on a PINNED GADGET cell. The page cells and the Profile foot are pages, not pins —
  // offering Unpin on one would name an act nothing can perform.
  //
  // The menu primitive is `window.showContextMenu`, the one the Compendium's document shelf
  // right-clicks through; it lives in another IIFE (v2_portal_workbench_renderers.js), so it
  // is read at EVENT time, never at load, and the branch below falls back to a plain
  // confirm when it is absent. A right-click that silently does nothing because a module
  // loaded in a different order would be the one failure nobody ever reports.
  function bindUnpin(node, item, region, ctx) {
    if (!node || !item) return;
    if ((item.nav_kind || "surface") !== "tool") return;
    if (!region.can_pin || !region.pin_route) return;
    var gadget = item.item_id || "";
    if (!gadget) return;
    var label = item.label || gadget;

    function unpin() {
      if (typeof ctx.postJson !== "function") return;
      ctx.postJson(region.pin_route, {
        msn_id: region.pin_msn || "",
        gadget_id: gadget,
        pinned: false,
      }).then(function (result) {
        var body = (result && result.json) || {};
        if (!result || !result.ok || body.ok !== true) {
          // The server's own words, in the one place a rail can say anything.
          node.setAttribute(
            "title",
            label + " — not unpinned: " + (body.error || "the portal gave no reason")
          );
          return;
        }
        // THE RAIL IS SERVER-BUILT. Splicing the cell out here would leave a correct
        // config and a column that disagrees with it on the next render, so the shell is
        // re-requested instead — the same consequence an install draws on the marketplace
        // card, and for the same reason.
        if (typeof ctx.loadShell === "function") {
          var again = (typeof ctx.getLastShellRequest === "function" && ctx.getLastShellRequest())
            || { schema: "mycite.v2.portal.shell.request.v1" };
          ctx.loadShell(again);
        }
      }).catch(function () {
        node.setAttribute("title", label + " — not unpinned: the portal could not be reached.");
      });
    }

    node.addEventListener("contextmenu", function (event) {
      event.preventDefault();
      if (typeof window.showContextMenu === "function") {
        window.showContextMenu(event.clientX, event.clientY, [
          { label: "Unpin " + label, onClick: unpin },
        ]);
        return;
      }
      if (window.confirm("Unpin " + label + " from the activity bar?")) unpin();
    });
  }

  // One rail cell — shared by the nav list and the footer's Profile slot so the foot
  // page cannot drift from the others in markup or behaviour.
  function surfaceItemNode(item, sprite, ctx, region) {
    region = region || {};
    var node = document.createElement("a");
    node.className = "ide-activitylink" + (item.active ? " is-active" : "");
    node.href = item.href || "#";
    // The item id rides the DOM for whoever needs to find a cell (a test, the unpin).
    // Nothing ORDERS by it any more: the phone bar's cells are the declared pages in the
    // declared order, which is the DOM's own.
    node.setAttribute("data-item-id", item.item_id || item.surface_id || "");
    // A PAGE cell says which page it is, and whether that page is the open one. The two
    // differ from `is-active` in one case: a pinned gadget is open and holds the
    // highlight, and the page it sits on is still the page you are on. A phone draws no
    // gadget tiles, so there `data-on-page` is what lights the bar.
    if (item.page_id) node.setAttribute("data-page-id", String(item.page_id));
    if (item.on_page) node.setAttribute("data-on-page", "yes");
    // The KIND rides the DOM so CSS can drop the tool items on a phone, where the rail
    // is a horizontal bottom bar and twenty more cells would be unusable. The desk rail
    // scrolls instead. One payload, two breakpoints — as with data-item-id above.
    node.setAttribute("data-nav-kind", item.nav_kind || "surface");
    // The GROUP rides the DOM too (app / instrument — the gallery's two bands, 2026-10-07),
    // so the desk rail draws its hairlines between groups in CSS with no divider ITEM in
    // the payload — a divider item is the regression test_activity_rail still catches.
    if (item.nav_group) node.setAttribute("data-nav-group", String(item.nav_group));
    node.setAttribute("aria-label", item.label || "");
    node.setAttribute("title", item.label || "");
    // `on_page` without `active` is the pinned-gadget case above. A phone hides the tile that
    // holds aria-current="page", so the lit page cell has to say it is current too, or a
    // screen reader finds a bar with nothing current in it.
    if (item.active) node.setAttribute("aria-current", "page");
    else if (item.on_page) node.setAttribute("aria-current", "true");
    // THE LABEL IS ALWAYS EMITTED, and CSS decides whether it is drawn — the desk rail is
    // icon-only, the phone bar draws the name under the glyph (four cells have the room
    // five did not). aria-hidden: `aria-label` above already names the control; without
    // it a screen reader announces "Network Network".
    node.innerHTML =
      activityIconMarkup(item.icon_id, sprite, item.monogram) +
      '<span class="ide-activitylabel" aria-hidden="true">' +
      ctx.escapeHtml(item.label || "") +
      "</span>";
    // A pinned gadget says so in the DOM as well as in the payload: the e2e presses the
    // right-click and the CSS has no need of it, but a cell whose only mark of being a
    // pin is a closure is a cell nothing can assert about.
    if ((item.nav_kind || "surface") === "tool") node.setAttribute("data-pinned", "yes");
    bindSurfaceNavigation(node, item, ctx);
    bindUnpin(node, item, region, ctx);
    return node;
  }

  api.renderActivityBar = function (ctx) {
    var region = ctx.region || {};
    var nav = ctx.target || document.getElementById("v2-activity-nav");
    var items = region.items || [];
    if (!nav) return;
    if (!items.length) {
      nav.innerHTML = '<p class="ide-sessionLine ide-sessionLine--dim" style="padding:8px;text-align:center;font-size:10px">No surfaces.</p>';
      return;
    }
    nav.innerHTML = "";
    items.forEach(function (item) {
      nav.appendChild(surfaceItemNode(item, region.icon_sprite, ctx, region));
    });
    // HOW MANY PAGE CELLS THE LIST HOLDS, for the phone bar: the list and the foot share
    // one row there, and each page gets an equal share of it. The stylesheet reads the
    // count from here instead of knowing it, so a Lite rail, a rail with the network off
    // and a rail with a fourth page all come out in equal cells with no rule of their own.
    var rail = nav.closest ? nav.closest(".ide-activitybar") : null;
    if (rail) {
      var pages = items.filter(function (item) {
        return (item.nav_kind || "surface") !== "tool";
      }).length;
      rail.style.setProperty("--rail-nav-cells", String(pages || 1));
    }
  };

  // THE OPEN PAGE'S OWN SWITCH (2026-11-17). A page may hold more than one root, and the
  // bar has one cell for the page, so this is how a reader moves between them, in the
  // menubar: Graph and Docs on Home (2026-12-10; Docs and Gadgets on the Instance page
  // before it). No word of it is written here: the server sends the segments.
  // It sends them only when the open page has more than one root; a page with one
  // (Network, Gadgets, Profile, a Lite Home) gets an empty object and the mount stays hidden.
  //
  // The mount says so on the MENUBAR too (`data-has-page-switch`), because on a phone the
  // switch takes the page name's place — it already says where you are — and a stylesheet
  // cannot ask "is my sibling empty" in every browser a WebView ships.
  api.renderPageSwitch = function (ctx) {
    var region = ctx.region || {};
    var host = ctx.target || document.querySelector("[data-page-switch]");
    if (!host) return;
    var sw = region.page_switch || {};
    var segments = Array.isArray(sw.segments) ? sw.segments : [];
    var bar = host.closest ? host.closest(".ide-menubar") : null;
    host.innerHTML = "";
    if (segments.length < 2) {
      host.hidden = true;
      if (bar) bar.removeAttribute("data-has-page-switch");
      return;
    }
    host.hidden = false;
    host.setAttribute("aria-label", (sw.label || "Page") + " sections");
    if (bar) bar.setAttribute("data-has-page-switch", "yes");
    segments.forEach(function (segment) {
      var node = document.createElement("a");
      node.className = "ide-pageSwitch__seg" + (segment.active ? " is-active" : "");
      node.href = segment.href || "#";
      node.setAttribute("data-surface-id", segment.surface_id || "");
      if (segment.active) node.setAttribute("aria-current", "page");
      node.innerHTML =
        activityIconMarkup(segment.icon_id, region.icon_sprite) +
        '<span class="ide-pageSwitch__word">' + ctx.escapeHtml(segment.label || "") + "</span>";
      host.appendChild(node);
    });
  };

  // THE SIDE BAR (2026-12-10; a page's own menu from 2026-11-18). The operator's mock-up: the
  // band's first button opens a drawer headed "MiCyte" holding what is pinned; Theme, Ports,
  // Extensions, Tools and Applications, each a row that unfolds its list where it stands;
  // "Show more"; and at its foot the settings, the search and the way to add. The server
  // sends it whole (`regions.activity_bar.page_menu`, from `shell_registry.side_bar`), the
  // same on every page; a door with no side bar (the one-cell rail) gets an empty object
  // and the button is not drawn. No row is spelled here.
  //
  // A ROW UNFOLDS A LIST, AND WHOSE LIST DEPENDS ON ITS KIND (`row.list`):
  //   items   the server's (`row.items`): this instance's ports, extensions, applications,
  //           ending in the row that opens their page (`row.page`);
  //   themes  the page's: the options of the one theme select portal.js bound at load. A
  //           choice sets that select and tells it so (`change`), so everything a choice
  //           does (the tokens, this browser's copy, the instance's own record, the framed
  //           pages) is done by the one handler that already does it. Never a second
  //           select: an unbound one would change nothing;
  //   tools   the page's: what the band's search holds (the palette's list, on its mount),
  //           opened the way a choice in the search opens one.
  // The two the page holds are read WHEN THE ROW IS UNFOLDED, not when the bar is drawn:
  // the palette may still be asking for its list then, and the theme may have changed.
  //
  // The drawer is the native dialog: Esc closes it, focus is held inside it and returns
  // to the button, and none of that is written here. Nor is any HTML string: it is drawn
  // on every page, and the shell's Trusted Types count only falls.
  function closePageMenu(dialog, button) {
    if (typeof dialog.close === "function") dialog.close(); else dialog.removeAttribute("open");
    // The dialog's `close` event says this too -- a task later, and only a native dialog
    // fires one. Esc closes without coming through here, so the listener stays.
    if (button) button.setAttribute("aria-expanded", "false");
  }

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text != null) node.textContent = String(text);
    return node;
  }

  function themeSelect() {
    var control = document.querySelector("[data-theme-control]");
    // No select on this page (a template without one), or one with nothing to offer (a
    // store that keeps no theme library; portal.js hides it): nothing can be chosen.
    if (!control || control.hidden) return null;
    var select = control.querySelector("[data-theme-selector]");
    return select && select.options && select.options.length ? select : null;
  }

  function toolSearchMount() {
    return document.querySelector("[data-menubar-tool-search-mount]");
  }

  // One line of an unfolded list: a link where it leads somewhere, a button where it does
  // something here, a word where it is only read (a port on a door with no page for it).
  function listEntry(kind, label, href, active) {
    var node;
    if (kind === "link") {
      node = el("a", "ide-pageMenu__item");
      node.href = href;
      if (active) node.setAttribute("aria-current", "page");
    } else if (kind === "button") {
      node = el("button", "ide-pageMenu__item");
      node.type = "button";
    } else {
      node = el("span", "ide-pageMenu__item ide-pageMenu__item--read");
    }
    if (active) node.classList.add("is-active");
    node.appendChild(el("span", "ide-pageMenu__itemWord", label));
    var li = document.createElement("li");
    li.appendChild(node);
    return li;
  }

  function fillRowList(list, row) {
    list.textContent = "";
    var count = 0;
    if (row.list === "themes") {
      var select = themeSelect();
      Array.prototype.forEach.call(select ? select.options : [], function (option) {
        var li = listEntry("button", option.textContent || option.value, "", option.value === select.value);
        var button = li.firstChild;
        button.setAttribute("data-page-menu-theme", option.value);
        button.setAttribute("aria-pressed", option.value === select.value ? "true" : "false");
        list.appendChild(li);
        count += 1;
      });
    } else if (row.list === "tools") {
      var mount = toolSearchMount();
      ((mount && mount.__paletteTools) || []).forEach(function (tool) {
        if (!tool || !tool.tool_id) return;
        var li = listEntry("button", tool.label || tool.tool_id, "", false);
        var button = li.firstChild;
        button.setAttribute("data-page-menu-tool", tool.tool_id);
        button.setAttribute("data-label", tool.label || "");
        button.setAttribute("data-route", tool.route || "");
        list.appendChild(li);
        count += 1;
      });
    } else {
      (Array.isArray(row.items) ? row.items : []).forEach(function (item) {
        if (!item || !item.label) return;
        var li = listEntry(item.href ? "link" : "read", item.label, item.href || "", !!item.active);
        li.firstChild.setAttribute("data-page-menu-item", item.id || "");
        list.appendChild(li);
        count += 1;
      });
    }
    if (!count && row.empty) {
      list.appendChild(el("li", "ide-pageMenu__empty", row.empty));
    }
    // The row that opens the list's own page, or adds to it: last, and marked as the one
    // that leads away.
    if (row.page && row.page.href) {
      var last = listEntry("link", row.page.label || "", row.page.href, !!row.page.active);
      last.firstChild.classList.add("ide-pageMenu__item--page");
      last.firstChild.setAttribute("data-page-menu-page", row.id || "");
      list.appendChild(last);
    }
  }

  function setRowOpen(group, row, open) {
    var toggle = group.querySelector("[data-page-menu-unfold]");
    var list = group.querySelector(".ide-pageMenu__list");
    if (!toggle || !list) return;
    if (open) fillRowList(list, row);
    list.hidden = !open;
    toggle.setAttribute("aria-expanded", open ? "true" : "false");
    group.classList.toggle("is-open", !!open);
  }

  // The band's search, opened from anywhere: the tool search takes the band's middle until
  // it is left (shell_core's `bindAppSearch` gives the middle back).
  function openBandSearch() {
    var mount = toolSearchMount();
    var bar = mount && mount.closest ? mount.closest(".ide-menubar") : null;
    if (!mount || !bar) return;
    bar.setAttribute("data-app-search", "yes");
    var input = mount.querySelector("input");
    if (input) input.focus();
  }

  function bindPageMenu(button, dialog) {
    if (dialog.getAttribute("data-page-menu-bound") === "yes") return;
    dialog.setAttribute("data-page-menu-bound", "yes");
    button.addEventListener("click", function () {
      if (dialog.open) return;
      if (typeof dialog.showModal === "function") dialog.showModal(); else dialog.setAttribute("open", "");
      button.setAttribute("aria-expanded", "true");
    });
    dialog.addEventListener("close", function () {
      button.setAttribute("aria-expanded", "false");
    });
    // ONE LISTENER FOR EVERYTHING IN IT. The rows are redrawn with every answer the shell
    // gets and this is bound once, so it reads what the drawer holds NOW (`__sideBar`).
    dialog.addEventListener("click", function (event) {
      var hit = function (selector) {
        return event.target.closest ? event.target.closest(selector) : null;
      };
      var state = dialog.__sideBar || { rows: {} };
      if (hit("[data-page-menu-close]")) {
        closePageMenu(dialog, button);
        return;
      }
      var unfold = hit("[data-page-menu-unfold]");
      if (unfold) {
        var group = unfold.closest("[data-page-menu-row]");
        var row = group && state.rows[group.getAttribute("data-page-menu-row")];
        if (row) setRowOpen(group, row, unfold.getAttribute("aria-expanded") !== "true");
        return;
      }
      var more = hit("[data-page-menu-more-toggle]");
      if (more) {
        var rest = dialog.querySelector("[data-page-menu-more]");
        var shown = more.getAttribute("aria-expanded") === "true";
        if (rest) rest.hidden = shown;
        more.setAttribute("aria-expanded", shown ? "false" : "true");
        return;
      }
      var theme = hit("[data-page-menu-theme]");
      if (theme) {
        var select = themeSelect();
        if (!select) return;
        select.value = theme.getAttribute("data-page-menu-theme");
        // The select's own handler does the rest, as if it had been chosen there.
        select.dispatchEvent(new Event("change", { bubbles: true }));
        var themes = theme.closest("[data-page-menu-row]");
        var themeRow = themes && state.rows[themes.getAttribute("data-page-menu-row")];
        // Redrawn from the select, so the mark is on what the page now wears (the handler
        // may have refused the choice).
        if (themeRow) setRowOpen(themes, themeRow, true);
        var again = themes && themes.querySelector('[aria-pressed="true"]');
        if (again && typeof again.focus === "function") again.focus({ preventScroll: true });
        return;
      }
      var tool = hit("[data-page-menu-tool]");
      if (tool) {
        var mount = toolSearchMount();
        var palette = mount && mount.__menubarCtx;
        closePageMenu(dialog, button);
        if (palette && typeof palette.onDispatch === "function") {
          // What a choice in the search hands on (v2_portal_tool_palette.js `renderList`).
          palette.onDispatch({
            tool_id: tool.getAttribute("data-page-menu-tool"),
            label: tool.getAttribute("data-label") || "",
            route: tool.getAttribute("data-route") || "",
            datum_address: palette.datumAddress || "",
            document_id: palette.documentId || "",
            scope_depth: palette.scopeDepth || "self",
          });
        }
        return;
      }
      if (hit("[data-page-menu-search]")) {
        closePageMenu(dialog, button);
        openBandSearch();
        return;
      }
      // A link leaves for its page, and the page it leaves is the one Back returns to; a
      // browser may keep that page as it was. Closed here, it is not returned to with a
      // drawer open over it.
      if (hit("a[href]")) {
        closePageMenu(dialog, button);
        return;
      }
      // A press on the backdrop arrives as a press on the dialog itself, outside its box.
      if (event.target !== dialog) return;
      var box = dialog.getBoundingClientRect();
      if (event.clientX < box.left || event.clientX > box.right ||
          event.clientY < box.top || event.clientY > box.bottom) closePageMenu(dialog, button);
    });
  }

  function drawPinned(body, menu, region) {
    var pinned = Array.isArray(menu.pinned) ? menu.pinned : [];
    var section = el("section", "ide-pageMenu__pinned");
    section.setAttribute("data-page-menu-pinned", String(pinned.length));
    var name = (menu.labels && menu.labels.pinned) || "";
    if (name) section.appendChild(el("h3", "ide-pageMenu__label", name));
    if (!pinned.length) {
      // Nothing pinned: the pin alone, as the mock-up draws it. Said, too, for a reader
      // who cannot see that the place under the word is empty.
      var mark = activityIconNode("pin", region.icon_sprite);
      mark.classList.add("ide-pageMenu__pinMark");
      section.appendChild(mark);
      if (menu.labels && menu.labels.pinned_empty) {
        section.appendChild(el("p", "ide-pageMenu__pinNone", menu.labels.pinned_empty));
      }
      body.appendChild(section);
      return;
    }
    var list = el("ul", "ide-pageMenu__pins");
    list.setAttribute("role", "list");
    pinned.forEach(function (item) {
      var li = document.createElement("li");
      var link = el("a", "ide-pageMenu__pin" + (item.active ? " is-active" : ""));
      link.href = item.href || "#";
      link.setAttribute("data-page-menu-pin", item.item_id || "");
      if (item.active) link.setAttribute("aria-current", "page");
      if (item.monogram) {
        link.appendChild(el("span", "ide-activityicon ide-activityicon--mono",
          String(item.monogram).replace(/[^A-Za-z0-9]/g, "").slice(0, 2)));
        link.firstChild.setAttribute("aria-hidden", "true");
      } else {
        link.appendChild(activityIconNode(item.icon_id, region.icon_sprite));
      }
      link.appendChild(el("span", "ide-pageMenu__pinName", item.label || ""));
      li.appendChild(link);
      list.appendChild(li);
    });
    section.appendChild(list);
    body.appendChild(section);
  }

  function drawRows(body, rows, region, state) {
    var list = el("ul", "ide-pageMenu__rows");
    list.setAttribute("role", "list");
    rows.forEach(function (row, index) {
      if (!row || !row.id) return;
      // A list the page holds none of is a row with nothing to unfold: no theme library
      // in this store, no search on this door. It is not drawn.
      if (row.list === "themes" && !themeSelect()) return;
      if (row.list === "tools" && !toolSearchMount()) return;
      var group = el("li", "ide-pageMenu__group");
      group.setAttribute("data-page-menu-row", row.id);
      var listId = "v2-page-menu-list-" + index;
      var toggle = el("button", "ide-pageMenu__row");
      toggle.type = "button";
      toggle.setAttribute("data-page-menu-unfold", "");
      toggle.setAttribute("aria-expanded", "false");
      toggle.setAttribute("aria-controls", listId);
      toggle.appendChild(activityIconNode(row.icon_id, region.icon_sprite));
      toggle.appendChild(el("span", "ide-pageMenu__word", row.label || ""));
      var chevron = activityIconNode("unfold", region.icon_sprite);
      chevron.classList.add("ide-pageMenu__chevron");
      toggle.appendChild(chevron);
      var entries = el("ul", "ide-pageMenu__list");
      entries.id = listId;
      entries.setAttribute("role", "list");
      entries.hidden = true;
      group.appendChild(toggle);
      group.appendChild(entries);
      list.appendChild(group);
      state.rows[row.id] = row;
      if (row.list === "themes") state.themes = true;
      // Open on where the reader is (the server says), and on what was open before this
      // answer redrew the rows.
      if (row.open || state.unfolded[row.id]) setRowOpen(group, row, true);
    });
    body.appendChild(list);
  }

  function drawMore(body, menu) {
    var more = Array.isArray(menu.more) ? menu.more : [];
    if (!more.length) return;
    var here = more.some(function (row) { return row && row.active; });
    var wrap = el("div", "ide-pageMenu__more");
    var toggle = el("button", "ide-pageMenu__moreToggle",
      (menu.labels && menu.labels.more) || "");
    toggle.type = "button";
    toggle.setAttribute("data-page-menu-more-toggle", "");
    toggle.setAttribute("aria-expanded", here ? "true" : "false");
    toggle.setAttribute("aria-controls", "v2-page-menu-more");
    var list = el("ul", "ide-pageMenu__list ide-pageMenu__list--more");
    list.id = "v2-page-menu-more";
    list.setAttribute("role", "list");
    list.setAttribute("data-page-menu-more", "");
    list.hidden = !here;
    more.forEach(function (row) {
      if (!row || !row.href) return;
      var li = listEntry("link", row.label || "", row.href, !!row.active);
      li.firstChild.setAttribute("data-page-menu-item", row.id || "");
      list.appendChild(li);
    });
    wrap.appendChild(toggle);
    wrap.appendChild(list);
    body.appendChild(wrap);
  }

  function drawFoot(foot, menu, region) {
    foot.textContent = "";
    var said = menu.foot || {};
    function disc(entry, hook, extra) {
      if (!entry || !entry.href) return null;
      var node = el("a", "ide-pageMenu__disc" + (extra ? " " + extra : ""));
      node.href = entry.href;
      node.setAttribute(hook, "");
      node.setAttribute("aria-label", entry.label || "");
      node.setAttribute("title", entry.label || "");
      if (entry.active) node.setAttribute("aria-current", "page");
      return node;
    }
    var settings = disc(said.settings, "data-page-menu-settings");
    if (settings) {
      settings.appendChild(activityIconNode("instance_settings", region.icon_sprite));
      foot.appendChild(settings);
    }
    // The field is the way to the band's search, and a door that draws no search (a
    // client with no gadgets) has none to go to.
    if (said.search && said.search.label && toolSearchMount()) {
      var field = el("button", "ide-pageMenu__field", said.search.label);
      field.type = "button";
      field.setAttribute("data-page-menu-search", "");
      foot.appendChild(field);
    }
    // The plus is drawn by the stylesheet, as the Gadgets page's is.
    var add = disc(said.add, "data-page-menu-add", "ide-pageMenu__disc--add");
    if (add) foot.appendChild(add);
    foot.hidden = !foot.firstChild;
  }

  api.renderPageMenu = function (ctx) {
    var region = ctx.region || {};
    var button = ctx.target || document.querySelector("[data-page-menu-toggle]");
    var dialog = document.querySelector("[data-page-menu]");
    if (!button || !dialog) return;
    var body = dialog.querySelector("[data-page-menu-body]");
    var foot = dialog.querySelector("[data-page-menu-foot]");
    var title = dialog.querySelector("[data-page-menu-title]");
    var close = dialog.querySelector("[data-page-menu-close]");
    var bar = button.closest ? button.closest(".ide-menubar") : null;
    var menu = region.page_menu || {};
    var rows = Array.isArray(menu.rows) ? menu.rows : [];
    if (!body) return;
    // What is unfolded stays unfolded across an answer that redraws the rows (a theme
    // chosen here, an action on the page behind): the drawer is open while it happens.
    var unfolded = {};
    Array.prototype.forEach.call(dialog.querySelectorAll("[data-page-menu-row].is-open"), function (group) {
      unfolded[group.getAttribute("data-page-menu-row")] = true;
    });
    body.textContent = "";
    if (foot) foot.textContent = "";
    if (!rows.length) {
      if (dialog.open) closePageMenu(dialog, button);
      dialog.__sideBar = { rows: {}, themes: false, unfolded: {} };
      button.hidden = true;
      button.textContent = "";
      if (bar) {
        bar.removeAttribute("data-has-page-menu");
        bar.removeAttribute("data-theme-in-menu");
      }
      return;
    }
    var name = menu.title || "Menu";
    button.hidden = false;
    button.textContent = "";
    button.appendChild(activityIconNode("side_bar", region.icon_sprite));
    button.setAttribute("aria-label", "Open the " + name + " menu");
    button.setAttribute("title", name);
    if (close) {
      close.textContent = "";
      close.appendChild(activityIconNode("side_bar", region.icon_sprite));
    }
    if (title) title.textContent = name;
    var state = { rows: {}, themes: false, unfolded: dialog.open ? unfolded : {} };
    dialog.__sideBar = state;
    drawPinned(body, menu, region);
    drawRows(body, rows, region, state);
    drawMore(body, menu);
    if (foot) drawFoot(foot, menu, region);
    if (bar) {
      bar.setAttribute("data-has-page-menu", "yes");
      // The Theme row lists the themes, so the menubar's select is not drawn beside it;
      // where the row is not drawn (no library) there is nothing to draw in either place.
      if (state.themes) bar.setAttribute("data-theme-in-menu", "yes");
      else bar.removeAttribute("data-theme-in-menu");
    }
    bindPageMenu(button, dialog);
  };

  // THE OPEN PAGE'S VIEWS (2026-11-18). The operator's mockup of the Network page: the search
  // "off the 'tabs page'", and "next to it are messages and notification, each of those two
  // are like pages that can be backed out of". The server sends the buttons
  // (`regions.activity_bar.page_views`, from `PrimaryPage.views`) and, when one of them is
  // open in the page's place, the way back. A page that sends none (Instance, Profile) gets
  // its head as it was; nothing here names a view.
  //
  // A page with views has a head OF ITS OWN, and says so on the menubar (`data-page-head`):
  // its search (the page's renderer puts it in `[data-page-search]`), these buttons, and
  // neither the tool search nor the theme select. With a view open (`data-page-view`) the
  // head is the way back and the view's name.
  //
  // BACK pops history when the reader came from the page (a note this tab keeps when a
  // button here is pressed), so the phone's own back gesture and this button agree. A
  // reload, a link someone sent, or a regular browser has no note, and the anchor's
  // address is followed instead.
  var VIEW_NOTE = "micyte.pageview.from";
  // A click and the load it starts; a note older than this was written for a load that
  // never came (a stopped navigation), and is not this one's.
  var VIEW_NOTE_FRESH_MS = 15000;

  function viewOf(url) {
    try {
      return new URL(url, window.location.href).searchParams.get("view") || "";
    } catch (_e) {
      return "";
    }
  }

  function noteViewOpened(fromHref, view) {
    try {
      window.sessionStorage.setItem(VIEW_NOTE, JSON.stringify({
        from: fromHref, view: view, at: Date.now() }));
    } catch (_e) { /* a private window: the anchor is followed instead */ }
  }

  function takeViewNote() {
    try {
      var note = JSON.parse(window.sessionStorage.getItem(VIEW_NOTE) || "null");
      window.sessionStorage.removeItem(VIEW_NOTE);
      if (!note || !(Date.now() - Number(note.at) < VIEW_NOTE_FRESH_MS)) return null;
      return note;
    } catch (_e) {
      return null;
    }
  }

  // TAKEN ONCE, AS THIS PAGE LOADS, and kept for this page alone: a page is one history
  // entry, so the note says how THIS entry was reached. Taken at the button instead, a note
  // outlived a view left by the phone's own back, and a later visit to a view of the same
  // name went back to whatever came before it (the review, 2026-11-18).
  var arrivedFrom = takeViewNote();

  function bindPageBack(back) {
    if (back.getAttribute("data-page-back-bound") === "yes") return;
    back.setAttribute("data-page-back-bound", "yes");
    back.addEventListener("click", function (event) {
      var note = arrivedFrom;
      if (!note || !note.view || note.view !== viewOf(window.location.href)) return;
      var from;
      try {
        from = new URL(note.from, window.location.href);
      } catch (_e) {
        return;
      }
      var target = new URL(back.href, window.location.href);
      if (from.pathname !== target.pathname || viewOf(from.href) === note.view) return;
      if (window.history.length < 2) return;
      event.preventDefault();
      window.history.back();
    });
  }

  // `activityIconMarkup`'s glyph as nodes: the drop-down draws on every page, so it writes
  // no HTML string (the shell's Trusted Types count only falls).
  function activityIconNode(iconId, sprite) {
    var span = document.createElement("span");
    span.className = "ide-activityicon";
    span.setAttribute("aria-hidden", "true");
    var svg = window.MyCiteDisplay.spriteIconNode(sprite, iconId);
    if (svg) span.appendChild(svg);
    return span;
  }

  // THE PAGE'S OWN MENU (2026-11-30): its button and the panel under it. Three bars at the
  // head's start until 2026-12-10, when the side bar's button took that place on every
  // page; three dots at the head's end since, the band's one action there. Bound once; a
  // press outside the panel, Escape, or a press on any row closes it.
  function closePageDrop(toggle, panel) {
    panel.hidden = true;
    toggle.setAttribute("aria-expanded", "false");
  }
  function bindPageDrop(toggle, panel) {
    if (toggle.getAttribute("data-page-drop-bound") === "yes") return;
    toggle.setAttribute("data-page-drop-bound", "yes");
    toggle.addEventListener("click", function () {
      if (!panel.hidden) {
        closePageDrop(toggle, panel);
        return;
      }
      var box = toggle.getBoundingClientRect();
      panel.style.top = Math.round(box.bottom + 8) + "px";
      panel.hidden = false;
      // Under the button, and inside the window: the button stands at the head's END, and
      // a panel hung from its left edge would run off the screen.
      panel.style.left = Math.round(Math.max(8, Math.min(box.left,
        window.innerWidth - panel.offsetWidth - 8))) + "px";
      toggle.setAttribute("aria-expanded", "true");
      var first = panel.querySelector("a[href], button:not([disabled])");
      if (first && typeof first.focus === "function") first.focus({ preventScroll: true });
    });
    panel.addEventListener("click", function (event) {
      if (event.target.closest && event.target.closest("a[href], button")) closePageDrop(toggle, panel);
    });
    document.addEventListener("pointerdown", function (event) {
      if (panel.hidden || panel.contains(event.target) || toggle.contains(event.target)) return;
      closePageDrop(toggle, panel);
    });
    document.addEventListener("keydown", function (event) {
      if (event.key !== "Escape" || panel.hidden) return;
      closePageDrop(toggle, panel);
      toggle.focus();
    });
  }
  function drawPageDrop(region, items, bar) {
    var toggle = document.querySelector("[data-page-drop-toggle]");
    var panel = document.querySelector("[data-page-drop]");
    if (!toggle || !panel) return false;
    var rows = panel.querySelector("[data-page-drop-views]");
    if (!items) {
      // No page here keeps rows in it: what the last page added goes with it.
      toggle.hidden = true;
      toggle.textContent = "";
      closePageDrop(toggle, panel);
      ["[data-page-drop-lead]", "[data-page-drop-views]", "[data-page-drop-tail]",
       "[data-page-drop-quick]"].forEach(function (sel) {
        var node = panel.querySelector(sel);
        if (node) node.textContent = "";
      });
      if (bar) bar.removeAttribute("data-page-drop");
      return true;
    }
    toggle.hidden = false;
    toggle.textContent = "";
    toggle.appendChild(activityIconNode("more", region.icon_sprite));
    if (bar) bar.setAttribute("data-page-drop", "yes");
    if (rows) {
      rows.textContent = "";
      items.forEach(function (item) {
        var li = document.createElement("li");
        var node = document.createElement("a");
        node.className = "ide-pageDrop__row";
        node.href = item.href || "#";
        node.setAttribute("data-page-view-id", item.id || "");
        var word = document.createElement("span");
        word.className = "ide-pageDrop__word";
        word.textContent = item.label || "";
        node.appendChild(activityIconNode(item.icon_id, region.icon_sprite));
        node.appendChild(word);
        node.addEventListener("click", function () {
          noteViewOpened(window.location.href, viewOf(node.href));
        });
        li.appendChild(node);
        rows.appendChild(li);
      });
    }
    bindPageDrop(toggle, panel);
    return true;
  }

  // A page's own link to one of its views leaves the note Back reads (the profile's monogram,
  // its Edit button and its last row), as a row of the drop-down does.
  api.notePageView = function (href) {
    noteViewOpened(window.location.href, viewOf(href));
  };

  api.renderPageViews = function (ctx) {
    var region = ctx.region || {};
    var host = ctx.target || document.querySelector("[data-page-views]");
    var back = document.querySelector("[data-page-back]");
    var slot = document.querySelector("[data-page-search]");
    var bar = host && host.closest ? host.closest(".ide-menubar") : null;
    if (!host || !bar) return;
    var views = region.page_views || {};
    var items = Array.isArray(views.items) ? views.items : [];
    var open = views.open && views.open.id ? views.open : null;
    // Which page's head this is, for what one page draws differently (Profile's monogram
    // stands at its middle).
    if (views.page_id && items.length) bar.setAttribute("data-page-id", views.page_id);
    else bar.removeAttribute("data-page-id");
    drawPageDrop(region, items.length && views.menu && !open ? items : null, bar);
    host.innerHTML = "";
    if (back) {
      back.hidden = true;
      back.innerHTML = "";
      back.removeAttribute("href");
    }
    if (!items.length) {
      host.hidden = true;
      if (slot) {
        slot.hidden = true;
        slot.innerHTML = "";
      }
      bar.removeAttribute("data-page-head");
      bar.removeAttribute("data-page-view");
      return;
    }
    bar.setAttribute("data-page-head", "own");
    if (open) {
      bar.setAttribute("data-page-view", open.id);
      host.hidden = true;
      if (slot) slot.hidden = true;
      if (back) {
        back.hidden = false;
        back.href = open.back_href || "#";
        back.innerHTML = activityIconMarkup("back", region.icon_sprite);
        back.setAttribute("aria-label", open.back_label || "Back");
        back.setAttribute("title", open.back_label || "Back");
        bindPageBack(back);
      }
      return;
    }
    bar.removeAttribute("data-page-view");
    if (slot) slot.hidden = false;
    if (views.menu) {
      // Its views are rows of the drop-down: the head is the page's own bar alone.
      host.hidden = true;
      return;
    }
    host.hidden = false;
    host.setAttribute("aria-label", items.map(function (item) { return item.label || ""; })
      .filter(Boolean).join(" and "));
    items.forEach(function (item) {
      var node = document.createElement("a");
      node.className = "ide-pageViews__button";
      node.href = item.href || "#";
      node.setAttribute("data-page-view-id", item.id || "");
      node.setAttribute("aria-label", item.label || "");
      node.setAttribute("title", item.label || "");
      node.innerHTML = activityIconMarkup(item.icon_id, region.icon_sprite);
      node.addEventListener("click", function () {
        noteViewOpened(window.location.href, viewOf(node.href));
      });
      host.appendChild(node);
    });
  };

  api.renderActivityFooter = function (ctx) {
    var region = ctx.region || {};
    var footer = region.footer || {};
    var host = ctx.target || document.getElementById("v2-activity-footer");
    if (!host) return;
    // Re-point the menubar tool search at the active instance's farm, so switching
    // instances moves the farm-scoped tools too (server: footer.tool_sandbox). No-op on
    // blank, so it never empties the dropdown when no farm exists.
    if (typeof ctx.setMenubarToolSandbox === "function") {
      ctx.setMenubarToolSandbox(footer.tool_sandbox);
    }
    // The ACTIVE instance's own sandbox — a different question from the farm the
    // menubar's farm-scoped tools point at (a core tool with core_sandbox "" follows
    // the instance, not the first farm).
    if (typeof ctx.setActiveInstanceSandbox === "function") {
      ctx.setActiveInstanceSandbox(footer.active_sandbox);
    }
    // Published for consumers in other IIFEs (sandbox picker, tool launches): WHOSE
    // portal this is. A sandbox NAME no longer identifies an instance — every instance
    // keeps its own sandbox called `system` — so the msn travels beside the label.
    window.__MYCITE_V2_ACTIVE_INSTANCE_LABEL = footer.active_label || "";
    window.__MYCITE_V2_ACTIVE_INSTANCE_MSN = footer.active_msn_id || "";
    host.innerHTML = "";
    // The footer draws ONE thing: the Profile entry, the bar's foot page
    // (2026-08-21). The instance SWITCHING that used to pop over here lives in the
    // profile page's session section now — the footer payload still carries the
    // instance list, but this renderer is not its reader.
    if (!footer.href) return;
    host.appendChild(
      surfaceItemNode(
        {
          item_id: footer.surface_id || "profile.root",
          page_id: footer.page_id || "",
          label: footer.label || "Profile",
          icon_id: footer.icon_id || "profile_interface",
          href: footer.href,
          active: !!footer.active,
          on_page: !!footer.active,
        },
        region.icon_sprite,
        ctx,
        region
      )
    );
  };

  if (typeof window.__MYCITE_V2_REGISTER_SHELL_MODULE === "function") {
    window.__MYCITE_V2_REGISTER_SHELL_MODULE("region_renderers");
  }
})();
