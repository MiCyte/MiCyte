/* The app bridge (micyte/ui/app_frame.py): both halves of the channel between the shell and an
 * app frame, an <iframe sandbox="allow-scripts"> whose origin is opaque.
 *
 * In a frame document (<html data-mycite-app-frame>) this is the inner half, window.MyCiteApp:
 * an app registers a renderer per container it draws and is handed the panel payload.
 * In the shell it is the outer half, window.PortalAppBridge.mount, loaded on demand as the
 * "app_bridge" shell module when a panel's container belongs to a framed extension.
 *
 * The verbs, and nothing else: frame -> shell "ready", "resize" {height}, "open" {path},
 * "write" {id, path, body}; shell -> frame "payload" {payload}, "written" {id, ok, status,
 * result}. Each side reads only messages whose event.source is the other.
 *
 * A write is made BY THE SHELL, to a write route the extension declares (entry.writes), marked
 * with the extension's id; the host refuses it unless the app is configured for the sandbox,
 * its package declares the action and the person may make it (docs/wiki/84-the-app-frame.md).
 */
(function () {
  "use strict";

  var MAX_HEIGHT = 4000;
  var WRITE_PREFIX = "/portal/api/v2/";
  var APP_HEADER = "X-MyCite-App";

  function inner() {
    var renderers = {};
    var payload = null;

    function post(message) {
      // The parent's origin is not knowable from an opaque frame with no referrer; nothing
      // posted here is more than the frame's own height or a path it asks the shell to open.
      window.parent.postMessage(message, "*");
    }
    function measure() {
      post({ type: "resize", height: Math.ceil(document.documentElement.scrollHeight) });
    }
    function draw() {
      var mount = document.getElementById("app");
      var fn = payload ? renderers[payload.container] : null;
      if (!mount || typeof fn !== "function") return;
      fn(payload, mount);
      measure();
    }

    var pending = {};
    var nextId = 1;

    window.addEventListener("message", function (event) {
      if (event.source !== window.parent) return;
      var data = event.data || {};
      if (data.type === "written") {
        var settle = pending[data.id];
        delete pending[data.id];
        if (settle) settle({ ok: !!data.ok, status: Number(data.status) || 0, result: data.result || {} });
        return;
      }
      if (data.type !== "payload" || !data.payload || typeof data.payload !== "object") return;
      payload = data.payload;
      draw();
    });
    if (typeof ResizeObserver === "function") {
      new ResizeObserver(measure).observe(document.documentElement);
    }
    window.MyCiteApp = {
      register: function (container, fn) {
        renderers[String(container)] = fn;
        draw();
      },
      open: function (path) {
        post({ type: "open", path: String(path || "") });
      },
      // write("viewscope/save_viewscope_row", {sandbox_id: ..., ...}) -> a promise of
      // {ok, status, result}. The shell makes the request; the host decides.
      write: function (path, body) {
        var id = nextId++;
        return new Promise(function (resolve) {
          pending[id] = resolve;
          post({ type: "write", id: id, path: String(path || ""), body: body || {} });
        });
      },
    };
    post({ type: "ready" });
  }

  // A path the shell will open for a frame: one of the shell's own pages on its own origin.
  // Not its API, its static files or another app's frame: "open" moves the person to a page,
  // it never makes a request on their behalf.
  function shellPage(path) {
    var text = String(path || "");
    if (text.charAt(0) !== "/" || text.charAt(1) === "/" || text.indexOf("\\") !== -1) return "";
    var url;
    try { url = new URL(text, window.location.origin); } catch (e) { return ""; }
    if (url.origin !== window.location.origin) return "";
    // Judged as the SERVER will read it, not as it was typed: decoded once, and with no
    // doubled slash (a proxy merges them). Until 2026-12-04 the raw text was tested, and
    // `/portal//api/...` or `/portal/%61pi/...` was a shell page to this and the API to
    // the server. A path that needs either to be a page is not one of the shell's.
    var page;
    try { page = decodeURIComponent(url.pathname); } catch (e) { return ""; }
    if (page !== url.pathname || page.indexOf("//") !== -1) return "";
    if (page !== "/portal" && page.indexOf("/portal/") !== 0) return "";
    if (/^\/portal\/(api|static|app-frame)(\/|$)/i.test(page)) return "";
    return page + url.search + url.hash;
  }

  // The route a frame's write goes to: one the extension declared, under the host's write
  // routes; "" for anything else, which the shell answers without making a request.
  function writeRoute(entry, path) {
    var text = String(path || "");
    var declared = Array.isArray(entry.writes) ? entry.writes : [];
    if (!/^[a-z][a-z0-9_]*\/[a-z][a-z0-9_]*$/.test(text) || declared.indexOf(text) === -1) return "";
    return WRITE_PREFIX + text;
  }

  function write(frame, entry, data) {
    function answer(ok, status, result) {
      if (frame.isConnected && frame.contentWindow) {
        frame.contentWindow.postMessage(
          { type: "written", id: data.id, ok: ok, status: status, result: result }, "*");
      }
    }
    var route = writeRoute(entry, data.path);
    var body = data.body && typeof data.body === "object" && !Array.isArray(data.body) ? data.body : null;
    if (!route || !body) {
      answer(false, 0, { error: "this app does not declare that write" });
      return;
    }
    var headers = { "Content-Type": "application/json", Accept: "application/json" };
    headers[APP_HEADER] = String(entry.extension_id || "");
    fetch(route, { method: "POST", credentials: "same-origin", headers: headers, body: JSON.stringify(body) })
      .then(function (response) {
        return response.json().catch(function () { return {}; }).then(function (result) {
          answer(response.ok && result.ok !== false, response.status, result);
        });
      })
      .catch(function () { answer(false, 0, { error: "the write did not reach the host" }); });
  }

  function mount(bodyNode, entry, payload) {
    var frame = document.createElement("iframe");
    frame.setAttribute("sandbox", "allow-scripts");
    frame.setAttribute("referrerpolicy", "no-referrer");
    frame.setAttribute("title", String(entry.label || entry.extension_id || "App"));
    frame.setAttribute("data-app-frame", String(entry.extension_id || ""));
    frame.className = "v2-app-frame";
    // The frame fills its pane and grows to what the app reports ("resize"); without these it
    // draws at the browser's default 300 x 150 with an inset border.
    frame.style.display = "block";
    frame.style.width = "100%";
    frame.style.height = "160px";
    frame.style.border = "0";

    function onMessage(event) {
      if (!frame.isConnected) {
        window.removeEventListener("message", onMessage);
        return;
      }
      if (event.source !== frame.contentWindow) return;
      var data = event.data || {};
      if (data.type === "ready") {
        frame.contentWindow.postMessage({ type: "payload", payload: payload }, "*");
      } else if (data.type === "resize") {
        var height = Number(data.height);
        if (isFinite(height) && height > 0) {
          frame.style.height = Math.min(Math.ceil(height), MAX_HEIGHT) + "px";
        }
      } else if (data.type === "open") {
        var page = shellPage(data.path);
        if (page) window.location.assign(page);
      } else if (data.type === "write") {
        write(frame, entry, data);
      }
    }

    window.addEventListener("message", onMessage);
    bodyNode.textContent = "";
    bodyNode.appendChild(frame);
    frame.src = String(entry.frame_url || "");
    return {
      frame: frame,
      unmount: function () {
        window.removeEventListener("message", onMessage);
        if (frame.parentNode) frame.parentNode.removeChild(frame);
      },
    };
  }

  if (document.documentElement.hasAttribute("data-mycite-app-frame")) {
    inner();
    return;
  }
  window.PortalAppBridge = { mount: mount, shellPage: shellPage, writeRoute: writeRoute };
  if (typeof window.__MYCITE_V2_REGISTER_SHELL_MODULE === "function") {
    window.__MYCITE_V2_REGISTER_SHELL_MODULE("app_bridge");
  }
})();
