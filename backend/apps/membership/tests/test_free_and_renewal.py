"""Free plans start at once, and members renew early or after expiry (ILMDAS-547)."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils import timezone

from apps.accounts.constants import ROLE_LIBRARIAN, ROLE_MANAGER, ROLE_MEMBER
from apps.accounts.models import UserRole
from apps.accounts.testing import make_user
from apps.audit.models import AuditRecord
from apps.core.exceptions import Conflict
from apps.membership import services
from apps.membership.constants import RENEWAL_WINDOW_DAYS
from apps.membership.models import (
    Member,
    MembershipRequest,
    MembershipSubscription,
    MemberStatusCode,
)
from apps.membership.testing import make_plan

ME_URL = "/api/v1/membership/me/"
PLANS_URL = "/api/v1/membership/manage/plans/"


@pytest.fixture
def librarian(db):
    return make_user("lib1", ROLE_LIBRARIAN)


@pytest.fixture
def standard(db):
    return make_plan(name="Standard", slug="standard", price=Decimal("250"), duration_months=12)


@pytest.fixture
def free(db):
    return make_plan(name="Free", slug="free", price=Decimal("0"), duration_months=1)


@pytest.fixture
def guest(db):
    return make_user("guest1", email="guest@example.org")


def _approve(user, plan, librarian) -> MembershipSubscription:
    membership_request = services.create_request(user, plan)
    services.record_payment(membership_request, actor=librarian, method="cash", reference="R-1")
    _, subscription = services.approve(membership_request, actor=librarian)
    return subscription


def _roles(user) -> set[str]:
    return set(UserRole.objects.filter(user=user).values_list("role__code", flat=True))


def _move_period(subscription: MembershipSubscription, *, ends_in: timedelta) -> None:
    """Shift a subscription so it ends ``ends_in`` from now."""
    now = timezone.now()
    MembershipSubscription.objects.filter(pk=subscription.pk).update(
        starts_at=now - timedelta(days=300), ends_at=now + ends_in
    )


# ---- Free plans ----


@pytest.mark.django_db
def test_free_plan_starts_at_once(guest, free):
    membership_request = services.create_request(guest, free)

    assert membership_request.status == MembershipRequest.Status.APPROVED
    assert membership_request.decided_by is None
    assert guest.is_member is True
    assert ROLE_MEMBER in _roles(guest)
    member = Member.objects.get(user=guest)
    assert member.created_by is None
    approved = AuditRecord.objects.get(action="membership.approved")
    assert approved.actor_username == "system"
    assert approved.details["free_plan"] is True


@pytest.mark.django_db
def test_free_plan_with_documents_waits_for_approval_without_payment(guest, librarian):
    plan = make_plan(
        name="Free researcher",
        slug="free-researcher",
        price=Decimal("0"),
        duration_months=6,
        requires_documents=True,
    )
    membership_request = services.create_request(guest, plan)
    assert membership_request.status == MembershipRequest.Status.AWAITING_APPROVAL
    assert membership_request.payment_reference == "free plan"
    assert guest.is_member is False


@pytest.mark.django_db
def test_free_plan_through_the_api(api_client, guest, free):
    api_client.force_authenticate(guest)
    response = api_client.post("/api/v1/membership/requests/", {"plan": "free"}, format="json")
    assert response.status_code == 201
    assert response.data["status"] == "approved"
    assert api_client.get(ME_URL).data["isMember"] is True


# ---- Renewal ----


@pytest.mark.django_db
def test_renewal_before_the_window_is_refused_with_the_opening_date(guest, standard, librarian):
    _approve(guest, standard, librarian)
    with pytest.raises(Conflict, match="You can renew from"):
        services.create_request(guest, standard)


@pytest.mark.django_db
def test_renewal_in_the_window_starts_when_the_current_period_ends(guest, standard, librarian):
    current = _approve(guest, standard, librarian)
    _move_period(current, ends_in=timedelta(days=RENEWAL_WINDOW_DAYS - 5))
    current.refresh_from_db()

    renewal = _approve(guest, standard, librarian)

    assert renewal.starts_at == current.ends_at
    assert renewal.ends_at > current.ends_at
    approved = AuditRecord.objects.filter(action="membership.approved").latest("id")
    assert approved.details["renewal"] is True
    # Only one renewal can be waiting.
    with pytest.raises(Conflict, match="already renewed"):
        services.create_request(guest, standard)


@pytest.mark.django_db
def test_expiry_with_a_waiting_renewal_keeps_the_member_active(guest, standard, librarian):
    current = _approve(guest, standard, librarian)
    _move_period(current, ends_in=timedelta(days=10))
    current.refresh_from_db()
    _approve(guest, standard, librarian)

    services.expire_memberships(now=current.ends_at + timedelta(seconds=1))

    member = Member.objects.get(user=guest)
    assert member.status_id == MemberStatusCode.ACTIVE
    assert ROLE_MEMBER in _roles(guest)


@pytest.mark.django_db
def test_after_expiry_the_same_plan_can_be_requested_again(guest, standard, librarian):
    first = _approve(guest, standard, librarian)
    services.expire_memberships(now=first.ends_at + timedelta(seconds=1))
    MembershipSubscription.objects.filter(pk=first.pk).update(
        starts_at=timezone.now() - timedelta(days=400),
        ends_at=timezone.now() - timedelta(days=1),
    )
    assert guest.is_member is False

    again = services.create_request(guest, standard)
    assert again.plan == standard


# ---- What /me/ says about renewal ----


@pytest.mark.django_db
def test_me_offers_the_last_plan_after_expiry(api_client, guest, standard, librarian):
    first = _approve(guest, standard, librarian)
    MembershipSubscription.objects.filter(pk=first.pk).update(
        starts_at=timezone.now() - timedelta(days=400),
        ends_at=timezone.now() - timedelta(days=1),
    )
    api_client.force_authenticate(guest)
    renewal = api_client.get(ME_URL).data["renewal"]
    assert renewal["can_renew"] is True
    assert renewal["opens_at"] is None
    assert renewal["last_plan"]["slug"] == "standard"
    assert renewal["last_ended_at"] is not None


@pytest.mark.django_db
def test_me_shows_when_renewal_opens_and_the_upcoming_period(
    api_client, guest, standard, librarian
):
    current = _approve(guest, standard, librarian)
    api_client.force_authenticate(guest)
    body = api_client.get(ME_URL).data
    assert body["renewal"]["can_renew"] is False
    assert body["renewal"]["opens_at"] is not None
    assert body["upcoming_subscription"] is None

    _move_period(current, ends_in=timedelta(days=5))
    _approve(guest, standard, librarian)
    body = api_client.get(ME_URL).data
    assert body["upcoming_subscription"]["plan"]["slug"] == "standard"
    assert body["renewal"]["can_renew"] is False


@pytest.mark.django_db
def test_me_does_not_offer_a_retired_last_plan(api_client, guest, standard, librarian):
    first = _approve(guest, standard, librarian)
    services.expire_memberships(now=first.ends_at + timedelta(seconds=1))
    standard.is_active = False
    standard.save()
    api_client.force_authenticate(guest)
    assert api_client.get(ME_URL).data["renewal"]["last_plan"] is None


# ---- Book subjects on plans ----


@pytest.mark.django_db
def test_plan_subjects_are_saved_and_validated(api_client, standard):
    api_client.force_authenticate(make_user("mgr", ROLE_MANAGER))
    url = f"{PLANS_URL}{standard.pk}/"
    saved = api_client.patch(url, {"covered_subjects": ["science", "history"]}, format="json")
    assert saved.status_code == 200
    assert saved.data["covered_subjects"] == ["history", "science"]
    assert saved.data["covered_subject_labels"] == ["History", "Science"]

    bad = api_client.patch(url, {"covered_subjects": ["astrology"]}, format="json")
    assert bad.status_code == 400

    public = api_client.get("/api/v1/membership/plans/").data[0]
    assert public["covered_subject_labels"] == ["History", "Science"]
    assert public["is_free"] is False


@pytest.mark.django_db
def test_model_rejects_unknown_subjects(standard):
    standard.covered_subjects = ["astrology"]
    with pytest.raises(DjangoValidationError):
        standard.full_clean()


@pytest.mark.django_db
def test_suspended_member_cannot_renew_in_the_window(api_client, guest, standard, librarian):
    current = _approve(guest, standard, librarian)
    services.update_member(
        guest.member_profile, {"status": MemberStatusCode.SUSPENDED}, actor=librarian
    )
    _move_period(current, ends_in=timedelta(days=5))

    with pytest.raises(Conflict, match="not active"):
        services.create_request(guest, standard)
    api_client.force_authenticate(guest)
    assert api_client.get(ME_URL).data["renewal"]["can_renew"] is False


# ---- Review fixes ----


@pytest.mark.django_db
def test_a_second_free_plan_request_does_not_stack_another_period(guest, free):
    services.create_request(guest, free)
    with pytest.raises(Conflict):
        services.create_request(guest, free)
    assert MembershipSubscription.objects.filter(user=guest).count() == 1


@pytest.mark.django_db
def test_a_one_month_period_of_30_days_does_not_open_renewal_at_once(guest, free):
    services.create_request(guest, free)
    now = timezone.now()
    # A one-month period started in a 30-day month: the 30-day window would open today.
    MembershipSubscription.objects.filter(user=guest).update(
        starts_at=now - timedelta(minutes=1), ends_at=now + timedelta(days=30)
    )

    with pytest.raises(Conflict, match="You can renew from"):
        services.create_request(guest, free)
    assert MembershipSubscription.objects.filter(user=guest).count() == 1


@pytest.mark.django_db
def test_the_renewal_window_is_at_most_half_the_period(guest, free):
    services.create_request(guest, free)
    subscription = MembershipSubscription.objects.get(user=guest)
    period = subscription.ends_at - subscription.starts_at

    assert services.renewal_opens_at(subscription) == subscription.ends_at - period / 2


@pytest.mark.django_db
def test_suspended_member_whose_period_ended_cannot_start_a_free_plan(
    api_client, guest, standard, free, librarian
):
    current = _approve(guest, standard, librarian)
    services.update_member(
        guest.member_profile, {"status": MemberStatusCode.SUSPENDED}, actor=librarian
    )
    services.expire_memberships(now=current.ends_at + timedelta(seconds=1))

    with pytest.raises(Conflict, match="not active"):
        services.create_request(guest, free)
    assert ROLE_MEMBER not in _roles(guest)
    api_client.force_authenticate(guest)
    assert api_client.get(ME_URL).data["renewal"]["can_renew"] is False


@pytest.mark.django_db
def test_lapsed_inactive_member_can_join_again(guest, standard, free, librarian):
    current = _approve(guest, standard, librarian)
    _move_period(current, ends_in=timedelta(seconds=-1))
    services.expire_memberships()
    assert Member.objects.get(user=guest).status_id == MemberStatusCode.INACTIVE

    membership_request = services.create_request(guest, free)

    assert membership_request.status == MembershipRequest.Status.APPROVED
    assert Member.objects.get(user=guest).status_id == MemberStatusCode.ACTIVE


@pytest.mark.django_db
def test_approval_is_refused_if_the_member_was_suspended_after_asking(guest, standard, librarian):
    current = _approve(guest, standard, librarian)
    _move_period(current, ends_in=timedelta(days=5))
    renewal = services.create_request(guest, standard)
    services.record_payment(renewal, actor=librarian, method="cash", reference="R-2")
    services.update_member(
        guest.member_profile, {"status": MemberStatusCode.SUSPENDED}, actor=librarian
    )

    with pytest.raises(Conflict, match="status is not active"):
        services.approve(renewal, actor=librarian)
    assert MembershipSubscription.objects.filter(user=guest).count() == 1


@pytest.mark.django_db
def test_category_moves_when_the_renewal_starts_without_waiting_for_expiry(
    guest, standard, librarian
):
    student = make_plan(name="Student", slug="student", price=Decimal("100"), duration_months=12)
    current = _approve(guest, standard, librarian)
    _move_period(current, ends_in=timedelta(days=10))
    current.refresh_from_db()
    _approve(guest, student, librarian)

    # Before the renewal starts nothing moves.
    assert services.start_due_renewals(guest) == 0
    # Once it has started, the category follows it even though expiry has not run.
    assert services.start_due_renewals(guest, now=current.ends_at + timedelta(seconds=1)) == 1
    assert Member.objects.get(user=guest).category_id == student.category_id
    assert services.start_due_renewals(guest, now=current.ends_at + timedelta(seconds=2)) == 0


@pytest.mark.django_db
def test_early_renewal_moves_the_category_only_when_its_period_starts(guest, standard, librarian):
    student = make_plan(name="Student", slug="student", price=Decimal("100"), duration_months=12)
    current = _approve(guest, standard, librarian)
    _move_period(current, ends_in=timedelta(days=10))
    current.refresh_from_db()

    _approve(guest, student, librarian)
    member = Member.objects.get(user=guest)
    assert member.category_id == standard.category_id  # still in the Standard period

    services.expire_memberships(now=current.ends_at + timedelta(seconds=1))
    member.refresh_from_db()
    assert member.category_id == student.category_id
    assert member.status_id == MemberStatusCode.ACTIVE


@pytest.mark.django_db
def test_free_plan_audit_is_by_system_but_keeps_the_request_ip(api_client, guest, free):
    api_client.force_authenticate(guest)
    response = api_client.post(
        "/api/v1/membership/requests/",
        {"plan": "free"},
        format="json",
        REMOTE_ADDR="203.0.113.7",
    )
    assert response.status_code == 201
    for action in ("membership.approved", "role.assigned", "member.registered"):
        record = AuditRecord.objects.get(action=action)
        assert record.actor_username == "system", action
        assert record.ip_address == "203.0.113.7", action
    # The guest's own request is still recorded as theirs.
    assert AuditRecord.objects.get(action="membership.requested").actor_username == "guest1"


@pytest.mark.django_db
@pytest.mark.parametrize("value", [[["history"]], {"a": 1}, "history"])
def test_model_rejects_subjects_that_are_not_a_list_of_codes(standard, value):
    standard.covered_subjects = value
    with pytest.raises(DjangoValidationError):
        standard.full_clean()
