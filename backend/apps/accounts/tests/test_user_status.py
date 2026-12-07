"""API tests for account activation, suspension, and deactivation (ILMDAS-29 / ILMDAS-236)."""

from __future__ import annotations

import pytest
from django.contrib.sessions.models import Session
from rest_framework.test import APIClient

from apps.accounts.constants import ROLE_LIBRARIAN, ROLE_SYSTEM_ADMINISTRATOR
from apps.accounts.models import Role, User, UserAccountStatus, UserRole
from apps.accounts.testing import DEFAULT_TEST_PASSWORD, make_user
from apps.audit.models import AuditRecord


def _status_url(user_id: int) -> str:
    return f"/api/v1/auth/status/{user_id}/"


@pytest.mark.django_db
def test_admin_can_suspend_activate_and_deactivate_user(api_client):
    admin = make_user("status_admin", ROLE_SYSTEM_ADMINISTRATOR)
    target = make_user("status_target")
    api_client.force_authenticate(admin)

    suspend_res = api_client.post(_status_url(target.id), {"action": "suspend"}, format="json")
    assert suspend_res.status_code == 200
    assert suspend_res.data["status"] == UserAccountStatus.SUSPENDED
    assert suspend_res.data["detail"] == "User suspended successfully."
    target.refresh_from_db()
    assert target.status == UserAccountStatus.SUSPENDED
    assert target.is_active is False

    activate_res = api_client.post(_status_url(target.id), {"action": "activate"}, format="json")
    assert activate_res.status_code == 200
    assert activate_res.data["status"] == UserAccountStatus.ACTIVE
    assert activate_res.data["detail"] == "User activated successfully."
    target.refresh_from_db()
    assert target.status == UserAccountStatus.ACTIVE
    assert target.is_active is True

    deactivate_res = api_client.post(
        _status_url(target.id), {"action": "deactivate"}, format="json"
    )
    assert deactivate_res.status_code == 200
    assert deactivate_res.data["status"] == UserAccountStatus.DEACTIVATED
    assert deactivate_res.data["detail"] == "User deactivated successfully."
    target.refresh_from_db()
    assert target.status == UserAccountStatus.DEACTIVATED
    assert target.is_active is False


@pytest.mark.django_db
def test_status_change_records_audit_events(api_client):
    admin = make_user("audit_admin", ROLE_SYSTEM_ADMINISTRATOR)
    target = make_user("audit_target")
    api_client.force_authenticate(admin)

    for action, previous_status, expected_status in (
        ("suspend", UserAccountStatus.ACTIVE, UserAccountStatus.SUSPENDED),
        ("activate", UserAccountStatus.SUSPENDED, UserAccountStatus.ACTIVE),
        ("deactivate", UserAccountStatus.ACTIVE, UserAccountStatus.DEACTIVATED),
    ):
        response = api_client.post(_status_url(target.id), {"action": action}, format="json")
        assert response.status_code == 200
        event = AuditRecord.objects.filter(
            action=f"account.{action}", object_id=str(target.id)
        ).first()
        assert event is not None
        assert event.actor == admin
        assert event.object_type == "user"
        assert event.details["status"] == expected_status
        assert event.details["previous_status"] == previous_status
        assert event.details["target_user"] == target.username


@pytest.mark.django_db
def test_unauthenticated_and_non_admin_cannot_change_status(api_client):
    target = make_user("protected_user")
    librarian = make_user("librarian_actor", ROLE_LIBRARIAN)

    anon_res = api_client.post(_status_url(target.id), {"action": "suspend"}, format="json")
    assert anon_res.status_code == 401

    api_client.force_authenticate(librarian)
    forbidden_res = api_client.post(_status_url(target.id), {"action": "suspend"}, format="json")
    assert forbidden_res.status_code == 403

    target.refresh_from_db()
    assert target.status == UserAccountStatus.ACTIVE
    assert target.is_active is True


@pytest.mark.django_db
@pytest.mark.parametrize("payload", [{}, {"action": "delete"}, {"action": ["activate"]}])
def test_invalid_action_returns_400(api_client, payload):
    admin = make_user("bad_action_admin", ROLE_SYSTEM_ADMINISTRATOR)
    target = make_user("bad_action_target")
    api_client.force_authenticate(admin)

    response = api_client.post(_status_url(target.id), payload, format="json")
    assert response.status_code == 400


@pytest.mark.django_db
@pytest.mark.parametrize("action", ["deactivate", "suspend"])
def test_last_admin_cannot_disable_themselves(api_client, action):
    only_admin = make_user("only_admin", ROLE_SYSTEM_ADMINISTRATOR)
    make_user("regular_user")
    api_client.force_authenticate(only_admin)

    response = api_client.post(_status_url(only_admin.id), {"action": action}, format="json")
    assert response.status_code == 409
    only_admin.refresh_from_db()
    assert only_admin.status == UserAccountStatus.ACTIVE
    assert only_admin.is_active is True


@pytest.mark.django_db
def test_last_admin_guard_does_not_count_roleless_users_when_admin_role_missing(api_client):
    # Without a system_administrator Role row, roleless active users must not be
    # treated as administrators when guarding a superuser from disabling themselves.
    Role.objects.filter(code=ROLE_SYSTEM_ADMINISTRATOR).delete()
    superuser = User.objects.create_superuser(
        username="solo_superuser",
        password=DEFAULT_TEST_PASSWORD,
        email="root@example.org",
    )
    roleless_user = User.objects.create_user(
        username="roleless_user", password=DEFAULT_TEST_PASSWORD
    )
    UserRole.objects.filter(user=roleless_user).delete()
    assert not Role.objects.filter(code=ROLE_SYSTEM_ADMINISTRATOR).exists()
    assert not roleless_user.user_roles.exists()

    api_client.force_authenticate(superuser)
    for action in ("deactivate", "suspend"):
        response = api_client.post(_status_url(superuser.id), {"action": action}, format="json")
        assert response.status_code == 409
        superuser.refresh_from_db()
        assert superuser.is_active is True


@pytest.mark.django_db
def test_admin_can_disable_other_admin_when_another_active_admin_remains(api_client):
    admin_one = make_user("admin_one", ROLE_SYSTEM_ADMINISTRATOR)
    admin_two = make_user("admin_two", ROLE_SYSTEM_ADMINISTRATOR)
    api_client.force_authenticate(admin_one)

    first = api_client.post(_status_url(admin_two.id), {"action": "suspend"}, format="json")
    assert first.status_code == 200
    admin_two.refresh_from_db()
    assert admin_two.status == UserAccountStatus.SUSPENDED

    # Now admin_one is the last active administrator and cannot disable themselves.
    second = api_client.post(_status_url(admin_one.id), {"action": "deactivate"}, format="json")
    assert second.status_code == 409


@pytest.mark.django_db
def test_activating_a_pending_account_is_refused(api_client):
    admin = make_user("pending_admin", ROLE_SYSTEM_ADMINISTRATOR)
    pending = make_user("pending_target", status=UserAccountStatus.PENDING)
    api_client.force_authenticate(admin)

    response = api_client.post(_status_url(pending.id), {"action": "activate"}, format="json")

    assert response.status_code == 409
    pending.refresh_from_db()
    assert pending.status == UserAccountStatus.PENDING
    assert pending.is_active is False


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("start_status", "action"),
    [
        (UserAccountStatus.ACTIVE, "activate"),
        (UserAccountStatus.SUSPENDED, "suspend"),
        (UserAccountStatus.DEACTIVATED, "deactivate"),
    ],
)
def test_status_change_that_changes_nothing_is_refused(api_client, start_status, action):
    admin = make_user("noop_admin", ROLE_SYSTEM_ADMINISTRATOR)
    target = make_user("noop_target", status=start_status)
    api_client.force_authenticate(admin)

    response = api_client.post(_status_url(target.id), {"action": action}, format="json")

    assert response.status_code == 409
    target.refresh_from_db()
    assert target.status == start_status
    assert not AuditRecord.objects.filter(
        action=f"account.{action}", object_id=str(target.id)
    ).exists()


@pytest.mark.django_db
def test_admin_can_activate_a_legacy_inactive_account(api_client):
    admin = make_user("legacy_admin", ROLE_SYSTEM_ADMINISTRATOR)
    target = make_user("legacy_target", status=UserAccountStatus.INACTIVE)
    api_client.force_authenticate(admin)

    response = api_client.post(_status_url(target.id), {"action": "activate"}, format="json")

    assert response.status_code == 200
    target.refresh_from_db()
    assert target.status == UserAccountStatus.ACTIVE
    assert target.is_active is True


@pytest.mark.django_db
def test_unknown_user_returns_404(api_client):
    admin = make_user("missing_admin", ROLE_SYSTEM_ADMINISTRATOR)
    api_client.force_authenticate(admin)

    response = api_client.post(_status_url(999999), {"action": "suspend"}, format="json")

    assert response.status_code == 404


@pytest.mark.django_db
@pytest.mark.parametrize("action", ["suspend", "deactivate"])
def test_disabling_user_ends_existing_sessions_and_blocks_login(
    action, django_capture_on_commit_callbacks
):
    admin = make_user("session_admin", ROLE_SYSTEM_ADMINISTRATOR)
    target = make_user("session_target")

    user_client = APIClient()
    login_res = user_client.post(
        "/api/v1/auth/login/",
        {"username": target.username, "password": DEFAULT_TEST_PASSWORD},
        format="json",
    )
    assert login_res.status_code == 200
    assert user_client.get("/api/v1/auth/me/").status_code == 200
    assert Session.objects.count() == 1

    admin_client = APIClient()
    admin_client.force_authenticate(admin)
    with django_capture_on_commit_callbacks(execute=True):
        change_res = admin_client.post(_status_url(target.id), {"action": action}, format="json")
    assert change_res.status_code == 200

    # Existing session is removed and next protected API request returns 401.
    assert Session.objects.count() == 0
    assert user_client.get("/api/v1/auth/me/").status_code == 401

    # Disabled user cannot log back in.
    relogin = user_client.post(
        "/api/v1/auth/login/",
        {"username": target.username, "password": DEFAULT_TEST_PASSWORD},
        format="json",
    )
    assert relogin.status_code == 401

    # Even after reactivation, the old pre-suspension session cannot be reused.
    reactivate = admin_client.post(_status_url(target.id), {"action": "activate"}, format="json")
    assert reactivate.status_code == 200
    assert user_client.get("/api/v1/auth/me/").status_code == 401
