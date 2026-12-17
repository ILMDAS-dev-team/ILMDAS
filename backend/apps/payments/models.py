"""Payment records (ILMDAS-66).

One row per payment attempt: what was asked for (amount and explicit currency), who
handles it (provider and channel), and how it ended (status, provider reference and
times). Staff reconcile against these rows.

Card data is never stored here, or anywhere in ILMDAS: card details are entered on the
provider's hosted page only.
"""

from __future__ import annotations

import secrets
from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

from apps.core.redaction import validate_no_card_number
from apps.membership.models import Currency, MembershipRequest

from .constants import LOCAL_REFERENCE_PREFIX


def new_local_reference() -> str:
    """A unique, unguessable reference such as ``PAY-3F9A0C1B2D4E5F60``."""
    return f"{LOCAL_REFERENCE_PREFIX}-{secrets.token_hex(8).upper()}"


class Payment(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        SUCCEEDED = "succeeded", "Succeeded"
        FAILED = "failed", "Failed"
        CANCELLED = "cancelled", "Cancelled"

    class Purpose(models.TextChoices):
        MEMBERSHIP_REQUEST = "membership_request", "Membership request"
        FINE = "fine", "Fine"

    class Provider(models.TextChoices):
        CHAPA = "chapa", "Chapa"
        MANUAL = "manual", "Manual (staff-verified)"
        # The test-only adapter (ILMDAS-64); it refuses to run in production.
        FAKE = "fake", "Test provider"

    # The channel uses the same values as the membership request's payment method, so a
    # succeeded payment can be passed straight to ``record_payment``.
    Channel = MembershipRequest.PaymentMethod

    FINAL_STATUSES = (Status.SUCCEEDED, Status.FAILED, Status.CANCELLED)

    local_reference = models.CharField(
        max_length=32, unique=True, default=new_local_reference, editable=False
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="payments"
    )
    purpose = models.CharField(max_length=32, choices=Purpose.choices)
    # The id of the paid object (a membership request or, later, a fine).
    purpose_id = models.PositiveBigIntegerField()

    amount = models.DecimalField(
        max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )
    # No default: the currency is always given explicitly (ILMDAS-66).
    currency = models.CharField(max_length=3, choices=Currency.choices)

    provider = models.CharField(max_length=16, choices=Provider.choices)
    # Often known only after the provider reports how the payer paid.
    channel = models.CharField(max_length=32, choices=Channel.choices, blank=True)
    provider_reference = models.CharField(
        max_length=128, blank=True, validators=[validate_no_card_number]
    )
    # The provider's hosted checkout page, kept so a member who comes back to a pending
    # payment resumes it instead of starting a second one (ILMDAS-63).
    checkout_url = models.URLField(max_length=500, blank=True)

    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.PENDING, db_index=True
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["purpose", "purpose_id"])]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gt=0), name="payment_amount_positive"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.local_reference} {self.currency} {self.amount} ({self.status})"

    @property
    def is_final(self) -> bool:
        return self.status in self.FINAL_STATUSES
