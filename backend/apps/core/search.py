"""Rebuildable catalogue index. The database remains the authority."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from elasticsearch import Elasticsearch


class SearchNotConfigured(RuntimeError):
    pass


CATALOGUE_MAPPINGS: dict[str, Any] = {
    "properties": {
        "identifier": {"type": "keyword"},
        "title": {
            "type": "text",
            "fields": {"keyword": {"type": "keyword", "ignore_above": 256}},
        },
        "creator": {"type": "text"},
        "resource_type": {"type": "keyword"},
        "publication_date": {"type": "keyword"},
        "language": {"type": "keyword"},
        "ownership": {"type": "keyword"},
        "category": {"type": "keyword"},
        "access_level": {"type": "keyword"},
        "status": {"type": "keyword"},
        "published_at": {"type": "date"},
        "created_at": {"type": "date"},
        "updated_at": {"type": "date"},
        "created_by": {"type": "keyword"},
        "updated_by": {"type": "keyword"},
        # Approved text of the record's files (ILMDAS-53); pending text is never indexed.
        "transcripts": {"type": "text"},
    }
}


class CatalogueIndex:
    def __init__(self, client=None, index_name: str | None = None):
        self.client = client
        self.index_name = index_name or settings.ELASTICSEARCH_INDEX

    def _client(self):
        if self.client is not None:
            return self.client
        if not settings.ELASTICSEARCH_URL:
            raise SearchNotConfigured("Elasticsearch is not configured")

        is_production = getattr(settings, "ENVIRONMENT", "development") == "production"
        if is_production and not settings.ELASTICSEARCH_URL.lower().startswith("https://"):
            raise ImproperlyConfigured("Elasticsearch connection in production must use HTTPS")

        verify_certs = getattr(settings, "ELASTICSEARCH_VERIFY_CERTS", True)
        if is_production and not verify_certs:
            raise ImproperlyConfigured(
                "Elasticsearch certificate verification must be enabled in production"
            )

        client_kwargs: dict = {
            "request_timeout": 2,
            "verify_certs": verify_certs,
        }
        api_key = getattr(settings, "ELASTICSEARCH_API_KEY", "")
        if api_key:
            client_kwargs["api_key"] = api_key
        ca_certs = getattr(settings, "ELASTICSEARCH_CA_CERTS", "")
        if ca_certs:
            client_kwargs["ca_certs"] = ca_certs

        return Elasticsearch(settings.ELASTICSEARCH_URL, **client_kwargs)

    def _guard_non_production(self) -> None:
        if getattr(settings, "ENVIRONMENT", "development") == "production":
            raise PermissionError(
                "Catalogue index rebuild and delete are disabled in production; "
                "use the approved operational runbook."
            )

    def rebuild(
        self,
        documents: Iterable[tuple[str, Mapping[str, Any]]] | None = None,
    ) -> int:
        """Recreate the index, optionally filling it from authoritative database rows."""
        self._guard_non_production()
        client = self._client()
        if client.indices.exists(index=self.index_name):
            client.indices.delete(index=self.index_name)
        client.indices.create(
            index=self.index_name,
            settings={"number_of_shards": 1, "number_of_replicas": 0},
            mappings=CATALOGUE_MAPPINGS,
        )

        count = 0
        for document_id, document in documents or ():
            self.index_document(document_id, document, refresh=False)
            count += 1
        if count:
            self.refresh()
        return count

    def index_document(
        self,
        document_id: str | int,
        document: Mapping[str, Any],
        *,
        refresh: bool = True,
    ) -> None:
        """Create or replace one catalogue document."""
        self._client().index(
            index=self.index_name,
            id=str(document_id),
            document=dict(document),
            refresh=refresh,
        )

    # Short aliases keep the domain code and one-off scripts readable.
    def index(self, document_id: str | int, document: Mapping[str, Any], **kwargs) -> None:
        self.index_document(document_id, document, **kwargs)

    def delete_document(self, document_id: str | int, *, refresh: bool = True) -> None:
        """Remove one catalogue document. A missing document is not an error."""
        client = self._client()
        try:
            client.delete(index=self.index_name, id=str(document_id), refresh=refresh)
        except Exception as exc:
            # Elasticsearch reports a missing document as 404. Deletion is idempotent:
            # if it is already gone, the desired state has been reached.
            if getattr(exc, "status_code", None) != 404 and "NotFound" not in type(exc).__name__:
                raise

    def remove(self, document_id: str | int, **kwargs) -> None:
        self.delete_document(document_id, **kwargs)

    def refresh(self) -> None:
        self._client().indices.refresh(index=self.index_name)

    def search(self, query: str, *, size: int = 20) -> list[dict[str, Any]]:
        """Search approved records. This is the index contract, not a public API."""
        response = self._client().search(
            index=self.index_name,
            size=size,
            query={"multi_match": {"query": query, "fields": ["title^3", "creator", "identifier"]}},
        )
        return [hit.get("_source", {}) for hit in response.get("hits", {}).get("hits", [])]

    def delete(self) -> None:
        self._guard_non_production()
        self._client().indices.delete(index=self.index_name)

    def health(self) -> dict:
        if not settings.ELASTICSEARCH_URL and self.client is None:
            return {"ok": False, "detail": "not configured"}
        try:
            client = self._client()
            if hasattr(client, "ping") and not client.ping():
                return {"ok": False, "detail": "unreachable"}
        except Exception:
            return {"ok": False, "detail": "unreachable"}
        return {"ok": True, "detail": "reachable"}
