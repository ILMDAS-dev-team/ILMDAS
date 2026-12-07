"""Catalogue resource rules: stable identifiers, creation, update and audit (ILMDAS-37).

E-books are the current focus; catalogue fields will be customised later.
"""

from __future__ import annotations

import uuid
from typing import Any

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.audit.models import record_audit_event
from apps.core.exceptions import ServiceUnavailable

from .constants import RESOURCE_IDENTIFIER_PREFIX
from .indexing import index_resource
from .models import Resource

EDITABLE_FIELDS = (
    "title",
    "subtitle",
    "creator",
    "resource_type",
    "edition",
    "publication_date",
    "publisher",
    "place_of_publication",
    "isbn_issn",
    "language",
    "ownership",
    "category",
    "access_level",
    "number_of_pages",
    "physical_format",
    "dimensions",
    "illustrations",
    "accompanying_materials",
    "ddc_classification",
    "ddc_description",
    "abstract_description",
    "notes",
    "keywords",
)


def new_resource_identifier() -> str:
    """An opaque, unique identifier that is never reused.

    A UUID is used instead of a counter so a removed record can never free its
    identifier for a later resource.
    """
    return f"{RESOURCE_IDENTIFIER_PREFIX}-{uuid.uuid4().hex}"


def _audit(action: str, actor: Any, resource: Resource, request: Any, **details: Any) -> None:
    record_audit_event(
        action=action,
        actor=actor,
        object_type="Resource",
        object_id=str(resource.pk),
        details={
            "identifier": resource.identifier,
            "resource_type": resource.resource_type,
            "access_level": resource.access_level,
            "status": resource.status,
            **details,
        },
        request=request,
    )


def create_resource(data: dict[str, Any], *, actor: Any, request: Any = None) -> Resource:
    """Create a resource, assigning its stable identifier on the server.

    Identifier collisions are retried, and the unique constraint is the final guard.
    """
    resource: Resource | None = None
    for _ in range(5):
        try:
            with transaction.atomic():
                resource = Resource.objects.create(
                    identifier=new_resource_identifier(),
                    created_by=actor,
                    updated_by=actor,
                    **data,
                )
            break
        except IntegrityError:  # a parallel creation took the identifier; try again
            resource = None
    if resource is None:
        raise ServiceUnavailable()

    _audit("catalogue.resource.created", actor, resource, request)
    if resource.status == Resource.ResourceStatus.PUBLISHED:
        index_resource(resource, actor=actor, request=request)
    return resource


def update_resource(
    resource: Resource, data: dict[str, Any], *, actor: Any, request: Any = None
) -> Resource:
    """Edit a resource's catalogue fields. The identifier never changes."""
    with transaction.atomic():
        locked = Resource.objects.select_for_update().get(pk=resource.pk)
        changed: list[str] = []
        for field in EDITABLE_FIELDS:
            if field not in data:
                continue
            value = data[field]
            if getattr(locked, field) != value:
                setattr(locked, field, value)
                changed.append(field)
        # Record the editor even when the request repeated the current values.
        locked.updated_by = actor
        locked.save()

    _audit("catalogue.resource.updated", actor, locked, request, fields=changed)
    if locked.status == Resource.ResourceStatus.PUBLISHED:
        # An approved record is re-indexed after the row is committed. A failure is
        # recorded on the row; it never rolls back this save.
        index_resource(locked, actor=actor, request=request)
    return locked


def publish_resource(resource: Resource, *, actor: Any, request: Any = None) -> Resource:
    """Publish a draft resource. Publishing is idempotent and keeps the identifier."""
    with transaction.atomic():
        locked = Resource.objects.select_for_update().get(pk=resource.pk)
        if locked.status == Resource.ResourceStatus.PUBLISHED:
            return locked
        locked.status = Resource.ResourceStatus.PUBLISHED
        locked.published_at = timezone.now()
        locked.updated_by = actor
        locked.save()

    _audit("catalogue.resource.published", actor, locked, request)
    # Index after the database commit: the row remains authoritative if this fails.
    index_resource(locked, actor=actor, request=request)
    return locked


def reindex_resource(resource: Resource, *, actor: Any, request: Any = None) -> Resource:
    """Retry indexing for a resource after a failed attempt."""
    index_resource(resource, actor=actor, request=request)
    return resource
