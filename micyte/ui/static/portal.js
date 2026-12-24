/* MiCyte Portal JS
 * - Theme selector
 * - Local tab switching for page-internal panels
 * - Alias sidebar filter
 * - Workbench + Interface Panel shell splitters
 */

(function () {
  function qs(sel, root) { return (root || document).querySelector(sel); }
  function qsa(sel, root) { return Array.from((root || document).querySelectorAll(sel)); }

  // ===== A client door refuses the operator's writes in place (2026-11-14) =====
  // A base account's dashboard is the portal's own pages, and a tool on them still names
  // its writes and side reads under /portal/api/, which no client door proxies: the press
  // answered a 404 page that every renderer reported as a broken tool. The door has no
  // such route for a client to reach, so the page answers for it -- a refusal in the shape
  // the renderers already read (`error.message`), and one notice saying what is true.
  // A host's own client doors are outside /portal/api/ and pass untouched.
  (function guardClientWrites() {
    var body = document.body;
    if (!body || !body.classList.contains("v2-client-shell") || !window.fetch) return;
    // Reads as well as writes go there (Sources, a CSV export), so the notice names neither.
    var MESSAGE = "This isn't available from your dashboard yet.";
    var realFetch = window.fetch.bind(window);
    var noticeTimer = null;
    function notice() {
      var el = document.getElementById("v2-client-readonly-notice");
      if (!el) {
        el = document.createElement("div");
        el.id = "v2-client-readonly-notice";
        el.className = "v2-clientNotice";
        el.setAttribute("role", "status");
        body.appendChild(el);
      }
      el.textContent = MESSAGE;
      el.hidden = false;
      clearTimeout(noticeTimer);
      noticeTimer = setTimeout(function () { el.hidden = true; }, 4000);
    }
    // EXCEPT THE CRM (operator, 2026-11-30: "Open for every account"). Booking work,
    // keeping contacts and recording knocks have a client spelling of their own, which
    // writes the signed-in account's OWN instance and nothing in the shared directory
    // (the host's client write door). The body is sent unchanged; the door replaces the instance.
    // WHERE that door is, is the host's to say: the page carries it (`data-client-write-base`),
    // and until 2026-12-04 one host's address was written here, in a shell published to
    // every host. A host that names none has no such door, and these are refused like the rest.
    // AND AN APP'S OWN WRITES (2026-12-19): the three record writes the shell makes for an
    // app the account put on its instance (`app/<action>`, micyte/engine/apps.py), sent on
    // with the mark that names the app. The door judges the app, then the account.
    var CRM_WRITE = /^\/portal\/api\/v2\/(jobs|contacts|canvass|app)\/([A-Za-z0-9_]+)$/;
    var CLIENT_WRITE_BASE = body.getAttribute("data-client-write-base") || "";
    if (!/^\/(?!\/)[A-Za-z0-9_\/.-]*\/$/.test(CLIENT_WRITE_BASE)) CLIENT_WRITE_BASE = "";
    window.fetch = function (input, init) {
      var url = typeof input === "string" ? input : (input && input.url) || "";
      var path = "";
      var search = "";
      try {
        var parsed = new URL(url, window.location.href);
        path = parsed.pathname;
        search = parsed.search;
      } catch (e) { path = ""; }
      var crm = CLIENT_WRITE_BASE ? CRM_WRITE.exec(path) : null;
      if (crm && typeof input === "string") {
        return realFetch(CLIENT_WRITE_BASE + crm[1] + "/" + crm[2] + search, init);
      }
      if (path.indexOf("/portal/api/") === 0) {
        notice();
        var refusal = JSON.stringify({
          ok: false, message: MESSAGE,
          error: { code: "not_on_this_door", message: MESSAGE },
        });
        return Promise.resolve(new Response(refusal, {
          status: 403, headers: { "Content-Type": "application/json" },
        }));
      }
      return realFetch(input, init);
    };
  })();

  // ===== Portal icon-leaflet registry (single source of truth) =====
  // Every portal UI icon is referenced through iconImg(name) / window.__MYCITE_ICONS,
  // mapping a LOGICAL name -> the mycite-ui leaflet token. A leaflet RENAME therefore
  // touches only this map (scripts/portal_icon_manifest.py automates the file rename +
  // this edit), mirroring the website asset manifests. Icons are nginx-served from
  // /assets/icons/ in prod; the portal also serves them (app.py) so :6101 works.
  // A client door names its own icon address on <body> (`CLIENT_ICON_BASE`): micyte.com
  // serves its own /assets/, so the shared pool's path is a 404 there.
  const ICON_LEAFLET_PREFIX = ((document.body && document.body.dataset.iconBase) || "/assets/icons/") +
    "0000-00-00.artifact-icon.mycite-ui.";
  const MC_ICONS = {
    up: "up",
    down: "down",
    info: "info",
    exit: "exit",
    edit: "edit",
    add: "add",
    kebab: "kebab",
    // The verbs a client's dashboard button can carry (2026-10-07): one leaflet each,
    // named for what the button DOES, so a payload says `icon: "mail"` and never a path.
    mail: "mail",
    webpage: "webpage",
    archive: "archive",
    trash: "trash",
    complete: "complete",
    profile: "profile",
    gallery: "gallery",
    reload: "reload",
    link: "link",
    right: "right",
    search: "search",
    // THE CRM'S TABS (2026-11-30, the operator: "I want the tabs to have designed glyphs").
    // A tab names its glyph in the payload (`quiar.TAB_GLYPHS`); one leaflet per tab.
    crm_home: "crm_home",
    crm_jobs: "crm_jobs",
    crm_contacts: "crm_contacts",
    crm_canvass: "crm_canvass",
    crm_domain: "crm_domain",
  };
  function iconUrl(name) {
    const leaf = MC_ICONS[name];
    return leaf ? ICON_LEAFLET_PREFIX + leaf + ".svg" : "";
  }
  // Emit a CSS-mask span (not <img>) so the leaflet inherits currentColor and themes
  // across paper/forest/ocean/midnight; the /assets/icons/ portal route prevents the 404
  // case that a mask renders poorly. opts.cls adds classes; opts.alt sets an accessible label.
  function iconImg(name, opts) {
    const o = opts || {};
    const url = iconUrl(name);
    if (!url) return "";
    const cls = "mc-icon" + (o.cls ? " " + o.cls : "");
    const label = o.alt != null ? String(o.alt) : "";
    const aria = label
      ? ' role="img" aria-label="' + label.replace(/"/g, "&quot;") + '"'
      : ' aria-hidden="true"';
    return '<span class="' + cls + '" style="--mc-icon-url:url(\'' + url + '\')"' + aria + "></span>";
  }
  window.__MYCITE_ICONS = MC_ICONS;
  window.iconUrl = iconUrl;
  window.iconImg = iconImg;

  // THE THEMES ARE THE STORE'S (2026-11-25): each one a document of the theme library
  // (`micyte.ui.themes`), handed to the page as `#v2-portal-themes`. A theme is the colours
  // it sets, so applying one sets those custom properties on BODY — where the stylesheet's
  // derived tokens (`--ide-panel-bg`, `--pdg-*`, `--atlas-*`) re-resolve — and nothing
  // else. The ground is the stylesheet's `:root`, which a page has with no theme at all;
  // `paper` is its name. A store with no library offers no select and draws the ground.
  const THEME_ID = /^[a-z0-9]+$/;
  const THEME_TOKEN = /^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$/;
  const THEME_COLOUR = /^#[0-9a-f]{6}$/;

  function readThemeLibrary() {
    let data = null;
    try {
      const node = document.getElementById("v2-portal-themes");
      data = node ? JSON.parse(node.textContent || "{}") : null;
    } catch (_) {
      data = null;
    }
    const listed = data && Array.isArray(data.themes) ? data.themes : [];
    // Each colour is checked before it reaches a stylesheet: a name a property can take, a
    // value in the one spelling the codec writes. A theme with any other is not offered.
    return listed.filter(theme => {
      if (!theme || !THEME_ID.test(String(theme.id || ""))) return false;
      const tokens = theme.tokens && typeof theme.tokens === "object" ? theme.tokens : null;
      return !!tokens && Object.keys(tokens).every(
        name => THEME_TOKEN.test(name) && THEME_COLOUR.test(String(tokens[name])));
    }).map(theme => ({ id: theme.id, label: String(theme.title || theme.id), tokens: theme.tokens }));
  }

  // The person's own choice (2026-11-25): the theme their instance's settings document
  // chose (`chosen`), and the path a new choice is saved through (`door`, empty where this
  // page can keep a choice only in this browser). The browser's copy is a cache of it.
  function readThemeChoice() {
    let data = null;
    try {
      const node = document.getElementById("v2-portal-themes");
      data = node ? JSON.parse(node.textContent || "{}") : null;
    } catch (_) {
      data = null;
    }
    const door = String((data && data.door) || "");
    return {
      chosen: String((data && data.chosen) || ""),
      door: door.charAt(0) === "/" && door.charAt(1) !== "/" ? door : ""
    };
  }
  const THEME_CHOICE = readThemeChoice();

  function saveThemeChoice(themeId) {
    if (!THEME_CHOICE.door || themeId === THEME_CHOICE.chosen) return;
    fetch(THEME_CHOICE.door, {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ theme: themeId })
    }).then(response => {
      if (response.ok) {
        THEME_CHOICE.chosen = themeId;
      } else {
        // The page keeps drawing it and this browser keeps it; the instance does not.
        console.warn("the theme choice was not saved to this account:", response.status);
      }
    }).catch(() => console.warn("the theme choice was not saved to this account"));
  }

  const THEME_STANDARD = {
    // The ground's name: what an unknown stored id or an unnamed page lands on.
    defaultTheme: "paper",
    themes: readThemeLibrary(),
    find(themeId) {
      return this.themes.find(t => t.id === themeId) || null;
    },
    sanitize(themeId) {
      const token = String(themeId || "").trim().toLowerCase();
      return this.find(token) ? token : this.defaultTheme;
    }
  };

  const PORTAL_THEME_STORAGE_KEY = "mycite.theme.portal.default";
  const WORKBENCH_OPEN_KEY = "mycite.layout.workbench.open";
  let appliedThemeTokens = [];

  // SECONDARY TEXT IS HELD TO 4.5:1 (2026-12-06, the design handoff: the grey of every
  // secondary line "reads at about 3:1 on the page color"). A theme is a document somebody
  // wrote, and nothing stops one from naming an ink2 too faint to read on its own panel. So
  // where a theme is APPLIED, an ink2 under 4.5:1 against the theme's panel (paper2, the
  // lighter-contrast of its two grounds for every seeded theme) is drawn a step nearer the
  // theme's ink, the fewest 2% steps that reach it. A theme that already reads is untouched,
  // and so is one whose colours are not six-digit hex (nothing here can measure it).
  const HEX6 = /^#[0-9a-f]{6}$/i;
  function channels(hex) {
    return [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16));
  }
  function luminance(hex) {
    const [r, g, b] = channels(hex).map(v => {
      const c = v / 255;
      return c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
    });
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  }
  function contrast(a, b) {
    const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
    return (hi + 0.05) / (lo + 0.05);
  }
  function mixed(a, b, share) {
    const [x, y] = [channels(a), channels(b)];
    return "#" + x.map((v, i) => Math.round(v * share + y[i] * (1 - share))
      .toString(16).padStart(2, "0")).join("");
  }
  const READS_AT = 4.5;
  function legible(tokens) {
    const faint = tokens.ink2, ink = tokens.ink, ground = tokens.paper2 || tokens.paper;
    if (![faint, ink, ground].every(v => HEX6.test(String(v || "")))) return tokens;
    if (contrast(faint, ground) >= READS_AT) return tokens;
    for (let step = 1; step <= 50; step += 1) {
      const nearer = mixed(ink, faint, step / 50);
      if (contrast(nearer, ground) >= READS_AT) return Object.assign({}, tokens, { ink2: nearer });
    }
    return Object.assign({}, tokens, { ink2: ink });
  }

  function applyTheme(themeId) {
    const safe = THEME_STANDARD.sanitize(themeId);
    const style = document.body.style;
    appliedThemeTokens.forEach(name => style.removeProperty(`--${name}`));
    appliedThemeTokens = [];
    const theme = THEME_STANDARD.find(safe);
    if (theme) {
      const tokens = legible(theme.tokens);
      Object.keys(tokens).forEach(name => {
        style.setProperty(`--${name}`, tokens[name]);
        appliedThemeTokens.push(name);
      });
    }
    document.body.setAttribute("data-theme", safe);
    qsa("[data-current-theme]").forEach(node => { node.textContent = safe; });
    return safe;
  }
  // The one way another script, or a test, puts a theme on the page.
  window.MyCiteTheme = {
    apply: applyTheme,
    legible: legible,
    ids: () => THEME_STANDARD.themes.map(t => t.id)
  };

  function withThemeParam(rawUrl, themeId) {
    if (!rawUrl) return rawUrl;
    try {
      const u = new URL(rawUrl, window.location.origin);
      u.searchParams.set("theme", themeId);
      return u.toString();
    } catch (_) {
      return rawUrl;
    }
  }

  function persistTheme(storageKey, themeId) {
    try { window.localStorage.setItem(storageKey, themeId); } catch (_) {}
  }

  function getStoredValue(storageKey) {
    try { return window.localStorage.getItem(storageKey) || ""; } catch (_) { return ""; }
  }

  function detectPreferredTheme(storageKey) {
    try {
      const urlTheme = new URL(window.location.href).searchParams.get("theme") || "";
      if (urlTheme) return THEME_STANDARD.sanitize(urlTheme);
    } catch (_) {}
    // The instance's own choice first: this browser's copy is only a cache of it, kept for
    // a page that offers no door (the local host, a client without the grant).
    if (THEME_CHOICE.chosen && THEME_STANDARD.find(THEME_CHOICE.chosen)) return THEME_CHOICE.chosen;
    const stored = getStoredValue(storageKey);
    // A PAGE may name its own default (body[data-default-theme]) — every shell names
    // paper today (operator, 2026-10-26) — and a person's stored choice still wins.
    const pageDefault = (document.body && document.body.dataset && document.body.dataset.defaultTheme) || "";
    return THEME_STANDARD.sanitize(stored || pageDefault || THEME_STANDARD.defaultTheme);
  }

  function syncThemedIframes(themeId) {
    qsa("[data-themed-iframe]").forEach(frame => {
      const src = frame.getAttribute("src") || "";
      if (!src) return;
      const themedSrc = withThemeParam(src, themeId);
      if (themedSrc && themedSrc !== src) {
        frame.setAttribute("src", themedSrc);
      }
    });
  }

  function initThemeSelector() {
    const pickers = qsa("[data-theme-selector]");
    // Nothing to choose between: the select stands down rather than offering an empty list.
    if (!THEME_STANDARD.themes.length) {
      pickers.forEach(picker => {
        const control = picker.closest("[data-theme-control]") || picker;
        control.hidden = true;
      });
    }
    if (!pickers.length) {
      applyTheme(detectPreferredTheme(PORTAL_THEME_STORAGE_KEY));
      return;
    }

    function ensureOptions(picker) {
      if (picker.options.length) return;
      THEME_STANDARD.themes.forEach(t => {
        const opt = document.createElement("option");
        opt.value = t.id;
        opt.textContent = t.label;
        picker.appendChild(opt);
      });
    }

    function storageKeyForPicker(picker) {
      const scope = picker.getAttribute("data-theme-scope") || "portal";
      const orgId = picker.getAttribute("data-org-msn-id") || "default";
      return scope === "portal" ? PORTAL_THEME_STORAGE_KEY : `mycite.theme.${scope}.${orgId}`;
    }

    function syncThemeSelectors(themeId) {
      pickers.forEach(picker => {
        ensureOptions(picker);
        picker.value = themeId;
      });
    }

    pickers.forEach(ensureOptions);
    const initial = detectPreferredTheme(storageKeyForPicker(pickers[0]));
    const applied = applyTheme(initial);
    syncThemeSelectors(applied);
    syncThemedIframes(applied);

    pickers.forEach(picker => {
      if (picker.getAttribute("data-theme-init-bound") === "true") return;
      picker.setAttribute("data-theme-init-bound", "true");
      picker.addEventListener("change", () => {
        const next = applyTheme(picker.value);
        syncThemeSelectors(next);
        persistTheme(storageKeyForPicker(picker), next);
        persistTheme(PORTAL_THEME_STORAGE_KEY, next);
        saveThemeChoice(next);
        syncThemedIframes(next);
      });
    });
  }

  function initAliasSearch() {
    const search = qs("#aliasSearch");
    const list = qs("#aliasList");
    if (!search || !list) return;

    const items = qsa(".navcol__item", list);
    search.addEventListener("input", () => {
      const query = (search.value || "").trim().toLowerCase();
      items.forEach(li => {
        const title = qs(".navcol__linkTitle", li);
        const text = (title && title.textContent) || "";
        li.style.display = text.toLowerCase().includes(query) ? "" : "none";
      });
    });
  }

  function initWorkbenchLayout() {
    const shell = qs(".ide-shell");
    const workbench = qs(".ide-workbench");
    const ideBody = qs(".ide-body");
    if (!shell || !workbench) return null;
    const shellDriverV2 = document.body && document.body.getAttribute("data-portal-shell-driver") === "v2-composition";

    function clamp(value, min, max) {
      const n = Number(value);
      if (!Number.isFinite(n)) return min;
      return Math.min(max, Math.max(min, n));
    }

    function readShellPxVar(name, fallback) {
      const raw = getComputedStyle(shell).getPropertyValue(name);
      const value = parseInt(raw, 10);
      return Number.isFinite(value) ? value : fallback;
    }

    function hasSystemWorkbench() {
      return !!qs(".system-center-workspace");
    }

    function currentShellComposition() {
      return (shell.getAttribute("data-shell-composition") || "").trim().toLowerCase() === "tool" ? "tool" : "system";
    }

    function browserRouteKey() {
      return `${window.location.pathname || ""}${window.location.search || ""}`;
    }

    function routeKeyFromValue(value) {
      const raw = String(value || "").trim();
      if (!raw) return browserRouteKey();
      try {
        const url = new URL(raw, window.location.origin);
        return `${url.pathname || ""}${url.search || ""}`;
      } catch (_) {
        return raw.startsWith("/") ? raw : browserRouteKey();
      }
    }

    function currentRouteKey(options) {
      const opts = options || {};
      return routeKeyFromValue(opts.routeKey);
    }

    function currentLayoutPolicy() {
      return { minWorkbenchWidth: hasSystemWorkbench() ? 920 : 720 };
    }

    function workbenchIsOpen() {
      return shell.getAttribute("data-workbench-collapsed") !== "true";
    }

    function applyWorkbenchVisibility(isOpen) {
      shell.setAttribute("data-workbench-collapsed", isOpen ? "false" : "true");
      workbench.setAttribute("data-foreground-visible", isOpen ? "true" : "false");
      workbench.setAttribute("aria-hidden", isOpen ? "false" : "true");
      workbench.style.display = isOpen ? "" : "none";
    }

    function rebalanceWorkbench() {
      if (!ideBody || window.matchMedia("(max-width: 960px)").matches) return;
      const composition = currentShellComposition();
      const policy = currentLayoutPolicy();
      const workbenchOpen = workbenchIsOpen();
      shell.classList.toggle("ide-shell--system-workbench", composition === "system" && hasSystemWorkbench());
      shell.classList.toggle("ide-shell--tool-composition", composition === "tool");
      const bodyWidth = ideBody.clientWidth || window.innerWidth || 0;
      if (!bodyWidth || !workbenchOpen) {
        shell.classList.remove("ide-shell--workbench-tight");
        return;
      }

      // The workbench is everything to the right of the rail: the control panel
      // that used to sit between them was retired 2026-08-16, so there is nothing
      // left to squeeze when the workbench is tight — only a class to say so.
      const activityWidth = readShellPxVar("--ide-activity-w", 72);
      const workbenchWidth = bodyWidth - activityWidth;
      shell.classList.toggle("ide-shell--workbench-tight", workbenchWidth < policy.minWorkbenchWidth);
    }

    // No collapsible region remains, so no toggle button does either.
    function syncShellToggleButtons() {}

    function setWorkbenchOpen(open, persist) {
      // The workbench is the only primary surface now (the interface-panel sidebar was
      // removed), so it is always visible regardless of the requested state.
      applyWorkbenchVisibility(true);
      syncShellToggleButtons();
      if (persist) {
        try { window.localStorage.setItem(WORKBENCH_OPEN_KEY, "1"); } catch (_) {}
      }
      rebalanceWorkbench();
      return true;
    }

    // Pinned by test_client_boot_prefers_server_shell_posture_on_first_v2_hydration as the
    // first-v2-hydration marker (currently inert, but the wiring is a contract).
    let firstV2ShellCompositionApplied = false;

    function applyShellPostureFromDom(options) {
      const opts = options || {};
      const routeKey = currentRouteKey(opts);
      const fromShellComposition = opts.fromShellComposition === true;
      // The workbench is the only region with content, and it is always visible.
      applyWorkbenchVisibility(true);
      syncShellToggleButtons({ routeKey: routeKey });
      rebalanceWorkbench();
      if (fromShellComposition) {
        firstV2ShellCompositionApplied = true;
      }
    }

    function setShellComposition(mode, options) {
      const routeKey = currentRouteKey(options);
      const composition = String(mode || "").trim().toLowerCase() === "tool" ? "tool" : "system";
      shell.setAttribute("data-shell-composition", composition);
      if (!shell.getAttribute("data-foreground-shell-region")) {
        shell.setAttribute("data-foreground-shell-region", "center-workbench");
      }
      if (!workbench.getAttribute("data-foreground-visible")) {
        workbench.setAttribute("data-foreground-visible", workbenchIsOpen() ? "true" : "false");
      }
      workbench.setAttribute("aria-hidden", workbenchIsOpen() ? "false" : "true");
      document.dispatchEvent(new CustomEvent("mycite:shell:composition-changed", { detail: { composition } }));
      syncShellToggleButtons({ routeKey: routeKey });
      rebalanceWorkbench();
    }

    if (shellDriverV2) {
      applyShellPostureFromDom({ useStoredWorkbenchPreference: false });
    } else {
      setWorkbenchOpen(true, false);
    }
    setShellComposition(currentShellComposition());
    rebalanceWorkbench();

    // No splitter and no shell-toggle buttons: with the control panel retired the
    // shell has one resizable boundary fewer than it has regions to resize.

    window.addEventListener("resize", rebalanceWorkbench);

    return {
      setWorkbenchOpen,
      setShellComposition,
      syncFromDom: applyShellPostureFromDom,
      rebalanceWorkbench,
    };
  }

  const layoutApi = initWorkbenchLayout();
  window.PortalShell = layoutApi
    ? {
        setWorkbenchOpen: (open, persist) => layoutApi.setWorkbenchOpen(!!open, persist !== false),
        setShellComposition: (mode, options) => layoutApi.setShellComposition(mode, options),
        syncFromDom: (options) => layoutApi.syncFromDom && layoutApi.syncFromDom(options),
        rebalanceWorkbench: () => layoutApi.rebalanceWorkbench && layoutApi.rebalanceWorkbench(),
      }
    : null;
  initThemeSelector();
  initAliasSearch();
})();
