"""Membership rules: requests, payment, approval, rejection and expiry (ILMDAS-554).

Views stay thin and call these functions. Membership itself is the current
subscription (see ``User.is_member``), so it ends the moment the period is over.
Approval also grants the member role, marked ``source=membership``, for role lists
and display; expiry removes that assignment. A member role an administrator assigned
by hand (``source=manual``) is never removed here.

Payment is recorded by staff for now (cash, bank transfer, or a reference from
another channel). ``record_payment`` is the single entry point for "this request is
paid", so the Telebirr, CBE Birr and card integrations (ILMDAS-544 to 546) will call
it from their verified callbacks (ILMDAS-65) instead of adding a second path.
"""

from __future__ import annotations

import calendar
import uuid
from datetime import datetime
from typing import Any

from django.core.files.uploadedfile import UploadedFile
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.accounts.constants import ROLE_MEMBER
from apps.accounts.models import Role, UserRole
from apps.audit.models import record_audit_event
from apps.core.content_type import detect_mime_type
from apps.core.exceptions import Conflict, ServiceUnavailable
from apps.core.storage import ObjectStorage, ObjectStorageError

from .constants import (
    ALLOWED_DOCUMENT_TYPES,
    DUPLICATE_MEMBER_MESSAGE,
    MAX_DOCUMENT_BYTES,
    MAX_DOCUMENTS_PER_REQUEST,
    MEMBER_NUMBER_PREFIX,
)
from .models import (
    Member,
    MembershipDocument,
    MembershipPlan,
    MembershipRequest,
    MembershipSubscription,
    MemberStatus,
)


def add_months(moment: datetime, months: int) -> datetime:
    """``moment`` plus whole calendar months, clamping the day (31 Jan + 1 = 28/29 Feb)."""
    month_index = moment.month - 1 + months
    year = moment.year + month_index // 12
    month = month_index % 12 + 1
    day = min(moment.day, calendar.monthrange(year, month)[1])
    return moment.replace(year=year, month=month, day=day)


def current_subscription(user: Any) -> MembershipSubscription | None:
    """The subscription in force now. Matches the check in ``User.is_member``."""
    now = timezone.now()
    return (
        MembershipSubscription.objects.filter(
            user=user, expired_at__isnull=True, starts_at__lte=now, ends_at__gt=now
        )
        .select_related("plan")
        .first()
    )


def _audit(action: str, actor: Any, membership_request: MembershipRequest, request: Any, **details):
    record_audit_event(
        action=action,
        actor=actor,
        object_type="MembershipRequest",
        object_id=str(membership_request.pk),
        details={
            "target_user": membership_request.user.get_username(),
            "plan": membership_request.plan.slug,
            **details,
        },
        request=request,
    )


def create_request(user: Any, plan: MembershipPlan, *, request: Any = None) -> MembershipRequest:
    """A guest asks for a plan. One open request per account at a time."""
    if not plan.is_active:
        raise ValidationError({"plan": ["This plan is no longer available."]})
    if current_subscription(user) is not None:
        raise Conflict("You already have a current membership. Renewal is a separate step.")
    if MembershipRequest.objects.filter(
        user=user, status__in=MembershipRequest.OPEN_STATUSES
    ).exists():
        raise Conflict("You already have a membership request in progress.")
    try:
        with transaction.atomic():
            membership_request = MembershipRequest.objects.create(
                user=user, plan=plan, amount=plan.price, currency=plan.currency
            )
    except IntegrityError:  # a parallel request won the race for the open-request slot
        raise Conflict("You already have a membership request in progress.") from None
    _audit("membership.requested", user, membership_request, request, amount=str(plan.price))
    return membership_request


def upload_document(
    membership_request: MembershipRequest,
    uploaded: UploadedFile,
    *,
    actor: Any,
    request: Any = None,
    storage: ObjectStorage | None = None,
) -> MembershipDocument:
    """Store a supporting document for an open request in private object storage."""
    if not membership_request.is_open:
        raise Conflict("Documents can only be added while the request is in progress.")
    if membership_request.documents.count() >= MAX_DOCUMENTS_PER_REQUEST:
        raise Conflict(f"A request can have at most {MAX_DOCUMENTS_PER_REQUEST} documents.")
    if uploaded.size is None or uploaded.size > MAX_DOCUMENT_BYTES:
        raise ValidationError(
            {"file": [f"The file must be at most {MAX_DOCUMENT_BYTES // (1024 * 1024)} MB."]}
        )
    body = uploaded.read()
    content_type = detect_mime_type(body)
    if content_type not in ALLOWED_DOCUMENT_TYPES:
        raise ValidationError({"file": ["Upload a PDF, JPEG or PNG file."]})

    object_key = f"membership/requests/{membership_request.pk}/{uuid.uuid4().hex}"
    storage = storage or ObjectStorage()
    try:
        stored = storage.put_private(object_key, body, content_type=content_type)
    except ObjectStorageError as exc:
        raise ServiceUnavailable() from exc
    document = MembershipDocument.objects.create(
        request=membership_request,
        object_key=stored.object_key,
        checksum_sha256=stored.checksum_sha256,
        content_type=content_type,
        original_name=(uploaded.name or "document")[:255],
        size=len(body),
    )
    _audit(
        "membership.document_uploaded",
        actor,
        membership_request,
        request,
        document_id=document.pk,
        content_type=content_type,
    )
    return document


def _audit_document(action: str, actor: Any, document: MembershipDocument, request: Any):
    _audit(action, actor, document.request, request, document_id=document.pk)


def read_document(
    document: MembershipDocument,
    *,
    actor: Any,
    request: Any = None,
    storage: ObjectStorage | None = None,
) -> bytes:
    """Fetch a supporting document's bytes for staff review. Every view is audited."""
    storage = storage or ObjectStorage()
    try:
        body = storage.get_private(document.object_key)
    except ObjectStorageError as exc:
        raise ServiceUnavailable() from exc
    _audit_document("membership.document_viewed", actor, document, request)
    return body


def verify_document(
    document: MembershipDocument, *, actor: Any, request: Any = None
) -> MembershipDocument:
    """A staff member confirms a document after checking it."""
    with transaction.atomic():
        locked = (
            MembershipDocument.objects.select_for_update()
            .select_related("request__user", "request__plan")
            .get(pk=document.pk)
        )
        if not locked.request.is_open:
            raise Conflict("Documents can only be verified while the request is in progress.")
        if locked.verified_at is None:
            locked.verified_at = timezone.now()
            locked.verified_by = actor
            locked.save(update_fields=["verified_at", "verified_by"])
            _audit_document("membership.document_verified", actor, locked, request)
    return locked


def record_payment(
    membership_request: MembershipRequest,
    *,
    method: str,
    reference: str,
    actor: Any,
    request: Any = None,
) -> MembershipRequest:
    """Mark a request as paid. Staff call this today; provider callbacks will later."""
    with transaction.atomic():
        locked = MembershipRequest.objects.select_for_update().get(pk=membership_request.pk)
        if locked.status != MembershipRequest.Status.AWAITING_PAYMENT:
            raise Conflict("This request is not waiting for payment.")
        locked.payment_method = method
        locked.payment_reference = reference
        locked.paid_at = timezone.now()
        locked.payment_recorded_by = actor
        locked.status = MembershipRequest.Status.AWAITING_APPROVAL
        locked.save()
    _audit(
        "membership.payment_recorded",
        actor,
        locked,
        request,
        method=method,
        reference=reference,
        amount=str(locked.amount),
        currency=locked.currency,
    )
    return locked


def approve(membership_request: MembershipRequest, *, actor: Any, request: Any = None):
    """Approve a paid request: start the subscription and grant the member role."""
    with transaction.atomic():
        locked = (
            MembershipRequest.objects.select_for_update()
            .select_related("plan", "user")
            .get(pk=membership_request.pk)
        )
        if locked.status != MembershipRequest.Status.AWAITING_APPROVAL:
            raise Conflict("Only a paid request that is awaiting approval can be approved.")
        if locked.plan.requires_documents:
            if not locked.documents.exists():
                raise Conflict("This plan requires documents, and none have been uploaded.")
            if not locked.documents.filter(verified_at__isnull=False).exists():
                raise Conflict(
                    "This plan requires documents. Open and verify one before approving."
                )

        now = timezone.now()
        subscription = MembershipSubscription.objects.create(
            user=locked.user,
            plan=locked.plan,
            request=locked,
            starts_at=now,
            ends_at=add_months(now, locked.plan.duration_months),
        )
        member_role = Role.objects.get(code=ROLE_MEMBER)
        # A member role assigned by hand is kept as it is (and keeps its source).
        UserRole.objects.get_or_create(
            user=locked.user,
            role=member_role,
            defaults={"assigned_by": actor, "source": UserRole.Source.MEMBERSHIP},
        )
        locked.status = MembershipRequest.Status.APPROVED
        locked.decided_by = actor
        locked.decided_at = now
        locked.save()

        _audit(
            "membership.approved",
            actor,
            locked,
            request,
            subscription_id=subscription.pk,
            ends_at=subscription.ends_at.isoformat(),
        )
        record_audit_event(
            action="role.assigned",
            actor=actor,
            object_type="UserRole",
            object_id=str(locked.user.pk),
            details={
                "target_user": locked.user.get_username(),
                "role_code": member_role.code,
                "role_name": member_role.name,
                "via": "membership_approval",
            },
            request=request,
        )
    return locked, subscription


def reject(
    membership_request: MembershipRequest, *, actor: Any, reason: str, request: Any = None
) -> MembershipRequest:
    """Reject an open request with a reason. The account stays a guest.

    If the request was already paid, the refund follows the rules decided in ILMDAS-118;
    the audit record notes whether a payment had been recorded.
    """
    reason = reason.strip()
    if not reason:
        raise ValidationError({"reason": ["Give a reason for the rejection."]})
    with transaction.atomic():
        locked = MembershipRequest.objects.select_for_update().get(pk=membership_request.pk)
        if not locked.is_open:
            raise Conflict("This request has already been decided.")
        was_paid = locked.paid_at is not None
        locked.status = MembershipRequest.Status.REJECTED
        locked.rejection_reason = reason
        locked.decided_by = actor
        locked.decided_at = timezone.now()
        locked.save()
    _audit("membership.rejected", actor, locked, request, reason=reason, was_paid=was_paid)
    return locked


def expire_memberships(now: datetime | None = None) -> int:
    """End every subscription whose period is over, and remove the member role.

    Idempotent and safe to run concurrently: each subscription is claimed with a
    conditional update, so only one run expires and audits it. The approval-granted
    member role stays if the account has another current subscription; a role assigned
    by hand is never removed. Returns how many were expired by this run.
    """
    now = now or timezone.now()
    expired = 0
    due_ids = list(
        MembershipSubscription.objects.filter(
            expired_at__isnull=True, ends_at__lte=now
        ).values_list("pk", flat=True)
    )
    for subscription_id in due_ids:
        with transaction.atomic():
            claimed = MembershipSubscription.objects.filter(
                pk=subscription_id, expired_at__isnull=True
            ).update(expired_at=now)
            if not claimed:  # another run got there first
                continue
            subscription = MembershipSubscription.objects.select_related("user", "plan").get(
                pk=subscription_id
            )
            still_current = (
                MembershipSubscription.objects.filter(
                    user=subscription.user, expired_at__isnull=True, ends_at__gt=now
                )
                .exclude(pk=subscription.pk)
                .exists()
            )
            role_removed = False
            if not still_current:
                deleted, _ = UserRole.objects.filter(
                    user=subscription.user,
                    role__code=ROLE_MEMBER,
                    source=UserRole.Source.MEMBERSHIP,
                ).delete()
                role_removed = deleted > 0
            record_audit_event(
                action="membership.expired",
                actor="system",
                object_type="MembershipSubscription",
                object_id=str(subscription.pk),
                details={
                    "target_user": subscription.user.get_username(),
                    "plan": subscription.plan.slug,
                    "member_role_removed": role_removed,
                },
            )
        expired += 1
    return expired


# ---- Member register (ILMDAS-32) ----
#
# A member is a distinct entity from a user account. Staff register members, the
# server generates a stable member number and digital ID, and duplicate detection
# warns before a record is written. Identifiers are never regenerated.


def _normalize(value: str) -> str:
    return " ".join(value.split()).casefold()


def _member_number_candidate() -> str:
    """The next human-readable number for the current year, e.g. ``MBR-2026-000042``."""
    year = timezone.now().year
    prefix = f"{MEMBER_NUMBER_PREFIX}-{year}-"
    last = (
        Member.objects.filter(member_number__startswith=prefix).order_by("-member_number").first()
    )
    sequence = 1
    if last is not None:
        tail = last.member_number.rsplit("-", 1)[-1]
        if tail.isdigit():
            sequence = int(tail) + 1
    return f"{prefix}{sequence:06d}"


def _new_digital_id() -> str:
    """A stable, opaque identifier for the member's digital library card."""
    return f"DIG-{uuid.uuid4().hex}"


def find_duplicate_member(
    *,
    first_name: str,
    last_name: str,
    email: str = "",
    phone: str = "",
    exclude_pk: int | None = None,
) -> Member | None:
    """Return a member with matching identity details, or ``None``.

    The rule is conservative: the full name must match and at least one contact
    field (email or phone) must match. The result is used only to warn staff; it
    never reveals the existing member's details to the caller.
    """
    candidates = Member.objects.filter(
        first_name__iexact=first_name.strip(), last_name__iexact=last_name.strip()
    )
    if exclude_pk is not None:
        candidates = candidates.exclude(pk=exclude_pk)

    target_first = _normalize(first_name)
    target_last = _normalize(last_name)
    target_email = email.strip().casefold()
    target_phone = phone.strip()
    for member in candidates.iterator():
        if _normalize(member.first_name) != target_first:
            continue
        if _normalize(member.last_name) != target_last:
            continue
        if target_email and member.email and member.email.strip().casefold() == target_email:
            return member
        if target_phone and member.phone and member.phone.strip() == target_phone:
            return member
    return None


def _audit_member(action: str, actor: Any, member: Member, request: Any, **details: Any) -> None:
    # Only non-sensitive identifiers are recorded; names and contact details are not.
    record_audit_event(
        action=action,
        actor=actor,
        object_type="Member",
        object_id=str(member.pk),
        details={
            "member_number": member.member_number,
            "category": member.category.slug,
            "status": member.status,
            **details,
        },
        request=request,
    )


def create_member(
    data: dict[str, Any],
    *,
    actor: Any,
    request: Any = None,
    confirm_duplicate: bool = False,
) -> Member:
    """Register a member, generating a member number and digital ID.

    Duplicate detection blocks by default (a ``Conflict``); staff confirm to proceed.
    Identifier collisions from concurrent registrations are retried, and the unique
    constraints are the final guard.
    """
    first_name = str(data["first_name"]).strip()
    last_name = str(data["last_name"]).strip()
    email = str(data.get("email") or "").strip()
    phone = str(data.get("phone") or "").strip()

    if not confirm_duplicate and find_duplicate_member(
        first_name=first_name, last_name=last_name, email=email, phone=phone
    ):
        raise Conflict(DUPLICATE_MEMBER_MESSAGE)

    category = data["category"]
    status = data.get("status") or MemberStatus.ACTIVE
    user = data.get("user")

    member: Member | None = None
    for _ in range(5):
        try:
            with transaction.atomic():
                member = Member.objects.create(
                    member_number=_member_number_candidate(),
                    digital_id=_new_digital_id(),
                    first_name=first_name,
                    last_name=last_name,
                    email=email,
                    phone=phone,
                    category=category,
                    status=status,
                    user=user,
                    created_by=actor,
                )
            break
        except IntegrityError:  # a parallel registration took the number; try again
            member = None
    if member is None:
        raise ServiceUnavailable()

    _audit_member("member.registered", actor, member, request)
    return member


def update_member(
    member: Member,
    data: dict[str, Any],
    *,
    actor: Any,
    request: Any = None,
    confirm_duplicate: bool = False,
) -> Member:
    """Update a member's profile. The member number and digital ID never change."""
    with transaction.atomic():
        locked = Member.objects.select_for_update().select_related("category").get(pk=member.pk)
        first_name = str(data.get("first_name", locked.first_name)).strip()
        last_name = str(data.get("last_name", locked.last_name)).strip()
        email = str(data.get("email", locked.email)).strip()
        phone = str(data.get("phone", locked.phone)).strip()

        if not confirm_duplicate and find_duplicate_member(
            first_name=first_name,
            last_name=last_name,
            email=email,
            phone=phone,
            exclude_pk=locked.pk,
        ):
            raise Conflict(DUPLICATE_MEMBER_MESSAGE)

        changed: list[str] = []
        for field, value in (
            ("first_name", first_name),
            ("last_name", last_name),
            ("email", email),
            ("phone", phone),
        ):
            if getattr(locked, field) != value:
                changed.append(field)
            setattr(locked, field, value)
        if "category" in data and locked.category_id != data["category"].pk:
            locked.category = data["category"]
            changed.append("category")
        if "status" in data and locked.status != data["status"]:
            locked.status = data["status"]
            changed.append("status")
        if "user" in data and locked.user_id != getattr(data["user"], "pk", None):
            locked.user = data["user"]
            changed.append("user")
        locked.save()

    _audit_member("member.updated", actor, locked, request, fields=changed)
    return locked
