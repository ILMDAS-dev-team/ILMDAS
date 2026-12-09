"""Catalogue resource rules: stable identifiers, creation, update and audit (ILMDAS-37).

E-books are the current focus; catalogue fields will be customised later.
"""

from __future__ import annotations

import uuid
from typing import Any

from django.core.files.uploadedfile import UploadedFile
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.audit.models import record_audit_event
from apps.core.content_type import detect_mime_type
from apps.core.exceptions import ServiceUnavailable
from apps.core.storage import ObjectStorage, ObjectStorageError

from .constants import RESOURCE_IDENTIFIER_PREFIX
from .indexing import index_resource
from .models import Resource

EDITABLE_FIELDS = (
    "title",
    "creator",
    "resource_type",
    "publication_date",
    "language",
    "ownership",
    "category",
    "access_level",
    "description",
)

COVER_TYPES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
MAX_COVER_BYTES = 2 * 1024 * 1024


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


# ---- Cover image (ILMDAS-55). A record's files are digital objects (apps.archive). ----


def _read_upload(uploaded: UploadedFile, *, max_bytes: int, allowed: dict[str, str], what: str):
    """The upload's bytes and real type (from its first bytes, not its name)."""
    if uploaded.size is None or uploaded.size > max_bytes:
        raise ValidationError(
            {"file": [f"The {what} must be at most {max_bytes // (1024 * 1024)} MB."]}
        )
    body = uploaded.read()
    content_type = detect_mime_type(body)
    if content_type not in allowed:
        kinds = ", ".join(sorted(ext.upper() for ext in allowed.values()))
        raise ValidationError({"file": [f"Upload the {what} as {kinds}."]})
    return body, content_type


def _store(storage: ObjectStorage, key: str, body: bytes, content_type: str) -> None:
    try:
        storage.put_private(key, body, content_type=content_type)
    except ObjectStorageError as exc:
        raise ServiceUnavailable() from exc


def upload_cover(
    resource: Resource,
    uploaded: UploadedFile,
    *,
    actor: Any,
    request: Any = None,
    storage: ObjectStorage | None = None,
) -> Resource:
    """Store a cover image (JPEG, PNG or WebP, up to 2 MB), replacing any earlier one."""
    body, content_type = _read_upload(
        uploaded, max_bytes=MAX_COVER_BYTES, allowed=COVER_TYPES, what="cover image"
    )
    storage = storage or ObjectStorage()
    key = f"catalogue/covers/{resource.identifier}/{uuid.uuid4().hex}.{COVER_TYPES[content_type]}"
    _store(storage, key, body, content_type)
    with transaction.atomic():
        locked = Resource.objects.select_for_update().get(pk=resource.pk)
        previous = locked.cover_object_key
        locked.cover_object_key = key
        locked.cover_mime = content_type
        locked.updated_by = actor
        locked.save()
    storage.delete(previous)
    _audit("catalogue.resource.cover_uploaded", actor, locked, request, content_type=content_type)
    return locked


def remove_cover(
    resource: Resource, *, actor: Any, request: Any = None, storage: ObjectStorage | None = None
) -> Resource:
    with transaction.atomic():
        locked = Resource.objects.select_for_update().get(pk=resource.pk)
        previous = locked.cover_object_key
        if not previous:
            return locked
        locked.cover_object_key = ""
        locked.cover_mime = ""
        locked.updated_by = actor
        locked.save()
    (storage or ObjectStorage()).delete(previous)
    _audit("catalogue.resource.cover_removed", actor, locked, request)
    return locked


def read_cover(resource: Resource, *, storage: ObjectStorage | None = None) -> bytes:
    try:
        return (storage or ObjectStorage()).get_private(resource.cover_object_key)
    except ObjectStorageError as exc:
        raise ServiceUnavailable() from exc
