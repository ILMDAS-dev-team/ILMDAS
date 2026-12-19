"""Membership plans, requests, documents and subscriptions (ILMDAS-553, ILMDAS-554).

A guest becomes a member by requesting a plan, paying for it and, where the plan needs
it, having their documents approved by staff. Approval creates a subscription and
grants the member role in one transaction; expiry ends both (see ``services``).

Member categories and member statuses are reference data that a system administrator
maintains (ILMDAS-33). A category holds only its identity and whether it is in use: fees
stay on the plans, and each plan belongs to one category.
"""

from __future__ import annotations

from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.core.redaction import validate_no_card_number


class Currency(models.TextChoices):
    ETB = "ETB", "Ethiopian Birr"
    USD = "USD", "US Dollar"


class MemberCategory(models.Model):
    """A member category, such as student or researcher (ILMDAS-33, FR-MEM-003).

    Reference data, kept by a system administrator. It stores no fee: prices belong to
    the plans in the category. Categories are retired, never deleted, because members
    and plans keep pointing at them.
    """

    # As long as a plan slug, so migration 0005 can reuse each plan's slug.
    code = models.SlugField(max_length=120, unique=True)
    name = models.CharField(max_length=120, unique=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(
        default=True, help_text="Retired categories cannot be given to members or plans."
    )
    sort_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["sort_order", "name"]
        verbose_name_plural = "member categories"

    def __str__(self) -> str:
        return self.name


class MemberStatusCode(models.TextChoices):
    """The statuses the code relies on (ILMDAS-32). They are seeded as system rows."""

    ACTIVE = "active", "Active"
    SUSPENDED = "suspended", "Suspended"
    INACTIVE = "inactive", "Inactive"


class MemberStatus(models.Model):
    """A member status value (ILMDAS-33, FR-MEM-007).

    Reference data, kept by a system administrator. ``counts_as_active`` decides
    whether a member with this status is treated as an active member. The system rows
    (``MemberStatusCode``) are used by approval and expiry, so they cannot be retired
    and their meaning cannot change.
    """

    code = models.SlugField(max_length=32, unique=True)
    name = models.CharField(max_length=120, unique=True)
    description = models.TextField(blank=True)
    counts_as_active = models.BooleanField(
        default=False, help_text="Whether a member with this status is treated as active."
    )
    is_active = models.BooleanField(
        default=True, help_text="Retired statuses cannot be given to members."
    )
    is_system = models.BooleanField(
        default=False, editable=False, help_text="Used by the system; cannot be retired."
    )
    sort_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["sort_order", "name"]
        verbose_name_plural = "member statuses"

    def __str__(self) -> str:
        return self.name


SYSTEM_MEMBER_STATUSES = (
    # code, counts_as_active, sort_order
    (MemberStatusCode.ACTIVE, True, 10),
    (MemberStatusCode.SUSPENDED, False, 20),
    (MemberStatusCode.INACTIVE, False, 30),
)


def seed_member_statuses() -> None:
    """Create the system member statuses if they don't exist. Idempotent.

    Migration 0005 seeds them too; this restores them after a test database flush.
    """
    for code, counts_as_active, sort_order in SYSTEM_MEMBER_STATUSES:
        MemberStatus.objects.get_or_create(
            code=code.value,
            defaults={
                "name": code.label,
                "counts_as_active": counts_as_active,
                "is_system": True,
                "sort_order": sort_order,
            },
        )


class MembershipPlan(models.Model):
    """A membership plan: its price, duration and benefits (ILMDAS-553).

    Prices are data, not code. Plan prices are [TBC] in the SRS (ILMDAS-117). A member
    approved on a plan gets the plan's category.
    """

    name = models.CharField(max_length=120, unique=True)
    slug = models.SlugField(max_length=120, unique=True)
    category = models.ForeignKey(MemberCategory, on_delete=models.PROTECT, related_name="plans")
    description = models.TextField(blank=True)
    price = models.DecimalField(
        max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0"))]
    )
    currency = models.CharField(max_length=3, choices=Currency.choices, default=Currency.ETB)
    duration_months = models.PositiveSmallIntegerField(validators=[MinValueValidator(1)])
    loan_limit = models.PositiveSmallIntegerField(
        default=0, help_text="How many items a member on this plan may borrow at once."
    )
    # Circulation policy is data, not code (see CONTRIBUTING.md: loan periods and fine
    # rates are not fixed in the source). Staff set these on the plan. A fine rate of
    # zero disables overdue fines for the plan.
    loan_period_days = models.PositiveSmallIntegerField(
        default=14,
        validators=[MinValueValidator(1)],
        help_text="Days a member on this plan may keep a borrowed item.",
    )
    fine_per_day = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        default=Decimal("0"),
        validators=[MinValueValidator(Decimal("0"))],
        help_text="Overdue charge per day. Zero disables overdue fines.",
    )
    maximum_fine = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0"))],
        help_text="Optional cap for one overdue fine. Leave blank for no cap.",
    )
    restricted_archive_access = models.BooleanField(
        default=False, help_text="Whether the plan opens restricted archive content."
    )
    benefits = models.TextField(blank=True, help_text="Other benefits, shown to guests.")
    requires_documents = models.BooleanField(
        default=False, help_text="Whether staff must check uploaded documents before approval."
    )
    covered_subjects = models.JSONField(
        default=list,
        blank=True,
        help_text=(
            "Book subjects (catalogue categories) whose members-only books this plan opens "
            "(ILMDAS-547). Public books are open to everyone."
        ),
    )
    is_active = models.BooleanField(
        default=True, help_text="Retired plans cannot be chosen for new requests."
    )
    sort_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["sort_order", "name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.price_display})"

    @property
    def is_free(self) -> bool:
        """A free plan starts at once, without payment (ILMDAS-547)."""
        return self.price == 0

    def clean(self) -> None:
        super().clean()
        subjects = self.covered_subjects or []
        if not isinstance(subjects, list) or not all(isinstance(s, str) for s in subjects):
            raise ValidationError(
                {"covered_subjects": 'Enter a list of book subject codes, e.g. ["history"].'}
            )
        from apps.catalogue.taxonomy import known_category_codes

        unknown = sorted(set(subjects) - known_category_codes())
        if unknown:
            raise ValidationError({"covered_subjects": f"Unknown book subjects: {unknown}."})

    @property
    def price_display(self) -> str:
        """The price with its currency, e.g. ``ETB 1,250.00``."""
        return f"{self.currency} {self.price:,.2f}"


class MembershipRequest(models.Model):
    """A guest's request for a plan, from payment to the staff decision (ILMDAS-554)."""

    class Status(models.TextChoices):
        AWAITING_PAYMENT = "awaiting_payment", "Awaiting payment"
        AWAITING_APPROVAL = "awaiting_approval", "Awaiting approval"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    class PaymentMethod(models.TextChoices):
        CASH = "cash", "Cash"
        BANK_TRANSFER = "bank_transfer", "Bank transfer"
        TELEBIRR = "telebirr", "Telebirr"
        CBE_BIRR = "cbe_birr", "CBE Birr"
        CARD = "card", "VISA / Mastercard"
        OTHER = "other", "Other"

    OPEN_STATUSES = (Status.AWAITING_PAYMENT, Status.AWAITING_APPROVAL)

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="membership_requests"
    )
    plan = models.ForeignKey(MembershipPlan, on_delete=models.PROTECT, related_name="requests")
    status = models.CharField(
        max_length=32, choices=Status.choices, default=Status.AWAITING_PAYMENT, db_index=True
    )
    # The price is copied at request time, so a later price change doesn't alter it.
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=3, choices=Currency.choices)

    payment_method = models.CharField(max_length=32, choices=PaymentMethod.choices, blank=True)
    payment_reference = models.CharField(
        max_length=128, blank=True, validators=[validate_no_card_number]
    )
    paid_at = models.DateTimeField(null=True, blank=True)
    payment_recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )

    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["user"],
                condition=Q(status__in=["awaiting_payment", "awaiting_approval"]),
                name="membership_one_open_request_per_user",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.user} -> {self.plan.name} ({self.get_status_display()})"

    @property
    def is_open(self) -> bool:
        return self.status in self.OPEN_STATUSES


class MembershipDocument(models.Model):
    """A document uploaded with a request. The file itself is in object storage."""

    request = models.ForeignKey(
        MembershipRequest, on_delete=models.CASCADE, related_name="documents"
    )
    object_key = models.CharField(max_length=512, unique=True)
    checksum_sha256 = models.CharField(max_length=64)
    content_type = models.CharField(max_length=100)
    original_name = models.CharField(max_length=255)
    size = models.PositiveIntegerField()
    uploaded_at = models.DateTimeField(auto_now_add=True)
    # Set when a staff member has opened the document and confirmed it. Plans that
    # require documents need at least one verified document before approval.
    verified_at = models.DateTimeField(null=True, blank=True)
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )

    class Meta:
        ordering = ["uploaded_at", "id"]

    def __str__(self) -> str:
        return self.original_name

    @property
    def is_verified(self) -> bool:
        return self.verified_at is not None


class MembershipSubscription(models.Model):
    """A membership period created when a request is approved (ILMDAS-554).

    Renewal is ILMDAS-547. ``expired_at`` is set when the period ends and the member
    role is removed.
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="subscriptions"
    )
    plan = models.ForeignKey(MembershipPlan, on_delete=models.PROTECT, related_name="subscriptions")
    request = models.OneToOneField(
        MembershipRequest, on_delete=models.PROTECT, related_name="subscription"
    )
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField(db_index=True)
    expired_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-ends_at", "-id"]

    def __str__(self) -> str:
        return f"{self.user} {self.plan.name} until {self.ends_at:%Y-%m-%d}"

    @property
    def is_current(self) -> bool:
        return self.expired_at is None and self.starts_at <= timezone.now() < self.ends_at


class Member(models.Model):
    """A member's stable identifiers and profile (ILMDAS-32).

    Subscribing makes someone a member: the record is created when a paid membership
    request is approved (``services.approve``), and it always belongs to that user
    account. ``member_number`` and ``digital_id`` are generated on the server, are
    unique, and never change. Renewal reuses the same record; expiry makes it inactive.
    """

    member_number = models.CharField(
        max_length=32,
        unique=True,
        db_index=True,
        editable=False,
        help_text="Server-generated, stable member number.",
    )
    digital_id = models.CharField(
        max_length=64,
        unique=True,
        db_index=True,
        editable=False,
        help_text="Server-generated, stable identifier for the digital library card.",
    )
    first_name = models.CharField(max_length=150)
    last_name = models.CharField(max_length=150)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=32, blank=True)
    category = models.ForeignKey(MemberCategory, on_delete=models.PROTECT, related_name="members")
    # Stored as the status code (column ``status``), so ``status_id`` is e.g. "active".
    status = models.ForeignKey(
        MemberStatus,
        to_field="code",
        db_column="status",
        on_delete=models.PROTECT,
        related_name="members",
        default=MemberStatusCode.ACTIVE.value,
    )
    # The subscribing account. One member record per account.
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="member_profile",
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
        indexes = [models.Index(fields=["category", "status"])]

    def __str__(self) -> str:
        return f"{self.member_number} ({self.first_name} {self.last_name})"

    @property
    def is_active_member(self) -> bool:
        """Whether this member's status counts as active (ILMDAS-33)."""
        return self.status.counts_as_active

    def save(self, *args, **kwargs) -> None:
        """Keep identifiers stable, and refuse retired categories and statuses.

        A retired value is refused when it is given to a member (on create or when it
        changes). A member whose category is retired later keeps it, so their profile
        can still be edited.
        """
        previous = None if self._state.adding else Member.objects.filter(pk=self.pk).first()
        if previous is not None and (
            previous.member_number != self.member_number or previous.digital_id != self.digital_id
        ):
            raise ValidationError("A member's number and digital ID cannot be changed.")
        errors: dict[str, str] = {}
        if (previous is None or previous.category_id != self.category_id) and not (
            MemberCategory.objects.filter(pk=self.category_id, is_active=True).exists()
        ):
            errors["category"] = "This member category is retired."
        if (previous is None or previous.status_id != self.status_id) and not (
            MemberStatus.objects.filter(code=self.status_id, is_active=True).exists()
        ):
            errors["status"] = "This member status is retired."
        if errors:
            raise ValidationError(errors)
        super().save(*args, **kwargs)
