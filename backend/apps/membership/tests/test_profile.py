"""A member's own profile and circulation history (ILMDAS-35, test ref MEM-03)."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

import pytest

from apps.accounts.constants import ROLE_LIBRARIAN
from apps.accounts.testing import make_user
from apps.circulation import services as circulation
from apps.membership import services
from apps.membership.models import Member, MembershipSubscription
from apps.membership.testing import make_plan

PROFILE_URL = "/api/v1/membership/me/profile/"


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
def librarian(db):
    return make_user("lib1", ROLE_LIBRARIAN)


def _subscribed(username: str, plan, librarian):
    user = make_user(username, email=f"{username}@example.org")
    user.first_name = username.title()
    user.save()
    membership_request = services.create_request(user, plan)
    services.record_payment(membership_request, actor=librarian, method="cash", reference="R-1")
    services.approve(membership_request, actor=librarian)
    return user


# ---- Own data ----


@pytest.mark.django_db
def test_member_sees_their_own_profile(api_client, plan, librarian):
    chaltu = _subscribed("chaltu", plan, librarian)
    member = Member.objects.get(user=chaltu)

    api_client.force_authenticate(chaltu)
    response = api_client.get(PROFILE_URL)

    assert response.status_code == 200
    body = response.data
    assert body["account"] == {
        "username": "chaltu",
        "first_name": "Chaltu",
        "last_name": "",
        "email": "chaltu@example.org",
    }
    assert body["isMember"] is True
    assert body["member"]["member_number"] == member.member_number
    assert body["member"]["digital_id"] == member.digital_id
    assert body["member"]["category"] == "standard"
    assert body["member"]["category_name"] == "Standard"
    # Their own contact details are shown in full, not masked.
    assert body["member"]["email"] == "chaltu@example.org"
    assert body["subscription"]["plan"]["slug"] == "standard"


@pytest.mark.django_db
def test_member_with_no_loans_gets_empty_history(api_client, plan, librarian):
    chaltu = _subscribed("chaltu", plan, librarian)
    api_client.force_authenticate(chaltu)
    response = api_client.get(PROFILE_URL)
    assert response.data["loans"] == {"active": [], "history": []}


@pytest.mark.django_db
def test_guest_without_a_subscription_sees_account_only(api_client):
    guest = make_user("guest1", email="guest1@example.org")
    api_client.force_authenticate(guest)
    response = api_client.get(PROFILE_URL)
    assert response.status_code == 200
    assert response.data["isMember"] is False
    assert response.data["member"] is None
    assert response.data["subscription"] is None
    assert response.data["account"]["username"] == "guest1"


@pytest.mark.django_db
def test_profile_is_not_cached(api_client, plan, librarian):
    chaltu = _subscribed("chaltu", plan, librarian)
    api_client.force_authenticate(chaltu)
    response = api_client.get(PROFILE_URL)
    assert response["Cache-Control"] == "no-store"


@pytest.mark.django_db
def test_expired_member_keeps_record_but_is_not_a_member(api_client, plan, librarian):
    chaltu = _subscribed("chaltu", plan, librarian)
    subscription = MembershipSubscription.objects.get(user=chaltu)
    services.expire_memberships(now=subscription.ends_at + timedelta(seconds=1))

    api_client.force_authenticate(chaltu)
    response = api_client.get(PROFILE_URL)

    assert response.status_code == 200
    assert response.data["isMember"] is False
    assert response.data["subscription"] is None
    # The member number and record outlive the subscription.
    assert response.data["member"]["member_number"] == Member.objects.get(user=chaltu).member_number


# ---- Cross-member denial ----


@pytest.mark.django_db
def test_a_member_id_in_the_request_is_ignored(api_client, plan, librarian, monkeypatch):
    chaltu = _subscribed("chaltu", plan, librarian)
    abebe = _subscribed("abebe", plan, librarian)
    other = Member.objects.get(user=abebe)
    asked_for: list = []

    def loans(user):
        asked_for.append(user)
        return {"active": [], "history": []}

    monkeypatch.setattr(circulation, "member_loans", loans)
    api_client.force_authenticate(chaltu)
    response = api_client.get(
        PROFILE_URL,
        {"member": other.pk, "member_id": other.pk, "user": abebe.pk, "user_id": abebe.pk},
    )

    assert response.status_code == 200
    assert response.data["account"]["username"] == "chaltu"
    assert response.data["member"]["member_number"] != other.member_number
    assert "abebe" not in str(response.data)
    # Circulation history is read for the caller only.
    assert asked_for == [chaltu]


@pytest.mark.django_db
def test_there_is_no_per_member_profile_path(api_client, plan, librarian):
    chaltu = _subscribed("chaltu", plan, librarian)
    other = Member.objects.get(user=_subscribed("abebe", plan, librarian))
    api_client.force_authenticate(chaltu)
    assert api_client.get(f"{PROFILE_URL}{other.pk}/").status_code == 404


@pytest.mark.django_db
def test_a_member_cannot_use_the_staff_register(api_client, plan, librarian):
    chaltu = _subscribed("chaltu", plan, librarian)
    other = Member.objects.get(user=_subscribed("abebe", plan, librarian))
    api_client.force_authenticate(chaltu)
    response = api_client.get(f"/api/v1/membership/manage/members/{other.pk}/")
    assert response.status_code == 403


# ---- Anonymous access ----


@pytest.mark.django_db
def test_anonymous_visitor_must_sign_in(api_client):
    response = api_client.get(PROFILE_URL)
    assert response.status_code in (401, 403)
    assert "account" not in response.data


# ---- Read-only ----


@pytest.mark.django_db
@pytest.mark.parametrize("method", ["post", "put", "patch", "delete"])
def test_profile_is_read_only(api_client, plan, librarian, method):
    chaltu = _subscribed("chaltu", plan, librarian)
    before = Member.objects.get(user=chaltu)
    api_client.force_authenticate(chaltu)
    response = getattr(api_client, method)(
        PROFILE_URL, {"member_number": "HACK", "first_name": "Changed"}, format="json"
    )
    assert response.status_code == 405
    after = Member.objects.get(user=chaltu)
    assert (after.member_number, after.first_name) == (before.member_number, before.first_name)
