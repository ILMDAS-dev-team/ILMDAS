"""Member categories and statuses as reference data (ILMDAS-33, test ref MEM-01).

Acceptance criteria:
1. A member cannot be saved with a retired category.
2. An administrator can add a category and mark it inactive.
3. An inactive status prevents the member from being treated as active.
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from apps.accounts.constants import ROLE_LIBRARIAN, ROLE_MANAGER, ROLE_SYSTEM_ADMINISTRATOR
from apps.accounts.testing import make_user
from apps.audit.models import AuditRecord
from apps.core.exceptions import Conflict
from apps.membership import services
from apps.membership.models import Member, MemberCategory, MemberStatus, MemberStatusCode
from apps.membership.testing import make_category, make_plan

CATEGORIES_URL = "/api/v1/membership/manage/categories/"
STATUSES_URL = "/api/v1/membership/manage/statuses/"
PLANS_URL = "/api/v1/membership/manage/plans/"
MEMBERS_URL = "/api/v1/membership/manage/members/"


@pytest.fixture
def admin(db):
    return make_user("admin1", ROLE_SYSTEM_ADMINISTRATOR)


@pytest.fixture
def librarian(db):
    return make_user("lib1", ROLE_LIBRARIAN)


@pytest.fixture
def plan(db):
    return make_plan(name="Standard", slug="standard", price=Decimal("250.00"), duration_months=12)


@pytest.fixture
def guest(db):
    return make_user("guest1", email="chaltu@example.org")


def _paid_request(user, plan, librarian):
    membership_request = services.create_request(user, plan)
    services.record_payment(membership_request, actor=librarian, method="cash", reference="R-1")
    return membership_request


def _member(user, plan, librarian) -> Member:
    services.approve(_paid_request(user, plan, librarian), actor=librarian)
    return Member.objects.get(user=user)


def _actions() -> list[str]:
    return list(AuditRecord.objects.order_by("id").values_list("action", flat=True))


# ---- Seeded system statuses ----


@pytest.mark.django_db
def test_system_statuses_are_seeded():
    statuses = {s.code: s for s in MemberStatus.objects.all()}
    assert set(statuses) >= set(MemberStatusCode.values)
    assert statuses["active"].counts_as_active is True
    assert statuses["suspended"].counts_as_active is False
    assert statuses["inactive"].counts_as_active is False
    assert all(statuses[code].is_system for code in MemberStatusCode.values)


# ---- Criterion 2: an administrator adds a category and retires it ----


@pytest.mark.django_db
def test_admin_adds_and_retires_a_category(api_client, admin):
    api_client.force_authenticate(admin)
    created = api_client.post(CATEGORIES_URL, {"code": "student", "name": "Student"}, format="json")
    assert created.status_code == 201
    assert created.data["is_active"] is True
    # A category has no fee: prices stay on the plans.
    assert "price" not in created.data and "fee" not in created.data

    retired = api_client.patch(
        f"{CATEGORIES_URL}{created.data['id']}/", {"is_active": False}, format="json"
    )
    assert retired.status_code == 200
    assert MemberCategory.objects.get(code="student").is_active is False
    assert _actions() == [
        "membership.category.created",
        "membership.category.updated",
        "membership.category.retired",
    ]

    active_only = api_client.get(f"{CATEGORIES_URL}?active=1")
    assert "student" not in [row["code"] for row in active_only.data]
    assert api_client.delete(f"{CATEGORIES_URL}{created.data['id']}/").status_code == 405


@pytest.mark.django_db
def test_category_code_cannot_change(api_client, admin):
    category = make_category("student", "Student")
    api_client.force_authenticate(admin)
    response = api_client.patch(f"{CATEGORIES_URL}{category.pk}/", {"code": "pupil"}, format="json")
    assert response.status_code == 400
    assert "code" in response.data["errors"]


@pytest.mark.django_db
@pytest.mark.parametrize("url", [CATEGORIES_URL, STATUSES_URL])
@pytest.mark.parametrize("roles", [(ROLE_MANAGER,), (ROLE_LIBRARIAN,), ()])
def test_only_an_administrator_changes_reference_data(api_client, url, roles):
    api_client.force_authenticate(make_user("someone", *roles))
    response = api_client.post(url, {"code": "x", "name": "X"}, format="json")
    assert response.status_code == 403


@pytest.mark.django_db
def test_staff_who_pick_values_can_read_them(api_client):
    api_client.force_authenticate(make_user("mgr", ROLE_MANAGER))
    assert api_client.get(CATEGORIES_URL).status_code == 200
    api_client.force_authenticate(make_user("lib", ROLE_LIBRARIAN))
    assert api_client.get(STATUSES_URL).status_code == 200
    assert api_client.get(CATEGORIES_URL).status_code == 403


@pytest.mark.django_db
def test_anonymous_cannot_see_reference_data(api_client):
    assert api_client.get(CATEGORIES_URL).status_code in (401, 403)
    assert api_client.get(STATUSES_URL).status_code in (401, 403)


# ---- Statuses ----


@pytest.mark.django_db
def test_admin_adds_and_retires_a_status(api_client, admin):
    api_client.force_authenticate(admin)
    created = api_client.post(
        STATUSES_URL,
        {"code": "on_hold", "name": "On hold", "counts_as_active": False},
        format="json",
    )
    assert created.status_code == 201
    assert created.data["is_system"] is False
    retired = api_client.patch(
        f"{STATUSES_URL}{created.data['id']}/", {"is_active": False}, format="json"
    )
    assert retired.status_code == 200
    assert _actions()[-1] == "membership.status.retired"


@pytest.mark.django_db
@pytest.mark.parametrize("payload", [{"is_active": False}, {"counts_as_active": False}])
def test_system_statuses_cannot_be_retired_or_change_meaning(api_client, admin, payload):
    active = MemberStatus.objects.get(code=MemberStatusCode.ACTIVE)
    api_client.force_authenticate(admin)
    response = api_client.patch(f"{STATUSES_URL}{active.pk}/", payload, format="json")
    assert response.status_code == 400
    active.refresh_from_db()
    assert active.is_active is True and active.counts_as_active is True


@pytest.mark.django_db
def test_system_status_can_be_renamed(api_client, admin):
    suspended = MemberStatus.objects.get(code=MemberStatusCode.SUSPENDED)
    api_client.force_authenticate(admin)
    response = api_client.patch(
        f"{STATUSES_URL}{suspended.pk}/", {"name": "Suspended (staff)"}, format="json"
    )
    assert response.status_code == 200


# ---- Criterion 1: a retired category or status is refused ----


@pytest.mark.django_db
def test_member_cannot_be_saved_with_a_retired_category(guest, plan, librarian):
    member = _member(guest, plan, librarian)
    retired = make_category("retired", "Retired", is_active=False)
    member.category = retired
    with pytest.raises(ValidationError) as error:
        member.save()
    assert "category" in error.value.message_dict


@pytest.mark.django_db
def test_member_keeps_a_category_retired_later_and_can_still_be_edited(
    api_client, guest, plan, librarian
):
    member = _member(guest, plan, librarian)
    MemberCategory.objects.filter(pk=plan.category_id).update(is_active=False)
    api_client.force_authenticate(librarian)
    response = api_client.patch(
        f"{MEMBERS_URL}{member.pk}/", {"phone": "+251911000000"}, format="json"
    )
    assert response.status_code == 200
    assert response.data["category"] == "standard"


@pytest.mark.django_db
def test_approval_is_refused_when_the_plans_category_is_retired(guest, plan, librarian):
    membership_request = _paid_request(guest, plan, librarian)
    MemberCategory.objects.filter(pk=plan.category_id).update(is_active=False)
    with pytest.raises(Conflict):
        services.approve(membership_request, actor=librarian)
    assert not Member.objects.exists()
    assert not guest.subscriptions.exists()


@pytest.mark.django_db
def test_a_plan_in_a_retired_category_cannot_be_requested(api_client, guest, plan):
    MemberCategory.objects.filter(pk=plan.category_id).update(is_active=False)
    api_client.force_authenticate(guest)
    response = api_client.post("/api/v1/membership/requests/", {"plan": "standard"}, format="json")
    assert response.status_code == 400
    assert "standard" not in [p["slug"] for p in api_client.get("/api/v1/membership/plans/").data]


@pytest.mark.django_db
def test_a_plan_cannot_be_put_in_a_retired_category(api_client, admin):
    make_category("retired", "Retired", is_active=False)
    api_client.force_authenticate(admin)
    response = api_client.post(
        PLANS_URL,
        {
            "name": "Old",
            "slug": "old",
            "category": "retired",
            "price": "10.00",
            "currency": "ETB",
            "duration_months": 1,
        },
        format="json",
    )
    assert response.status_code == 400
    assert "category" in response.data["errors"]


@pytest.mark.django_db
def test_a_retired_status_cannot_be_given_to_a_member(api_client, guest, plan, librarian):
    member = _member(guest, plan, librarian)
    MemberStatus.objects.create(code="on_hold", name="On hold", is_active=False)
    api_client.force_authenticate(librarian)
    response = api_client.patch(f"{MEMBERS_URL}{member.pk}/", {"status": "on_hold"}, format="json")
    assert response.status_code == 400
    member.refresh_from_db()
    assert member.status_id == MemberStatusCode.ACTIVE


# ---- Criterion 3: an inactive status means the member is not treated as active ----


@pytest.mark.django_db
def test_active_member_is_a_member(guest, plan, librarian):
    member = _member(guest, plan, librarian)
    assert member.is_active_member is True
    assert guest.is_member is True


@pytest.mark.django_db
@pytest.mark.parametrize("code", [MemberStatusCode.SUSPENDED, MemberStatusCode.INACTIVE])
def test_system_inactive_statuses_end_membership(guest, plan, librarian, code):
    member = _member(guest, plan, librarian)
    services.update_member(member, {"status": code}, actor=librarian)
    assert Member.objects.get(pk=member.pk).is_active_member is False
    # Still inside the paid period, but not treated as a member.
    assert guest.subscriptions.filter(expired_at__isnull=True).exists()
    assert guest.is_member is False


@pytest.mark.django_db
def test_custom_status_that_does_not_count_as_active_ends_membership(
    api_client, guest, plan, librarian
):
    member = _member(guest, plan, librarian)
    MemberStatus.objects.create(code="on_hold", name="On hold", counts_as_active=False)
    api_client.force_authenticate(librarian)
    response = api_client.patch(f"{MEMBERS_URL}{member.pk}/", {"status": "on_hold"}, format="json")
    assert response.status_code == 200
    assert response.data["status"] == "on_hold"
    assert response.data["status_name"] == "On hold"
    assert response.data["is_active_member"] is False
    assert guest.is_member is False

    api_client.force_authenticate(guest)
    me = api_client.get("/api/v1/membership/me/")
    assert me.data["isMember"] is False
    assert me.data["member"]["status"] == "on_hold"


@pytest.mark.django_db
def test_custom_status_that_counts_as_active_keeps_membership(guest, plan, librarian):
    member = _member(guest, plan, librarian)
    MemberStatus.objects.create(code="honorary", name="Honorary", counts_as_active=True)
    services.update_member(member, {"status": "honorary"}, actor=librarian)
    assert guest.is_member is True


# ---- Review fixes ----


@pytest.mark.django_db
def test_member_on_a_retired_status_can_still_be_edited(api_client, guest, plan, librarian):
    """The staff form always sends the current status; a retired one is kept."""
    member = _member(guest, plan, librarian)
    on_hold = MemberStatus.objects.create(code="on_hold", name="On hold")
    services.update_member(member, {"status": "on_hold"}, actor=librarian)
    on_hold.is_active = False
    on_hold.save()

    api_client.force_authenticate(librarian)
    response = api_client.patch(
        f"{MEMBERS_URL}{member.pk}/",
        {"status": "on_hold", "phone": "+251911000000"},
        format="json",
    )
    assert response.status_code == 200
    assert response.data["status"] == "on_hold"
    assert response.data["phone"] == "+251911000000"


@pytest.mark.django_db
def test_admin_site_cannot_delete_categories_or_statuses(rf, admin):
    from django.contrib.admin.sites import site

    request = rf.get("/")
    request.user = admin
    for model in (MemberCategory, MemberStatus):
        assert site._registry[model].has_delete_permission(request) is False


@pytest.mark.django_db
def test_expiry_lapses_any_status_that_counts_as_active(guest, plan, librarian):
    member = _member(guest, plan, librarian)
    MemberStatus.objects.create(code="honorary", name="Honorary", counts_as_active=True)
    services.update_member(member, {"status": "honorary"}, actor=librarian)

    last = guest.subscriptions.latest("ends_at")
    services.expire_memberships(now=last.ends_at + timedelta(seconds=1))

    member.refresh_from_db()
    assert member.status_id == MemberStatusCode.INACTIVE
    assert member.is_active_member is False


@pytest.mark.django_db
def test_suspended_member_is_neither_a_member_nor_a_guest(api_client, guest, plan, librarian):
    member = _member(guest, plan, librarian)
    services.update_member(member, {"status": MemberStatusCode.SUSPENDED}, actor=librarian)

    assert guest.is_member is False
    assert guest.is_guest is False  # still within a paid period
    api_client.force_authenticate(guest)
    me = api_client.get("/api/v1/membership/me/").data
    assert me["isMember"] is False
    assert me["subscription"] is not None
    assert me["member"]["is_active_member"] is False
    assert me["member"]["status_name"] == "Suspended"


@pytest.mark.django_db
def test_category_with_requests_in_progress_cannot_be_retired(api_client, admin, guest, plan):
    services.create_request(guest, plan)
    api_client.force_authenticate(admin)
    url = f"{CATEGORIES_URL}{plan.category_id}/"

    refused = api_client.patch(url, {"is_active": False}, format="json")
    assert refused.status_code == 400
    assert "is_active" in refused.data["errors"]
    assert MemberCategory.objects.get(pk=plan.category_id).is_active is True

    services.reject(guest.membership_requests.get(), actor=admin, reason="Test")
    assert api_client.patch(url, {"is_active": False}, format="json").status_code == 200


@pytest.mark.django_db
def test_reference_data_audit_lists_only_changed_fields(api_client, admin):
    category = make_category("student", "Student")
    api_client.force_authenticate(admin)
    url = f"{CATEGORIES_URL}{category.pk}/"

    same = {"name": "Student", "description": "", "sort_order": 0}
    assert api_client.patch(url, same, format="json").status_code == 200
    assert not AuditRecord.objects.filter(action="membership.category.updated").exists()

    assert api_client.patch(url, {**same, "name": "Students"}, format="json").status_code == 200
    updated = AuditRecord.objects.get(action="membership.category.updated")
    assert updated.details["fields"] == ["name"]


@pytest.mark.django_db
def test_staff_plan_list_flags_a_retired_category(api_client, admin, plan):
    MemberCategory.objects.filter(pk=plan.category_id).update(is_active=False)
    api_client.force_authenticate(admin)
    row = api_client.get(PLANS_URL).data[0]
    assert row["is_active"] is True
    assert row["category_is_active"] is False
