"""Card credentials and payment secrets stay out of storage, logs and audit (ILMDAS-67,
test ref PAY-03)."""

from __future__ import annotations

import io
import json
import logging
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from apps.accounts.constants import ROLE_LIBRARIAN
from apps.accounts.testing import make_user
from apps.audit.models import AuditRecord
from apps.core.redaction import RedactingFilter
from apps.membership.models import MembershipRequest
from apps.membership.testing import make_plan
from apps.payments import services
from apps.payments.models import Payment

SAMPLE_CARD = "4111 1111 1111 1111"
SAMPLE_DIGITS = SAMPLE_CARD.replace(" ", "")
SAMPLE_SECRET = "CHASECK_TEST-samplesecret123"  # pragma: allowlist secret


@pytest.fixture
def app_log():
    """What the configured log handlers write, as one string."""
    handlers = [
        handler
        for handler in logging.getLogger().handlers + logging.getLogger("django").handlers
        if any(isinstance(f, RedactingFilter) for f in handler.filters)
    ]
    assert handlers, "settings.LOGGING must put the redacting filter on its handlers"
    buffer = io.StringIO()
    previous = [handler.setStream(buffer) for handler in handlers]  # type: ignore[attr-defined]
    yield buffer
    for handler, stream in zip(handlers, previous, strict=True):
        handler.setStream(stream)  # type: ignore[attr-defined]


@pytest.fixture
def guest(db):
    return make_user("guest1", email="guest1@example.org")


@pytest.fixture
def librarian(db):
    return make_user("lib1", ROLE_LIBRARIAN)


@pytest.fixture
def open_request(api_client, guest):
    make_plan(
        name="Standard",
        slug="standard",
        price=Decimal("250.00"),
        currency="ETB",
        duration_months=12,
        loan_limit=3,
    )
    api_client.force_authenticate(guest)
    created = api_client.post("/api/v1/membership/requests/", {"plan": "standard"}, format="json")
    assert created.status_code == 201
    return created.data["id"]


def _audit_text() -> str:
    return json.dumps(list(AuditRecord.objects.values("action", "details")))


def _record_payment(api_client, librarian, request_id, body):
    api_client.force_authenticate(librarian)
    return api_client.post(
        f"/api/v1/membership/manage/requests/{request_id}/payment/", body, format="json"
    )


# ---- A request with a card number stores nothing of it ----


@pytest.mark.django_db
def test_a_card_number_as_payment_reference_is_refused(
    api_client, librarian, open_request, app_log
):
    response = _record_payment(
        api_client, librarian, open_request, {"method": "card", "reference": SAMPLE_CARD}
    )

    assert response.status_code == 400
    assert SAMPLE_DIGITS not in json.dumps(response.data)
    stored = MembershipRequest.objects.get(pk=open_request)
    assert stored.payment_reference == ""
    assert stored.status == MembershipRequest.Status.AWAITING_PAYMENT
    assert SAMPLE_DIGITS not in _audit_text()
    assert SAMPLE_CARD not in app_log.getvalue()
    assert SAMPLE_DIGITS not in app_log.getvalue()


@pytest.mark.django_db
def test_card_fields_in_a_request_are_refused(api_client, librarian, open_request, app_log):
    response = _record_payment(
        api_client,
        librarian,
        open_request,
        {"method": "card", "reference": "RCPT-1", "card_number": SAMPLE_DIGITS, "cvv": "123"},
    )

    assert response.status_code == 400
    body = json.dumps(response.data)
    assert "card_number" in body and "cvv" in body
    assert SAMPLE_DIGITS not in json.dumps(response.data)
    assert MembershipRequest.objects.get(pk=open_request).payment_reference == ""
    assert SAMPLE_DIGITS not in app_log.getvalue()


@pytest.mark.django_db
def test_an_ordinary_reference_is_still_accepted(api_client, librarian, open_request):
    response = _record_payment(
        api_client, librarian, open_request, {"method": "cash", "reference": "RCPT-0001"}
    )

    assert response.status_code == 200
    assert MembershipRequest.objects.get(pk=open_request).payment_reference == "RCPT-0001"


@pytest.mark.django_db
def test_a_card_like_provider_reference_is_masked_and_the_payment_still_completes(guest, app_log):
    payment = services.create_payment(
        user=guest,
        purpose=Payment.Purpose.MEMBERSHIP_REQUEST,
        purpose_id=1,
        amount="250.00",
        currency="ETB",
        provider=Payment.Provider.CHAPA,
    )

    updated = services.update_status(
        payment, status=Payment.Status.SUCCEEDED, provider_reference=f"TX {SAMPLE_CARD}"
    )

    updated.refresh_from_db()
    assert updated.status == Payment.Status.SUCCEEDED
    assert updated.provider_reference == "TX [REDACTED]"
    assert SAMPLE_DIGITS not in _audit_text()
    assert "Masked a card-like provider reference" in app_log.getvalue()


@pytest.mark.django_db
def test_the_payment_model_refuses_a_card_number_as_provider_reference(guest):
    with pytest.raises(ValidationError):
        Payment(
            user=guest,
            purpose=Payment.Purpose.FINE,
            purpose_id=1,
            amount=Decimal("1"),
            currency="ETB",
            provider=Payment.Provider.MANUAL,
            provider_reference=SAMPLE_DIGITS,
        ).full_clean()


@pytest.mark.django_db
def test_record_payment_refuses_a_card_number_from_any_caller(guest, open_request):
    from rest_framework.exceptions import ValidationError as ApiValidationError

    from apps.membership import services as membership_services

    request = MembershipRequest.objects.get(pk=open_request)
    with pytest.raises(ApiValidationError):
        membership_services.record_payment(
            request, method="card", reference=SAMPLE_CARD, actor=None
        )

    request.refresh_from_db()
    assert request.payment_reference == ""
    assert request.status == MembershipRequest.Status.AWAITING_PAYMENT
    with pytest.raises(ValidationError):
        request.payment_reference = SAMPLE_DIGITS
        request.full_clean()


@pytest.mark.django_db
@pytest.mark.parametrize(
    "reference",
    [
        "4000000000006",  # 13 digits: a bank account or receipt number, not a card
        "1000123456789",  # CBE account numbers are 13 digits
        "9000000000000009",  # passes Luhn but no card brand starts with 9
    ],
)
def test_genuine_numeric_references_are_accepted(api_client, librarian, open_request, reference):
    response = _record_payment(
        api_client, librarian, open_request, {"method": "bank_transfer", "reference": reference}
    )

    assert response.status_code == 200
    assert MembershipRequest.objects.get(pk=open_request).payment_reference == reference


@pytest.mark.django_db
@pytest.mark.parametrize(
    "reference", ["4111.1111.1111.1111", "4111  1111 1111 1111", "4111 - 1111 - 1111 - 1111"]
)
def test_card_numbers_with_other_separators_are_refused(
    api_client, librarian, open_request, reference
):
    response = _record_payment(
        api_client, librarian, open_request, {"method": "card", "reference": reference}
    )

    assert response.status_code == 400
    assert MembershipRequest.objects.get(pk=open_request).payment_reference == ""


def test_no_card_field_exists_on_the_payment_record():
    names = {field.name for field in Payment._meta.get_fields()}

    assert not {name for name in names if "card" in name or name in {"pan", "cvv", "expiry"}}


# ---- Logs ----


@pytest.mark.django_db
def test_application_logs_never_contain_a_card_number_or_secret(app_log):
    logger = logging.getLogger("ilmdas.payments")
    logger.warning("provider said %s for key %s", SAMPLE_CARD, SAMPLE_SECRET)
    logger.error("Authorization: Bearer %s", SAMPLE_SECRET)
    try:
        raise RuntimeError(f"card {SAMPLE_DIGITS} declined")
    except RuntimeError:
        logger.exception("payment failed")

    output = app_log.getvalue()
    assert "provider said" in output
    assert "payment failed" in output
    for leaked in (SAMPLE_CARD, SAMPLE_DIGITS, SAMPLE_SECRET):
        assert leaked not in output


@pytest.mark.django_db
def test_django_request_logs_are_redacted_too(api_client, guest, app_log):
    # A card number in a query string reaches Django's request logger on a 4xx/5xx.
    api_client.force_authenticate(guest)
    api_client.get(f"/api/v1/payments/manage/payments/?ref={SAMPLE_DIGITS}")

    assert "Forbidden" in app_log.getvalue()
    assert SAMPLE_DIGITS not in app_log.getvalue()


# ---- Audit ----


@pytest.mark.django_db
def test_payment_audit_events_store_status_and_reference_only(guest):
    payment = services.create_payment(
        user=guest,
        purpose=Payment.Purpose.MEMBERSHIP_REQUEST,
        purpose_id=1,
        amount="250.00",
        currency="ETB",
        provider=Payment.Provider.CHAPA,
    )
    services.update_status(
        payment, status=Payment.Status.SUCCEEDED, provider_reference="CHAPA-TX-1"
    )

    events = AuditRecord.objects.filter(action__startswith="payment.").order_by("id")
    assert [event.action for event in events] == ["payment.created", "payment.succeeded"]
    for event in events:
        assert set(event.details) == {"local_reference", "provider_reference", "status"}
    assert events[1].details["provider_reference"] == "CHAPA-TX-1"
    assert events[1].details["status"] == "succeeded"
