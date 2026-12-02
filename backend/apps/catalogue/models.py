"""Catalogue resource records with a stable server-generated identifier.

Catalogue fields will be customised later; e-books remain the current focus.
Implements FR-CAT-001, FR-CAT-002, FR-CAT-003 and UC-01 (ILMDAS-37).
"""

from __future__ import annotations

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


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
        AUDIOVISUAL = "audiovisual", "Audiovisual"
        DIGITAL_OBJECT = "digital_object", "Digital object"
        OTHER = "other", "Other"

    class AccessLevel(models.TextChoices):
        PUBLIC = "public", "Public"
        MEMBER = "member", "Members only"
        STAFF = "staff", "Staff only"
        RESTRICTED = "restricted", "Restricted"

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
    publication_date = models.DateField(null=True, blank=True)
    language = models.CharField(max_length=32, blank=True)
    ownership = models.CharField(max_length=255, blank=True)
    category = models.CharField(max_length=255, blank=True)
    access_level = models.CharField(
        max_length=16,
        choices=AccessLevel.choices,
        default=AccessLevel.PUBLIC,
        db_index=True,
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["resource_type", "access_level"])]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(access_level__in=["public", "member", "staff", "restricted"]),
                name="catalogue_resource_access_level_valid",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.identifier} ({self.title})"

    def save(self, *args, **kwargs) -> None:
        """Keep the generated identifier stable once the resource exists."""
        if not self._state.adding:
            previous = Resource.objects.filter(pk=self.pk).first()
            if previous is not None and previous.identifier != self.identifier:
                raise ValidationError("A resource identifier cannot be changed.")
        super().save(*args, **kwargs)
