"""Membership rules: requests, payment, approval, rejection and expiry (ILMDAS-554).

Views stay thin and call these functions. Membership itself is the current
subscription (see ``User.is_member``), so it ends the moment the period is over.
Approval also grants the member role, marked ``source=membership``, for role lists
and display; expiry removes that assignment. The member role can't be assigned or
removed by hand (ILMDAS-32).

Payment is recorded by staff for now (cash, bank transfer, or a reference from
another channel). ``record_payment`` is the single entry point for "this request is
paid", so the Telebirr, CBE Birr and card integrations (ILMDAS-544 to 546) will call
it from their verified callbacks (ILMDAS-65) instead of adding a second path.
"""

from __future__ import annotations

import calendar
import uuid
from datetime import datetime, timedelta
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.files.uploadedfile import UploadedFile
from django.db import IntegrityError, transaction
from django.db.models import F, Q
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.accounts.constants import ROLE_MEMBER
from apps.accounts.models import Role, UserRole
from apps.audit.models import record_audit_event
from apps.core.content_type import detect_mime_type
from apps.core.exceptions import Conflict, ServiceUnavailable
from apps.core.redaction import validate_no_card_number
from apps.core.scanner import MalwareScanStatus, scan_object
from apps.core.storage import ObjectStorage, ObjectStorageError
from apps.payments.services import cancel_open_payments

from .constants import (
    ALLOWED_DOCUMENT_TYPES,
    MAX_DOCUMENT_BYTES,
    MAX_DOCUMENTS_PER_REQUEST,
    MEMBER_NUMBER_PREFIX,
    RENEWAL_WINDOW_DAYS,
)
from .models import (
    Member,
    MembershipDocument,
    MembershipPlan,
    MembershipRequest,
    MembershipSubscription,
    MemberStatusCode,
)

RETIRED_CATEGORY_MESSAGE = "This plan's member category is retired."
SUSPENDED_RENEWAL_MESSAGE = (
    "Your membership is not active, so it can't be renewed. Please contact the library."
)
HELD_APPROVAL_MESSAGE = (
    "This member's status is not active (for example, suspended). "
    "Change the status before approving the request."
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


def upcoming_subscription(user: Any) -> MembershipSubscription | None:
    """A renewal that starts when the current period ends (ILMDAS-547)."""
    return (
        MembershipSubscription.objects.filter(
            user=user, expired_at__isnull=True, starts_at__gt=timezone.now()
        )
        .select_related("plan")
        .order_by("starts_at")
        .first()
    )


def last_subscription(user: Any) -> MembershipSubscription | None:
    """The most recent subscription, current or ended: the plan to offer for renewal."""
    return (
        MembershipSubscription.objects.filter(user=user)
        .select_related("plan__category")
        .order_by("-ends_at", "-id")
        .first()
    )


def renewal_opens_at(subscription: MembershipSubscription) -> datetime:
    """When a current member may start renewing.

    The window is ``RENEWAL_WINDOW_DAYS`` long, but never more than half the period.
    A one-month period is only 28 to 31 days, so a 30-day window could open on the
    day it starts and let a member stack a second period straight away.
    """
    period = subscription.ends_at - subscription.starts_at
    window = min(timedelta(days=RENEWAL_WINDOW_DAYS), period / 2)
    return subscription.ends_at - window


def active_plan(user: Any) -> MembershipPlan | None:
    """The plan of an active member (current subscription, active status), else None.

    An expired or suspended member has none, so they read public books only.
    """
    if not getattr(user, "is_authenticated", False) or not user.is_member:
        return None
    subscription = current_subscription(user)
    return subscription.plan if subscription else None


def readable_subjects(user: Any) -> set[str]:
    """Book subjects whose members-only books this account may read (ILMDAS-547)."""
    plan = active_plan(user)
    return set(plan.covered_subjects or []) if plan else set()


def _audit(
    action: str,
    actor: Any,
    membership_request: MembershipRequest,
    request: Any,
    *,
    actor_from_request: bool = True,
    **details,
):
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
        actor_from_request=actor_from_request,
    )


def is_held(user: Any, current: MembershipSubscription | None) -> bool:
    """Whether a member status set by staff, such as suspended, stops a new period.

    During a period any status that doesn't count as active holds the member. Once a
    period ends the member lapses to inactive, which must not stop them joining again,
    so only the other non-active statuses hold them then.
    """
    if current is not None:
        return bool(user.has_inactive_member_status())
    return (
        Member.objects.filter(user=user, status__counts_as_active=False)
        .exclude(status__code=MemberStatusCode.INACTIVE)
        .exists()
    )


def _check_renewal_allowed(user: Any) -> None:
    """A current member may renew only in the last days of their period, and once."""
    current = current_subscription(user)
    # Checked first: a suspended member whose period has ended must not get the
    # member role back through a free plan that starts at once.
    if is_held(user, current):
        raise Conflict(SUSPENDED_RENEWAL_MESSAGE)
    if current is None:
        return  # a guest, or a member whose plan ended: any plan, the same one included
    opens_at = renewal_opens_at(current)
    if timezone.now() < opens_at:
        raise Conflict(
            f"Your membership runs until {current.ends_at:%d %B %Y}. "
            f"You can renew from {opens_at:%d %B %Y}."
        )
    upcoming = upcoming_subscription(user)
    if upcoming is not None:
        raise Conflict(
            f"You have already renewed. Your next period starts on {upcoming.starts_at:%d %B %Y}."
        )


def create_request(user: Any, plan: MembershipPlan, *, request: Any = None) -> MembershipRequest:
    """A guest, or a member in their renewal window, asks for a plan.

    One open request per account at a time. A free plan that needs no documents
    starts at once (ILMDAS-547); one that needs documents waits for staff approval
    without a payment step.
    """
    if not plan.is_active or not plan.category.is_active:
        raise ValidationError({"plan": ["This plan is no longer available."]})
    with transaction.atomic():
        # Lock the account so its requests run one at a time: a free plan is approved
        # at once, which frees the open-request slot, so without this two quick
        # requests could both pass the checks and stack two periods.
        type(user).objects.select_for_update().filter(pk=user.pk).first()
        _check_renewal_allowed(user)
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
        if plan.is_free:
            membership_request = _start_free_plan(membership_request, request=request)
    return membership_request


def _start_free_plan(membership_request: MembershipRequest, *, request: Any) -> MembershipRequest:
    """No payment for a free plan. Without documents to check, it starts at once."""
    with transaction.atomic():
        locked = (
            MembershipRequest.objects.select_for_update()
            .select_related("plan__category", "user")
            .get(pk=membership_request.pk)
        )
        locked.payment_method = MembershipRequest.PaymentMethod.OTHER
        locked.payment_reference = "free plan"
        locked.paid_at = timezone.now()
        locked.status = MembershipRequest.Status.AWAITING_APPROVAL
        locked.save()
        if not locked.plan.requires_documents:
            _start_subscription(locked, actor=None, request=request, via="free_plan")
    return locked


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

    # SEC-09: supporting documents go through the configured ClamAV engine too.
    scan_result = scan_object(body, getattr(uploaded, "name", "") or "")
    if scan_result["status"] == MalwareScanStatus.INFECTED:
        raise ValidationError({"file": [f"Malware detected: {scan_result['detail']}"]})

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
    """Mark a request as paid. Staff call this today; provider callbacks will later.

    A card number is never stored as the reference (ILMDAS-67), whoever calls this.
    """
    try:
        validate_no_card_number(reference)
    except DjangoValidationError as error:
        raise ValidationError({"reference": error.messages}) from None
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
        # Paid at the desk: close any open online checkout so it can't be paid twice.
        cancel_open_payments(
            purpose="membership_request", purpose_id=locked.pk, actor=actor, request=request
        )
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
            .select_related("plan__category", "user")
            .get(pk=membership_request.pk)
        )
        # Separation of duties: staff who subscribe need another approver.
        if locked.user_id == actor.pk:
            raise PermissionDenied("You can't approve your own membership request.")
        if locked.status != MembershipRequest.Status.AWAITING_APPROVAL:
            raise Conflict("Only a paid request that is awaiting approval can be approved.")
        # The renewal rules were checked when the request was made; check again, since
        # staff may have suspended the member, or another period started, since then.
        if is_held(locked.user, current_subscription(locked.user)):
            raise Conflict(HELD_APPROVAL_MESSAGE)
        if upcoming_subscription(locked.user) is not None:
            raise Conflict("This member has already renewed, so the request can't be approved.")
        # A member can't be given a retired category (ILMDAS-33).
        if not locked.plan.category.is_active:
            raise Conflict(RETIRED_CATEGORY_MESSAGE)
        if locked.plan.requires_documents:
            if not locked.documents.exists():
                raise Conflict("This plan requires documents, and none have been uploaded.")
            if not locked.documents.filter(verified_at__isnull=False).exists():
                raise Conflict(
                    "This plan requires documents. Open and verify one before approving."
                )
        subscription = _start_subscription(
            locked, actor=actor, request=request, via="membership_approval"
        )
    return locked, subscription


def _start_subscription(
    locked: MembershipRequest, *, actor: Any, request: Any, via: str
) -> MembershipSubscription:
    """Start the subscription for a locked request and grant the member role.

    ``actor`` is the approving staff member, or ``None`` when the system starts a free
    plan. A renewal starts when the member's latest period ends, so there is no gap
    and no overlap (ILMDAS-547). Must run inside the caller's transaction.
    """
    now = timezone.now()
    latest_end = (
        MembershipSubscription.objects.filter(
            user=locked.user, expired_at__isnull=True, ends_at__gt=now
        )
        .order_by("-ends_at")
        .values_list("ends_at", flat=True)
        .first()
    )
    starts_at = max(now, latest_end) if latest_end else now
    subscription = MembershipSubscription.objects.create(
        user=locked.user,
        plan=locked.plan,
        request=locked,
        starts_at=starts_at,
        ends_at=add_months(starts_at, locked.plan.duration_months),
    )
    member_role = Role.objects.get(code=ROLE_MEMBER)
    # get_or_create: the role from a lapsed subscription may still be held if the
    # expiry job has not run yet, and a renewing member holds it already.
    UserRole.objects.get_or_create(
        user=locked.user,
        role=member_role,
        defaults={"assigned_by": actor, "source": UserRole.Source.MEMBERSHIP},
    )
    locked.status = MembershipRequest.Status.APPROVED
    locked.decided_by = actor
    locked.decided_at = now
    locked.save()

    # The system's own decisions are recorded as "system", not as the requesting guest;
    # the request still gives the IP address and correlation ID.
    audit_actor = actor if actor is not None else "system"
    from_request = actor is not None
    _audit(
        "membership.approved",
        audit_actor,
        locked,
        request,
        actor_from_request=from_request,
        subscription_id=subscription.pk,
        starts_at=subscription.starts_at.isoformat(),
        ends_at=subscription.ends_at.isoformat(),
        renewal=starts_at > now,
        free_plan=locked.plan.is_free,
    )
    record_audit_event(
        action="role.assigned",
        actor=audit_actor,
        object_type="UserRole",
        object_id=str(locked.user.pk),
        details={
            "target_user": locked.user.get_username(),
            "role_code": member_role.code,
            "role_name": member_role.name,
            "via": via,
        },
        request=request,
        actor_from_request=from_request,
    )
    # The member record (number and digital ID) exists only once a subscription is
    # approved (ILMDAS-32). An early renewal moves the member to the new plan's
    # category only when its period starts (see ``start_due_renewals``).
    ensure_member(
        locked.user, locked.plan, actor=actor, request=request, move_category=starts_at <= now
    )
    return subscription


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
        cancel_open_payments(
            purpose="membership_request", purpose_id=locked.pk, actor=actor, request=request
        )
    _audit("membership.rejected", actor, locked, request, reason=reason, was_paid=was_paid)
    return locked


def start_due_renewals(user: Any = None, now: datetime | None = None) -> int:
    """Move members to the category of an early renewal once its period has started.

    An early renewal keeps the member's current category until its period starts
    (``move_category=False`` in ``_start_subscription``). The expiry job runs daily,
    so this is also called before a member record is read: the category then follows
    the plan in force, as book access does, without waiting for the job (ILMDAS-547).
    Pass ``user`` to check one account. Returns how many members moved.
    """
    now = now or timezone.now()
    due = (
        MembershipSubscription.objects.filter(
            expired_at__isnull=True,
            starts_at__lte=now,
            ends_at__gt=now,
            # Started later than it was approved: an early renewal.
            request__decided_at__lt=F("starts_at"),
        )
        .exclude(user__member_profile__category_id=F("plan__category_id"))
        .select_related("user", "plan__category")
    )
    if user is not None:
        due = due.filter(user=user)
    moved = 0
    for subscription in due:
        with transaction.atomic():
            ensure_member(subscription.user, subscription.plan, actor=None)
        moved += 1
    return moved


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
            if still_current:
                # A renewal follows on: the member takes the category of its plan now.
                following = (
                    MembershipSubscription.objects.filter(
                        user=subscription.user, expired_at__isnull=True, ends_at__gt=now
                    )
                    .exclude(pk=subscription.pk)
                    .select_related("plan__category")
                    .order_by("starts_at")
                    .first()
                )
                if following is not None:
                    ensure_member(subscription.user, following.plan, actor=None)
            else:
                deleted, _ = UserRole.objects.filter(
                    user=subscription.user,
                    role__code=ROLE_MEMBER,
                    source=UserRole.Source.MEMBERSHIP,
                ).delete()
                role_removed = deleted > 0
                # A member on any status that counts as active lapses to inactive.
                # A suspended member (or another non-active status) keeps it.
                Member.objects.filter(user=subscription.user, status__counts_as_active=True).update(
                    status_id=MemberStatusCode.INACTIVE, updated_at=now
                )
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
# A member record holds the stable member number and digital ID of an account that
# holds, or has held, an approved subscription. It is created by ``approve`` and
# never by hand: subscribing is what makes someone a member. Renewal reuses the same
# record, and identifiers are never regenerated.

_IDENTIFIER_ATTEMPTS = 5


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


def _audit_member(action: str, actor: Any, member: Member, request: Any, **details: Any) -> None:
    # Only non-sensitive identifiers are recorded; names and contact details are not.
    record_audit_event(
        action=action,
        actor=actor if actor is not None else "system",
        actor_from_request=actor is not None,
        object_type="Member",
        object_id=str(member.pk),
        details={
            "member_number": member.member_number,
            "category": member.category.code,
            "status": member.status_id,
            **details,
        },
        request=request,
    )


def _create_member(user: Any, plan: MembershipPlan, *, actor: Any) -> Member:
    """Insert a member with fresh identifiers, retrying only identifier collisions."""
    for _ in range(_IDENTIFIER_ATTEMPTS):
        member_number = _member_number_candidate()
        digital_id = _new_digital_id()
        try:
            with transaction.atomic():
                return Member.objects.create(
                    member_number=member_number,
                    digital_id=digital_id,
                    first_name=user.first_name or user.get_username(),
                    last_name=user.last_name,
                    email=user.email,
                    category=plan.category,
                    status_id=MemberStatusCode.ACTIVE,
                    user=user,
                    created_by=actor,
                )
        except IntegrityError:
            # A parallel approval took the number: try the next one. Any other
            # constraint failure is a real error and is raised as it is.
            if not Member.objects.filter(
                Q(member_number=member_number) | Q(digital_id=digital_id)
            ).exists():
                raise
    raise ServiceUnavailable()


def ensure_member(
    user: Any,
    plan: MembershipPlan,
    *,
    actor: Any,
    request: Any = None,
    move_category: bool = True,
) -> Member:
    """Give an account with a newly approved subscription its member record.

    The first approval creates the record and its identifiers. A later approval
    (renewal or a new plan) keeps the identifiers, moves the member to the plan's
    category and makes an inactive member active again. A suspended member stays
    suspended: lifting a suspension is a staff decision. ``move_category=False`` keeps
    the current category, for a renewal that starts later (ILMDAS-547).
    """
    member = Member.objects.select_for_update().filter(user=user).first()
    if member is None:
        member = _create_member(user, plan, actor=actor)
        _audit_member("member.registered", actor, member, request)
        return member

    changed: list[str] = []
    if move_category and member.category_id != plan.category_id:
        member.category = plan.category
        changed.append("category")
    if member.status_id == MemberStatusCode.INACTIVE:
        member.status_id = MemberStatusCode.ACTIVE
        changed.append("status")
    if changed:
        member.save()
        _audit_member("member.updated", actor, member, request, fields=changed)
    return member


def update_member(
    member: Member,
    data: dict[str, Any],
    *,
    actor: Any,
    request: Any = None,
) -> Member:
    """Update a member's profile or status. Identifiers and category never change here.

    ``status`` may be a ``MemberStatus`` or its code.
    """
    with transaction.atomic():
        locked = (
            Member.objects.select_for_update(of=("self",))
            .select_related("category", "status")
            .get(pk=member.pk)
        )
        changed: list[str] = []
        for field in ("first_name", "last_name", "email", "phone"):
            if field not in data:
                continue
            value = data[field]
            if isinstance(value, str):
                value = value.strip()
            if getattr(locked, field) != value:
                setattr(locked, field, value)
                changed.append(field)
        if "status" in data:
            status_code = getattr(data["status"], "code", data["status"])
            if locked.status_id != status_code:
                locked.status_id = status_code
                changed.append("status")
        if not changed:
            return locked
        try:
            locked.save()
        except DjangoValidationError as error:
            # e.g. a status retired while the form was open (ILMDAS-33).
            raise ValidationError(error.message_dict) from None

    _audit_member("member.updated", actor, locked, request, fields=changed)
    return locked
