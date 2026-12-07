"""Search-index updates for approved catalogue resources (FR-CAT-009, FR-CAT-010).

PostgreSQL is the authority. Every function here treats the index as derived state:
a failed index write is recorded on the resource and in the audit trail, but it never
undoes or hides the successful database save.
"""

from __future__ import annotations

import logging
from typing import Any

from django.utils import timezone

from apps.audit.models import AuditOutcome, record_audit_event
from apps.core.search import CatalogueIndex, SearchNotConfigured

from .models import Resource

logger = logging.getLogger("ilmdas.catalogue.index")


def resource_document(resource: Resource) -> dict[str, Any]:
    """The searchable projection of one approved resource."""
    return {
        "id": resource.pk,
        "identifier": resource.identifier,
        "title": resource.title,
        "creator": resource.creator,
        "resource_type": resource.resource_type,
        "publication_date": resource.publication_date,
        "language": resource.language,
        "ownership": resource.ownership,
        "category": resource.category,
        "access_level": resource.access_level,
        "status": resource.status,
        "published_at": _isoformat(resource.published_at),
        "created_at": _isoformat(resource.created_at),
        "updated_at": _isoformat(resource.updated_at),
        "created_by": resource.created_by_id,
        "updated_by": resource.updated_by_id,
    }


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
    return (str(exc) or exc.__class__.__name__)[:1000]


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
    """
    catalogue_index = index or CatalogueIndex()

    if resource.status != Resource.ResourceStatus.PUBLISHED:
        try:
            catalogue_index.delete_document(str(resource.pk))
        except Exception as exc:  # cleanup failure is recorded below
            message = _error_message(exc)
            _mark_attempt(resource, Resource.IndexStatus.FAILED, error=message)
            _record_failure(resource, actor, request, message)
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
            error="Search indexing is not configured.",
            attempted_at=attempted_at,
        )
        return resource
    except Exception as exc:
        message = _error_message(exc)
        _mark_attempt(
            resource, Resource.IndexStatus.FAILED, error=message, attempted_at=attempted_at
        )
        _record_failure(resource, actor, request, message)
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

    Returns how many resources were indexed. Any Elasticsearch failure propagates so
    a command or API caller can report it; database rows are never changed by a
    failed rebuild.
    """
    catalogue_index = index or CatalogueIndex()
    resources = list(
        Resource.objects.filter(status=Resource.ResourceStatus.PUBLISHED).order_by("pk")
    )

    documents = [(str(resource.pk), resource_document(resource)) for resource in resources]
    # Recreate first, then fill. ``rebuild`` refreshes once after the last document.
    catalogue_index.rebuild(documents)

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
