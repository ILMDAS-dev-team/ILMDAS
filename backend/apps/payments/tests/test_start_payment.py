"""Starting a payment for an enabled chargeable service (ILMDAS-63, test ref PAY-01)."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

import pytest
from django.db import connection
from django.test import override_settings
from django.utils import timezone

from apps.accounts.testing import make_user
from apps.membership import services as membership_services
from apps.membership.models import MembershipRequest
from apps.membership.testing import make_plan
from apps.payments import services
from apps.payments.models import Payment
from apps.payments.providers import ProviderError, ProviderStatus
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
def test_a_provider_refusal_is_kept_as_failed_and_can_be_retried(
    api_client, member, request_id, monkeypatch
):
    def refuse(self, payment):
        raise ProviderError()

    monkeypatch.setattr(FakeProvider, "start", refuse)
    response = _start(api_client, member, {"service": "membership_request", "id": request_id})

    assert response.status_code == 503
    failed = Payment.objects.get()
    assert failed.status == "failed"
    assert failed.checkout_url == ""
    # A timed-out start may exist on the provider: it is expired there too.
    assert FakeProvider.cancelled == [failed.local_reference]

    monkeypatch.undo()
    again = _start(api_client, member, {"service": "membership_request", "id": request_id})
    assert again.status_code == 201
    assert again.data["local_reference"] != failed.local_reference


@pytest.mark.django_db
def test_anonymous_users_cannot_start_a_payment(api_client):
    response = api_client.post(URL, {"service": "membership_request", "id": 1}, format="json")

    assert response.status_code in (401, 403)


# ---- Stale, starting and superseded payments (review of PR #56) ----


def _age(local_reference, minutes):
    Payment.objects.filter(local_reference=local_reference).update(
        created_at=timezone.now() - timedelta(minutes=minutes)
    )


@pytest.mark.django_db
@override_settings(**ENABLED, PAYMENTS_CHECKOUT_RESUME_MINUTES=30)
def test_a_stale_checkout_is_closed_and_a_fresh_one_started(api_client, member, request_id):
    first = _start(api_client, member, {"service": "membership_request", "id": request_id})
    _age(first.data["local_reference"], 31)

    again = _start(api_client, member, {"service": "membership_request", "id": request_id})

    assert again.status_code == 201
    assert again.data["local_reference"] != first.data["local_reference"]
    old = Payment.objects.get(local_reference=first.data["local_reference"])
    assert old.status == "cancelled"
    assert FakeProvider.cancelled == [old.local_reference]
    assert Payment.objects.filter(status="pending").count() == 1


@pytest.mark.django_db
@override_settings(**ENABLED)
def test_a_stale_checkout_the_provider_says_failed_is_closed_as_failed(
    api_client, member, request_id
):
    first = _start(api_client, member, {"service": "membership_request", "id": request_id})
    _age(first.data["local_reference"], 120)
    FakeProvider.outcomes[first.data["local_reference"]] = ProviderStatus(status="failed")

    again = _start(api_client, member, {"service": "membership_request", "id": request_id})

    assert again.status_code == 201
    assert Payment.objects.get(local_reference=first.data["local_reference"]).status == "failed"


@pytest.mark.django_db
@override_settings(**ENABLED)
def test_a_stale_checkout_that_may_have_been_paid_blocks_a_second_charge(
    api_client, member, request_id
):
    first = _start(api_client, member, {"service": "membership_request", "id": request_id})
    _age(first.data["local_reference"], 120)
    FakeProvider.outcomes[first.data["local_reference"]] = ProviderStatus(status="succeeded")

    again = _start(api_client, member, {"service": "membership_request", "id": request_id})

    assert again.status_code == 409
    assert "being confirmed" in again.data["errors"][0]
    assert Payment.objects.get().status == "pending"


@pytest.mark.django_db
@override_settings(**ENABLED)
def test_a_payment_still_being_started_makes_a_second_click_wait(api_client, member, request_id):
    first = _start(api_client, member, {"service": "membership_request", "id": request_id})
    Payment.objects.update(checkout_url="")

    again = _start(api_client, member, {"service": "membership_request", "id": request_id})

    assert again.status_code == 409
    assert Payment.objects.get().local_reference == first.data["local_reference"]


@pytest.mark.django_db
@override_settings(**ENABLED)
def test_a_start_abandoned_mid_way_is_treated_as_stale(api_client, member, request_id):
    first = _start(api_client, member, {"service": "membership_request", "id": request_id})
    Payment.objects.update(checkout_url="")
    _age(first.data["local_reference"], 6)

    again = _start(api_client, member, {"service": "membership_request", "id": request_id})

    assert again.status_code == 201
    assert Payment.objects.get(local_reference=first.data["local_reference"]).status == "cancelled"


@pytest.mark.django_db
@override_settings(**ENABLED)
def test_a_payment_with_another_provider_is_closed_not_resumed(api_client, member, request_id):
    first = _start(api_client, member, {"service": "membership_request", "id": request_id})
    Payment.objects.update(provider="chapa")

    again = _start(api_client, member, {"service": "membership_request", "id": request_id})

    assert again.status_code == 201
    assert Payment.objects.get(local_reference=first.data["local_reference"]).status == "cancelled"
    assert Payment.objects.filter(status="pending").count() == 1


# ---- Paid or closed another way ----


@pytest.mark.django_db
@override_settings(**ENABLED)
def test_paying_at_the_desk_cancels_the_open_checkout(
    api_client, member, request_id, django_capture_on_commit_callbacks
):
    _start(api_client, member, {"service": "membership_request", "id": request_id})
    librarian = make_user("librarian1", email="lib1@example.org")

    with django_capture_on_commit_callbacks(execute=True):
        membership_services.record_payment(
            MembershipRequest.objects.get(pk=request_id),
            method="cash",
            reference="R-1",
            actor=librarian,
        )

    payment = Payment.objects.get()
    assert payment.status == "cancelled"
    # The link is expired on the provider too, after the commit.
    assert FakeProvider.cancelled == [payment.local_reference]


@pytest.mark.django_db
@override_settings(**ENABLED)
def test_a_provider_that_cannot_expire_the_link_does_not_block_the_desk(
    api_client, member, request_id, monkeypatch, django_capture_on_commit_callbacks
):
    _start(api_client, member, {"service": "membership_request", "id": request_id})
    librarian = make_user("librarian1", email="lib1@example.org")

    def offline(self, local_reference):
        raise ProviderError()

    monkeypatch.setattr(FakeProvider, "cancel", offline)

    with django_capture_on_commit_callbacks(execute=True):
        membership_services.record_payment(
            MembershipRequest.objects.get(pk=request_id),
            method="cash",
            reference="R-4",
            actor=librarian,
        )

    assert Payment.objects.get().status == "cancelled"
    assert MembershipRequest.objects.get(pk=request_id).status == "awaiting_approval"


@pytest.mark.django_db
@override_settings(**ENABLED)
def test_rejecting_the_request_cancels_the_open_checkout(api_client, member, request_id):
    _start(api_client, member, {"service": "membership_request", "id": request_id})
    librarian = make_user("librarian1", email="lib1@example.org")

    membership_services.reject(
        MembershipRequest.objects.get(pk=request_id), actor=librarian, reason="Duplicate."
    )

    assert Payment.objects.get().status == "cancelled"


@pytest.mark.django_db
@override_settings(**ENABLED)
def test_no_link_is_handed_out_if_the_desk_payment_lands_during_the_start(
    api_client, member, request_id, monkeypatch
):
    librarian = make_user("librarian1", email="lib1@example.org")
    real_start = FakeProvider.start

    def paid_at_desk_meanwhile(self, payment):
        membership_services.record_payment(
            MembershipRequest.objects.get(pk=request_id),
            method="cash",
            reference="R-2",
            actor=librarian,
        )
        return real_start(self, payment)

    monkeypatch.setattr(FakeProvider, "start", paid_at_desk_meanwhile)

    response = _start(api_client, member, {"service": "membership_request", "id": request_id})

    assert response.status_code == 409
    payment = Payment.objects.get()
    assert payment.status == "cancelled"
    assert payment.checkout_url == ""
    assert payment.local_reference in FakeProvider.cancelled


# ---- Concurrency ----


@pytest.mark.django_db
@override_settings(**ENABLED)
def test_no_lock_is_held_while_the_provider_is_called(member, request_id, monkeypatch):
    real_start = FakeProvider.start
    depth_at_call = []

    def spy(self, payment):
        depth_at_call.append(len(connection.savepoint_ids))
        return real_start(self, payment)

    monkeypatch.setattr(FakeProvider, "start", spy)
    outside = len(connection.savepoint_ids)

    services.start_payment(user=member, service="membership_request", object_id=request_id)

    # Same depth as the caller: no transaction of start_payment is open (its row locks
    # on the request and payment are released) while the provider answers.
    assert depth_at_call == [outside]


@pytest.mark.django_db
@override_settings(**ENABLED)
def test_a_provider_error_after_a_desk_payment_keeps_the_cancellation(
    api_client, member, request_id, monkeypatch
):
    librarian = make_user("librarian1", email="lib1@example.org")

    def paid_at_desk_then_refused(self, payment):
        membership_services.record_payment(
            MembershipRequest.objects.get(pk=request_id),
            method="cash",
            reference="R-3",
            actor=librarian,
        )
        raise ProviderError()

    monkeypatch.setattr(FakeProvider, "start", paid_at_desk_then_refused)

    response = _start(api_client, member, {"service": "membership_request", "id": request_id})

    assert response.status_code == 503
    assert Payment.objects.get().status == "cancelled"


@pytest.mark.django_db
@override_settings(**ENABLED)
def test_a_stale_checkout_paid_just_before_it_is_expired_blocks_a_second_charge(
    api_client, member, request_id, monkeypatch
):
    first = _start(api_client, member, {"service": "membership_request", "id": request_id})
    reference = first.data["local_reference"]
    _age(reference, 120)

    def paid_meanwhile(self, local_reference):
        FakeProvider.outcomes[local_reference] = ProviderStatus(status="succeeded")
        return False

    monkeypatch.setattr(FakeProvider, "cancel", paid_meanwhile)

    again = _start(api_client, member, {"service": "membership_request", "id": request_id})

    assert again.status_code == 409
    assert Payment.objects.get().status == "pending"
