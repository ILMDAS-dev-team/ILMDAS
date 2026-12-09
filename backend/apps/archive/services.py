"""Digital-object rules: register, upload with checksum, edit, remove (ILMDAS-56, ILMDAS-57).

Only digital archivists and administrators reach these (``CanUploadArchiveObject``).
Files are streamed to private object storage with their SHA-256; nothing is held in
memory. A failed upload keeps the object, with the reason, so staff can retry.
"""

from __future__ import annotations

import logging
import uuid
from typing import Any, BinaryIO, cast

from django.conf import settings
from django.core.files.uploadedfile import UploadedFile
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.audit.models import record_audit_event
from apps.catalogue.models import Resource
from apps.core.content_type import detect_mime_type
from apps.core.exceptions import ServiceUnavailable
from apps.core.storage import ObjectStorage, ObjectStorageError

from .models import DigitalObject

logger = logging.getLogger("ilmdas.archive")

K = DigitalObject.Kind

# Per kind: the detected type of an upload -> (the type it is served as, file extension).
# Containers that hold sound or picture (MP4, WebM, Ogg) are served as the object's kind.
KIND_TYPES: dict[str, dict[str, tuple[str, str]]] = {
    K.PDF: {"application/pdf": ("application/pdf", "pdf")},
    K.EPUB: {"application/epub+zip": ("application/epub+zip", "epub")},
    K.IMAGE: {
        "image/jpeg": ("image/jpeg", "jpg"),
        "image/png": ("image/png", "png"),
        "image/tiff": ("image/tiff", "tif"),
        "image/webp": ("image/webp", "webp"),
    },
    K.AUDIO: {
        "audio/mpeg": ("audio/mpeg", "mp3"),
        "audio/mp4": ("audio/mp4", "m4a"),
        "video/mp4": ("audio/mp4", "m4a"),
        "audio/ogg": ("audio/ogg", "ogg"),
        "audio/wav": ("audio/wav", "wav"),
        "video/webm": ("audio/webm", "webm"),
    },
    K.VIDEO: {
        "video/mp4": ("video/mp4", "mp4"),
        "video/webm": ("video/webm", "webm"),
        "audio/ogg": ("video/ogg", "ogv"),
    },
}

# What each kind may be called in an error message.
KIND_FORMATS: dict[str, str] = {
    K.PDF: "PDF",
    K.EPUB: "EPUB",
    K.IMAGE: "JPEG, PNG, TIFF or WebP",
    K.AUDIO: "MP3, M4A, Ogg, WAV or WebM",
    K.VIDEO: "MP4, WebM or Ogg",
}

EDITABLE_FIELDS = (
    "role",
    "label",
    "sequence",
    "access_level",
    "watermark_required",
    "rights_statement",
    "attribution",
    "source_url",
)


def max_bytes(kind: str) -> int:
    """The largest file allowed for a kind, from settings."""
    if kind == K.VIDEO:
        return settings.ARCHIVE_MAX_BYTES_VIDEO
    if kind == K.AUDIO:
        return settings.ARCHIVE_MAX_BYTES_AUDIO
    if kind == K.IMAGE:
        return settings.ARCHIVE_MAX_BYTES_IMAGE
    return settings.ARCHIVE_MAX_BYTES_DOCUMENT


def new_object_identifier() -> str:
    """Opaque and never reused, like resource identifiers."""
    return f"DO-{uuid.uuid4().hex[:16].upper()}"


def _audit(action: str, actor: Any, obj: DigitalObject, request: Any, **details: Any) -> None:
    record_audit_event(
        action=action,
        actor=actor,
        object_type="DigitalObject",
        object_id=str(obj.pk),
        details={
            "identifier": obj.identifier,
            "resource": obj.resource.identifier,
            "kind": obj.kind,
            "role": obj.role,
            "status": obj.status,
            **details,
        },
        request=request,
    )


def register_object(
    resource: Resource, data: dict[str, Any], *, actor: Any, request: Any = None
) -> DigitalObject:
    """Register a digital object against a record (ILMDAS-56). The file comes next."""
    fields = {key: data[key] for key in (*EDITABLE_FIELDS, "kind") if key in data}
    if "sequence" not in fields:
        fields["sequence"] = resource.digital_objects.count() + 1
    for _ in range(5):
        try:
            with transaction.atomic():
                obj = DigitalObject.objects.create(
                    identifier=new_object_identifier(),
                    resource=resource,
                    created_by=actor,
                    updated_by=actor,
                    **fields,
                )
            break
        except IntegrityError:  # identifier collision; try another
            continue
    else:
        raise ServiceUnavailable()
    _audit("archive.object.registered", actor, obj, request)
    return obj


def update_object(
    obj: DigitalObject, data: dict[str, Any], *, actor: Any, request: Any = None
) -> DigitalObject:
    changed = [key for key in EDITABLE_FIELDS if key in data and getattr(obj, key) != data[key]]
    for key in changed:
        setattr(obj, key, data[key])
    obj.updated_by = actor
    obj.save()
    _audit("archive.object.updated", actor, obj, request, fields=changed)
    return obj


def _fail(obj: DigitalObject, reason: str, *, actor: Any, request: Any) -> None:
    """Record a failed upload. An object that already has a complete file keeps it, so a
    failed replacement never takes a published file away from readers."""
    replacing = obj.status == DigitalObject.Status.COMPLETE and bool(obj.object_key)
    if not replacing:
        obj.status = DigitalObject.Status.FAILED
        obj.failure_reason = reason
        obj.updated_by = actor
        obj.save(update_fields=["status", "failure_reason", "updated_by", "updated_at"])
    _audit("archive.object.upload_failed", actor, obj, request, reason=reason, replacing=replacing)


def _duration_seconds(uploaded: UploadedFile) -> int | None:
    """The length of an audio or video file, when it can be read. Never fails an upload."""
    try:
        import mutagen

        uploaded.seek(0)
        info = getattr(mutagen.File(uploaded), "info", None)
        length = getattr(info, "length", None)
        return round(length) if length else None
    except Exception:  # an unreadable header only means no duration is shown
        logger.info("Could not read the duration of %s", uploaded.name)
        return None
    finally:
        uploaded.seek(0)


def upload_file(
    obj: DigitalObject,
    uploaded: UploadedFile,
    *,
    expected_sha256: str = "",
    actor: Any,
    request: Any = None,
    storage: ObjectStorage | None = None,
) -> DigitalObject:
    """Store the object's file, replacing any earlier one (ILMDAS-57).

    - A file of the wrong type or over the kind's size limit answers 400; the object is
      unchanged.
    - If the client sent a checksum and the stored file does not match, the stored copy
      is deleted and the object is marked failed (ILMDAS-211).
    - A storage failure marks the object failed and answers 503, so staff can retry.
    - A failed replacement leaves an object's published file in place.
    """
    limit = max_bytes(obj.kind)
    if not uploaded.size:
        raise ValidationError({"file": ["The file is empty."]})
    if uploaded.size > limit:
        raise ValidationError({"file": [f"This file must be at most {limit // (1024 * 1024)} MB."]})
    uploaded.seek(0)
    detected = detect_mime_type(uploaded.read(4096))
    uploaded.seek(0)
    served = KIND_TYPES[obj.kind].get(detected)
    if served is None:
        raise ValidationError({"file": [f"Upload a {KIND_FORMATS[obj.kind]} file."]})
    mime, extension = served

    # Read before storing: boto3 closes the file once it is uploaded.
    duration = _duration_seconds(uploaded) if obj.kind in (K.AUDIO, K.VIDEO) else None
    uploaded.seek(0)

    storage = storage or ObjectStorage()
    key = f"archive/{obj.resource.identifier}/{obj.identifier}/{uuid.uuid4().hex}.{extension}"
    try:
        stored = storage.put_private_stream(key, cast(BinaryIO, uploaded), content_type=mime)
    except ObjectStorageError as exc:
        _fail(obj, "Object storage was not reachable. Try again.", actor=actor, request=request)
        raise ServiceUnavailable() from exc

    if expected_sha256 and expected_sha256.strip().lower() != stored.checksum_sha256:
        storage.delete(key)
        _fail(obj, "Checksum mismatch: the file changed in transit.", actor=actor, request=request)
        raise ValidationError(
            {"sha256": ["The uploaded file does not match its checksum. Upload it again."]}
        )

    now = timezone.now()
    with transaction.atomic():
        locked = DigitalObject.objects.select_for_update().get(pk=obj.pk)
        previous = locked.object_key
        locked.object_key = key
        locked.file_name = (uploaded.name or f"{obj.identifier}.{extension}")[:255]
        locked.mime = mime
        locked.size = stored.size
        locked.sha256 = stored.checksum_sha256
        locked.uploaded_at = now
        locked.duration_seconds = duration
        locked.status = DigitalObject.Status.COMPLETE
        locked.failure_reason = ""
        locked.fixity_checked_at = now
        locked.fixity_ok = True
        locked.updated_by = actor
        locked.save()
    if previous and previous != key:
        storage.delete(previous)
    _audit(
        "archive.object.uploaded",
        actor,
        locked,
        request,
        mime=mime,
        size=stored.size,
        sha256=stored.checksum_sha256,
    )
    return locked


def delete_object(
    obj: DigitalObject, *, actor: Any, request: Any = None, storage: ObjectStorage | None = None
) -> None:
    key = obj.object_key
    _audit("archive.object.deleted", actor, obj, request)
    obj.delete()
    (storage or ObjectStorage()).delete(key)
