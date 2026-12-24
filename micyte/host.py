"""What a host may use of micyte beyond its public modules, named in one table.

A host (the service that runs instances for others, or anyone's own server) builds on
helpers that live in micyte's private modules: the sqlite door, the document readers, the
package catalogue, the tool registry. Reaching into ``micyte.tools._viewscope`` for them
made every private module a contract nobody had written down, so a module could not be
moved or rewritten (for instance, beneath a faster core) without breaking a host it never
knew about. This module writes that contract down. A host imports these names from here:

    from micyte.host import read_document, sqlite_uri

and nothing from a module whose name starts with ``_``.

**Resolved when asked.** A name is looked up in its owning module each time it is imported
from here (PEP 562 ``__getattr__``), never copied at import. So an import inside a function
still sees a test's patch of the owning module, as it did when it imported from that module
directly.

**A name here is a promise.** Removing or changing one breaks the hosts that use it, so it
is done on purpose, in a release that says so. Adding one is how a host gets a new helper.
Every name is public in spelling: four helpers whose own names were private or too generic
for a shared table are listed under clearer ones (``get_tool`` is the registry's ``get``).
"""

from __future__ import annotations

from importlib import import_module
from typing import Any

#: name a host imports -> (owning module, its name there)
_TABLE: dict[str, tuple[str, str]] = {}


def _offer(module: str, *names: str, **renamed: str) -> None:
    for name in names:
        _TABLE[name] = (module, name)
    for public, own in renamed.items():
        _TABLE[public] = (module, own)


# The sqlite door: a store's file opened, read-only by default, through one URI builder.
_offer("micyte.adapters.sql._sqlite", "connect_sqlite", "dumps_json", "open_sqlite", "sqlite_uri")
_offer("micyte.adapters.sql._store_snapshot", "consistent_copy")

# Reading documents and the local domain.
_offer("micyte.tools._viewscope", "INSTANCE_KINDS", "build_viewscope_payload", "lcl_options",
       "local_domain_document_id", "read_document", "read_local_domain_log",
       row_values="_row_values")
_offer("micyte.tools._archetype", "document_archetypes", "read_sandbox_catalog",
       "read_sandboxes_catalog")
_offer("micyte.tools._sandboxes", "instance_msn_and_sandboxes", "sandbox_document_names",
       "sandboxes_worked_in")
_offer("micyte.tools._sources", "sourced_document")
_offer("micyte.tools._requirements", "structural_document_names")
_offer("micyte.tools._composition", "composed_ids")
_offer("micyte.tools._address_space", "address_space_for")
_offer("micyte.tools._node_names", "name_index_for")
_offer("micyte.tools._samras_domain", "build_samras_domain_payload")
_offer("micyte.tools._domain_reading", "ACTIONS_LABEL", "action_reference", "actions_index",
       "read_writings")
_offer("micyte.tools._shared.utilities", "as_text", "row_head")

# Dates and places.
_offer("micyte.tools._hops_dates", "chrono_authority", "day_to_hops_token", "hops_token_to_date",
       "hops_token_to_datetime",
       "moment_to_hops_token", "stamp_at", "specificity_of", "event_bounds", "STAMP_CYCLE",
       "STAMP_DAY", "STAMP_MINUTE", "SECONDS_PER_DAY")
_offer("micyte.tools._place", "communities_of", "counties_of", "humanise")
_offer("micyte.tools._ics", "event_ics", "filename_for")

# Packages, tools and what they declare.
_offer("micyte.tools._packages", "LocalPackageSource", "build_package", "catalogue",
       "micyte_packages", "register_host_package", extension_package="_extension")
_offer("micyte.tools._packages_manifest", "OfficialPackageSource", "declaration_digest",
       "manifest_of", "package_to_dict", "packages_from_manifest")
_offer("micyte.tools._registry", "TOOL_REGISTRY", "declared_writes",
       get_tool="get", register_tool="register")
_offer("micyte.tools._declared_hub", "AppDeclaration", "AppVariant", "Family", "declared_hub",
       "register_app_variant", "relabel_app_variant")

# A client's profile, the services offered, instruments and consumption.
_offer("micyte.tools._client_profile", "EDITABLE_FIELDS", "read_client_profile",
       "save_client_profile")
_offer("micyte.tools._services", "labels_for", "offered_services", "services_from_selection")
_offer("micyte.tools._instruments", "INSTRUMENTS", "INSTRUMENTS_BY_ID", "instrument")
_offer("micyte.tools._consumption", "batch_consumption", "contract_spans")

# Export.
_offer("micyte.tools._export", "ADDRESS_FIELDS", "ExportSpec", "MAX_EXPORT_ROWS", "rows_for",
       "table_csv", "to_csv")

__all__ = sorted(_TABLE)


def owner(name: str) -> tuple[str, str]:
    """The module that owns ``name`` and its name there."""
    return _TABLE[name]


def __getattr__(name: str) -> Any:
    try:
        module, own = _TABLE[name]
    except KeyError:
        raise AttributeError(f"micyte.host offers no {name!r}; see its table") from None
    return getattr(import_module(module), own)


def __dir__() -> list[str]:
    return [*__all__, "owner"]
