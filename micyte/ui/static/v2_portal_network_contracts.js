(function () {
  "use strict";
  // Network P2P — contracts, and the acts that move them.
  //
  // The P2P surface computed each channel's `legal_events` and then the generic
  // renderer dropped everything but `cards` and `notes`, so the operator was shown a
  // list of things that could not be done. This renders the rows and offers exactly the
  // events the TRANSITION TABLE says are legal from the state each contract is in —
  // never a fixed set of buttons, because a button for an illegal move is a button that
  // exists to produce an error.

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text != null) node.textContent = text;
    return node;
  }

  function asText(v) { return v == null ? "" : String(v); }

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

  function post(action, body) {
    return fetch("/portal/api/network/" + action, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      credentials: "same-origin",
      body: JSON.stringify(body || {})
    }).then(function (response) {
      return response.json().then(function (data) {
        if (!response.ok || !data.ok) {
          throw new Error(refusalText(data, "status " + response.status));
        }
        return data;
      });
    });
  }

  function reload(ctx, mount, message) {
    if (message) {
      mount.insertBefore(el("p", "v2-contracts__error", asText(message)), mount.firstChild);
      return;
    }
    if (ctx && typeof ctx.loadShell === "function") {
      ctx.loadShell({ schema: "mycite.v2.portal.shell.request.v1",
                      requested_surface_id: "network.p2p" });
    }
  }

  // What the route SAID happened, never an assumption that it worked. "not sent",
  // "delivered but undecided" and "delivered and settled" are three different
  // outcomes of pressing one button, and an operator has to be able to tell which
  // one they got — a reload alone would show the first and third identically for
  // the seconds before the surface catches up.
  function reportDelivery(ctx, mount, data) {
    var line = data && data.delivery ? asText(data.delivery) : "";
    if (!line) { reload(ctx, mount); return; }
    var className = data.delivered ? "v2-contracts__meta" : "v2-contracts__error";
    mount.insertBefore(el("p", className, line), mount.firstChild);
    if (data.settled) reload(ctx, mount);
  }

  function renderRow(row, ctx, mount) {
    var article = el("article", "v2-contracts__row");
    var head = el("div", "v2-contracts__head");
    head.appendChild(el("strong", "", asText(row.counterparty_msn_id) ||
                                    asText(row.contract_id)));
    head.appendChild(el("span", "v2-contracts__state is-" + asText(row.state),
                        asText(row.state)));
    article.appendChild(head);

    var meta = [asText(row.direction), asText(row.contract_id)];
    if (row.epoch != null && row.has_key) meta.push("key epoch " + asText(row.epoch));
    if (row.needs_rekey) meta.push("key past its period");
    article.appendChild(el("p", "v2-contracts__meta", meta.filter(Boolean).join(" · ")));

    if ((row.resources || []).length) {
      article.appendChild(el("p", "v2-contracts__resources",
                             "grants: " + row.resources.join(", ")));
    }

    var actions = el("div", "v2-contracts__actions");
    (row.legal_events || []).forEach(function (event) {
      // Offered because the TABLE says so, not because this renderer knows the word.
      var button = el("button", "v2-btn", event);
      button.type = "button";
      button.addEventListener("click", function () {
        button.disabled = true;
        post("contract_event", { contract_id: row.contract_id, event: event })
          .then(function () { reload(ctx, mount); })
          .catch(function (err) { button.disabled = false; reload(ctx, mount, err.message); });
      });
      actions.appendChild(button);
    });
    // can_rekey, not merely needs_rekey: a re-key is signed by the REQUESTING side, so
    // on a contract this instance owns there is no key here to sign it with. Offering
    // it there would offer an act that cannot be performed.
    if (row.can_rekey && row.needs_rekey && row.state === "active") {
      var rekey = el("button", "v2-btn", "re-key");
      rekey.type = "button";
      rekey.addEventListener("click", function () {
        rekey.disabled = true;
        post("rekey", { contract_id: row.contract_id })
          .then(function (data) { rekey.disabled = false; reportDelivery(ctx, mount, data); })
          .catch(function (err) { rekey.disabled = false; reload(ctx, mount, err.message); });
      });
      actions.appendChild(rekey);
    }
    if (!actions.children.length) {
      actions.appendChild(el("span", "v2-contracts__meta", "nothing legal from this state"));
    }
    article.appendChild(actions);
    return article;
  }

  function renderRequestForm(payload, ctx, mount) {
    var box = el("section", "v2-contracts__request");
    box.appendChild(el("h3", "", "Request a contract"));
    box.appendChild(el("p", "v2-contracts__meta",
      "Engaged against another instance's contact card. The request is signed with the " +
      "key this instance publishes in its own card, so the receiver can establish who " +
      "is asking before deciding anything. Sending again is how the answer is " +
      "collected once their operator has decided."));

    var peers = payload.requestable || [];
    if (!peers.length) {
      box.appendChild(el("p", "v2-contracts__meta",
        "No other node publishes both a signature and an instance endpoint in its " +
        "contact card yet — so there is nobody a request could be verified by and " +
        "delivered to."));
      return box;
    }
    var row = el("div", "v2-contracts__actions");
    var select = el("select");
    peers.forEach(function (peer) {
      // The endpoint is on the option because pressing Request sends a signed
      // message there, and the operator should see where before they do.
      var option = el("option", "", asText(peer.title) + " · " + asText(peer.endpoint));
      option.value = peer.msn_id;
      select.appendChild(option);
    });
    var resource = el("input");
    resource.type = "text";
    resource.placeholder = "resource (e.g. a sandbox or document name)";
    var send = el("button", "v2-btn", "Request");
    send.type = "button";
    send.addEventListener("click", function () {
      send.disabled = true;
      post("contract_request", { owner_msn: select.value,
                                 resources: resource.value ? [resource.value] : [] })
        .then(function (data) { send.disabled = false; reportDelivery(ctx, mount, data); })
        .catch(function (err) { send.disabled = false; reload(ctx, mount, err.message); });
    });
    row.appendChild(select);
    row.appendChild(resource);
    row.appendChild(send);
    box.appendChild(row);
    return box;
  }

  // THE DISPATCHER'S CALLING CONVENTION, which this renderer never spoke.
  //
  // `renderRegisteredWorkspaceSurface` calls `render(ctx, target, surfacePayload)` and
  // WRITES NOTHING itself — the renderer owns `target`. This one took `(region, ctx)`,
  // touched no target and returned a node the dispatcher discards, so /portal/network/p2p
  // has been showing "Loading deferred renderer module…" forever: the module loads
  // fine, registers fine, exports a callable `render` fine, and paints nothing.
  //
  // The e2e test called it the OLD way and passed — a guard exercising a convention the
  // application does not use cannot fail when the application is broken. It has been
  // re-pointed at the real one.
  //
  // Both arg orders are accepted because the shape is detectable (a ctx has
  // `loadShell`; a region has `surface_payload`) and because getting this wrong is
  // silent: nothing throws, the page just never arrives.
  function render(a, b, c) {
    var ctx = a && typeof a.loadShell === "function" ? a : b;
    var target = b && b.nodeType === 1 ? b : null;
    var payload =
      (c && typeof c === "object" && c) ||
      (a && a.surface_payload) ||
      (ctx && ctx.region && ctx.region.surface_payload) ||
      {};
    var mount = document.createElement("div");
    mount.className = "v2-contracts";

    // The three Network sections name each other here too. This renderer returns a
    // NODE rather than HTML, so the shared renderer's markup is parsed in — the
    // alternative is a fourth hand-written copy of a nav that three surfaces share.
    var shared = window.PortalShellWorkbenchRenderer;
    var navHtml =
      shared && typeof shared.renderSectionNav === "function"
        ? shared.renderSectionNav(payload.section_nav)
        : "";
    if (navHtml) {
      var navHost = document.createElement("div");
      navHost.innerHTML = navHtml;
      while (navHost.firstChild) mount.appendChild(navHost.firstChild);
    }

    mount.appendChild(el("h2", "v2-contracts__title", "Contracts"));
    mount.appendChild(el("p", "v2-contracts__meta",
      "A channel carries traffic only while its contract is ACTIVE. Accepting one " +
      "produces the symmetric key that seals every message through it."));

    var rows = payload.rows || [];
    if (!rows.length) {
      mount.appendChild(el("p", "v2-contracts__meta", "No contracts held or granted."));
    } else {
      rows.forEach(function (row) { mount.appendChild(renderRow(row, ctx, mount)); });
    }
    mount.appendChild(renderRequestForm(payload, ctx, mount));
    (payload.notes || []).forEach(function (note) {
      mount.appendChild(el("p", "v2-contracts__meta", asText(note)));
    });
    // Write into the target when the dispatcher gave us one (replacing its loading
    // placeholder), and still RETURN the node, which is what a caller holding the
    // node-returning shape expects.
    if (target) {
      target.innerHTML = "";
      target.appendChild(mount);
    }
    return mount;
  }

  window.PortalNetworkContractsRenderer = { render: render };

  if (typeof window.__MYCITE_V2_REGISTER_SHELL_MODULE === "function") {
    window.__MYCITE_V2_REGISTER_SHELL_MODULE("network_contracts");
  }
})();
