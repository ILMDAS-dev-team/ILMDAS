"""Contact-data visibility and masking (ILMDAS-36 / SEC-01 / FR-MEM-006 / FR-SEC-001).

Covers the centralized rules end to end: the masking helpers, the caller/ownership
resolver, real serializer output, the member directory API (list + detail, IDOR),
the staff approval queue, and the guarantee that public responses never serialize
member contact fields.
"""

from __future__ import annotations

from decimal import Decimal
from types import SimpleNamespace

import pytest
from django.contrib.auth.models import AnonymousUser

from apps.accounts.constants import (
    ROLE_GUEST,
    ROLE_LIBRARIAN,
    ROLE_MANAGER,
    ROLE_MEMBER,
    ROLE_SYSTEM_ADMINISTRATOR,
)
from apps.accounts.contact_visibility import (
    ContactVisibility,
    apply_contact_visibility,
    mask_address,
    mask_contact_field,
    mask_email,
    mask_name,
    mask_phone,
    request_contact_visibility,
    resolve_contact_visibility,
)
from apps.accounts.models import User
from apps.accounts.serializers import (
    MemberDetailSerializer,
    UserProfileSerializer,
    UserSummarySerializer,
)
from apps.accounts.testing import make_user
from apps.membership.models import MembershipPlan, MembershipRequest
from apps.membership.serializers import StaffMembershipRequestSerializer
from apps.membership.testing import make_plan

FULL_EMAIL = "chaltu@example.org"


def _request_for(user):
    """A minimal request-like object carrying the authenticated caller."""

    return SimpleNamespace(user=user)


# ---- Masking helpers ----


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("ifnan@example.com", "if***@example.com"),
        ("chaltu@example.org", "ch****@example.org"),
        ("a@b.co", "*@b.co"),
    ],
)
def test_mask_email_keeps_domain_and_hides_local_part(value, expected):
    assert mask_email(value) == expected


@pytest.mark.parametrize("value", [None, "", "   ", "not-an-email", "@nolocal.com", "local@"])
def test_mask_email_handles_missing_and_malformed_safely(value):
    masked = mask_email(value)
    if not value or not value.strip():
        assert masked == value
    else:
        assert isinstance(masked, str)
        assert "*" in masked
        # A malformed value must not leak a full, unmasked local part.
        assert masked != value.strip()


def test_mask_phone_keeps_only_the_last_two_digits():
    assert mask_phone("+251912345") == "********45"
    assert mask_phone("+251987654") == "********54"
    assert mask_phone("1234") == "**34"


@pytest.mark.parametrize("value", [None, "", "12"])
def test_mask_phone_handles_short_and_missing(value):
    masked = mask_phone(value)
    if not value:
        assert masked == value
    else:
        assert set(masked) == {"*"}


def test_mask_address_obscures_all_but_the_start():
    masked = mask_address("12 Main Street, Addis Ababa")
    assert masked.startswith("12")
    assert "*" in masked
    assert "Main" not in masked
    assert mask_address(None) is None


def test_mask_name_keeps_only_the_initial():
    assert mask_name("Chaltu") == "C*****"
    assert mask_name(None) is None


def test_mask_contact_field_falls_back_to_generic_mask():
    assert mask_contact_field("email", "x@y.com") == mask_email("x@y.com")
    assert "*" in mask_contact_field("nickname", "something")


def test_apply_contact_visibility_none_omits_every_field():
    data = {"id": 1, "username": "u", "email": FULL_EMAIL, "first_name": "Chaltu"}
    result = apply_contact_visibility(data, ContactVisibility.NONE)
    assert "email" not in result
    assert "first_name" not in result
    assert result["username"] == "u"


def test_apply_contact_visibility_masked_replaces_values():
    data = {"email": FULL_EMAIL, "first_name": "Chaltu", "last_name": "Bekele"}
    result = apply_contact_visibility(data, ContactVisibility.MASKED)
    assert result["email"] == "ch****@example.org"
    assert result["first_name"] == "C*****"
    assert result["last_name"] == "B*****"


def test_apply_contact_visibility_full_is_a_no_op():
    data = {"email": FULL_EMAIL}
    assert apply_contact_visibility(dict(data), ContactVisibility.FULL) == data


# ---- Resolver ----


@pytest.mark.django_db
def test_resolver_public_caller_gets_nothing():
    target = make_user("target", ROLE_MEMBER, email=FULL_EMAIL)
    assert resolve_contact_visibility(AnonymousUser(), target) == ContactVisibility.NONE
    assert resolve_contact_visibility(None, target) == ContactVisibility.NONE


@pytest.mark.django_db
def test_resolver_member_sees_own_record_in_full():
    member = make_user("m", ROLE_MEMBER, email=FULL_EMAIL)
    assert resolve_contact_visibility(member, member) == ContactVisibility.FULL


@pytest.mark.django_db
def test_resolver_member_sees_another_member_masked():
    member = make_user("m", ROLE_MEMBER)
    other = make_user("other", ROLE_MEMBER, email=FULL_EMAIL)
    assert resolve_contact_visibility(member, other) == ContactVisibility.MASKED


@pytest.mark.django_db
@pytest.mark.parametrize(
    "roles",
    [(ROLE_LIBRARIAN,), (ROLE_SYSTEM_ADMINISTRATOR,)],
)
def test_resolver_authorized_staff_see_full(roles):
    staff = make_user("staff", *roles)
    other = make_user("other", ROLE_MEMBER, email=FULL_EMAIL)
    assert resolve_contact_visibility(staff, other) == ContactVisibility.FULL


@pytest.mark.django_db
@pytest.mark.parametrize("roles", [(ROLE_MANAGER,), (ROLE_GUEST,)])
def test_resolver_other_roles_are_masked(roles):
    caller = make_user("caller", *roles)
    other = make_user("other", ROLE_MEMBER, email=FULL_EMAIL)
    assert resolve_contact_visibility(caller, other) == ContactVisibility.MASKED


@pytest.mark.django_db
def test_resolver_superuser_sees_full():
    admin = User.objects.create_superuser(
        username="root",
        password="Irreecha-Lib-2026!",  # pragma: allowlist secret
        email="root@example.org",
    )
    other = make_user("other", ROLE_MEMBER, email=FULL_EMAIL)
    assert resolve_contact_visibility(admin, other) == ContactVisibility.FULL


@pytest.mark.django_db
def test_request_resolver_caches_the_staff_check():
    staff = make_user("lib", ROLE_LIBRARIAN)
    request = _request_for(staff)
    assert request_contact_visibility(request) == ContactVisibility.FULL
    assert request._contact_staff is True


# ---- Serializer output ----


@pytest.mark.django_db
def test_user_summary_serializer_masks_for_a_member_viewing_another():
    member = make_user("m", ROLE_MEMBER)
    other = make_user("other", ROLE_MEMBER, email=FULL_EMAIL)
    data = UserSummarySerializer(other, context={"request": _request_for(member)}).data
    assert data["email"] == "ch****@example.org"
    assert data["username"] == "other"


@pytest.mark.django_db
def test_user_summary_serializer_shows_full_for_a_librarian():
    librarian = make_user("lib", ROLE_LIBRARIAN)
    other = make_user("other", ROLE_MEMBER, email=FULL_EMAIL)
    data = UserSummarySerializer(other, context={"request": _request_for(librarian)}).data
    assert data["email"] == FULL_EMAIL


@pytest.mark.django_db
def test_user_summary_serializer_omits_email_without_a_request():
    other = make_user("other", ROLE_MEMBER, email=FULL_EMAIL)
    data = UserSummarySerializer(other).data
    assert "email" not in data


@pytest.mark.django_db
def test_member_detail_serializer_own_record_is_full():
    member = make_user("m", ROLE_MEMBER, email=FULL_EMAIL, first_name="Chaltu", last_name="Bekele")
    data = MemberDetailSerializer(member, context={"request": _request_for(member)}).data
    assert data["email"] == FULL_EMAIL
    assert data["first_name"] == "Chaltu"
    assert data["last_name"] == "Bekele"


@pytest.mark.django_db
def test_member_detail_serializer_other_record_is_masked():
    member = make_user("m", ROLE_MEMBER)
    other = make_user(
        "other", ROLE_MEMBER, email=FULL_EMAIL, first_name="Chaltu", last_name="Bekele"
    )
    data = MemberDetailSerializer(other, context={"request": _request_for(member)}).data
    assert data["email"] == "ch****@example.org"
    assert data["first_name"] == "C*****"
    assert data["last_name"] == "B*****"
    assert data["username"] == "other"


@pytest.mark.django_db
def test_user_profile_serializer_own_login_is_full():
    member = make_user("m", ROLE_MEMBER, email=FULL_EMAIL)
    data = UserProfileSerializer(member, context={"request": _request_for(member)}).data
    assert data["email"] == FULL_EMAIL


# ---- Member directory API ----


@pytest.mark.django_db
def test_member_list_is_masked_for_a_member(api_client):
    member = make_user("m", ROLE_MEMBER)
    make_user("other", ROLE_MEMBER, email=FULL_EMAIL)
    api_client.force_authenticate(member)
    response = api_client.get("/api/v1/members/")
    assert response.status_code == 200
    entry = next(item for item in response.data if item["username"] == "other")
    assert entry["email"] == "ch****@example.org"


@pytest.mark.django_db
def test_member_list_is_full_for_a_librarian(api_client):
    make_user("lib", ROLE_LIBRARIAN)
    make_user("other", ROLE_MEMBER, email=FULL_EMAIL)
    api_client.force_authenticate(User.objects.get(username="lib"))
    response = api_client.get("/api/v1/members/")
    assert response.status_code == 200
    entry = next(item for item in response.data if item["username"] == "other")
    assert entry["email"] == FULL_EMAIL


@pytest.mark.django_db
def test_member_list_is_masked_for_a_manager(api_client):
    make_user("mgr", ROLE_MANAGER)
    make_user("other", ROLE_MEMBER, email=FULL_EMAIL)
    api_client.force_authenticate(User.objects.get(username="mgr"))
    response = api_client.get("/api/v1/members/")
    entry = next(item for item in response.data if item["username"] == "other")
    assert entry["email"] == "ch****@example.org"


@pytest.mark.django_db
def test_member_list_requires_authentication(api_client):
    response = api_client.get("/api/v1/members/")
    assert response.status_code in (401, 403)


@pytest.mark.django_db
def test_member_detail_own_record_is_full(api_client):
    member = make_user("m", ROLE_MEMBER, email=FULL_EMAIL, first_name="Chaltu")
    api_client.force_authenticate(member)
    response = api_client.get(f"/api/v1/members/{member.pk}/")
    assert response.status_code == 200
    assert response.data["email"] == FULL_EMAIL
    assert response.data["first_name"] == "Chaltu"


@pytest.mark.django_db
def test_member_detail_other_record_is_masked(api_client):
    member = make_user("m", ROLE_MEMBER)
    other = make_user("other", ROLE_MEMBER, email=FULL_EMAIL, first_name="Chaltu")
    api_client.force_authenticate(member)
    response = api_client.get(f"/api/v1/members/{other.pk}/")
    assert response.status_code == 200
    assert response.data["email"] == "ch****@example.org"
    assert response.data["first_name"] == "C*****"
    # Account state and roles are not part of another member's directory entry.
    assert "status" not in response.data
    assert "roles" not in response.data


@pytest.mark.django_db
def test_member_detail_does_not_expose_staff_accounts(api_client):
    member = make_user("m", ROLE_MEMBER)
    staff = make_user("staff", ROLE_LIBRARIAN, email=FULL_EMAIL)
    api_client.force_authenticate(member)
    response = api_client.get(f"/api/v1/members/{staff.pk}/")
    assert response.status_code == 404


@pytest.mark.django_db
def test_member_list_excludes_inactive_accounts(api_client):
    member = make_user("m", ROLE_MEMBER)
    inactive = make_user("inactive", ROLE_MEMBER, email=FULL_EMAIL)
    inactive.status = "suspended"
    inactive.save(update_fields=["status"])
    api_client.force_authenticate(member)
    response = api_client.get("/api/v1/members/")
    assert response.status_code == 200
    usernames = {item["username"] for item in response.data}
    assert "inactive" not in usernames
    assert "m" in usernames


@pytest.mark.django_db
def test_member_list_search_narrows_the_directory(api_client):
    member = make_user("m", ROLE_MEMBER)
    make_user("chaltu", ROLE_MEMBER, email=FULL_EMAIL)
    make_user("other", ROLE_MEMBER)
    api_client.force_authenticate(member)
    response = api_client.get("/api/v1/members/", {"search": "chaltu"})
    assert response.status_code == 200
    assert [item["username"] for item in response.data] == ["chaltu"]


@pytest.mark.django_db
def test_changing_the_member_id_does_not_bypass_ownership(api_client):
    member = make_user("m", ROLE_MEMBER)
    other = make_user("other", ROLE_MEMBER, email=FULL_EMAIL)
    api_client.force_authenticate(member)
    # The member asks for a different id: still masked, never the full value.
    response = api_client.get(f"/api/v1/members/{other.pk}/")
    assert response.status_code == 200
    assert response.data["email"] != FULL_EMAIL
    assert response.data["email"] == "ch****@example.org"


@pytest.mark.django_db
def test_member_detail_is_full_for_a_librarian(api_client):
    other = make_user("other", ROLE_MEMBER, email=FULL_EMAIL)
    api_client.force_authenticate(make_user("lib", ROLE_LIBRARIAN))
    response = api_client.get(f"/api/v1/members/{other.pk}/")
    assert response.data["email"] == FULL_EMAIL


@pytest.mark.django_db
def test_member_detail_requires_authentication(api_client):
    other = make_user("other", ROLE_MEMBER, email=FULL_EMAIL)
    response = api_client.get(f"/api/v1/members/{other.pk}/")
    assert response.status_code in (401, 403)


@pytest.mark.django_db
def test_admin_user_list_still_shows_full_email(api_client):
    make_user("admin", ROLE_SYSTEM_ADMINISTRATOR)
    make_user("other", ROLE_MEMBER, email=FULL_EMAIL)
    api_client.force_authenticate(User.objects.get(username="admin"))
    response = api_client.get("/api/v1/users/")
    assert response.status_code == 200
    entry = next(item for item in response.data if item["username"] == "other")
    assert entry["email"] == FULL_EMAIL


# ---- Staff approval queue (nested serializer) ----


def _paid_request_for(user, plan):
    return MembershipRequest.objects.create(
        user=user,
        plan=plan,
        amount=plan.price,
        currency=plan.currency,
        status=MembershipRequest.Status.AWAITING_APPROVAL,
    )


@pytest.mark.django_db
def test_staff_queue_masks_applicant_for_a_manager():
    plan = make_plan(name="Standard", slug="standard", price=Decimal("250.00"), duration_months=12)
    applicant = make_user("applicant", email=FULL_EMAIL, first_name="Chaltu", last_name="Bekele")
    membership_request = _paid_request_for(applicant, plan)
    manager = make_user("mgr", ROLE_MANAGER)

    data = StaffMembershipRequestSerializer(
        membership_request, context={"request": _request_for(manager)}
    ).data
    assert data["user"]["email"] == "ch****@example.org"
    assert data["user"]["first_name"] == "C*****"
    assert data["user"]["username"] == "applicant"


@pytest.mark.django_db
def test_staff_queue_shows_full_applicant_for_a_librarian():
    plan = make_plan(name="Standard", slug="standard", price=Decimal("250.00"), duration_months=12)
    applicant = make_user("applicant", email=FULL_EMAIL, first_name="Chaltu")
    membership_request = _paid_request_for(applicant, plan)
    librarian = make_user("lib", ROLE_LIBRARIAN)

    data = StaffMembershipRequestSerializer(
        membership_request, context={"request": _request_for(librarian)}
    ).data
    assert data["user"]["email"] == FULL_EMAIL
    assert data["user"]["first_name"] == "Chaltu"


# ---- Public responses never carry contact fields ----


def test_public_plan_payload_has_no_contact_fields():
    from apps.membership.serializers import PublicPlanSerializer

    plan = MembershipPlan(
        name="Standard", slug="standard", price=Decimal("250.00"), duration_months=12
    )
    data = PublicPlanSerializer(plan).data
    for field in ("email", "phone", "address", "first_name", "last_name"):
        assert field not in data


@pytest.mark.django_db
def test_public_homepage_payload_has_no_contact_fields(api_client):
    response = api_client.get("/api/v1/website/home/")
    assert response.status_code == 200
    serialized = str(response.data).lower()
    for field in ("email", "phone", "address"):
        assert field not in serialized


@pytest.mark.django_db
def test_public_membership_plans_have_no_contact_fields(api_client):
    make_plan(name="Standard", slug="standard", price=Decimal("250.00"), duration_months=12)
    response = api_client.get("/api/v1/membership/plans/")
    assert response.status_code == 200
    for plan in response.data:
        for field in ("email", "phone", "address"):
            assert field not in plan
