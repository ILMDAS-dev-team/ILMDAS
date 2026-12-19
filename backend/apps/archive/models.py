"""Digital objects: the stored files behind a catalogue record (Module 6, ILMDAS-8).

One catalogue ``Resource`` has zero or more digital objects (SRS v1.1 §7.1 and §7.3,
ILMDAS-40): an e-book PDF, the parts of a recording, a preservation master scan and its
access copy. Each object is registered by an archivist (ILMDAS-56), and its file is
stored privately with a SHA-256 checksum and technical metadata (ILMDAS-57).

The public catalogue only offers *deliverable* objects: complete access copies of a
published record. Masters stay with staff (SRS FR-ARC-008).
"""

from __future__ import annotations

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from apps.catalogue.models import Resource


class DigitalObject(models.Model):
    class Kind(models.TextChoices):
        PDF = "pdf", "PDF document"
        EPUB = "epub", "EPUB e-book"
        IMAGE = "image", "Image or scan"
        AUDIO = "audio", "Audio"
        VIDEO = "video", "Video"

    class Role(models.TextChoices):
        ACCESS = "access", "Access copy"
        MASTER = "master", "Preservation master"

    class Status(models.TextChoices):
        PENDING = "pending", "Awaiting upload"
        COMPLETE = "complete", "Complete"
        FAILED = "failed", "Failed"

    class OcrStatus(models.TextChoices):
        NONE = "none", "No OCR"
        PENDING = "pending", "Pending review"
        APPROVED = "approved", "Approved for search"

    class ScanStatus(models.TextChoices):
        PENDING = "pending", "Not yet scanned"
        CLEAN = "clean", "Scan clean"
        INFECTED = "infected", "Malware detected"
        SKIPPED = "skipped", "Scan skipped"

    identifier = models.CharField(max_length=40, unique=True, editable=False)
    resource = models.ForeignKey(Resource, on_delete=models.PROTECT, related_name="digital_objects")
    reference = models.ForeignKey(
        "core.ObjectReference",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="digital_objects",
    )
    kind = models.CharField(max_length=16, choices=Kind.choices)
    format = models.CharField(max_length=32, blank=True)
    role = models.CharField(max_length=16, choices=Role.choices, default=Role.ACCESS)
    label = models.CharField(
        max_length=120,
        blank=True,
        help_text='Shown when a record has several files, e.g. "Part 1".',
    )
    sequence = models.PositiveIntegerField(default=0)

    # The file, in private object storage. Only its key is kept here.
    object_key = models.CharField(max_length=255, blank=True, editable=False)
    file_name = models.CharField(max_length=255, blank=True, editable=False)
    mime = models.CharField(max_length=64, blank=True, editable=False)
    size = models.PositiveBigIntegerField(default=0, editable=False)
    sha256 = models.CharField(max_length=64, blank=True, editable=False)
    uploaded_at = models.DateTimeField(null=True, blank=True, editable=False)

    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.PENDING, db_index=True
    )
    failure_reason = models.CharField(max_length=255, blank=True)
    scan_status = models.CharField(
        max_length=16, choices=ScanStatus.choices, default=ScanStatus.PENDING, db_index=True
    )
    scan_detail = models.CharField(max_length=255, blank=True)

    # Technical metadata (SRS FR-CAT-007), filled in when it can be read from the file.
    duration_seconds = models.PositiveIntegerField(null=True, blank=True)
    pages = models.PositiveIntegerField(null=True, blank=True)
    # EPUBs are reflowable unless the package declares a fixed/pre-paginated layout;
    # PDFs are fixed-layout documents, so this stays null for them.
    reflowable = models.BooleanField(null=True, blank=True)
    width = models.PositiveIntegerField(null=True, blank=True)
    height = models.PositiveIntegerField(null=True, blank=True)

    # Blank: the record's access level applies.
    access_level = models.CharField(
        max_length=16, choices=Resource.AccessLevel.choices, blank=True, default=""
    )
    watermark_required = models.BooleanField(default=False)
    ocr_status = models.CharField(max_length=16, choices=OcrStatus.choices, default=OcrStatus.NONE)
    # The object's text: machine OCR once a provider is approved (ILMDAS-235), or a
    # transcription an archivist types or pastes. Only approved text is searchable
    # (ILMDAS-60, ILMDAS-53); editing approved text sends it back for review.
    transcript = models.TextField(blank=True)
    ocr_reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    ocr_reviewed_at = models.DateTimeField(null=True, blank=True)

    # Rights, shown on the public page for open-licence works.
    rights_statement = models.CharField(max_length=120, blank=True)
    attribution = models.CharField(max_length=255, blank=True)
    source_url = models.URLField(max_length=500, blank=True)

    fixity_checked_at = models.DateTimeField(null=True, blank=True)
    fixity_ok = models.BooleanField(null=True, blank=True)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["sequence", "id"]
        indexes = [models.Index(fields=["resource", "status", "role"])]

    def __str__(self) -> str:
        return f"{self.identifier} ({self.get_kind_display()})"

    @property
    def has_file(self) -> bool:
        return bool(self.object_key)

    @property
    def is_deliverable(self) -> bool:
        """A complete access copy: what the public catalogue may offer."""
        return (
            self.status == self.Status.COMPLETE
            and self.role == self.Role.ACCESS
            and bool(self.object_key)
        )

    @property
    def effective_access_level(self) -> str:
        return self.access_level or self.resource.access_level

    @property
    def scan_label(self) -> str:
        return self.get_scan_status_display()

    def save(self, *args, **kwargs) -> None:
        """A digital object is only valid for a digital-capable resource type."""
        if self.resource_id:
            from apps.catalogue.taxonomy import type_flags

            _is_physical, is_digital = type_flags(self.resource)
            if not is_digital:
                raise ValidationError(
                    {"resource": "This resource type does not allow digital objects."}
                )
            configured_type = getattr(self.resource, "resource_type_ref", None)
            if configured_type is not None and configured_type.allowed_formats:
                allowed = set(configured_type.allowed_formats)
                candidates = {self.kind, self.format}
                if not (allowed & {value for value in candidates if value}):
                    raise ValidationError(
                        {"kind": "This format is not allowed for the resource type."}
                    )
        if not self.format and self.kind:
            self.format = self.kind
        super().save(*args, **kwargs)


def deliverable(queryset: models.QuerySet[DigitalObject]) -> models.QuerySet[DigitalObject]:
    """Only complete access copies."""
    return queryset.filter(
        status=DigitalObject.Status.COMPLETE, role=DigitalObject.Role.ACCESS
    ).exclude(object_key="")
