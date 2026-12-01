"""Member register: registration, identifiers, duplicates and audit (ILMDAS-32)."""

from __future__ import annotations

from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from apps.accounts.constants import (
    ROLE_GUEST,
    ROLE_JOURNAL_EDITOR,
    ROLE_LIBRARIAN,
    ROLE_MANAGER,
    ROLE_SYSTEM_ADMINISTRATOR,
)
from apps.accounts.testing import make_user
from apps.audit.models import AuditRecord
from apps.membership import services
from apps.membership.models import Member, MembershipPlan, MemberStatus

MEMBERS_URL = "/api/v1/membership/manage/members/"


@pytest.fixture
def plan(db):
    return MembershipPlan.objects.create(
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


def _payload(**overrides):
    data = {
        "first_name": "Chaltu",
        "last_name": "Bekele",
        "email": "chaltu@example.org",
        "phone": "+251911223344",
        "category": "standard",
        "status": "active",
    }
    data.update(overrides)
    return data


def _create(api_client, actor, **overrides):
    api_client.force_authenticate(actor)
    return api_client.post(MEMBERS_URL, _payload(**overrides), format="json")


def _actions() -> list[str]:
    return list(AuditRecord.objects.order_by("id").values_list("action", flat=True))


# ---- Registration and identifiers ----


@pytest.mark.django_db
def test_librarian_registers_a_member_with_generated_identifiers(api_client, librarian, plan):
    response = _create(api_client, librarian)
    assert response.status_code == 201
    body = response.data
    assert body["member_number"].startswith("MBR-")
    assert body["digital_id"].startswith("DIG-")
    assert body["category"] == "standard"
    assert body["category_name"] == "Standard"
    assert body["status"] == MemberStatus.ACTIVE

    member = Member.objects.get()
    assert member.member_number == body["member_number"]
    assert member.digital_id == body["digital_id"]
    assert member.category == plan
    assert member.created_by == librarian
    assert _actions() == ["member.registered"]


@pytest.mark.django_db
def test_member_numbers_are_sequential_and_unique(api_client, librarian, plan):
    first = _create(api_client, librarian, email="a@example.org", phone="+251911000001").data[
        "member_number"
    ]
    second = _create(api_client, librarian, email="b@example.org", phone="+251911000002").data[
        "member_number"
    ]
    assert first != second
    assert int(second.rsplit("-", 1)[-1]) == int(first.rsplit("-", 1)[-1]) + 1
    assert Member.objects.values_list("member_number", flat=True).distinct().count() == 2


@pytest.mark.django_db
def test_digital_ids_are_unique(api_client, librarian, plan):
    first = _create(api_client, librarian, email="a@example.org", phone="+251911000001").data[
        "digital_id"
    ]
    second = _create(api_client, librarian, email="b@example.org", phone="+251911000002").data[
        "digital_id"
    ]
    assert first != second
    assert Member.objects.values_list("digital_id", flat=True).distinct().count() == 2


@pytest.mark.django_db
def test_client_cannot_set_the_identifiers(api_client, librarian, plan):
    response = _create(api_client, librarian, member_number="HACK-1", digital_id="HACK-2")
    assert response.status_code == 201
    assert response.data["member_number"] != "HACK-1"
    assert response.data["digital_id"] != "HACK-2"


@pytest.mark.django_db
def test_member_number_collision_is_retried(api_client, librarian, plan, monkeypatch):
    existing = services.create_member(
        {
            "first_name": "Abebe",
            "last_name": "Kebede",
            "email": "abebe@example.org",
            "category": plan,
        },
        actor=librarian,
    )
    real_candidate = services._member_number_candidate
    calls = {"count": 0}

    def candidate():
        calls["count"] += 1
        if calls["count"] == 1:
            return existing.member_number
        return real_candidate()

    monkeypatch.setattr(services, "_member_number_candidate", candidate)
    response = _create(api_client, librarian, email="other@example.org")
    assert response.status_code == 201
    assert response.data["member_number"] != existing.member_number
    assert calls["count"] == 2


# ---- Validation and persistence ----


@pytest.mark.django_db
@pytest.mark.parametrize(
    "overrides",
    [
        {"first_name": ""},
        {"last_name": ""},
        {"category": "missing"},
        {"status": "bogus"},
        {"email": "not-an-email"},
    ],
)
def test_required_and_invalid_fields_are_rejected(api_client, librarian, plan, overrides):
    response = _create(api_client, librarian, **overrides)
    assert response.status_code == 400
    assert Member.objects.count() == 0


@pytest.mark.django_db
def test_member_is_persisted(api_client, librarian, plan):
    member_id = _create(api_client, librarian).data["id"]
    stored = Member.objects.get(pk=member_id)
    assert stored.first_name == "Chaltu"
    assert stored.email == "chaltu@example.org"


# ---- Updates and identifier stability ----


@pytest.mark.django_db
def test_update_changes_the_profile_but_not_the_identifiers(api_client, librarian, plan):
    created = _create(api_client, librarian).data
    api_client.force_authenticate(librarian)
    response = api_client.patch(
        f"{MEMBERS_URL}{created['id']}/",
        {"first_name": "Chaltu B.", "status": "suspended"},
        format="json",
    )
    assert response.status_code == 200
    assert response.data["first_name"] == "Chaltu B."
    assert response.data["status"] == "suspended"
    assert response.data["member_number"] == created["member_number"]
    assert response.data["digital_id"] == created["digital_id"]

    stored = Member.objects.get(pk=created["id"])
    assert stored.member_number == created["member_number"]
    assert stored.digital_id == created["digital_id"]
    assert _actions() == ["member.registered", "member.updated"]


@pytest.mark.django_db
def test_update_ignores_attempts_to_change_identifiers(api_client, librarian, plan):
    created = _create(api_client, librarian).data
    api_client.force_authenticate(librarian)
    response = api_client.patch(
        f"{MEMBERS_URL}{created['id']}/",
        {"member_number": "HACK", "digital_id": "HACK"},
        format="json",
    )
    assert response.status_code == 200
    assert response.data["member_number"] == created["member_number"]
    assert response.data["digital_id"] == created["digital_id"]


@pytest.mark.django_db
def test_model_refuses_to_change_identifiers(librarian, plan):
    member = services.create_member(
        {
            "first_name": "A",
            "last_name": "B",
            "email": "a@example.org",
            "category": plan,
        },
        actor=librarian,
    )
    member.member_number = "MBR-OTHER"
    with pytest.raises(ValidationError):
        member.save()


# ---- Duplicate detection ----


@pytest.mark.django_db
def test_potential_duplicate_blocks_registration_until_confirmed(api_client, librarian, plan):
    _create(api_client, librarian)
    duplicate = _create(api_client, librarian)
    assert duplicate.status_code == 409
    assert duplicate.data["errors"] == [services.DUPLICATE_MEMBER_MESSAGE]
    assert Member.objects.count() == 1

    confirmed = _create(api_client, librarian, confirm_duplicate=True)
    assert confirmed.status_code == 201
    assert Member.objects.count() == 2


@pytest.mark.django_db
def test_duplicate_detection_uses_name_and_contact(api_client, librarian, plan):
    _create(api_client, librarian)
    # Same name, different contact details: not a duplicate.
    different = _create(api_client, librarian, email="other@example.org", phone="+251900000000")
    assert different.status_code == 201


@pytest.mark.django_db
def test_duplicate_check_endpoint_does_not_reveal_details(api_client, librarian, plan):
    _create(api_client, librarian)
    api_client.force_authenticate(librarian)
    response = api_client.get(
        "/api/v1/membership/manage/members/duplicate/",
        {"first_name": "Chaltu", "last_name": "Bekele", "email": "chaltu@example.org"},
    )
    assert response.status_code == 200
    assert response.data == {"duplicate": True}
    assert "chaltu" not in str(response.data).lower()

    missing = api_client.get(
        "/api/v1/membership/manage/members/duplicate/", {"first_name": "", "last_name": ""}
    )
    assert missing.status_code == 400


@pytest.mark.django_db
def test_update_does_not_flag_the_current_member(api_client, librarian, plan):
    created = _create(api_client, librarian).data
    api_client.force_authenticate(librarian)
    response = api_client.patch(
        f"{MEMBERS_URL}{created['id']}/", {"first_name": "Chaltu"}, format="json"
    )
    assert response.status_code == 200


@pytest.mark.django_db
def test_update_to_match_another_member_is_flagged(api_client, librarian, plan):
    _create(api_client, librarian)
    other = _create(api_client, librarian, email="other@example.org", phone="+251900000000").data
    api_client.force_authenticate(librarian)
    response = api_client.patch(
        f"{MEMBERS_URL}{other['id']}/", {"email": "chaltu@example.org"}, format="json"
    )
    assert response.status_code == 409
    assert response.data["errors"] == [services.DUPLICATE_MEMBER_MESSAGE]


# ---- List masking and user link ----


@pytest.mark.django_db
def test_member_list_masks_contact_details(api_client, librarian, plan):
    _create(api_client, librarian)
    api_client.force_authenticate(librarian)
    response = api_client.get(MEMBERS_URL)
    assert response.status_code == 200
    item = response.data[0]
    assert item["category"] == "standard"
    assert item["category_name"] == "Standard"
    assert item["email"] != "chaltu@example.org"
    assert item["email"].endswith("@example.org")
    assert item["phone"].endswith("3344")
    assert item["phone"].startswith("*")


@pytest.mark.django_db
def test_member_can_be_linked_to_a_user_account(api_client, librarian, plan):
    account = make_user("member-account")
    created = _create(api_client, librarian, user=account.id)
    assert created.status_code == 201
    assert created.data["user"] == account.id

    api_client.force_authenticate(librarian)
    again = api_client.post(
        MEMBERS_URL, _payload(user=account.id, email="x@example.org"), format="json"
    )
    assert again.status_code == 400


# ---- Permissions ----


@pytest.mark.django_db
@pytest.mark.parametrize(
    "roles",
    [
        (ROLE_GUEST,),
        (ROLE_JOURNAL_EDITOR,),
        (),
    ],
)
def test_unauthorized_roles_cannot_register_members(api_client, plan, roles):
    api_client.force_authenticate(make_user("someone", *roles))
    response = api_client.post(MEMBERS_URL, _payload(), format="json")
    assert response.status_code == 403
    assert Member.objects.count() == 0


@pytest.mark.django_db
def test_anonymous_cannot_register_members(api_client, plan):
    response = api_client.post(MEMBERS_URL, _payload(), format="json")
    assert response.status_code in (401, 403)


@pytest.mark.django_db
@pytest.mark.parametrize(
    "roles", [(ROLE_LIBRARIAN,), (ROLE_MANAGER,), (ROLE_SYSTEM_ADMINISTRATOR,)]
)
def test_member_manager_roles_can_register(api_client, plan, roles):
    response = _create(api_client, make_user("staff", *roles))
    assert response.status_code == 201


@pytest.mark.django_db
def test_unauthorized_member_update_is_denied(api_client, librarian, plan):
    created = _create(api_client, librarian).data
    api_client.force_authenticate(make_user("nosy", ROLE_JOURNAL_EDITOR))
    response = api_client.patch(
        f"{MEMBERS_URL}{created['id']}/", {"first_name": "Changed"}, format="json"
    )
    assert response.status_code == 403
    assert Member.objects.get(pk=created["id"]).first_name == "Chaltu"


# ---- Audit ----


@pytest.mark.django_db
def test_registration_and_update_are_audited(api_client, librarian, plan):
    created = _create(api_client, librarian).data
    api_client.force_authenticate(librarian)
    api_client.patch(f"{MEMBERS_URL}{created['id']}/", {"status": "inactive"}, format="json")

    registered = AuditRecord.objects.get(action="member.registered")
    assert registered.actor == librarian
    assert registered.object_type == "Member"
    assert registered.object_id == str(created["id"])
    assert registered.details["member_number"] == created["member_number"]
    # Contact details are not written to the audit trail.
    assert "chaltu@example.org" not in str(registered.details)

    updated = AuditRecord.objects.get(action="member.updated")
    assert updated.actor == librarian
    assert updated.details["fields"] == ["status"]
