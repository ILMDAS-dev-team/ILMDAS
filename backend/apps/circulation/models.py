"""Physical copies, borrowing requests, loans and fines (Module 4).

The physical copy's ``barcode`` is the stable identifier printed as a QR label. It is
generated once and never changes, so a reprinted label always keeps working. Loans and
fines are separate records: approving a request creates a loan, and returning an item
closes the loan without taking any payment.
"""

from __future__ import annotations

import uuid
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone

from apps.catalogue.models import Resource
from apps.membership.models import Member


class PhysicalItem(models.Model):
    class Status(models.TextChoices):
        AVAILABLE = "available", "Available"
        ON_LOAN = "on_loan", "On loan"
        RESERVED = "reserved", "Reserved"
        IN_MAINTENANCE = "in_maintenance", "In maintenance"
        MISSING = "missing", "Missing"
        RESTRICTED = "restricted", "Restricted"

    resource = models.ForeignKey(Resource, on_delete=models.PROTECT, related_name="copies")
    barcode = models.CharField(max_length=64, unique=True, blank=True)
    call_number = models.CharField(max_length=64, blank=True)
    location_room = models.CharField(max_length=64, blank=True)
    location_shelf = models.CharField(max_length=64, blank=True)
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.AVAILABLE, db_index=True
    )
    loanable = models.BooleanField(default=True)
    circulation_eligible = models.BooleanField(
        default=True,
        help_text="Whether this copy may be lent under the circulation policy.",
    )

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["call_number", "barcode"]
        indexes = [models.Index(fields=["status", "loanable"])]

    def save(self, *args, **kwargs):
        if not self.barcode:
            self.barcode = f"PI-{uuid.uuid4().hex[:12].upper()}"
        if self.resource_id:
            from apps.catalogue.taxonomy import type_flags

            is_physical, _is_digital = type_flags(self.resource)
            if not is_physical:
                raise ValidationError(
                    {"resource": "This resource type does not allow physical items."}
                )
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.barcode} ({self.resource.identifier})"

    @property
    def location(self) -> str:
        return " · ".join(part for part in (self.location_room, self.location_shelf) if part)

    @property
    def is_available(self) -> bool:
        return self.status == self.Status.AVAILABLE and self.loanable and self.circulation_eligible


class BorrowingRequest(models.Model):
    """A member's request for one physical copy, decided by library staff."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        CANCELLED = "cancelled", "Cancelled"

    member = models.ForeignKey(Member, on_delete=models.CASCADE, related_name="borrowing_requests")
    physical_item = models.ForeignKey(
        PhysicalItem, on_delete=models.PROTECT, related_name="borrowing_requests"
    )
    request_date = models.DateTimeField(auto_now_add=True)
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.PENDING, db_index=True
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    rejected_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    processed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    rejection_reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["member", "status"]),
            models.Index(fields=["physical_item", "status"]),
            models.Index(fields=["status", "request_date"]),
        ]
        constraints = [
            # One copy can only have one open request at a time. The service layer
            # checks this first; the constraint protects concurrent requests too.
            models.UniqueConstraint(
                fields=["physical_item"],
                condition=models.Q(status="pending"),
                name="circulation_one_pending_request_per_item",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.member} -> {self.physical_item} ({self.status})"

    @property
    def is_open(self) -> bool:
        return self.status == self.Status.PENDING


class Loan(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        RETURNED = "returned", "Returned"
        OVERDUE = "overdue", "Overdue"

    class ReturnCondition(models.TextChoices):
        GOOD = "good", "Good"
        DAMAGED = "damaged", "Damaged"
        LOST = "lost", "Lost"

    OPEN_STATUSES = (Status.ACTIVE, Status.OVERDUE)

    member = models.ForeignKey(Member, on_delete=models.CASCADE, related_name="loans")
    physical_item = models.ForeignKey(PhysicalItem, on_delete=models.PROTECT, related_name="loans")
    borrowing_request = models.ForeignKey(
        BorrowingRequest, null=True, blank=True, on_delete=models.SET_NULL, related_name="loans"
    )
    borrowing_date = models.DateTimeField(default=timezone.now)
    due_date = models.DateTimeField()
    actual_return_date = models.DateTimeField(null=True, blank=True)
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.ACTIVE, db_index=True
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    return_processed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="processed_returns",
    )
    return_condition = models.CharField(max_length=16, choices=ReturnCondition.choices, blank=True)
    return_notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["member", "status"]),
            models.Index(fields=["physical_item", "status"]),
            models.Index(fields=["status", "due_date"]),
        ]
        constraints = [
            # An overdue loan is still open, so both open statuses are covered.
            models.UniqueConstraint(
                fields=["physical_item"],
                condition=models.Q(status__in=["active", "overdue"]),
                name="circulation_one_open_loan_per_item",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.member} - {self.physical_item} ({self.status})"

    @property
    def is_open(self) -> bool:
        return self.status in self.OPEN_STATUSES

    def overdue_days(self, at=None) -> int:
        """Full days past the due date; zero when the loan is not late."""
        at = at or timezone.now()
        if self.actual_return_date is not None:
            at = self.actual_return_date
        seconds = (at - self.due_date).total_seconds()
        return max(int(seconds // 86400), 0)


class Fine(models.Model):
    class PaymentStatus(models.TextChoices):
        UNPAID = "unpaid", "Unpaid"
        PAID = "paid", "Paid"
        WAIVED = "waived", "Waived"

    class Kind(models.TextChoices):
        OVERDUE = "overdue", "Overdue"
        DAMAGE = "damage", "Damage"
        OTHER = "other", "Other"

    loan = models.ForeignKey(Loan, on_delete=models.CASCADE, related_name="fines")
    member = models.ForeignKey(Member, on_delete=models.CASCADE, related_name="fines")
    amount = models.DecimalField(
        max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0"))]
    )
    reason = models.CharField(max_length=255)
    kind = models.CharField(
        max_length=16, choices=Kind.choices, default=Kind.OVERDUE, db_index=True
    )
    days_overdue = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    payment_status = models.CharField(
        max_length=16, choices=PaymentStatus.choices, default=PaymentStatus.UNPAID, db_index=True
    )
    paid_at = models.DateTimeField(null=True, blank=True)
    waived_at = models.DateTimeField(null=True, blank=True)
    waived_reason = models.TextField(blank=True)
    processed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["member", "payment_status"]),
            models.Index(fields=["loan", "kind"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gte=0),
                name="circulation_fine_amount_not_negative",
            ),
            # Returning an item refreshes the one overdue fine for that loan. Extra
            # damage or other charges are still separate records.
            models.UniqueConstraint(
                fields=["loan"],
                condition=models.Q(kind="overdue"),
                name="circulation_one_overdue_fine_per_loan",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.member} - {self.amount} ({self.payment_status})"

    @property
    def is_unpaid(self) -> bool:
        return self.payment_status == self.PaymentStatus.UNPAID
