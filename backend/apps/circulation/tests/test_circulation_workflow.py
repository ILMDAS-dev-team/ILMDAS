"""Physical circulation: requests, approval, returns, fines and QR labels."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.accounts.constants import ROLE_LIBRARIAN, ROLE_MEMBER
from apps.accounts.testing import make_user
from apps.catalogue.models import Resource
from apps.circulation.models import BorrowingRequest, Fine, Loan, PhysicalItem
from apps.membership.models import (
    Member,
    MembershipRequest,
    MembershipSubscription,
    seed_member_statuses,
)
from apps.membership.testing import make_plan

REQUESTS = "/api/v1/circulation/requests/"
LOANS = "/api/v1/circulation/loans/"
RETURNS = "/api/v1/circulation/returns/"
FINES = "/api/v1/circulation/fines/"
ITEMS = "/api/v1/circulation/items/"


@pytest.fixture
def plan(db):
    return make_plan(
        name="Standard",
        slug="standard",
        price=Decimal("250.00"),
        currency="ETB",
        duration_months=12,
        loan_limit=3,
        loan_period_days=14,
        fine_per_day=Decimal("2.50"),
    )


@pytest.fixture
def librarian(db):
    return make_user("librarian", ROLE_LIBRARIAN)


def make_member(username: str, plan, *, first_name="Test", last_name="Member"):
    seed_member_statuses()
    user = make_user(username, ROLE_MEMBER, email=f"{username}@example.org")
    user.first_name = first_name
    user.last_name = last_name
    user.save(update_fields=["first_name", "last_name"])
    member = Member.objects.create(
        member_number=f"MBR-TEST-{username.upper()}",
        digital_id=f"DIG-TEST-{username.upper()}",
        first_name=first_name,
        last_name=last_name,
        email=user.email,
        category=plan.category,
        user=user,
    )
    now = timezone.now()
    membership_request = MembershipRequest.objects.create(
        user=user,
        plan=plan,
        status=MembershipRequest.Status.APPROVED,
        amount=plan.price,
        currency=plan.currency,
    )
    MembershipSubscription.objects.create(
        user=user,
        plan=plan,
        request=membership_request,
        starts_at=now - timedelta(days=1),
        ends_at=now + timedelta(days=365),
    )
    return user, member


def make_item(barcode="PI-TEST-1", *, status=PhysicalItem.Status.AVAILABLE, loanable=True):
    book = Resource.objects.create(
        identifier=f"RES-{barcode}",
        title="Things Fall Apart",
        creator="Chinua Achebe",
        resource_type=Resource.ResourceType.BOOK,
        access_level=Resource.AccessLevel.PUBLIC,
        category=Resource.Category.LITERATURE,
        status=Resource.ResourceStatus.PUBLISHED,
        published_at=timezone.now(),
    )
    return PhysicalItem.objects.create(
        resource=book,
        barcode=barcode,
        call_number="823.914 ACH",
        location_room="Main reading room",
        location_shelf="Shelf B-03",
        status=status,
        loanable=loanable,
    )


def submit_request(api_client, user, item):
    api_client.force_authenticate(user)
    return api_client.post(REQUESTS, {"physical_item": item.pk}, format="json")


# ---- Borrowing requests ---------------------------------------------------------


@pytest.mark.django_db
def test_request_is_pending_and_does_not_create_a_loan(api_client, plan):
    member_user, _member = make_member("chaltu", plan)
    item = make_item()

    response = submit_request(api_client, member_user, item)

    assert response.status_code == 201
    assert response.data["status"] == BorrowingRequest.Status.PENDING
    assert BorrowingRequest.objects.count() == 1
    assert Loan.objects.count() == 0
    item.refresh_from_db()
    assert item.status == PhysicalItem.Status.AVAILABLE


@pytest.mark.django_db
def test_guest_without_membership_cannot_request(api_client, plan):
    guest = make_user("guest", email="guest@example.org")
    item = make_item()

    response = submit_request(api_client, guest, item)

    assert response.status_code == 400
    assert BorrowingRequest.objects.count() == 0


@pytest.mark.django_db
def test_expired_subscription_cannot_request(api_client, plan):
    member_user, _member = make_member("chaltu", plan)
    MembershipSubscription.objects.filter(user=member_user).update(
        starts_at=timezone.now() - timedelta(days=400),
        ends_at=timezone.now() - timedelta(days=1),
    )
    item = make_item()

    response = submit_request(api_client, member_user, item)

    assert response.status_code == 400
    assert BorrowingRequest.objects.count() == 0


@pytest.mark.django_db
def test_loan_limit_is_enforced(api_client, plan):
    plan.loan_limit = 1
    plan.save()
    member_user, member = make_member("chaltu", plan)
    first = make_item("PI-TEST-1", status=PhysicalItem.Status.ON_LOAN)
    Loan.objects.create(
        member=member,
        physical_item=first,
        due_date=timezone.now() + timedelta(days=7),
    )
    second = make_item("PI-TEST-2")

    response = submit_request(api_client, member_user, second)

    assert response.status_code == 400
    assert "allows 1" in str(response.data)


@pytest.mark.django_db
def test_unavailable_and_non_loanable_items_are_refused(api_client, plan):
    member_user, _member = make_member("chaltu", plan)
    on_loan = make_item("PI-ON-LOAN", status=PhysicalItem.Status.ON_LOAN)
    not_loanable = make_item("PI-NOT-LOANABLE", loanable=False)

    assert submit_request(api_client, member_user, on_loan).status_code == 400
    assert submit_request(api_client, member_user, not_loanable).status_code == 400
    assert BorrowingRequest.objects.count() == 0


@pytest.mark.django_db
def test_duplicate_pending_request_is_prevented(api_client, plan):
    member_user, _member = make_member("chaltu", plan)
    item = make_item()

    assert submit_request(api_client, member_user, item).status_code == 201
    response = submit_request(api_client, member_user, item)

    assert response.status_code == 400
    assert BorrowingRequest.objects.count() == 1


@pytest.mark.django_db
def test_unpaid_fines_block_borrowing(api_client, plan):
    member_user, member = make_member("chaltu", plan)
    borrowed = make_item("PI-OLD")
    loan = Loan.objects.create(
        member=member,
        physical_item=borrowed,
        due_date=timezone.now() - timedelta(days=2),
        status=Loan.Status.RETURNED,
        actual_return_date=timezone.now(),
    )
    Fine.objects.create(
        loan=loan,
        member=member,
        amount=Decimal("5.00"),
        reason="Damaged cover",
        kind=Fine.Kind.DAMAGE,
    )
    item = make_item("PI-NEW")

    response = submit_request(api_client, member_user, item)

    assert response.status_code == 400
    assert "unpaid fines" in str(response.data).lower()


# ---- Approval and rejection -----------------------------------------------------


@pytest.mark.django_db
def test_librarian_approval_creates_loan_and_updates_item(api_client, plan, librarian):
    member_user, member = make_member("chaltu", plan)
    item = make_item()
    created = submit_request(api_client, member_user, item)
    request_id = created.data["id"]

    api_client.force_authenticate(librarian)
    response = api_client.post(f"{REQUESTS}{request_id}/approve/")

    assert response.status_code == 200
    loan = Loan.objects.get()
    assert loan.member == member
    assert loan.physical_item == item
    assert loan.status == Loan.Status.ACTIVE
    assert loan.approved_by == librarian
    assert (
        timedelta(days=13, hours=23)
        < loan.due_date - loan.borrowing_date
        < timedelta(days=14, minutes=1)
    )
    item.refresh_from_db()
    assert item.status == PhysicalItem.Status.ON_LOAN
    borrowing_request = BorrowingRequest.objects.get(pk=request_id)
    assert borrowing_request.status == BorrowingRequest.Status.APPROVED
    assert borrowing_request.approved_at is not None
    assert borrowing_request.processed_by == librarian


@pytest.mark.django_db
def test_approval_is_not_repeatable(api_client, plan, librarian):
    member_user, _member = make_member("chaltu", plan)
    request_id = submit_request(api_client, member_user, make_item()).data["id"]
    api_client.force_authenticate(librarian)
    assert api_client.post(f"{REQUESTS}{request_id}/approve/").status_code == 200
    second = api_client.post(f"{REQUESTS}{request_id}/approve/")
    assert second.status_code == 400
    assert Loan.objects.count() == 1


@pytest.mark.django_db
def test_approval_revalidates_item_availability(api_client, plan, librarian):
    member_user, _member = make_member("chaltu", plan)
    item = make_item()
    request_id = submit_request(api_client, member_user, item).data["id"]
    item.status = PhysicalItem.Status.ON_LOAN
    item.save(update_fields=["status"])

    api_client.force_authenticate(librarian)
    response = api_client.post(f"{REQUESTS}{request_id}/approve/")

    assert response.status_code == 400
    assert Loan.objects.count() == 0


@pytest.mark.django_db
def test_only_staff_can_approve(api_client, plan):
    member_user, _member = make_member("chaltu", plan)
    request_id = submit_request(api_client, member_user, make_item()).data["id"]

    response = api_client.post(f"{REQUESTS}{request_id}/approve/")

    assert response.status_code == 403
    assert Loan.objects.count() == 0


@pytest.mark.django_db
def test_rejection_requires_a_reason_and_creates_no_loan(api_client, plan, librarian):
    member_user, _member = make_member("chaltu", plan)
    request_id = submit_request(api_client, member_user, make_item()).data["id"]
    api_client.force_authenticate(librarian)

    empty = api_client.post(f"{REQUESTS}{request_id}/reject/", {"reason": "  "}, format="json")
    assert empty.status_code == 400

    rejected = api_client.post(
        f"{REQUESTS}{request_id}/reject/",
        {"reason": "Membership documents need checking."},
        format="json",
    )
    assert rejected.status_code == 200
    borrowing_request = BorrowingRequest.objects.get(pk=request_id)
    assert borrowing_request.status == BorrowingRequest.Status.REJECTED
    assert borrowing_request.rejection_reason == "Membership documents need checking."
    assert borrowing_request.rejected_at is not None
    assert Loan.objects.count() == 0


@pytest.mark.django_db
def test_member_can_cancel_own_pending_request(api_client, plan):
    member_user, _member = make_member("chaltu", plan)
    request_id = submit_request(api_client, member_user, make_item()).data["id"]

    response = api_client.post(f"{REQUESTS}{request_id}/cancel/")

    assert response.status_code == 200
    assert BorrowingRequest.objects.get(pk=request_id).status == BorrowingRequest.Status.CANCELLED
    assert Loan.objects.count() == 0


# ---- Returns and fines ----------------------------------------------------------


def _active_loan(member, item, *, days_overdue=0):
    now = timezone.now()
    loan = Loan.objects.create(
        member=member,
        physical_item=item,
        borrowing_date=now - timedelta(days=14 + days_overdue),
        due_date=now - timedelta(days=days_overdue),
    )
    item.status = PhysicalItem.Status.ON_LOAN
    item.save(update_fields=["status"])
    return loan


@pytest.mark.django_db
def test_return_preview_shows_borrower_overdue_and_fine(api_client, plan, librarian):
    member_user, member = make_member("chaltu", plan)
    item = make_item()
    _active_loan(member, item, days_overdue=3)
    api_client.force_authenticate(librarian)

    response = api_client.get(f"{RETURNS}preview/", {"barcode": item.barcode})

    assert response.status_code == 200
    assert response.data["member_number"] == member.member_number
    assert response.data["overdue_days"] == 3
    assert Decimal(response.data["fine_due"]) == Decimal("7.50")
    assert response.data["item"]["barcode"] == item.barcode


@pytest.mark.django_db
def test_confirm_return_closes_loan_updates_item_and_records_fine(api_client, plan, librarian):
    member_user, member = make_member("chaltu", plan)
    item = make_item()
    loan = _active_loan(member, item, days_overdue=3)
    api_client.force_authenticate(librarian)

    response = api_client.post(
        f"{RETURNS}confirm/",
        {"barcode": item.barcode, "condition": "good", "notes": "Cover intact"},
        format="json",
    )

    assert response.status_code == 200
    loan.refresh_from_db()
    assert loan.status == Loan.Status.RETURNED
    assert loan.actual_return_date is not None
    assert loan.return_processed_by == librarian
    assert loan.return_condition == Loan.ReturnCondition.GOOD
    item.refresh_from_db()
    assert item.status == PhysicalItem.Status.AVAILABLE
    fine = Fine.objects.get(loan=loan)
    assert fine.amount == Decimal("7.50")
    assert fine.kind == Fine.Kind.OVERDUE
    assert fine.payment_status == Fine.PaymentStatus.UNPAID


@pytest.mark.django_db
def test_duplicate_return_is_prevented(api_client, plan, librarian):
    member_user, member = make_member("chaltu", plan)
    item = make_item()
    _active_loan(member, item)
    api_client.force_authenticate(librarian)
    payload = {"barcode": item.barcode, "condition": "good"}

    assert api_client.post(f"{RETURNS}confirm/", payload, format="json").status_code == 200
    second = api_client.post(f"{RETURNS}confirm/", payload, format="json")

    assert second.status_code == 400
    assert "not on loan" in str(second.data).lower()


@pytest.mark.django_db
def test_return_without_an_active_loan_is_refused(api_client, librarian):
    item = make_item()
    api_client.force_authenticate(librarian)

    response = api_client.post(
        f"{RETURNS}confirm/", {"barcode": item.barcode, "condition": "good"}, format="json"
    )

    assert response.status_code == 400


@pytest.mark.django_db
def test_damaged_return_sets_maintenance_status(api_client, plan, librarian):
    member_user, member = make_member("chaltu", plan)
    item = make_item()
    _active_loan(member, item)
    api_client.force_authenticate(librarian)

    response = api_client.post(
        f"{RETURNS}confirm/", {"barcode": item.barcode, "condition": "damaged"}, format="json"
    )

    assert response.status_code == 200
    item.refresh_from_db()
    assert item.status == PhysicalItem.Status.IN_MAINTENANCE


@pytest.mark.django_db
def test_zero_fine_rate_disables_overdue_fines(api_client, plan, librarian):
    plan.fine_per_day = Decimal("0.00")
    plan.save()
    member_user, member = make_member("chaltu", plan)
    item = make_item()
    _active_loan(member, item, days_overdue=5)
    api_client.force_authenticate(librarian)

    response = api_client.post(
        f"{RETURNS}confirm/", {"barcode": item.barcode, "condition": "good"}, format="json"
    )

    assert response.status_code == 200
    assert Fine.objects.count() == 0


@pytest.mark.django_db
def test_fine_can_be_paid_or_waived_once(api_client, plan, librarian):
    member_user, member = make_member("chaltu", plan)
    item = make_item()
    loan = _active_loan(member, item, days_overdue=2)
    fine = Fine.objects.create(
        loan=loan, member=member, amount=Decimal("4.00"), reason="Overdue", kind=Fine.Kind.OVERDUE
    )
    api_client.force_authenticate(librarian)

    paid = api_client.post(f"{FINES}{fine.pk}/pay/")
    assert paid.status_code == 200
    fine.refresh_from_db()
    assert fine.payment_status == Fine.PaymentStatus.PAID
    assert fine.paid_at is not None

    second = api_client.post(f"{FINES}{fine.pk}/pay/")
    assert second.status_code == 400


@pytest.mark.django_db
def test_fine_waiver_requires_a_reason(api_client, plan, librarian):
    member_user, member = make_member("chaltu", plan)
    item = make_item()
    loan = _active_loan(member, item)
    fine = Fine.objects.create(
        loan=loan, member=member, amount=Decimal("4.00"), reason="Damage", kind=Fine.Kind.DAMAGE
    )
    api_client.force_authenticate(librarian)

    missing = api_client.post(f"{FINES}{fine.pk}/waive/", {"reason": ""}, format="json")
    assert missing.status_code == 400

    waived = api_client.post(f"{FINES}{fine.pk}/waive/", {"reason": "Library error"}, format="json")
    assert waived.status_code == 200
    fine.refresh_from_db()
    assert fine.payment_status == Fine.PaymentStatus.WAIVED
    assert fine.waived_reason == "Library error"


@pytest.mark.django_db
def test_staff_can_record_a_damage_fine(api_client, plan, librarian):
    member_user, member = make_member("chaltu", plan)
    item = make_item()
    loan = _active_loan(member, item)
    api_client.force_authenticate(librarian)

    response = api_client.post(
        FINES,
        {"loan": loan.pk, "amount": "12.50", "reason": "Torn pages", "kind": "damage"},
        format="json",
    )

    assert response.status_code == 201
    assert Fine.objects.get().amount == Decimal("12.50")


# ---- Overdue, history and member isolation --------------------------------------


@pytest.mark.django_db
def test_overdue_is_derived_and_visible_to_staff_and_member(api_client, plan, librarian):
    member_user, member = make_member("chaltu", plan)
    item = make_item()
    loan = _active_loan(member, item, days_overdue=4)

    api_client.force_authenticate(librarian)
    response = api_client.get(f"{LOANS}?status=overdue")
    assert response.status_code == 200
    assert [row["id"] for row in response.data] == [loan.pk]
    assert response.data[0]["overdue_days"] == 4

    api_client.force_authenticate(member_user)
    mine = api_client.get("/api/v1/circulation/me/")
    assert mine.status_code == 200
    assert mine.data["active_loans"][0]["id"] == loan.pk
    assert mine.data["active_loans"][0]["status"] == Loan.Status.OVERDUE


@pytest.mark.django_db
def test_members_only_see_their_own_requests_and_loans(api_client, plan, librarian):
    first_user, _first = make_member("chaltu", plan)
    second_user, _second = make_member("abebe", plan)
    item = make_item()
    request_id = submit_request(api_client, first_user, item).data["id"]
    api_client.force_authenticate(librarian)
    api_client.post(f"{REQUESTS}{request_id}/approve/")

    api_client.force_authenticate(second_user)
    requests = api_client.get(REQUESTS)
    mine = api_client.get("/api/v1/circulation/me/")

    assert requests.status_code == 200
    assert requests.data == []
    assert mine.data["active_loans"] == []
    assert mine.data["pending_requests"] == []


@pytest.mark.django_db
def test_returned_loan_appears_in_history(api_client, plan, librarian):
    member_user, member = make_member("chaltu", plan)
    item = make_item()
    loan = _active_loan(member, item)
    loan.status = Loan.Status.RETURNED
    loan.actual_return_date = timezone.now()
    loan.save(update_fields=["status", "actual_return_date"])

    api_client.force_authenticate(member_user)
    mine = api_client.get("/api/v1/circulation/me/")
    assert mine.data["loan_history"][0]["id"] == loan.pk

    api_client.force_authenticate(librarian)
    history = api_client.get(f"{RETURNS}history/")
    assert history.status_code == 200
    assert history.data[0]["id"] == loan.pk


# ---- QR and labels --------------------------------------------------------------


@pytest.mark.django_db
def test_identify_physical_item_by_barcode(api_client, plan):
    member_user, _member = make_member("chaltu", plan)
    item = make_item()
    api_client.force_authenticate(member_user)

    response = api_client.get(f"{ITEMS}identify/", {"barcode": item.barcode})

    assert response.status_code == 200
    assert response.data["barcode"] == item.barcode
    assert response.data["resource_title"] == "Things Fall Apart"
    assert response.data["resource_creator"] == "Chinua Achebe"
    assert response.data["call_number"] == "823.914 ACH"
    assert response.data["status"] == PhysicalItem.Status.AVAILABLE


@pytest.mark.django_db
def test_unknown_barcode_returns_not_found(api_client, plan):
    member_user, _member = make_member("chaltu", plan)
    api_client.force_authenticate(member_user)
    assert api_client.get(f"{ITEMS}identify/", {"barcode": "missing"}).status_code == 404


@pytest.mark.django_db
def test_qr_png_svg_and_label_pdf(api_client, librarian):
    item = make_item()
    api_client.force_authenticate(librarian)

    png = api_client.get(f"{ITEMS}{item.pk}/qr.png")
    assert png.status_code == 200
    assert png["Content-Type"] == "image/png"
    assert png.content.startswith(b"\x89PNG")

    svg = api_client.get(f"{ITEMS}{item.pk}/qr.svg")
    assert svg.status_code == 200
    assert svg["Content-Type"] == "image/svg+xml"
    assert b"<svg" in svg.content

    label = api_client.get(f"{ITEMS}{item.pk}/label.pdf")
    assert label.status_code == 200
    assert label["Content-Type"] == "application/pdf"
    assert label.content.startswith(b"%PDF")


@pytest.mark.django_db
def test_bulk_labels_match_selected_items(api_client, librarian):
    first = make_item("PI-BULK-1")
    second = make_item("PI-BULK-2")
    api_client.force_authenticate(librarian)

    response = api_client.get(f"{ITEMS}labels.pdf", {"ids": f"{first.pk},{second.pk}"})

    assert response.status_code == 200
    assert response.content.startswith(b"%PDF")


@pytest.mark.django_db
def test_reprinting_keeps_the_same_barcode(api_client, librarian):
    item = make_item()
    original = item.barcode
    api_client.force_authenticate(librarian)

    assert api_client.get(f"{ITEMS}{item.pk}/qr.png").status_code == 200
    assert api_client.get(f"{ITEMS}{item.pk}/label.pdf").status_code == 200
    item.refresh_from_db()
    assert item.barcode == original
    assert PhysicalItem.objects.count() == 1


@pytest.mark.django_db
def test_members_cannot_manage_qr_labels(api_client, plan):
    member_user, _member = make_member("chaltu", plan)
    item = make_item()
    api_client.force_authenticate(member_user)

    assert api_client.get(f"{ITEMS}{item.pk}/qr.png").status_code == 403
    assert api_client.get(f"{ITEMS}labels.pdf", {"ids": str(item.pk)}).status_code == 403


@pytest.mark.django_db
def test_dashboard_reports_live_counts(api_client, plan, librarian):
    member_user, member = make_member("chaltu", plan)
    item = make_item()
    submit_request(api_client, member_user, item)
    _active_loan(member, make_item("PI-ON-LOAN"), days_overdue=2)
    api_client.force_authenticate(librarian)

    response = api_client.get("/api/v1/circulation/dashboard/")

    assert response.status_code == 200
    assert response.data["pending_requests"] == 1
    assert response.data["active_loans"] == 1
    assert response.data["overdue_loans"] == 1
    assert response.data["total_items"] == 2


@pytest.mark.django_db
def test_request_serializer_exposes_item_and_member_details(api_client, plan):
    member_user, member = make_member("chaltu", plan)
    item = make_item()
    response = submit_request(api_client, member_user, item)

    assert response.data["member_number"] == member.member_number
    assert response.data["member_name"] == "Test Member"
    assert response.data["item"]["resource_title"] == "Things Fall Apart"
    assert response.data["status_label"] == "Pending"
