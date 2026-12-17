"""Choose the payment provider from settings (ILMDAS-64).

``get_provider()`` is the only way code reaches a gateway. It returns the disabled
provider unless ``PAYMENTS_PROVIDER`` names a known provider that has its settings and
at least one channel slot is approved, so a half-configured server never starts a real
payment.
"""

from __future__ import annotations

from dataclasses import dataclass

from django.conf import settings

from .base import (
    CheckoutSession,
    PaymentProvider,
    ProviderError,
    ProviderStatus,
    ProviderUnavailable,
)
from .chapa import ChapaProvider
from .disabled import DisabledProvider
from .fake import FakeProvider

__all__ = [
    "CheckoutSession",
    "PaymentProvider",
    "ProviderError",
    "ProviderStatus",
    "ProviderUnavailable",
    "channel_slots",
    "get_provider",
]

PROVIDERS: dict[str, type[PaymentProvider]] = {
    "disabled": DisabledProvider,
    "chapa": ChapaProvider,
    "fake": FakeProvider,
}


@dataclass(frozen=True)
class ChannelSlot:
    """One payment channel slot as staff see it. Never carries credentials."""

    slot: str
    label: str
    provider: str
    provider_label: str
    configured: bool
    approved: bool

    @property
    def enabled(self) -> bool:
        return self.configured and self.approved


def _configured_provider() -> PaymentProvider:
    provider_class = PROVIDERS.get(settings.PAYMENTS_PROVIDER, DisabledProvider)
    return provider_class()


def channel_slots() -> list[ChannelSlot]:
    """The local and international slots, with their provider and approval state."""
    provider = _configured_provider()
    configured = provider.name != "disabled" and provider.is_configured()
    slots = (
        ("local", "Local: Telebirr, CBE Birr, banks", settings.PAYMENTS_LOCAL_CHANNEL_APPROVED),
        (
            "international",
            "International: VISA / Mastercard",
            settings.PAYMENTS_INTERNATIONAL_CHANNEL_APPROVED,
        ),
    )
    return [
        ChannelSlot(
            slot=slot,
            label=label,
            provider=provider.name,
            provider_label=provider.label,
            configured=configured,
            approved=bool(approved),
        )
        for slot, label, approved in slots
    ]


def get_provider() -> PaymentProvider:
    """The provider to use now: the configured one if any slot is enabled, else disabled."""
    if any(slot.enabled for slot in channel_slots()):
        return _configured_provider()
    return DisabledProvider()
