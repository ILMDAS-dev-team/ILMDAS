"""Member register: a member exists only after an approved subscription (ILMDAS-32)."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError

from apps.accounts.constants import (
    ROLE_GUEST,
    ROLE_JOURNAL_EDITOR,
    ROLE_LIBRARIAN,
    ROLE_MANAGER,
    ROLE_SYSTEM_ADMINISTRATOR,
)
from apps.accounts.testing import make_user
from apps.audit.models import AuditRecord
from apps.core.exceptions import Conflict
from apps.membership import services
from apps.membership.models import (
    Member,
    MembershipRequest,
    MembershipSubscription,
    MemberStatusCode,
)
from apps.membership.testing import make_plan

MEMBERS_URL = "/api/v1/membership/manage/members/"


@pytest.fixture
def plan(db):
    return make_plan(
        name="Standard",
        slug="standard",
        price=Decimal("250.00"),
        currency="ETB",
        duration_months=12,
        loan_limit=3,
    )


@pytest.fixture
def premium(db):
    return make_plan(
        name="Premium",
        slug="premium",
        price=Decimal("500.00"),
        currency="ETB",
        duration_months=12,
        loan_limit=6,
    )


@pytest.fixture
def librarian(db):
    return make_user("lib1", ROLE_LIBRARIAN)


@pytest.fixture
def guest(db):
    user = make_user("guest1", email="chaltu@example.org")
    user.first_name = "Chaltu"
    user.last_name = "Bekele"
    user.save()
    return user


def _actions() -> list[str]:
    return list(AuditRecord.objects.order_by("id").values_list("action", flat=True))


def _approve(user, plan, librarian) -> Member:
    """Run the real request, payment and approval path for ``user``."""
    membership_request = services.create_request(user, plan)
    services.record_payment(membership_request, actor=librarian, method="cash", reference="R-1")
    services.approve(membership_request, actor=librarian)
    return Member.objects.get(user=user)


def _expire_all(user) -> None:
    """End every subscription of ``user`` and run the expiry job."""
    last = MembershipSubscription.objects.filter(user=user).latest("ends_at")
    services.expire_memberships(now=last.ends_at + timedelta(seconds=1))


# ---- Created by approval, never by hand ----


@pytest.mark.django_db
def test_no_member_record_before_approval(guest, plan, librarian):
    membership_request = services.create_request(guest, plan)
    services.record_payment(membership_request, actor=librarian, method="cash", reference="R-1")
    assert MembershipRequest.objects.get().status == MembershipRequest.Status.AWAITING_APPROVAL
    assert not Member.objects.exists()


@pytest.mark.django_db
def test_approval_creates_the_member_with_generated_identifiers(guest, plan, librarian):
    member = _approve(guest, plan, librarian)
    assert member.user == guest
    assert member.member_number.startswith("MBR-")
    assert member.digital_id.startswith("DIG-")
    assert member.category == plan.category
    assert member.status_id == MemberStatusCode.ACTIVE
    assert (member.first_name, member.last_name, member.email) == (
        "Chaltu",
        "Bekele",
        "chaltu@example.org",
    )
    assert member.created_by == librarian
    assert _actions()[-1] == "member.registered"


@pytest.mark.django_db
def test_staff_cannot_create_a_member_directly(api_client, librarian, plan):
    api_client.force_authenticate(librarian)
    response = api_client.post(
        MEMBERS_URL,
        {"first_name": "Walk", "last_name": "In", "category": "standard"},
        format="json",
    )
    assert response.status_code == 405
    assert not Member.objects.exists()


@pytest.mark.django_db
def test_member_numbers_are_sequential_and_unique(plan, librarian):
    first = _approve(make_user("a", email="a@example.org"), plan, librarian).member_number
    second = _approve(make_user("b", email="b@example.org"), plan, librarian).member_number
    assert int(second.rsplit("-", 1)[-1]) == int(first.rsplit("-", 1)[-1]) + 1
    assert Member.objects.values_list("digital_id", flat=True).distinct().count() == 2


@pytest.mark.django_db
def test_member_number_collision_is_retried(plan, librarian, monkeypatch):
    existing = _approve(make_user("a", email="a@example.org"), plan, librarian)
    real_candidate = services._member_number_candidate
    calls = {"count": 0}

    def candidate():
        calls["count"] += 1
        return existing.member_number if calls["count"] == 1 else real_candidate()

    monkeypatch.setattr(services, "_member_number_candidate", candidate)
    member = _approve(make_user("b", email="b@example.org"), plan, librarian)
    assert member.member_number != existing.member_number
    assert calls["count"] == 2


@pytest.mark.django_db
def test_other_integrity_errors_are_not_retried(guest, plan, librarian, monkeypatch):
    _approve(guest, plan, librarian)
    calls = {"count": 0}
    real_candidate = services._member_number_candidate

    def candidate():
        calls["count"] += 1
        return real_candidate()

    monkeypatch.setattr(services, "_member_number_candidate", candidate)
    # The account already has a member record: the one-to-one link fails, and that
    # is not an identifier collision.
    with pytest.raises(IntegrityError):
        services._create_member(guest, plan, actor=librarian)
    assert calls["count"] == 1


# ---- Renewal and expiry ----


@pytest.mark.django_db
def test_renewal_keeps_the_identifiers_and_follows_the_plan(guest, plan, premium, librarian):
    first = _approve(guest, plan, librarian)
    _expire_all(guest)
    first.refresh_from_db()
    assert first.status_id == MemberStatusCode.INACTIVE

    renewed = _approve(guest, premium, librarian)
    assert renewed.pk == first.pk
    assert renewed.member_number == first.member_number
    assert renewed.digital_id == first.digital_id
    assert renewed.category == premium.category
    assert renewed.status_id == MemberStatusCode.ACTIVE
    assert Member.objects.count() == 1
    assert _actions()[-1] == "member.updated"


@pytest.mark.django_db
def test_expiry_does_not_lift_a_suspension_and_renewal_is_refused(guest, plan, librarian):
    member = _approve(guest, plan, librarian)
    services.update_member(member, {"status": MemberStatusCode.SUSPENDED}, actor=librarian)
    _expire_all(guest)
    member.refresh_from_db()
    assert member.status_id == MemberStatusCode.SUSPENDED

    # A suspended member can't start a new period, during a period or after it
    # (ILMDAS-547); staff lift the suspension first.
    with pytest.raises(Conflict, match="not active"):
        services.create_request(guest, plan)
    member.refresh_from_db()
    assert member.status_id == MemberStatusCode.SUSPENDED


# ---- Updates and identifier stability ----


@pytest.mark.django_db
def test_update_changes_the_profile_but_not_identifiers_or_category(
    api_client, guest, plan, premium, librarian
):
    member = _approve(guest, plan, librarian)
    api_client.force_authenticate(librarian)
    response = api_client.patch(
        f"{MEMBERS_URL}{member.pk}/",
        {
            "phone": "+251911223344",
            "status": "suspended",
            "member_number": "HACK",
            "digital_id": "HACK",
            "category": "premium",
        },
        format="json",
    )
    assert response.status_code == 200
    assert response.data["phone"] == "+251911223344"
    assert response.data["status"] == "suspended"

    member.refresh_from_db()
    assert member.member_number.startswith("MBR-")
    assert member.digital_id.startswith("DIG-")
    assert member.category == plan.category
    updated = AuditRecord.objects.filter(action="member.updated").get()
    assert updated.details["fields"] == ["phone", "status"]
    # Contact details are not written to the audit trail.
    assert "+251911223344" not in str(updated.details)


@pytest.mark.django_db
def test_update_without_changes_is_not_audited(api_client, guest, plan, librarian):
    member = _approve(guest, plan, librarian)
    api_client.force_authenticate(librarian)
    response = api_client.patch(
        f"{MEMBERS_URL}{member.pk}/", {"first_name": "Chaltu"}, format="json"
    )
    assert response.status_code == 200
    assert "member.updated" not in _actions()


@pytest.mark.django_db
def test_invalid_status_is_rejected(api_client, guest, plan, librarian):
    member = _approve(guest, plan, librarian)
    api_client.force_authenticate(librarian)
    response = api_client.patch(f"{MEMBERS_URL}{member.pk}/", {"status": "bogus"}, format="json")
    assert response.status_code == 400


@pytest.mark.django_db
def test_model_refuses_to_change_identifiers(guest, plan, librarian):
    member = _approve(guest, plan, librarian)
    member.member_number = "MBR-OTHER"
    with pytest.raises(ValidationError):
        member.save()


# ---- List masking ----


@pytest.mark.django_db
def test_member_list_shows_full_contact_to_a_librarian(api_client, guest, plan, librarian):
    member = _approve(guest, plan, librarian)
    services.update_member(member, {"phone": "+251911223344"}, actor=librarian)
    api_client.force_authenticate(librarian)
    response = api_client.get(MEMBERS_URL)
    assert response.status_code == 200
    item = response.data[0]
    assert item["category"] == "standard"
    assert item["category_name"] == "Standard"
    assert item["user"] == guest.pk
    # Authorized staff see the same full values as the detail endpoint.
    assert item["email"] == "chaltu@example.org"
    assert item["phone"] == "+251911223344"


@pytest.mark.django_db
def test_member_list_masks_contact_for_a_manager(api_client, guest, plan, librarian):
    member = _approve(guest, plan, librarian)
    services.update_member(member, {"phone": "+251911223344"}, actor=librarian)
    api_client.force_authenticate(make_user("mgr", ROLE_MANAGER))
    response = api_client.get(MEMBERS_URL)
    assert response.status_code == 200
    item = response.data[0]
    assert item["email"] == "ch****@example.org"
    assert item["phone"] == "***********44"
    # Names remain visible so the register stays usable.
    assert item["first_name"] == "Chaltu"


# ---- Permissions ----


@pytest.mark.django_db
@pytest.mark.parametrize("roles", [(ROLE_GUEST,), (ROLE_JOURNAL_EDITOR,), ()])
def test_other_roles_cannot_see_or_edit_members(api_client, guest, plan, librarian, roles):
    member = _approve(guest, plan, librarian)
    api_client.force_authenticate(make_user("someone", *roles))
    assert api_client.get(MEMBERS_URL).status_code == 403
    response = api_client.patch(
        f"{MEMBERS_URL}{member.pk}/", {"first_name": "Changed"}, format="json"
    )
    assert response.status_code == 403
    member.refresh_from_db()
    assert member.first_name == "Chaltu"


@pytest.mark.django_db
def test_anonymous_cannot_see_members(api_client):
    assert api_client.get(MEMBERS_URL).status_code in (401, 403)


@pytest.mark.django_db
@pytest.mark.parametrize(
    "roles", [(ROLE_LIBRARIAN,), (ROLE_MANAGER,), (ROLE_SYSTEM_ADMINISTRATOR,)]
)
def test_member_manager_roles_see_the_register(api_client, guest, plan, librarian, roles):
    _approve(guest, plan, librarian)
    api_client.force_authenticate(make_user("staff", *roles))
    response = api_client.get(MEMBERS_URL)
    assert response.status_code == 200
    assert len(response.data) == 1
