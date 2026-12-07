"""API tests for login, logout, and session (SEC-01 / ILMDAS-27)."""

import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from apps.accounts.models import UserAccountStatus, UserRole
from apps.accounts.views import CsrfCookieView

UserAccount = get_user_model()
TEST_PASSWORD = "correct-horse-pass"  # pragma: allowlist secret


@pytest.fixture
def active_user(db):
    return UserAccount.objects.create_user(username="active", password=TEST_PASSWORD)


@pytest.fixture
def deactivated_user(db):
    return UserAccount.objects.create_user(
        username="deactivated",
        password=TEST_PASSWORD,
        status=UserAccountStatus.DEACTIVATED,
    )


@pytest.mark.django_db
def test_login_success_creates_session_and_updates_last_login(api_client, active_user):
    assert active_user.last_login is None
    response = api_client.post(
        "/api/v1/auth/login/",
        {"username": "active", "password": TEST_PASSWORD},
        format="json",
    )
    assert response.status_code == 200
    assert response.data["authenticated"] is True
    assert response.data["username"] == "active"
    assert response.data["status"] == UserAccountStatus.ACTIVE
    active_user.refresh_from_db()
    assert active_user.last_login is not None

    me = api_client.get("/api/v1/auth/me/")
    assert me.status_code == 200
    assert me.data["authenticated"] is True


@pytest.mark.django_db
def test_login_with_email_signs_in_that_account(api_client):
    UserAccount.objects.create_user(
        username="reader", email="Reader@Example.org", password=TEST_PASSWORD
    )
    response = api_client.post(
        "/api/v1/auth/login/",
        {"username": "reader@example.org", "password": TEST_PASSWORD},
        format="json",
    )
    assert response.status_code == 200
    assert response.data["username"] == "reader"


@pytest.mark.django_db
def test_login_with_email_and_wrong_password_is_generic_error(api_client):
    UserAccount.objects.create_user(
        username="reader", email="reader@example.org", password=TEST_PASSWORD
    )
    response = api_client.post(
        "/api/v1/auth/login/",
        {
            "username": "reader@example.org",
            "password": "wrong-secret-val",  # pragma: allowlist secret
        },
        format="json",
    )
    assert response.status_code == 401
    assert response.data["code"] == "authentication_error"


@pytest.mark.django_db
def test_login_wrong_password_returns_generic_authentication_error(api_client, active_user):
    response = api_client.post(
        "/api/v1/auth/login/",
        {"username": "active", "password": "wrong-secret-val"},  # pragma: allowlist secret
        format="json",
    )
    assert response.status_code == 401
    assert response.data["code"] == "authentication_error"
    assert "password" not in response.data["message"].lower()
    assert "active" not in response.data["message"].lower()


@pytest.mark.django_db
def test_login_unknown_user_returns_same_generic_error(api_client):
    response = api_client.post(
        "/api/v1/auth/login/",
        {"username": "missing", "password": TEST_PASSWORD},
        format="json",
    )
    assert response.status_code == 401
    assert response.data["code"] == "authentication_error"


@pytest.mark.django_db
def test_login_deactivated_account_returns_same_generic_error(api_client, deactivated_user):
    response = api_client.post(
        "/api/v1/auth/login/",
        {"username": "deactivated", "password": TEST_PASSWORD},
        format="json",
    )
    assert response.status_code == 401
    assert response.data["code"] == "authentication_error"


@pytest.fixture
def unverified_user(db):
    return UserAccount.objects.create_user(
        username="newreader",
        email="newreader@example.org",
        password=TEST_PASSWORD,
        status=UserAccountStatus.PENDING,
    )


@pytest.mark.django_db
def test_login_unverified_account_with_right_password_says_to_activate(api_client, unverified_user):
    response = api_client.post(
        "/api/v1/auth/login/",
        {"username": "newreader@example.org", "password": TEST_PASSWORD},
        format="json",
    )
    assert response.status_code == 401
    assert response.data["code"] == "account_not_verified"
    assert "not activated" in response.data["message"]
    assert api_client.get("/api/v1/auth/me/").status_code == 401


@pytest.mark.django_db
def test_login_unverified_account_with_wrong_password_stays_generic(api_client, unverified_user):
    response = api_client.post(
        "/api/v1/auth/login/",
        {
            "username": "newreader@example.org",
            "password": "wrong-password",  # pragma: allowlist secret
        },
        format="json",
    )
    assert response.status_code == 401
    assert response.data["code"] == "authentication_error"


@pytest.mark.django_db
def test_login_pending_staff_invite_stays_generic(api_client):
    UserAccount.objects.create_user(
        username="invited", password=None, status=UserAccountStatus.PENDING
    )
    response = api_client.post(
        "/api/v1/auth/login/",
        {"username": "invited", "password": ""},
        format="json",
    )
    assert response.status_code in (400, 401)
    assert response.data["code"] != "account_not_verified"


@pytest.mark.django_db
def test_logout_invalidates_session(api_client, active_user):
    api_client.post(
        "/api/v1/auth/login/",
        {"username": "active", "password": TEST_PASSWORD},
        format="json",
    )
    assert api_client.get("/api/v1/auth/me/").status_code == 200

    logout = api_client.post("/api/v1/auth/logout/", {}, format="json")
    assert logout.status_code == 200
    assert logout.data["authenticated"] is False

    me = api_client.get("/api/v1/auth/me/")
    assert me.status_code == 401
    assert me.data["code"] == "authentication_error"


@pytest.mark.django_db
def test_csrf_endpoint_sets_cookie(api_client):
    response = api_client.get("/api/v1/auth/csrf/")
    assert response.status_code == 200
    assert "csrfToken" in response.data
    assert "csrftoken" in response.cookies


def test_csrf_endpoint_is_not_throttled():
    # Every sign-in fetches a token first; the anonymous daily limit must not block it.
    assert CsrfCookieView().get_throttles() == []


@pytest.mark.django_db
def test_login_from_127_0_0_1_frontend_origin_is_allowed(active_user):
    client = APIClient(enforce_csrf_checks=True)
    token = client.get("/api/v1/auth/csrf/").data["csrfToken"]
    response = client.post(
        "/api/v1/auth/login/",
        {"username": "active", "password": TEST_PASSWORD},
        format="json",
        HTTP_X_CSRFTOKEN=token,
        HTTP_ORIGIN="http://127.0.0.1:3010",
    )
    assert response.status_code == 200
    assert response["Access-Control-Allow-Origin"] == "http://127.0.0.1:3010"


@pytest.mark.django_db
def test_login_failure_uses_safe_invalid_credentials_message(api_client, active_user):
    response = api_client.post(
        "/api/v1/auth/login/",
        {"username": "active", "password": "wrong-secret-val"},  # pragma: allowlist secret
        format="json",
    )
    assert response.status_code == 401
    assert response.data["code"] == "authentication_error"
    assert response.data["message"] == "Sign-in failed. Check your details and try again."


@pytest.mark.django_db
def test_login_without_csrf_token_is_rejected(active_user):
    client = APIClient(enforce_csrf_checks=True)
    response = client.post(
        "/api/v1/auth/login/",
        {"username": "active", "password": TEST_PASSWORD},
        format="json",
    )
    assert response.status_code == 403
    assert response.data["code"] == "authorization_error"
    assert "sessionid" not in response.cookies


@pytest.mark.django_db
def test_login_with_csrf_token_from_csrf_endpoint_succeeds(active_user):
    client = APIClient(enforce_csrf_checks=True)
    token = client.get("/api/v1/auth/csrf/").data["csrfToken"]
    response = client.post(
        "/api/v1/auth/login/",
        {"username": "active", "password": TEST_PASSWORD},
        format="json",
        HTTP_X_CSRFTOKEN=token,
    )
    assert response.status_code == 200
    assert response.data["authenticated"] is True


@pytest.mark.django_db
def test_login_from_allowed_frontend_origin_gets_credentialed_cors(active_user):
    client = APIClient(enforce_csrf_checks=True)
    token = client.get("/api/v1/auth/csrf/").data["csrfToken"]
    response = client.post(
        "/api/v1/auth/login/",
        {"username": "active", "password": TEST_PASSWORD},
        format="json",
        HTTP_X_CSRFTOKEN=token,
        HTTP_ORIGIN="http://localhost:3010",
    )
    assert response.status_code == 200
    assert response["Access-Control-Allow-Origin"] == "http://localhost:3010"
    assert response["Access-Control-Allow-Credentials"] == "true"


def test_cors_preflight_allows_frontend_headers(client):
    response = client.options(
        "/api/v1/auth/login/",
        HTTP_ORIGIN="http://localhost:3010",
        HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST",
        HTTP_ACCESS_CONTROL_REQUEST_HEADERS="content-type,x-csrftoken,x-correlation-id",
    )
    allowed = response["Access-Control-Allow-Headers"].lower()
    for header in ("content-type", "x-csrftoken", "x-correlation-id"):
        assert header in allowed


def test_admin_can_edit_role_and_personal_fields():
    from django.contrib import admin

    model_admin = admin.site._registry[UserAccount]
    edit_fields = {f for _, opts in model_admin.fieldsets for f in opts["fields"]}
    add_fields = {f for _, opts in model_admin.add_fieldsets for f in opts["fields"]}
    for field in ("email", "first_name", "last_name"):
        assert field in edit_fields
        assert field in add_fields
    # Roles are assigned through the UserRole inline, not a field on the user.
    assert any(inline.model is UserRole for inline in model_admin.inlines)
