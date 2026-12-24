/**
 * Detects incomplete canonical-shell hydration and reports a distinct fatal
 * taxonomy for bundle-delivery vs shell POST failure.
 */
(function () {
  function asList(value) {
    return Array.isArray(value) ? value.slice() : [];
  }

  function asText(value) {
    return String(value == null ? "" : value).trim();
  }

  function showFatal(message, fatalClass) {
    if (window.__MYCITE_V2_SHELL_FATAL_SHOWN) {
      return;
    }
    if (typeof window.__MYCITE_V2_SHOW_FATAL === "function") {
      window.__MYCITE_V2_SHOW_FATAL(message, fatalClass);
      return;
    }
    if (typeof window.__MYCITE_V2_PATCH_FATAL_STATE === "function") {
      window.__MYCITE_V2_PATCH_FATAL_STATE(message, fatalClass);
      return;
    }
    var body = document.body || document.documentElement;
    if (body) {
      body.setAttribute("data-shell-boot-state", "fatal");
      body.setAttribute("data-shell-fatal-class", fatalClass || "shell_post_failed");
    }
  }

  function firstRegistrationFailure(moduleIds) {
    if (typeof window.__MYCITE_V2_GET_SHELL_MODULE_DIAGNOSTICS !== "function") {
      return null;
    }
    for (var index = 0; index < moduleIds.length; index += 1) {
      var diagnostics = window.__MYCITE_V2_GET_SHELL_MODULE_DIAGNOSTICS(moduleIds[index]) || {};
      var failures = asList(diagnostics.failures)
        .map(function (entry) {
          return asText(entry);
        })
        .filter(Boolean);
      if (!failures.length) {
        continue;
      }
      return {
        module_id: moduleIds[index],
        diagnostics: diagnostics,
        failures: failures,
      };
    }
    return null;
  }

  function registrationFailureMessage(failure) {
    var diagnostics = (failure && failure.diagnostics) || {};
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
    return (
      "The portal shell bundle loaded, but a required module registration is missing or malformed. " +
      "module_id=" +
      asText(failure && failure.module_id) +
      " expected_global=" +
      asText(diagnostics.expected_global) +
      " expected_callable=" +
      asText(diagnostics.expected_callable) +
      " boot_stage=" +
      (asText(diagnostics.boot_stage) || "unknown") +
      " loaded_scripts=" +
      (loadedScripts.join(" -> ") || "none") +
      " registered_modules=" +
      (registeredModules.join(", ") || "none") +
      " invalid_registrations=" +
      (invalidMessages.join("; ") || "none") +
      " contract_failures=" +
      asList(failure && failure.failures).join("; ")
    );
  }

  // A bundle still ARRIVING is not a bundle that failed.
  //
  // The check below fires on a timer and declares the bundle dead if it has not
  // executed yet. On a desk that is a safe proxy; on a phone over cellular it is
  // a lie — 1.2 MB of uncompressed JS does not land in 1.8 s, and the operator
  // got a fatal screen for a page that was loading normally. So the timer asks
  // the browser whether the scripts are still in flight, and waits while they are.
  function scriptsStillArriving() {
    try {
      var entries = window.performance && typeof window.performance.getEntriesByType === "function"
        ? window.performance.getEntriesByType("resource")
        : null;
      if (!entries) {
        // No Resource Timing: fall back to readyState, which is at least honest
        // about whether the document has finished fetching subresources.
        return document.readyState !== "complete";
      }
      var pending = false;
      for (var i = 0; i < entries.length; i += 1) {
        var entry = entries[i];
        if (String(entry.initiatorType) === "script" && !entry.responseEnd) {
          pending = true;
          break;
        }
      }
      return pending || document.readyState !== "complete";
    } catch (_) {
      return document.readyState !== "complete";
    }
  }

  function startWatchdog() {
    var body = document.body || document.documentElement;
    var timeoutMs = Number((body && body.getAttribute("data-shell-watchdog-timeout-ms")) || 1800);
    if (!isFinite(timeoutMs) || timeoutMs < 250) {
      timeoutMs = 1800;
    }
    // How long the watchdog will keep waiting on a slow link before it calls the
    // bundle dead anyway. A ceiling, so a genuinely broken delivery still reports.
    var deadline = 45000;
    var waited = 0;

    function check() {
      if (window.__MYCITE_V2_SHELL_HYDRATED || window.__MYCITE_V2_SHELL_FATAL_SHOWN) {
        return;
      }
      if (waited < deadline && scriptsStillArriving()) {
        waited += timeoutMs;
        window.setTimeout(check, timeoutMs);
        return;
      }
      verdict();
    }

    function verdict() {
      if (window.__MYCITE_V2_SHELL_HYDRATED || window.__MYCITE_V2_SHELL_FATAL_SHOWN) {
        return;
      }
      // Phase 3e deleted v2_portal_interface_panel_renderers.js + its module
      // registration. The interface_panel region is forced visible=false by
      // build_shell_composition_payload, so shell_core never resolves the
      // renderer — it must not be in the watchdog's required-modules list.
      var registrationFailure = firstRegistrationFailure([
        "region_renderers",
        "tool_surface_adapter",
        "workbench_renderers",
        "shell_core",
      ]);
      if (
        registrationFailure &&
        window.__MYCITE_V2_SHELL_ENTRY_LOADED &&
        window.__MYCITE_V2_SHELL_INTERNALS_READY &&
        window.__MYCITE_V2_SHELL_CORE_LOADED
      ) {
        showFatal(registrationFailureMessage(registrationFailure), "module_registration_missing");
        return;
      }
      if (!window.__MYCITE_V2_SHELL_ENTRY_LOADED || !window.__MYCITE_V2_SHELL_INTERNALS_READY || !window.__MYCITE_V2_SHELL_CORE_LOADED) {
        showFatal("The portal shell bundle did not load or did not execute.", "bundle_not_loaded");
      }
    }

    window.setTimeout(check, timeoutMs);
  }

  window.__MYCITE_V2_SHELL_WATCHDOG = {
    start: startWatchdog,
  };
  if (typeof window.__MYCITE_V2_REGISTER_SHELL_MODULE === "function") {
    window.__MYCITE_V2_REGISTER_SHELL_MODULE("shell_watchdog");
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", startWatchdog, { once: true });
  } else {
    startWatchdog();
  }
})();
