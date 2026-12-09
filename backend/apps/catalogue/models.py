"""Catalogue resource records with a stable server-generated identifier.

Catalogue fields will be customised later; e-books remain the current focus.
Implements FR-CAT-001, FR-CAT-002, FR-CAT-003 and UC-01 (ILMDAS-37).
"""

from __future__ import annotations

import datetime as dt
import re

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

_DATE_YEAR = re.compile(r"^\d{4}$")
_DATE_MONTH = re.compile(r"^\d{4}-\d{2}$")
_DATE_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def validate_publication_date(value: str) -> None:
    """Accept a year, a year and month, or a full ISO calendar date."""
    if not value:
        return
    if _DATE_YEAR.fullmatch(value):
        return
    if _DATE_MONTH.fullmatch(value):
        _, month = (int(part) for part in value.split("-"))
        if not 1 <= month <= 12:
            raise ValidationError("Enter a valid year and month (YYYY-MM).")
        return
    if _DATE_DAY.fullmatch(value):
        try:
            dt.date.fromisoformat(value)
        except ValueError as error:
            raise ValidationError("Enter a valid calendar date (YYYY-MM-DD).") from error
        return
    raise ValidationError(
        "Enter a year (YYYY), year and month (YYYY-MM), or full date (YYYY-MM-DD)."
    )


class Resource(models.Model):
    """One catalogue resource (ILMDAS-37).

    ``identifier`` is assigned by the server on creation and never changes. The
    system primary key stays the internal ``id``, so a client can never choose the
    stable identifier.
    """

    class ResourceType(models.TextChoices):
        EBOOK = "ebook", "E-book"
        BOOK = "book", "Book"
        AUDIOBOOK = "audiobook", "Audiobook"
        JOURNAL = "journal", "Journal"
        ARTICLE = "article", "Article"
        THESIS = "thesis", "Thesis"
        REPORT = "report", "Report"
        MANUSCRIPT = "manuscript", "Manuscript"
        MAP = "map", "Map"
        VIDEO = "video", "Video"
        AUDIO = "audio", "Audio"
        DIGITAL_OBJECT = "digital_object", "Digital object"
        OTHER = "other", "Other"

    class AccessLevel(models.TextChoices):
        PUBLIC = "public", "Public"
        MEMBER = "member", "Members only"
        STAFF = "staff", "Staff only"
        RESTRICTED = "restricted", "Restricted"

    class Language(models.TextChoices):
        OROMOO = "om", "Afaan Oromoo"
        ENGLISH = "en", "English"
        AMHARIC = "am", "Amharic"

    class Ownership(models.TextChoices):
        LIBRARY = "library", "Library owned"
        EXTERNAL = "external", "External"

    class Category(models.TextChoices):
        COMPUTER_SCIENCE = "computer_science", "Computer science"
        HISTORY = "history", "History"
        LITERATURE = "literature", "Literature"
        SCIENCE = "science", "Science"
        SOCIAL_SCIENCES = "social_sciences", "Social sciences"
        REFERENCE = "reference", "Reference"
        OTHER = "other", "Other"

    class ResourceStatus(models.TextChoices):
        DRAFT = "draft", "Draft"
        PUBLISHED = "published", "Published"

    class IndexStatus(models.TextChoices):
        """The last search-index attempt for an approved (published) resource."""

        NOT_INDEXED = "not_indexed", "Not indexed"
        INDEXED = "indexed", "Indexed"
        FAILED = "failed", "Indexing failed"

    identifier = models.CharField(
        max_length=40,
        unique=True,
        db_index=True,
        editable=False,
        help_text="Server-generated, stable resource identifier.",
    )
    title = models.CharField(max_length=255)
    creator = models.CharField(max_length=255, blank=True)
    resource_type = models.CharField(max_length=32, choices=ResourceType.choices)
    publication_date = models.CharField(
        max_length=10,
        blank=True,
        default="",
        validators=[validate_publication_date],
        help_text="A year (YYYY), year and month (YYYY-MM), or full date (YYYY-MM-DD).",
    )
    language = models.CharField(max_length=8, choices=Language.choices, blank=True, default="")
    ownership = models.CharField(
        max_length=16,
        choices=Ownership.choices,
        blank=True,
        default=Ownership.LIBRARY,
    )
    category = models.CharField(
        max_length=32,
        choices=Category.choices,
        blank=True,
        default=Category.OTHER,
    )
    access_level = models.CharField(
        max_length=16,
        choices=AccessLevel.choices,
        default=AccessLevel.PUBLIC,
        db_index=True,
    )
    status = models.CharField(
        max_length=16,
        choices=ResourceStatus.choices,
        default=ResourceStatus.DRAFT,
        db_index=True,
    )
    published_at = models.DateTimeField(null=True, blank=True)

    # Shown on the public record page (ILMDAS-55).
    description = models.TextField(blank=True, max_length=2000)
    # The cover image lives in private object storage; only its key is kept here. The
    # record's files are digital objects (apps.archive), zero or more per record.
    cover_object_key = models.CharField(max_length=255, blank=True, editable=False)
    cover_mime = models.CharField(max_length=32, blank=True, editable=False)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    # The account responsible for the latest material change. ``created_by`` keeps
    # the creator when a later editor or approver takes over.
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # Search indexing is derived state: PostgreSQL stays the authority. These fields
    # record the last attempt so staff can see when indexing failed (FR-CAT-009).
    index_status = models.CharField(
        max_length=16,
        choices=IndexStatus.choices,
        default=IndexStatus.NOT_INDEXED,
        db_index=True,
    )
    index_error = models.TextField(blank=True)
    indexed_at = models.DateTimeField(null=True, blank=True)
    last_index_attempt_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["status", "resource_type", "access_level"])]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(access_level__in=["public", "member", "staff", "restricted"]),
                name="catalogue_resource_access_level_valid",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.identifier} ({self.title})"

    @property
    def is_approved(self) -> bool:
        """Approved records are the ones published to the catalogue index."""
        return self.status == self.ResourceStatus.PUBLISHED

    @property
    def has_cover(self) -> bool:
        return bool(self.cover_object_key)

    @property
    def has_file(self) -> bool:
        """Whether the record has a file the public catalogue may offer.

        Lists annotate ``has_media`` instead, so this query runs only for one record.
        """
        annotated = getattr(self, "has_media", None)
        if annotated is not None:
            return bool(annotated)
        from apps.archive.models import deliverable  # the archive app depends on this one

        return deliverable(self.digital_objects.all()).exists()

    @property
    def indexing_failed(self) -> bool:
        return self.index_status == self.IndexStatus.FAILED

    def save(self, *args, **kwargs) -> None:
        """Keep the generated identifier stable once the resource exists."""
        if not self._state.adding:
            previous = Resource.objects.filter(pk=self.pk).first()
            if previous is not None and previous.identifier != self.identifier:
                raise ValidationError("A resource identifier cannot be changed.")
        super().save(*args, **kwargs)
