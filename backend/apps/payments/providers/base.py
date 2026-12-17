"""The payment provider interface (ILMDAS-64).

ILMDAS talks to a payment gateway only through ``PaymentProvider``. Core payment rows
store plain strings (provider name, channel, references), never a vendor type, so a
provider can be swapped without touching the ``Payment`` table.

A provider:

- ``start(payment)`` asks the gateway for a hosted checkout page and returns its URL.
- ``verify_callback(request)`` checks that a callback really came from the gateway.
- ``fetch_status(local_reference)`` asks the gateway how a payment ended. It is the
  source of truth: a callback is never trusted without it.

Secrets stay in the provider's own settings and are never returned or logged.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from apps.core.exceptions import ServiceUnavailable

if TYPE_CHECKING:
    from apps.payments.models import Payment


class ProviderUnavailable(ServiceUnavailable):
    """Online payment can't be used right now. Answers 503 and passes its own
    message on to the user, so it must only ever hold code-authored text."""

    default_detail = "Online payment is not available at the moment."
    public_reason = True


class ProviderError(ServiceUnavailable):
    """The gateway refused or failed a request. Answers 503; details go to the log."""

    default_detail = "The payment provider could not process the request. Try again later."


@dataclass(frozen=True)
class CheckoutSession:
    """Where to send the payer to pay."""

    checkout_url: str


@dataclass(frozen=True)
class ProviderStatus:
    """How the gateway says a payment ended.

    ``status`` uses ``Payment.Status`` values (pending, succeeded, failed, cancelled).
    ``channel`` uses ``Payment.Channel`` values, or "" when unknown.
    """

    status: str
    provider_reference: str = ""
    channel: str = ""
    amount: Decimal | None = None
    currency: str = ""


class PaymentProvider(ABC):
    #: Matches ``Payment.Provider`` values (e.g. "chapa").
    name: str = ""
    #: Shown to staff on the channel status list.
    label: str = ""

    def is_configured(self) -> bool:
        """Whether the provider has the settings it needs (secrets present)."""
        return True

    @abstractmethod
    def start(self, payment: Payment) -> CheckoutSession: ...

    @abstractmethod
    def verify_callback(self, request: Any) -> bool: ...

    @abstractmethod
    def fetch_status(self, local_reference: str) -> ProviderStatus: ...

    def cancel(self, local_reference: str) -> bool:
        """Expire the checkout on the provider's side, so it can no longer be paid.

        Returns True when the checkout is now unpayable (cancelled, or never existed),
        False when the provider refused (e.g. it was already paid). Providers without a
        cancel API return False. May raise ``ProviderError`` when unreachable.
        """
        return False
