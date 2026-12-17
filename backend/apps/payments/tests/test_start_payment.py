"""Starting a payment for an enabled chargeable service (ILMDAS-63, test ref PAY-01)."""

from __future__ import annotations

from decimal import Decimal

import pytest
from django.test import override_settings

from apps.accounts.testing import make_user
from apps.membership.models import MembershipRequest
from apps.membership.testing import make_plan
from apps.payments.models import Payment
from apps.payments.providers import ProviderError
from apps.payments.providers.fake import FakeProvider

URL = "/api/v1/payments/"

ENABLED = {
    "PAYMENTS_ENABLED_SERVICES": frozenset({"membership_request"}),
    "PAYMENTS_PROVIDER": "fake",
    "PAYMENTS_LOCAL_CHANNEL_APPROVED": True,
}


@pytest.fixture(autouse=True)
def reset_fake():
    FakeProvider.reset()
    yield
    FakeProvider.reset()


@pytest.fixture
def member(db):
    return make_user("member1", email="member1@example.org")


@pytest.fixture
def request_id(api_client, member):
    make_plan(
        name="Standard",
        slug="standard",
        price=Decimal("250.00"),
        currency="ETB",
        duration_months=12,
        loan_limit=3,
    )
    api_client.force_authenticate(member)
    created = api_client.post("/api/v1/membership/requests/", {"plan": "standard"}, format="json")
    assert created.status_code == 201
    return created.data["id"]


def _start(api_client, user, body):
    api_client.force_authenticate(user)
    return api_client.post(URL, body, format="json")


# ---- Enabled service ----


@pytest.mark.django_db
@override_settings(**ENABLED)
def test_an_enabled_service_creates_one_payment_request(api_client, member, request_id):
    response = _start(api_client, member, {"service": "membership_request", "id": request_id})

    assert response.status_code == 201
    payment = Payment.objects.get()
    assert response.data["local_reference"] == payment.local_reference
    assert response.data["amount"] == "250.00"
    assert response.data["currency"] == "ETB"
    assert response.data["status"] == "pending"
    assert response.data["checkout_url"].endswith(payment.local_reference)
    assert payment.user == member
    assert (payment.purpose, payment.purpose_id) == ("membership_request", request_id)
    assert payment.provider == "fake"
    assert FakeProvider.sent == [payment.local_reference]


@pytest.mark.django_db
@override_settings(**ENABLED)
def test_the_amount_comes_from_the_server_not_the_browser(api_client, member, request_id):
    response = _start(
        api_client,
        member,
        {"service": "membership_request", "id": request_id, "amount": "1.00", "currency": "USD"},
    )

    assert response.status_code == 201
    payment = Payment.objects.get()
    assert (payment.amount, payment.currency) == (Decimal("250.00"), "ETB")


@pytest.mark.django_db
@override_settings(**ENABLED)
def test_coming_back_resumes_the_pending_payment(api_client, member, request_id):
    first = _start(api_client, member, {"service": "membership_request", "id": request_id})
    again = _start(api_client, member, {"service": "membership_request", "id": request_id})

    assert again.status_code == 200
    assert again.data["local_reference"] == first.data["local_reference"]
    assert again.data["checkout_url"] == first.data["checkout_url"]
    assert Payment.objects.count() == 1
    assert len(FakeProvider.sent) == 1


@pytest.mark.django_db
@override_settings(**ENABLED)
def test_a_failed_earlier_attempt_gets_a_new_payment(api_client, member, request_id):
    first = _start(api_client, member, {"service": "membership_request", "id": request_id})
    Payment.objects.filter(local_reference=first.data["local_reference"]).update(status="failed")

    again = _start(api_client, member, {"service": "membership_request", "id": request_id})

    assert again.status_code == 201
    assert again.data["local_reference"] != first.data["local_reference"]


# ---- Disabled or unknown service: nothing is created ----


@pytest.mark.django_db
@override_settings(**{**ENABLED, "PAYMENTS_ENABLED_SERVICES": frozenset()})
def test_a_disabled_service_creates_no_request(api_client, member, request_id):
    response = _start(api_client, member, {"service": "membership_request", "id": request_id})

    assert response.status_code == 503
    assert "not enabled for this service" in response.data["errors"][0]
    assert not Payment.objects.exists()
    assert FakeProvider.sent == []


@pytest.mark.django_db
@override_settings(**ENABLED)
def test_an_unknown_service_creates_no_request(api_client, member, request_id):
    response = _start(api_client, member, {"service": "parking", "id": request_id})

    assert response.status_code == 400
    assert "service" in response.data["errors"]
    assert not Payment.objects.exists()


@pytest.mark.django_db
@override_settings(PAYMENTS_ENABLED_SERVICES=frozenset({"membership_request"}))
def test_no_approved_provider_creates_no_request(api_client, member, request_id):
    response = _start(api_client, member, {"service": "membership_request", "id": request_id})

    assert response.status_code == 503
    assert "pay at the library" in response.data["errors"][0]
    assert not Payment.objects.exists()


# ---- Wrong item or caller ----


@pytest.mark.django_db
@override_settings(**ENABLED)
def test_another_members_request_is_not_found(api_client, request_id):
    other = make_user("other1", email="other1@example.org")

    response = _start(api_client, other, {"service": "membership_request", "id": request_id})

    assert response.status_code == 404
    assert not Payment.objects.exists()


@pytest.mark.django_db
@override_settings(**ENABLED)
def test_a_request_not_waiting_for_payment_is_refused(api_client, member, request_id):
    MembershipRequest.objects.filter(pk=request_id).update(
        status=MembershipRequest.Status.AWAITING_APPROVAL
    )

    response = _start(api_client, member, {"service": "membership_request", "id": request_id})

    assert response.status_code == 409
    assert not Payment.objects.exists()


@pytest.mark.django_db
@override_settings(**ENABLED)
def test_card_fields_are_refused(api_client, member, request_id):
    response = _start(
        api_client,
        member,
        {"service": "membership_request", "id": request_id, "card_number": "4111111111111111"},
    )

    assert response.status_code == 400
    assert not Payment.objects.exists()


@pytest.mark.django_db
@override_settings(**ENABLED)
def test_a_provider_refusal_leaves_no_payment_behind(api_client, member, request_id, monkeypatch):
    def refuse(self, payment):
        raise ProviderError()

    monkeypatch.setattr(FakeProvider, "start", refuse)

    response = _start(api_client, member, {"service": "membership_request", "id": request_id})

    assert response.status_code == 503
    assert not Payment.objects.exists()


@pytest.mark.django_db
def test_anonymous_users_cannot_start_a_payment(api_client):
    response = api_client.post(URL, {"service": "membership_request", "id": 1}, format="json")

    assert response.status_code in (401, 403)
