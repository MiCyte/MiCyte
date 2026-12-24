"""The runtime ENVELOPE: what every shell request is answered with.

The browser's shell (``static/v2_portal_shell.js``) posts a request and reads one envelope
back -- the surface it is on, its canonical address, the surface payload and the shell
composition the regions draw. A host builds the payload; this builds the frame around it,
so two hosts answer the shell in one shape. Moved from FND's ``runtime_platform`` (which
re-exports it) on 2026-11-25, for a host that is not FND -- ``local_host`` -- to answer the
same shell.
"""

from __future__ import annotations

from typing import Any

from micyte.state_machine.portal_shell import (
    GADGETS_ROOT_ROUTE,
    GADGETS_ROOT_SURFACE_ID,
    NETWORK_BROWSER_ROUTE,
    NETWORK_BROWSER_SURFACE_ID,
    NETWORK_INBOX_ROUTE,
    NETWORK_INBOX_SURFACE_ID,
    NETWORK_P2P_ROUTE,
    NETWORK_P2P_SURFACE_ID,
    NETWORK_PROFILE_ROUTE,
    NETWORK_PROFILE_SURFACE_ID,
    NETWORK_ROOT_ROUTE,
    NETWORK_ROOT_SURFACE_ID,
    PORTAL_SCOPE_DEFAULT_ID,
    PORTAL_SHELL_ENTRYPOINT_ID,
    PORTAL_SHELL_STATE_SCHEMA,
    PROFILE_ROOT_ROUTE,
    PROFILE_ROOT_SURFACE_ID,
    SYSTEM_ROOT_ROUTE,
    SYSTEM_ROOT_SURFACE_ID,
    UTILITIES_APPS_ROUTE,
    UTILITIES_APPS_SURFACE_ID,
    UTILITIES_CONTRACTS_ROUTE,
    UTILITIES_CONTRACTS_SURFACE_ID,
    UTILITIES_EXTENSIONS_ROUTE,
    UTILITIES_EXTENSIONS_SURFACE_ID,
    UTILITIES_MARKETPLACE_ROUTE,
    UTILITIES_MARKETPLACE_SURFACE_ID,
    UTILITIES_PERIPHERALS_ROUTE,
    UTILITIES_PERIPHERALS_SURFACE_ID,
    UTILITIES_PORTS_ROUTE,
    UTILITIES_PORTS_SURFACE_ID,
    UTILITIES_PUBLISHED_ROUTE,
    UTILITIES_PUBLISHED_SURFACE_ID,
    UTILITIES_ROOT_ROUTE,
    UTILITIES_ROOT_SURFACE_ID,
    UTILITIES_TOOL_EXPOSURE_ROUTE,
    UTILITIES_TOOL_EXPOSURE_SURFACE_ID,
    UTILITIES_TOOLS_ROUTE,
    UTILITIES_TOOLS_SURFACE_ID,
    UTILITIES_WALLET_ROUTE,
    UTILITIES_WALLET_SURFACE_ID,
    WORKBENCH_UI_TOOL_ROUTE,
    WORKBENCH_UI_TOOL_SURFACE_ID,
)

PORTAL_RUNTIME_ENVELOPE_SCHEMA = "mycite.v2.portal.runtime.envelope.v1"
PORTAL_RUNTIME_ENTRYPOINT_DESCRIPTOR_SCHEMA = "mycite.v2.portal.runtime_entrypoint_descriptor.v1"
PORTAL_REGION_FAMILY_CONTRACT_SCHEMA = "mycite.v2.portal.region_family_contract.v1"

PORTAL_REGION_FAMILY_REFLECTIVE_WORKSPACE = "reflective_workspace"
PORTAL_REGION_FAMILY_DIRECTIVE_PANEL = "directive_panel"
PORTAL_REGION_FAMILY_PRESENTATION_SURFACE = "presentation_surface"

SYSTEM_ROOT_SURFACE_SCHEMA = "mycite.v2.portal.system.workspace.surface.v1"
NETWORK_ROOT_SURFACE_SCHEMA = "mycite.v2.portal.network.surface.v1"
# The 2026-08-21 shell reorganization's two new roots.
GADGETS_ROOT_SURFACE_SCHEMA = "mycite.v2.portal.gadgets.surface.v1"
PROFILE_ROOT_SURFACE_SCHEMA = "mycite.v2.portal.profile.surface.v1"
NETWORK_BROWSER_SURFACE_SCHEMA = "mycite.v2.portal.network.browser.surface.v1"
NETWORK_P2P_SURFACE_SCHEMA = "mycite.v2.portal.network.p2p.surface.v1"
# The map's two new destinations (2026-08-17).
NETWORK_INBOX_SURFACE_SCHEMA = "mycite.v2.portal.network.inbox.surface.v1"
NETWORK_PROFILE_SURFACE_SCHEMA = "mycite.v2.portal.network.profile.surface.v1"
UTILITIES_ROOT_SURFACE_SCHEMA = "mycite.v2.portal.utilities.surface.v1"
UTILITIES_TOOL_EXPOSURE_SURFACE_SCHEMA = "mycite.v2.portal.utilities.tool_exposure.surface.v1"
# Phase 14b: four new surface schemas for the per-purpose Utilities split.
UTILITIES_EXTENSIONS_SURFACE_SCHEMA = "mycite.v2.portal.utilities.extensions.surface.v1"
UTILITIES_TOOLS_SURFACE_SCHEMA = "mycite.v2.portal.utilities.tools.surface.v1"
UTILITIES_PERIPHERALS_SURFACE_SCHEMA = "mycite.v2.portal.utilities.peripherals.surface.v1"
UTILITIES_WALLET_SURFACE_SCHEMA = "mycite.v2.portal.utilities.wallet.surface.v1"
UTILITIES_PORTS_SURFACE_SCHEMA = "mycite.v2.portal.utilities.ports.surface.v1"
UTILITIES_APPS_SURFACE_SCHEMA = "mycite.v2.portal.utilities.apps.surface.v1"
UTILITIES_CONTRACTS_SURFACE_SCHEMA = "mycite.v2.portal.utilities.contracts.surface.v1"
UTILITIES_PUBLISHED_SURFACE_SCHEMA = "mycite.v2.portal.utilities.published.surface.v1"
UTILITIES_MARKETPLACE_SURFACE_SCHEMA = "mycite.v2.portal.utilities.marketplace.surface.v1"
WORKBENCH_UI_TOOL_SURFACE_SCHEMA = "mycite.v2.portal.system.tools.workbench_ui.surface.v1"

PORTAL_RUNTIME_REQUIRED_ENVELOPE_KEYS = (
    "schema",
    "portal_scope",
    "requested_surface_id",
    "surface_id",
    "entrypoint_id",
    "read_write_posture",
    "reducer_owned",
    "canonical_route",
    "canonical_query",
    "canonical_url",
    "shell_state",
    "surface_payload",
    "shell_composition",
    "warnings",
    "error",
)


def _as_text(value: object) -> str:
    if value is None:
        return ""
    return str(value).strip()


#: Surfaces a HOST declares -- its own pages, which the package's maps below do not name --
#: as ``surface_id -> (route, schema)``. Read AFTER the package's own, so a declaration can
#: add a surface and never re-route one of the package's.
_HOST_SURFACES: dict[str, tuple[str, str]] = {}


def declare_host_surface(surface_id: str, *, route: str, schema: str) -> None:
    """Name a host's own surface, so its envelope carries the host's route and schema rather
    than falling back to the system root's. Declared once, at the host's import, as a
    ``ShellExtension`` is (``manifest.py``): the package holds no host's pages."""
    token, route_text, schema_text = _as_text(surface_id), _as_text(route), _as_text(schema)
    if not (token and route_text and schema_text):
        raise ValueError("a host surface needs an id, a route and a schema")
    _HOST_SURFACES[token] = (route_text, schema_text)


def surface_schema_for_surface(surface_id: str) -> str:
    mapping = {
        SYSTEM_ROOT_SURFACE_ID: SYSTEM_ROOT_SURFACE_SCHEMA,
        NETWORK_ROOT_SURFACE_ID: NETWORK_ROOT_SURFACE_SCHEMA,
        GADGETS_ROOT_SURFACE_ID: GADGETS_ROOT_SURFACE_SCHEMA,
        PROFILE_ROOT_SURFACE_ID: PROFILE_ROOT_SURFACE_SCHEMA,
        NETWORK_BROWSER_SURFACE_ID: NETWORK_BROWSER_SURFACE_SCHEMA,
        NETWORK_P2P_SURFACE_ID: NETWORK_P2P_SURFACE_SCHEMA,
        NETWORK_INBOX_SURFACE_ID: NETWORK_INBOX_SURFACE_SCHEMA,
        NETWORK_PROFILE_SURFACE_ID: NETWORK_PROFILE_SURFACE_SCHEMA,
        UTILITIES_ROOT_SURFACE_ID: UTILITIES_ROOT_SURFACE_SCHEMA,
        UTILITIES_TOOL_EXPOSURE_SURFACE_ID: UTILITIES_TOOL_EXPOSURE_SURFACE_SCHEMA,
        UTILITIES_EXTENSIONS_SURFACE_ID: UTILITIES_EXTENSIONS_SURFACE_SCHEMA,
        UTILITIES_TOOLS_SURFACE_ID: UTILITIES_TOOLS_SURFACE_SCHEMA,
        UTILITIES_PERIPHERALS_SURFACE_ID: UTILITIES_PERIPHERALS_SURFACE_SCHEMA,
        UTILITIES_WALLET_SURFACE_ID: UTILITIES_WALLET_SURFACE_SCHEMA,
        UTILITIES_PORTS_SURFACE_ID: UTILITIES_PORTS_SURFACE_SCHEMA,
        UTILITIES_APPS_SURFACE_ID: UTILITIES_APPS_SURFACE_SCHEMA,
        UTILITIES_CONTRACTS_SURFACE_ID: UTILITIES_CONTRACTS_SURFACE_SCHEMA,
        UTILITIES_PUBLISHED_SURFACE_ID: UTILITIES_PUBLISHED_SURFACE_SCHEMA,
        UTILITIES_MARKETPLACE_SURFACE_ID: UTILITIES_MARKETPLACE_SURFACE_SCHEMA,
        WORKBENCH_UI_TOOL_SURFACE_ID: WORKBENCH_UI_TOOL_SURFACE_SCHEMA,
    }
    token = _as_text(surface_id)
    if token in mapping:
        return mapping[token]
    return _HOST_SURFACES[token][1] if token in _HOST_SURFACES else SYSTEM_ROOT_SURFACE_SCHEMA


def route_for_surface(surface_id: str) -> str:
    mapping = {
        SYSTEM_ROOT_SURFACE_ID: SYSTEM_ROOT_ROUTE,
        NETWORK_ROOT_SURFACE_ID: NETWORK_ROOT_ROUTE,
        GADGETS_ROOT_SURFACE_ID: GADGETS_ROOT_ROUTE,
        PROFILE_ROOT_SURFACE_ID: PROFILE_ROOT_ROUTE,
        NETWORK_BROWSER_SURFACE_ID: NETWORK_BROWSER_ROUTE,
        NETWORK_P2P_SURFACE_ID: NETWORK_P2P_ROUTE,
        NETWORK_INBOX_SURFACE_ID: NETWORK_INBOX_ROUTE,
        NETWORK_PROFILE_SURFACE_ID: NETWORK_PROFILE_ROUTE,
        UTILITIES_ROOT_SURFACE_ID: UTILITIES_ROOT_ROUTE,
        UTILITIES_TOOL_EXPOSURE_SURFACE_ID: UTILITIES_TOOL_EXPOSURE_ROUTE,
        UTILITIES_EXTENSIONS_SURFACE_ID: UTILITIES_EXTENSIONS_ROUTE,
        UTILITIES_TOOLS_SURFACE_ID: UTILITIES_TOOLS_ROUTE,
        UTILITIES_PERIPHERALS_SURFACE_ID: UTILITIES_PERIPHERALS_ROUTE,
        UTILITIES_WALLET_SURFACE_ID: UTILITIES_WALLET_ROUTE,
        UTILITIES_PORTS_SURFACE_ID: UTILITIES_PORTS_ROUTE,
        UTILITIES_APPS_SURFACE_ID: UTILITIES_APPS_ROUTE,
        UTILITIES_CONTRACTS_SURFACE_ID: UTILITIES_CONTRACTS_ROUTE,
        UTILITIES_PUBLISHED_SURFACE_ID: UTILITIES_PUBLISHED_ROUTE,
        UTILITIES_MARKETPLACE_SURFACE_ID: UTILITIES_MARKETPLACE_ROUTE,
        WORKBENCH_UI_TOOL_SURFACE_ID: WORKBENCH_UI_TOOL_ROUTE,
    }
    token = _as_text(surface_id)
    if token in mapping:
        return mapping[token]
    return _HOST_SURFACES[token][0] if token in _HOST_SURFACES else SYSTEM_ROOT_ROUTE


def build_portal_runtime_error(*, code: str, message: str) -> dict[str, str]:
    return {
        "code": _as_text(code) or "runtime_error",
        "message": _as_text(message) or "The portal runtime could not complete the request.",
    }


def build_portal_region_family_contract(
    *,
    family: str,
    surface_id: str = "",
    compatibility_kind: str = "",
    surface_payload_kind: str = "",
    interface_body_kind: str = "",
) -> dict[str, Any]:
    family_token = _as_text(family)
    if family_token not in {
        PORTAL_REGION_FAMILY_REFLECTIVE_WORKSPACE,
        PORTAL_REGION_FAMILY_DIRECTIVE_PANEL,
        PORTAL_REGION_FAMILY_PRESENTATION_SURFACE,
    }:
        raise ValueError("family must be reflective_workspace, directive_panel, or presentation_surface")
    return {
        "schema": PORTAL_REGION_FAMILY_CONTRACT_SCHEMA,
        "family": family_token,
        "surface_id": _as_text(surface_id),
        "compatibility_kind": _as_text(compatibility_kind),
        "surface_payload_kind": _as_text(surface_payload_kind),
        "interface_body_kind": _as_text(interface_body_kind),
    }


def attach_region_family_contract(
    region: dict[str, Any] | None,
    *,
    family: str,
    surface_id: str = "",
) -> dict[str, Any]:
    normalized = dict(region or {})
    surface_payload = normalized.get("surface_payload") if isinstance(normalized.get("surface_payload"), dict) else {}
    interface_body = normalized.get("interface_body") if isinstance(normalized.get("interface_body"), dict) else {}
    normalized["family_contract"] = build_portal_region_family_contract(
        family=family,
        surface_id=_as_text(surface_id) or _as_text(surface_payload.get("surface_id")),
        compatibility_kind=_as_text(normalized.get("kind")),
        surface_payload_kind=_as_text(surface_payload.get("kind")),
        interface_body_kind=_as_text(interface_body.get("kind")),
    )
    return normalized


def build_portal_runtime_envelope(
    *,
    portal_scope: dict[str, Any] | None,
    requested_surface_id: str,
    surface_id: str,
    entrypoint_id: str,
    read_write_posture: str,
    reducer_owned: bool,
    canonical_route: str,
    canonical_query: dict[str, Any] | None,
    canonical_url: str,
    shell_state: dict[str, Any] | None,
    surface_payload: dict[str, Any] | None,
    shell_composition: dict[str, Any] | None,
    warnings: list[dict[str, Any]] | list[str] | None,
    error: dict[str, Any] | None,
) -> dict[str, Any]:
    return {
        "schema": PORTAL_RUNTIME_ENVELOPE_SCHEMA,
        "portal_scope": dict(portal_scope or {"scope_id": PORTAL_SCOPE_DEFAULT_ID, "capabilities": []}),
        "requested_surface_id": _as_text(requested_surface_id) or SYSTEM_ROOT_SURFACE_ID,
        "surface_id": _as_text(surface_id) or SYSTEM_ROOT_SURFACE_ID,
        "entrypoint_id": _as_text(entrypoint_id) or PORTAL_SHELL_ENTRYPOINT_ID,
        "read_write_posture": _as_text(read_write_posture) or "read-only",
        "reducer_owned": bool(reducer_owned),
        "canonical_route": _as_text(canonical_route) or route_for_surface(surface_id),
        "canonical_query": dict(canonical_query or {}),
        "canonical_url": _as_text(canonical_url) or route_for_surface(surface_id),
        "shell_state": dict(shell_state or {"schema": PORTAL_SHELL_STATE_SCHEMA}),
        "surface_payload": dict(surface_payload or {"schema": surface_schema_for_surface(surface_id)}),
        "shell_composition": dict(shell_composition or {}),
        "warnings": list(warnings or []),
        "error": dict(error) if isinstance(error, dict) else None,
    }


__all__ = [
    "GADGETS_ROOT_SURFACE_SCHEMA",
    "NETWORK_BROWSER_SURFACE_SCHEMA",
    "NETWORK_INBOX_SURFACE_SCHEMA",
    "NETWORK_P2P_SURFACE_SCHEMA",
    "NETWORK_PROFILE_SURFACE_SCHEMA",
    "NETWORK_ROOT_SURFACE_SCHEMA",
    "PORTAL_REGION_FAMILY_CONTRACT_SCHEMA",
    "PORTAL_REGION_FAMILY_DIRECTIVE_PANEL",
    "PORTAL_REGION_FAMILY_PRESENTATION_SURFACE",
    "PORTAL_REGION_FAMILY_REFLECTIVE_WORKSPACE",
    "PORTAL_RUNTIME_ENTRYPOINT_DESCRIPTOR_SCHEMA",
    "PORTAL_RUNTIME_ENVELOPE_SCHEMA",
    "PORTAL_RUNTIME_REQUIRED_ENVELOPE_KEYS",
    "PROFILE_ROOT_SURFACE_SCHEMA",
    "SYSTEM_ROOT_SURFACE_SCHEMA",
    "UTILITIES_APPS_SURFACE_SCHEMA",
    "UTILITIES_CONTRACTS_SURFACE_SCHEMA",
    "UTILITIES_EXTENSIONS_SURFACE_SCHEMA",
    "UTILITIES_MARKETPLACE_SURFACE_SCHEMA",
    "UTILITIES_PERIPHERALS_SURFACE_SCHEMA",
    "UTILITIES_PORTS_SURFACE_SCHEMA",
    "UTILITIES_PUBLISHED_SURFACE_SCHEMA",
    "UTILITIES_ROOT_SURFACE_SCHEMA",
    "UTILITIES_TOOLS_SURFACE_SCHEMA",
    "UTILITIES_TOOL_EXPOSURE_SURFACE_SCHEMA",
    "UTILITIES_WALLET_SURFACE_SCHEMA",
    "WORKBENCH_UI_TOOL_SURFACE_SCHEMA",
    "attach_region_family_contract",
    "build_portal_region_family_contract",
    "build_portal_runtime_envelope",
    "build_portal_runtime_error",
    "declare_host_surface",
    "route_for_surface",
    "surface_schema_for_surface",
]
