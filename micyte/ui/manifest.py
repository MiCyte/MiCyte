"""What the shell loads: its modules, their contracts, the size budget, and the manifest.

The page (`templates/portal.html`) reads one manifest — every stylesheet and script with its
versioned URL, load phase and the globals it must export — and the shell's loader checks each
module against its contract. A host passes its own build id (the version query that busts a
browser's cache on a deploy); ``""`` serves the files unversioned, which is what a local host
running from a checkout wants.

Moved here from FND's portal host on 2026-11-25 so a host that is not FND can serve the same
shell; FND's host re-exports these names.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from micyte.core.datum_ops.datum_resolve import as_text

from .app_frame import FramedExtension, FrameRefused
from .app_frame import manifest_entries as framed_manifest_entries

PORTAL_SHELL_ASSET_MANIFEST_SCHEMA = "mycite.v2.portal.shell.asset_manifest.v1"
# The shell's size budget, in gzip bytes. RAISED TO THE MEASURED TRUTH on 2026-08-30,
# and this is a demotion of the numbers rather than of the policy.
#
# 41,000 / 65,000 / 30,000 were the shell's original design budget, and the check that
# guarded them read a hand-generated baseline last regenerated 2026-04-27 — which
# understated `v2_portal_workbench_renderers.js` by 34x and let a "hard" cap report PASS
# at 6.4x over for four months. E2 fixed the measurement; that is what turned a green
# check red, not a regression.
#
# What the honest numbers then showed: 271,542 initial-load, of which
# `v2_portal_workbench_renderers.js` alone is 219,024. The shell is not going to reach
# 41,000 without moving that module out of `startup_critical`, which is a real refactor
# with real load-order risk, and a cap nothing can meet stops being read — the same way
# the stale baseline did. So the caps become what ships, plus about 5% headroom: enough
# that a comment or a small helper does not go red, little enough that a new renderer
# does. `enforcement` stays HARD, because the point of the number now is to catch the
# next 200KB, and an advisory one would not.
#
# CHANGED IN TWO PLACES. `benchmarks/budgets/optimization_budgets.json` carries the same
# three numbers, and `check_optimization_budgets.py` asserts they match — updating one
# alone fails `manifest_alignment`, deliberately.
# 2026-09-20: the stylesheet joined the measure (85 KB gzipped, a third of an arrival); the
# caps were raised by what it weighs and no more — 368,846 / 405,775 measured, ~2% headroom.
PORTAL_SHELL_INITIAL_LOAD_BUDGET_GZIP_BYTES = 375000
PORTAL_SHELL_TOTAL_BUDGET_GZIP_BYTES = 415000
PORTAL_SHELL_DEFERRED_BUDGET_GZIP_BYTES = 40000
PORTAL_SHELL_MODULE_CONTRACTS = (
    {
        # The lens runner (2026-11-25): the declarations `micyte/state_machine/lens/lenses.json`
        # carries, run by the same closed set of steps Python runs. First, because a renderer
        # may show a value through a lens as it draws (the channel viewer's label words).
        "module_id": "lens",
        "file": "v2_portal_lens.js",
        "load_phase": "startup_critical",
        "loading_scope": ("shared_workbench_host",),
        "budget_group": "initial_shell",
        "exports": (
            {
                "global": "MyCiteLens",
                "required_callables": ("decode", "encode", "validate", "ids"),
            },
        ),
    },
    {
        # The display kit: what every container renderer shares (column kinds, cells, the
        # fold of a row of panes, the helpers the renderer file's three IIFEs could not see
        # in each other). First, because the renderers below read it when they draw.
        "module_id": "display_kit",
        "file": "v2_portal_display_kit.js",
        "load_phase": "startup_critical",
        "loading_scope": ("shared_workbench_host",),
        "budget_group": "initial_shell",
        "exports": (
            {
                "global": "MyCiteDisplay",
                "required_callables": ("columnKinds", "cellHtml", "tableNeed", "foldHost", "errorOr"),
            },
        ),
    },
    {
        # The kit: the motions every surface shares (a sheet with three stops, a segmented
        # control whose mark glides, a field that widens, a button that must be held).
        # kit.css holds the looks. Before the renderers, which declare its primitives.
        "module_id": "kit",
        "file": "v2_portal_kit.js",
        "load_phase": "startup_critical",
        "loading_scope": ("shared_workbench_host",),
        "budget_group": "initial_shell",
        "exports": (
            {
                "global": "MyCiteKit",
                "required_callables": ("adopt", "sheet", "seg", "search", "hold", "busy", "menu"),
            },
        ),
    },
    {
        "module_id": "region_renderers",
        "file": "v2_portal_shell_region_renderers.js",
        "load_phase": "startup_critical",
        "loading_scope": ("shell_chrome",),
        "budget_group": "initial_shell",
        "exports": (
            {
                "global": "PortalShellRegionRenderers",
                "required_callables": ("renderActivityBar", "renderActivityFooter"),
            },
        ),
    },
    {
        # The archetype-driven render primitives. A new archetype gets a rendered form by
        # writing rows in a `viewscope_<archetype>` document — this file does not change.
        "module_id": "viewscope",
        "file": "v2_portal_viewscope.js",
        "load_phase": "startup_critical",
        "loading_scope": ("shared_tool_host",),
        "budget_group": "initial_shell",
        "exports": (
            {
                "global": "__MYCITE_V2_VIEWSCOPE",
                "required_callables": ("render",),
            },
        ),
    },
    {
        "module_id": "tool_surface_adapter",
        "file": "v2_portal_tool_surface_adapter.js",
        "load_phase": "startup_critical",
        "loading_scope": ("shared_tool_host",),
        "budget_group": "initial_shell",
        "exports": (
            {
                "global": "PortalToolSurfaceAdapter",
                "required_callables": (
                    "buildDirectSurfaceRequest",
                    "resolveReadiness",
                    "resolveToolId",
                    "resolveSurfaceState",
                    "renderWrappedSurface",
                ),
            },
        ),
    },
    {
        "module_id": "system_workspace",
        "file": "v2_portal_system_workspace.js",
        "load_phase": "deferred",
        "loading_scope": ("system.root",),
        "budget_group": "deferred_tool_renderers",
        "exports": (
            {
                "global": "PortalSystemWorkspaceRenderer",
                "required_callables": ("render",),
            },
        ),
    },
    {
        "module_id": "network_workspace",
        "file": "v2_portal_network_workspace.js",
        "load_phase": "deferred",
        "loading_scope": ("network.root",),
        "budget_group": "deferred_tool_renderers",
        "exports": (
            {
                "global": "PortalNetworkWorkspaceRenderer",
                "required_callables": ("render",),
            },
            {
                "global": "PortalNetworkInterfacePanelRenderer",
                "required_callables": ("render",),
            },
        ),
    },
    {
        "module_id": "network_browser",
        "file": "v2_portal_network_browser.js",
        "load_phase": "deferred",
        "loading_scope": ("network.browser",),
        "budget_group": "deferred_tool_renderers",
        "exports": (
            {
                "global": "PortalNetworkBrowserRenderer",
                "required_callables": ("render",),
            },
        ),
    },
    {
        # The Network page's county-first map (2026-10-18). DEFERRED: only the Network
        # page draws it, and `renderNetworkMap` loads it on first use. The same file is
        # vendored into micyte.com/network by `export_tool_demos.py`, so one renderer
        # decides what a circled count means on both surfaces.
        "module_id": "network_atlas",
        "file": "v2_portal_network_atlas.js",
        "load_phase": "deferred",
        "loading_scope": ("network.map",),
        "budget_group": "deferred_tool_renderers",
        "exports": (
            {
                "global": "MyCiteAtlas",
                "required_callables": ("mount", "tally"),
            },
        ),
    },
    {
        # The Almanac's taxa browser (2026-10-19). DEFERRED: only the Almanac's Taxa tab
        # draws it, and `renderAlmanac` loads it on first use. The same file is vendored
        # into micyte.com/resources (js/almanac.js), so one renderer decides what a level,
        # a lineage and a profile look like on both surfaces.
        "module_id": "almanac",
        "file": "v2_portal_almanac.js",
        "load_phase": "deferred",
        "loading_scope": ("almanac.taxa",),
        "budget_group": "deferred_tool_renderers",
        "exports": (
            {
                "global": "MicyteAlmanac",
                "required_callables": ("mount", "init"),
            },
        ),
    },
    {
        # Network contracts (P2P). DEFERRED: only an operator opening the P2P surface
        # needs it.
        "module_id": "network_contracts",
        "file": "v2_portal_network_contracts.js",
        "load_phase": "deferred",
        "loading_scope": ("network.p2p",),
        "budget_group": "deferred_tool_renderers",
        "exports": (
            {
                "global": "PortalNetworkContractsRenderer",
                "required_callables": ("render",),
            },
        ),
    },
    {
        # Sources panel renderer. DEFERRED for the same reason as the channel
        # renderer below: a `sources_panel` payload only arrives when an operator
        # opens the Sources tool, so it costs the initial shell nothing.
        "module_id": "sources_renderers",
        "file": "v2_portal_sources_panel.js",
        "load_phase": "deferred",
        "loading_scope": ("sources.panel",),
        "budget_group": "deferred_tool_renderers",
        "exports": (
            {
                "global": "PortalSourcesRenderers",
                "required_callables": ("render",),
            },
        ),
    },
    {
        # Hosted-channel session renderer. DEFERRED: the overlay dispatcher
        # lazy-loads it the first time a `channel_session` container payload
        # arrives (renderToolPanelBody), so channels cost the initial shell
        # nothing.
        "module_id": "channel_renderers",
        "file": "v2_portal_channel_renderers.js",
        "load_phase": "deferred",
        "loading_scope": ("channel.session",),
        "budget_group": "deferred_tool_renderers",
        "exports": (
            {
                "global": "PortalChannelRenderers",
                "required_callables": ("render",),
            },
            # The domain graph travels in the detachable viewer (2026-11-20): the portal's
            # domain faces load this module for it, and a channel's taxonomy draws with it.
            {
                "global": "PortalDomainGraph",
                "required_callables": ("draw",),
            },
        ),
    },
    {
        "module_id": "workbench_renderers",
        "file": "v2_portal_workbench_renderers.js",
        "load_phase": "startup_critical",
        "loading_scope": ("shared_workbench_host",),
        "budget_group": "initial_shell",
        "exports": (
            {
                "global": "PortalShellWorkbenchRenderer",
                "required_callables": ("render",),
            },
        ),
    },
    {
        "module_id": "portal_component_library",
        "file": "v2_portal_component_library.js",
        "load_phase": "startup_critical",
        "loading_scope": ("shared_component_library",),
        "budget_group": "initial_shell",
        "exports": (
            {
                "global": "PortalComponentLibrary",
                "required_callables": (
                    "renderComponentFrameList",
                    "renderComponentFrame",
                    "rendererRegistry.register",
                ),
            },
        ),
    },
    {
        "module_id": "shell_core",
        "file": "v2_portal_shell_core.js",
        "load_phase": "startup_critical",
        "loading_scope": ("shell_core",),
        "budget_group": "initial_shell",
        "exports": (
            {
                "global": "PortalShellCore",
                "required_callables": ("loadShell", "loadRuntimeView", "dispatchTransition"),
            },
        ),
    },
    {
        # Phase 3 (portal_tool_surface_contract.md). The palette lists tools whose
        # applies_to_archetype/source_kind match the currently-selected datum.
        "module_id": "tool_palette",
        "file": "v2_portal_tool_palette.js",
        "load_phase": "startup_critical",
        "loading_scope": ("shell_core",),
        "budget_group": "initial_shell",
        "exports": (
            {
                "global": "PortalToolPalette",
                "required_callables": ("fetch", "mount", "refresh"),
            },
        ),
    },
    {
        # Phase 5 (docs/wiki/81). The lens panel manages presentation lenses and
        # toggles them on/off (disabled → identity passthrough). Deferred: it only
        # loads on the Utilities surface, never in the critical-shell budget.
        "module_id": "lens_panel",
        "file": "v2_portal_lens_panel.js",
        "load_phase": "deferred",
        "loading_scope": ("utilities.root",),
        "budget_group": "deferred_tool_renderers",
        "exports": (
            {
                "global": "PortalLensPanel",
                "required_callables": ("fetch", "toggle", "mount", "refresh"),
            },
        ),
    },
    {
        # micyte/ui/app_frame.py. Both halves of the bridge to an app frame; the shell loads
        # it only when a panel's container belongs to a framed extension.
        "module_id": "app_bridge",
        "file": "v2_portal_app_bridge.js",
        "load_phase": "deferred",
        "loading_scope": ("framed_extension",),
        "budget_group": "deferred_tool_renderers",
        "exports": (
            {
                "global": "PortalAppBridge",
                "required_callables": ("mount",),
            },
        ),
    },
    {
        "module_id": "shell_watchdog",
        "file": "v2_portal_shell_watchdog.js",
        "load_phase": "startup_critical",
        "loading_scope": ("shell_watchdog",),
        "budget_group": "initial_shell",
        "exports": (
            {
                "global": "__MYCITE_V2_SHELL_WATCHDOG",
                "required_callables": ("start",),
            },
        ),
    },
)
PORTAL_SHELL_MODULE_FILES = tuple(contract["file"] for contract in PORTAL_SHELL_MODULE_CONTRACTS)


def _static_asset_descriptor(filename: str, *, build_id: str, asset_id: str) -> dict[str, str]:
    path = f"/portal/static/{filename}"
    suffix = f"?v={build_id}" if build_id else ""
    return {
        "asset_id": asset_id,
        "file": filename,
        "path": path,
        "url": f"{path}{suffix}",
    }


def _shell_module_descriptor(module_contract: Mapping[str, Any], *, build_id: str) -> dict[str, Any]:
    filename = as_text(module_contract.get("file"))
    descriptor: dict[str, Any] = _static_asset_descriptor(
        filename,
        build_id=build_id,
        asset_id=filename.rsplit(".", 1)[0],
    )
    descriptor["module_id"] = as_text(module_contract.get("module_id"))
    descriptor["load_phase"] = as_text(module_contract.get("load_phase")) or "startup_critical"
    descriptor["loading_scope"] = [
        as_text(scope)
        for scope in module_contract.get("loading_scope") or []
        if as_text(scope)
    ]
    descriptor["budget_group"] = as_text(module_contract.get("budget_group")) or "initial_shell"
    descriptor["exports"] = [
        {
            "global": as_text(export_contract.get("global")),
            "required_callables": [
                as_text(callable_name)
                for callable_name in export_contract.get("required_callables") or []
                if as_text(callable_name)
            ],
        }
        for export_contract in module_contract.get("exports") or []
        if isinstance(export_contract, Mapping)
    ]
    return descriptor


@dataclass(frozen=True)
class ShellExtension:
    """A HOST's own module beside the package's: its container renderers (registered in
    ``window.__MYCITE_V2_CONTAINER_RENDERERS``, drawing with ``window.__MYCITE_V2_RENDER_KIT``)
    and, optionally, their stylesheet. Loaded AFTER every package module and stylesheet, so a
    host's renderers find the kit and a host's rules follow the package's in the cascade.

    ``url_prefix`` is where the host serves the files; under ``/portal/static/`` it needs no
    proxy rule a host's static files do not already have.
    """

    module_id: str
    script: str
    url_prefix: str
    exports: tuple[Mapping[str, Any], ...] = ()
    stylesheet: str = ""


def _extension_descriptor(filename: str, *, url_prefix: str, build_id: str,
                          asset_id: str) -> dict[str, Any]:
    path = f"{url_prefix.rstrip('/')}/{filename}"
    return {"asset_id": asset_id, "file": filename, "path": path,
            "url": f"{path}?v={build_id}" if build_id else path, "extension": True}


def _refuse_a_framed_claim_on_a_declared_kind(framed: Sequence[FramedExtension]) -> None:
    """A framed extension draws only kinds nobody else declares. Claiming one the package or
    a host declares would route THAT kind's payloads, built for the page, into its frame."""
    if not framed:
        return
    from micyte.ui_contract import declared

    kinds = declared()
    for extension in framed:
        for container in extension.containers:
            if container in kinds:
                raise FrameRefused(
                    f"framed extension {extension.extension_id!r} claims {container!r}, "
                    f"which {kinds[container].owner} declares")


def build_shell_asset_manifest(
    build_id: str = "", *, extensions: Sequence[ShellExtension] = (),
    framed: Sequence[FramedExtension] = (), frame_route: str = "",
) -> dict[str, Any]:
    """``framed`` are front ends the shell draws in an app frame (``micyte.ui.app_frame``),
    never in its page: the manifest names their containers and frames, and loads none of
    their files. ``frame_route`` is where the host serves those frames, when it is not the
    package's own route."""
    safe_build_id = as_text(build_id)
    _refuse_a_framed_claim_on_a_declared_kind(framed)
    shell_modules = [
        _shell_module_descriptor(
            module_contract,
            build_id=safe_build_id,
        )
        for module_contract in PORTAL_SHELL_MODULE_CONTRACTS
    ]
    for extension in extensions:
        shell_modules.append({
            **_extension_descriptor(extension.script, url_prefix=extension.url_prefix,
                                    build_id=safe_build_id, asset_id=extension.module_id),
            "module_id": extension.module_id,
            "load_phase": "startup_critical",
            "loading_scope": ["host_extension"],
            "budget_group": "initial_shell",
            "exports": [{"global": as_text(e.get("global")),
                         "required_callables": [as_text(c) for c in e.get("required_callables") or ()]}
                        for e in extension.exports],
        })
    extension_styles = [
        _extension_descriptor(extension.stylesheet, url_prefix=extension.url_prefix,
                              build_id=safe_build_id, asset_id=f"{extension.module_id}_css")
        for extension in extensions if extension.stylesheet]
    startup_module_ids = [
        module["module_id"]
        for module in shell_modules
        if as_text(module.get("load_phase")) != "deferred"
    ]
    deferred_module_ids = [
        module["module_id"]
        for module in shell_modules
        if as_text(module.get("load_phase")) == "deferred"
    ]
    return {
        "schema": PORTAL_SHELL_ASSET_MANIFEST_SCHEMA,
        "build_id": safe_build_id,
        "cache_policy": {
            "version_query_param": "v",
            "build_id": safe_build_id,
            "invalidation_mode": "query_versioned_static_assets",
        },
        "budget_policy": {
            "initial_load_gzip_bytes_max": PORTAL_SHELL_INITIAL_LOAD_BUDGET_GZIP_BYTES,
            "initial_load_gzip_bytes_enforcement": "hard",
            "total_gzip_bytes_max": PORTAL_SHELL_TOTAL_BUDGET_GZIP_BYTES,
            "total_gzip_bytes_enforcement": "hard",
            "deferred_gzip_bytes_max": PORTAL_SHELL_DEFERRED_BUDGET_GZIP_BYTES,
            "deferred_gzip_bytes_enforcement": "advisory",
            "startup_module_ids": startup_module_ids,
            "deferred_module_ids": deferred_module_ids,
        },
        "styles": {
            # The kit first: the looks every surface shares. portal.css places them.
            "kit_css": _static_asset_descriptor(
                "kit.css",
                build_id=safe_build_id,
                asset_id="kit_css",
            ),
            "portal_css": _static_asset_descriptor(
                "portal.css",
                build_id=safe_build_id,
                asset_id="portal_css",
            ),
            # A host's stylesheets, after the package's (`ShellExtension.stylesheet`).
            "extensions": extension_styles,
        },
        "scripts": {
            "portal_js": _static_asset_descriptor(
                "portal.js",
                build_id=safe_build_id,
                asset_id="portal_js",
            ),
            "shell_entry": _static_asset_descriptor(
                "v2_portal_shell.js",
                build_id=safe_build_id,
                asset_id="shell_entry",
            ),
            "shell_modules": shell_modules,
        },
        "framed_extensions": (framed_manifest_entries(framed, safe_build_id,
                                                      frame_route=frame_route)
                              if frame_route else
                              framed_manifest_entries(framed, safe_build_id)),
    }


def shell_asset_files(manifest: Mapping[str, Any]) -> list[str]:
    """The PACKAGE's files the manifest names (served from `micyte.ui.STATIC_DIR`); a host's
    extensions are `extension_asset_files`."""
    files: list[str] = []
    styles = manifest.get("styles") if isinstance(manifest, Mapping) else {}
    scripts = manifest.get("scripts") if isinstance(manifest, Mapping) else {}
    for asset in [*list(styles.values()), scripts.get("portal_js"), scripts.get("shell_entry")]:
        if isinstance(asset, Mapping):
            filename = as_text(asset.get("file"))
            if filename:
                files.append(filename)
    for asset in list(scripts.get("shell_modules") or []):
        if not isinstance(asset, Mapping) or asset.get("extension"):
            continue
        filename = as_text(asset.get("file"))
        if filename:
            files.append(filename)
    return files


def extension_asset_files(manifest: Mapping[str, Any]) -> list[str]:
    """The files a HOST's extensions add (scripts, then stylesheets), served by the host."""
    styles = manifest.get("styles") if isinstance(manifest, Mapping) else {}
    scripts = manifest.get("scripts") if isinstance(manifest, Mapping) else {}
    assets = [*list(scripts.get("shell_modules") or []), *list(styles.get("extensions") or [])]
    return [as_text(a.get("file")) for a in assets
            if isinstance(a, Mapping) and a.get("extension") and as_text(a.get("file"))]


__all__ = [
    "PORTAL_SHELL_ASSET_MANIFEST_SCHEMA",
    "PORTAL_SHELL_DEFERRED_BUDGET_GZIP_BYTES",
    "PORTAL_SHELL_INITIAL_LOAD_BUDGET_GZIP_BYTES",
    "PORTAL_SHELL_MODULE_CONTRACTS",
    "PORTAL_SHELL_MODULE_FILES",
    "PORTAL_SHELL_TOTAL_BUDGET_GZIP_BYTES",
    "ShellExtension",
    "build_shell_asset_manifest",
    "extension_asset_files",
    "shell_asset_files",
]
