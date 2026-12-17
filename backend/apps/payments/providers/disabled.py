"""The default provider: online payment is off until a provider is approved (ILMDAS-64)."""

from __future__ import annotations

from typing import Any

from .base import CheckoutSession, PaymentProvider, ProviderStatus, ProviderUnavailable

NOT_APPROVED_MESSAGE = (
    "Online payment is not available yet: the payment provider has not been approved. "
    "Please pay at the library."
)


class DisabledProvider(PaymentProvider):
    name = "disabled"
    label = "Not approved"

    def is_configured(self) -> bool:
        return False

    def start(self, payment: Any) -> CheckoutSession:
        raise ProviderUnavailable(NOT_APPROVED_MESSAGE)

    def verify_callback(self, request: Any) -> bool:
        return False

    def fetch_status(self, local_reference: str) -> ProviderStatus:
        raise ProviderUnavailable(NOT_APPROVED_MESSAGE)
