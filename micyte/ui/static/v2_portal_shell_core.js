/**
 * One-shell portal core.
 * Owns runtime POSTs, reducer transitions, envelope validation, and runtime-
 * owned history synchronization.
 */
(function () {
  var BODY_DATA = document.body || document.documentElement;
  var SHELL_URL = (BODY_DATA && BODY_DATA.getAttribute("data-shell-endpoint")) || "/portal/api/v2/shell";
  var RUNTIME_ENVELOPE_SCHEMA =
    (BODY_DATA && BODY_DATA.getAttribute("data-runtime-envelope-schema")) ||
    "mycite.v2.portal.runtime.envelope.v1";

  // Sandbox the menubar tool search + overlay bind to on first load (see mountMenubarToolSearch).
  // NONE until the activity footer reports the active instance's farm. It named one client's
  // farm until 2026-11-25 (and "agro_erp" before 2026-07-11), so every other instance's
  // overlay opened on a farm that was not its own; a shell published to any host may not
  // name one host's client at all.
  var PINNED_TOOL_SANDBOX_ID = "";
  // The farm the menubar tool search + overlay currently bind to. Seeds from the pin and is
  // re-pointed to the active instance's farm by setMenubarToolSandbox when the activity footer
  // reports one, so the tool overlay FOLLOWS an instance switch (server: footer.tool_sandbox).
  var menubarToolSandbox = PINNED_TOOL_SANDBOX_ID;

  var lastShellRequest = null;
  var lastEnvelope = null;
  var TOOL_STATE_SESSION_PREFIX = "mycite_v2_tool_state__";
  // Params that belong to ONE open tool view (hub tab, tree cursor, structure pick).
  // Cleared when another tool or another sandbox takes the workbench, so hub A's tab
  // cannot leak into hub B's render.
  var TOOL_VIEW_PARAMS = ["erp_tab", "brevat_tab", "oveure_tab", "viewscope_root", "samras_structure"];
  // The query keys an open channel keeps its own state in, as the channel's renderer
  // declared them (`declareChannelState`). The shell names none of them: a channel is
  // often a host's, and its words are the host's.
  // Kept on the window, so a declaration made by a script that loaded BEFORE this one is
  // still here (2026-12-04: a host's extension declares when it loads, not when it first
  // draws; a channel's own key in an address opened cold rode into the next instance).
  var CHANNEL_STATE = (window.__MYCITE_V2_CHANNEL_STATE = window.__MYCITE_V2_CHANNEL_STATE || {});

  function qs(sel, root) {
    return (root || document).querySelector(sel);
  }

  function escapeHtml(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function compactJson(value) {
    if (value == null) return "—";
    try {
      return JSON.stringify(value);
    } catch (_) {
      return String(value);
    }
  }

  function asList(value) {
    return Array.isArray(value) ? value.slice() : [];
  }

  function asText(value) {
    return String(value == null ? "" : value).trim();
  }

  function resolveRegisteredModuleExport(moduleId, globalName) {
    if (typeof window.__MYCITE_V2_RESOLVE_SHELL_MODULE_EXPORT === "function") {
      return window.__MYCITE_V2_RESOLVE_SHELL_MODULE_EXPORT(moduleId, globalName);
    }
    return window[globalName] || null;
  }

  function buildModuleRegistrationError(label, moduleId, globalName, callableName) {
    var message =
      asText(label || "Renderer") +
      " renderer unavailable. " +
      "module_id=" +
      moduleId +
      " expected_global=" +
      globalName +
      " expected_callable=" +
      callableName +
      ".";
    if (typeof window.__MYCITE_V2_GET_SHELL_MODULE_DIAGNOSTICS === "function") {
      var diagnostics = window.__MYCITE_V2_GET_SHELL_MODULE_DIAGNOSTICS(moduleId) || {};
      var loadedScripts = asList(diagnostics.script_load_order)
        .map(function (entry) {
          return asText((entry && entry.module_id) || (entry && entry.file));
        })
        .filter(Boolean);
      var registeredModules = asList(diagnostics.registered_module_ids)
        .map(function (entry) {
          return asText(entry);
        })
        .filter(Boolean);
      var invalidMessages = asList(diagnostics.invalid_messages)
        .map(function (entry) {
          return asText(entry);
        })
        .filter(Boolean);
      var failures = asList(diagnostics.failures)
        .map(function (entry) {
          return asText(entry);
        })
        .filter(Boolean);
      message +=
        " boot_stage=" +
        (asText(diagnostics.boot_stage) || "unknown") +
        " loaded_scripts=" +
        (loadedScripts.join(" -> ") || "none") +
        " registered_modules=" +
        (registeredModules.join(", ") || "none") +
        " invalid_registrations=" +
        (invalidMessages.join("; ") || "none") +
        (failures.length ? " contract_failures=" + failures.join("; ") : "");
    }
    var error = new Error(message);
    error.fatalClass = "module_registration_missing";
    return error;
  }

  function routeKeyFromUrl(rawUrl) {
    if (!rawUrl) {
      return `${window.location.pathname || ""}${window.location.search || ""}`;
    }
    try {
      var parsed = new URL(rawUrl, window.location.origin);
      return `${parsed.pathname || ""}${parsed.search || ""}`;
    } catch (_) {
      return String(rawUrl || "").trim().charAt(0) === "/"
        ? String(rawUrl || "").trim()
        : `${window.location.pathname || ""}${window.location.search || ""}`;
    }
  }

  function setBootState(state) {
    if (!BODY_DATA) return;
    BODY_DATA.setAttribute("data-shell-boot-state", asText(state) || "template");
    if (typeof window.__MYCITE_V2_SET_SHELL_BOOT_STAGE === "function") {
      window.__MYCITE_V2_SET_SHELL_BOOT_STAGE(state);
    }
  }

  function showFatal(message, fatalClass) {
    if (BODY_DATA) {
      BODY_DATA.setAttribute("data-shell-boot-state", "fatal");
      BODY_DATA.setAttribute("data-shell-fatal-class", fatalClass || "render_dispatch_failed");
    }
    if (typeof window.__MYCITE_V2_SET_SHELL_BOOT_STAGE === "function") {
      window.__MYCITE_V2_SET_SHELL_BOOT_STAGE("fatal");
    }
    window.__MYCITE_V2_SHELL_FATAL_SHOWN = true;
    window.__MYCITE_V2_SHELL_HYDRATED = false;
    var workbenchBody = qs("#v2-workbench-body");
    if (workbenchBody) {
      workbenchBody.innerHTML =
        '<section class="v2-card" style="max-width:720px"><h3>Shell hydration failed</h3><p>' +
        escapeHtml(message) +
        "</p></section>";
    }
  }

  function postJson(url, body) {
    return fetch(url, {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body || {}),
    }).then(function (response) {
      return response.text().then(function (text) {
        var json = null;
        try {
          json = text ? JSON.parse(text) : null;
        } catch (_) {
          json = null;
        }
        return {
          ok: response.ok,
          status: response.status,
          json: json,
          bodySnippet: text ? text.slice(0, 280) : "",
        };
      });
    });
  }

  function cloneRequest(req) {
    var value = req || {};
    if (typeof window.structuredClone === "function") {
      try {
        return window.structuredClone(value);
      } catch (_) {}
    }
    try {
      return JSON.parse(JSON.stringify(value));
    } catch (_) {
      if (Array.isArray(value)) return value.slice();
      if (value && typeof value === "object") return Object.assign({}, value);
      return {};
    }
  }

  function readBootstrapRequest() {
    var el = qs("#v2-bootstrap-shell-request");
    if (!el || !el.textContent) return null;
    try {
      return JSON.parse(el.textContent);
    } catch (_) {
      return null;
    }
  }

  function persistToolStateForSurface(surfaceId, toolState) {
    var normalizedSurfaceId = asText(surfaceId);
    if (!normalizedSurfaceId || !toolState) return;
    try {
      if (window.sessionStorage) {
        window.sessionStorage.setItem(TOOL_STATE_SESSION_PREFIX + normalizedSurfaceId, JSON.stringify(toolState));
      }
    } catch (_) {}
  }

  function readPersistedToolStateForSurface(surfaceId) {
    var normalizedSurfaceId = asText(surfaceId);
    if (!normalizedSurfaceId) return null;
    try {
      if (!window.sessionStorage) return null;
      var raw = window.sessionStorage.getItem(TOOL_STATE_SESSION_PREFIX + normalizedSurfaceId);
      if (!raw) return null;
      var parsed = JSON.parse(raw);
      return parsed && typeof parsed === "object" && !Array.isArray(parsed) ? parsed : null;
    } catch (_) {
      return null;
    }
  }

  function persistToolStateFromEnvelope(envelope) {
    var surfacePayload = (envelope && envelope.surface_payload) || {};
    var requestContract = surfacePayload.request_contract || {};
    if (requestContract.tool_state_supported && surfacePayload.tool_state) {
      persistToolStateForSurface(envelope.surface_id, surfacePayload.tool_state);
    }
  }

  function hydrateShellRequestToolState(shellRequest) {
    var requestBody = cloneRequest(shellRequest || {});
    if (requestBody.tool_state) return requestBody;
    var targetSurfaceId =
      asText(requestBody.requested_surface_id) ||
      asText(requestBody.surface_id) ||
      asText(lastEnvelope && lastEnvelope.surface_id);
    var persistedToolState = readPersistedToolStateForSurface(targetSurfaceId);
    if (persistedToolState) {
      requestBody.tool_state = cloneRequest(persistedToolState);
    }
    return requestBody;
  }

  function canonicalShellRequestFromEnvelope(envelope) {
    if (!envelope || !envelope.reducer_owned || !envelope.shell_state) return null;
    var requestBody = {
      schema: "mycite.v2.portal.shell.request.v1",
      requested_surface_id: envelope.surface_id || "system.root",
      portal_scope: cloneRequest(envelope.portal_scope || {}),
      shell_state: cloneRequest(envelope.shell_state || {}),
    };
    var surfacePayload = (envelope && envelope.surface_payload) || {};
    var requestContract = (surfacePayload && surfacePayload.request_contract) || {};
    if (requestContract.tool_state_supported && surfacePayload.tool_state) {
      requestBody.tool_state = cloneRequest(surfacePayload.tool_state || {});
    }
    return requestBody;
  }

  // The band's search (2026-12-10, the operator's list: "Search icon instead of search
  // bar"; an open app's alone from 2026-12-06): one button that puts the tool search in the
  // band's middle, and gives the middle back when the search is left empty-handed (a choice
  // navigates away). `glass` is whether this page draws the button: a page with a head of
  // its own (Network, Profile) keeps its own action in that place. The side bar's field
  // opens the same search by the same attribute (region renderers, `openBandSearch`), on
  // any page, and this listener is what closes it again.
  function bindAppSearch(menubar, glass) {
    var toggle = menubar.querySelector("[data-app-search-toggle]");
    var mount = menubar.querySelector("[data-menubar-tool-search-mount]");
    if (!toggle) return;
    toggle.hidden = !(glass && mount);
    if (!mount || toggle.getAttribute("data-bound") === "yes") return;
    toggle.setAttribute("data-bound", "yes");
    toggle.addEventListener("click", function () {
      menubar.setAttribute("data-app-search", "yes");
      var input = mount.querySelector("input");
      if (input) input.focus();
    });
    mount.addEventListener("focusout", function () {
      window.setTimeout(function () {
        if (!mount.contains(document.activeElement)) menubar.removeAttribute("data-app-search");
      }, 150);
    });
    // Esc leaves it from the keyboard as a press elsewhere does: the focus goes to the side
    // bar's button (drawn on every page; where it is not, the field is simply left), and
    // the handler above gives the band back.
    mount.addEventListener("keydown", function (event) {
      if (event.key !== "Escape" || menubar.getAttribute("data-app-search") !== "yes") return;
      var back = menubar.querySelector("[data-page-menu-toggle]");
      if (back && !back.hidden && back.getClientRects().length) back.focus();
      else if (document.activeElement && document.activeElement.blur) document.activeElement.blur();
    });
  }

  function applyChrome(composition, options) {
    var shell = qs(".ide-shell");
    var workbench = qs(".ide-workbench");
    var menubarTitle = qs(".ide-menubar__pageTitle");
    var menubarSub = qs(".ide-menubar__pageSub");
    var workbenchRegion = (composition.regions && composition.regions.workbench) || {};
    var routeKey = (options && options.routeKey) || routeKeyFromUrl((lastEnvelope && lastEnvelope.canonical_url) || "");
    var workbenchVisible = !(composition.workbench_collapsed === true || workbenchRegion.visible === false);
    if (!shell) return;

    shell.setAttribute("data-active-service", composition.active_service || "system");
    shell.setAttribute("data-shell-composition", composition.composition_mode || "system");
    shell.setAttribute("data-foreground-shell-region", composition.foreground_shell_region || "center-workbench");
    // Phase 4 follow-up — preserve the user's manual workbench layout across action
    // dispatches. When the surface hasn't changed (action dispatch on the same tool — e.g.
    // select_district_row, select_precinct_row, engage_component_frame), we trust the local
    // state set by toggle handlers and skip the server-side default. Only the very first
    // applyChrome for this surface (or a real surface switch) writes these attributes.
    var isInitialOrSurfaceChange = !shell.hasAttribute("data-shell-chrome-initialized")
      || shell.getAttribute("data-shell-chrome-initialized") !== routeKey;
    if (isInitialOrSurfaceChange) {
      shell.setAttribute("data-workbench-collapsed", workbenchVisible ? "false" : "true");
      shell.setAttribute("data-shell-chrome-initialized", routeKey);
    }

    // (The phone rail is a permanent bottom bar; nothing needs closing on
    // navigation since the drawer left, 2026-08-21.)

    if (menubarTitle && composition.page_title) menubarTitle.textContent = composition.page_title;
    var clientShell = document.body && document.body.classList.contains("v2-client-shell");
    // AN OPEN APP NAMES ITSELF IN THE BAR (2026-12-06). The owner, of the Authoring tab:
    // "This is an app, in a tab for authoring articles. This is not exactly clear here". The
    // handoff's TopBar: "the title is the app's name and the subtitle says what it is and
    // whose: 'PIM', 'App · Fruitful Network Development'". The name is the tool host's title,
    // which is already the page's; whose it is, is the instance the bar's foot names. The bar
    // says so in the DOM, because on a phone the page's switch stands down for the name.
    var menubar = qs(".ide-menubar");
    var appOpen = workbenchRegion.kind === "tool_host";
    var activity = (composition.regions && composition.regions.activity_bar) || {};
    var whose = String((activity.footer && activity.footer.active_label) || "").trim();
    // A page that declares views draws a head of its own (`renderPageViews`); read from
    // the answer, because that renderer has not run yet for this one.
    var views = activity.page_views || {};
    var ownHead = Array.isArray(views.items) && views.items.length > 0;
    if (menubar) {
      if (appOpen) menubar.setAttribute("data-app-open", "yes");
      else menubar.removeAttribute("data-app-open");
      menubar.removeAttribute("data-app-search");
      bindAppSearch(menubar, !ownHead);
    }
    if (menubarSub && appOpen) {
      menubarSub.textContent = whose ? "App \u00b7 " + whose : "App";
    } else if (menubarSub && clientShell) {
      // The operator's host facts never fall back into a client's subtitle.
      menubarSub.textContent = composition.page_subtitle || "";
    } else if (menubarSub) {
      menubarSub.textContent =
        composition.page_subtitle ||
        [
          BODY_DATA && BODY_DATA.getAttribute("data-host-shape"),
          "portal " + ((BODY_DATA && BODY_DATA.getAttribute("data-portal-instance-id")) || ""),
          (BODY_DATA && BODY_DATA.getAttribute("data-portal-domain")) || "",
        ]
          .filter(Boolean)
          .join(" · ");
    }
    document.title = composition.page_title ? composition.page_title + " | MiCyte Portal Workspace" : "MiCyte Portal Workspace";

    if (workbench) {
      workbench.setAttribute("data-active-service", composition.active_service || "system");
    }
    if (window.PortalShell && typeof window.PortalShell.setShellComposition === "function") {
      window.PortalShell.setShellComposition(composition.composition_mode || "system", { routeKey: routeKey });
    }
    if (window.PortalShell && typeof window.PortalShell.syncFromDom === "function") {
      window.PortalShell.syncFromDom({ fromShellComposition: true, routeKey: routeKey });
    }
  }

  function buildRendererContext(region, target) {
    return {
      region: region || {},
      target: target,
      escapeHtml: escapeHtml,
      compactJson: compactJson,
      loadShell: loadShell,
      loadRuntimeView: loadRuntimeView,
      dispatchTransition: dispatchTransition,
      dispatchToolAction: dispatchToolAction,
      postJson: postJson,
      cloneRequest: cloneRequest,
      switchSandbox: switchToSandbox,
      setMenubarToolSandbox: setMenubarToolSandbox,
      setActiveInstanceSandbox: setActiveInstanceSandbox,
      coreToolSandbox: coreToolSandbox,
      openCoreTool: openCoreTool,
      getEnvelope: function () {
        return lastEnvelope;
      },
      getLastShellRequest: function () {
        return lastShellRequest;
      },
    };
  }

  function renderRegions(composition) {
    var chromeRenderers = resolveRegisteredModuleExport("region_renderers", "PortalShellRegionRenderers") || {};
    var workbenchRenderer = resolveRegisteredModuleExport("workbench_renderers", "PortalShellWorkbenchRenderer");
    if (typeof chromeRenderers.renderActivityBar !== "function") {
      throw buildModuleRegistrationError(
        "Activity-bar",
        "region_renderers",
        "PortalShellRegionRenderers",
        "renderActivityBar"
      );
    }
    if (!workbenchRenderer || typeof workbenchRenderer.render !== "function") {
      throw buildModuleRegistrationError(
        "Workbench",
        "workbench_renderers",
        "PortalShellWorkbenchRenderer",
        "render"
      );
    }
    // Tools render in the workbench (?tool= on the system root); the menubar search
    // (mountMenubarToolSearch) dispatches there. The interface-panel sidebar was removed.
    chromeRenderers.renderActivityBar(buildRendererContext(composition.regions.activity_bar, qs("#v2-activity-nav")));
    // The instance switcher rides the same region as the nav (regions.activity_bar
    // .footer). Optional: an older region_renderers bundle without it still boots.
    if (typeof chromeRenderers.renderActivityFooter === "function") {
      chromeRenderers.renderActivityFooter(
        buildRendererContext(composition.regions.activity_bar, qs("#v2-activity-footer"))
      );
    }
    // The open page's switch across its roots rides the same region (regions.activity_bar
    // .page_switch): the bar picks the page, this picks the root behind it. Optional for
    // the same reason as the footer.
    if (typeof chromeRenderers.renderPageSwitch === "function") {
      chromeRenderers.renderPageSwitch(
        buildRendererContext(composition.regions.activity_bar, qs("[data-page-switch]"))
      );
    }
    // And the side bar (regions.activity_bar.page_menu): the button at the head of the
    // menubar and the drawer it opens, the same on every page. Optional for the same reason.
    if (typeof chromeRenderers.renderPageMenu === "function") {
      chromeRenderers.renderPageMenu(
        buildRendererContext(composition.regions.activity_bar, qs("[data-page-menu-toggle]"))
      );
    }
    // And its views (regions.activity_bar.page_views): the head's own buttons, or the way
    // back from the one open in the page's place. Before the workbench, whose renderer puts
    // the page's search into the head this clears on every other page.
    if (typeof chromeRenderers.renderPageViews === "function") {
      chromeRenderers.renderPageViews(
        buildRendererContext(composition.regions.activity_bar, qs("[data-page-views]"))
      );
    }
    workbenchRenderer.render(buildRendererContext(composition.regions.workbench, qs("#v2-workbench-body")));
    mountMenubarToolSearch();
  }

  // Containers whose renderer lives in a DEFERRED shell module: dispatched-on-demand so
  // the initial shell never pays for a surface most sessions never open. The dispatcher
  // loads the module once and retries; a second miss falls through to the normal
  // "no renderer" message rather than looping.
  var DEFERRED_CONTAINER_MODULES = {
    channel_session: "channel_renderers",
    sources_panel: "sources_renderers",
  };

  // Containers a framed extension draws (micyte/ui/app_frame.py), from the asset manifest:
  // drawn in an opaque-origin app frame, never by a renderer in this page. A renderer in the
  // page wins, and the manifest refuses a framed claim on a kind anything else declares.
  var FRAMED = null;
  function framedEntry(containerName) {
    if (!FRAMED) {
      FRAMED = {};
      var el = document.getElementById("v2-shell-asset-manifest");
      var manifest = {};
      try { manifest = el ? JSON.parse(el.textContent || "{}") : {}; } catch (e) { manifest = {}; }
      (manifest.framed_extensions || []).forEach(function (entry) {
        (entry.containers || []).forEach(function (name) { FRAMED[name] = entry; });
      });
    }
    return (containerName && FRAMED[containerName]) || null;
  }

  function renderFramed(entry, payload, bodyNode) {
    if (window.PortalAppBridge) {
      window.PortalAppBridge.mount(bodyNode, entry, payload);
      return;
    }
    if (typeof window.__MYCITE_V2_LOAD_SHELL_MODULE !== "function") return;
    bodyNode.innerHTML = '<p class="ide-visualizationPanel__empty">Loading…</p>';
    // The panel may have moved on while the bridge loaded: another tool drawn into this
    // node, or the node taken off the page. `renderToolPanelBody` clears the mark on every
    // draw, so only the draw that is still the node's own mounts (2026-12-04, review).
    var asked = {};
    bodyNode.__mycitePendingFrame = asked;
    function still() { return bodyNode.__mycitePendingFrame === asked && bodyNode.isConnected; }
    window.__MYCITE_V2_LOAD_SHELL_MODULE("app_bridge", { reason: "framed:" + entry.extension_id })
      .then(function () {
        if (!still()) return;
        bodyNode.__mycitePendingFrame = null;
        if (window.PortalAppBridge) window.PortalAppBridge.mount(bodyNode, entry, payload);
      })
      .catch(function () {
        if (!still()) return;
        bodyNode.__mycitePendingFrame = null;
        bodyNode.innerHTML = '<p class="ide-visualizationPanel__error">This app could not be opened.</p>';
      });
  }

  // Dispatch one {tool_id, tool_label, panel_payload} panel into `bodyNode`: the tool_id-keyed
  // renderer wins, else the declarative container renderer keyed by panel_payload.container
  // (the consolidation-spine path). Used by the workbench tool host (renderWorkbenchToolHost
  // in workbench_renderers, via the PortalShellCore facade).
  function renderToolPanelBody(panel, bodyNode, retried) {
    if (!bodyNode) return;
    bodyNode.__mycitePendingFrame = null;
    var p = panel || {};
    var renderers = window.__MYCITE_V2_TOOL_RENDERERS || {};
    var fn = renderers[p.tool_id];
    if (typeof fn !== "function") {
      var containers = window.__MYCITE_V2_CONTAINER_RENDERERS || {};
      var containerName = ((p.panel_payload || {}).container) || "";
      fn = containers[containerName];
      var framed = typeof fn === "function" ? null : framedEntry(containerName);
      if (framed) {
        renderFramed(framed, p.panel_payload || {}, bodyNode);
        return;
      }
      if (typeof fn !== "function" && !retried) {
        var deferredModuleId = DEFERRED_CONTAINER_MODULES[containerName];
        if (deferredModuleId && typeof window.__MYCITE_V2_LOAD_SHELL_MODULE === "function") {
          bodyNode.innerHTML = '<p class="ide-visualizationPanel__empty">Loading…</p>';
          window.__MYCITE_V2_LOAD_SHELL_MODULE(deferredModuleId, { reason: "container:" + containerName })
            .then(function () { renderToolPanelBody(panel, bodyNode, true); })
            .catch(function () { renderToolPanelBody(panel, bodyNode, true); });
          return;
        }
      }
    }
    if (typeof fn === "function") {
      try {
        fn(p.panel_payload || {}, bodyNode);
      } catch (err) {
        bodyNode.innerHTML =
          '<p class="ide-visualizationPanel__error">Tool render failed: ' +
          escapeHtml(err && err.message ? err.message : String(err)) + "</p>";
      }
    } else if ((p.panel_payload || {}).error) {
      bodyNode.innerHTML =
        '<p class="ide-visualizationPanel__error">' +
        escapeHtml(asText((p.panel_payload || {}).error)) + "</p>";
    } else if ((p.panel_payload || {}).reason) {
      // A PAYLOAD THAT CARRIES ITS OWN REASON IS NOT AN UNREGISTERED TOOL (2026-10-31).
      // A tool may answer with `container: ""` DELIBERATELY -- viewscope's own docstring
      // is explicit that "a document with no archetype is answered with the reason rather
      // than an empty panel, because 'this shape has no archetype yet' is a fact worth
      // reading and a blank pane is not". Only `error` was read here, so every one of
      // those reasons was dropped and the Profile page's own panel told the operator
      // "No client renderer registered for tool viewscope" -- an internal sentence about
      // a tool id, in place of the sentence the server built for them to read.
      bodyNode.innerHTML =
        '<p class="ide-visualizationPanel__empty">' +
        escapeHtml(asText((p.panel_payload || {}).reason)) + "</p>";
    } else {
      // Genuinely nothing to draw AND nothing to say: a developer-facing last resort.
      bodyNode.innerHTML =
        '<p class="ide-visualizationPanel__empty">No client renderer registered for tool <code>' +
        escapeHtml(p.tool_id) + "</code>.</p>";
    }
  }

  // ===== tools open IN THE WORKBENCH (?tool=<id> on the system root) =====
  // The modal tool overlay was retired (operator directive 2026-08-16, "no more
  // overlay"): a tool view is a URL now, so Back, reload and bookmark all behave,
  // and the hub tab / tree cursor ride the canonical query.

  // The active instance's OWN sandbox — what "follow the instance switcher" means for a
  // core tool. Distinct from menubarToolSandbox, which is the farm the farm-scoped menubar
  // tools point at and falls back to the first farm on an operator instance.
  var activeInstanceSandbox = "";

  // Blank is ASSIGNED here, not ignored. The server sends "" when the active instance has no
  // home sandbox, and keeping the previous value made a core tool open on the instance the
  // operator had just LEFT — the same regression (the ERP on one client's instance reporting
  // another client's job log) that coreToolSandbox's preference order was written to fix, arriving by the
  // other door. setMenubarToolSandbox below DOES ignore blank, and correctly: there "" means
  // "no farm exists" and blanking would empty a dropdown. Two different facts, two rules.
  function setActiveInstanceSandbox(sandbox) {
    activeInstanceSandbox = asText(sandbox);
  }

  // Re-point the menubar tool search at a farm sandbox, live. The activity footer calls
  // this with footer.tool_sandbox (the active instance's farm) so a searched-for tool
  // FOLLOWS an instance switch. Updates the module var (which seeds a not-yet-mounted
  // search) AND the already-mounted ctx in place (openCoreTool reads ctx.sandboxId fresh
  // on each dispatch). Blank is ignored — the server sends "" only when no farm exists,
  // and blanking would empty the dropdown; keep the last good farm.
  function setMenubarToolSandbox(sandbox) {
    var next = asText(sandbox);
    if (!next) return;
    menubarToolSandbox = next;
    var mount = qs("[data-menubar-tool-search-mount]");
    if (mount && mount.__menubarCtx) {
      mount.__menubarCtx.sandboxId = next;
    }
  }

  // Mount the tool search into the MENU BAR (right side). Selecting a tool opens it in
  // the workbench (openCoreTool). Mounts once; its ctx (sandbox/document) is refreshed
  // in place on each render. sandboxId seeds from menubarToolSandbox — the pinned
  // default until the activity footer reports the active instance's farm
  // (setMenubarToolSandbox), so the live tools list on first load and a searched tool
  // follows an instance switch thereafter.
  function mountMenubarToolSearch() {
    var mount = qs("[data-menubar-tool-search-mount]");
    if (!mount) return;
    // The portal's live tools (agronomics + the two viewers it consolidates) live in a FARM
    // sandbox and self-resolve their own docs there, so the search + overlay bind to one farm —
    // the tools are discoverable from ANY surface (the default /portal/system is the `system`
    // sandbox, where they would NOT be eligible, leaving the dropdown empty). The bound farm is
    // menubarToolSandbox: the active instance's farm once the footer reports it, else the pin.
    // This also keeps the menubar search independent of the (legacy) interface_panel region.
    var ctx = mount.__menubarCtx;
    if (!ctx) {
      ctx = {
        tenantId: (BODY_DATA && BODY_DATA.getAttribute("data-portal-instance-id")) || "fnd",
        sandboxId: menubarToolSandbox,
        documentId: "",
        datumAddress: "",
        // The search opens the tool in the workbench, on the sandbox the palette is
        // bound to (the farm pin) — same resolution the old overlay ctx carried.
        onDispatch: function (item) { openCoreTool(item, ctx.sandboxId); },
      };
      mount.__menubarCtx = ctx;
    }
    if (mount.__menubarSearchMounted) return;  // ctx is static; mount once
    function doMount() {
      if (!window.PortalToolPalette || typeof window.PortalToolPalette.mount !== "function") return false;
      window.PortalToolPalette.mount(mount, ctx);
      var input = mount.querySelector("[data-palette-input]");
      var list = mount.querySelector("[data-palette-list]");
      // The dropdown is position:fixed (CSS) so it ESCAPES the menubar's overflow:hidden — which was
      // clipping it to zero visible height (the search "showed nothing"). Anchor it to the input via
      // getBoundingClientRect, the same pattern the v2-ctxMenu context menu uses.
      function positionMenubarList() {
        if (!input || !list) return;
        var r = input.getBoundingClientRect();
        var width = Math.max(r.width, 260);
        var left = Math.max(4, Math.min(r.left, window.innerWidth - width - 8));
        list.style.top = r.bottom + 4 + "px";
        list.style.left = left + "px";
        list.style.width = width + "px";
      }
      if (input && list) {
        input.addEventListener("focus", function () { list.removeAttribute("hidden"); positionMenubarList(); });
        input.addEventListener("input", positionMenubarList);
        input.addEventListener("blur", function () {
          setTimeout(function () { list.setAttribute("hidden", "hidden"); }, 200);
        });
        window.addEventListener("resize", function () { if (!list.hasAttribute("hidden")) positionMenubarList(); });
        window.addEventListener("scroll", function () { if (!list.hasAttribute("hidden")) positionMenubarList(); }, true);
      }
      mount.__menubarSearchMounted = true;
      return true;
    }
    if (doMount()) return;
    // tool_palette can register AFTER shell_core's first render (sequential module loader) —
    // mount as soon as it announces itself (one-shot).
    if (mount.__awaitingPalette) return;
    mount.__awaitingPalette = true;
    var onModuleReady = function (ev) {
      if (ev && ev.detail && ev.detail.module_id && ev.detail.module_id !== "tool_palette") return;
      if (doMount()) {
        mount.__awaitingPalette = false;
        window.removeEventListener("mycite:shell-module-ready", onModuleReady);
      }
    };
    window.addEventListener("mycite:shell-module-ready", onModuleReady);
  }

  // What sandbox a core tool WOULD open on. Exposed as the resolution itself rather than
  // as one of its inputs: a test that read `activeInstanceSandbox` would pass even with the
  // preference order reverted, because the input is set either way. It is the RESOLUTION
  // that regressed when the ERP opened on one client's farm from another client's instance.
  function coreToolSandbox(item) {
    return asText(item && item.tool_sandbox) || activeInstanceSandbox || menubarToolSandbox;
  }

  // A CORE tool or CHANNEL launched from the activity rail or the menubar search:
  // navigate the shell to the system root with ?tool=<id>, so the tool renders in the
  // workbench (server: _tool_host_bundle). A tool that NAMES a sandbox wins; otherwise
  // the ACTIVE instance's own, and only then the farm fallback — reading
  // menubarToolSandbox first is what made the handyman ERP open on one client's instance and
  // report another client's job log. `sandboxOverride` lets the menubar palette keep its own
  // farm binding. No document, no datum — a core tool is about the instance, and one
  // that inherited the focus would differ on every click.
  function openCoreTool(item, sandboxOverride) {
    if (!item || !item.tool_id) return;
    // A client door's search lists its own gadgets at the door's own address, and opens one
    // by going there: from the Profile page the shell endpoint is Profile's, which opens
    // nothing else.
    if (document.body.classList.contains("v2-client-shell") &&
        asText(item.route).indexOf("/dashboard/") === 0) {
      window.location.href = asText(item.route);
      return;
    }
    var request = cloneRequest(lastShellRequest || {});
    request.schema = request.schema || "mycite.v2.portal.shell.request.v1";
    request.requested_surface_id = "system.root";
    var q = request.surface_query && typeof request.surface_query === "object"
      ? request.surface_query : {};
    delete q.document;
    delete q.row;
    delete q.mode;
    delete q.tools;
    TOOL_VIEW_PARAMS.forEach(function (k) { delete q[k]; });
    q.tool = item.tool_id;
    var sb = asText(sandboxOverride) || coreToolSandbox(item);
    if (sb) q.sandbox_filter = sb;
    else delete q.sandbox_filter;
    var msn = asText(window.__MYCITE_V2_ACTIVE_INSTANCE_MSN || "");
    if (msn) q.msn_filter = msn;
    request.surface_query = q;
    loadShell(request).catch(function () {});
    var list = document.querySelector("[data-menubar-tool-search-mount] [data-palette-list]");
    if (list) list.setAttribute("hidden", "hidden");
  }

  // Record a tool-view param (hub tab, tree cursor) into the CURRENT request and the URL
  // without a server round trip. Tab switching stays client-side — every tab's payload
  // arrived in one response — but the ADDRESS must follow: these keys are canonical-query
  // members now, so a reload or bookmark re-opens the same tab.
  function recordSurfaceParam(key, value) {
    key = asText(key);
    if (!key) return;
    if (lastShellRequest) {
      if (!lastShellRequest.surface_query || typeof lastShellRequest.surface_query !== "object") {
        lastShellRequest.surface_query = {};
      }
      if (value == null || value === "") delete lastShellRequest.surface_query[key];
      else lastShellRequest.surface_query[key] = value;
    }
    try {
      var url = new URL(window.location.href);
      if (value == null || value === "") url.searchParams.delete(key);
      else url.searchParams.set(key, String(value));
      window.history.replaceState(window.history.state, "", url.pathname + url.search);
    } catch (e) {}
  }

  // Post the CURRENT request with `values` merged into its surface_query and hand back the
  // envelope WITHOUT applying it (2026-10-16). For a renderer that needs one piece of a
  // fresh render — a hub tab the server deferred — and must not repaint the page it is
  // standing in. Same endpoint, same sign-in, same body shape as `loadShell`: the server
  // cannot tell it from a reload, which is the point — no second door to fence.
  function fetchShellEnvelope(values) {
    var base = lastShellRequest || canonicalShellRequestFromEnvelope(lastEnvelope);
    if (!base) return Promise.reject(new Error("the page has no shell request to extend"));
    var next = cloneRequest(base);
    next.surface_query =
      next.surface_query && typeof next.surface_query === "object" ? next.surface_query : {};
    Object.keys(values || {}).forEach(function (key) {
      var v = values[key];
      if (!key) return;
      if (v == null || v === "") delete next.surface_query[key];
      else next.surface_query[key] = v;
    });
    return postJson(SHELL_URL, hydrateShellRequestToolState(next)).then(function (result) {
      if (result.ok && result.json && result.json.schema === RUNTIME_ENVELOPE_SCHEMA) {
        return result.json;
      }
      var said = result.json && result.json.error && result.json.error.message;
      var err = new Error(
        said ? String(said)
          : "the server answered " + result.status +
            (result.bodySnippet ? " — " + result.bodySnippet.slice(0, 120) : ""));
      err.status = result.status;
      throw err;
    });
  }

  // Re-read the current surface after an in-tool write (save, create, repin): merge the
  // given params into the request and replay it. Replaces history rather than pushing —
  // a refresh is not a navigation. Exported under its old overlay-era name too
  // (`refetchOverlayPanels`), which every tool renderer already calls.
  function refreshToolSurface(extra) {
    var request = cloneRequest(lastShellRequest || {});
    if (!request.requested_surface_id) return;
    if (!request.surface_query || typeof request.surface_query !== "object") {
      request.surface_query = {};
    }
    var patch = extra || {};
    Object.keys(patch).forEach(function (k) {
      var v = patch[k];
      if (v == null || v === "") delete request.surface_query[k];
      else request.surface_query[k] = v;
    });
    loadShell(request, { replaceHistory: true }).catch(function () {});
  }

  function syncHistory(envelope, historyPayload, options) {
    if (!envelope || !envelope.canonical_url) return;
    var state = cloneRequest(historyPayload || {});
    var replace = options && options.replaceHistory;
    if (replace) {
      window.history.replaceState(state, "", envelope.canonical_url);
      return;
    }
    window.history.pushState(state, "", envelope.canonical_url);
  }

  function applyEnvelope(envelope, options) {
    if (!envelope || envelope.schema !== RUNTIME_ENVELOPE_SCHEMA) {
      showFatal("Invalid runtime envelope schema from shell route.", "render_dispatch_failed");
      return;
    }
    if (!envelope.shell_composition || !envelope.shell_composition.regions) {
      showFatal("Runtime envelope is missing shell_composition.regions.", "render_dispatch_failed");
      return;
    }
    if (envelope.error && envelope.error.message) {
      console.warn("Portal runtime warning:", envelope.error.message);
    }
    lastEnvelope = envelope;
    lastShellRequest = canonicalShellRequestFromEnvelope(envelope) || lastShellRequest;
    persistToolStateFromEnvelope(envelope);
    applyChrome(envelope.shell_composition, { routeKey: routeKeyFromUrl(envelope.canonical_url) });
    try {
      renderRegions(envelope.shell_composition);
    } catch (error) {
      showFatal(
        error && error.message ? error.message : "The shell render dispatch failed.",
        error && error.fatalClass ? error.fatalClass : "render_dispatch_failed"
      );
      return;
    }
    if (!(options && options.updateHistory === false)) {
      syncHistory(envelope, options && options.historyPayload, options || {});
    }
    window.__MYCITE_V2_SHELL_HYDRATED = true;
    setBootState("hydrated");
  }

  // THE LAST QUESTION ASKED IS THE ONE ANSWERED. Two shell requests can be in flight (a
  // tool reloading its panels after a save, then the reader's own press), and their answers
  // return in either order. The reload's, returning second, repainted the page the reader
  // had just left and set `lastShellRequest` back to it: a profile saved, Back pressed, and
  // the profile drawn again over the gallery (2026-12-06; one run in five of the test that
  // saves and goes back). An answer to a question the page has since replaced is dropped.
  var shellAsk = 0;

  function loadShell(shellRequest, options) {
    var requestBody = hydrateShellRequestToolState(shellRequest);
    lastShellRequest = requestBody;
    var ask = ++shellAsk;
    return postJson(SHELL_URL, requestBody).then(function (result) {
      if (ask !== shellAsk) return;
      if (!result.ok || !result.json) {
        showFatal(
          "The shell request failed (" + result.status + "). " + (result.bodySnippet || "No response body was returned."),
          "shell_post_failed"
        );
        return;
      }
      applyEnvelope(result.json, {
        historyPayload: { kind: "shell", requestBody: canonicalShellRequestFromEnvelope(result.json) || requestBody },
        updateHistory: !(options && options.updateHistory === false),
        replaceHistory: options && options.replaceHistory,
      });
    });
  }

  function loadRuntimeView(url, requestBody, options) {
    var body = cloneRequest(requestBody);
    return postJson(url, body).then(function (result) {
      if (!result.ok || !result.json) {
        showFatal(
          "The surface request failed (" + result.status + "). " + (result.bodySnippet || "No response body was returned."),
          "runtime_post_failed"
        );
        return;
      }
      applyEnvelope(result.json, {
        historyPayload: {
          kind: result.json && result.json.reducer_owned ? "shell" : "direct",
          requestBody: canonicalShellRequestFromEnvelope(result.json) || body,
          url: url,
        },
        updateHistory: !(options && options.updateHistory === false),
        replaceHistory: !!(options && options.replaceHistory),
      });
    });
  }

  function dispatchToolAction(action, overrides) {
    var envelope = lastEnvelope || {};
    var surfacePayload = envelope.surface_payload || {};
    var requestContract = surfacePayload.request_contract || {};
    var actionContract = requestContract.action_contract || {};
    var baseAction = cloneRequest(action || {});
    var extra = cloneRequest(overrides || {});
    var route = baseAction.route || extra.route || actionContract.route;
    var requestSchema =
      baseAction.request_schema ||
      extra.request_schema ||
      actionContract.schema ||
      "";
    var actionKind =
      baseAction.action_kind ||
      baseAction.kind ||
      extra.action_kind ||
      "";
    var actionPayload = Object.assign(
      {},
      cloneRequest(baseAction.action_payload || baseAction.payload || {}),
      cloneRequest(extra.action_payload || extra.payload || {})
    );
    var toolState = cloneRequest(extra.tool_state || surfacePayload.tool_state || {});
    var runtimeMode =
      extra.runtime_mode ||
      baseAction.runtime_mode ||
      surfacePayload.runtime_mode ||
      "";
    if (!route || !requestSchema || !actionKind) {
      return Promise.resolve();
    }
    var requestBody = {
      schema: requestSchema,
      portal_scope: cloneRequest(envelope.portal_scope || {}),
      shell_state: cloneRequest(envelope.shell_state || {}),
      tool_state: toolState,
      action_kind: actionKind,
      action_payload: actionPayload,
    };
    if (runtimeMode) {
      requestBody.runtime_mode = runtimeMode;
    }
    return loadRuntimeView(route, requestBody);
  }

  function dispatchTransition(transition, requestedSurfaceId) {
    var envelope = lastEnvelope;
    if (!envelope || !envelope.reducer_owned) return Promise.resolve();
    var requestBody = {
      schema: "mycite.v2.portal.shell.request.v1",
      requested_surface_id: requestedSurfaceId || envelope.surface_id || "system.root",
      portal_scope: cloneRequest(envelope.portal_scope || {}),
      shell_state: cloneRequest(envelope.shell_state || {}),
      transition: cloneRequest(transition || {}),
    };
    var surfacePayload = envelope.surface_payload || {};
    var requestContract = surfacePayload.request_contract || {};
    if (requestContract.tool_state_supported && surfacePayload.tool_state) {
      requestBody.tool_state = cloneRequest(surfacePayload.tool_state || {});
    }
    return loadShell(requestBody);
  }

  // A SURFACE THAT KEEPS HISTORY ENTRIES OF ITS OWN (the Network page's profile open in place)
  // answers them before the shell reloads the surface for one. Asked here, not by a listener
  // of the surface's own: for an event aimed at the window, a browser runs the listeners in
  // the order they were added, capture or not, so a surface's listener ran after this one had
  // already reloaded. The claimant returns true for an entry it answered; one claimant, the
  // surface drawn last, which declines when it is no longer on the page.
  var historyClaim = null;

  function onPopState(event) {
    if (typeof historyClaim === "function") {
      var claimed = false;
      try { claimed = historyClaim(event) === true; } catch (error) { console.warn(error); }
      if (claimed) return;
    }
    var state = event && event.state;
    if (!state) return;
    if (state.kind === "shell" && state.requestBody) {
      loadShell(state.requestBody, { updateHistory: false, replaceHistory: true });
      return;
    }
    if (state.kind === "direct" && state.url) {
      window.location.href = state.url;
    }
  }

  // The shell has no collapsible chrome left to bind. The interface panel went
  // with the tool overlay; the control panel was retired 2026-08-16; and the phone
  // rail DRAWER (with its hamburger, scrim, focus dance and chrome slot) was retired
  // 2026-08-21 when the rail became a permanent bottom bar on phones — layout is
  // wholly CSS now, and the menubar keeps its own chrome at every width. The open page's
  // MENU (2026-11-18) is not that drawer back: it is a native dialog, drawn and bound by
  // the region renderer (renderPageMenu), and nothing here tracks whether it is open.

  window.PortalShellCore = {
    loadShell: loadShell,
    // `claimHistory(fn)`: fn(popstateEvent) is asked first and returns true for an entry the
    // surface answered itself; `claimHistory(null)` withdraws it.
    claimHistory: function (fn) {
      historyClaim = typeof fn === "function" ? fn : null;
    },
    // Which sandbox a CORE tool would open on, exposed as the RESOLUTION rather than one of
    // its inputs — a browser test that read an input passes even with the preference order
    // reverted, which is what let the ERP open on one client's farm from another's instance.
    coreToolSandbox: coreToolSandbox,
    // The instance an operator is looking at, for a surface renderer that has to name a
    // target on the server (the marketplace install). Renderers live in a separate IIFE and
    // reach it only through this facade, and it is deliberately the ACTIVE INSTANCE's own
    // sandbox — not a row's claim, so a table cannot name whose instance a package lands in.
    //
    // NO fallback to menubarToolSandbox, unlike `coreToolSandbox`. There, falling back to
    // the first farm gives a tool somewhere sensible to open. Here it would install a
    // package into a farm because the active instance happens to have no home sandbox —
    // "picking one decides whose books", which is the rule the job and contact write paths
    // already refuse to break. Blank goes to the server and the server says so.
    activeSandbox: function () {
      return activeInstanceSandbox || "";
    },
    loadRuntimeView: loadRuntimeView,
    dispatchTransition: dispatchTransition,
    dispatchToolAction: dispatchToolAction,
    getEnvelope: function () {
      return lastEnvelope;
    },
    // Set one surface_query param and reload, preserving the rest (document, tools,
    // sandbox, lens). Same clone-request+loadShell pattern the menubar tool search uses;
    // reachable from tool renderers (separate IIFE) via this global. It is also how the
    // Compendium's folder shelf switches sandbox, now that the panel's <select> is gone.
    setSurfaceQuery: function (key, value) {
      if (!key) return;
      this.setSurfaceQueries((function (o) { o[key] = value; return o; })({}));
    },
    // SEVERAL keys, ONE load. Leaving the documents gallery for the node a writing is about
    // changes two things at once — which half of the domain surface is showing and which
    // node is selected — and doing that as two calls loads the shell twice, the first time
    // into a state (the gallery with a selection) that is not a state anything renders.
    // A channel's renderer names the query keys it keeps its own state in, each time it
    // draws; leaving the instance drops them with `channel=` (see switchToSandbox).
    declareChannelState: function (keys) {
      (Array.isArray(keys) ? keys : []).forEach(function (k) {
        if (k && typeof k === "string") CHANNEL_STATE[k] = true;
      });
    },
    setSurfaceQueries: function (values) {
      if (!values || typeof values !== "object") return;
      var request = canonicalShellRequestFromEnvelope(lastEnvelope) || lastShellRequest;
      if (!request) return;
      var next = cloneRequest(request);
      next.surface_query =
        next.surface_query && typeof next.surface_query === "object" ? next.surface_query : {};
      Object.keys(values).forEach(function (key) {
        if (key) next.surface_query[key] = values[key];
      });
      loadShell(next).catch(function () {});
    },
    // Open a core tool/channel in the workbench — the rail's own path, exposed for
    // renderers in other IIFEs (e.g. an app hub's "See source" neighbourhood).
    openCoreTool: function (item, sandboxOverride) { openCoreTool(item, sandboxOverride); },
    // Let a client-side tab/sub-tool renderer (the tabbed hub container) record its
    // selection into the request + URL so a reload or bookmark re-opens the same tab.
    // `recordOverlayParam` is the overlay-era name of the same facade; renderers still
    // call it, and stranding them would silently lose tab state.
    // A fresh render of the current surface with `values` set, NOT applied — the tabbed
    // hub's deferred tabs are fetched through it. Resolves to the envelope; rejects with
    // an Error whose message says what failed.
    fetchShellEnvelope: function (values) { return fetchShellEnvelope(values || {}); },
    recordSurfaceParam: function (key, value) { recordSurfaceParam(key, value); },
    recordOverlayParam: function (key, value) { recordSurfaceParam(key, value); },
    // Re-read the current surface after an in-tool write (e.g. Plot Manager
    // create-cluster, viewscope row save) so the new record shows without a manual
    // reload. Tool renderers live in separate IIFEs and reach it only through this
    // facade — omitting it silently no-ops the post-write refresh. The overlay-era
    // name is kept for the same reason as above.
    refreshToolSurface: function (extra) { refreshToolSurface(extra || {}); },
    refetchOverlayPanels: function (extra) { refreshToolSurface(extra || {}); },
    // The panel dispatcher (tool-id renderer, else container renderer), for the
    // workbench tool host in workbench_renderers.
    renderToolPanelBody: function (panel, bodyNode) { renderToolPanelBody(panel, bodyNode); },
    // The ONE sandbox-switch path, reachable from workbench renderers (the profile
    // page's switcher lives there since the rail footer's popover retired, 2026-08-21).
    switchSandbox: function (token, msnId, opts) { switchToSandbox(token, msnId, opts); },
  };
  if (typeof window.__MYCITE_V2_REGISTER_SHELL_MODULE === "function") {
    window.__MYCITE_V2_REGISTER_SHELL_MODULE("shell_core");
  }
  window.__MYCITE_V2_SHOW_FATAL = showFatal;
  window.__MYCITE_V2_SHELL_CORE_LOADED = true;

  // ── The way out of a zoomed page ────────────────────────────────────────────
  // Operator, 2026-08-18: "the greatest failure of a map system like this is if it
  // allows for zoom in and outs but then zooms into the page itself, resulting in the
  // user getting stuck as there isn't a surface to scroll in on the primary viewport."
  //
  // The map refuses the browser's gestures, which handles every case that starts on
  // the map. It cannot handle the ones that do not: an OS accessibility zoom, a pinch
  // that began on the menubar, a browser that ignores `touch-action`. Prevention with
  // no way back is what makes the trap a trap, so this watches the visual viewport and,
  // whenever the page is genuinely scaled, does two things at once:
  //
  //   * hands the browser's gestures BACK to the map (`data-page-zoomed` lifts
  //     `touch-action: none`), so the magnified page can at least be dragged around
  //     instead of pinning the reader to one corner of it;
  //   * shows one control that puts the scale back to 1.
  //
  // The control is pinned to the VISIBLE viewport and held at its drawn size, because
  // a fixed-position element in a pinched page sits in the layout viewport and is
  // exactly as unreachable as everything else.
  function installPageZoomEscape() {
    var vv = window.visualViewport;
    if (!vv) return;                       // no way to observe it, so no claim about it
    var shell = document.querySelector(".ide-shell");
    if (!shell) return;
    var bar = document.createElement("div");
    bar.className = "v2-zoomEscape";
    bar.setAttribute("role", "status");
    bar.innerHTML =
      '<span>The page is zoomed in.</span>' +
      '<button type="button" class="v2-zoomEscape__btn" data-zoom-escape>Reset zoom</button>';
    shell.appendChild(bar);
    function place() {
      // Counter-scale so the control stays the size it was drawn at, and offset so it
      // stays in the corner the reader is actually looking at.
      var s = vv.scale || 1;
      bar.style.transform = "translate(" + vv.offsetLeft + "px," + vv.offsetTop + "px)" +
        " scale(" + (1 / s) + ")";
    }
    function sync() {
      // 1.05, not 1: browsers report tiny scale drift on rotation and on keyboard show.
      var zoomed = (vv.scale || 1) > 1.05;
      if (zoomed) { shell.setAttribute("data-page-zoomed", "1"); place(); }
      else shell.removeAttribute("data-page-zoomed");
    }
    vv.addEventListener("resize", sync);
    vv.addEventListener("scroll", function () {
      if (shell.getAttribute("data-page-zoomed")) place();
    });
    bar.addEventListener("click", function (event) {
      if (!event.target.closest("[data-zoom-escape]")) return;
      window.scrollTo(0, 0);
      // The only lever a page has over its own scale: bounce the viewport meta through
      // a state that forbids scaling and straight back out of it. Safari re-lays out and
      // lands at 1. Restoring it in the same turn matters — leaving `maximum-scale=1`
      // in place would take page zoom away from everyone who needs it, which is a worse
      // trap than the one being escaped.
      var meta = document.querySelector('meta[name="viewport"]');
      if (meta) {
        var was = meta.getAttribute("content");
        meta.setAttribute("content", was + ", maximum-scale=1, user-scalable=no");
        window.setTimeout(function () { meta.setAttribute("content", was); sync(); }, 60);
      }
      window.setTimeout(sync, 200);
    });
    sync();
  }

  // A SOFT KEYBOARD IS NOT A SHORTER VIEWPORT.                      (2026-08-18)
  // `dvh` follows the browser's own chrome and nothing else, so when a keyboard opens
  // the shell keeps its full height and whatever was pinned to the bottom of it — the
  // network sheet's search field, the drawer's instance switcher — goes underneath the
  // keys. The visual viewport is the only thing that reports the loss, so it is
  // published as a length and the two surfaces that sit on the bottom edge subtract it.
  //
  // Not measured in this harness: headless Chromium has no soft keyboard, so the
  // RESPONSE is proven by driving `visualViewport` and the mechanism is reasoned. The
  // reasoning is the spec — `resize` on visualViewport is what a keyboard fires, and it
  // is the same listener the zoom escape above already depends on.
  function installKeyboardInset() {
    var vv = window.visualViewport;
    if (!vv) return;                       // no way to observe it, so no claim about it
    var shell = document.querySelector(".ide-shell");
    if (!shell) return;
    function sync() {
      // A zoomed page shrinks the visual viewport too, and that is NOT a keyboard —
      // subtracting it there would push the sheet up by the magnification. The zoom
      // escape above owns that case; this one stands down for it.
      var scaled = (vv.scale || 1) > 1.05;
      var lost = scaled ? 0
        : Math.round(window.innerHeight - (vv.height + vv.offsetTop));
      // Under 80px is rotation drift, an accessory bar, a URL bar animating — not a
      // keyboard. Lifting the sheet for those would be a surface that twitches.
      var inset = lost >= 80 ? lost : 0;
      shell.style.setProperty("--kb-inset", inset + "px");
      if (inset) shell.setAttribute("data-keyboard", "1");
      else shell.removeAttribute("data-keyboard");
    }
    vv.addEventListener("resize", sync);
    vv.addEventListener("scroll", sync);
    sync();
  }

  // THE HOME-INDICATOR BAND IS COUNTED ONCE.                         (2026-11-17)
  // The phone bar stands off the foot of the page by the band the device keeps for its
  // home indicator (`env(safe-area-inset-bottom)`), which is right when the page's foot
  // is the screen's. The phone app's web view can end ABOVE the band and still report
  // it, and then the band is spent twice: measured on the operator's phone, 38pt of
  // page under the bar (4 + 34) and under that the band itself, 34pt, in the app's own
  // ground.
  //
  // Inside the app there is no browser chrome, so the screen's height against the
  // page's is exactly what the app kept back. When it kept anything a band's size back,
  // the shell says the band is outside the page and the bar stands off the page's foot
  // by its plain margin. A browser is not asked: there the same difference is the
  // address bar and the toolbar, which says nothing about the band. And it retires
  // itself: a build whose web view reaches the screen's foot measures no difference.
  //
  // What is proven in the harness is the RESPONSE: Chromium is handed a band and a page
  // shorter than its screen, under the app's mark and without it. That the app's web
  // view ends above the band is the operator's screenshot; no harness here produces it.
  var APP_USER_AGENT_MARK = "MiCyteApp/";   // what the app appends; the server reads the same
  var FOOT_BAND_MIN_PX = 20;                // the smallest band a device keeps (34 on a phone)
  function installFootBand() {
    if ((window.navigator.userAgent || "").indexOf(APP_USER_AGENT_MARK) === -1) return;
    var shell = document.querySelector(".ide-shell");
    if (!shell || !window.screen) return;
    function sync() {
      // (On its side a phone is wider than the bottom bar's layout reaches: nothing reads
      // this there, so the turned screen's height is not corrected for.)
      var kept = Math.round(window.screen.height - window.innerHeight);
      if (kept >= FOOT_BAND_MIN_PX) shell.setAttribute("data-foot-band", "outside");
      else shell.removeAttribute("data-foot-band");
    }
    window.addEventListener("resize", sync);
    sync();
  }

  setBootState("core_loaded");
  installPageZoomEscape();
  installKeyboardInset();
  installFootBand();
  // Sandbox selection is the Compendium's folder shelf; tool search lives in the
  // menubar and opens the chosen tool in the workbench.
  window.addEventListener("popstate", onPopState);

  // The ONE sandbox-switch path. Both affordances call it: the Compendium's folder
  // shelf (open a sandbox) and the activity bar's instance switcher (pick a portal,
  // which resolves to that instance's home sandbox). Two code paths here would
  // drift, and the divergence would only show as one of them failing to clear
  // stale state.
  function switchToSandbox(token, msnId, opts) {
    if (!token) return;
    opts = opts && typeof opts === "object" ? opts : {};
    var request = canonicalShellRequestFromEnvelope(lastEnvelope) || lastShellRequest;
    if (!request) return;
    var next = cloneRequest(request);
    next.surface_query = next.surface_query && typeof next.surface_query === "object" ? next.surface_query : {};
    next.surface_query.sandbox_filter = token;
    // WHOSE sandbox. `sandbox_filter` alone stopped identifying one when every
    // instance gained its own sandbox named `system`; without this the server has to
    // infer the instance from the name and fails closed, which shows up as an
    // unfiltered rail rather than as an error.
    var msn = msnId != null && String(msnId) ? String(msnId)
      : String(window.__MYCITE_V2_ACTIVE_INSTANCE_MSN || "");
    if (msn) next.surface_query.msn_filter = msn;
    else delete next.surface_query.msn_filter;
    // Switching sandbox always returns the user to Docs mode and clears
    // any selected document/row that belonged to the old sandbox.
    delete next.surface_query.document;
    delete next.surface_query.row;
    delete next.surface_query.mode;
    // Switching sandbox also clears any open tool selection — and the params
    // that belonged to the tool view being left.
    delete next.surface_query.tools;
    delete next.surface_query.tool;
    TOOL_VIEW_PARAMS.forEach(function (k) { delete next.surface_query[k]; });
    // ...and the open CHANNEL, for the same reason as the document and the tool: it
    // belongs to the instance being left. This was missed until 2026-08-27, so
    // switching with a channel card open carried a stale `channel=` into an instance
    // that has no such card — and the panel simply was not there, with nothing on the
    // page saying why. The keys the channel declared as its own state go with it, or
    // they outlive the thing they were about.
    delete next.surface_query.channel;
    Object.keys(CHANNEL_STATE).forEach(function (k) { delete next.surface_query[k]; });
    // ...and `posture` (2026-10-26): whose reading of the channel the operator asked
    // for, which is a fact about the channel being left.
    delete next.surface_query.posture;
    // ...and what the CALLER names as the page it switched from: the profile's Accounts
    // page lands on the chosen instance's profile, not on that instance's Accounts page.
    (Array.isArray(opts.leave) ? opts.leave : []).forEach(function (k) { delete next.surface_query[k]; });
    return loadShell(next).catch(function () {});
  }

  var bootstrapRequest = readBootstrapRequest();
  if (!bootstrapRequest) {
    showFatal("Bootstrap shell request was not embedded into the page.", "bootstrap_missing");
    return;
  }
  bootstrapRequest = hydrateShellRequestToolState(bootstrapRequest);

  loadShell(bootstrapRequest, { replaceHistory: true }).catch(function (err) {
    showFatal(err && err.message ? err.message : "The shell request failed before the runtime returned.", "shell_post_failed");
  });
})();
