"""Password reset and authenticated password change (SEC-01 / FR-SEC-002, FR-SEC-004)."""

from __future__ import annotations

import hashlib
import re
import time
from datetime import timedelta
from urllib.parse import parse_qs, urlparse

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from rest_framework.test import APIClient

from apps.accounts.models import PasswordResetToken, UserAccountStatus
from apps.accounts.password_reset import issue_password_reset_token
from apps.audit.models import AuditRecord
from apps.notifications.models import NotificationMessage, NotificationStatus
from apps.notifications.testing import RecordingProvider

User = get_user_model()

OLD_PASSWORD = "Irreecha-Lib-2026!"  # pragma: allowlist secret
NEW_PASSWORD = "Gadaa-Archive-2026!"  # pragma: allowlist secret

GENERIC_RESET_RESPONSE = "If an account exists for that address, a reset link has been sent."


@pytest.fixture(autouse=True)
def clear_recorded_messages():
    RecordingProvider.messages.clear()
    yield
    RecordingProvider.messages.clear()


@pytest.fixture
def user(db):
    return User.objects.create_user(
        username="chaltu",
        email="chaltu@example.org",
        password=OLD_PASSWORD,
    )


def _uid(user) -> str:
    return urlsafe_base64_encode(force_bytes(user.pk))


def _link_params(body: str) -> tuple[str, str]:
    match = re.search(r"http://localhost:3010/reset-password\?\S+", body)
    assert match is not None
    params = parse_qs(urlparse(match.group(0)).query)
    return params["uid"][0], params["token"][0]


def _request_reset(api_client, email: str = "chaltu@example.org"):
    return api_client.post(
        "/api/v1/auth/password-reset/",
        {"email": email},
        format="json",
    )


# ---- Requesting a reset ----


@pytest.mark.django_db
def test_known_and_unknown_addresses_return_the_same_response(api_client, user, settings):
    settings.NOTIFICATION_EMAIL_PROVIDER = "apps.notifications.testing.RecordingProvider"

    known = _request_reset(api_client)
    unknown = _request_reset(api_client, "nobody@example.org")

    assert known.status_code == unknown.status_code == 200
    assert known.data == unknown.data == {"detail": GENERIC_RESET_RESPONSE}
    assert "chaltu" not in str(known.data)
    assert NotificationMessage.objects.count() == 1


@pytest.mark.django_db
def test_development_can_reveal_whether_an_active_account_exists(api_client, user, settings):
    settings.NOTIFICATION_EMAIL_PROVIDER = "apps.notifications.testing.RecordingProvider"
    settings.PASSWORD_RESET_REVEAL_ACCOUNT_EXISTS = True

    known = _request_reset(api_client)
    unknown = _request_reset(api_client, "nobody@example.org")

    assert known.data["account_exists"] is True
    assert known.data["delivery"] == NotificationStatus.SENT.value
    assert unknown.data["account_exists"] is False
    assert "delivery" not in unknown.data
    assert known.data["detail"] == unknown.data["detail"] == GENERIC_RESET_RESPONSE


@pytest.mark.django_db
def test_production_never_reveals_whether_an_account_exists(monkeypatch):
    from importlib import reload

    from config.settings import production

    monkeypatch.setenv("PASSWORD_RESET_REVEAL_ACCOUNT_EXISTS", "true")
    reload(production)

    assert production.PASSWORD_RESET_REVEAL_ACCOUNT_EXISTS is False


def test_development_reads_the_disclosure_opt_in(monkeypatch):
    from importlib import reload

    from config.settings import development

    monkeypatch.setenv("PASSWORD_RESET_REVEAL_ACCOUNT_EXISTS", "true")
    reload(development)

    assert development.PASSWORD_RESET_REVEAL_ACCOUNT_EXISTS is True


def test_blank_email_settings_fall_back_to_defaults(monkeypatch):
    from importlib import reload

    from config.settings import base

    with monkeypatch.context() as patched:
        for name in (
            "EMAIL_BACKEND",
            "EMAIL_PORT",
            "EMAIL_TIMEOUT",
            "PASSWORD_RESET_TOKEN_TTL_SECONDS",
            "FRONTEND_BASE_URL",
        ):
            patched.setenv(name, "")
        reload(base)

        assert base.EMAIL_BACKEND == "django.core.mail.backends.console.EmailBackend"
        assert base.EMAIL_PORT == 25
        assert base.EMAIL_TIMEOUT == 10
        assert base.PASSWORD_RESET_TOKEN_TTL_SECONDS == 1800
        assert base.FRONTEND_BASE_URL == "http://localhost:3010"

    # Leave the module as the environment expects it for the other tests.
    reload(base)


def test_frontend_base_url_drops_a_trailing_slash(monkeypatch):
    from importlib import reload

    from config.settings import base

    with monkeypatch.context() as patched:
        patched.setenv("FRONTEND_BASE_URL", "https://library.example/")
        reload(base)
        assert base.FRONTEND_BASE_URL == "https://library.example"

    reload(base)


def test_production_defaults_to_smtp_submission(monkeypatch):
    from importlib import reload

    from config.settings import base, production

    with monkeypatch.context() as patched:
        for name in ("EMAIL_BACKEND", "EMAIL_PORT", "EMAIL_USE_TLS"):
            patched.delenv(name, raising=False)
        reload(base)
        reload(production)

        assert production.EMAIL_BACKEND == "django.core.mail.backends.smtp.EmailBackend"
        assert production.EMAIL_PORT == 587
        assert production.EMAIL_USE_TLS is True

    reload(base)


@pytest.mark.django_db
def test_known_and_unknown_addresses_take_similar_time(api_client, user, settings, monkeypatch):
    settings.NOTIFICATION_EMAIL_BACKGROUND = True
    settings.PASSWORD_RESET_REVEAL_ACCOUNT_EXISTS = False
    settings.NOTIFICATION_EMAIL_PROVIDER = "apps.notifications.testing.RecordingProvider"

    submitted = []

    def capture(func, *args, **kwargs):
        submitted.append((func, args, kwargs))

    monkeypatch.setattr("apps.accounts.password_reset.run_in_background", capture)

    start = time.monotonic()
    known = _request_reset(api_client)
    known_elapsed = time.monotonic() - start

    start = time.monotonic()
    unknown = _request_reset(api_client, "nobody@example.org")
    unknown_elapsed = time.monotonic() - start

    assert known.data == unknown.data == {"detail": GENERIC_RESET_RESPONSE}
    # The known path hands token issuance and delivery to the worker.
    assert abs(known_elapsed - unknown_elapsed) < 0.4
    assert len(submitted) == 1

    # Run the captured worker synchronously: it must still issue and send the link.
    func, args, kwargs = submitted[0]
    func(*args, **kwargs)
    assert PasswordResetToken.objects.filter(user=user, used_at__isnull=True).exists()
    assert NotificationMessage.objects.get().status == NotificationStatus.SENT


@pytest.mark.django_db
def test_reset_request_stores_only_a_hash_and_sends_the_link(api_client, user, settings):
    settings.NOTIFICATION_EMAIL_PROVIDER = "apps.notifications.testing.RecordingProvider"

    response = _request_reset(api_client)

    assert response.status_code == 200
    assert NotificationMessage.objects.get().status == NotificationStatus.SENT
    uid, raw_token = _link_params(RecordingProvider.messages[0]["body"])
    assert uid == _uid(user)

    token = PasswordResetToken.objects.get(user=user)
    assert token.token_hash == hashlib.sha256(raw_token.encode()).hexdigest()
    assert token.token_hash != raw_token
    assert token.used_at is None
    assert token.expires_at > timezone.now()


@pytest.mark.django_db
def test_no_approved_provider_records_failure_and_invalidates_the_link(api_client, user, settings):
    settings.NOTIFICATION_EMAIL_PROVIDER = ""

    response = _request_reset(api_client)

    assert response.status_code == 200
    assert response.data == {"detail": GENERIC_RESET_RESPONSE}
    message = NotificationMessage.objects.get()
    assert message.status == NotificationStatus.FAILED
    assert "No approved notification provider" in message.error
    assert PasswordResetToken.objects.get(user=user).used_at is not None


@pytest.mark.django_db
def test_deactivated_account_gets_the_same_response_without_a_token(api_client, settings):
    settings.NOTIFICATION_EMAIL_PROVIDER = "apps.notifications.testing.RecordingProvider"
    User.objects.create_user(
        username="deactivated",
        email="deactivated@example.org",
        password=OLD_PASSWORD,
        status=UserAccountStatus.DEACTIVATED,
    )

    response = _request_reset(api_client, "deactivated@example.org")

    assert response.status_code == 200
    assert response.data == {"detail": GENERIC_RESET_RESPONSE}
    assert PasswordResetToken.objects.count() == 0
    assert NotificationMessage.objects.count() == 0


@pytest.mark.django_db
def test_invalid_email_is_a_validation_error(api_client):
    response = _request_reset(api_client, "not-an-email")

    assert response.status_code == 400
    assert response.data["code"] == "validation_error"
    assert "email" in response.data["errors"]


@pytest.mark.django_db
def test_reset_request_requires_csrf(user):
    client = APIClient(enforce_csrf_checks=True)

    response = client.post(
        "/api/v1/auth/password-reset/",
        {"email": user.email},
        format="json",
    )

    assert response.status_code == 403
    assert response.data["code"] == "authorization_error"


# ---- Redeeming a token ----


@pytest.mark.django_db
def test_reset_confirm_changes_the_password_and_cannot_be_reused(api_client, user):
    token, raw_token = issue_password_reset_token(user)
    payload = {"uid": _uid(user), "token": raw_token, "new_password": NEW_PASSWORD}

    response = api_client.post(
        "/api/v1/auth/password-reset/confirm/",
        payload,
        format="json",
    )

    assert response.status_code == 200
    user.refresh_from_db()
    assert user.check_password(NEW_PASSWORD)
    assert not user.check_password(OLD_PASSWORD)
    assert user.password != NEW_PASSWORD
    assert user.password.startswith("argon2")
    token.refresh_from_db()
    assert token.used_at is not None

    reused = api_client.post(
        "/api/v1/auth/password-reset/confirm/",
        payload,
        format="json",
    )
    assert reused.status_code == 400
    assert reused.data["code"] == "validation_error"
    assert "token" in reused.data["errors"]
    assert AuditRecord.objects.filter(action="auth.password_reset.completed").exists()


@pytest.mark.django_db
def test_expired_token_cannot_set_a_password(api_client, user):
    token, raw_token = issue_password_reset_token(user)
    token.expires_at = timezone.now() - timedelta(seconds=1)
    token.save(update_fields=["expires_at"])

    response = api_client.post(
        "/api/v1/auth/password-reset/confirm/",
        {"uid": _uid(user), "token": raw_token, "new_password": NEW_PASSWORD},
        format="json",
    )

    assert response.status_code == 400
    assert "token" in response.data["errors"]
    user.refresh_from_db()
    assert user.check_password(OLD_PASSWORD)


@pytest.mark.django_db
def test_invalid_uid_or_token_cannot_set_a_password(api_client, user):
    token, raw_token = issue_password_reset_token(user)

    response = api_client.post(
        "/api/v1/auth/password-reset/confirm/",
        {"uid": "not-a-uid", "token": raw_token, "new_password": NEW_PASSWORD},
        format="json",
    )
    assert response.status_code == 400

    response = api_client.post(
        "/api/v1/auth/password-reset/confirm/",
        {"uid": _uid(user), "token": "wrong-token", "new_password": NEW_PASSWORD},
        format="json",
    )
    assert response.status_code == 400
    assert "token" in response.data["errors"]
    user.refresh_from_db()
    assert user.check_password(OLD_PASSWORD)
    token.refresh_from_db()
    assert token.used_at is None


@pytest.mark.django_db
def test_a_weak_password_does_not_consume_the_token(api_client, user):
    token, raw_token = issue_password_reset_token(user)

    rejected = api_client.post(
        "/api/v1/auth/password-reset/confirm/",
        {"uid": _uid(user), "token": raw_token, "new_password": "short"},
        format="json",
    )
    assert rejected.status_code == 400
    assert "new_password" in rejected.data["errors"]
    token.refresh_from_db()
    assert token.used_at is None

    accepted = api_client.post(
        "/api/v1/auth/password-reset/confirm/",
        {"uid": _uid(user), "token": raw_token, "new_password": NEW_PASSWORD},
        format="json",
    )
    assert accepted.status_code == 200


@pytest.mark.django_db
def test_new_token_invalidates_the_previous_one(api_client, user):
    first, first_raw = issue_password_reset_token(user)
    second, second_raw = issue_password_reset_token(user)

    first.refresh_from_db()
    assert first.used_at is not None

    stale = api_client.post(
        "/api/v1/auth/password-reset/confirm/",
        {"uid": _uid(user), "token": first_raw, "new_password": NEW_PASSWORD},
        format="json",
    )
    assert stale.status_code == 400

    current = api_client.post(
        "/api/v1/auth/password-reset/confirm/",
        {"uid": _uid(user), "token": second_raw, "new_password": NEW_PASSWORD},
        format="json",
    )
    assert current.status_code == 200
    second.refresh_from_db()
    assert second.used_at is not None


@pytest.mark.django_db
def test_reset_confirm_requires_csrf(user):
    client = APIClient(enforce_csrf_checks=True)
    _token, raw_token = issue_password_reset_token(user)

    response = client.post(
        "/api/v1/auth/password-reset/confirm/",
        {"uid": _uid(user), "token": raw_token, "new_password": NEW_PASSWORD},
        format="json",
    )

    assert response.status_code == 403


@pytest.mark.django_db
def test_audit_records_do_not_contain_the_token_or_password(api_client, user):
    _token, raw_token = issue_password_reset_token(user)

    response = api_client.post(
        "/api/v1/auth/password-reset/confirm/",
        {"uid": _uid(user), "token": raw_token, "new_password": NEW_PASSWORD},
        format="json",
    )

    assert response.status_code == 200
    record = AuditRecord.objects.get(action="auth.password_reset.completed")
    stored = f"{record.details} {record.object_id} {record.actor_username}"
    assert raw_token not in stored
    assert NEW_PASSWORD not in stored


# ---- Authenticated password change ----


@pytest.mark.django_db
def test_change_password_requires_authentication(api_client, user):
    response = api_client.post(
        "/api/v1/auth/password/change/",
        {"current_password": OLD_PASSWORD, "new_password": NEW_PASSWORD},
        format="json",
    )
    assert response.status_code == 401


@pytest.mark.django_db
def test_change_password_rejects_a_wrong_current_password(api_client, user):
    api_client.force_login(user)

    response = api_client.post(
        "/api/v1/auth/password/change/",
        {
            "current_password": "wrong-secret",  # pragma: allowlist secret
            "new_password": NEW_PASSWORD,
        },
        format="json",
    )

    assert response.status_code == 400
    assert response.data["code"] == "validation_error"
    assert "current_password" in response.data["errors"]
    user.refresh_from_db()
    assert user.check_password(OLD_PASSWORD)


@pytest.mark.django_db
def test_change_password_is_throttled(api_client, user, monkeypatch):
    from apps.accounts.throttling import PasswordChangeRateThrottle

    monkeypatch.setattr(PasswordChangeRateThrottle, "rate", "2/minute", raising=False)
    api_client.force_login(user)

    for _ in range(2):
        response = api_client.post(
            "/api/v1/auth/password/change/",
            {
                "current_password": "wrong-secret",  # pragma: allowlist secret
                "new_password": NEW_PASSWORD,
            },
            format="json",
        )
        assert response.status_code == 400

    blocked = api_client.post(
        "/api/v1/auth/password/change/",
        {"current_password": OLD_PASSWORD, "new_password": NEW_PASSWORD},
        format="json",
    )
    assert blocked.status_code == 429
    user.refresh_from_db()
    assert user.check_password(OLD_PASSWORD)


@pytest.mark.django_db
def test_change_password_succeeds_and_keeps_the_session(api_client, user):
    api_client.force_login(user)

    response = api_client.post(
        "/api/v1/auth/password/change/",
        {"current_password": OLD_PASSWORD, "new_password": NEW_PASSWORD},
        format="json",
    )

    assert response.status_code == 200
    user.refresh_from_db()
    assert user.check_password(NEW_PASSWORD)
    assert not user.check_password(OLD_PASSWORD)
    assert user.password != NEW_PASSWORD
    assert user.password.startswith("argon2")

    # Session still valid after the change.
    me = api_client.get("/api/v1/auth/me/")
    assert me.status_code == 200


@pytest.mark.django_db
def test_change_password_rejects_the_same_password(api_client, user):
    api_client.force_login(user)

    response = api_client.post(
        "/api/v1/auth/password/change/",
        {"current_password": OLD_PASSWORD, "new_password": OLD_PASSWORD},
        format="json",
    )

    assert response.status_code == 400
    assert "new_password" in response.data["errors"]
    user.refresh_from_db()
    assert user.check_password(OLD_PASSWORD)


@pytest.mark.django_db
def test_change_password_invalidates_outstanding_reset_tokens(api_client, user):
    _token, raw_token = issue_password_reset_token(user)

    api_client.force_login(user)

    api_client.post(
        "/api/v1/auth/password/change/",
        {"current_password": OLD_PASSWORD, "new_password": NEW_PASSWORD},
        format="json",
    )

    # The outstanding reset link must no longer work.
    response = api_client.post(
        "/api/v1/auth/password-reset/confirm/",
        {"uid": _uid(user), "token": raw_token, "new_password": NEW_PASSWORD},
        format="json",
    )
    assert response.status_code == 400
    assert "token" in response.data["errors"]
