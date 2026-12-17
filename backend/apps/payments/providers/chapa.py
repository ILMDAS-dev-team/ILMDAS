"""Chapa, the approved payment gateway (ILMDAS-64).

Chapa's hosted checkout covers Telebirr, CBE Birr, M-Pesa, supported banks and
VISA / Mastercard, so one adapter serves both the local and the international slot.
Docs: https://developer.chapa.co/ (initialize, verify, webhooks).

- ``start``: ``POST {base}/transaction/initialize`` with our ``local_reference`` as
  ``tx_ref``; returns ``data.checkout_url``.
- ``fetch_status``: ``GET {base}/transaction/verify/{tx_ref}``. The source of truth for
  status, amount, currency and payment method.
- ``verify_callback``: HMAC-SHA256 with the webhook secret. Chapa sends
  ``x-chapa-signature`` (over the request body) and ``chapa-signature`` (over the
  secret itself); either one valid is enough, as the docs say. Callers still confirm
  with ``fetch_status`` before trusting a callback (ILMDAS-65).

Test and live mode share one base URL; the key decides (``CHASECK_TEST-…`` is test).
Card details never pass through ILMDAS.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import urllib.error
import urllib.parse
import urllib.request
from decimal import Decimal, InvalidOperation
from typing import Any

from django.conf import settings

from .base import CheckoutSession, PaymentProvider, ProviderError, ProviderStatus

logger = logging.getLogger("ilmdas.payments.chapa")

# Chapa payment methods -> Payment.Channel values. Banks paid through Chapa are bank
# transfers; anything unrecognised is kept as "other" for staff to check.
_CHANNELS = {
    "telebirr": "telebirr",
    "cbebirr": "cbe_birr",
    "cbe_birr": "cbe_birr",
    "card": "card",
    "visa": "card",
    "mastercard": "card",
    "master": "card",
    "bank": "bank_transfer",
    "bank_transfer": "bank_transfer",
    "cbe": "bank_transfer",
    "awash": "bank_transfer",
    "awashbirr": "bank_transfer",
    "coopay": "bank_transfer",
    "cooppay_ebirr": "bank_transfer",
    "amhara": "bank_transfer",
}

# Chapa statuses -> Payment.Status values. Anything else (including no status yet) is
# still pending.
_STATUSES = {
    "success": "succeeded",
    "successful": "succeeded",
    "failed": "failed",
    "cancelled": "cancelled",
    "canceled": "cancelled",
}


def map_channel(method: Any) -> str:
    """Our channel for the payment method Chapa reports ("" when none is given)."""
    if not method:
        return ""
    key = str(method).strip().lower().replace(" ", "_").replace("-", "_")
    return _CHANNELS.get(key, _CHANNELS.get(key.replace("_", ""), "other"))


def map_status(status: Any) -> str:
    return _STATUSES.get(str(status or "").strip().lower(), "pending")


class ChapaProvider(PaymentProvider):
    name = "chapa"
    label = "Chapa"

    def __init__(self) -> None:
        self.base_url = settings.CHAPA_BASE_URL.rstrip("/")
        self.secret_key = settings.CHAPA_SECRET_KEY
        self.webhook_secret = settings.CHAPA_WEBHOOK_SECRET
        self.timeout = settings.CHAPA_TIMEOUT_SECONDS

    def is_configured(self) -> bool:
        return bool(self.secret_key and self.webhook_secret)

    # ---- HTTP ----

    def _request(self, method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
        if not self.secret_key:
            raise ProviderError("The payment provider is not configured.")
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(  # noqa: S310 - fixed https base URL from settings
            f"{self.base_url}{path}",
            data=data,
            method=method,
            headers={
                "Authorization": f"Bearer {self.secret_key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:  # noqa: S310
                return response.status, json.loads(response.read() or b"{}")
        except urllib.error.HTTPError as error:
            try:
                payload = json.loads(error.read() or b"{}")
            except ValueError:
                payload = {}
            return error.code, payload
        except (urllib.error.URLError, TimeoutError, ValueError) as error:
            logger.warning("Chapa %s %s failed: %s", method, path, error)
            raise ProviderError() from None

    # ---- Interface ----

    def start(self, payment: Any) -> CheckoutSession:
        user = payment.user
        body: dict[str, Any] = {
            "amount": str(payment.amount),
            "currency": payment.currency,
            "tx_ref": payment.local_reference,
            "first_name": user.first_name or user.get_username(),
            "last_name": user.last_name or "-",
        }
        if user.email:
            body["email"] = user.email
        if settings.PAYMENTS_CALLBACK_URL:
            body["callback_url"] = settings.PAYMENTS_CALLBACK_URL
        if settings.PAYMENTS_RETURN_URL:
            separator = "&" if "?" in settings.PAYMENTS_RETURN_URL else "?"
            query = urllib.parse.urlencode({"ref": payment.local_reference})
            body["return_url"] = f"{settings.PAYMENTS_RETURN_URL}{separator}{query}"

        status, payload = self._request("POST", "/transaction/initialize", body)
        checkout_url = (payload.get("data") or {}).get("checkout_url") if payload else None
        if status != 200 or payload.get("status") != "success" or not checkout_url:
            logger.warning(
                "Chapa refused to start payment %s: HTTP %s %s",
                payment.local_reference,
                status,
                payload.get("message"),
            )
            raise ProviderError()
        return CheckoutSession(checkout_url=checkout_url)

    def fetch_status(self, local_reference: str) -> ProviderStatus:
        path = f"/transaction/verify/{urllib.parse.quote(local_reference, safe='')}"
        status, payload = self._request("GET", path)
        if status == 404:
            # Chapa answers 404 until the payer has paid.
            return ProviderStatus(status="pending")
        if status != 200:
            # A rejected key or a Chapa outage is an error, never "still pending":
            # otherwise a broken setup would leave payments pending forever.
            logger.warning(
                "Chapa verify failed for %s: HTTP %s %s",
                local_reference,
                status,
                payload.get("message"),
            )
            raise ProviderError()
        data = payload.get("data") or {}
        if not data:
            return ProviderStatus(status="pending")
        if data.get("tx_ref") and data["tx_ref"] != local_reference:
            logger.warning("Chapa verify returned another tx_ref for %s", local_reference)
            raise ProviderError()
        try:
            amount = Decimal(str(data["amount"])) if data.get("amount") is not None else None
        except (InvalidOperation, ValueError):
            amount = None
        return ProviderStatus(
            status=map_status(data.get("status")),
            provider_reference=str(data.get("reference") or ""),
            channel=map_channel(data.get("method") or data.get("payment_method")),
            amount=amount,
            currency=str(data.get("currency") or ""),
        )

    def cancel(self, local_reference: str) -> bool:
        """Expire an active checkout: ``PUT /transaction/cancel/<tx_ref>``.

        Chapa expires the link at once and the cancellation can't be undone. Only
        active transactions can be cancelled, so a paid one is refused (False).
        """
        path = f"/transaction/cancel/{urllib.parse.quote(local_reference, safe='')}"
        status, payload = self._request("PUT", path)
        if status == 200:
            return True
        if status == 404:
            # Never initialised on Chapa: there is no link to pay.
            return True
        logger.warning(
            "Chapa refused to cancel %s: HTTP %s %s",
            local_reference,
            status,
            payload.get("message"),
        )
        return False

    def verify_callback(self, request: Any) -> bool:
        if not self.webhook_secret:
            return False
        key = self.webhook_secret.encode()
        expected_body = hmac.new(key, request.body, hashlib.sha256).hexdigest()
        expected_secret = hmac.new(key, key, hashlib.sha256).hexdigest()
        body_signature = request.headers.get("x-chapa-signature", "")
        secret_signature = request.headers.get("chapa-signature", "")
        return bool(
            (body_signature and hmac.compare_digest(body_signature, expected_body))
            or (secret_signature and hmac.compare_digest(secret_signature, expected_secret))
        )
