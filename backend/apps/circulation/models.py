"""Physical copies of catalogue records (Module 4, ILMDAS-6).

One catalogue ``Resource`` has zero or more physical copies (SRS v1.1 §7.3, ILMDAS-40).
Each copy has a unique barcode or QR value (ILMDAS-43, SRS FR-CAT-004), a call number,
a shelf location and a circulation status (SRS FR-CIR-001). Issuing, returning and
reserving copies arrive with their own stories.
"""

from __future__ import annotations

from django.conf import settings
from django.db import models

from apps.catalogue.models import Resource


class PhysicalItem(models.Model):
    class Status(models.TextChoices):
        AVAILABLE = "available", "Available"
        ON_LOAN = "on_loan", "On loan"
        RESERVED = "reserved", "Reserved"
        IN_MAINTENANCE = "in_maintenance", "In maintenance"
        MISSING = "missing", "Missing"
        RESTRICTED = "restricted", "Restricted"

    resource = models.ForeignKey(Resource, on_delete=models.PROTECT, related_name="copies")
    # Unique in the database, not only in the form (ILMDAS-43).
    barcode = models.CharField(max_length=64, unique=True)
    call_number = models.CharField(max_length=64, blank=True)
    location_room = models.CharField(max_length=64, blank=True)
    location_shelf = models.CharField(max_length=64, blank=True)
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.AVAILABLE, db_index=True
    )
    # A copy that may not leave the library is stored as not available for loan.
    loanable = models.BooleanField(default=True)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["call_number", "barcode"]

    def __str__(self) -> str:
        return f"{self.barcode} ({self.resource.identifier})"

    @property
    def location(self) -> str:
        return " · ".join(part for part in (self.location_room, self.location_shelf) if part)
