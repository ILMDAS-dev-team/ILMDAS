"""Staff account management tests: profile editing and safe self-removal."""

from __future__ import annotations

import pytest

from apps.accounts.constants import ROLE_LIBRARIAN, ROLE_SYSTEM_ADMINISTRATOR
from apps.accounts.models import UserAccountStatus
from apps.accounts.testing import make_user
from apps.audit.models import AuditRecord


def _detail_url(user_id: int) -> str:
    return f"/api/v1/users/{user_id}/"


def _status_url(user_id: int) -> str:
    return f"/api/v1/auth/status/{user_id}/"


@pytest.mark.django_db
def test_admin_can_edit_a_staff_profile(api_client):
    admin = make_user("profile_admin", ROLE_SYSTEM_ADMINISTRATOR)
    staff = make_user(
        "profile_staff",
        ROLE_LIBRARIAN,
        email="old@example.org",
        first_name="Old",
        last_name="Name",
    )
    api_client.force_authenticate(admin)

    response = api_client.patch(
        _detail_url(staff.id),
        {"first_name": "Lensa", "last_name": "Bekele", "email": "lensa@example.org"},
        format="json",
    )

    assert response.status_code == 200
    assert response.data["first_name"] == "Lensa"
    assert response.data["last_name"] == "Bekele"
    assert response.data["email"] == "lensa@example.org"
    assert response.data["status"] == UserAccountStatus.ACTIVE

    staff.refresh_from_db()
    assert staff.first_name == "Lensa"
    assert staff.last_name == "Bekele"
    assert staff.email == "lensa@example.org"
    assert AuditRecord.objects.filter(action="account.staff.updated").exists()


@pytest.mark.django_db
def test_username_is_not_changed_by_the_profile_editor(api_client):
    admin = make_user("username_admin", ROLE_SYSTEM_ADMINISTRATOR)
    staff = make_user("stable_username", ROLE_LIBRARIAN, email="stable@example.org")
    api_client.force_authenticate(admin)

    response = api_client.patch(
        _detail_url(staff.id),
        {"username": "renamed", "first_name": "Stable"},
        format="json",
    )

    assert response.status_code == 200
    staff.refresh_from_db()
    assert staff.username == "stable_username"


@pytest.mark.django_db
def test_duplicate_email_is_rejected_case_insensitively(api_client):
    admin = make_user("dup_admin", ROLE_SYSTEM_ADMINISTRATOR)
    staff = make_user("dup_staff", ROLE_LIBRARIAN, email="first@example.org")
    make_user("other_staff", ROLE_LIBRARIAN, email="taken@example.org")
    api_client.force_authenticate(admin)

    response = api_client.patch(
        _detail_url(staff.id),
        {"email": "TAKEN@example.org"},
        format="json",
    )

    assert response.status_code == 400
    assert "email" in response.data["errors"]
    staff.refresh_from_db()
    assert staff.email == "first@example.org"


@pytest.mark.django_db
def test_invalid_email_is_rejected(api_client):
    admin = make_user("email_admin", ROLE_SYSTEM_ADMINISTRATOR)
    staff = make_user("email_staff", ROLE_LIBRARIAN, email="valid@example.org")
    api_client.force_authenticate(admin)

    response = api_client.patch(_detail_url(staff.id), {"email": "not-an-email"}, format="json")

    assert response.status_code == 400
    assert "email" in response.data["errors"]


@pytest.mark.django_db
def test_only_a_system_administrator_can_edit_profiles(api_client):
    librarian = make_user("editor_librarian", ROLE_LIBRARIAN)
    staff = make_user("edit_target", ROLE_LIBRARIAN)
    api_client.force_authenticate(librarian)

    response = api_client.patch(_detail_url(staff.id), {"first_name": "Nope"}, format="json")

    assert response.status_code == 403


@pytest.mark.django_db
def test_unauthenticated_profile_edit_is_refused(api_client):
    staff = make_user("anon_target", ROLE_LIBRARIAN)

    response = api_client.patch(_detail_url(staff.id), {"first_name": "Nope"}, format="json")

    assert response.status_code == 401


@pytest.mark.django_db
def test_unknown_staff_profile_returns_404(api_client):
    admin = make_user("missing_admin", ROLE_SYSTEM_ADMINISTRATOR)
    api_client.force_authenticate(admin)

    response = api_client.get(_detail_url(999999))

    assert response.status_code == 404


@pytest.mark.django_db
def test_administrator_cannot_remove_their_own_account(api_client):
    admin = make_user("self_admin", ROLE_SYSTEM_ADMINISTRATOR)
    # A second administrator exists, so only the explicit self-removal guard applies.
    make_user("other_admin", ROLE_SYSTEM_ADMINISTRATOR)
    api_client.force_authenticate(admin)

    response = api_client.post(_status_url(admin.id), {"action": "deactivate"}, format="json")

    assert response.status_code == 409
    admin.refresh_from_db()
    assert admin.status == UserAccountStatus.ACTIVE
    assert admin.is_active is True


@pytest.mark.django_db
def test_administrator_can_remove_another_staff_account(api_client):
    admin = make_user("remover_admin", ROLE_SYSTEM_ADMINISTRATOR)
    staff = make_user("removable_staff", ROLE_LIBRARIAN)
    api_client.force_authenticate(admin)

    response = api_client.post(_status_url(staff.id), {"action": "deactivate"}, format="json")

    assert response.status_code == 200
    staff.refresh_from_db()
    assert staff.status == UserAccountStatus.DEACTIVATED
    assert staff.is_active is False
