/**
 * Shared tool-surface adapter for one-shell renderers.
 * Normalizes direct-query request building plus common loading/error/empty
 * wrapper states so generic and specialized tool paths stay aligned.
 */
(function () {
  function escapeHtml(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function asList(value) {
    return Array.isArray(value) ? value.slice() : [];
  }

  function asObject(value) {
    return value && typeof value === "object" && !Array.isArray(value) ? value : {};
  }

  function asText(value) {
    return String(value == null ? "" : value).trim();
  }

  function collectWarnings(region, surfacePayload) {
    var warnings = [];
    [
      asList(region && region.warnings),
      asList(surfacePayload && surfacePayload.warnings),
      asList(asObject(surfacePayload && surfacePayload.workspace).warnings),
      asList(asObject(surfacePayload && surfacePayload.source_evidence).warnings),
      asList(asObject(region && region.interface_body).warnings),
    ].forEach(function (items) {
      items.forEach(function (item) {
        var token = asText(item);
        if (token && warnings.indexOf(token) === -1) warnings.push(token);
      });
    });
    return warnings;
  }

  function resolveReadiness(region, surfacePayload) {
    var candidates = [
      asObject(surfacePayload && surfacePayload.readiness),
      asObject(asObject(surfacePayload && surfacePayload.source_evidence).readiness),
      asObject(asObject(surfacePayload && surfacePayload.workspace).readiness),
      asObject(asObject(region && region.interface_body).readiness),
    ];
    for (var index = 0; index < candidates.length; index += 1) {
      var readiness = candidates[index];
      if (asText(readiness.state) || asText(readiness.message)) {
        return readiness;
      }
    }
    return {};
  }

  function resolveToolId(region, surfacePayload) {
    return (
      asText(surfacePayload && surfacePayload.tool_id) ||
      asText(asObject(surfacePayload && surfacePayload.tool_state).tool_id) ||
      asText(asObject(asObject(surfacePayload && surfacePayload.source_evidence).tool_spec).tool_id) ||
      asText(region && region.tool_id)
    );
  }

  function resolveRegionFamilyContract(region) {
    return asObject(region && region.family_contract);
  }

  function resolveRegionFamily(region) {
    return asText(resolveRegionFamilyContract(region).family);
  }

  function resolveSurfacePayloadKind(region, surfacePayload) {
    var familyContract = resolveRegionFamilyContract(region);
    return asText(familyContract.surface_payload_kind) || asText(surfacePayload && surfacePayload.kind);
  }

  function resolveRegionSurfaceId(region, surfacePayload) {
    var familyContract = resolveRegionFamilyContract(region);
    return (
      asText(familyContract.surface_id) ||
      asText(surfacePayload && surfacePayload.surface_id) ||
      asText(region && region.surface_id)
    );
  }

  function hasSecondaryEvidencePayload(surfacePayload) {
    var payload = asObject(surfacePayload);
    return (
      Object.keys(asObject(payload.source_evidence)).length > 0 ||
      Object.keys(asObject(payload.diagnostic_summary)).length > 0 ||
      Object.keys(asObject(payload.webapps_summary)).length > 0
    );
  }

  function resolveDirectivePanelMode(region) {
    var family = resolveRegionFamily(region);
    var kind = asText(region && region.kind);

    // Unified directive panel is the canonical mode for all migrated surfaces.
    if (kind === "unified_directive_panel") {
      return "unified_directive_panel";
    }

    if (family === "directive_panel") {
      if (kind === "focus_selection_panel") return "focus_selection_panel";
      return "sections_panel";
    }
    if (kind === "focus_selection_panel") return "focus_selection_panel";
    return "sections_panel";
  }

  function resolveReflectiveWorkspaceModuleSpec(region, surfacePayload) {
    var surfaceId = resolveRegionSurfaceId(region, surfacePayload);
    var moduleSpecs = {
      "system.root": {
        moduleId: "system_workspace",
        globalName: "PortalSystemWorkspaceRenderer",
        label: "system workspace",
      },
      // `network.root` had an entry here until 2026-08-17, pointing at the system-log
      // workspace. The root is the MAP now, drawn by the startup bundle and dispatched
      // on `surface_payload.kind` before this table is consulted, so an entry would
      // load a deferred module for a surface that never asks for it. The module itself
      // stays: the log rows it renders are what the inbox's per-contract history will
      // be built from, and deleting the renderer before that lands would be deleting
      // the thing the next phase needs.
      "network.browser": {
        moduleId: "network_browser",
        globalName: "PortalNetworkBrowserRenderer",
        label: "msn browser",
      },
      // P2P renders contracts and the events the transition table says are legal from
      // each one's state. The generic surface renderer drops everything but cards and
      // notes, so on that path the operator saw states with no way to move them.
      "network.p2p": {
        moduleId: "network_contracts",
        globalName: "PortalNetworkContractsRenderer",
        label: "contracts",
      },
      // Phase 3e deleted v2_portal_cts_gis_workspace.js + v2_portal_fnd_csm_
      // workspace.js. The CTS-GIS surface now renders through the generic
      // workbench path (renderGenericSurface); FND-CSM is fully retired and
      // its route 302-redirects in app.py. Adding moduleSpec entries here
      // for deleted modules makes resolveReflectiveWorkspaceMode return
      // "registered_workspace", which then surfaces a "module unavailable"
      // error card — see commit 9abb4d2 for the parallel shell_core fix.
    };

    return moduleSpecs[surfaceId] || {};
  }

  function resolveReflectiveWorkspaceMode(region, surfacePayload) {
    var family = resolveRegionFamily(region);
    var surfaceId = resolveRegionSurfaceId(region, surfacePayload);
    var moduleSpec = resolveReflectiveWorkspaceModuleSpec(region, surfacePayload);

    if (family === "reflective_workspace") {
      // A reflective workspace carrying sql_authority_lens content IS the
      // editable datum workbench (sandbox toggle + document column + row
      // editor + datum composer). Render it via the workbench-ui surface even
      // when the system-root bundle has stamped surface_id="system.root" and a
      // "system_workspace" moduleSpec on the region — otherwise /portal/system
      // regresses to the legacy read-only anthology renderer. (Plan v2
      // restoration: the system page = the editable portal database view.)
      var workbenchKind =
        asText(region && region.kind) ||
        asText(surfacePayload && surfacePayload.kind);
      if (workbenchKind === "sql_authority_lens") return "generic_surface";
      // A tool rendered in the workbench (?tool= on the system root). Short-circuited
      // for the same reason as sql_authority_lens above: the system-root moduleSpec
      // would otherwise claim it for the registered system_workspace renderer.
      if (workbenchKind === "tool_host") return "generic_surface";
      if (moduleSpec.moduleId) return "registered_workspace";
      if (surfaceId === "system.tools.workbench_ui") return "generic_surface";
      if (hasSecondaryEvidencePayload(surfacePayload)) return "secondary_evidence";
      return "generic_surface";
    }
    if (moduleSpec.moduleId) return "registered_workspace";
    if (surfaceId === "system.tools.workbench_ui") return "generic_surface";
    if (hasSecondaryEvidencePayload(surfacePayload)) return "secondary_evidence";
    return "generic_surface";
  }

  function resolvePresentationSurfaceModuleSpec(region, surfacePayload) {
    var surfaceId = resolveRegionSurfaceId(region, surfacePayload);
    var moduleSpecs = {
      "network.root": {
        moduleId: "network_workspace",
        globalName: "PortalNetworkInterfacePanelRenderer",
        label: "NETWORK detail",
      },
      // Phase 3e + Phase 7: cts_gis_surface and fnd_csm_workspace presentation
      // entries deleted. The interface_panel region is forced invisible across
      // every surface in Phase 3d, so no presentation-surface renderer is
      // dispatched there anyway — kept structurally for the NETWORK case only.
    };

    return moduleSpecs[surfaceId] || {};
  }

  function resolvePresentationSurfaceMode(region, surfacePayload) {
    var family = resolveRegionFamily(region);
    var interfaceBody = asObject(region && region.interface_body);
    var moduleSpec = resolvePresentationSurfaceModuleSpec(region, surfacePayload);
    var hasStructuredProjectionContract =
      (Object.keys(asObject(interfaceBody.navigation_canvas)).length > 0 &&
        Object.keys(asObject(interfaceBody.garland_split_projection)).length > 0) ||
      (asText(interfaceBody.layout) === "diktataograph_garland_split" &&
        asText(interfaceBody.narrow_layout) === "diktataograph_garland_stack");
    var hasInterfaceBody = Object.keys(interfaceBody).length > 0;

    if (family === "presentation_surface") {
      if (moduleSpec.moduleId) return "registered_surface";
      if (hasStructuredProjectionContract) return "structured_interface_body";
      if (hasInterfaceBody) return "unsupported_interface_body";
      return "summary_surface";
    }
    if (moduleSpec.moduleId) return "registered_surface";
    if (hasStructuredProjectionContract) return "structured_interface_body";
    if (hasInterfaceBody) return "unsupported_interface_body";
    return "summary_surface";
  }

  function hasGenericContent(surfacePayload) {
    return (
      asList(surfacePayload && surfacePayload.cards).length > 0 ||
      asList(surfacePayload && surfacePayload.sections).length > 0 ||
      asList(surfacePayload && surfacePayload.notes).length > 0 ||
      // The Utilities Extensions surface's content lives in `extensions` (the
      // active extension card) + `extension_subtab_selector` (the between-
      // extension tab strip), not cards/sections. Recognize it here so the
      // content probe doesn't depend on grantee_selector (retired from this
      // surface — its absence used to short-circuit to the "no workbench view"
      // fallback, blanking the whole extensions page).
      asList(surfacePayload && surfacePayload.extensions).length > 0 ||
      asList(
        surfacePayload &&
          surfacePayload.extension_subtab_selector &&
          surfacePayload.extension_subtab_selector.tabs
      ).length > 0 ||
      // The instance, as a graph (2026-12-11; a figure from 11-08). Home's Graph is the
      // graph and nothing else, so a probe that counted only cards and sections would
      // send it to the "no workbench view" fallback with the graph sitting in the payload.
      !!(surfacePayload && surfacePayload.graph && typeof surfacePayload.graph === "object")
    );
  }

  function resolveSurfaceState(options) {
    var opts = options || {};
    var region = asObject(opts.region);
    var surfacePayload = asObject(opts.surfacePayload);
    var readiness = resolveReadiness(region, surfacePayload);
    var warnings = collectWarnings(region, surfacePayload);
    var state = "ready";
    if (opts.unsupported) {
      state = "unsupported";
    } else if (surfacePayload.loading === true || region.loading === true || asText(readiness.state) === "loading") {
      state = "loading";
    } else if (
      surfacePayload.error === true ||
      region.error === true ||
      asText(surfacePayload.error_message) ||
      asText(region.error_message) ||
      asText(readiness.state) === "error"
    ) {
      state = "error";
    } else if (opts.hasContent === false) {
      state = "empty";
    }
    return {
      state: state,
      title: asText(opts.title) || asText(region.title) || asText(surfacePayload.title) || "Surface",
      message:
        asText(opts.message) ||
        asText(surfacePayload.error_message) ||
        asText(region.error_message) ||
        asText(readiness.message) ||
        asText(surfacePayload.empty_text) ||
        asText(region.summary),
      warnings: warnings,
      readiness: readiness,
      toolId: resolveToolId(region, surfacePayload),
    };
  }

  function renderReadinessCard(readiness) {
    if (!asText(readiness.state) && !asText(readiness.message)) return "";
    return (
      '<section class="v2-card" style="margin-top:12px"><h3>Readiness</h3><dl class="v2-surface-dl">' +
      "<dt>state</dt><dd><strong>" +
      escapeHtml(asText(readiness.state) || "pending") +
      "</strong>" +
      (asText(readiness.message) ? "<br />" + escapeHtml(asText(readiness.message)) : "") +
      "</dd></dl></section>"
    );
  }

  function renderWarningsCard(warnings) {
    if (!warnings.length) return "";
    return (
      '<section class="v2-card" style="margin-top:12px"><h3>Warnings</h3><ul>' +
      warnings
        .map(function (warning) {
          return "<li>" + escapeHtml(warning) + "</li>";
        })
        .join("") +
      "</ul></section>"
    );
  }

  function renderStateHtml(meta) {
    var message = meta.message;
    if (!message) {
      if (meta.state === "loading") message = "Content is still loading.";
      else if (meta.state === "error") message = "This surface reported an error.";
      else if (meta.state === "unsupported") message = "This surface is not supported by the current renderer set.";
      else message = "No content is available for this surface yet.";
    }
    return (
      '<section class="v2-card"><h3>' +
      escapeHtml(meta.title || "Surface") +
      "</h3><p>" +
      escapeHtml(message) +
      "</p>" +
      (meta.toolId
        ? '<p><small>tool: ' + escapeHtml(meta.toolId) + "</small></p>"
        : "") +
      renderReadinessCard(meta.readiness || {}) +
      renderWarningsCard(meta.warnings || []) +
      "</section>"
    );
  }

  function renderWrappedSurface(target, meta, contentHtml) {
    if (!target) return false;
    if (!meta || meta.state !== "ready") {
      target.innerHTML = renderStateHtml(meta || { state: "unsupported", title: "Surface", message: "" });
      return false;
    }
    target.innerHTML = String(contentHtml || "") + renderReadinessCard(meta.readiness || {}) + renderWarningsCard(meta.warnings || []);
    return true;
  }

  function buildDirectSurfaceRequest(ctx, options) {
    var opts = options || {};
    var envelope = (ctx && ctx.getEnvelope && ctx.getEnvelope()) || {};
    var filterMap = asObject(opts.filterMap);
    var activeFilters = asObject(opts.activeFilters);
    var query = {};

    Object.keys(asObject(opts.baseQuery)).forEach(function (key) {
      var token = asText(asObject(opts.baseQuery)[key]);
      if (token) query[key] = token;
    });

    Object.keys(activeFilters).forEach(function (key) {
      var queryKey = asText(filterMap[key]);
      if (!queryKey) return;
      var token = asText(activeFilters[key]);
      if (token) query[queryKey] = token;
    });

    Object.keys(asObject(opts.overrides)).forEach(function (key) {
      var value = asObject(opts.overrides)[key];
      if (value == null || value === "") {
        delete query[key];
      } else {
        query[key] = String(value);
      }
    });

    return {
      schema: "mycite.v2.portal.shell.request.v1",
      requested_surface_id: asText(envelope.surface_id) || asText(opts.defaultSurfaceId) || "system.root",
      portal_scope: envelope.portal_scope || { scope_id: "fnd", capabilities: [] },
      surface_query: query,
    };
  }

  function buildAwsProfileRows(profile) {
    var raw = asObject(profile && profile.raw);
    var identity = asObject(raw.identity);
    var workflow = asObject(raw.workflow);
    var verification = asObject(raw.verification);
    var provider = asObject(raw.provider);
    var smtp = asObject(raw.smtp);
    var inbound = asObject(raw.inbound);
    return [
      { label: "Send-as", value: identity.send_as_email || profile.send_as_email || "—" },
      { label: "User", value: identity.single_user_email || profile.user_email || "—" },
      { label: "Role", value: identity.role || profile.role || "—" },
      { label: "Workflow", value: workflow.lifecycle_state || profile.workflow_state || "—" },
      { label: "Verification", value: verification.portal_state || verification.status || profile.verification_state || "—" },
      { label: "Provider", value: provider.gmail_send_as_status || provider.aws_ses_identity_status || profile.provider_state || "—" },
      { label: "Forward Target", value: smtp.forward_to_email || profile.forward_target || "—" },
      { label: "Inbound", value: inbound.receive_state || profile.inbound_state || "—" },
    ];
  }

  function buildAwsNewsletterRows(newsletter) {
    return [
      { label: "List", value: (newsletter && newsletter.list_address) || "—" },
      { label: "Author", value: (newsletter && newsletter.author_address) || "—" },
      { label: "Delivery", value: (newsletter && newsletter.delivery_mode) || "—" },
      { label: "Contacts", value: String((newsletter && newsletter.contact_count) || 0) },
      { label: "Subscribed", value: String((newsletter && newsletter.subscribed_count) || 0) },
      { label: "Dispatches", value: String((newsletter && newsletter.dispatch_count) || 0) },
      { label: "Last Dispatch", value: (newsletter && newsletter.last_dispatch_id) || "—" },
      { label: "Last Inbound", value: (newsletter && newsletter.last_inbound_status) || "—" },
    ];
  }

  window.PortalToolSurfaceAdapter = {
    buildAwsNewsletterRows: buildAwsNewsletterRows,
    buildAwsProfileRows: buildAwsProfileRows,
    buildDirectSurfaceRequest: buildDirectSurfaceRequest,
    collectWarnings: collectWarnings,
    hasGenericContent: hasGenericContent,
    resolveDirectivePanelMode: resolveDirectivePanelMode,
    resolvePresentationSurfaceMode: resolvePresentationSurfaceMode,
    resolvePresentationSurfaceModuleSpec: resolvePresentationSurfaceModuleSpec,
    resolveReflectiveWorkspaceMode: resolveReflectiveWorkspaceMode,
    resolveReflectiveWorkspaceModuleSpec: resolveReflectiveWorkspaceModuleSpec,
    resolveRegionFamily: resolveRegionFamily,
    resolveRegionFamilyContract: resolveRegionFamilyContract,
    resolveRegionSurfaceId: resolveRegionSurfaceId,
    resolveSurfacePayloadKind: resolveSurfacePayloadKind,
    renderStateHtml: renderStateHtml,
    renderWrappedSurface: renderWrappedSurface,
    resolveReadiness: resolveReadiness,
    resolveToolId: resolveToolId,
    resolveSurfaceState: resolveSurfaceState,
  };
  if (typeof window.__MYCITE_V2_REGISTER_SHELL_MODULE === "function") {
    window.__MYCITE_V2_REGISTER_SHELL_MODULE("tool_surface_adapter");
  }
})();
