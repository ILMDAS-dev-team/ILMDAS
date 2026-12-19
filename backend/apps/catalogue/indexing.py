"""Search-index updates for approved catalogue resources (FR-CAT-009, FR-CAT-010).

PostgreSQL is the authority. Every function here treats the index as derived state:
a failed index write is recorded on the resource and in the audit trail, but it never
undoes or hides the successful database save.
"""

from __future__ import annotations

import logging
from typing import Any

from django.core.exceptions import ImproperlyConfigured
from django.utils import timezone

from apps.audit.models import AuditOutcome, record_audit_event
from apps.core.search import CatalogueIndex, SearchNotConfigured

from .models import Resource

logger = logging.getLogger("ilmdas.catalogue.index")

SEARCH_NOT_CONFIGURED_MESSAGE = "Search indexing is not configured."
SAFE_INDEX_ERROR = "Search indexing failed. An administrator can retry it."
SAFE_REBUILD_ERROR = "The catalogue index rebuild failed. Check the server logs."


def resource_document(resource: Resource) -> dict[str, Any]:
    """The searchable projection of one approved resource."""
    return {
        "identifier": resource.identifier,
        "title": resource.title,
        "subtitle": resource.subtitle,
        "creator": resource.creator,
        "resource_type": resource.resource_type,
        "publication_date": resource.publication_date,
        "publication_year": resource.publication_year,
        "publisher": resource.publisher,
        "place_of_publication": resource.place_of_publication,
        "series_name": resource.series_name,
        "series_volume": resource.series_volume,
        "tags": resource.tags,
        "target_audience": resource.target_audience,
        "reading_level": resource.reading_level,
        "language": resource.language,
        "category": resource.category,
        "categories": resource.subject_codes,
        "access_level": resource.access_level,
        "access_scope": resource.access_scope,
        "acquisition_model": resource.acquisition_model,
        "file_format": resource.file_format,
        "edition_statement": resource.edition_statement,
        "e_isbn": resource.e_isbn,
        "doi": resource.doi,
        "oclc_number": resource.oclc_number,
        "lcsh_headings": resource.lcsh_headings,
        "mesh_headings": resource.mesh_headings,
        "ddc_classification": resource.ddc_classification,
        "lc_call_number": resource.lc_call_number,
        "summary": resource.summary,
        "table_of_contents": resource.table_of_contents,
        "license_statement": resource.license_statement,
        "creative_commons_uri": resource.creative_commons_uri,
        "screen_reader_ready": resource.screen_reader_ready,
        "has_alt_text": resource.has_alt_text,
        "tagged_pdf": resource.tagged_pdf,
        "wcag_level": resource.wcag_level,
        "published_at": _isoformat(resource.published_at),
        "transcripts": approved_transcripts(resource),
    }


def approved_transcripts(resource: Resource) -> str:
    """The approved text of the record's public files (ILMDAS-53, ILMDAS-60). Text still
    pending review is never indexed."""
    from apps.archive.models import DigitalObject, deliverable

    texts = deliverable(resource.digital_objects.all()).filter(
        ocr_status=DigitalObject.OcrStatus.APPROVED
    )
    return "\n\n".join(texts.values_list("transcript", flat=True))


def _isoformat(value) -> str | None:
    return value.isoformat() if value is not None else None


def _mark_attempt(
    resource: Resource,
    status: str,
    *,
    error: str = "",
    indexed_at=None,
    attempted_at=None,
) -> None:
    """Persist indexing state without touching the material ``updated_at`` value."""
    attempted_at = attempted_at or timezone.now()
    fields: dict[str, Any] = {
        "index_status": status,
        "index_error": error,
        "last_index_attempt_at": attempted_at,
    }
    if indexed_at is not None:
        fields["indexed_at"] = indexed_at
    Resource.objects.filter(pk=resource.pk).update(**fields)

    # Keep the in-memory instance returned to the API consistent with the row.
    for field, value in fields.items():
        setattr(resource, field, value)


def _record_failure(resource: Resource, actor: Any, request: Any, error: str) -> None:
    logger.warning(
        "catalogue index update failed resource=%s identifier=%s error=%s",
        resource.pk,
        resource.identifier,
        error,
    )
    record_audit_event(
        action="catalogue.index.failed",
        actor=actor or "system",
        object_type="Resource",
        object_id=str(resource.pk),
        details={"identifier": resource.identifier, "error": error},
        request=request,
        outcome=AuditOutcome.FAILURE,
    )


def _error_message(exc: Exception) -> str:
    """Full error text for logs and the audit trail only."""
    return (str(exc) or exc.__class__.__name__)[:1000]


def _safe_error_message(exc: Exception) -> str:
    """A short message safe to expose through the API and staff UI."""
    if isinstance(exc, SearchNotConfigured):
        return SEARCH_NOT_CONFIGURED_MESSAGE
    if isinstance(exc, PermissionError):
        return "Catalogue index rebuild is not permitted in this environment."
    return SAFE_INDEX_ERROR


def index_resource(
    resource: Resource,
    *,
    actor: Any = None,
    request: Any = None,
    index: CatalogueIndex | None = None,
) -> Resource:
    """Index one approved resource, or remove it again when it is still a draft.

    A failure is observable through ``index_status``/``index_error`` and an audit
    record with a failure outcome. The caller must not roll back the saved row.

    The row is re-read immediately before the document is built. A slower index
    write for an older edit therefore cannot overwrite a newer committed edit.
    """
    catalogue_index = index or CatalogueIndex()

    try:
        resource.refresh_from_db()
    except Resource.DoesNotExist:
        return resource

    if resource.status != Resource.ResourceStatus.PUBLISHED:
        try:
            catalogue_index.delete_document(str(resource.pk))
        except SearchNotConfigured:
            # A draft is not supposed to have an index document. Without a search
            # backend there is nothing to remove, and this is not a failure.
            _mark_attempt(resource, Resource.IndexStatus.NOT_INDEXED)
        except Exception as exc:  # cleanup failure is recorded below
            _mark_attempt(resource, Resource.IndexStatus.FAILED, error=_safe_error_message(exc))
            _record_failure(resource, actor, request, _error_message(exc))
        else:
            _mark_attempt(resource, Resource.IndexStatus.NOT_INDEXED)
        return resource

    attempted_at = timezone.now()
    try:
        catalogue_index.index_document(str(resource.pk), resource_document(resource))
    except SearchNotConfigured:
        # Local and test environments may run without a search node. The record is
        # still safe and the status is visible; only a configured backend failure is
        # written to the security audit trail.
        _mark_attempt(
            resource,
            Resource.IndexStatus.FAILED,
            error=SEARCH_NOT_CONFIGURED_MESSAGE,
            attempted_at=attempted_at,
        )
        return resource
    except Exception as exc:
        _mark_attempt(
            resource,
            Resource.IndexStatus.FAILED,
            error=_safe_error_message(exc),
            attempted_at=attempted_at,
        )
        _record_failure(resource, actor, request, _error_message(exc))
        return resource

    _mark_attempt(
        resource,
        Resource.IndexStatus.INDEXED,
        indexed_at=attempted_at,
        attempted_at=attempted_at,
    )
    return resource


def rebuild_index(index: CatalogueIndex | None = None) -> int:
    """Recreate the index from the approved rows in PostgreSQL.

    Returns how many resources were indexed. If the rebuild fails after the index
    was touched, every approved row is marked ``failed`` so the UI never reports a
    stale ``indexed`` state for a document that did not reach the new index. The
    resource rows themselves are not deleted or otherwise changed.
    """
    catalogue_index = index or CatalogueIndex()
    resources = list(
        Resource.objects.filter(status=Resource.ResourceStatus.PUBLISHED).order_by("pk")
    )

    documents = [(str(resource.pk), resource_document(resource)) for resource in resources]
    try:
        # Recreate first, then fill. ``rebuild`` refreshes once after the last document.
        catalogue_index.rebuild(documents)
    except (SearchNotConfigured, PermissionError, ImproperlyConfigured):
        # The index was not touched, so the existing statuses are still accurate.
        raise
    except Exception as exc:
        logger.warning("catalogue index rebuild failed error=%s", _error_message(exc))
        _mark_rebuild_failed(resources, SAFE_REBUILD_ERROR)
        raise

    indexed_at = timezone.now()
    if resources:
        Resource.objects.filter(pk__in=[resource.pk for resource in resources]).update(
            index_status=Resource.IndexStatus.INDEXED,
            index_error="",
            indexed_at=indexed_at,
            last_index_attempt_at=indexed_at,
        )
        for resource in resources:
            resource.index_status = Resource.IndexStatus.INDEXED
            resource.index_error = ""
            resource.indexed_at = indexed_at
            resource.last_index_attempt_at = indexed_at
    return len(resources)


def _mark_rebuild_failed(resources: list[Resource], message: str) -> None:
    """Mark approved rows as failed after a rebuild stopped partway through."""
    if not resources:
        return
    failed_at = timezone.now()
    Resource.objects.filter(pk__in=[resource.pk for resource in resources]).update(
        index_status=Resource.IndexStatus.FAILED,
        index_error=message,
        last_index_attempt_at=failed_at,
    )
    for resource in resources:
        resource.index_status = Resource.IndexStatus.FAILED
        resource.index_error = message
        resource.last_index_attempt_at = failed_at
