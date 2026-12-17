"""Payment provider adapter (ILMDAS-64, test ref PAY-01)."""

from __future__ import annotations

import hashlib
import hmac
import io
import json
import urllib.error
from decimal import Decimal

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.db import models
from django.test import RequestFactory, override_settings

from apps.accounts.constants import ROLE_LIBRARIAN
from apps.accounts.testing import make_user
from apps.payments import services
from apps.payments.models import Payment
from apps.payments.providers import (
    ProviderError,
    ProviderUnavailable,
    channel_slots,
    get_provider,
)
from apps.payments.providers import chapa as chapa_module
from apps.payments.providers.chapa import ChapaProvider, map_channel, map_status
from apps.payments.providers.disabled import DisabledProvider
from apps.payments.providers.fake import FAKE_SIGNATURE, FAKE_SIGNATURE_HEADER, FakeProvider

CHANNELS_URL = "/api/v1/payments/manage/channels/"
TEST_KEY = "CHASECK_TEST-unit-test-key"  # pragma: allowlist secret
WEBHOOK_SECRET = "unit-test-webhook-secret"  # pragma: allowlist secret

CHAPA_ON = {
    "PAYMENTS_PROVIDER": "chapa",
    "CHAPA_SECRET_KEY": TEST_KEY,
    "CHAPA_WEBHOOK_SECRET": WEBHOOK_SECRET,
    "CHAPA_BASE_URL": "https://api.chapa.test/v1",
    "PAYMENTS_LOCAL_CHANNEL_APPROVED": True,
    "PAYMENTS_RETURN_URL": "https://ilmdas.test/payments/return",
    "PAYMENTS_CALLBACK_URL": "https://ilmdas.test/api/v1/payments/webhook/chapa/",
}


@pytest.fixture(autouse=True)
def reset_fake():
    FakeProvider.reset()
    yield
    FakeProvider.reset()


@pytest.fixture
def payer(db):
    return make_user("payer1", email="payer1@example.org", first_name="Abebe", last_name="Kebede")


@pytest.fixture
def payment(payer):
    return services.create_payment(
        user=payer,
        purpose=Payment.Purpose.MEMBERSHIP_REQUEST,
        purpose_id=1,
        amount="250.00",
        currency="ETB",
        provider=Payment.Provider.CHAPA,
    )


# ---- Before approval: a controlled "unavailable" answer ----


def test_the_default_is_the_disabled_provider():
    provider = get_provider()

    assert isinstance(provider, DisabledProvider)
    assert [slot.enabled for slot in channel_slots()] == [False, False]


@pytest.mark.django_db
def test_the_disabled_provider_answers_unavailable(payment):
    provider = get_provider()

    with pytest.raises(ProviderUnavailable) as error:
        provider.start(payment)
    assert error.value.status_code == 503
    assert "not been approved" in str(error.value.detail)
    with pytest.raises(ProviderUnavailable):
        provider.fetch_status(payment.local_reference)
    assert provider.verify_callback(RequestFactory().post("/")) is False


@pytest.mark.django_db
def test_the_api_tells_the_user_to_pay_at_the_library(payment):
    from apps.core.exceptions import api_exception_handler

    try:
        get_provider().start(payment)
    except ProviderUnavailable as exc:
        response = api_exception_handler(exc, {"request": None})

    assert response.status_code == 503
    assert response.data["code"] == "unavailable"
    assert "pay at the library" in response.data["errors"][0]


def test_provider_errors_keep_the_generic_message():
    from apps.core.exceptions import api_exception_handler

    response = api_exception_handler(ProviderError(), {"request": None})

    assert response.status_code == 503
    assert "errors" not in response.data


@pytest.mark.parametrize(
    "overrides",
    [
        # A provider is named, but no channel is approved yet.
        {**CHAPA_ON, "PAYMENTS_LOCAL_CHANNEL_APPROVED": False},
        # Approved, but the secrets are missing.
        {**CHAPA_ON, "CHAPA_SECRET_KEY": ""},
        {**CHAPA_ON, "CHAPA_WEBHOOK_SECRET": ""},
        # An unknown provider name.
        {**CHAPA_ON, "PAYMENTS_PROVIDER": "paypal"},
    ],
)
def test_a_half_configured_provider_stays_disabled(overrides):
    with override_settings(**overrides):
        assert isinstance(get_provider(), DisabledProvider)


def test_an_approved_configured_provider_is_used():
    with override_settings(**CHAPA_ON):
        assert isinstance(get_provider(), ChapaProvider)
        local, international = channel_slots()
    assert (local.slot, local.enabled) == ("local", True)
    assert (international.slot, international.enabled) == ("international", False)


# ---- The test adapter ----


@pytest.mark.django_db
@override_settings(PAYMENTS_PROVIDER="fake", PAYMENTS_LOCAL_CHANNEL_APPROVED=True)
def test_the_test_adapter_marks_a_payment_as_sent(payment):
    provider = get_provider()

    session = provider.start(payment)

    assert isinstance(provider, FakeProvider)
    assert session.checkout_url.endswith(payment.local_reference)
    assert FakeProvider.sent == [payment.local_reference]
    assert provider.fetch_status(payment.local_reference).status == "pending"
    signed = RequestFactory().post("/", headers={FAKE_SIGNATURE_HEADER: FAKE_SIGNATURE})
    assert provider.verify_callback(signed) is True
    assert provider.verify_callback(RequestFactory().post("/")) is False


@override_settings(ENVIRONMENT="production")
def test_the_test_adapter_refuses_to_run_in_production():
    with pytest.raises(ImproperlyConfigured):
        FakeProvider()


# ---- Core rows are not coupled to a vendor ----


def test_payment_rows_store_no_vendor_types():
    for field in Payment._meta.get_fields():
        assert type(field).__module__.startswith("django."), field.name
        if isinstance(field, models.ForeignKey):
            assert field.related_model._meta.app_label != "payments.providers"
    assert isinstance(Payment._meta.get_field("provider"), models.CharField)


# ---- Staff channel status ----


@pytest.mark.django_db
def test_staff_see_channel_status_without_credentials(api_client):
    api_client.force_authenticate(make_user("lib1", ROLE_LIBRARIAN))

    with override_settings(**CHAPA_ON):
        response = api_client.get(CHANNELS_URL)

    assert response.status_code == 200
    assert [row["slot"] for row in response.data] == ["local", "international"]
    local = response.data[0]
    assert local["provider"] == "chapa"
    assert local["configured"] is True
    assert local["approved"] is True
    assert local["enabled"] is True
    assert response.data[1]["approved"] is False
    body = json.dumps(response.data)
    assert TEST_KEY not in body
    assert WEBHOOK_SECRET not in body


@pytest.mark.django_db
def test_staff_see_disabled_channels_by_default(api_client):
    api_client.force_authenticate(make_user("lib1", ROLE_LIBRARIAN))

    response = api_client.get(CHANNELS_URL)

    assert [row["enabled"] for row in response.data] == [False, False]
    assert response.data[0]["provider"] == "disabled"


@pytest.mark.django_db
def test_members_cannot_see_channel_status(api_client, payer):
    api_client.force_authenticate(payer)

    assert api_client.get(CHANNELS_URL).status_code == 403


# ---- Chapa adapter (HTTP mocked) ----


class _Response:
    def __init__(self, status: int, payload: dict):
        self.status = status
        self._body = json.dumps(payload).encode()

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


@pytest.fixture
def chapa_http(monkeypatch):
    """Record Chapa requests and answer them from a queue."""
    calls: list = []
    answers: list = []

    def fake_urlopen(request, timeout):
        calls.append(request)
        status, payload = answers.pop(0)
        if status >= 400:
            raise urllib.error.HTTPError(
                request.full_url, status, "error", {}, io.BytesIO(json.dumps(payload).encode())
            )
        return _Response(status, payload)

    monkeypatch.setattr(chapa_module.urllib.request, "urlopen", fake_urlopen)
    return calls, answers


@pytest.mark.django_db
@override_settings(**CHAPA_ON)
def test_chapa_start_sends_the_server_amount_and_returns_the_checkout_url(payment, chapa_http):
    calls, answers = chapa_http
    answers.append(
        (200, {"status": "success", "data": {"checkout_url": "https://checkout.chapa.co/x"}})
    )

    session = ChapaProvider().start(payment)

    assert session.checkout_url == "https://checkout.chapa.co/x"
    request = calls[0]
    assert request.full_url == "https://api.chapa.test/v1/transaction/initialize"
    assert request.get_method() == "POST"
    assert request.get_header("Authorization") == f"Bearer {TEST_KEY}"
    body = json.loads(request.data)
    assert body["amount"] == "250.00"
    assert body["currency"] == "ETB"
    assert body["tx_ref"] == payment.local_reference
    assert body["email"] == "payer1@example.org"
    assert (body["first_name"], body["last_name"]) == ("Abebe", "Kebede")
    assert body["return_url"] == (
        f"https://ilmdas.test/payments/return?ref={payment.local_reference}"
    )
    assert body["callback_url"] == CHAPA_ON["PAYMENTS_CALLBACK_URL"]
    assert not {"card", "card_number", "cvv"} & set(body)


@pytest.mark.django_db
@override_settings(**CHAPA_ON)
@pytest.mark.parametrize(
    "answer",
    [
        (400, {"status": "failed", "message": "Transaction reference has been used before"}),
        (401, {"status": "failed", "message": "Invalid API Key"}),
        (200, {"status": "success", "data": {}}),
    ],
)
def test_chapa_start_refusals_become_a_controlled_error(payment, chapa_http, answer, caplog):
    chapa_http[1].append(answer)

    with pytest.raises(ProviderError) as error:
        ChapaProvider().start(payment)

    assert error.value.status_code == 503
    assert TEST_KEY not in caplog.text


@pytest.mark.django_db
@override_settings(**CHAPA_ON)
def test_chapa_network_failure_becomes_a_controlled_error(payment, monkeypatch):
    def offline(request, timeout):
        raise urllib.error.URLError("no route to host")

    monkeypatch.setattr(chapa_module.urllib.request, "urlopen", offline)

    with pytest.raises(ProviderError):
        ChapaProvider().start(payment)


@override_settings(**CHAPA_ON)
def test_chapa_verify_maps_status_reference_channel_and_amount(chapa_http):
    calls, answers = chapa_http
    answers.append(
        (
            200,
            {
                "status": "success",
                "data": {
                    "tx_ref": "PAY-1",
                    "reference": "APfJk1",
                    "status": "success",
                    "method": "telebirr",
                    "amount": 250,
                    "currency": "ETB",
                },
            },
        )
    )

    result = ChapaProvider().fetch_status("PAY-1")

    assert calls[0].full_url == "https://api.chapa.test/v1/transaction/verify/PAY-1"
    assert result.status == "succeeded"
    assert result.provider_reference == "APfJk1"
    assert result.channel == "telebirr"
    assert result.amount == Decimal("250")
    assert result.currency == "ETB"


@override_settings(**CHAPA_ON)
def test_chapa_verify_before_payment_is_pending(chapa_http):
    chapa_http[1].append((404, {"status": "failed", "message": "Payment not paid yet"}))

    assert ChapaProvider().fetch_status("PAY-1").status == "pending"


@override_settings(**CHAPA_ON)
@pytest.mark.parametrize(
    "answer",
    [
        (401, {"status": "failed", "message": "Invalid API Key", "data": None}),
        (500, {"status": "failed", "message": "Server error"}),
    ],
)
def test_chapa_verify_errors_are_errors_not_pending(chapa_http, answer):
    chapa_http[1].append(answer)

    with pytest.raises(ProviderError):
        ChapaProvider().fetch_status("PAY-1")


@override_settings(**CHAPA_ON)
def test_chapa_verify_for_another_reference_is_refused(chapa_http):
    chapa_http[1].append((200, {"status": "success", "data": {"tx_ref": "PAY-2"}}))

    with pytest.raises(ProviderError):
        ChapaProvider().fetch_status("PAY-1")


@override_settings(**CHAPA_ON)
def test_chapa_cancel_expires_the_checkout(chapa_http):
    calls, answers = chapa_http
    answers.append((200, {"status": "success", "message": "Transaction cancelled"}))

    assert ChapaProvider().cancel("PAY-1") is True
    assert calls[0].get_method() == "PUT"
    assert calls[0].full_url.endswith("/transaction/cancel/PAY-1")


@override_settings(**CHAPA_ON)
def test_chapa_cancel_of_an_unknown_checkout_counts_as_expired(chapa_http):
    chapa_http[1].append((404, {"status": "failed", "message": "Not found"}))

    assert ChapaProvider().cancel("PAY-1") is True


@override_settings(**CHAPA_ON)
def test_chapa_cancel_of_a_paid_checkout_is_refused(chapa_http):
    chapa_http[1].append((400, {"status": "failed", "message": "Transaction is not active"}))

    assert ChapaProvider().cancel("PAY-1") is False


def test_providers_without_a_cancel_api_report_not_cancelled():
    assert DisabledProvider().cancel("PAY-1") is False


def _signed(body: bytes, **headers):
    return RequestFactory().post(
        "/webhook", data=body, content_type="application/json", headers=headers
    )


@override_settings(**CHAPA_ON)
def test_chapa_callback_signatures():
    body = b'{"event":"charge.success","tx_ref":"PAY-1"}'
    key = WEBHOOK_SECRET.encode()
    body_signature = hmac.new(key, body, hashlib.sha256).hexdigest()
    secret_signature = hmac.new(key, key, hashlib.sha256).hexdigest()
    provider = ChapaProvider()

    assert provider.verify_callback(_signed(body, **{"x-chapa-signature": body_signature}))
    assert provider.verify_callback(_signed(body, **{"chapa-signature": secret_signature}))
    assert not provider.verify_callback(_signed(body, **{"x-chapa-signature": "0" * 64}))
    assert not provider.verify_callback(_signed(b"{}", **{"x-chapa-signature": body_signature}))
    assert not provider.verify_callback(_signed(body))


@pytest.mark.parametrize(
    ("method", "channel"),
    [
        ("telebirr", "telebirr"),
        ("cbebirr", "cbe_birr"),
        ("CBE Birr", "cbe_birr"),
        ("Visa", "card"),
        ("mastercard", "card"),
        ("awash", "bank_transfer"),
        ("cbe", "bank_transfer"),
        ("mpesa", "other"),
        ("", ""),
        (None, ""),
    ],
)
def test_chapa_payment_methods_map_to_channels(method, channel):
    assert map_channel(method) == channel


@pytest.mark.parametrize(
    ("status", "expected"),
    [("success", "succeeded"), ("failed", "failed"), ("cancelled", "cancelled"), (None, "pending")],
)
def test_chapa_statuses_map_to_payment_statuses(status, expected):
    assert map_status(status) == expected
