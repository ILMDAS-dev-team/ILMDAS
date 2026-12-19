"""Digital-object rules: register, upload with checksum, edit, remove (ILMDAS-56, ILMDAS-57).

Only digital archivists and administrators reach these (``CanUploadArchiveObject``).
Files are streamed to private object storage with their SHA-256; nothing is held in
memory. A failed upload keeps the object, with the reason, so staff can retry.
"""

from __future__ import annotations

import logging
import re
import uuid
import zipfile
from typing import Any, BinaryIO, cast

from django.conf import settings
from django.core.files.uploadedfile import UploadedFile
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.audit.models import AuditOutcome, record_audit_event
from apps.catalogue.models import Resource
from apps.core.content_type import detect_mime_type
from apps.core.exceptions import ServiceUnavailable
from apps.core.models import ObjectReference
from apps.core.scanner import MalwareScanStatus, scan_object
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
    "format",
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


def _audit(
    action: str,
    actor: Any,
    obj: DigitalObject,
    request: Any,
    *,
    outcome: str = AuditOutcome.SUCCESS,
    **details: Any,
) -> None:
    record_audit_event(
        outcome=outcome,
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


PDF_PAGE_PATTERN = re.compile(rb"/Type\s*/Page\b")


def _extract_document_metadata(kind: str, uploaded: UploadedFile) -> tuple[int | None, bool | None]:
    """Page count for PDFs and reflowable flag for EPUBs, when readable.

    Reads the upload in chunks so a large document is not loaded into memory.
    Never fails an upload: unknown or malformed files simply leave the system
    fields empty.
    """
    try:
        if kind == K.PDF:
            uploaded.seek(0)
            pages = 0
            tail = b""
            overlap = 1024
            while True:
                chunk = uploaded.read(1024 * 1024)
                if not chunk:
                    break
                window = tail + chunk
                offset = len(tail)
                pages += sum(
                    1 for match in PDF_PAGE_PATTERN.finditer(window) if match.end() > offset
                )
                tail = window[-overlap:]
            return (pages or None), None
        if kind == K.EPUB:
            reflowable = True
            uploaded.seek(0)
            with zipfile.ZipFile(uploaded) as archive:
                package = next(
                    (name for name in archive.namelist() if name.lower().endswith(".opf")),
                    None,
                )
                if package is not None:
                    opf = archive.read(package).decode("utf-8", "ignore").lower()
                    if "pre-paginated" in opf and (
                        "fixed-layout" in opf or "rendition:layout" in opf
                    ):
                        reflowable = False
            return None, reflowable
        return None, None
    except Exception:
        # A malformed or unreadable file leaves the derived fields unknown.
        return None, (True if kind == K.EPUB else None)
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

    - An empty file, one of the wrong type or one over the kind's size limit answers 400
      and marks a new object failed with the reason; a published file is kept.
    - Replacing a file sends approved text back to review (pending).
    - If the client sent a checksum and the stored file does not match, the stored copy
      is deleted and the object is marked failed (ILMDAS-211).
    - A storage failure marks the object failed and answers 503, so staff can retry.
    - A failed replacement leaves an object's published file in place.
    """
    limit = max_bytes(obj.kind)

    def refuse(reason: str) -> ValidationError:
        # Kept on the object so the workspace shows why and offers a retry.
        _fail(obj, reason, actor=actor, request=request)
        return ValidationError({"file": [reason]})

    if not uploaded.size:
        raise refuse("The file is empty.")
    if uploaded.size > limit:
        raise refuse(f"This file must be at most {limit // (1024 * 1024)} MB.")
    uploaded.seek(0)
    detected = detect_mime_type(uploaded.read(4096))
    uploaded.seek(0)
    served = KIND_TYPES[obj.kind].get(detected)
    if served is None:
        raise refuse(f"Upload a {KIND_FORMATS[obj.kind]} file.")
    mime, extension = served

    # The ClamAV scan runs before anything is stored. Only a clean scan unlocks
    # publishing; an unavailable engine leaves the object pending and non-clean.
    uploaded.seek(0)
    scan_result = scan_object(uploaded, getattr(uploaded, "name", "") or "")
    uploaded.seek(0)
    if scan_result["status"] == MalwareScanStatus.INFECTED:
        raise refuse(f"Malware detected: {scan_result['detail']}")

    # Read before storing: boto3 closes the file once it is uploaded.
    duration = _duration_seconds(uploaded) if obj.kind in (K.AUDIO, K.VIDEO) else None
    pages, reflowable = _extract_document_metadata(obj.kind, uploaded)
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
        locked.pages = pages
        locked.reflowable = reflowable
        locked.status = DigitalObject.Status.COMPLETE
        locked.failure_reason = ""
        locked.format = locked.format or extension or obj.kind
        locked.scan_status = scan_result["status"]
        locked.scan_detail = str(scan_result.get("detail", ""))[:255]
        locked.fixity_checked_at = now
        locked.fixity_ok = True
        reference_record, _ = ObjectReference.objects.update_or_create(
            object_key=key,
            defaults={
                "reference": f"s3://{getattr(settings, 'S3_BUCKET_NAME', '') or 'ilmdas-files'}/{key}",
                "checksum_sha256": stored.checksum_sha256,
                "content_type": mime,
                "scan_status": locked.scan_status,
            },
        )
        locked.reference = reference_record
        # Text approved for the old file may not describe the new one: review it again.
        text_withdrawn = bool(previous) and locked.ocr_status == DigitalObject.OcrStatus.APPROVED
        if text_withdrawn:
            locked.ocr_status = DigitalObject.OcrStatus.PENDING
            locked.ocr_reviewed_by = None
            locked.ocr_reviewed_at = None
        locked.updated_by = actor
        locked.save()
    if previous and previous != key:
        storage.delete(previous)
    if text_withdrawn:
        _reindex(locked, actor, request)  # the old text leaves search until approved again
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


# ---- Text review (ILMDAS-60) and integrity checks (ILMDAS-57) ----

TRANSCRIPT_MAX_CHARS = 200_000


def _reindex(obj: DigitalObject, actor: Any, request: Any) -> None:
    """Refresh the record's search document, which carries its approved text."""
    from apps.catalogue.indexing import index_resource

    if obj.resource.status == Resource.ResourceStatus.PUBLISHED:
        index_resource(obj.resource, actor=actor, request=request)


def save_transcript(
    obj: DigitalObject, text: str, *, actor: Any, request: Any = None
) -> DigitalObject:
    """Store the object's text for review. New or changed text is pending until an
    archivist approves it; until then it is never searchable or shown to readers.
    """
    text = (text or "").strip()
    if len(text) > TRANSCRIPT_MAX_CHARS:
        raise ValidationError(
            {"transcript": [f"Keep the text to {TRANSCRIPT_MAX_CHARS:,} characters."]}
        )
    if text == obj.transcript:
        return obj
    was_approved = obj.ocr_status == DigitalObject.OcrStatus.APPROVED
    obj.transcript = text
    obj.ocr_status = DigitalObject.OcrStatus.PENDING if text else DigitalObject.OcrStatus.NONE
    obj.ocr_reviewed_by = None
    obj.ocr_reviewed_at = None
    obj.updated_by = actor
    obj.save()
    _audit("archive.object.transcript_saved", actor, obj, request, characters=len(text))
    if was_approved:
        _reindex(obj, actor, request)  # the old text leaves search until approved again
    return obj


def approve_transcript(obj: DigitalObject, *, actor: Any, request: Any = None) -> DigitalObject:
    """Approve the reviewed text for search and for readers who may open the file."""
    if not obj.transcript:
        raise ValidationError({"transcript": ["Add the text before approving it."]})
    if obj.ocr_status == DigitalObject.OcrStatus.APPROVED:
        return obj
    obj.ocr_status = DigitalObject.OcrStatus.APPROVED
    obj.ocr_reviewed_by = actor
    obj.ocr_reviewed_at = timezone.now()
    obj.updated_by = actor
    obj.save()
    _audit("archive.object.transcript_approved", actor, obj, request)
    _reindex(obj, actor, request)
    return obj


def check_fixity(
    obj: DigitalObject,
    *,
    actor: Any = None,
    request: Any = None,
    storage: ObjectStorage | None = None,
) -> DigitalObject:
    """Recompute the stored file's SHA-256 and compare it with the one taken at upload.

    A mismatch is kept on the object and audited as a failure, so staff can replace the
    file from a good copy. Storage being down answers 503 and changes nothing.
    """
    if not obj.has_file:
        raise ValidationError({"file": ["This object has no stored file to check."]})
    try:
        checksum, size = (storage or ObjectStorage()).checksum_private(obj.object_key)
    except ObjectStorageError as exc:
        raise ServiceUnavailable() from exc
    ok = checksum == obj.sha256 and size == obj.size
    obj.fixity_ok = ok
    obj.fixity_checked_at = timezone.now()
    obj.save(update_fields=["fixity_ok", "fixity_checked_at", "updated_at"])
    if not ok:
        logger.error("Fixity mismatch for %s (%s)", obj.identifier, obj.object_key)
    _audit(
        "archive.object.fixity_checked",
        actor,
        obj,
        request,
        outcome=AuditOutcome.SUCCESS if ok else AuditOutcome.FAILURE,
        ok=ok,
    )
    return obj


def apply_scan_result(
    obj: DigitalObject,
    *,
    status: str,
    detail: str = "",
    actor: Any = None,
    request: Any = None,
) -> DigitalObject:
    """Record the result of a ClamAV scan or an explicit administrative update.

    Uploads and ``rescan_object`` call this with the engine's truthful result;
    publishing stays blocked until the status is ``clean``.
    """
    if status not in DigitalObject.ScanStatus.values:
        raise ValidationError({"status": ["Choose pending, clean, infected or skipped."]})
    obj.scan_status = status
    obj.scan_detail = (detail or "")[:255]
    obj.updated_by = actor
    obj.save(update_fields=["scan_status", "scan_detail", "updated_by", "updated_at"])
    if obj.reference_id:
        ObjectReference.objects.filter(pk=obj.reference_id).update(scan_status=status)
    _audit(
        "archive.object.scan_updated",
        actor or "system",
        obj,
        request,
        scan_status=status,
        scan_detail=obj.scan_detail,
    )
    return obj


def rescan_object(
    obj: DigitalObject,
    *,
    actor: Any = None,
    request: Any = None,
    storage: ObjectStorage | None = None,
) -> DigitalObject:
    """Re-run the configured ClamAV scan against the stored file."""
    if not obj.has_file:
        raise ValidationError({"file": ["This object has no stored file to scan."]})
    if storage is None:
        # import locally so tests replacing the module-level class still work
        storage = ObjectStorage()
    try:
        body = storage.get_private(obj.object_key)
    except ObjectStorageError as exc:
        raise ServiceUnavailable() from exc
    result = scan_object(body, obj.file_name)
    return apply_scan_result(
        obj,
        status=result["status"],
        detail=result.get("detail", ""),
        actor=actor,
        request=request,
    )
