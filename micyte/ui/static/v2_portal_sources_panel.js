(function () {
  "use strict";
  // Sources panel renderer (sources resolver, 2026-08-02).
  //
  // Renders the `sources_panel` container: what this sandbox declares it reads
  // from other sandboxes, whether each pin still matches the document it names,
  // and what it could declare but does not. DEFERRED module — the overlay
  // dispatcher lazy-loads it the first time a sources payload arrives.
  //
  // Every row states its verdict. A pin that is BEHIND its document (`stale` on the
  // wire) is an update on offer — the owner edited the document after this sandbox
  // pinned it — so the row says so and offers to take it; nothing is broken meanwhile
  // (2026-11-20). A missing row offers only removal, because there is nothing to move
  // the pin to and inventing a pin would turn a loud fault quiet.

  var STATUS_LABEL = {
    fresh: "current",
    stale: "update available",
    missing: "missing",
    unverifiable: "unverified"
  };

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text != null) node.textContent = text;
    return node;
  }

  function asText(value) {
    return value == null ? "" : String(value);
  }

  // The REFUSAL, read once. `_error_response` answers `{error: {code, message}}` and a
  // handful of routes answer `{error: "<sentence>"}`, so a reader that uses `data.error`
  // directly shows the words [object Object] for most refusals this portal can produce.
  // Looked up at CALL time, with the unwrap inline as the fallback, so this file does not
  // depend on which script tag loaded first.
  function refusalText(data, fallback) {
    var read = window.__MYCITE_V2_SERVER_REFUSAL;
    if (typeof read === "function") return read(data, fallback);
    var found = (data || {}).detail || (data || {}).error;
    if (found && typeof found === "object") found = found.message || found.detail || found.code;
    return asText(found) || asText(fallback);
  }

  function shortHash(pin) {
    var text = asText(pin).replace(/^sha256:/, "");
    return text ? text.slice(0, 8) + "…" : "—";
  }

  function post(action, body) {
    return fetch("/portal/api/v2/sources/" + action, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      credentials: "same-origin",
      body: JSON.stringify(body)
    }).then(function (response) {
      return response.json().then(function (data) {
        if (!response.ok || !data.ok) {
          throw new Error(refusalText(data, "status " + response.status));
        }
        return data;
      });
    });
  }

  function renderCoverage(payload, node) {
    var coverage = payload.coverage || {};
    var counts = coverage.statuses || {};
    var bits = [];
    bits.push(coverage.declared + " declared");
    Object.keys(counts).forEach(function (key) {
      bits.push(counts[key] + " " + (STATUS_LABEL[key] || key));
    });
    if (coverage.undeclared_available) {
      bits.push(coverage.undeclared_available + " available undeclared");
    }
    node.appendChild(el("p", "v2-sources__coverage", bits.join(" · ")));
    // TWO different things made a manifest "not faithful", and one sentence covered
    // both. A pin that is behind is a notice; a row that names no document, or pins
    // nothing, is the open condition. Each is said as what it is.
    var updates = Number(coverage.updates) || 0;
    var open = (Number(counts.missing) || 0) + (Number(counts.unverifiable) || 0);
    if (updates) {
      var notice = el("p", "v2-sources__notice",
        updates + (updates === 1 ? " source has" : " sources have") +
        " an update available. " +
        (updates === 1 ? "Its owner has edited it" : "Their owners have edited them") +
        " since this sandbox pinned " + (updates === 1 ? "it" : "them") +
        ". Nothing is broken: " + (updates === 1 ? "the pin stays" : "each pin stays") +
        " where it is until you take the update.");
      notice.setAttribute("data-source-updates", String(updates));
      node.appendChild(notice);
    }
    if (open) {
      node.appendChild(el("p", "v2-sources__warn",
        open + (open === 1 ? " row does" : " rows do") + " not describe a document " +
        "that can be checked: the document is gone, or the row pins nothing. " +
        "Nothing here is hidden."));
    }
  }

  function renderRows(payload, node, reload, reread) {
    var rows = payload.rows || [];
    if (!rows.length) {
      node.appendChild(el("p", "v2-sources__empty", payload.manifest_present
        ? "This sandbox holds a manifest that declares nothing."
        : "This sandbox pins no sources, in a manifest or on its tree."));
      return;
    }
    // The rows the notice above is ABOUT come first, in the order they were declared,
    // then the rest in theirs. A reader told "1 source has an update" should not have to
    // look for it below seven that have none.
    rows = rows.filter(function (row) { return !!row.has_update; })
      .concat(rows.filter(function (row) { return !row.has_update; }));
    var table = el("table", "v2-sources__table");
    var head = el("tr");
    ["source", "owner", "kind", "pin", "state", ""].forEach(function (label) {
      head.appendChild(el("th", "", label));
    });
    table.appendChild(el("thead")).appendChild(head);
    var body = el("tbody");
    rows.forEach(function (row) {
      var tr = el("tr", "v2-sources__row is-" + asText(row.status) +
                  (row.has_update ? " has-update" : ""));
      tr.appendChild(el("td", "", row.declared_name));
      tr.appendChild(el("td", "", row.sandbox || "—"));
      tr.appendChild(el("td", "", row.kind || "—"));
      var pin = el("td", "", shortHash(row.recorded_hash));
      pin.title = asText(row.recorded_hash);
      tr.appendChild(pin);
      var state = el("td");
      var chip = el("span", "v2-sources__chip v2-sources__chip--" + asText(row.status),
                    STATUS_LABEL[row.status] || row.status);
      if (row.detail) chip.title = row.detail;
      state.appendChild(chip);
      if (row.detail) state.appendChild(el("p", "v2-sources__detail", row.detail));
      tr.appendChild(state);

      var actions = el("td", "v2-sources__actions");
      if (row.can_repin) {
        // The same write under two names, because it is two different acts to the
        // reader: taking the owner's newer version, or pinning a row that pinned nothing.
        var repin = el("button", "v2-btn", row.has_update ? "Take the update" : "Re-pin");
        repin.type = "button";
        repin.addEventListener("click", function () {
          repin.disabled = true;
          post("repin_source", { sandbox_id: payload.sandbox_id,
                                 declared_name: row.declared_name })
            .then(reread)
            .catch(function (err) { repin.disabled = false; reload(err.message); });
        });
        actions.appendChild(repin);
      }
      var remove = el("button", "v2-btn v2-btn--quiet", "Remove");
      remove.type = "button";
      remove.addEventListener("click", function () {
        remove.disabled = true;
        post("remove_source", { sandbox_id: payload.sandbox_id,
                                declared_name: row.declared_name })
          .then(reread)
          .catch(function (err) { remove.disabled = false; reload(err.message); });
      });
      actions.appendChild(remove);
      tr.appendChild(actions);
      body.appendChild(tr);
    });
    table.appendChild(body);
    node.appendChild(table);
  }

  function renderUndeclared(payload, node, reload, reread) {
    var undeclared = payload.undeclared || [];
    if (!undeclared.length) return;
    var wrap = el("details", "v2-sources__undeclared");
    wrap.appendChild(el("summary", "",
      undeclared.length + " document" + (undeclared.length === 1 ? "" : "s") +
      " available but not declared"));
    wrap.appendChild(el("p", "v2-sources__detail",
      "Held by a sandbox this manifest already references. Declaring one pins it as " +
      "it stands now; until then this sandbox cannot read it through the manifest."));
    var list = el("div", "v2-sources__addList");
    undeclared.forEach(function (name) {
      var button = el("button", "v2-btn v2-btn--quiet", name);
      button.type = "button";
      button.addEventListener("click", function () {
        button.disabled = true;
        post("add_source", { sandbox_id: payload.sandbox_id, declared_name: name })
          .then(reread)
          .catch(function (err) { button.disabled = false; reload(err.message); });
      });
      list.appendChild(button);
    });
    wrap.appendChild(list);
    node.appendChild(wrap);
  }

  function renderSourcesPanel(payload, bodyNode) {
    if (!bodyNode) return;
    payload = payload || {};
    bodyNode.innerHTML = "";
    if (payload.notice) {
      bodyNode.appendChild(el("p", "v2-sources__empty", asText(payload.notice)));
      return;
    }
    if (payload.error) {
      bodyNode.appendChild(el("p", "ide-visualizationPanel__error", asText(payload.error)));
      return;
    }

    // A write that SUCCEEDED. The promise hands its answer to whatever follows it, and
    // `reload` reads its one argument as a refusal to show — so `.then(reload)` printed
    // the server's "ok" as the words [object Object] over a panel it then never re-read.
    // Every write in this panel did that until 2026-11-20; a browser pressing the button
    // is what found it.
    function reread() { reload(); }

    function reload(message) {
      if (message) {
        // A refused write leaves the panel exactly as it was and says why: re-reading
        // would replace the reason with a view that looks like nothing happened.
        var note = el("p", "ide-visualizationPanel__error", asText(message));
        bodyNode.insertBefore(note, bodyNode.firstChild);
        return;
      }
      // Re-read through the shell rather than patching the DOM, so the verdicts come
      // from the store rather than from what this page assumed it wrote.
      if (window.PortalShellCore &&
          typeof window.PortalShellCore.refetchOverlayPanels === "function") {
        window.PortalShellCore.refetchOverlayPanels({});
      }
    }

    var root = el("div", "v2-sources");
    var head = el("header", "v2-sources__head");
    head.appendChild(el("h2", "v2-sources__title",
      "Sources of " + asText(payload.sandbox_id)));
    head.appendChild(el("p", "v2-sources__summary",
      "What this sandbox declares it reads from other sandboxes. A sandbox reads " +
      "another's document only by declaring it here."));
    root.appendChild(head);
    renderCoverage(payload, root);
    renderRows(payload, root, reload, reread);
    renderUndeclared(payload, root, reload, reread);
    if (payload.manifest_document_id) {
      root.appendChild(el("p", "v2-sources__detail",
        payload.manifest_document + " · " + payload.manifest_document_id));
    }
    bodyNode.appendChild(root);
  }

  window.__MYCITE_V2_CONTAINER_RENDERERS = window.__MYCITE_V2_CONTAINER_RENDERERS || {};
  window.__MYCITE_V2_CONTAINER_RENDERERS["sources_panel"] = renderSourcesPanel;

  window.PortalSourcesRenderers = {
    render: renderSourcesPanel
  };

  if (typeof window.__MYCITE_V2_REGISTER_SHELL_MODULE === "function") {
    window.__MYCITE_V2_REGISTER_SHELL_MODULE("sources_renderers");
  }
})();
