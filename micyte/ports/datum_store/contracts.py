"""System datum store PORT PROTOCOLS.

The datum-document value types (``AuthoritativeDatumDocument`` and friends) now
live in ``packages/core/datum_documents.py`` so that ``core`` no longer imports
``ports`` (see ``core/forbidden_dependencies.md``). This module defines only the
port *protocols* over those core value types, and re-exports the value types for
backward compatibility with existing ``ports.datum_store`` importers.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from typing import Any, Protocol, runtime_checkable

from micyte.core.datum_documents import (
    AUTHORITATIVE_DATUM_DOCUMENT_CATALOG_SCHEMA,
    AUTHORITATIVE_DATUM_DOCUMENT_ROW_SCHEMA,
    AUTHORITATIVE_DATUM_DOCUMENT_SCHEMA,
    PUBLICATION_PROFILE_BASICS_WRITE_RESULT_SCHEMA,
    PUBLICATION_TENANT_SUMMARY_SOURCE_SCHEMA,
    SYSTEM_DATUM_RESOURCE_WORKBENCH_SCHEMA,
    AuthoritativeDatumDocument,
    AuthoritativeDatumDocumentCatalogResult,
    AuthoritativeDatumDocumentIndexResult,
    AuthoritativeDatumDocumentRequest,
    AuthoritativeDatumDocumentRow,
    AuthoritativeDatumDocumentSummary,
    JsonScalar,
    JsonValue,
    PublicationProfileBasicsWriteRequest,
    PublicationProfileBasicsWriteResult,
    PublicationTenantSummaryRequest,
    PublicationTenantSummaryResult,
    PublicationTenantSummarySource,
    SystemDatumResourceRow,
    SystemDatumStoreRequest,
    SystemDatumWorkbenchResult,
)

__all__ = [
    "AUTHORITATIVE_DATUM_DOCUMENT_CATALOG_SCHEMA",
    "AUTHORITATIVE_DATUM_DOCUMENT_ROW_SCHEMA",
    "AUTHORITATIVE_DATUM_DOCUMENT_SCHEMA",
    "PUBLICATION_PROFILE_BASICS_WRITE_RESULT_SCHEMA",
    "PUBLICATION_TENANT_SUMMARY_SOURCE_SCHEMA",
    "SYSTEM_DATUM_RESOURCE_WORKBENCH_SCHEMA",
    "AuthoritativeDatumDocument",
    "AuthoritativeDatumDocumentCatalogResult",
    "AuthoritativeDatumDocumentIndexResult",
    "AuthoritativeDatumDocumentMutationPort",
    "AuthoritativeDatumDocumentPort",
    "AuthoritativeDatumDocumentRequest",
    "AuthoritativeDatumDocumentRow",
    "AuthoritativeDatumDocumentSummary",
    "DocumentIndexPort",
    "EngineStorePort",
    "JsonScalar",
    "JsonValue",
    "PublicationProfileBasicsWritePort",
    "PublicationProfileBasicsWriteRequest",
    "PublicationProfileBasicsWriteResult",
    "PublicationTenantSummaryPort",
    "PublicationTenantSummaryRequest",
    "PublicationTenantSummaryResult",
    "PublicationTenantSummarySource",
    "SystemDatumResourceRow",
    "SystemDatumStorePort",
    "SystemDatumStoreRequest",
    "SystemDatumWorkbenchResult",
]


@runtime_checkable
class SystemDatumStorePort(Protocol):
    def read_system_resource_workbench(self, request: SystemDatumStoreRequest) -> SystemDatumWorkbenchResult:
        """Read the canonical system datum workbench surface."""


@runtime_checkable
class AuthoritativeDatumDocumentPort(Protocol):
    """What a caller needs to read documents, in the three shapes callers ask for.

    The whole catalog, the rows-free index, and one document — three questions with
    three costs, and a caller picks by what it is going to do with the answer. All
    three belong to the port because callers already require all three: the portal
    shell and the workbench read the index, the datum grid reads one document, and
    only a full export reads the catalog.

    They were added to the SQL adapter alone, so the port stopped describing what
    callers require and a store built to the port raised ``AttributeError`` on a
    method the type said nothing about. An adapter with no blob problem implements
    the two cheaply over its own catalog read — the projection is what the SQL
    adapter's index table caches, not a different answer.
    """

    def read_authoritative_datum_documents(
        self,
        request: AuthoritativeDatumDocumentRequest,
    ) -> AuthoritativeDatumDocumentCatalogResult:
        """Read authoritative datum documents from canonical system and sandbox sources."""

    def read_document_index(
        self,
        request: AuthoritativeDatumDocumentRequest,
    ) -> AuthoritativeDatumDocumentIndexResult:
        """Every document's metadata, without its rows."""

    def read_authoritative_document(
        self,
        *,
        tenant_id: str,
        document_id: str,
        allow_catalog_fallback: bool = True,
    ) -> AuthoritativeDatumDocument | None:
        """One document with its rows, or ``None`` when the store does not hold it."""


@runtime_checkable
class AuthoritativeDatumDocumentMutationPort(AuthoritativeDatumDocumentPort, Protocol):
    def read_document_version_identity(
        self,
        *,
        tenant_id: str,
        document_id: str,
    ) -> dict[str, JsonValue] | None:
        """Read one authoritative document version identity without mutating the catalog."""

    def replace_authoritative_document(
        self,
        *,
        tenant_id: str,
        document_id: str,
        updated_document: AuthoritativeDatumDocument,
    ) -> AuthoritativeDatumDocumentCatalogResult:
        """Persist one fully materialized authoritative document replacement transactionally."""

    def delete_authoritative_document(
        self,
        *,
        tenant_id: str,
        document_id: str,
    ) -> AuthoritativeDatumDocumentCatalogResult:
        """Remove one authoritative document from the catalog transactionally."""


@runtime_checkable
class DocumentIndexPort(Protocol):
    """What a store HOLDS — by sandbox, by name, by holder — answered from its index,
    never by reading a document.

    Tools asked every one of these in raw SQL against one adapter's private connection,
    which is the one kind of question a store that is not that SQLite file could never be
    asked. ``msn_id`` narrows only when it is given; nothing here consults the request's
    instance scope (``document_id_for`` does, and says how)."""

    def sandbox_names(self, *, tenant_id: str, msn_id: str = "") -> tuple[str, ...]:
        """Every sandbox the store holds — one instance's, given ``msn_id`` — sorted."""

    def sandbox_holders(self, *, tenant_id: str, sandbox: str, name: str = "") -> frozenset[str]:
        """The msns holding a document in ``sandbox`` (called ``name``, when given). Raises
        when there is no store to ask: "could not say" is not "nobody"."""

    def sandboxes_holding(self, *, tenant_id: str, name: str) -> list[tuple[str, str]]:
        """``(msn, sandbox)`` for every sandbox holding a document called ``name``, sorted."""

    def document_ids_by_name(
        self, *, tenant_id: str, sandbox: str, names: Iterable[str] | None = None,
        msn_id: str = "",
    ) -> dict[str, str]:
        """``{name: document_id}`` in one sandbox — every document, or only ``names``."""

    def anchor_document_id(self, *, tenant_id: str, sandbox: str, msn_id: str = "") -> str:
        """The sandbox's anchor, by its flag; ``""`` when it holds none."""

    def document_id_for(self, *, tenant_id: str, sandbox: str, name: str, msn_id: str = "") -> str:
        """One document's id by ``(msn, sandbox, name)``, the scope disambiguating (never
        narrowing) a sandbox several instances hold; ``""`` when absent."""

    def document_versions_by_name(
        self, *, tenant_id: str, sandbox: str, names: Iterable[str], msn_id: str = "",
    ) -> dict[str, tuple[str, str]]:
        """``{name: (document_id, version_hash)}`` for the names asked for."""

    def count_document_rows(self, *, tenant_id: str, document_id: str) -> int:
        """How many rows a document holds, without reading them."""

    def memo_stamp(self) -> tuple[int, int] | None:
        """A version of the whole store that moves on every write; ``None`` when unreadable."""


@runtime_checkable
class EngineStorePort(AuthoritativeDatumDocumentPort, DocumentIndexPort, Protocol):
    """Everything a tool may ask of the store its engine hands it (``Engine.store``).

    The interface a native core would have to answer to replace the SQLite adapter beneath
    every tool: `test_tools_are_handed_the_engine` refuses a tool calling a store method this
    does not declare, and `test_the_engine_store_port_is_what_the_store_answers` holds the
    SQLite adapter to it."""

    def read_documents_by_sandbox(
        self, *, tenant_id: str, sandbox: str, msn_id: str = "", max_payload_bytes: int = 0,
    ) -> tuple[AuthoritativeDatumDocument, ...]:
        """Every document in one sandbox, with its rows."""

    def iter_document_rows_by_sandbox(
        self, *, tenant_id: str, sandbox: str, msn_id: str = "",
    ) -> Iterator[tuple[str, str, Any]]:
        """``(document_id, datum_address, raw)`` for every row in one sandbox, streamed."""

    def read_document_version_identity(
        self, *, tenant_id: str, document_id: str,
    ) -> dict[str, Any] | None:
        """One document's version identity, read in the statement that reads its rows."""

    def read_artifact_document(
        self, *, tenant_id: str, document_id: str,
    ) -> AuthoritativeDatumDocument | None:
        """One artifact (``art.``) document — a file kept as datum."""

    def list_artifact_documents(
        self, *, tenant_id: str, msn_id: str = "",
    ) -> tuple[dict[str, Any], ...]:
        """Every artifact's metadata, without its bytes."""

    def artifacts_filed_in(
        self, *, tenant_id: str, msn_id: str, sandbox: str, slot: str = "",
    ) -> dict[str, dict[str, Any]]:
        """The artifacts filed on one sandbox's tree (in one slot, when given)."""

    def replace_single_document_efficient(
        self, *, tenant_id: str, prior_document_id: str | None,
        updated_document: AuthoritativeDatumDocument,
    ) -> None:
        """The one WRITE a tool makes through its engine: a hosted instance's own profile,
        saved from Director (`micyte/tools/_client_profile.py`). Every other write goes
        through a host's write doors."""


@runtime_checkable
class PublicationTenantSummaryPort(Protocol):
    def read_publication_tenant_summary(
        self,
        request: PublicationTenantSummaryRequest,
    ) -> PublicationTenantSummaryResult:
        """Read one publication-backed tenant profile projection without writes."""


@runtime_checkable
class PublicationProfileBasicsWritePort(Protocol):
    def write_publication_profile_basics(
        self,
        request: PublicationProfileBasicsWriteRequest,
    ) -> PublicationProfileBasicsWriteResult:
        """Apply one bounded publication-backed profile basics write with read-after-write confirmation."""
