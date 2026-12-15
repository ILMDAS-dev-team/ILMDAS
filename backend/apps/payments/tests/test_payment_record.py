"""Payment record and staff reconciliation list (ILMDAS-66, test ref PAY-02)."""

from __future__ import annotations

from datetime import datetime, time
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.accounts.constants import ROLE_LIBRARIAN
from apps.accounts.testing import make_user
from apps.audit.models import AuditRecord
from apps.core.exceptions import Conflict
from apps.payments import services
from apps.payments.models import Payment
from apps.payments.serializers import StaffPaymentSerializer

URL = "/api/v1/payments/manage/payments/"


@pytest.fixture
def payer(db):
    return make_user("payer1", email="payer1@example.org")


@pytest.fixture
def librarian(db):
    return make_user("lib1", ROLE_LIBRARIAN)


def _create(payer, **overrides) -> Payment:
    values = {
        "user": payer,
        "purpose": Payment.Purpose.MEMBERSHIP_REQUEST,
        "purpose_id": 7,
        "amount": "1250.00",
        "currency": "ETB",
        "provider": Payment.Provider.CHAPA,
    }
    values.update(overrides)
    return services.create_payment(**values)


def _actions() -> list[str]:
    return list(AuditRecord.objects.order_by("id").values_list("action", flat=True))


# ---- Create ----


@pytest.mark.django_db
def test_a_request_stores_amount_currency_and_pending_status(payer):
    payment = _create(payer)

    payment.refresh_from_db()
    assert payment.amount == Decimal("1250.00")
    assert payment.currency == "ETB"
    assert payment.status == Payment.Status.PENDING
    assert payment.local_reference.startswith("PAY-")
    assert payment.provider_reference == ""
    assert payment.completed_at is None
    assert payment.created_at is not None
    assert "payment.created" in _actions()


@pytest.mark.django_db
def test_each_payment_gets_its_own_local_reference(payer):
    assert _create(payer).local_reference != _create(payer).local_reference


@pytest.mark.django_db
@pytest.mark.parametrize("currency", [None, ""])
def test_no_currency_is_assumed(payer, currency):
    with pytest.raises(ValidationError) as error:
        _create(payer, currency=currency)

    assert "currency" in error.value.message_dict
    assert not Payment.objects.exists()


@pytest.mark.django_db
def test_an_unknown_currency_is_refused(payer):
    with pytest.raises(ValidationError) as error:
        _create(payer, currency="EUR")

    assert "currency" in error.value.message_dict


@pytest.mark.django_db
@pytest.mark.parametrize("amount", ["0", "-5", "abc"])
def test_the_amount_must_be_positive(payer, amount):
    with pytest.raises(ValidationError) as error:
        _create(payer, amount=amount)

    assert "amount" in error.value.message_dict


# ---- Status update ----


@pytest.mark.django_db
def test_a_status_update_keeps_the_local_reference_and_adds_the_provider_reference(payer):
    payment = _create(payer)
    local_reference = payment.local_reference

    updated = services.update_status(
        payment,
        status=Payment.Status.SUCCEEDED,
        provider_reference="CHAPA-123",
        channel=Payment.Channel.TELEBIRR,
    )

    updated.refresh_from_db()
    assert updated.local_reference == local_reference
    assert updated.provider_reference == "CHAPA-123"
    assert updated.channel == "telebirr"
    assert updated.status == Payment.Status.SUCCEEDED
    assert updated.completed_at is not None
    assert "payment.succeeded" in _actions()


@pytest.mark.django_db
def test_a_repeated_final_status_changes_nothing(payer):
    payment = services.update_status(
        _create(payer), status=Payment.Status.SUCCEEDED, provider_reference="CHAPA-123"
    )
    completed_at = payment.completed_at

    again = services.update_status(
        payment, status=Payment.Status.SUCCEEDED, provider_reference="CHAPA-123"
    )

    assert again.completed_at == completed_at
    assert _actions().count("payment.succeeded") == 1


@pytest.mark.django_db
def test_a_final_payment_cannot_change_status(payer):
    payment = services.update_status(_create(payer), status=Payment.Status.FAILED)

    with pytest.raises(Conflict):
        services.update_status(payment, status=Payment.Status.SUCCEEDED)

    payment.refresh_from_db()
    assert payment.status == Payment.Status.FAILED


@pytest.mark.django_db
def test_a_different_provider_reference_is_refused(payer):
    payment = services.update_status(
        _create(payer), status=Payment.Status.SUCCEEDED, provider_reference="CHAPA-123"
    )

    with pytest.raises(Conflict):
        services.update_status(
            payment, status=Payment.Status.SUCCEEDED, provider_reference="CHAPA-999"
        )


@pytest.mark.django_db
@pytest.mark.parametrize("status", ["pending", "paid"])
def test_only_a_final_status_can_be_set(payer, status):
    with pytest.raises(ValidationError):
        services.update_status(_create(payer), status=status)


# ---- Staff reconciliation list ----


@pytest.mark.django_db
def test_staff_see_payments_without_card_data(api_client, payer, librarian):
    _create(payer)
    api_client.force_authenticate(librarian)

    response = api_client.get(URL)

    assert response.status_code == 200
    row = response.data["results"][0]
    assert row["username"] == "payer1"
    assert row["currency"] == "ETB"
    assert row["status"] == "pending"
    card_like = {"card", "pan", "cvv", "card_number", "expiry"}
    assert not card_like & set(row)
    assert not any("card" in field.name for field in Payment._meta.get_fields())
    assert not card_like & set(StaffPaymentSerializer().fields)


@pytest.mark.django_db
def test_staff_filter_by_status(api_client, payer, librarian):
    _create(payer)
    services.update_status(_create(payer), status=Payment.Status.SUCCEEDED)
    api_client.force_authenticate(librarian)

    response = api_client.get(URL, {"status": "succeeded"})

    assert [row["status"] for row in response.data["results"]] == ["succeeded"]


@pytest.mark.django_db
def test_staff_filter_by_date(api_client, payer, librarian):
    old = _create(payer)
    new = _create(payer)
    tz = timezone.get_current_timezone()
    Payment.objects.filter(pk=old.pk).update(
        created_at=datetime.combine(datetime(2026, 1, 10).date(), time(12), tz)
    )
    Payment.objects.filter(pk=new.pk).update(
        created_at=datetime.combine(datetime(2026, 3, 5).date(), time(12), tz)
    )
    api_client.force_authenticate(librarian)

    january = api_client.get(URL, {"date_from": "2026-01-01", "date_to": "2026-01-31"})
    from_march = api_client.get(URL, {"date_from": "2026-03-05"})

    assert [row["id"] for row in january.data["results"]] == [old.pk]
    assert [row["id"] for row in from_march.data["results"]] == [new.pk]


@pytest.mark.django_db
@pytest.mark.parametrize(
    "params", [{"status": "paid"}, {"date_from": "10/01/2026"}, {"date_to": "soon"}]
)
def test_bad_filters_are_refused(api_client, librarian, params):
    api_client.force_authenticate(librarian)

    assert api_client.get(URL, params).status_code == 400


@pytest.mark.django_db
def test_payers_cannot_see_the_reconciliation_list(api_client, payer):
    _create(payer)
    api_client.force_authenticate(payer)

    assert api_client.get(URL).status_code == 403


@pytest.mark.django_db
def test_anonymous_cannot_see_the_reconciliation_list(api_client):
    assert api_client.get(URL).status_code in (401, 403)
