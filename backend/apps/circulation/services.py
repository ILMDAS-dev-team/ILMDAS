"""Circulation rules for physical copies.

Views and other modules call these functions instead of changing loans, requests or
fines directly. Critical operations run in a transaction and lock the request, the
physical copy and the member's subscription where the database supports it.

Loan periods and fine rates are read from the membership plan (``loan_period_days``,
``fine_per_day``, ``maximum_fine``). A zero daily rate disables overdue fines, so no
amount is invented in code.
"""

from __future__ import annotations

from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, NoReturn

from django.db import IntegrityError, transaction
from django.db.models import Sum
from django.utils import timezone
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

from apps.core.exceptions import DigitalOnlyLoanError
from apps.membership.models import (
    Member,
    MembershipPlan,
    MembershipSubscription,
)
from apps.membership.services import current_subscription, last_subscription

from .models import BorrowingRequest, Fine, Loan, PhysicalItem

ZERO = Decimal("0.00")
CENT = Decimal("0.01")


# ---- Small lookups ---------------------------------------------------------------


def identify_item(barcode: str | None) -> PhysicalItem | None:
    """The physical copy for a scanned or typed barcode, if any."""
    if not barcode:
        return None
    return PhysicalItem.objects.select_related("resource").filter(barcode=barcode.strip()).first()


def member_for(user: Any) -> Member | None:
    return Member.objects.select_related("status", "category").filter(user=user).first()


def plan_for_member(member: Member) -> MembershipPlan | None:
    """The current plan, or the last one for a member whose subscription has ended."""
    subscription = current_subscription(member.user)
    if subscription is not None:
        return subscription.plan
    last = last_subscription(member.user)
    return last.plan if last is not None else None


def unpaid_fine_total(member: Member) -> Decimal:
    total = Fine.objects.filter(member=member, payment_status=Fine.PaymentStatus.UNPAID).aggregate(
        total=Sum("amount")
    )["total"]
    return total or ZERO


def refresh_overdue_loans(*, now=None, member: Member | None = None) -> int:
    """Mark active loans past their due date as overdue. Safe to call repeatedly."""
    now = now or timezone.now()
    queryset = Loan.objects.filter(status=Loan.Status.ACTIVE, due_date__lt=now)
    if member is not None:
        queryset = queryset.filter(member=member)
    return queryset.update(status=Loan.Status.OVERDUE)


def _locked_subscription(user: Any) -> MembershipSubscription | None:
    now = timezone.now()
    return (
        MembershipSubscription.objects.select_for_update()
        .select_related("plan")
        .filter(user=user, expired_at__isnull=True, starts_at__lte=now, ends_at__gt=now)
        .first()
    )


def _locked_member(user: Any) -> Member | None:
    return (
        Member.objects.select_for_update()
        .select_related("status", "category")
        .filter(user=user)
        .first()
    )


# ---- Fine policy ----------------------------------------------------------------


def calculate_overdue_fine(loan: Loan, plan: MembershipPlan | None, days: int) -> Decimal:
    """The configured charge for ``days`` overdue, or zero when fines are disabled."""
    if plan is None or days <= 0:
        return ZERO
    rate = plan.fine_per_day or ZERO
    if rate <= 0:
        return ZERO
    amount = rate * days
    cap = plan.maximum_fine
    if cap is not None and cap > 0:
        amount = min(amount, cap)
    return amount.quantize(CENT, rounding=ROUND_HALF_UP)


def overdue_fine(loan: Loan, *, at=None) -> Decimal:
    days = loan.overdue_days(at)
    return calculate_overdue_fine(loan, plan_for_member(loan.member), days)


# ---- Eligibility ----------------------------------------------------------------


def _raise(message: str, field: str = "member") -> NoReturn:
    raise ValidationError({field: [message]})


def borrowing_eligibility(
    member: Member | None,
    subscription: MembershipSubscription | None,
    *,
    display_plan: MembershipPlan | None = None,
) -> tuple[bool, str, MembershipPlan | None, int, Decimal]:
    """FR-MEM-004: the single borrowing eligibility check.

    Returns ``(allowed, reason, plan, active_loans, unpaid_fines)``. Requests,
    approvals, holds and the member's own view all call this function.
    """
    plan = subscription.plan if subscription is not None else display_plan
    if member is None:
        return False, "Only members can borrow physical items.", plan, 0, ZERO
    if not member.user.is_active:
        return False, "This account is not active. Please contact the library.", plan, 0, ZERO
    if not member.is_active_member:
        return (
            False,
            "Your membership is suspended or inactive. Please contact the library.",
            plan,
            0,
            ZERO,
        )
    active_count = Loan.objects.filter(
        member=member, status__in=[Loan.Status.ACTIVE, Loan.Status.OVERDUE]
    ).count()
    owed = unpaid_fine_total(member)
    if subscription is None:
        return False, "An active membership is required to borrow items.", plan, active_count, owed
    if plan is None or plan.loan_limit <= 0:
        return (
            False,
            "Your membership plan does not allow borrowing physical items.",
            plan,
            active_count,
            owed,
        )
    if active_count >= plan.loan_limit:
        return (
            False,
            f"Your plan allows {plan.loan_limit} item(s) at a time. "
            "Return one before borrowing another.",
            plan,
            active_count,
            owed,
        )
    if owed > ZERO:
        return (
            False,
            "Please clear your unpaid fines before borrowing another item.",
            plan,
            active_count,
            owed,
        )
    return True, "", plan, active_count, owed


def _check_member_can_borrow(
    member: Member | None,
    subscription: MembershipSubscription | None,
    *,
    lock: bool = False,
) -> MembershipPlan:
    allowed, reason, plan, _active, _owed = borrowing_eligibility(member, subscription)
    if not allowed or plan is None:
        _raise(reason or "Borrowing is not allowed.")
    return plan


def _check_item_available(item: PhysicalItem) -> None:
    from apps.catalogue.taxonomy import type_flags

    if not type_flags(item.resource)[0]:
        raise DigitalOnlyLoanError()
    if not item.circulation_eligible:
        _raise("This copy is not eligible for circulation.", "physical_item")
    if item.status != PhysicalItem.Status.AVAILABLE:
        _raise("This copy is not available to borrow.", "physical_item")
    if not item.loanable:
        _raise("This copy cannot be borrowed.", "physical_item")


def register_physical_item(resource, data: dict[str, Any], *, actor: Any) -> PhysicalItem:
    """Add a physical copy only for a physical-capable configured resource type."""
    from apps.catalogue.taxonomy import type_flags

    if not type_flags(resource)[0]:
        raise DigitalOnlyLoanError()
    allowed = {
        "call_number",
        "location_room",
        "location_shelf",
        "status",
        "loanable",
        "circulation_eligible",
    }
    fields = {key: value for key, value in data.items() if key in allowed}
    status = fields.get("status", PhysicalItem.Status.AVAILABLE)
    if status not in PhysicalItem.Status.values:
        _raise("Choose a valid copy status.", "status")
    return PhysicalItem.objects.create(resource=resource, created_by=actor, **fields)


def _check_no_pending_request(item: PhysicalItem, *, ignore_pk: int | None = None) -> None:
    queryset = BorrowingRequest.objects.filter(
        physical_item=item, status=BorrowingRequest.Status.PENDING
    )
    if ignore_pk is not None:
        queryset = queryset.exclude(pk=ignore_pk)
    if queryset.exists():
        _raise(
            "A borrowing request for this copy is already pending.",
            "physical_item",
        )


# ---- Borrowing requests ---------------------------------------------------------


def create_borrowing_request(user: Any, item: PhysicalItem) -> BorrowingRequest:
    """Validate eligibility and save a pending request. No loan is created here."""
    with transaction.atomic():
        locked_item = (
            PhysicalItem.objects.select_for_update()
            .select_related("resource")
            .filter(pk=item.pk)
            .first()
        )
        if locked_item is None:
            raise NotFound("The physical copy was not found.")
        member = _locked_member(user)
        if member is None:
            _raise("Only members can borrow physical items.")
        subscription = _locked_subscription(user)
        _check_member_can_borrow(member, subscription, lock=True)
        _check_item_available(locked_item)
        _check_no_pending_request(locked_item)
        try:
            return BorrowingRequest.objects.create(member=member, physical_item=locked_item)
        except IntegrityError as error:
            raise ValidationError(
                {"physical_item": ["A borrowing request for this copy is already pending."]}
            ) from error


def approve_request(request_id: int, actor: Any) -> Loan:
    """Approve one pending request and create its loan in a single transaction."""
    now = timezone.now()
    with transaction.atomic():
        borrowing_request = (
            BorrowingRequest.objects.select_for_update()
            .select_related("member__user", "physical_item__resource")
            .filter(pk=request_id)
            .first()
        )
        if borrowing_request is None:
            raise NotFound("The borrowing request was not found.")
        if borrowing_request.status != BorrowingRequest.Status.PENDING:
            _raise("This request has already been decided.", "status")

        item = (
            PhysicalItem.objects.select_for_update()
            .select_related("resource")
            .get(pk=borrowing_request.physical_item_id)
        )
        member = _locked_member(borrowing_request.member.user)
        if member is None:
            _raise("Only members can borrow physical items.")
        subscription = _locked_subscription(borrowing_request.member.user)
        plan = _check_member_can_borrow(member, subscription)
        _check_item_available(item)
        _check_no_pending_request(item, ignore_pk=borrowing_request.pk)

        due_date = now + timedelta(days=plan.loan_period_days)
        loan = Loan.objects.create(
            member=member,
            physical_item=item,
            borrowing_request=borrowing_request,
            borrowing_date=now,
            due_date=due_date,
            approved_by=actor,
        )
        borrowing_request.status = BorrowingRequest.Status.APPROVED
        borrowing_request.approved_at = now
        borrowing_request.processed_by = actor
        borrowing_request.save(
            update_fields=["status", "approved_at", "processed_by", "updated_at"]
        )
        item.status = PhysicalItem.Status.ON_LOAN
        item.save(update_fields=["status", "updated_at"])
        return loan


def reject_request(request_id: int, actor: Any, reason: str) -> BorrowingRequest:
    reason = (reason or "").strip()
    if not reason:
        _raise("Give a reason for rejecting the request.", "reason")
    now = timezone.now()
    with transaction.atomic():
        borrowing_request = (
            BorrowingRequest.objects.select_for_update()
            .select_related("member__user", "physical_item__resource")
            .filter(pk=request_id)
            .first()
        )
        if borrowing_request is None:
            raise NotFound("The borrowing request was not found.")
        if borrowing_request.status != BorrowingRequest.Status.PENDING:
            _raise("This request has already been decided.", "status")
        borrowing_request.status = BorrowingRequest.Status.REJECTED
        borrowing_request.rejected_at = now
        borrowing_request.processed_by = actor
        borrowing_request.rejection_reason = reason
        borrowing_request.save(
            update_fields=[
                "status",
                "rejected_at",
                "processed_by",
                "rejection_reason",
                "updated_at",
            ]
        )
        return borrowing_request


def cancel_request(request_id: int, user: Any) -> BorrowingRequest:
    """A member may withdraw their own pending request."""
    now = timezone.now()
    with transaction.atomic():
        borrowing_request = (
            BorrowingRequest.objects.select_for_update()
            .select_related("member__user", "physical_item__resource")
            .filter(pk=request_id)
            .first()
        )
        if borrowing_request is None:
            raise NotFound("The borrowing request was not found.")
        if borrowing_request.member.user_id != user.pk:
            raise PermissionDenied("You can only cancel your own request.")
        if borrowing_request.status != BorrowingRequest.Status.PENDING:
            _raise("Only a pending request can be cancelled.", "status")
        borrowing_request.status = BorrowingRequest.Status.CANCELLED
        borrowing_request.cancelled_at = now
        borrowing_request.save(update_fields=["status", "cancelled_at", "updated_at"])
        return borrowing_request


# ---- Returns --------------------------------------------------------------------


def _open_loan_for(item: PhysicalItem) -> Loan | None:
    return (
        Loan.objects.select_related("member__user", "physical_item__resource")
        .filter(
            physical_item=item,
            status__in=[Loan.Status.ACTIVE, Loan.Status.OVERDUE],
        )
        .order_by("-borrowing_date", "-id")
        .first()
    )


def return_preview(barcode: str | None, *, now=None) -> dict[str, Any]:
    """Everything the return desk shows after scanning a returned copy."""
    now = now or timezone.now()
    item = identify_item(barcode)
    if item is None:
        _raise("No physical item matches this barcode.", "barcode")
    loan = _open_loan_for(item)
    if loan is None:
        _raise("This copy is not on loan.", "barcode")
    days = loan.overdue_days(now)
    plan = plan_for_member(loan.member)
    fine_due = calculate_overdue_fine(loan, plan, days)
    existing = loan.fines.filter(kind=Fine.Kind.OVERDUE).first()
    return {
        "item": item,
        "loan": loan,
        "member": loan.member,
        "plan": plan,
        "now": now,
        "overdue_days": days,
        "fine_due": fine_due,
        "existing_fine": existing,
        "unpaid_fines": unpaid_fine_total(loan.member),
    }


def confirm_return(
    barcode: str | None,
    actor: Any,
    *,
    condition: str = Loan.ReturnCondition.GOOD,
    notes: str = "",
    now=None,
) -> Loan:
    """Close the open loan for a returned copy and update the item's status."""
    if condition not in Loan.ReturnCondition.values:
        _raise("Choose a valid condition for the returned copy.", "condition")
    now = now or timezone.now()
    with transaction.atomic():
        item = (
            PhysicalItem.objects.select_for_update()
            .select_related("resource")
            .filter(barcode=(barcode or "").strip())
            .first()
        )
        if item is None:
            _raise("No physical item matches this barcode.", "barcode")
        loan = (
            Loan.objects.select_for_update()
            .select_related("member__user", "physical_item__resource")
            .filter(
                physical_item=item,
                status__in=[Loan.Status.ACTIVE, Loan.Status.OVERDUE],
            )
            .order_by("-borrowing_date", "-id")
            .first()
        )
        if loan is None:
            _raise("This copy is not on loan.", "barcode")

        days = loan.overdue_days(now)
        plan = plan_for_member(loan.member)
        fine_amount = calculate_overdue_fine(loan, plan, days)

        loan.status = Loan.Status.RETURNED
        loan.actual_return_date = now
        loan.return_processed_by = actor
        loan.return_condition = condition
        loan.return_notes = (notes or "").strip()
        loan.save(
            update_fields=[
                "status",
                "actual_return_date",
                "return_processed_by",
                "return_condition",
                "return_notes",
                "updated_at",
            ]
        )

        if fine_amount > ZERO:
            existing = (
                Fine.objects.select_for_update().filter(loan=loan, kind=Fine.Kind.OVERDUE).first()
            )
            if existing is None:
                Fine.objects.create(
                    loan=loan,
                    member=loan.member,
                    amount=fine_amount,
                    reason=f"Overdue by {days} day(s)",
                    kind=Fine.Kind.OVERDUE,
                    days_overdue=days,
                )
            elif existing.payment_status == Fine.PaymentStatus.UNPAID:
                existing.amount = fine_amount
                existing.days_overdue = days
                existing.reason = f"Overdue by {days} day(s)"
                existing.save(update_fields=["amount", "days_overdue", "reason"])

        if condition == Loan.ReturnCondition.LOST:
            item.status = PhysicalItem.Status.MISSING
        elif condition == Loan.ReturnCondition.DAMAGED:
            item.status = PhysicalItem.Status.IN_MAINTENANCE
        else:
            item.status = PhysicalItem.Status.AVAILABLE
        item.save(update_fields=["status", "updated_at"])
        return loan


# ---- Fines ----------------------------------------------------------------------


def record_fine(
    loan: Loan,
    *,
    amount: Decimal | str,
    reason: str,
    kind: str = Fine.Kind.OTHER,
    actor: Any = None,
) -> Fine:
    """Record a manual damage or other charge. Overdue fines are made on return."""
    try:
        amount = Decimal(str(amount)).quantize(CENT, rounding=ROUND_HALF_UP)
    except (TypeError, ValueError, ArithmeticError) as error:
        raise ValidationError({"amount": ["Enter a valid amount."]}) from error
    if amount <= ZERO:
        _raise("The fine amount must be greater than zero.", "amount")
    if kind not in Fine.Kind.values:
        _raise("Choose a valid fine kind.", "kind")
    reason = (reason or "").strip()
    if not reason:
        _raise("Give a reason for the fine.", "reason")
    if kind == Fine.Kind.OVERDUE and loan.fines.filter(kind=Fine.Kind.OVERDUE).exists():
        _raise("An overdue fine already exists for this loan.", "kind")
    return Fine.objects.create(
        loan=loan,
        member=loan.member,
        amount=amount,
        reason=reason,
        kind=kind,
        days_overdue=loan.overdue_days(),
        processed_by=actor,
    )


def mark_fine_paid(fine: Fine, actor: Any = None) -> Fine:
    if fine.payment_status != Fine.PaymentStatus.UNPAID:
        _raise("Only an unpaid fine can be marked paid.", "payment_status")
    fine.payment_status = Fine.PaymentStatus.PAID
    fine.paid_at = timezone.now()
    fine.processed_by = actor
    fine.save(update_fields=["payment_status", "paid_at", "processed_by"])
    return fine


def waive_fine(fine: Fine, actor: Any = None, reason: str = "") -> Fine:
    reason = (reason or "").strip()
    if not reason:
        _raise("Give a reason for waiving the fine.", "reason")
    if fine.payment_status != Fine.PaymentStatus.UNPAID:
        _raise("Only an unpaid fine can be waived.", "payment_status")
    fine.payment_status = Fine.PaymentStatus.WAIVED
    fine.waived_at = timezone.now()
    fine.waived_reason = reason
    fine.processed_by = actor
    fine.save(
        update_fields=[
            "payment_status",
            "waived_at",
            "waived_reason",
            "processed_by",
        ]
    )
    return fine


# ---- Member and staff read models ------------------------------------------------


def member_circulation(user: Any) -> dict[str, Any]:
    """One member's loans, requests and fines. Never takes another member's id."""
    member = member_for(user)
    now = timezone.now()
    if member is None:
        return {
            "member": None,
            "subscription": None,
            "plan": None,
            "active_loans": Loan.objects.none(),
            "loan_history": Loan.objects.none(),
            "pending_requests": BorrowingRequest.objects.none(),
            "request_history": BorrowingRequest.objects.none(),
            "unpaid_fines": Fine.objects.none(),
            "fine_history": Fine.objects.none(),
            "eligibility": {
                "can_borrow": False,
                "reason": "Only members can borrow physical items.",
                "loan_limit": 0,
                "active_loans": 0,
                "unpaid_fine_total": "0.00",
            },
        }

    refresh_overdue_loans(now=now, member=member)
    subscription = current_subscription(user)
    plan = subscription.plan if subscription else plan_for_member(member)

    open_loans = (
        Loan.objects.filter(member=member, status__in=[Loan.Status.ACTIVE, Loan.Status.OVERDUE])
        .select_related("physical_item__resource")
        .prefetch_related("fines")
        .order_by("due_date", "id")
    )
    history = (
        Loan.objects.filter(member=member, status=Loan.Status.RETURNED)
        .select_related("physical_item__resource")
        .prefetch_related("fines")
        .order_by("-actual_return_date", "-id")[:100]
    )
    requests = (
        BorrowingRequest.objects.filter(member=member)
        .select_related("physical_item__resource")
        .order_by("-created_at", "-id")
    )
    fines = (
        Fine.objects.filter(member=member)
        .select_related("loan__physical_item__resource")
        .order_by("-created_at", "-id")
    )

    allowed, reason, plan, active_count, owed = borrowing_eligibility(
        member, subscription, display_plan=plan
    )
    limit = plan.loan_limit if plan else 0

    return {
        "member": member,
        "subscription": subscription,
        "plan": plan,
        "active_loans": open_loans,
        "loan_history": history,
        "pending_requests": requests.filter(status=BorrowingRequest.Status.PENDING),
        "request_history": requests.exclude(status=BorrowingRequest.Status.PENDING),
        "unpaid_fines": fines.filter(payment_status=Fine.PaymentStatus.UNPAID),
        "fine_history": fines.exclude(payment_status=Fine.PaymentStatus.UNPAID),
        "eligibility": {
            "can_borrow": allowed,
            "reason": reason,
            "loan_limit": limit,
            "active_loans": active_count,
            "unpaid_fine_total": f"{owed:.2f}",
        },
    }


def member_loans(user: Any) -> dict[str, list[dict[str, Any]]]:
    """The member profile's circulation section (ILMDAS-35).

    Kept as the single place other modules read a member's loans from. The keys match
    the frontend profile contract.
    """
    member = member_for(user)
    if member is None:
        return {"active": [], "history": []}

    refresh_overdue_loans(member=member)

    def row(loan: Loan) -> dict[str, Any]:
        item = loan.physical_item
        return {
            "id": loan.id,
            "barcode": item.barcode,
            "title": item.resource.title,
            "author": item.resource.creator,
            "borrowed_at": loan.borrowing_date,
            "due_at": loan.due_date,
            "returned_at": loan.actual_return_date,
            "status": loan.status,
        }

    active = (
        Loan.objects.filter(member=member, status__in=[Loan.Status.ACTIVE, Loan.Status.OVERDUE])
        .select_related("physical_item__resource")
        .order_by("-borrowing_date", "-id")
    )
    history = (
        Loan.objects.filter(member=member, status=Loan.Status.RETURNED)
        .select_related("physical_item__resource")
        .order_by("-actual_return_date", "-id")
    )
    return {"active": [row(loan) for loan in active], "history": [row(loan) for loan in history]}


def circulation_dashboard(*, now=None) -> dict[str, Any]:
    now = now or timezone.now()
    refresh_overdue_loans(now=now)
    local_now = timezone.localtime(now)
    today = local_now.replace(hour=0, minute=0, second=0, microsecond=0)

    open_loans = Loan.objects.filter(status__in=[Loan.Status.ACTIVE, Loan.Status.OVERDUE])
    unpaid = Fine.objects.filter(payment_status=Fine.PaymentStatus.UNPAID)
    recent_returns = (
        Loan.objects.filter(status=Loan.Status.RETURNED, actual_return_date__gte=today)
        .select_related("member__user", "physical_item__resource", "return_processed_by")
        .order_by("-actual_return_date", "-id")[:10]
    )
    recent_requests = BorrowingRequest.objects.select_related(
        "member__user", "physical_item__resource"
    ).order_by("-created_at", "-id")[:10]
    return {
        "active_loans": open_loans.count(),
        "pending_requests": BorrowingRequest.objects.filter(
            status=BorrowingRequest.Status.PENDING
        ).count(),
        "overdue_loans": Loan.objects.filter(status=Loan.Status.OVERDUE).count(),
        "returned_today": Loan.objects.filter(
            status=Loan.Status.RETURNED, actual_return_date__gte=today
        ).count(),
        "returned_total": Loan.objects.filter(status=Loan.Status.RETURNED).count(),
        "unpaid_fines": unpaid.count(),
        "unpaid_fine_total": f"{unpaid.aggregate(total=Sum('amount'))['total'] or ZERO:.2f}",
        "on_loan_items": PhysicalItem.objects.filter(status=PhysicalItem.Status.ON_LOAN).count(),
        "available_items": PhysicalItem.objects.filter(
            status=PhysicalItem.Status.AVAILABLE, loanable=True
        ).count(),
        "total_items": PhysicalItem.objects.count(),
        "recent_returns": recent_returns,
        "recent_requests": recent_requests,
        "generated_at": now,
    }
