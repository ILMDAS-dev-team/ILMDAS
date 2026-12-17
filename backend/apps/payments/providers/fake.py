"""A test-only provider (ILMDAS-64).

It "sends" a payment without any network call, and tests decide how it ends. It
refuses to run when ``ENVIRONMENT`` is production, so a misconfigured server can never
take fake payments.
"""

from __future__ import annotations

from typing import Any, ClassVar

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from .base import CheckoutSession, PaymentProvider, ProviderStatus

FAKE_SIGNATURE_HEADER = "X-Fake-Signature"
FAKE_SIGNATURE = "fake-ok"


class FakeProvider(PaymentProvider):
    name = "fake"
    label = "Test provider"

    #: Local references started, in order.
    sent: ClassVar[list[str]] = []
    #: What ``fetch_status`` reports, by local reference. Defaults to pending.
    outcomes: ClassVar[dict[str, ProviderStatus]] = {}

    def __init__(self) -> None:
        if getattr(settings, "ENVIRONMENT", "") == "production":
            raise ImproperlyConfigured("The fake payment provider cannot run in production.")

    @classmethod
    def reset(cls) -> None:
        cls.sent = []
        cls.outcomes = {}

    def start(self, payment: Any) -> CheckoutSession:
        self.sent.append(payment.local_reference)
        return CheckoutSession(checkout_url=f"https://fake-checkout.test/{payment.local_reference}")

    def verify_callback(self, request: Any) -> bool:
        return request.headers.get(FAKE_SIGNATURE_HEADER) == FAKE_SIGNATURE

    def fetch_status(self, local_reference: str) -> ProviderStatus:
        return self.outcomes.get(local_reference, ProviderStatus(status="pending"))
